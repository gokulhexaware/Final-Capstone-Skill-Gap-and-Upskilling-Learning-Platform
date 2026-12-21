from exception.custom_exceptions import InvalidInputError
from util.validators import parse_date, require_int

WAITLISTED = "Waitlisted"
ENROLLED = "Enrolled"
COMPLETED = "Completed"
DROPPED = "Dropped"
ENROLMENT_STATUSES = (WAITLISTED, ENROLLED, COMPLETED, DROPPED)


def normalise_status(value):
    text = "" if value is None else str(value).strip().lower()
    for status in ENROLMENT_STATUSES:
        if status.lower() == text:
            return status
    raise InvalidInputError(f"Status must be one of: {', '.join(ENROLMENT_STATUSES)}.")


class Enrolment:
    def __init__(self, enrolment_id=None, employee_id=None, course_id=None, status=None,
                 enrolled_on=None, completed_on=None):
        self._enrolment_id = enrolment_id
        self.employee_id = employee_id
        self.course_id = course_id
        self.status = status
        self._enrolled_on = enrolled_on
        self.completed_on = completed_on

    @property
    def enrolment_id(self):
        return self._enrolment_id

    @enrolment_id.setter
    def enrolment_id(self, value):
        self._enrolment_id = value

    @property
    def employee_id(self):
        return self._employee_id

    @employee_id.setter
    def employee_id(self, value):
        self._employee_id = None if value is None else require_int(value, "Employee ID")

    @property
    def course_id(self):
        return self._course_id

    @course_id.setter
    def course_id(self, value):
        self._course_id = None if value is None else require_int(value, "Course ID")

    @property
    def status(self):
        return self._status

    @status.setter
    def status(self, value):
        self._status = None if value is None else normalise_status(value)

    @property
    def enrolled_on(self):
        return self._enrolled_on

    @enrolled_on.setter
    def enrolled_on(self, value):
        self._enrolled_on = value

    @property
    def completed_on(self):
        return self._completed_on

    @completed_on.setter
    def completed_on(self, value):
        self._completed_on = None if value is None else parse_date(value, "Completion date")
