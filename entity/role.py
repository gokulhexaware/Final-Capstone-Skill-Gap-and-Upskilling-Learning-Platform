from exception.custom_exceptions import InvalidInputError
from util.validators import optional_text, require_text


class Role:
    def __init__(self, role_id=None, role_name=None, description=None):
        self._role_id = role_id
        self.role_name = role_name
        self.description = description

    @property
    def role_id(self):
        return self._role_id

    @role_id.setter
    def role_id(self, value):
        self._role_id = value

    @property
    def role_name(self):
        return self._role_name

    @role_name.setter
    def role_name(self, value):
        self._role_name = None if value is None else require_text(value, "Role name", 100)

    @property
    def description(self):
        return self._description

    @description.setter
    def description(self, value):
        self._description = optional_text(value, "Description")

    def validate(self):
        if self._role_name is None:
            raise InvalidInputError("Role name is required.")
