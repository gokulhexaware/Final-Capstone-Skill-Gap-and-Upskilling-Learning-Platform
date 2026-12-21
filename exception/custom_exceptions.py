class SkillGapPlatformError(Exception):
    pass


class DuplicateEnrolmentError(SkillGapPlatformError):
    def __init__(self, employee_id, course_id):
        super().__init__(f"Employee {employee_id} is already enrolled in course {course_id}.")


class CourseFullError(SkillGapPlatformError):
    def __init__(self, course_id):
        super().__init__(f"Course {course_id} is full, so no seat can be given.")


class InvalidSkillLevelError(SkillGapPlatformError):
    def __init__(self, level):
        super().__init__(f"Skill level must be a whole number from 1 to 5 (received: {level}).")


class SkillIncreaseNotAllowedError(SkillGapPlatformError):
    def __init__(self, current_level, requested_level):
        super().__init__(
            f"Skill level cannot be raised from {current_level} to {requested_level} directly. "
            "It increases only when a related course is completed.")


class InvalidCourseCompletionError(SkillGapPlatformError):
    pass


class RecordNotFoundError(SkillGapPlatformError):
    def __init__(self, record_type, record_id):
        super().__init__(f"{record_type} '{record_id}' was not found.")


class InvalidInputError(SkillGapPlatformError):
    pass


class InvalidStatusTransitionError(SkillGapPlatformError):
    def __init__(self, current_status, new_status):
        super().__init__(f"An enrolment cannot move from {current_status} to {new_status}.")


class DatabaseConnectionError(SkillGapPlatformError):
    pass


class DatabaseOperationError(SkillGapPlatformError):
    pass
