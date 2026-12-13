from copy import deepcopy
from functools import partial
from pydantic import AfterValidator, BaseModel, ConfigDict, PrivateAttr, ValidationError
from typing import Any, Optional


_edits = 0


def edit_count() -> int:
    return _edits


def _note_edit() -> None:
    global _edits
    _edits += 1


class CheckedList(list):
    def __init__(self, item_type: type, items=()):
        self.item_type = item_type
        super().__init__(self._check(item) for item in items)

    def _check(self, item):
        if not isinstance(item, self.item_type):
            raise TypeError(f'Expected {self.item_type.__name__}, got {type(item).__name__}')
        return item

    def append(self, item):
        super().append(self._check(item))
        _note_edit()

    def insert(self, index, item):
        super().insert(index, self._check(item))
        _note_edit()

    def extend(self, items):
        super().extend([self._check(item) for item in items])
        _note_edit()

    def __iadd__(self, items):
        self.extend(items)
        return self

    def __setitem__(self, index, value):
        checked = [self._check(item) for item in value] if isinstance(index, slice) else self._check(value)
        super().__setitem__(index, checked)
        _note_edit()

    def __delitem__(self, index):
        super().__delitem__(index)
        _note_edit()

    def __imul__(self, count):
        super().__imul__(count)
        _note_edit()
        return self

    def remove(self, item):
        super().remove(item)
        _note_edit()

    def pop(self, index=-1):
        _note_edit()
        return super().pop(index)

    def clear(self):
        super().clear()
        _note_edit()

    def sort(self, **kwargs):
        super().sort(**kwargs)
        _note_edit()

    def reverse(self):
        super().reverse()
        _note_edit()

    def __reduce__(self):
        return type(self), (self.item_type, list(self))


def checked_list(item_type: type) -> AfterValidator:
    return AfterValidator(partial(CheckedList, item_type))


class BaseGolfModel(BaseModel):
    model_config = ConfigDict(validate_assignment=True, json_schema_serialization_defaults_required=True)
    _revision: int = PrivateAttr(default=0)
    _field_revisions: dict[str, int] = PrivateAttr(default_factory=dict)

    @property
    def revision(self) -> int:
        return self._revision

    def field_revision(self, name: str) -> int:
        return self.__pydantic_private__['_field_revisions'].get(name, 0)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in type(self).model_fields and hasattr(self, '__pydantic_fields_set__'):
            self._apply_updates({name: value})
        else:
            super().__setattr__(name, value)

    def _apply_updates(self, values: dict[str, Any]) -> None:
        unknown = values.keys() - type(self).model_fields.keys()
        if unknown:
            raise ValueError(f"Unknown field: {sorted(unknown)[0]}")
        payload = {name: getattr(self, name) for name in type(self).model_fields}
        payload.update(values)
        candidate = type(self).model_validate(deepcopy(payload))
        for name in type(self).model_fields:
            if name not in values and getattr(candidate, name) == getattr(self, name):
                candidate.__dict__[name] = getattr(self, name)
        object.__setattr__(self, '__dict__', candidate.__dict__)
        _note_edit()
        self.__pydantic_fields_set__.update(values)
        self._revision += 1
        for name in values:
            self._field_revisions[name] = self._field_revisions.get(name, 0) + 1
        self._fields_updated(set(values))

    def _fields_updated(self, fields: set[str]) -> None:
        ...

    def update_fields(self, **values: Any) -> Optional[str]:
        try:
            self._apply_updates(values)
            return None
        except ValidationError as error:
            return error.errors()[0]['msg']
        except ValueError as error:
            return str(error)

    def update_field(self, field_name: str, value: Any) -> Optional[str]:
        return self.update_fields(**{field_name: value})
