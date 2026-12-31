import os
from datetime import timedelta
from pathlib import Path

from app.core.security import create_access_token
from .base import FileTooLargeError, StorageError, StorageService

CHUNK_SIZE = 1024 * 1024
# Every seek re-checks the link: 90 minutes at 0.75x speed takes 2 hours, plus time for pauses.
MEDIA_LINK_LIFETIME = timedelta(hours=3)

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

    def save_file(self, file_obj, storage_path, max_bytes: int) -> str:
        full_path = self.resolve(storage_path)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            written = 0
            with open(full_path, "wb") as f:
                while chunk := file_obj.read(CHUNK_SIZE):
                    written += len(chunk)
                    if written > max_bytes:
                        raise FileTooLargeError(f"File is larger than {max_bytes} bytes")
                    f.write(chunk)
            return str(full_path)
        except FileTooLargeError:
            full_path.unlink(missing_ok=True)
            raise
        except Exception as e:
            full_path.unlink(missing_ok=True)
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
        # <audio src> không gửi được header Authorization nên quyền truy cập nằm trong link đã ký
        token = create_access_token({"media": storage_path}, MEDIA_LINK_LIFETIME)
        return f"{self.base_url}/media/{token}"

    def exists(self, storage_path: str) -> bool:
        return self.resolve(storage_path).exists()
