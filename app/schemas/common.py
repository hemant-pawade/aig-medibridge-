from datetime import datetime
from pydantic import BaseModel, ConfigDict


class MessageResponse(BaseModel):
    message: str


class HealthResponse(BaseModel):
    status: str
    postgres: str
    redis: str
    celery: str
    timestamp: datetime
    model_config = ConfigDict(from_attributes=True)
