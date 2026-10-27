from typing import Any, Dict
from sqlalchemy.orm import DeclarativeBase, declared_attr


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""

    id: Any
    __name__: str

    # Generate __tablename__ automatically in lowercase plural-friendly convention if not set
    @declared_attr.directive
    def __tablename__(cls) -> str:
        name = cls.__name__.lower()
        if not name.endswith("s"):
            return f"{name}s"
        return name

    def to_dict(self) -> Dict[str, Any]:
        """Convert ORM instance attributes to dictionary."""
        return {
            col.name: getattr(self, col.name)
            for col in self.__table__.columns
        }
