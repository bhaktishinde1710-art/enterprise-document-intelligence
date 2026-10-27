from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import (
    String,
    Integer,
    Float,
    Text,
    DateTime,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.database.base_class import Base


class DriftMetric(Base):
    __tablename__ = "drift_metrics"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    metric_name: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    metric_type: Mapped[str] = mapped_column(String(50), nullable=False)  # PSI, KS_TEST, CHI_SQUARE, THRESHOLD
    category: Mapped[Optional[str]] = mapped_column(String(50), index=True, nullable=True)  # INPUT_DATA_DRIFT, PREDICTION_DRIFT, OPERATIONAL_FAILURE, PERFORMANCE_DEGRADATION
    calculated_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    p_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(
        String(50), default="NORMAL", index=True, nullable=False
    )  # NORMAL, WARNING, DRIFT_DETECTED, INSUFFICIENT_DATA
    baseline_window: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    target_window: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-encoded distribution telemetry
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
