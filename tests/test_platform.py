import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch

import pyodbc

from dao.mongodb_logger import MongoDBLogger
from dao.service_implementation import (ALLOWED_TRANSITIONS, ServiceImplementation, build_gap_rows,
                                        calculate_gap_score, calculate_missing_level)
from entity.course import Course
from entity.employee import Employee
from entity.enrolment import Enrolment
from exception.custom_exceptions import (
    CourseFullError, DatabaseConnectionError, DuplicateEnrolmentError, InvalidCourseCompletionError,
    InvalidInputError, InvalidSkillLevelError, InvalidStatusTransitionError, RecordNotFoundError,
    SkillIncreaseNotAllowedError)
from main.main_module import MainModule
from util.config_reader import ConfigReader
from util.validators import parse_date, require_int, validate_skill_level


class FakeCursor:
    def __init__(self, rules):
        self.rules = rules
        self.executed = []
        self.description = None
        self._rows = []

    def execute(self, sql, params=()):
        self.executed.append((sql, tuple(params)))
        self.description, self._rows = ([] if sql.lstrip().upper().startswith("SELECT") else None), []
        for key, columns, rows in self.rules:
            if key in sql:
                self.description = [(column,) for column in columns]
                self._rows = list(rows() if callable(rows) else rows)
                break
        return self

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def close(self):
        pass

    def statements(self, prefix):
        return [params for sql, params in self.executed if sql.startswith(prefix)]


class FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return self._cursor

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def rule(key, columns, *rows):
    return key, columns, rows


def sequence_rule(key, columns, *results):
    remaining = list(results)
    return key, columns, lambda: [remaining.pop(0)]


EMPLOYEE_EXISTS = rule("1 AS found FROM Employee", ["found"], (1,))
COURSE_CAPACITY = lambda capacity: rule("SELECT capacity FROM Course", ["capacity"], (capacity,))
SEATS_USED = lambda used: rule("COUNT(*) AS used_seats", ["used_seats"], (used,))
LOCKED_ENROLMENT = lambda status, enrolment_id=10: rule(
    "FROM Enrolment WITH (UPDLOCK)", ["enrolment_id", "employee_id", "course_id", "status"], (enrolment_id, 3, 2, status))
ENROLMENT_ROW = lambda status: rule(
    "completed_on FROM Enrolment WHERE", ["enrolment_id", "employee_id", "course_id", "status", "enrolled_on", "completed_on"],
    (10, 3, 2, status, None, None))


class ServiceTestCase(unittest.TestCase):
    def make_service(self, *rules):
        cursor = FakeCursor(list(rules))
        connection = FakeConnection(cursor)
        logger = MagicMock()
        service = ServiceImplementation(connection=connection, logger=logger, performed_by="tester")
        return service, cursor, connection, logger


class TestCourseCapacityAndDuplicates(ServiceTestCase):
    def enrol_rules(self, used_seats, *extra):
        return [EMPLOYEE_EXISTS, COURSE_CAPACITY(3), SEATS_USED(used_seats),
                rule("INSERT INTO Enrolment", ["enrolment_id"], (19,)), *extra]

    def test_br1_enrol_when_seat_available(self):
        service, cursor, connection, logger = self.make_service(*self.enrol_rules(2))
        enrolment = service.enrol_employee(8, 4)
        self.assertEqual(enrolment.status, "Enrolled")
        self.assertEqual(cursor.statements("INSERT INTO Enrolment"), [(8, 4, "Enrolled")])
        logger.log_activity.assert_called_once_with(
            "ENROL_EMPLOYEE", 19, "tester", {"employee_id": 8, "course_id": 4, "status": "Enrolled"})
        self.assertEqual(connection.commits, 1)

    def test_br1_full_course_goes_to_waitlist(self):
        service, cursor, _, logger = self.make_service(*self.enrol_rules(3))
        enrolment = service.enrol_employee(7, 4)
        self.assertEqual(enrolment.status, "Waitlisted")
        self.assertEqual(cursor.statements("INSERT INTO Enrolment"), [(7, 4, "Waitlisted")])
        self.assertEqual(logger.log_activity.call_args.args[0], "WAITLIST_EMPLOYEE")

    def test_br1_available_seats_never_negative(self):
        service, *_ = self.make_service(COURSE_CAPACITY(3), SEATS_USED(5))
        self.assertEqual(service.get_available_seats(4), 0)

    def test_br2_first_enrolment_is_accepted(self):
        service, cursor, _, _ = self.make_service(*self.enrol_rules(0))
        service.enrol_employee(1, 4)
        self.assertEqual(len(cursor.statements("INSERT INTO Enrolment")), 1)

    def test_br2_duplicate_enrolment_is_rejected(self):
        duplicate = rule("1 AS found FROM Enrolment", ["found"], (1,))
        service, cursor, connection, logger = self.make_service(*self.enrol_rules(1, duplicate))
        with self.assertRaises(DuplicateEnrolmentError):
            service.enrol_employee(8, 4)
        self.assertEqual(cursor.statements("INSERT INTO Enrolment"), [])
        self.assertEqual(connection.rollbacks, 1)
        logger.log_activity.assert_not_called()


class TestSkillLevelRules(ServiceTestCase):
    completion_rules = staticmethod(lambda existing, gain: [
        LOCKED_ENROLMENT("Enrolled", 5),
        rule("FROM CourseSkill cs JOIN Skill", ["skill_id", "skill_name", "level_gain"], (5, "Software Testing", gain)),
        rule("SELECT skill_level FROM EmployeeSkill", ["skill_level"], *([] if existing is None else [(existing,)])),
    ])

    def test_br3_completion_increases_existing_skill(self):
        service, cursor, connection, logger = self.make_service(*self.completion_rules(1, 2))
        result = service.complete_course(5)
        self.assertEqual(result["skill_updates"], [{"skill_id": 5, "skill_name": "Software Testing", "old_level": 1, "new_level": 3}])
        self.assertEqual(cursor.statements("UPDATE EmployeeSkill"), [(3, 3, 5)])
        self.assertEqual(cursor.statements("UPDATE Enrolment"), [("Completed", 5)])
        self.assertEqual(logger.log_activity.call_args.args[0], "COMPLETE_COURSE")
        self.assertEqual(connection.commits, 1)

    def test_br3_completion_never_exceeds_level_five(self):
        service, cursor, _, _ = self.make_service(*self.completion_rules(4, 2))
        self.assertEqual(service.complete_course(5)["skill_updates"][0]["new_level"], 5)
        self.assertEqual(cursor.statements("UPDATE EmployeeSkill"), [(5, 3, 5)])

    def test_br3_completion_creates_missing_skill_record(self):
        service, cursor, _, _ = self.make_service(*self.completion_rules(None, 2))
        service.complete_course(5)
        self.assertEqual(cursor.statements("INSERT INTO EmployeeSkill"), [(3, 5, 2)])

    def test_br3_direct_increase_is_rejected(self):
        service, cursor, connection, logger = self.make_service(
            rule("SELECT skill_level FROM EmployeeSkill", ["skill_level"], (3,)))
        with self.assertRaises(SkillIncreaseNotAllowedError):
            service.update_employee_skill(7, 5, 4)
        self.assertEqual(cursor.statements("UPDATE EmployeeSkill"), [])
        self.assertEqual(connection.rollbacks, 1)
        logger.log_activity.assert_not_called()

    def test_br3_correction_to_lower_level_is_allowed(self):
        service, cursor, _, _ = self.make_service(rule("SELECT skill_level FROM EmployeeSkill", ["skill_level"], (4,)))
        service.update_employee_skill(7, 5, 2)
        self.assertEqual(cursor.statements("UPDATE EmployeeSkill"), [(2, 7, 5)])

    def test_br3_initial_skill_record_can_be_created(self):
        service, cursor, _, _ = self.make_service(EMPLOYEE_EXISTS, rule("1 AS found FROM Skill", ["found"], (1,)))
        service.add_employee_skill(7, 5, 2)
        self.assertEqual(cursor.statements("INSERT INTO EmployeeSkill"), [(7, 5, 2)])

    def test_br4_valid_levels_are_accepted(self):
        for level in (1, 2, 3, 4, 5, "3"):
            self.assertEqual(validate_skill_level(level), int(level))

    def test_br4_invalid_levels_are_rejected(self):
        for level in (0, 6, -1, "abc", "", None, 3.5):
            with self.subTest(level=level), self.assertRaises(InvalidSkillLevelError):
                validate_skill_level(level)

    def test_br4_service_rejects_invalid_level_before_database_access(self):
        service, cursor, _, _ = self.make_service()
        for call in (lambda: service.add_employee_skill(1, 1, 6), lambda: service.set_role_skill_requirement(1, 1, 0),
                     lambda: service.update_employee_skill(1, 1, 9)):
            with self.assertRaises(InvalidSkillLevelError):
                call()
        self.assertEqual(cursor.executed, [])

    def test_completion_of_non_enrolled_enrolment_is_rejected(self):
        for status in ("Waitlisted", "Completed", "Dropped"):
            service, cursor, _, logger = self.make_service(LOCKED_ENROLMENT(status))
            with self.subTest(status=status), self.assertRaises(InvalidCourseCompletionError):
                service.complete_course(10)
            self.assertEqual(cursor.statements("UPDATE"), [])
            logger.log_activity.assert_not_called()


class TestEnrolmentLifecycle(ServiceTestCase):
    def test_allowed_transition_table(self):
        self.assertEqual(ALLOWED_TRANSITIONS["Waitlisted"], ("Enrolled", "Dropped"))
        self.assertEqual(ALLOWED_TRANSITIONS["Enrolled"], ("Completed", "Dropped"))
        self.assertEqual(ALLOWED_TRANSITIONS["Completed"], ())
        self.assertEqual(ALLOWED_TRANSITIONS["Dropped"], ())

    def test_drop_promotes_first_waitlisted_employee(self):
        service, cursor, _, logger = self.make_service(
            LOCKED_ENROLMENT("Enrolled"), COURSE_CAPACITY(3), SEATS_USED(3),
            rule("SELECT TOP 1 enrolment_id", ["enrolment_id"], (11,)), ENROLMENT_ROW("Dropped"))
        enrolment = service.update_enrolment_status(10, "dropped")
        self.assertEqual(enrolment.status, "Dropped")
        self.assertEqual(cursor.statements("UPDATE Enrolment"), [("Dropped", 10), ("Enrolled", 11)])
        operations = [call.args[0] for call in logger.log_activity.call_args_list]
        self.assertEqual(operations, ["UPDATE_ENROLMENT_STATUS", "PROMOTE_WAITLISTED"])

    def test_drop_without_waitlist_promotes_nobody(self):
        service, cursor, _, logger = self.make_service(
            LOCKED_ENROLMENT("Enrolled"), COURSE_CAPACITY(3), SEATS_USED(2), ENROLMENT_ROW("Dropped"))
        service.update_enrolment_status(10, "Dropped")
        self.assertEqual(cursor.statements("UPDATE Enrolment"), [("Dropped", 10)])
        self.assertEqual(logger.log_activity.call_count, 1)

    def test_waitlisted_moves_to_enrolled_when_seat_is_free(self):
        service, cursor, _, _ = self.make_service(
            LOCKED_ENROLMENT("Waitlisted"), COURSE_CAPACITY(3), SEATS_USED(2), ENROLMENT_ROW("Enrolled"))
        self.assertEqual(service.update_enrolment_status(10, "Enrolled").status, "Enrolled")
        self.assertEqual(cursor.statements("UPDATE Enrolment"), [("Enrolled", 10)])

    def test_waitlisted_cannot_be_enrolled_when_course_is_full(self):
        service, cursor, _, _ = self.make_service(LOCKED_ENROLMENT("Waitlisted"), COURSE_CAPACITY(3), SEATS_USED(3))
        with self.assertRaises(CourseFullError):
            service.update_enrolment_status(10, "Enrolled")
        self.assertEqual(cursor.statements("UPDATE Enrolment"), [])

    def test_enrolled_to_completed_goes_through_course_completion(self):
        columns = ["enrolment_id", "employee_id", "course_id", "status", "enrolled_on", "completed_on"]
        service, cursor, _, logger = self.make_service(
            LOCKED_ENROLMENT("Enrolled"),
            sequence_rule("completed_on FROM Enrolment WHERE", columns, (10, 3, 2, "Enrolled", None, None),
                          (10, 3, 2, "Completed", None, None)))
        self.assertEqual(service.update_enrolment_status(10, "Completed").status, "Completed")
        self.assertEqual(cursor.statements("UPDATE Enrolment"), [("Completed", 10)])
        self.assertEqual(logger.log_activity.call_args.args[0], "COMPLETE_COURSE")

    def test_invalid_transitions_are_rejected(self):
        cases = [("Completed", "Enrolled"), ("Completed", "Dropped"), ("Dropped", "Enrolled"),
                 ("Dropped", "Waitlisted"), ("Enrolled", "Waitlisted"), ("Waitlisted", "Completed")]
        for current, new in cases:
            service, cursor, _, logger = self.make_service(LOCKED_ENROLMENT(current), ENROLMENT_ROW(current))
            with self.subTest(current=current, new=new), self.assertRaises(InvalidStatusTransitionError):
                service.update_enrolment_status(10, new)
            self.assertEqual(cursor.statements("UPDATE"), [])
            logger.log_activity.assert_not_called()

    def test_unknown_status_value_is_rejected(self):
        service, *_ = self.make_service()
        with self.assertRaises(InvalidInputError):
            service.update_enrolment_status(10, "Finished")


class TestSkillGapCalculation(ServiceTestCase):
    def test_missing_level_never_negative(self):
        self.assertEqual(calculate_missing_level(4, 1), 3)
        self.assertEqual(calculate_missing_level(3, 3), 0)
        self.assertEqual(calculate_missing_level(2, 5), 0)

    def test_gap_score_with_multiple_value_sets(self):
        requirements = [{"skill_id": 1, "skill_name": "Python", "required_level": 4},
                        {"skill_id": 2, "skill_name": "SQL", "required_level": 3},
                        {"skill_id": 3, "skill_name": "Git", "required_level": 3}]
        value_sets = [({1: 2, 2: 3, 3: 1}, 4), ({1: 4, 2: 3, 3: 3}, 0), ({}, 10), ({1: 5, 2: 1}, 5)]
        for current, expected in value_sets:
            with self.subTest(current=current):
                self.assertEqual(calculate_gap_score(build_gap_rows(requirements, current)), expected)

    def gap_service(self, employee_levels):
        return self.make_service(
            rule("SELECT full_name FROM Employee", ["full_name"], ("Arjun Patel",)),
            rule("SELECT role_name FROM Role", ["role_name"], ("Software Developer",)),
            rule("FROM RoleSkillRequirement rsr", ["skill_id", "skill_name", "required_level"],
                 (1, "Python", 4), (5, "Software Testing", 3), (6, "Git", 3)),
            rule("SELECT skill_id, skill_level FROM EmployeeSkill", ["skill_id", "skill_level"], *employee_levels))

    def test_analysis_lists_required_current_and_missing_levels(self):
        service, _, _, logger = self.gap_service([(1, 3), (5, 1), (6, 2)])
        result = service.analyse_skill_gap(7, 1)
        self.assertEqual(result["gap_score"], 4)
        self.assertEqual([r["skill_name"] for r in result["skills_to_improve"]], ["Python", "Software Testing", "Git"])
        testing = next(r for r in result["rows"] if r["skill_name"] == "Software Testing")
        self.assertEqual((testing["required_level"], testing["current_level"], testing["missing_level"]), (3, 1, 2))
        self.assertEqual(logger.log_activity.call_args.args[:2], ("ANALYSE_SKILL_GAP", 7))

    def test_gap_reduces_after_course_completion(self):
        before = self.gap_service([(1, 3), (5, 1), (6, 2)])[0].analyse_skill_gap(7, 1)
        after = self.gap_service([(1, 3), (5, 3), (6, 2)])[0].analyse_skill_gap(7, 1)
        self.assertEqual((before["gap_score"], after["gap_score"]), (4, 2))
        self.assertNotIn("Software Testing", [r["skill_name"] for r in after["skills_to_improve"]])

    def test_missing_skill_records_count_as_level_zero(self):
        result = self.gap_service([])[0].analyse_skill_gap(7, 1)
        self.assertEqual(result["gap_score"], 10)


class TestMissingRecords(ServiceTestCase):
    def test_unknown_ids_raise_record_not_found(self):
        service, *_ = self.make_service()
        calls = {
            "employee": lambda: service.get_employee(99), "role": lambda: service.get_role(99),
            "skill": lambda: service.get_skill(99), "course": lambda: service.get_course(99),
            "enrolment": lambda: service.get_enrolment(99), "complete": lambda: service.complete_course(99),
            "enrol": lambda: service.enrol_employee(99, 1), "assign": lambda: service.assign_role(99, 1),
            "gap": lambda: service.analyse_skill_gap(99, 1), "delete": lambda: service.delete_course(99),
            "seats": lambda: service.get_available_seats(99),
        }
        for name, call in calls.items():
            with self.subTest(name=name), self.assertRaises(RecordNotFoundError):
                call()

    def test_missing_course_is_reported_for_valid_employee(self):
        service, *_ = self.make_service(EMPLOYEE_EXISTS)
        with self.assertRaises(RecordNotFoundError):
            service.enrol_employee(1, 99)


class TestInputValidation(ServiceTestCase):
    def test_entities_reject_invalid_values(self):
        invalid = [lambda: Employee(full_name="   "), lambda: Employee(email="not-an-email"),
                   lambda: Employee(hire_date="31-02-2026"), lambda: Employee(role_id="abc"),
                   lambda: Course(capacity=0), lambda: Course(capacity="many"), lambda: Course(start_date="tomorrow"),
                   lambda: Enrolment(status="Finished")]
        for create in invalid:
            with self.assertRaises(InvalidInputError):
                create()

    def test_entities_accept_valid_values(self):
        employee = Employee(full_name=" Asha Rao ", email="asha@example.com", department="HR", hire_date="2025-01-15", role_id="2")
        self.assertEqual((employee.full_name, employee.role_id, str(employee.hire_date)), ("Asha Rao", 2, "2025-01-15"))
        self.assertEqual(Enrolment(status="enrolled").status, "Enrolled")

    def test_required_fields_are_checked_before_saving(self):
        service, cursor, _, _ = self.make_service()
        with self.assertRaises(InvalidInputError):
            service.add_employee(Employee(full_name="Asha Rao"))
        with self.assertRaises(InvalidInputError):
            service.add_course(Course(course_title="Excel Basics"))
        self.assertEqual(cursor.executed, [])

    def test_helper_validators(self):
        self.assertEqual(require_int(" 12 ", "ID"), 12)
        for bad in ("", "  ", "x", "0", "-4", "2.5", None):
            with self.subTest(bad=bad), self.assertRaises(InvalidInputError):
                require_int(bad, "ID")
        self.assertEqual(str(parse_date("2026-12-20")), "2026-12-20")
        for bad in ("20-12-2026", "2026-13-01", ""):
            with self.subTest(bad=bad), self.assertRaises(InvalidInputError):
                parse_date(bad)

    def test_level_gain_and_status_checks_in_service(self):
        service, *_ = self.make_service()
        with self.assertRaises(InvalidInputError):
            service.map_course_skill(1, 1, 5)
        with self.assertRaises(InvalidInputError):
            service.get_employee("abc")


class TestReports(ServiceTestCase):
    def test_r1_skill_gap_report(self):
        columns = ["employee_id", "employee_name", "target_role", "skill_name", "required_level", "current_level",
                   "missing_level", "gap_score"]
        service, cursor, _, _ = self.make_service(
            rule("FROM vw_employee_skill_gap", columns,
                 (7, "Arjun Patel", "Software Developer", "Git", 3, 2, 1, 5),
                 (7, "Arjun Patel", "Software Developer", "Software Testing", 3, 1, 2, 5)))
        rows = service.get_skill_gap_report()
        self.assertEqual([r["skill_name"] for r in rows], ["Git", "Software Testing"])
        self.assertEqual({r["gap_score"] for r in rows}, {5})
        self.assertEqual(rows[1]["missing_level"], 2)
        self.assertNotIn("WHERE", cursor.executed[0][0])

    def test_r1_report_for_one_employee_uses_a_parameter(self):
        service, cursor, _, _ = self.make_service(EMPLOYEE_EXISTS, rule("FROM vw_employee_skill_gap", ["employee_id"], (7,)))
        service.get_skill_gap_report(7)
        self.assertEqual(cursor.executed[-1][1], (7,))
        self.assertIn("WHERE employee_id = ?", cursor.executed[-1][0])

    def test_r2_course_completion_report(self):
        columns = ["course_name", "total_enrolments", "completed_enrolments", "completion_percentage"]
        service, cursor, _, _ = self.make_service(rule("FROM Course c LEFT JOIN Enrolment", columns,
            ("Data Visualization with Power BI", 2, 2, 100.0), ("Python Programming Intermediate", 3, 1, 33.33),
            ("Docker and Containers", 1, 0, 0.0)))
        rows = service.get_course_completion_report()
        self.assertEqual(rows[0], {"course_name": "Data Visualization with Power BI", "total_enrolments": 2,
                                   "completed_enrolments": 2, "completion_percentage": 100.0})
        self.assertEqual([r["completion_percentage"] for r in rows], [100.0, 33.33, 0.0])
        self.assertIn("GROUP BY", cursor.executed[0][0])

    def test_r3_most_required_skills_report(self):
        service, cursor, _, _ = self.make_service(rule("FROM Skill s JOIN RoleSkillRequirement", ["skill_name", "role_count"],
            ("Communication", 5), ("Python", 4), ("SQL", 4), ("Git", 3)))
        rows = service.get_most_required_skills_report()
        self.assertEqual(rows[0], {"skill_name": "Communication", "role_count": 5})
        self.assertEqual([r["role_count"] for r in rows], sorted((r["role_count"] for r in rows), reverse=True))
        self.assertIn("COUNT(DISTINCT", cursor.executed[0][0])


class TestTransactionsAndLogging(ServiceTestCase):
    def test_database_error_rolls_back_and_is_not_logged(self):
        service, cursor, connection, logger = self.make_service(EMPLOYEE_EXISTS, rule("1 AS found FROM Role", ["found"], (1,)))
        original = cursor.execute

        def failing_execute(sql, params=()):
            if sql.startswith("UPDATE Employee"):
                raise pyodbc.IntegrityError("duplicate")
            return original(sql, params)

        cursor.execute = failing_execute
        with self.assertRaises(InvalidInputError):
            service.assign_role(1, 1)
        self.assertEqual(connection.rollbacks, 1)
        self.assertEqual(connection.commits, 0)
        logger.log_activity.assert_not_called()

    def test_successful_operation_is_logged_after_commit(self):
        service, _, connection, logger = self.make_service(
            EMPLOYEE_EXISTS, rule("INSERT INTO Skill", ["skill_id"], (11,)))
        skill = MagicMock()
        skill.skill_name, skill.category = "Kubernetes", "DevOps"
        self.assertEqual(service.add_skill(skill), 11)
        self.assertEqual(connection.commits, 1)
        logger.log_activity.assert_called_once_with("ADD_SKILL", 11, "tester", {"skill_name": "Kubernetes"})


class TestMongoDBLogger(unittest.TestCase):
    def test_activity_document_has_required_fields(self):
        database = MagicMock()
        self.assertTrue(MongoDBLogger(database).log_activity("ENROL_EMPLOYEE", 15, "Asha (Manager)", {"course_id": 4}))
        document = database["activity_log"].insert_one.call_args.args[0]
        self.assertEqual(set(document), {"operation_name", "related_record_id", "performed_by", "timestamp", "details"})
        self.assertEqual((document["operation_name"], document["related_record_id"]), ("ENROL_EMPLOYEE", 15))
        self.assertEqual(document["details"], {"course_id": 4})

    def test_logging_failure_does_not_raise(self):
        from pymongo.errors import ServerSelectionTimeoutError
        database = MagicMock()
        database["activity_log"].insert_one.side_effect = ServerSelectionTimeoutError("down")
        logger = MongoDBLogger(database)
        with self.assertLogs("dao.mongodb_logger", level="WARNING"):
            self.assertFalse(logger.log_activity("ADD_SKILL", 1, "tester"))
        self.assertFalse(logger.log_activity("ADD_SKILL", 2, "tester"))
        self.assertEqual(database["activity_log"].insert_one.call_count, 1)

    def test_find_by_record_and_date_range(self):
        database = MagicMock()
        collection = database["activity_log"]
        collection.find.return_value.sort.return_value.limit.return_value = [{"operation_name": "ADD_SKILL"}]
        logger = MongoDBLogger(database)
        self.assertEqual(logger.find_by_record_id(15), [{"operation_name": "ADD_SKILL"}])
        self.assertEqual(collection.find.call_args.args[0], {"related_record_id": 15})
        logger.find_by_date_range("start", "end")
        self.assertEqual(collection.find.call_args.args[0], {"timestamp": {"$gte": "start", "$lt": "end"}})

    def test_count_by_operation_uses_group_aggregation(self):
        database = MagicMock()
        database["activity_log"].aggregate.return_value = [{"operation_name": "ENROL_EMPLOYEE", "count": 2}]
        self.assertEqual(MongoDBLogger(database).count_by_operation(), [{"operation_name": "ENROL_EMPLOYEE", "count": 2}])
        pipeline = database["activity_log"].aggregate.call_args.args[0]
        self.assertEqual(pipeline[0]["$group"]["_id"], "$operation_name")


class TestConfigReader(unittest.TestCase):
    def write_settings(self, text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".properties", delete=False, encoding="utf-8")
        handle.write(text)
        handle.close()
        self.addCleanup(os.remove, handle.name)
        return handle.name

    def test_placeholder_values_are_rejected(self):
        path = self.write_settings("sql.server=YOUR_SQL_SERVER_NAME\nmongo.uri=YOUR_MONGODB_CONNECTION_URI\n")
        with self.assertRaises(DatabaseConnectionError):
            ConfigReader(path).get_sql_connection_string()
        with self.assertRaises(DatabaseConnectionError):
            ConfigReader(path).get_mongo_settings()

    def test_connection_strings_for_both_authentication_modes(self):
        base = "sql.server=localhost\\SQLEXPRESS\nsql.database=SkillGapDB\nsql.driver=ODBC Driver 18 for SQL Server\n"
        windows = ConfigReader(self.write_settings(base + "sql.auth=windows\n")).get_sql_connection_string()
        self.assertIn("Trusted_Connection=yes", windows)
        self.assertIn("DRIVER={ODBC Driver 18 for SQL Server}", windows)
        sql_login = ConfigReader(self.write_settings(base + "sql.auth=sql\nsql.port=1444\nsql.username=sa\nsql.password=p}1\n"))
        text = sql_login.get_sql_connection_string()
        self.assertIn("SERVER=localhost\\SQLEXPRESS,1444", text)
        self.assertIn("UID=sa;PWD={p}}1}", text)

    def test_missing_file_raises_connection_error(self):
        with self.assertRaises(DatabaseConnectionError):
            ConfigReader("does_not_exist.properties")


class TestMenuNeverCrashes(unittest.TestCase):
    def run_menu(self, service, inputs):
        output = io.StringIO()
        with patch("builtins.input", side_effect=[*inputs, EOFError()]), redirect_stdout(output), \
                patch("main.main_module.DBConnection"), patch("main.main_module.MongoDBConnection"):
            MainModule(service).main()
        return output.getvalue()

    def test_invalid_menu_choices_and_missing_records_are_handled(self):
        service = MagicMock()
        service.get_employee.side_effect = RecordNotFoundError("Employee", 99)
        service.enrol_employee.side_effect = DuplicateEnrolmentError(8, 4)
        inputs = ["Tester", "1", "abc", "", "0", "99",
                  "4", "3", "99", "0",
                  "9", "8", "4",
                  "17"]
        service.get_available_seats.return_value = 1
        text = self.run_menu(service, inputs)
        self.assertIn("Menu choice must be a whole number.", text)
        self.assertIn("Menu choice cannot be empty.", text)
        self.assertIn("Menu choice must be at least 1.", text)
        self.assertIn("Menu choice must be between 1 and 17.", text)
        self.assertIn("Employee '99' was not found.", text)
        self.assertIn("Employee 8 is already enrolled in course 4.", text)
        self.assertIn("Thank you for using the platform.", text)

    def test_menu_stops_cleanly_when_input_ends(self):
        text = self.run_menu(MagicMock(), ["Tester", "1"])
        self.assertIn("Thank you for using the platform.", text)

    def test_unexpected_error_does_not_crash_the_menu(self):
        service = MagicMock()
        service.get_all_roles.side_effect = RuntimeError("boom")
        text = self.run_menu(service, ["Tester", "1", "1", "2", "0", "17"])
        self.assertIn("Unexpected problem: boom", text)


if __name__ == "__main__":
    unittest.main()
