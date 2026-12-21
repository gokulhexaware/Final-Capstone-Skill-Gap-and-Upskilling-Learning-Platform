USE SkillGapDB;
GO

DELETE FROM Enrolment;
DELETE FROM CourseSkill;
DELETE FROM EmployeeSkill;
DELETE FROM RoleSkillRequirement;
DELETE FROM Course;
DELETE FROM Employee;
DELETE FROM Skill;
DELETE FROM Role;
GO

SET IDENTITY_INSERT Role ON;
INSERT INTO Role (role_id, role_name, description) VALUES
(1, 'Software Developer', 'Designs and builds application features'),
(2, 'Data Analyst', 'Turns business data into reports and insights'),
(3, 'QA Engineer', 'Plans and runs software tests'),
(4, 'DevOps Engineer', 'Automates build, deployment and infrastructure'),
(5, 'Project Manager', 'Plans and delivers projects with stakeholders'),
(6, 'Business Analyst', 'Gathers requirements and models business processes');
SET IDENTITY_INSERT Role OFF;

SET IDENTITY_INSERT Skill ON;
INSERT INTO Skill (skill_id, skill_name, category) VALUES
(1, 'Python', 'Programming'),
(2, 'SQL', 'Database'),
(3, 'Java', 'Programming'),
(4, 'Data Visualization', 'Analytics'),
(5, 'Software Testing', 'Quality'),
(6, 'Git', 'Tools'),
(7, 'Docker', 'DevOps'),
(8, 'Communication', 'Soft Skills'),
(9, 'Project Planning', 'Management'),
(10, 'Cloud Computing', 'DevOps');
SET IDENTITY_INSERT Skill OFF;

SET IDENTITY_INSERT Employee ON;
INSERT INTO Employee (employee_id, full_name, email, department, hire_date, role_id) VALUES
(1, 'Aarav Sharma', 'aarav.sharma@example.com', 'Engineering', '2022-03-14', 1),
(2, 'Priya Nair', 'priya.nair@example.com', 'Analytics', '2021-07-01', 2),
(3, 'Rohan Mehta', 'rohan.mehta@example.com', 'Quality Assurance', '2023-01-09', 3),
(4, 'Sneha Iyer', 'sneha.iyer@example.com', 'Engineering', '2020-11-23', 4),
(5, 'Karthik Raman', 'karthik.raman@example.com', 'Operations', '2019-05-06', 5),
(6, 'Divya Menon', 'divya.menon@example.com', 'Analytics', '2022-09-19', 6),
(7, 'Arjun Patel', 'arjun.patel@example.com', 'Engineering', '2024-02-12', 1),
(8, 'Meera Krishnan', 'meera.krishnan@example.com', 'Engineering', '2023-06-05', 4);
SET IDENTITY_INSERT Employee OFF;

INSERT INTO RoleSkillRequirement (role_id, skill_id, required_level) VALUES
(1, 1, 4), (1, 2, 3), (1, 6, 3), (1, 5, 3), (1, 8, 3),
(2, 1, 3), (2, 2, 4), (2, 4, 4), (2, 8, 3),
(3, 5, 4), (3, 2, 3), (3, 1, 3), (3, 6, 2), (3, 8, 3),
(4, 7, 4), (4, 10, 4), (4, 6, 4), (4, 1, 3),
(5, 9, 4), (5, 8, 5),
(6, 2, 3), (6, 4, 3), (6, 8, 4), (6, 9, 3);

INSERT INTO EmployeeSkill (employee_id, skill_id, skill_level) VALUES
(1, 1, 4), (1, 2, 2), (1, 3, 3), (1, 5, 2), (1, 6, 3), (1, 8, 3),
(2, 1, 3), (2, 2, 4), (2, 4, 3), (2, 8, 4),
(3, 1, 2), (3, 2, 2), (3, 5, 3), (3, 6, 2), (3, 8, 3),
(4, 1, 3), (4, 6, 4), (4, 7, 3), (4, 10, 2),
(5, 8, 4), (5, 9, 3),
(6, 2, 3), (6, 4, 2), (6, 8, 4), (6, 9, 2),
(7, 1, 3), (7, 2, 2), (7, 5, 1), (7, 6, 2), (7, 8, 3),
(8, 1, 2), (8, 6, 3), (8, 7, 1);

SET IDENTITY_INSERT Course ON;
INSERT INTO Course (course_id, course_title, description, duration_hours, capacity, start_date) VALUES
(1, 'Python Programming Intermediate', 'Functions, OOP and file handling in Python', 24, 4, '2027-01-12'),
(2, 'Advanced SQL for Analysts', 'Joins, window functions and query tuning', 20, 3, '2027-01-19'),
(3, 'Software Testing Fundamentals', 'Test design, unit testing and defect tracking', 16, 5, '2027-01-26'),
(4, 'Docker and Containers', 'Images, containers and compose basics', 12, 3, '2027-02-02'),
(5, 'Data Visualization with Power BI', 'Dashboards and storytelling with data', 18, 4, '2027-02-09'),
(6, 'Effective Communication at Work', 'Writing, presenting and stakeholder updates', 8, 6, '2027-02-16'),
(7, 'Project Planning Essentials', 'Scope, schedule and risk planning', 14, 4, '2027-02-23'),
(8, 'Cloud Fundamentals', 'Core cloud services and deployment models', 16, 4, '2027-03-02');
SET IDENTITY_INSERT Course OFF;

INSERT INTO CourseSkill (course_id, skill_id, level_gain) VALUES
(1, 1, 1),
(2, 2, 1),
(3, 5, 2),
(4, 7, 2), (4, 6, 1),
(5, 4, 1), (5, 2, 1),
(6, 8, 1),
(7, 9, 1), (7, 8, 1),
(8, 10, 2), (8, 7, 1);

SET IDENTITY_INSERT Enrolment ON;
INSERT INTO Enrolment (enrolment_id, employee_id, course_id, status, enrolled_on, completed_on) VALUES
(1, 4, 4, 'Enrolled', '2026-11-02 09:15', NULL),
(2, 1, 2, 'Enrolled', '2026-11-03 10:00', NULL),
(3, 3, 2, 'Enrolled', '2026-11-03 11:30', NULL),
(4, 6, 2, 'Enrolled', '2026-11-04 09:45', NULL),
(5, 2, 2, 'Waitlisted', '2026-11-05 14:20', NULL),
(6, 5, 7, 'Completed', '2026-09-01 10:00', '2026-09-25'),
(7, 6, 7, 'Enrolled', '2026-11-06 08:50', NULL),
(8, 2, 5, 'Completed', '2026-09-10 09:00', '2026-10-05'),
(9, 6, 5, 'Completed', '2026-09-10 09:30', '2026-10-05'),
(10, 3, 3, 'Completed', '2026-08-18 10:10', '2026-09-12'),
(11, 1, 3, 'Enrolled', '2026-11-08 13:00', NULL),
(12, 1, 1, 'Completed', '2026-08-20 09:00', '2026-09-20'),
(13, 7, 1, 'Enrolled', '2026-11-09 10:25', NULL),
(14, 8, 6, 'Dropped', '2026-10-01 11:00', NULL),
(15, 4, 8, 'Enrolled', '2026-11-10 15:05', NULL),
(16, 5, 6, 'Completed', '2026-08-25 09:30', '2026-09-05'),
(17, 2, 6, 'Completed', '2026-08-25 09:45', '2026-09-05'),
(18, 8, 1, 'Enrolled', '2026-11-11 16:40', NULL);
SET IDENTITY_INSERT Enrolment OFF;
GO
