from abc import ABC, abstractmethod


class ServiceInterface(ABC):
    # FR1 - skills and roles
    @abstractmethod
    def add_skill(self, skill): pass

    @abstractmethod
    def get_skill(self, skill_id): pass

    @abstractmethod
    def get_all_skills(self): pass

    @abstractmethod
    def update_skill(self, skill): pass

    @abstractmethod
    def delete_skill(self, skill_id): pass

    @abstractmethod
    def add_role(self, role): pass

    @abstractmethod
    def get_role(self, role_id): pass

    @abstractmethod
    def get_all_roles(self): pass

    @abstractmethod
    def update_role(self, role): pass

    @abstractmethod
    def delete_role(self, role_id): pass

    @abstractmethod
    def set_role_skill_requirement(self, role_id, skill_id, required_level): pass

    @abstractmethod
    def get_role_requirements(self, role_id): pass

    @abstractmethod
    def remove_role_skill_requirement(self, role_id, skill_id): pass

    # FR2 - employees and employee skills
    @abstractmethod
    def add_employee(self, employee): pass

    @abstractmethod
    def get_employee(self, employee_id): pass

    @abstractmethod
    def get_all_employees(self): pass

    @abstractmethod
    def update_employee(self, employee): pass

    @abstractmethod
    def delete_employee(self, employee_id): pass

    @abstractmethod
    def assign_role(self, employee_id, role_id): pass

    @abstractmethod
    def add_employee_skill(self, employee_id, skill_id, skill_level): pass

    @abstractmethod
    def get_employee_skills(self, employee_id): pass

    @abstractmethod
    def update_employee_skill(self, employee_id, skill_id, new_level): pass

    # FR3 - skill-gap analysis
    @abstractmethod
    def analyse_skill_gap(self, employee_id, role_id): pass

    @abstractmethod
    def get_courses_for_skill(self, skill_id): pass

    # FR4 - courses and enrolment
    @abstractmethod
    def add_course(self, course): pass

    @abstractmethod
    def get_course(self, course_id): pass

    @abstractmethod
    def get_all_courses(self): pass

    @abstractmethod
    def update_course(self, course): pass

    @abstractmethod
    def delete_course(self, course_id): pass

    @abstractmethod
    def map_course_skill(self, course_id, skill_id, level_gain): pass

    @abstractmethod
    def get_course_skills(self, course_id): pass

    @abstractmethod
    def unmap_course_skill(self, course_id, skill_id): pass

    @abstractmethod
    def get_available_seats(self, course_id): pass

    @abstractmethod
    def enrol_employee(self, employee_id, course_id): pass

    @abstractmethod
    def get_enrolment(self, enrolment_id): pass

    @abstractmethod
    def get_enrolments(self, course_id=None, employee_id=None): pass

    @abstractmethod
    def update_enrolment_status(self, enrolment_id, new_status): pass

    # FR5 - completion
    @abstractmethod
    def complete_course(self, enrolment_id): pass

    # Reports
    @abstractmethod
    def get_skill_gap_report(self, employee_id=None): pass

    @abstractmethod
    def get_course_completion_report(self): pass

    @abstractmethod
    def get_most_required_skills_report(self): pass

    # MongoDB activity log
    @abstractmethod
    def get_activity_logs_by_record(self, record_id): pass

    @abstractmethod
    def get_activity_logs_by_date_range(self, start, end): pass

    @abstractmethod
    def get_recent_activity_logs(self, limit=20): pass

    @abstractmethod
    def count_activity_by_operation(self): pass
