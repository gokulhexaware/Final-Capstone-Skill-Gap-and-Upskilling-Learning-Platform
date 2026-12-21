import pyodbc
from contextlib import contextmanager
from dao.mongodb_logger import MongoDBLogger
from dao.service_interface import ServiceInterface
from entity.course import Course
from entity.employee import Employee
from entity.enrolment import (COMPLETED, DROPPED, ENROLLED, WAITLISTED, Enrolment, normalise_status)
from entity.role import Role
from entity.skill import Skill
from exception.custom_exceptions import (
    CourseFullError, DatabaseOperationError, DuplicateEnrolmentError, InvalidCourseCompletionError,
    InvalidInputError, InvalidStatusTransitionError, RecordNotFoundError, SkillIncreaseNotAllowedError)
from util.db_connection import DBConnection
from util.validators import MAX_SKILL_LEVEL, require_int, validate_level_gain, validate_skill_level

ALLOWED_TRANSITIONS = {
    WAITLISTED: (ENROLLED, DROPPED),
    ENROLLED: (COMPLETED, DROPPED),
    COMPLETED: (),
    DROPPED: (),
}
KEY_COLUMNS = {"Employee": "employee_id", "Role": "role_id", "Skill": "skill_id",
               "Course": "course_id", "Enrolment": "enrolment_id"}

EMPLOYEE_SELECT = "SELECT employee_id, full_name, email, department, hire_date, role_id FROM Employee"
ROLE_SELECT = "SELECT role_id, role_name, description FROM Role"
SKILL_SELECT = "SELECT skill_id, skill_name, category FROM Skill"
COURSE_SELECT = "SELECT course_id, course_title, description, duration_hours, capacity, start_date FROM Course"
ENROLMENT_SELECT = "SELECT enrolment_id, employee_id, course_id, status, enrolled_on, completed_on FROM Enrolment"
REQUIREMENT_SELECT = ("SELECT rsr.skill_id, s.skill_name, rsr.required_level FROM RoleSkillRequirement rsr "
                      "JOIN Skill s ON s.skill_id = rsr.skill_id WHERE rsr.role_id = ? ORDER BY s.skill_name")


def calculate_missing_level(required_level, current_level):
    return max(required_level - current_level, 0)


def build_gap_rows(requirements, current_levels):
    rows = []
    for requirement in requirements:
        current = current_levels.get(requirement["skill_id"], 0)
        rows.append({
            "skill_id": requirement["skill_id"],
            "skill_name": requirement["skill_name"],
            "required_level": requirement["required_level"],
            "current_level": current,
            "missing_level": calculate_missing_level(requirement["required_level"], current),
        })
    return rows


def calculate_gap_score(gap_rows):
    return sum(row["missing_level"] for row in gap_rows)


class ServiceImplementation(ServiceInterface):
    connection = None

    def __init__(self, connection=None, logger=None, performed_by="system"):
        if connection is not None:
            self._connection = connection
        else:
            if ServiceImplementation.connection is None:
                ServiceImplementation.connection = DBConnection.get_connection()
            self._connection = ServiceImplementation.connection
        self._logger = MongoDBLogger() if logger is None else logger
        self.performed_by = performed_by

    @contextmanager
    def _session(self):
        cursor = self._connection.cursor()
        try:
            yield cursor
            self._connection.commit()
        except pyodbc.IntegrityError as exc:
            self._connection.rollback()
            raise InvalidInputError(
                "The change conflicts with existing data (for example a duplicate value or a record still in use).") from exc
        except pyodbc.Error as exc:
            self._connection.rollback()
            raise DatabaseOperationError(f"Database error: {exc}") from exc
        except Exception:
            self._connection.rollback()
            raise
        finally:
            cursor.close()

    @staticmethod
    def _fetch_all(cursor, sql, params=()):
        cursor.execute(sql, params)
        columns = [column[0] for column in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    @classmethod
    def _fetch_one(cls, cursor, sql, params=()):
        rows = cls._fetch_all(cursor, sql, params)
        return rows[0] if rows else None

    @staticmethod
    def _insert(cursor, sql, params):
        cursor.execute(sql, params)
        return int(cursor.fetchone()[0])

    def _log(self, operation_name, record_id, details=None):
        self._logger.log_activity(operation_name, record_id, self.performed_by, details or {})

    def _ensure_exists(self, cursor, label, record_id):
        record_id = require_int(record_id, f"{label} ID")
        found = self._fetch_one(cursor, f"SELECT 1 AS found FROM {label} WHERE {KEY_COLUMNS[label]} = ?", (record_id,))
        if found is None:
            raise RecordNotFoundError(label, record_id)

    def _get_entity(self, entity_class, label, select_sql, record_id):
        record_id = require_int(record_id, f"{label} ID")
        with self._session() as cursor:
            row = self._fetch_one(cursor, f"{select_sql} WHERE {KEY_COLUMNS[label]} = ?", (record_id,))
        if row is None:
            raise RecordNotFoundError(label, record_id)
        return entity_class(**row)

    def _get_all(self, entity_class, select_sql, label):
        with self._session() as cursor:
            rows = self._fetch_all(cursor, f"{select_sql} ORDER BY {KEY_COLUMNS[label]}")
        return [entity_class(**row) for row in rows]

    def _delete(self, label, record_id, operation_name):
        with self._session() as cursor:
            self._ensure_exists(cursor, label, record_id)
            cursor.execute(f"DELETE FROM {label} WHERE {KEY_COLUMNS[label]} = ?", (record_id,))
        self._log(operation_name, record_id, {"entity": label})

    # FR1 - skills and roles
    def add_skill(self, skill):
        skill.validate()
        with self._session() as cursor:
            skill_id = self._insert(cursor, "INSERT INTO Skill (skill_name, category) OUTPUT INSERTED.skill_id VALUES (?, ?)",
                                    (skill.skill_name, skill.category))
        skill.skill_id = skill_id
        self._log("ADD_SKILL", skill_id, {"skill_name": skill.skill_name})
        return skill_id

    def get_skill(self, skill_id):
        return self._get_entity(Skill, "Skill", SKILL_SELECT, skill_id)

    def get_all_skills(self):
        return self._get_all(Skill, SKILL_SELECT, "Skill")

    def update_skill(self, skill):
        skill.validate()
        with self._session() as cursor:
            self._ensure_exists(cursor, "Skill", skill.skill_id)
            cursor.execute("UPDATE Skill SET skill_name = ?, category = ? WHERE skill_id = ?",
                           (skill.skill_name, skill.category, skill.skill_id))
        self._log("UPDATE_SKILL", skill.skill_id, {"skill_name": skill.skill_name})

    def delete_skill(self, skill_id):
        self._delete("Skill", skill_id, "DELETE_SKILL")

    def add_role(self, role):
        role.validate()
        with self._session() as cursor:
            role_id = self._insert(cursor, "INSERT INTO Role (role_name, description) OUTPUT INSERTED.role_id VALUES (?, ?)",
                                   (role.role_name, role.description))
        role.role_id = role_id
        self._log("ADD_ROLE", role_id, {"role_name": role.role_name})
        return role_id

    def get_role(self, role_id):
        return self._get_entity(Role, "Role", ROLE_SELECT, role_id)

    def get_all_roles(self):
        return self._get_all(Role, ROLE_SELECT, "Role")

    def update_role(self, role):
        role.validate()
        with self._session() as cursor:
            self._ensure_exists(cursor, "Role", role.role_id)
            cursor.execute("UPDATE Role SET role_name = ?, description = ? WHERE role_id = ?",
                           (role.role_name, role.description, role.role_id))
        self._log("UPDATE_ROLE", role.role_id, {"role_name": role.role_name})

    def delete_role(self, role_id):
        self._delete("Role", role_id, "DELETE_ROLE")

    def set_role_skill_requirement(self, role_id, skill_id, required_level):
        level = validate_skill_level(required_level)
        with self._session() as cursor:
            self._ensure_exists(cursor, "Role", role_id)
            self._ensure_exists(cursor, "Skill", skill_id)
            existing = self._fetch_one(cursor, "SELECT required_level FROM RoleSkillRequirement WHERE role_id = ? AND skill_id = ?",
                                       (role_id, skill_id))
            if existing is None:
                cursor.execute("INSERT INTO RoleSkillRequirement (role_id, skill_id, required_level) VALUES (?, ?, ?)",
                               (role_id, skill_id, level))
            else:
                cursor.execute("UPDATE RoleSkillRequirement SET required_level = ? WHERE role_id = ? AND skill_id = ?",
                               (level, role_id, skill_id))
        self._log("SET_ROLE_SKILL_REQUIREMENT", role_id, {"skill_id": skill_id, "required_level": level})

    def get_role_requirements(self, role_id):
        with self._session() as cursor:
            self._ensure_exists(cursor, "Role", role_id)
            return self._fetch_all(cursor, REQUIREMENT_SELECT, (role_id,))

    def remove_role_skill_requirement(self, role_id, skill_id):
        with self._session() as cursor:
            existing = self._fetch_one(cursor, "SELECT required_level FROM RoleSkillRequirement WHERE role_id = ? AND skill_id = ?",
                                       (role_id, skill_id))
            if existing is None:
                raise RecordNotFoundError("Role skill requirement", f"{role_id}/{skill_id}")
            cursor.execute("DELETE FROM RoleSkillRequirement WHERE role_id = ? AND skill_id = ?", (role_id, skill_id))
        self._log("REMOVE_ROLE_SKILL_REQUIREMENT", role_id, {"skill_id": skill_id})

    # FR2 - employees and employee skills
    def add_employee(self, employee):
        employee.validate()
        with self._session() as cursor:
            if employee.role_id is not None:
                self._ensure_exists(cursor, "Role", employee.role_id)
            employee_id = self._insert(
                cursor, "INSERT INTO Employee (full_name, email, department, hire_date, role_id) "
                        "OUTPUT INSERTED.employee_id VALUES (?, ?, ?, ?, ?)",
                (employee.full_name, employee.email, employee.department, employee.hire_date, employee.role_id))
        employee.employee_id = employee_id
        self._log("ADD_EMPLOYEE", employee_id, {"full_name": employee.full_name, "email": employee.email})
        return employee_id

    def get_employee(self, employee_id):
        return self._get_entity(Employee, "Employee", EMPLOYEE_SELECT, employee_id)

    def get_all_employees(self):
        return self._get_all(Employee, EMPLOYEE_SELECT, "Employee")

    def update_employee(self, employee):
        employee.validate()
        with self._session() as cursor:
            self._ensure_exists(cursor, "Employee", employee.employee_id)
            if employee.role_id is not None:
                self._ensure_exists(cursor, "Role", employee.role_id)
            cursor.execute("UPDATE Employee SET full_name = ?, email = ?, department = ?, hire_date = ?, role_id = ? "
                           "WHERE employee_id = ?",
                           (employee.full_name, employee.email, employee.department, employee.hire_date,
                            employee.role_id, employee.employee_id))
        self._log("UPDATE_EMPLOYEE", employee.employee_id, {"full_name": employee.full_name})

    def delete_employee(self, employee_id):
        self._delete("Employee", employee_id, "DELETE_EMPLOYEE")

    def assign_role(self, employee_id, role_id):
        with self._session() as cursor:
            self._ensure_exists(cursor, "Employee", employee_id)
            self._ensure_exists(cursor, "Role", role_id)
            cursor.execute("UPDATE Employee SET role_id = ? WHERE employee_id = ?", (role_id, employee_id))
        self._log("ASSIGN_ROLE", employee_id, {"role_id": role_id})

    def add_employee_skill(self, employee_id, skill_id, skill_level):
        level = validate_skill_level(skill_level)
        with self._session() as cursor:
            self._ensure_exists(cursor, "Employee", employee_id)
            self._ensure_exists(cursor, "Skill", skill_id)
            existing = self._fetch_one(cursor, "SELECT skill_level FROM EmployeeSkill WHERE employee_id = ? AND skill_id = ?",
                                       (employee_id, skill_id))
            if existing is not None:
                raise InvalidInputError("This employee skill is already recorded. Use the update option to correct it.")
            cursor.execute("INSERT INTO EmployeeSkill (employee_id, skill_id, skill_level) VALUES (?, ?, ?)",
                           (employee_id, skill_id, level))
        self._log("ADD_EMPLOYEE_SKILL", employee_id, {"skill_id": skill_id, "skill_level": level})

    def get_employee_skills(self, employee_id):
        with self._session() as cursor:
            self._ensure_exists(cursor, "Employee", employee_id)
            return self._fetch_all(
                cursor, "SELECT es.skill_id, s.skill_name, es.skill_level, es.last_updated FROM EmployeeSkill es "
                        "JOIN Skill s ON s.skill_id = es.skill_id WHERE es.employee_id = ? ORDER BY s.skill_name",
                (employee_id,))

    def update_employee_skill(self, employee_id, skill_id, new_level):
        level = validate_skill_level(new_level)
        with self._session() as cursor:
            current = self._fetch_one(cursor, "SELECT skill_level FROM EmployeeSkill WHERE employee_id = ? AND skill_id = ?",
                                      (employee_id, skill_id))
            if current is None:
                raise RecordNotFoundError("Employee skill", f"{employee_id}/{skill_id}")
            if level > current["skill_level"]:
                raise SkillIncreaseNotAllowedError(current["skill_level"], level)
            cursor.execute("UPDATE EmployeeSkill SET skill_level = ?, last_updated = SYSDATETIME() "
                           "WHERE employee_id = ? AND skill_id = ?", (level, employee_id, skill_id))
        self._log("UPDATE_EMPLOYEE_SKILL", employee_id,
                  {"skill_id": skill_id, "old_level": current["skill_level"], "new_level": level})

    # FR3 - skill-gap analysis
    def analyse_skill_gap(self, employee_id, role_id):
        employee_id = require_int(employee_id, "Employee ID")
        role_id = require_int(role_id, "Role ID")
        with self._session() as cursor:
            employee = self._fetch_one(cursor, "SELECT full_name FROM Employee WHERE employee_id = ?", (employee_id,))
            if employee is None:
                raise RecordNotFoundError("Employee", employee_id)
            role = self._fetch_one(cursor, "SELECT role_name FROM Role WHERE role_id = ?", (role_id,))
            if role is None:
                raise RecordNotFoundError("Role", role_id)
            requirements = self._fetch_all(cursor, REQUIREMENT_SELECT, (role_id,))
            skill_rows = self._fetch_all(cursor, "SELECT skill_id, skill_level FROM EmployeeSkill WHERE employee_id = ?",
                                         (employee_id,))
        rows = build_gap_rows(requirements, {row["skill_id"]: row["skill_level"] for row in skill_rows})
        gap_score = calculate_gap_score(rows)
        self._log("ANALYSE_SKILL_GAP", employee_id, {"role_id": role_id, "gap_score": gap_score})
        return {
            "employee_id": employee_id, "employee_name": employee["full_name"],
            "role_id": role_id, "role_name": role["role_name"], "rows": rows, "gap_score": gap_score,
            "skills_to_improve": [row for row in rows if row["missing_level"] > 0],
        }

    def get_courses_for_skill(self, skill_id):
        with self._session() as cursor:
            self._ensure_exists(cursor, "Skill", skill_id)
            return self._fetch_all(
                cursor, "SELECT c.course_id, c.course_title, cs.level_gain, c.capacity - (SELECT COUNT(*) FROM Enrolment en "
                        "WHERE en.course_id = c.course_id AND en.status IN ('Enrolled', 'Completed')) AS available_seats "
                        "FROM CourseSkill cs JOIN Course c ON c.course_id = cs.course_id "
                        "WHERE cs.skill_id = ? ORDER BY c.course_title", (skill_id,))

    # FR4 - courses and enrolment
    def add_course(self, course):
        course.validate()
        with self._session() as cursor:
            course_id = self._insert(
                cursor, "INSERT INTO Course (course_title, description, duration_hours, capacity, start_date) "
                        "OUTPUT INSERTED.course_id VALUES (?, ?, ?, ?, ?)",
                (course.course_title, course.description, course.duration_hours, course.capacity, course.start_date))
        course.course_id = course_id
        self._log("ADD_COURSE", course_id, {"course_title": course.course_title, "capacity": course.capacity})
        return course_id

    def get_course(self, course_id):
        return self._get_entity(Course, "Course", COURSE_SELECT, course_id)

    def get_all_courses(self):
        return self._get_all(Course, COURSE_SELECT, "Course")

    def update_course(self, course):
        course.validate()
        with self._session() as cursor:
            self._ensure_exists(cursor, "Course", course.course_id)
            used_seats = self._seats_used(cursor, course.course_id)
            if course.capacity < used_seats:
                raise InvalidInputError(f"Capacity cannot be lower than the {used_seats} seats already taken.")
            cursor.execute("UPDATE Course SET course_title = ?, description = ?, duration_hours = ?, capacity = ?, "
                           "start_date = ? WHERE course_id = ?",
                           (course.course_title, course.description, course.duration_hours, course.capacity,
                            course.start_date, course.course_id))
        self._log("UPDATE_COURSE", course.course_id, {"course_title": course.course_title, "capacity": course.capacity})

    def delete_course(self, course_id):
        self._delete("Course", course_id, "DELETE_COURSE")

    def map_course_skill(self, course_id, skill_id, level_gain):
        gain = validate_level_gain(level_gain)
        with self._session() as cursor:
            self._ensure_exists(cursor, "Course", course_id)
            self._ensure_exists(cursor, "Skill", skill_id)
            existing = self._fetch_one(cursor, "SELECT level_gain FROM CourseSkill WHERE course_id = ? AND skill_id = ?",
                                       (course_id, skill_id))
            if existing is None:
                cursor.execute("INSERT INTO CourseSkill (course_id, skill_id, level_gain) VALUES (?, ?, ?)",
                               (course_id, skill_id, gain))
            else:
                cursor.execute("UPDATE CourseSkill SET level_gain = ? WHERE course_id = ? AND skill_id = ?",
                               (gain, course_id, skill_id))
        self._log("MAP_COURSE_SKILL", course_id, {"skill_id": skill_id, "level_gain": gain})

    def get_course_skills(self, course_id):
        with self._session() as cursor:
            self._ensure_exists(cursor, "Course", course_id)
            return self._fetch_all(
                cursor, "SELECT cs.skill_id, s.skill_name, cs.level_gain FROM CourseSkill cs "
                        "JOIN Skill s ON s.skill_id = cs.skill_id WHERE cs.course_id = ? ORDER BY s.skill_name", (course_id,))

    def unmap_course_skill(self, course_id, skill_id):
        with self._session() as cursor:
            existing = self._fetch_one(cursor, "SELECT level_gain FROM CourseSkill WHERE course_id = ? AND skill_id = ?",
                                       (course_id, skill_id))
            if existing is None:
                raise RecordNotFoundError("Course skill mapping", f"{course_id}/{skill_id}")
            cursor.execute("DELETE FROM CourseSkill WHERE course_id = ? AND skill_id = ?", (course_id, skill_id))
        self._log("UNMAP_COURSE_SKILL", course_id, {"skill_id": skill_id})

    @staticmethod
    def _seats_used(cursor, course_id):
        cursor.execute("SELECT COUNT(*) AS used_seats FROM Enrolment WHERE course_id = ? AND status IN ('Enrolled', 'Completed')",
                       (course_id,))
        return cursor.fetchone()[0]

    def _available_seats(self, cursor, course_id, lock=False):
        course_id = require_int(course_id, "Course ID")
        hint = " WITH (UPDLOCK, HOLDLOCK)" if lock else ""
        course = self._fetch_one(cursor, f"SELECT capacity FROM Course{hint} WHERE course_id = ?", (course_id,))
        if course is None:
            raise RecordNotFoundError("Course", course_id)
        return max(course["capacity"] - self._seats_used(cursor, course_id), 0)

    def get_available_seats(self, course_id):
        with self._session() as cursor:
            return self._available_seats(cursor, course_id)

    def enrol_employee(self, employee_id, course_id):
        employee_id = require_int(employee_id, "Employee ID")
        with self._session() as cursor:
            self._ensure_exists(cursor, "Employee", employee_id)
            seats = self._available_seats(cursor, course_id, lock=True)
            duplicate = self._fetch_one(cursor, "SELECT 1 AS found FROM Enrolment WHERE employee_id = ? AND course_id = ?",
                                        (employee_id, course_id))
            if duplicate is not None:
                raise DuplicateEnrolmentError(employee_id, course_id)
            status = ENROLLED if seats > 0 else WAITLISTED
            enrolment_id = self._insert(
                cursor, "INSERT INTO Enrolment (employee_id, course_id, status) OUTPUT INSERTED.enrolment_id VALUES (?, ?, ?)",
                (employee_id, course_id, status))
        operation = "ENROL_EMPLOYEE" if status == ENROLLED else "WAITLIST_EMPLOYEE"
        self._log(operation, enrolment_id, {"employee_id": employee_id, "course_id": course_id, "status": status})
        return Enrolment(enrolment_id, employee_id, course_id, status)

    def get_enrolment(self, enrolment_id):
        return self._get_entity(Enrolment, "Enrolment", ENROLMENT_SELECT, enrolment_id)

    def get_enrolments(self, course_id=None, employee_id=None):
        sql = ("SELECT en.enrolment_id, en.employee_id, e.full_name AS employee_name, en.course_id, c.course_title, "
               "en.status, en.enrolled_on, en.completed_on FROM Enrolment en "
               "JOIN Employee e ON e.employee_id = en.employee_id JOIN Course c ON c.course_id = en.course_id")
        conditions, params = [], []
        if course_id is not None:
            conditions.append("en.course_id = ?")
            params.append(course_id)
        if employee_id is not None:
            conditions.append("en.employee_id = ?")
            params.append(employee_id)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        with self._session() as cursor:
            return self._fetch_all(cursor, sql + " ORDER BY en.course_id, en.enrolled_on, en.enrolment_id", params)

    def _lock_enrolment(self, cursor, enrolment_id):
        enrolment_id = require_int(enrolment_id, "Enrolment ID")
        row = self._fetch_one(
            cursor, "SELECT enrolment_id, employee_id, course_id, status FROM Enrolment WITH (UPDLOCK) WHERE enrolment_id = ?",
            (enrolment_id,))
        if row is None:
            raise RecordNotFoundError("Enrolment", enrolment_id)
        return row

    def _promote_first_waitlisted(self, cursor, course_id):
        waiting = self._fetch_one(
            cursor, "SELECT TOP 1 enrolment_id FROM Enrolment WHERE course_id = ? AND status = 'Waitlisted' "
                    "ORDER BY enrolled_on, enrolment_id", (course_id,))
        if waiting is None:
            return None
        cursor.execute("UPDATE Enrolment SET status = ? WHERE enrolment_id = ?", (ENROLLED, waiting["enrolment_id"]))
        return waiting["enrolment_id"]

    def update_enrolment_status(self, enrolment_id, new_status):
        new_status = normalise_status(new_status)
        if new_status == COMPLETED:
            current = self.get_enrolment(enrolment_id).status
            if COMPLETED not in ALLOWED_TRANSITIONS[current]:
                raise InvalidStatusTransitionError(current, new_status)
            self.complete_course(enrolment_id)
            return self.get_enrolment(enrolment_id)
        promoted_id = None
        with self._session() as cursor:
            row = self._lock_enrolment(cursor, enrolment_id)
            old_status = row["status"]
            if new_status not in ALLOWED_TRANSITIONS[old_status]:
                raise InvalidStatusTransitionError(old_status, new_status)
            seats = self._available_seats(cursor, row["course_id"], lock=True)
            if new_status == ENROLLED and seats <= 0:
                raise CourseFullError(row["course_id"])
            cursor.execute("UPDATE Enrolment SET status = ? WHERE enrolment_id = ?", (new_status, row["enrolment_id"]))
            if new_status == DROPPED and old_status == ENROLLED:
                promoted_id = self._promote_first_waitlisted(cursor, row["course_id"])
        self._log("UPDATE_ENROLMENT_STATUS", row["enrolment_id"], {"from": old_status, "to": new_status})
        if promoted_id is not None:
            self._log("PROMOTE_WAITLISTED", promoted_id, {"course_id": row["course_id"], "after_drop_of": row["enrolment_id"]})
        return self.get_enrolment(enrolment_id)

    # FR5 - completion and skill updates
    def _raise_skill_level(self, cursor, employee_id, mapping):
        current = self._fetch_one(cursor, "SELECT skill_level FROM EmployeeSkill WHERE employee_id = ? AND skill_id = ?",
                                  (employee_id, mapping["skill_id"]))
        old_level = 0 if current is None else current["skill_level"]
        new_level = validate_skill_level(min(old_level + mapping["level_gain"], MAX_SKILL_LEVEL))
        if current is None:
            cursor.execute("INSERT INTO EmployeeSkill (employee_id, skill_id, skill_level) VALUES (?, ?, ?)",
                           (employee_id, mapping["skill_id"], new_level))
        elif new_level > old_level:
            cursor.execute("UPDATE EmployeeSkill SET skill_level = ?, last_updated = SYSDATETIME() "
                           "WHERE employee_id = ? AND skill_id = ?", (new_level, employee_id, mapping["skill_id"]))
        return {"skill_id": mapping["skill_id"], "skill_name": mapping["skill_name"],
                "old_level": old_level, "new_level": new_level}

    def complete_course(self, enrolment_id):
        with self._session() as cursor:
            enrolment = self._lock_enrolment(cursor, enrolment_id)
            if enrolment["status"] != ENROLLED:
                raise InvalidCourseCompletionError(
                    f"Enrolment {enrolment['enrolment_id']} is {enrolment['status']}. "
                    "Only an Enrolled employee can complete a course.")
            cursor.execute("UPDATE Enrolment SET status = ?, completed_on = CAST(SYSDATETIME() AS DATE) WHERE enrolment_id = ?",
                           (COMPLETED, enrolment["enrolment_id"]))
            mappings = self._fetch_all(
                cursor, "SELECT cs.skill_id, s.skill_name, cs.level_gain FROM CourseSkill cs "
                        "JOIN Skill s ON s.skill_id = cs.skill_id WHERE cs.course_id = ?", (enrolment["course_id"],))
            updates = [self._raise_skill_level(cursor, enrolment["employee_id"], mapping) for mapping in mappings]
        self._log("COMPLETE_COURSE", enrolment["enrolment_id"],
                  {"employee_id": enrolment["employee_id"], "course_id": enrolment["course_id"], "skill_updates": updates})
        return {"employee_id": enrolment["employee_id"], "course_id": enrolment["course_id"], "skill_updates": updates}

    # Reports
    def get_skill_gap_report(self, employee_id=None):
        sql = ("SELECT employee_id, employee_name, target_role, skill_name, required_level, current_level, "
               "missing_level, gap_score FROM vw_employee_skill_gap")
        params = []
        with self._session() as cursor:
            if employee_id is not None:
                self._ensure_exists(cursor, "Employee", employee_id)
                sql += " WHERE employee_id = ?"
                params.append(employee_id)
            return self._fetch_all(cursor, sql + " ORDER BY employee_name, skill_name", params)

    def get_course_completion_report(self):
        sql = ("SELECT c.course_title AS course_name, COUNT(en.enrolment_id) AS total_enrolments, "
               "SUM(CASE WHEN en.status = 'Completed' THEN 1 ELSE 0 END) AS completed_enrolments, "
               "CAST(CASE WHEN COUNT(en.enrolment_id) = 0 THEN 0 "
               "ELSE 100.0 * SUM(CASE WHEN en.status = 'Completed' THEN 1 ELSE 0 END) / COUNT(en.enrolment_id) END "
               "AS DECIMAL(5, 2)) AS completion_percentage "
               "FROM Course c LEFT JOIN Enrolment en ON en.course_id = c.course_id "
               "GROUP BY c.course_id, c.course_title ORDER BY completion_percentage DESC, c.course_title")
        with self._session() as cursor:
            return self._fetch_all(cursor, sql)

    def get_most_required_skills_report(self):
        sql = ("SELECT s.skill_name, COUNT(DISTINCT rsr.role_id) AS role_count FROM Skill s "
               "JOIN RoleSkillRequirement rsr ON rsr.skill_id = s.skill_id "
               "GROUP BY s.skill_id, s.skill_name ORDER BY role_count DESC, s.skill_name")
        with self._session() as cursor:
            return self._fetch_all(cursor, sql)

    # MongoDB activity log
    def get_activity_logs_by_record(self, record_id):
        return self._logger.find_by_record_id(require_int(record_id, "Record ID", minimum=0))

    def get_activity_logs_by_date_range(self, start, end):
        return self._logger.find_by_date_range(start, end)

    def get_recent_activity_logs(self, limit=20):
        return self._logger.find_recent(limit)

    def count_activity_by_operation(self):
        return self._logger.count_by_operation()
