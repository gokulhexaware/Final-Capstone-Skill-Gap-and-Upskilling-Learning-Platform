IF DB_ID('SkillGapDB') IS NULL
    CREATE DATABASE SkillGapDB;
GO
USE SkillGapDB;
GO

DROP VIEW IF EXISTS vw_employee_skill_gap;
DROP TABLE IF EXISTS Enrolment;
DROP TABLE IF EXISTS CourseSkill;
DROP TABLE IF EXISTS EmployeeSkill;
DROP TABLE IF EXISTS RoleSkillRequirement;
DROP TABLE IF EXISTS Course;
DROP TABLE IF EXISTS Employee;
DROP TABLE IF EXISTS Skill;
DROP TABLE IF EXISTS Role;
GO

CREATE TABLE Role (
    role_id     INT IDENTITY(1,1) NOT NULL,
    role_name   NVARCHAR(100) NOT NULL,
    description NVARCHAR(255) NULL,
    CONSTRAINT PK_Role PRIMARY KEY (role_id),
    CONSTRAINT UQ_Role_Name UNIQUE (role_name)
);

CREATE TABLE Skill (
    skill_id   INT IDENTITY(1,1) NOT NULL,
    skill_name NVARCHAR(100) NOT NULL,
    category   NVARCHAR(50) NULL,
    CONSTRAINT PK_Skill PRIMARY KEY (skill_id),
    CONSTRAINT UQ_Skill_Name UNIQUE (skill_name)
);

CREATE TABLE Employee (
    employee_id INT IDENTITY(1,1) NOT NULL,
    full_name   NVARCHAR(100) NOT NULL,
    email       NVARCHAR(150) NOT NULL,
    department  NVARCHAR(100) NOT NULL,
    hire_date   DATE NOT NULL,
    role_id     INT NULL,
    CONSTRAINT PK_Employee PRIMARY KEY (employee_id),
    CONSTRAINT UQ_Employee_Email UNIQUE (email),
    CONSTRAINT CK_Employee_Email CHECK (email LIKE '_%@_%._%'),
    CONSTRAINT FK_Employee_Role FOREIGN KEY (role_id) REFERENCES Role (role_id)
);

CREATE TABLE RoleSkillRequirement (
    role_id        INT NOT NULL,
    skill_id       INT NOT NULL,
    required_level TINYINT NOT NULL,
    CONSTRAINT PK_RoleSkillRequirement PRIMARY KEY (role_id, skill_id),
    CONSTRAINT CK_RoleSkillRequirement_Level CHECK (required_level BETWEEN 1 AND 5),
    CONSTRAINT FK_RoleSkillRequirement_Role FOREIGN KEY (role_id) REFERENCES Role (role_id) ON DELETE CASCADE,
    CONSTRAINT FK_RoleSkillRequirement_Skill FOREIGN KEY (skill_id) REFERENCES Skill (skill_id)
);

CREATE TABLE EmployeeSkill (
    employee_id  INT NOT NULL,
    skill_id     INT NOT NULL,
    skill_level  TINYINT NOT NULL,
    last_updated DATETIME2 NOT NULL CONSTRAINT DF_EmployeeSkill_Updated DEFAULT SYSDATETIME(),
    CONSTRAINT PK_EmployeeSkill PRIMARY KEY (employee_id, skill_id),
    CONSTRAINT CK_EmployeeSkill_Level CHECK (skill_level BETWEEN 1 AND 5),
    CONSTRAINT FK_EmployeeSkill_Employee FOREIGN KEY (employee_id) REFERENCES Employee (employee_id) ON DELETE CASCADE,
    CONSTRAINT FK_EmployeeSkill_Skill FOREIGN KEY (skill_id) REFERENCES Skill (skill_id)
);

CREATE TABLE Course (
    course_id      INT IDENTITY(1,1) NOT NULL,
    course_title   NVARCHAR(150) NOT NULL,
    description    NVARCHAR(255) NULL,
    duration_hours INT NOT NULL,
    capacity       INT NOT NULL,
    start_date     DATE NULL,
    CONSTRAINT PK_Course PRIMARY KEY (course_id),
    CONSTRAINT UQ_Course_Title UNIQUE (course_title),
    CONSTRAINT CK_Course_Duration CHECK (duration_hours > 0),
    CONSTRAINT CK_Course_Capacity CHECK (capacity > 0)
);

CREATE TABLE CourseSkill (
    course_id  INT NOT NULL,
    skill_id   INT NOT NULL,
    level_gain TINYINT NOT NULL CONSTRAINT DF_CourseSkill_Gain DEFAULT 1,
    CONSTRAINT PK_CourseSkill PRIMARY KEY (course_id, skill_id),
    CONSTRAINT CK_CourseSkill_Gain CHECK (level_gain BETWEEN 1 AND 4),
    CONSTRAINT FK_CourseSkill_Course FOREIGN KEY (course_id) REFERENCES Course (course_id) ON DELETE CASCADE,
    CONSTRAINT FK_CourseSkill_Skill FOREIGN KEY (skill_id) REFERENCES Skill (skill_id)
);

CREATE TABLE Enrolment (
    enrolment_id INT IDENTITY(1,1) NOT NULL,
    employee_id  INT NOT NULL,
    course_id    INT NOT NULL,
    status       NVARCHAR(12) NOT NULL CONSTRAINT DF_Enrolment_Status DEFAULT 'Waitlisted',
    enrolled_on  DATETIME2 NOT NULL CONSTRAINT DF_Enrolment_Date DEFAULT SYSDATETIME(),
    completed_on DATE NULL,
    CONSTRAINT PK_Enrolment PRIMARY KEY (enrolment_id),
    CONSTRAINT UQ_Enrolment_Employee_Course UNIQUE (employee_id, course_id),
    CONSTRAINT CK_Enrolment_Status CHECK (status IN ('Waitlisted', 'Enrolled', 'Completed', 'Dropped')),
    CONSTRAINT CK_Enrolment_Completed CHECK (
        (status = 'Completed' AND completed_on IS NOT NULL) OR (status <> 'Completed' AND completed_on IS NULL)),
    CONSTRAINT FK_Enrolment_Employee FOREIGN KEY (employee_id) REFERENCES Employee (employee_id),
    CONSTRAINT FK_Enrolment_Course FOREIGN KEY (course_id) REFERENCES Course (course_id)
);

CREATE INDEX IX_Enrolment_Course_Status ON Enrolment (course_id, status);
CREATE INDEX IX_Employee_Role ON Employee (role_id);
GO

CREATE OR ALTER VIEW vw_employee_skill_gap AS
SELECT e.employee_id,
       e.full_name AS employee_name,
       r.role_name AS target_role,
       s.skill_id,
       s.skill_name,
       rsr.required_level,
       ISNULL(es.skill_level, 0) AS current_level,
       CASE WHEN rsr.required_level > ISNULL(es.skill_level, 0)
            THEN rsr.required_level - ISNULL(es.skill_level, 0) ELSE 0 END AS missing_level,
       SUM(CASE WHEN rsr.required_level > ISNULL(es.skill_level, 0)
                THEN rsr.required_level - ISNULL(es.skill_level, 0) ELSE 0 END)
           OVER (PARTITION BY e.employee_id) AS gap_score
FROM Employee e
JOIN Role r ON r.role_id = e.role_id
JOIN RoleSkillRequirement rsr ON rsr.role_id = r.role_id
JOIN Skill s ON s.skill_id = rsr.skill_id
LEFT JOIN EmployeeSkill es ON es.employee_id = e.employee_id AND es.skill_id = s.skill_id;
GO
