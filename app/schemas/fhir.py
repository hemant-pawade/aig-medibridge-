from typing import Any, Literal
from pydantic import BaseModel, model_validator


class FHIRConvertRequest(BaseModel):
    format: Literal["hl7v2", "json"]
    message: str | None = None
    payload: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_input(self) -> "FHIRConvertRequest":
        if self.format == "hl7v2" and (not self.message or not self.message.strip()):
            raise ValueError("message is required when format='hl7v2'")
        if self.format == "json" and not self.payload:
            raise ValueError("payload is required when format='json'")
        return self
