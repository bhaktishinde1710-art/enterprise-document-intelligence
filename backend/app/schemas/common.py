from typing import Any, Dict, Generic, List, Optional, TypeVar
from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class HealthResponse(BaseModel):
    status: str
    database: str
    engine: Optional[str] = None
    latency_ms: Optional[float] = None
    environment: str
    version: str = "1.0.0"
    error: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ReadinessResponse(BaseModel):
    status: str
    environment: str
    version: str = "1.0.0"
    checks: Dict[str, str]
    details: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    message: str
    details: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(from_attributes=True)


class PaginatedResponse(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    page_size: int

    model_config = ConfigDict(from_attributes=True)
