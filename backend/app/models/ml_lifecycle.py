from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import (
    String,
    Integer,
    Boolean,
    Text,
    DateTime,
    Float,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base_class import Base


class MLModel(Base):
    __tablename__ = "models"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    task_type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    active_version_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )

    # Relationships
    versions: Mapped[List["ModelVersion"]] = relationship(
        "ModelVersion", back_populates="model", cascade="all, delete-orphan"
    )
    experiments: Mapped[List["Experiment"]] = relationship(
        "Experiment", back_populates="model"
    )


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    model_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("models.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version_tag: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    artifact_uri: Mapped[str] = mapped_column(String(1024), nullable=False)
    framework: Mapped[str] = mapped_column(String(50), default="pytorch", nullable=False)
    hyperparameters: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-encoded dict
    metrics: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-encoded dict (f1, accuracy, etc.)
    is_production: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    approval_status: Mapped[str] = mapped_column(
        String(50), default="CANDIDATE", index=True, nullable=False
    )
    approved_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    model: Mapped["MLModel"] = relationship("MLModel", back_populates="versions")
    approved_by: Mapped[Optional["User"]] = relationship("User")


class Experiment(Base):
    __tablename__ = "experiments"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    experiment_name: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    run_id: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)  # MLflow Run ID
    model_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("models.id", ondelete="SET NULL"), nullable=True, index=True
    )
    dataset_version: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    parameters: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-encoded params
    metrics: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-encoded metrics
    status: Mapped[str] = mapped_column(String(50), default="RUNNING", nullable=False)
    duration_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    model: Mapped[Optional["MLModel"]] = relationship("MLModel", back_populates="experiments")
