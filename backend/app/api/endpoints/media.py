from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from jose import JWTError, jwt

from app.core.security import ALGORITHM, SECRET_KEY
from app.services.storage.base import StorageError
from app.services.storage.local import LocalStorageService


router = APIRouter()


# No database dependency: it would hold a pooled connection for as long as the audio streams.
@router.get('/{token}')
def get_recording(token: str):
    try:
        storage_path = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])['media']
        full_path = LocalStorageService().resolve(storage_path)
    except (JWTError, KeyError, StorageError):
        raise HTTPException(status_code=403, detail='Invalid or expired media link')

    if not full_path.is_file():
        raise HTTPException(status_code=404, detail='Recording not found')
    return FileResponse(full_path, headers={'Cache-Control': 'private'})
