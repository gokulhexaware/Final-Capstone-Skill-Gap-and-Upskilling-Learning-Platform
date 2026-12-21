import re
from exception.custom_exceptions import InvalidInputError
from util.validators import parse_date, require_int, require_text

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Employee:
    def __init__(self, employee_id=None, full_name=None, email=None, department=None, hire_date=None, role_id=None):
        self._employee_id = employee_id
        self.full_name = full_name
        self.email = email
        self.department = department
        self.hire_date = hire_date
        self.role_id = role_id

    @property
    def employee_id(self):
        return self._employee_id

    @employee_id.setter
    def employee_id(self, value):
        self._employee_id = value

    @property
    def full_name(self):
        return self._full_name

    @full_name.setter
    def full_name(self, value):
        self._full_name = None if value is None else require_text(value, "Full name", 100)

    @property
    def email(self):
        return self._email

    @email.setter
    def email(self, value):
        if value is None:
            self._email = None
            return
        email = require_text(value, "Email", 150)
        if not EMAIL_PATTERN.match(email):
            raise InvalidInputError("Email address is not valid.")
        self._email = email

    @property
    def department(self):
        return self._department

    @department.setter
    def department(self, value):
        self._department = None if value is None else require_text(value, "Department", 100)

    @property
    def hire_date(self):
        return self._hire_date

    @hire_date.setter
    def hire_date(self, value):
        self._hire_date = None if value is None else parse_date(value, "Hire date")

    @property
    def role_id(self):
        return self._role_id

    @role_id.setter
    def role_id(self, value):
        self._role_id = None if value is None else require_int(value, "Role ID")

    def validate(self):
        required = (("Full name", self._full_name), ("Email", self._email),
                    ("Department", self._department), ("Hire date", self._hire_date))
        for label, value in required:
            if value is None:
                raise InvalidInputError(f"{label} is required.")
