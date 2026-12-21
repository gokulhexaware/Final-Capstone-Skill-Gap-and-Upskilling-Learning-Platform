import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, time, timedelta
from dao.service_implementation import ServiceImplementation
from entity.course import Course
from entity.employee import Employee
from entity.enrolment import ENROLMENT_STATUSES
from entity.role import Role
from entity.skill import Skill
from exception.custom_exceptions import InvalidInputError, SkillGapPlatformError
from util.db_connection import DBConnection
from util.mongodb_connection import MongoDBConnection
from util.validators import optional_text, parse_date, require_int, require_text, validate_level_gain, validate_skill_level

ACTORS = {"1": "Employee", "2": "Manager", "3": "L&D Admin"}


def ask_text(label, max_length=255):
    return require_text(input(f"{label}: "), label, max_length)


def ask_optional(label):
    return optional_text(input(f"{label} (optional, Enter to skip): "), label)


def ask_int(label, minimum=1):
    return require_int(input(f"{label}: "), label, minimum)


def ask_date(label):
    return parse_date(input(f"{label} (YYYY-MM-DD): "), label)


def ask_level(label="Skill level (1-5)"):
    return validate_skill_level(input(f"{label}: "))


def ask_keep(label, current):
    value = input(f"{label} [{'' if current is None else current}] (Enter to keep): ").strip()
    return value or current


def show_table(headers, rows):
    if not rows:
        print("No records found.")
        return
    text_rows = [["" if value is None else str(value) for value in row] for row in rows]
    widths = [max(len(header), *(len(row[i]) for row in text_rows)) for i, header in enumerate(headers)]
    print(" | ".join(header.ljust(width) for header, width in zip(headers, widths)))
    print("-+-".join("-" * width for width in widths))
    for row in text_rows:
        print(" | ".join(value.ljust(width) for value, width in zip(row, widths)))


def format_time(value):
    return value.astimezone().strftime("%Y-%m-%d %H:%M:%S") if isinstance(value, datetime) else str(value)


class MainModule:
    def __init__(self, service=None):
        self._service = ServiceImplementation() if service is None else service

    def main(self):
        self._login()
        menu = [
            ("Manage roles", self._roles_menu), ("Manage skills", self._skills_menu),
            ("Manage role-skill requirements", self._requirements_menu), ("Manage employees", self._employees_menu),
            ("Manage employee skills", self._employee_skills_menu), ("Skill-gap analysis", self._gap_analysis),
            ("Manage courses", self._courses_menu), ("Map courses to skills", self._course_skills_menu),
            ("Enrol employees", self._enrol), ("View enrolments", self._enrolments_menu),
            ("Update enrolment status", self._update_status), ("Complete courses and update skills", self._complete_course),
            ("Skill-gap report (R1)", self._report_skill_gap), ("Course completion report (R2)", self._report_completion),
            ("Most-required skills report (R3)", self._report_required_skills), ("MongoDB activity logs", self._logs_menu),
        ]
        try:
            while True:
                print("\nSKILL-GAP AND UPSKILLING LEARNING PLATFORM")
                for number, (label, _) in enumerate(menu, start=1):
                    print(f"{number:>2}. {label}")
                print(f"{len(menu) + 1:>2}. Exit")
                choice = input("Enter your choice: ").strip()
                if choice == str(len(menu) + 1):
                    break
                self._run_safely(lambda: self._dispatch(choice, menu))
        except (EOFError, KeyboardInterrupt):
            print()
        DBConnection.close_connection()
        MongoDBConnection.close_connection()
        print("Thank you for using the platform.")

    def _dispatch(self, choice, menu):
        number = require_int(choice, "Menu choice")
        if number > len(menu):
            raise InvalidInputError(f"Menu choice must be between 1 and {len(menu) + 1}.")
        menu[number - 1][1]()

    @staticmethod
    def _run_safely(action):
        try:
            action()
        except SkillGapPlatformError as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:
            print(f"Unexpected problem: {exc}")

    def _login(self):
        print("Welcome to the Skill-Gap and Upskilling Learning Platform")
        while True:
            try:
                name = ask_text("Your name", 50)
                actor = ACTORS.get(input("Actor (1-Employee, 2-Manager, 3-L&D Admin): ").strip())
                if actor is None:
                    raise InvalidInputError("Please choose 1, 2 or 3.")
                self._service.performed_by = f"{name} ({actor})"
                return
            except InvalidInputError as exc:
                print(f"Error: {exc}")

    def _submenu(self, title, options):
        while True:
            print(f"\n{title}")
            for number, (label, _) in enumerate(options, start=1):
                print(f"{number}. {label}")
            print("0. Back")
            choice = input("Enter your choice: ").strip()
            if choice == "0":
                return
            self._run_safely(lambda: self._dispatch(choice, options))

    # FR1
    def _roles_menu(self):
        self._submenu("Manage roles", [("Add role", self._add_role), ("View all roles", self._view_roles),
                                       ("View one role", self._view_role), ("Update role", self._update_role),
                                       ("Delete role", self._delete_role)])

    def _add_role(self):
        role = Role(role_name=ask_text("Role name", 100), description=ask_optional("Description"))
        print(f"Role added with ID {self._service.add_role(role)}.")

    def _view_roles(self):
        show_table(["ID", "Role", "Description"], [(r.role_id, r.role_name, r.description) for r in self._service.get_all_roles()])

    def _view_role(self):
        role = self._service.get_role(ask_int("Role ID"))
        print(f"{role.role_id}: {role.role_name} - {role.description or 'no description'}")
        self._print_requirements(role.role_id)

    def _update_role(self):
        role = self._service.get_role(ask_int("Role ID"))
        role.role_name = ask_keep("Role name", role.role_name)
        role.description = ask_keep("Description", role.description)
        self._service.update_role(role)
        print("Role updated.")

    def _delete_role(self):
        self._service.delete_role(ask_int("Role ID"))
        print("Role deleted.")

    def _skills_menu(self):
        self._submenu("Manage skills", [("Add skill", self._add_skill), ("View all skills", self._view_skills),
                                        ("View one skill", self._view_skill), ("Update skill", self._update_skill),
                                        ("Delete skill", self._delete_skill)])

    def _add_skill(self):
        skill = Skill(skill_name=ask_text("Skill name", 100), category=ask_optional("Category"))
        print(f"Skill added with ID {self._service.add_skill(skill)}.")

    def _view_skills(self):
        show_table(["ID", "Skill", "Category"], [(s.skill_id, s.skill_name, s.category) for s in self._service.get_all_skills()])

    def _view_skill(self):
        skill = self._service.get_skill(ask_int("Skill ID"))
        print(f"{skill.skill_id}: {skill.skill_name} ({skill.category or 'no category'})")

    def _update_skill(self):
        skill = self._service.get_skill(ask_int("Skill ID"))
        skill.skill_name = ask_keep("Skill name", skill.skill_name)
        skill.category = ask_keep("Category", skill.category)
        self._service.update_skill(skill)
        print("Skill updated.")

    def _delete_skill(self):
        self._service.delete_skill(ask_int("Skill ID"))
        print("Skill deleted.")

    def _requirements_menu(self):
        self._submenu("Role-skill requirements", [("Set or update a required level", self._set_requirement),
                                                  ("View requirements of a role", self._view_requirements),
                                                  ("Remove a requirement", self._remove_requirement)])

    def _set_requirement(self):
        self._service.set_role_skill_requirement(ask_int("Role ID"), ask_int("Skill ID"), ask_level("Required level (1-5)"))
        print("Requirement saved.")

    def _print_requirements(self, role_id):
        show_table(["Skill ID", "Skill", "Required level"],
                   [(r["skill_id"], r["skill_name"], r["required_level"]) for r in self._service.get_role_requirements(role_id)])

    def _view_requirements(self):
        self._print_requirements(ask_int("Role ID"))

    def _remove_requirement(self):
        self._service.remove_role_skill_requirement(ask_int("Role ID"), ask_int("Skill ID"))
        print("Requirement removed.")

    # FR2
    def _employees_menu(self):
        self._submenu("Manage employees", [("Add employee", self._add_employee), ("View all employees", self._view_employees),
                                           ("View one employee", self._view_employee), ("Update employee", self._update_employee),
                                           ("Assign role to employee", self._assign_role), ("Delete employee", self._delete_employee)])

    def _add_employee(self):
        employee = Employee(full_name=ask_text("Full name", 100), email=ask_text("Email", 150),
                            department=ask_text("Department", 100), hire_date=ask_date("Hire date"))
        role_text = input("Role ID (Enter to skip): ").strip()
        employee.role_id = role_text or None
        print(f"Employee added with ID {self._service.add_employee(employee)}.")

    def _view_employees(self):
        show_table(["ID", "Name", "Email", "Department", "Hire date", "Role ID"],
                   [(e.employee_id, e.full_name, e.email, e.department, e.hire_date, e.role_id)
                    for e in self._service.get_all_employees()])

    def _view_employee(self):
        employee = self._service.get_employee(ask_int("Employee ID"))
        print(f"{employee.employee_id}: {employee.full_name}, {employee.email}, {employee.department}, "
              f"hired {employee.hire_date}, role ID {employee.role_id}")
        self._print_employee_skills(employee.employee_id)

    def _update_employee(self):
        employee = self._service.get_employee(ask_int("Employee ID"))
        employee.full_name = ask_keep("Full name", employee.full_name)
        employee.email = ask_keep("Email", employee.email)
        employee.department = ask_keep("Department", employee.department)
        employee.hire_date = ask_keep("Hire date", employee.hire_date)
        self._service.update_employee(employee)
        print("Employee updated.")

    def _assign_role(self):
        self._service.assign_role(ask_int("Employee ID"), ask_int("Role ID"))
        print("Role assigned.")

    def _delete_employee(self):
        self._service.delete_employee(ask_int("Employee ID"))
        print("Employee deleted.")

    def _employee_skills_menu(self):
        self._submenu("Manage employee skills", [("Record an initial skill level", self._add_employee_skill),
                                                 ("View employee skills", self._view_employee_skills),
                                                 ("Correct a skill level (cannot increase)", self._update_employee_skill)])

    def _add_employee_skill(self):
        self._service.add_employee_skill(ask_int("Employee ID"), ask_int("Skill ID"), ask_level())
        print("Skill level recorded.")

    def _print_employee_skills(self, employee_id):
        show_table(["Skill ID", "Skill", "Level", "Last updated"],
                   [(s["skill_id"], s["skill_name"], s["skill_level"], format_time(s["last_updated"]))
                    for s in self._service.get_employee_skills(employee_id)])

    def _view_employee_skills(self):
        self._print_employee_skills(ask_int("Employee ID"))

    def _update_employee_skill(self):
        self._service.update_employee_skill(ask_int("Employee ID"), ask_int("Skill ID"), ask_level("New skill level (1-5)"))
        print("Skill level updated.")

    # FR3
    def _gap_analysis(self):
        employee_id = ask_int("Employee ID")
        role_text = input("Target role ID (Enter to use the employee's assigned role): ").strip()
        role_id = require_int(role_text, "Target role ID") if role_text else self._service.get_employee(employee_id).role_id
        if role_id is None:
            raise InvalidInputError("The employee has no assigned role, so please enter a target role ID.")
        result = self._service.analyse_skill_gap(employee_id, role_id)
        print(f"\nSkill gap: {result['employee_name']} -> {result['role_name']}")
        show_table(["Skill", "Required", "Current", "Missing"],
                   [(r["skill_name"], r["required_level"], r["current_level"], r["missing_level"]) for r in result["rows"]])
        print(f"Gap score: {result['gap_score']}")
        if not result["skills_to_improve"]:
            print("No skills need improvement for this role.")
            return
        print("Skills that need improvement:")
        for row in result["skills_to_improve"]:
            courses = self._service.get_courses_for_skill(row["skill_id"])
            suggestion = ", ".join(f"[{c['course_id']}] {c['course_title']} (+{c['level_gain']} level, {max(c['available_seats'], 0)} free)"
                                   for c in courses) or "no course mapped yet"
            print(f"  {row['skill_name']} (missing {row['missing_level']}): {suggestion}")

    # FR4
    def _courses_menu(self):
        self._submenu("Manage courses", [("Add course", self._add_course), ("View all courses", self._view_courses),
                                         ("View one course", self._view_course), ("Update course", self._update_course),
                                         ("Delete course", self._delete_course)])

    def _add_course(self):
        course = Course(course_title=ask_text("Course title", 150), description=ask_optional("Description"),
                        duration_hours=ask_int("Duration in hours"), capacity=ask_int("Capacity"))
        start = input("Start date YYYY-MM-DD (Enter to skip): ").strip()
        course.start_date = start or None
        print(f"Course added with ID {self._service.add_course(course)}.")

    def _view_courses(self):
        show_table(["ID", "Title", "Hours", "Capacity", "Free seats", "Start date"],
                   [(c.course_id, c.course_title, c.duration_hours, c.capacity,
                     self._service.get_available_seats(c.course_id), c.start_date) for c in self._service.get_all_courses()])

    def _view_course(self):
        course = self._service.get_course(ask_int("Course ID"))
        print(f"{course.course_id}: {course.course_title} - {course.description or 'no description'}")
        print(f"Duration {course.duration_hours} hours, capacity {course.capacity}, "
              f"available seats {self._service.get_available_seats(course.course_id)}, starts {course.start_date}")
        self._print_course_skills(course.course_id)

    def _update_course(self):
        course = self._service.get_course(ask_int("Course ID"))
        course.course_title = ask_keep("Course title", course.course_title)
        course.description = ask_keep("Description", course.description)
        course.duration_hours = ask_keep("Duration in hours", course.duration_hours)
        course.capacity = ask_keep("Capacity", course.capacity)
        course.start_date = ask_keep("Start date", course.start_date)
        self._service.update_course(course)
        print("Course updated.")

    def _delete_course(self):
        self._service.delete_course(ask_int("Course ID"))
        print("Course deleted.")

    def _course_skills_menu(self):
        self._submenu("Map courses to skills", [("Map a skill to a course", self._map_course_skill),
                                                ("View skills of a course", self._view_course_skills),
                                                ("Remove a skill from a course", self._unmap_course_skill)])

    def _map_course_skill(self):
        gain = validate_level_gain(input("Level gain after completion (1-4): "))
        course_id, skill_id = ask_int("Course ID"), ask_int("Skill ID")
        self._service.map_course_skill(course_id, skill_id, gain)
        print("Course mapped to skill.")

    def _print_course_skills(self, course_id):
        show_table(["Skill ID", "Skill", "Level gain"],
                   [(s["skill_id"], s["skill_name"], s["level_gain"]) for s in self._service.get_course_skills(course_id)])

    def _view_course_skills(self):
        self._print_course_skills(ask_int("Course ID"))

    def _unmap_course_skill(self):
        self._service.unmap_course_skill(ask_int("Course ID"), ask_int("Skill ID"))
        print("Mapping removed.")

    def _enrol(self):
        employee_id, course_id = ask_int("Employee ID"), ask_int("Course ID")
        print(f"Available seats before enrolling: {self._service.get_available_seats(course_id)}")
        enrolment = self._service.enrol_employee(employee_id, course_id)
        if enrolment.status == "Waitlisted":
            print(f"The course is full. Employee {employee_id} was added to the waitlist (enrolment ID {enrolment.enrolment_id}).")
        else:
            print(f"Employee {employee_id} is enrolled (enrolment ID {enrolment.enrolment_id}).")

    def _enrolments_menu(self):
        self._submenu("View enrolments", [("All enrolments", lambda: self._print_enrolments()),
                                          ("Enrolments of a course", lambda: self._print_enrolments(course_id=ask_int("Course ID"))),
                                          ("Enrolments of an employee", lambda: self._print_enrolments(employee_id=ask_int("Employee ID")))])

    def _print_enrolments(self, course_id=None, employee_id=None):
        rows = self._service.get_enrolments(course_id, employee_id)
        show_table(["ID", "Employee", "Course", "Status", "Enrolled on", "Completed on"],
                   [(r["enrolment_id"], f"{r['employee_id']} {r['employee_name']}", f"{r['course_id']} {r['course_title']}",
                     r["status"], format_time(r["enrolled_on"]), r["completed_on"]) for r in rows])

    def _update_status(self):
        enrolment_id = ask_int("Enrolment ID")
        print(f"Statuses: {', '.join(ENROLMENT_STATUSES)}")
        enrolment = self._service.update_enrolment_status(enrolment_id, input("New status: "))
        print(f"Enrolment {enrolment.enrolment_id} is now {enrolment.status}.")

    # FR5
    def _complete_course(self):
        result = self._service.complete_course(ask_int("Enrolment ID"))
        print("Course completion recorded.")
        show_table(["Skill", "Old level", "New level"],
                   [(u["skill_name"], u["old_level"], u["new_level"]) for u in result["skill_updates"]])
        print("Updated skills of the employee:")
        self._print_employee_skills(result["employee_id"])

    # Reports
    def _report_skill_gap(self):
        text = input("Employee ID (Enter for all employees): ").strip()
        rows = self._service.get_skill_gap_report(require_int(text, "Employee ID") if text else None)
        show_table(["Employee", "Target role", "Skill", "Required", "Current", "Missing", "Gap score"],
                   [(r["employee_name"], r["target_role"], r["skill_name"], r["required_level"], r["current_level"],
                     r["missing_level"], r["gap_score"]) for r in rows])

    def _report_completion(self):
        show_table(["Course", "Total enrolments", "Completed", "Completion %"],
                   [(r["course_name"], r["total_enrolments"], r["completed_enrolments"], r["completion_percentage"])
                    for r in self._service.get_course_completion_report()])

    def _report_required_skills(self):
        show_table(["Skill", "Roles requiring it"],
                   [(r["skill_name"], r["role_count"]) for r in self._service.get_most_required_skills_report()])

    # MongoDB logs
    def _logs_menu(self):
        self._submenu("MongoDB activity logs", [("Find logs by related record ID", self._logs_by_record),
                                                ("Find logs by date range", self._logs_by_dates),
                                                ("Show the latest 20 logs", self._logs_recent),
                                                ("Count activities by operation type", self._logs_counts)])

    @staticmethod
    def _print_logs(logs):
        show_table(["Time", "Operation", "Record ID", "Performed by", "Details"],
                   [(format_time(d["timestamp"]), d["operation_name"], d["related_record_id"], d["performed_by"], d["details"])
                    for d in logs])

    def _logs_by_record(self):
        self._print_logs(self._service.get_activity_logs_by_record(ask_int("Related record ID", minimum=0)))

    def _logs_by_dates(self):
        start, end = ask_date("Start date"), ask_date("End date")
        if end < start:
            raise InvalidInputError("End date cannot be before the start date.")
        start_time = datetime.combine(start, time.min).astimezone()
        end_time = datetime.combine(end + timedelta(days=1), time.min).astimezone()
        self._print_logs(self._service.get_activity_logs_by_date_range(start_time, end_time))

    def _logs_recent(self):
        self._print_logs(self._service.get_recent_activity_logs(20))

    def _logs_counts(self):
        show_table(["Operation", "Count"], [(r["operation_name"], r["count"]) for r in self._service.count_activity_by_operation()])


if __name__ == "__main__":
    try:
        MainModule().main()
    except SkillGapPlatformError as exc:
        print(f"The application could not start: {exc}")
