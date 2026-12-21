from exception.custom_exceptions import InvalidInputError
from util.validators import optional_text, require_text


class Skill:
    def __init__(self, skill_id=None, skill_name=None, category=None):
        self._skill_id = skill_id
        self.skill_name = skill_name
        self.category = category

    @property
    def skill_id(self):
        return self._skill_id

    @skill_id.setter
    def skill_id(self, value):
        self._skill_id = value

    @property
    def skill_name(self):
        return self._skill_name

    @skill_name.setter
    def skill_name(self, value):
        self._skill_name = None if value is None else require_text(value, "Skill name", 100)

    @property
    def category(self):
        return self._category

    @category.setter
    def category(self, value):
        self._category = optional_text(value, "Category", 50)

    def validate(self):
        if self._skill_name is None:
            raise InvalidInputError("Skill name is required.")
