from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, model_validator

from api.messages import ERROR_CODES


ErrorCode = Literal[tuple(ERROR_CODES.values())]


class ErrorResponse(BaseModel):
    detail: str
    code: Optional[ErrorCode] = None


class ResponseModel(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True, from_attributes=True)

    @model_validator(mode="before")
    @classmethod
    def serialize_domain(cls, value):
        if isinstance(value, BaseModel) and not isinstance(value, ResponseModel):
            return value.model_dump()
        return value


class AppVersionResponse(BaseModel):
    oldest_supported: str
