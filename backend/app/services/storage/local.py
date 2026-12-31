import os
from pathlib import Path
from .base import StorageError, StorageService

class LocalStorageService(StorageService):
    def __init__(self, base_dir=None, base_url="http://localhost:8000"):
        # Sử dụng absolute path đến backend/uploads
        if base_dir is None:
            # __file__ = backend/app/services/storage/local.py
            # parent.parent.parent = backend/
            base_dir = Path(__file__).resolve().parent.parent.parent.parent / "uploads"
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(exist_ok=True)
        self.base_url = base_url

    def resolve(self, storage_path: str) -> Path:
        full_path = (self.base_dir / storage_path).resolve()
        if self.base_dir.resolve() not in full_path.parents:
            raise StorageError("Path is outside the storage directory")
        return full_path

    def save_file(self, file_obj, storage_path) -> str:
        full_path = self.resolve(storage_path)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(full_path, "wb") as f:
                f.write(file_obj.read())
            return str(full_path)
        except Exception as e:
            raise StorageError(f"Failed to save file: {e}")

    def delete(self, storage_path: str) -> bool:
        full_path = self.resolve(storage_path)
        try:
            os.remove(full_path)
            return True
        except FileNotFoundError:
            return False
        except Exception as e:
            raise StorageError(f"Failed to delete file: {e}")

    def get_url(self, storage_path: str) -> str:
        # Trả về full URL để frontend có thể load audio từ CORS domain khác
        return f"{self.base_url}/media/{storage_path}"

    def exists(self, storage_path: str) -> bool:
        return self.resolve(storage_path).exists()
