from exception.custom_exceptions import InvalidInputError
from util.validators import optional_text, parse_date, require_int, require_text


class Course:
    def __init__(self, course_id=None, course_title=None, description=None, duration_hours=None,
                 capacity=None, start_date=None):
        self._course_id = course_id
        self.course_title = course_title
        self.description = description
        self.duration_hours = duration_hours
        self.capacity = capacity
        self.start_date = start_date

    @property
    def course_id(self):
        return self._course_id

    @course_id.setter
    def course_id(self, value):
        self._course_id = value

    @property
    def course_title(self):
        return self._course_title

    @course_title.setter
    def course_title(self, value):
        self._course_title = None if value is None else require_text(value, "Course title", 150)

    @property
    def description(self):
        return self._description

    @description.setter
    def description(self, value):
        self._description = optional_text(value, "Description")

    @property
    def duration_hours(self):
        return self._duration_hours

    @duration_hours.setter
    def duration_hours(self, value):
        self._duration_hours = None if value is None else require_int(value, "Duration in hours")

    @property
    def capacity(self):
        return self._capacity

    @capacity.setter
    def capacity(self, value):
        self._capacity = None if value is None else require_int(value, "Capacity")

    @property
    def start_date(self):
        return self._start_date

    @start_date.setter
    def start_date(self, value):
        self._start_date = None if value in (None, "") else parse_date(value, "Start date")

    def validate(self):
        required = (("Course title", self._course_title), ("Duration in hours", self._duration_hours),
                    ("Capacity", self._capacity))
        for label, value in required:
            if value is None:
                raise InvalidInputError(f"{label} is required.")
