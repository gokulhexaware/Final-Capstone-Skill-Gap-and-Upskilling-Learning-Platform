# Skill-Gap and Upskilling Learning Platform

## 1. Project Overview
A menu-driven Python console application for the Hexaware final capstone. A learning team defines roles and the skills each role needs, records employee skill levels, offers courses mapped to skills, and tracks enrolments and completions. Relational data lives in **Microsoft SQL Server**; every successful business operation is also written to a **MongoDB** activity log.

Actors: Employee, Manager, L&D Admin. The program asks for your name and actor at start-up and stores them as `performed_by` in the activity log. Access control per actor is not enforced (the case study does not require it).

## 2. Problem Statement
Organisations cannot see which skills their people lack for the roles they need, so training is generic. This platform shows the gap between an employee and a target role and links that gap to courses that close it.

## 3. Objectives
- Design a normalised (3NF) SQL Server schema with junction tables.
- Build a layered, object-oriented console application (entity, dao, exception, util, main, tests).
- Enforce four business rules with user-defined exceptions.
- Keep an activity log in MongoDB with insert, find and aggregation operations.
- Verify behaviour with unit tests.

## 4. Functional Requirements
| Ref | Requirement | Menu option |
|-----|-------------|-------------|
| FR1 | Maintain skills, roles and required skill levels | 1, 2, 3 |
| FR2 | Maintain employees and their skill levels | 4, 5 |
| FR3 | Skill-gap analysis for employee and target role | 6 |
| FR4 | Courses, course-skill mapping, enrolment with seat limit and waitlist | 7, 8, 9, 10, 11 |
| FR5 | Course completion and skill-level increase | 12 |
| R1-R3 | Reports | 13, 14, 15 |
| Mongo | Activity logs | 16 |

## 5. Technology Stack
Python 3.13, VS Code, Windows, Microsoft SQL Server (T-SQL) with `pyodbc`, MongoDB with `pymongo`, `unittest`.

## 6. Architecture
```
main  ->  dao (service interface + implementation + MongoDB logger)  ->  util (config, connections, validators)
            |                                                              |
          entity  ----------------------------------------------------->  exception
```
- `entity/`: data classes with private attributes, properties and field validation. No database code.
- `dao/service_interface.py`: abstract base class (`abc.ABC`) for all operations.
- `dao/service_implementation.py`: pyodbc implementation, parameterised SQL, transactions, business rules.
- `dao/mongodb_logger.py`: all MongoDB code.
- `util/`: property reader, SQL Server connection (static connection), MongoDB helper, validators.
- `main/main_module.py`: `MainModule` class, menu loop, input validation, exception handling.

## 7. Folder Structure
```
SkillGapPlatform/
├── entity/        employee.py role.py skill.py course.py enrolment.py
├── dao/           service_interface.py service_implementation.py mongodb_logger.py
├── exception/     custom_exceptions.py
├── util/          config_reader.py db_connection.py mongodb_connection.py validators.py
├── main/          main_module.py
├── tests/         test_platform.py
├── database/      create_tables.sql sample_data.sql reports.sql er_diagram.mmd
├── db.properties
├── requirements.txt
└── README.md
```
Every package folder has an `__init__.py` that exports the package's public classes. `util/validators.py` is an extra file shared by the entity and service layers.

## 8. ER Diagram
```mermaid
erDiagram
    ROLE |o--o{ EMPLOYEE : "assigned to"
    ROLE ||--o{ ROLE_SKILL_REQUIREMENT : requires
    SKILL ||--o{ ROLE_SKILL_REQUIREMENT : "required by"
    EMPLOYEE ||--o{ EMPLOYEE_SKILL : has
    SKILL ||--o{ EMPLOYEE_SKILL : "held by"
    COURSE ||--o{ COURSE_SKILL : teaches
    SKILL ||--o{ COURSE_SKILL : "taught by"
    EMPLOYEE ||--o{ ENROLMENT : makes
    COURSE ||--o{ ENROLMENT : receives

    ROLE {
        int role_id PK
        nvarchar role_name UK
        nvarchar description
    }
    SKILL {
        int skill_id PK
        nvarchar skill_name UK
        nvarchar category
    }
    EMPLOYEE {
        int employee_id PK
        nvarchar full_name
        nvarchar email UK
        nvarchar department
        date hire_date
        int role_id FK
    }
    ROLE_SKILL_REQUIREMENT {
        int role_id PK, FK
        int skill_id PK, FK
        tinyint required_level
    }
    EMPLOYEE_SKILL {
        int employee_id PK, FK
        int skill_id PK, FK
        tinyint skill_level
        datetime2 last_updated
    }
    COURSE {
        int course_id PK
        nvarchar course_title UK
        nvarchar description
        int duration_hours
        int capacity
        date start_date
    }
    COURSE_SKILL {
        int course_id PK, FK
        int skill_id PK, FK
        tinyint level_gain
    }
    ENROLMENT {
        int enrolment_id PK
        int employee_id FK
        int course_id FK
        nvarchar status
        datetime2 enrolled_on
        date completed_on
    }
```
SQL table names: `Role`, `Skill`, `Employee`, `RoleSkillRequirement`, `EmployeeSkill`, `Course`, `CourseSkill`, `Enrolment`. The view `vw_employee_skill_gap` supports report R1.

## 9. Database Relationships
- Role to Employee: one-to-many (`Employee.role_id`, optional).
- Role to Skill: many-to-many through `RoleSkillRequirement` (required level 1-5).
- Employee to Skill: many-to-many through `EmployeeSkill` (level 1-5).
- Course to Skill: many-to-many through `CourseSkill` (`level_gain` 1-4).
- Employee to Course: many-to-many through `Enrolment`, which also carries the status. `UNIQUE (employee_id, course_id)` prevents duplicate enrolment.
- Junction tables use composite primary keys. Deleting a role, employee or course removes its junction rows; deleting a skill that is still in use is refused.
- CHECK constraints: skill levels 1-5, positive capacity and duration, valid status, `completed_on` set only when the status is Completed.

## 10. Business Rules
| Rule | Where it is enforced |
|------|----------------------|
| BR1 Course capacity | `enrol_employee` locks the course row, counts seats, and stores `Waitlisted` when full. A waitlisted enrolment can become `Enrolled` manually only if a seat is free (`CourseFullError`). |
| BR2 Duplicate enrolment | `DuplicateEnrolmentError`, plus the SQL `UNIQUE` constraint. |
| BR3 Skill increase only by completion | `update_employee_skill` rejects any increase (`SkillIncreaseNotAllowedError`). Only `complete_course` raises levels. Initial records can be created with `add_employee_skill`. |
| BR4 Levels 1-5 | `validate_skill_level` in Python (`InvalidSkillLevelError`) and `CHECK` constraints in SQL Server. |

Enrolment lifecycle: `Waitlisted -> Enrolled | Dropped`, `Enrolled -> Completed | Dropped`. `Completed` and `Dropped` are final; other moves raise `InvalidStatusTransitionError`. When an `Enrolled` employee drops, the earliest waitlisted employee is promoted automatically in the same transaction.

### Assumptions
- Seats are taken by `Enrolled` and `Completed` enrolments (a completed place stays part of that cohort).
- An employee's assigned role is used as the target role in report R1. Menu option 6 lets you choose any target role.
- Completing a course raises each mapped skill by its `level_gain`, capped at 5. If the employee has no record for that skill, one is created at that gain.
- Lowering a skill level (a correction) is allowed; raising it directly is not.
- A dropped employee cannot enrol again in the same course because of the unique constraint.
- R2 counts every enrolment row (including waitlisted and dropped) as a total enrolment.
- Activity-log record IDs are the ID of the main record of that operation (enrolment ID for enrolment operations, employee ID for employee operations, and so on).

### AI assistance
This project was developed with the help of an AI assistant (Claude). I have reviewed the code and can explain every part of it.

## 11. MongoDB Activity Logging
Collection `activity_log`. One document is written after each successful operation (after the SQL commit):
```json
{
  "operation_name": "WAITLIST_EMPLOYEE",
  "related_record_id": 21,
  "performed_by": "Gokul (L&D Admin)",
  "timestamp": "2026-12-20T12:19:15Z",
  "details": {"employee_id": 7, "course_id": 4, "status": "Waitlisted"}
}
```
Failed operations (duplicate enrolment, rule violations, database errors) are rolled back and never logged. If MongoDB is not reachable the application keeps working, shows one warning, and switches logging off for the session. Menu 16 supports find by record ID, find by date range, latest 20 logs, and counts per operation using an aggregation (`$group`).

## 12. Application Features
Main menu: 1 roles, 2 skills, 3 role-skill requirements, 4 employees, 5 employee skills, 6 skill-gap analysis, 7 courses, 8 course-skill mapping, 9 enrol, 10 view enrolments, 11 update enrolment status, 12 complete course, 13 R1, 14 R2, 15 R3, 16 MongoDB logs, 17 Exit. Invalid numbers, empty input, bad dates, bad levels, bad statuses, unknown IDs and rule violations all show a message and return to the menu.

## 13. Installation Requirements
- Windows 10/11, Python 3.13, VS Code (with the Python extension)
- SQL Server (Express is fine) and SSMS, Azure Data Studio or the VS Code SQL Server extension
- Microsoft ODBC Driver 18 (or 17) for SQL Server
- MongoDB Community Server running locally (or a MongoDB Atlas URI)

## 14. Setup (PowerShell, from the project root)
```powershell
cd path\to\SkillGapPlatform
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
If script execution is blocked: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.

Check the installed ODBC driver name:
```powershell
Get-OdbcDriver | Where-Object Name -like "*SQL Server*" | Select-Object Name
```

## 15. SQL Server Setup and Script Order
Run in this order (SSMS / Azure Data Studio, or `sqlcmd`):
1. `database/create_tables.sql` creates database `SkillGapDB`, the eight tables, indexes and the view. It drops existing project tables first, so it can be re-run.
2. `database/sample_data.sql` loads the sample data. It clears the tables first, so it can also be re-run to reset the demo.
3. `database/reports.sql` runs the three reports and a commit/rollback transaction example (it rolls back by default).

```powershell
sqlcmd -S localhost -E -i database\create_tables.sql
sqlcmd -S localhost -E -i database\sample_data.sql
sqlcmd -S localhost -E -i database\reports.sql
```
To use another database name, change the `SkillGapDB` lines at the top of the three scripts and `sql.database` in `db.properties`.

Sample data: 6 roles, 10 skills, 8 employees, 8 courses, 24 role requirements, 33 employee skills, 12 course-skill rows and 18 enrolments.

## 16. MongoDB Setup
Install MongoDB Community Server and make sure the service is running. The database and collection are created automatically on the first log. Local URI: `mongodb://localhost:27017`.

## 17. Configuration (`db.properties`)
`db.properties` is already filled with standard local defaults, so a default local install works without edits:
| Key | Default | Change it when |
|-----|---------|----------------|
| `sql.server` | `localhost` | your instance is named, e.g. `localhost\SQLEXPRESS` |
| `sql.port` | empty | you use a non-default port |
| `sql.database` | `SkillGapDB` | you renamed the database in the SQL scripts |
| `sql.driver` | `ODBC Driver 18 for SQL Server` | `Get-OdbcDriver` shows only Driver 17 |
| `sql.auth` | `windows` | you log in with a SQL login (`sql`, then fill username and password) |
| `mongo.uri` | `mongodb://localhost:27017` | MongoDB runs elsewhere or you use Atlas |
| `mongo.database` | `skillgap_activity` | you want another database name |

Values beginning with `YOUR_` are treated as unset and the program names the key to fix. Do not commit real passwords to a public repository.

## 18. Running the Application
```powershell
python -m main.main_module
```

## 19. Unit Testing
```powershell
python -m unittest discover -s tests -t . -v
```
The tests use a fake database cursor and a mocked MongoDB, so they need no running servers and can run in any order. They cover BR1-BR4, the enrolment lifecycle, gap calculation with several value sets, not-found exceptions, input validation, reports R1-R3 (result mapping and query shape), transaction rollback, the MongoDB logger, configuration reading and menu robustness (51 tests). Because the database is faked, the SQL statements themselves must be verified against SQL Server by running the application (see the demo scenarios).

## 20. Sample Console Output (illustrative, from the sample data)
```
Skill gap: Arjun Patel -> Software Developer
Skill            | Required | Current | Missing
-----------------+----------+---------+--------
Communication    | 3        | 3       | 0
Git              | 3        | 2       | 1
Python           | 4        | 3       | 1
SQL              | 3        | 2       | 1
Software Testing | 3        | 1       | 2
Gap score: 5
Skills that need improvement:
  Software Testing (missing 2): [3] Software Testing Fundamentals (+2 level, 3 free)
```
```
Error: Employee 8 is already enrolled in course 4.
Error: Course 2 is full, so no seat can be given.
Error: Status must be one of: Waitlisted, Enrolled, Completed, Dropped.
```

## 21. Report Descriptions
- **R1 Skill gap per employee** (menu 13): employee, target role, skill, required, current, missing level and overall gap score, from the view `vw_employee_skill_gap`.
- **R2 Course completion rate** (menu 14): course, total enrolments, completed enrolments, completion percentage (`LEFT JOIN`, `GROUP BY`, `SUM`, `COUNT`).
- **R3 Most-required skills** (menu 15): skill and the number of roles requiring it, most required first (`JOIN`, `GROUP BY`, `COUNT DISTINCT`).

## 22. Demo Scenarios
After running `sample_data.sql`, start the app and enter your name and actor.

**A1 Capacity and duplicate enrolment** (course 4, Docker and Containers: capacity 3, 1 seat taken)
1. Menu 7 > View one course > `4` shows 2 free seats.
2. Menu 9: employee `8`, course `4`: Enrolled.
3. Menu 9: employee `1`, course `4`: Enrolled (course now full).
4. Menu 9: employee `7`, course `4`: added to the waitlist.
5. Menu 9: employee `8`, course `4` again: `DuplicateEnrolmentError` message.
6. Menu 16 > logs by record ID using the waitlisted enrolment ID, or menu 16 > counts per operation.
7. Optional: menu 11, drop employee 1's enrolment; employee 7 is promoted automatically.

**A2 Skill-gap reduction** (employee 7, Arjun Patel, role 1, Software Developer)
1. Menu 6: employee `7`, press Enter for the assigned role. Gap score is 5 and Software Testing is missing 2 levels.
2. The suggestion line shows course 3, Software Testing Fundamentals.
3. Menu 9: employee `7`, course `3`: Enrolled; note the enrolment ID.
4. Menu 12: enter that enrolment ID. Software Testing goes from 1 to 3.
5. Menu 6 again: the gap score is now 3.

Run `sample_data.sql` again to reset the data between demos.

## 23. Known Limits
- The application was not run against a live SQL Server or MongoDB while it was written; the first run on your machine is the real integration test.
- Menu access is not restricted by actor.

## 24. Conclusion
The platform covers FR1-FR5, the three reports, the four business rules, the enrolment lifecycle with automatic waitlist promotion, and MongoDB activity logging, in a layered structure with unit tests and separate SQL scripts.
