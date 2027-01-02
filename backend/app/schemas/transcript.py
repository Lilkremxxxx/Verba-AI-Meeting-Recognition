from pydantic import BaseModel, Field
from typing import List
import os

os.environ["TRANSFORMERS_VERIFY_TORCH_LOAD_IS_SAFE"] = "false"


class SegmentOut(BaseModel):
    start: float
    end: float
    speaker: str | None
    text: str


class TranscriptOut(BaseModel):
    meeting_id: str
    status: str
    segments: List[SegmentOut]


class RecognisedSegment(BaseModel):
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(ge=0, allow_inf_nan=False)
    speaker: str | None = Field(default=None, max_length=100)
    text: str = Field(min_length=1, max_length=5_000)


class TranscriptUpdateRequest(BaseModel):
    """What the browser heard in the recording. 20,000 segments are more than a day of speech."""

    segments: List[RecognisedSegment] = Field(min_length=1, max_length=20_000)


class TranscriptEditItem(BaseModel):
    index: int
    text: str


class TranscriptPatchRequest(BaseModel):
    edits: List[TranscriptEditItem]


# Giữ lại cho background task transcription (dùng nội bộ)
class TranscribeRequest(BaseModel):
    language: str = "vi"
    enable_diarization: bool = False
