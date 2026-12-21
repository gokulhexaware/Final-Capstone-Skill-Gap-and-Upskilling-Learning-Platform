USE SkillGapDB;
GO

-- R1: skill gap per employee (detail rows, using the view)
SELECT employee_name, target_role, skill_name, required_level, current_level, missing_level, gap_score
FROM vw_employee_skill_gap
ORDER BY employee_name, skill_name;
GO

-- R1: overall gap score per employee
SELECT employee_name, target_role, MAX(gap_score) AS gap_score, COUNT(CASE WHEN missing_level > 0 THEN 1 END) AS skills_to_improve
FROM vw_employee_skill_gap
GROUP BY employee_id, employee_name, target_role
ORDER BY gap_score DESC, employee_name;
GO

-- R2: course completion rate
SELECT c.course_title AS course_name,
       COUNT(en.enrolment_id) AS total_enrolments,
       SUM(CASE WHEN en.status = 'Completed' THEN 1 ELSE 0 END) AS completed_enrolments,
       CAST(CASE WHEN COUNT(en.enrolment_id) = 0 THEN 0
                 ELSE 100.0 * SUM(CASE WHEN en.status = 'Completed' THEN 1 ELSE 0 END) / COUNT(en.enrolment_id)
            END AS DECIMAL(5, 2)) AS completion_percentage
FROM Course c
LEFT JOIN Enrolment en ON en.course_id = c.course_id
GROUP BY c.course_id, c.course_title
ORDER BY completion_percentage DESC, c.course_title;
GO

-- R3: skills most required across roles
SELECT s.skill_name, COUNT(DISTINCT rsr.role_id) AS role_count
FROM Skill s
JOIN RoleSkillRequirement rsr ON rsr.skill_id = s.skill_id
GROUP BY s.skill_id, s.skill_name
ORDER BY role_count DESC, s.skill_name;
GO

-- Seat availability per course (Enrolled and Completed enrolments hold a seat)
SELECT c.course_id, c.course_title, c.capacity,
       SUM(CASE WHEN en.status IN ('Enrolled', 'Completed') THEN 1 ELSE 0 END) AS seats_taken,
       c.capacity - SUM(CASE WHEN en.status IN ('Enrolled', 'Completed') THEN 1 ELSE 0 END) AS seats_free,
       SUM(CASE WHEN en.status = 'Waitlisted' THEN 1 ELSE 0 END) AS waitlisted
FROM Course c
LEFT JOIN Enrolment en ON en.course_id = c.course_id
GROUP BY c.course_id, c.course_title, c.capacity
ORDER BY c.course_id;
GO

-- Multi-table transaction: complete an enrolment and raise the related skill levels.
-- Set @commit_changes to 1 to keep the changes. With 0 the script shows the result and rolls back.
DECLARE @enrolment_id INT = 13;
DECLARE @commit_changes BIT = 0;
DECLARE @employee_id INT, @course_id INT;
BEGIN TRY
    BEGIN TRANSACTION;

    SELECT @employee_id = employee_id, @course_id = course_id
    FROM Enrolment WITH (UPDLOCK)
    WHERE enrolment_id = @enrolment_id AND status = 'Enrolled';

    IF @employee_id IS NULL
        THROW 50001, 'Enrolment not found or not in Enrolled status.', 1;

    UPDATE Enrolment
    SET status = 'Completed', completed_on = CAST(SYSDATETIME() AS DATE)
    WHERE enrolment_id = @enrolment_id;

    UPDATE es
    SET skill_level = CASE WHEN es.skill_level + cs.level_gain > 5 THEN 5 ELSE es.skill_level + cs.level_gain END,
        last_updated = SYSDATETIME()
    FROM EmployeeSkill es
    JOIN CourseSkill cs ON cs.skill_id = es.skill_id
    WHERE es.employee_id = @employee_id AND cs.course_id = @course_id;

    INSERT INTO EmployeeSkill (employee_id, skill_id, skill_level)
    SELECT @employee_id, cs.skill_id, CASE WHEN cs.level_gain > 5 THEN 5 ELSE cs.level_gain END
    FROM CourseSkill cs
    WHERE cs.course_id = @course_id
      AND NOT EXISTS (SELECT 1 FROM EmployeeSkill es WHERE es.employee_id = @employee_id AND es.skill_id = cs.skill_id);

    SELECT s.skill_name, es.skill_level
    FROM EmployeeSkill es
    JOIN Skill s ON s.skill_id = es.skill_id
    WHERE es.employee_id = @employee_id
    ORDER BY s.skill_name;

    IF @commit_changes = 1
        COMMIT TRANSACTION;
    ELSE
        ROLLBACK TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0
        ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
