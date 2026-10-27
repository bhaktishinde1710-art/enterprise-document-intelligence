import os
import hashlib
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional
from app.core.config import settings

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
STORAGE_ROOT = PROJECT_ROOT / "storage"


class BaseStorageService(ABC):
    """Abstract storage service interface for local and cloud storage adapters."""

    @abstractmethod
    def save_file(self, content: bytes, destination_filename: str, subfolder: str = "documents") -> str:
        """Saves file content safely and returns the relative storage path."""
        pass

    @abstractmethod
    def get_file_path(self, filename: str, subfolder: str = "documents") -> Path:
        """Returns the absolute filesystem Path, verifying it stays within the storage root."""
        pass

    @abstractmethod
    def get_file_bytes(self, filename: str, subfolder: str = "documents") -> bytes:
        """Reads file bytes from storage."""
        pass

    @abstractmethod
    def delete_file(self, filename: str, subfolder: str = "documents") -> bool:
        """Removes a file from storage."""
        pass

    @abstractmethod
    def file_exists(self, filename: str, subfolder: str = "documents") -> bool:
        """Checks if a file exists in storage."""
        pass


class LocalStorageService(BaseStorageService):
    """Production-grade local filesystem storage with path traversal protection."""

    def __init__(self, base_dir: Optional[Path] = None):
        self.base_dir = (base_dir or STORAGE_ROOT).resolve()
        # Initialize standard storage directory hierarchy
        self.subdirs = {
            "documents": self.base_dir / "documents",
            "processed": self.base_dir / "processed",
            "temporary": self.base_dir / "temporary",
            "redacted": self.base_dir / "redacted",
        }
        for d in self.subdirs.values():
            d.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(self, filename: str, subfolder: str = "documents") -> Path:
        """Resolves target path and ensures it does not escape the subfolder (path traversal defense)."""
        clean_name = os.path.basename(filename)
        folder = self.subdirs.get(subfolder, self.subdirs["documents"])
        target_path = (folder / clean_name).resolve()
        
        # Verify target is strictly inside folder
        if not str(target_path).startswith(str(folder)):
            raise ValueError(f"Path traversal attempt detected with filename: {filename}")
        return target_path

    def save_file(self, content: bytes, destination_filename: str, subfolder: str = "documents") -> str:
        safe_path = self._resolve_safe_path(destination_filename, subfolder)
        with open(safe_path, "wb") as f:
            f.write(content)
        # Return canonical relative path
        return f"storage/{subfolder}/{safe_path.name}"

    def get_file_path(self, filename: str, subfolder: str = "documents") -> Path:
        safe_path = self._resolve_safe_path(filename, subfolder)
        if not safe_path.exists():
            raise FileNotFoundError(f"Storage file not found: {filename}")
        return safe_path

    def get_file_bytes(self, filename: str, subfolder: str = "documents") -> bytes:
        safe_path = self.get_file_path(filename, subfolder)
        with open(safe_path, "rb") as f:
            return f.read()

    def delete_file(self, filename: str, subfolder: str = "documents") -> bool:
        try:
            safe_path = self._resolve_safe_path(filename, subfolder)
            if safe_path.exists():
                safe_path.unlink()
                return True
            return False
        except Exception:
            return False

    def file_exists(self, filename: str, subfolder: str = "documents") -> bool:
        try:
            safe_path = self._resolve_safe_path(filename, subfolder)
            return safe_path.exists()
        except Exception:
            return False


# Singleton storage instance
default_storage_service = LocalStorageService()


def get_storage_service() -> BaseStorageService:
    """Dependency provider for storage service."""
    return default_storage_service
