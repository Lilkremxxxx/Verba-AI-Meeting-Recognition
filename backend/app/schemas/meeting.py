from typing import List, Literal, Optional

from pydantic import BaseModel, Field, SecretStr


class LlmAccount(BaseModel):
    """The user's own API account. It travels with each request and is never stored."""

    provider: Literal['gemini', 'openai', 'deepseek', 'openrouter']
    api_key: SecretStr = Field(min_length=1, max_length=500)


class LlmChoice(LlmAccount):
    model: str = Field(max_length=200, pattern=r'^[A-Za-z0-9][A-Za-z0-9._:/-]*$')


class SummarizeByIdRequest(BaseModel):
    language: str = 'vi'
    llm: LlmChoice
    # Replaces a stored summary, edits included.
    regenerate: bool = False


class TaskItem(BaseModel):
    task: str
    owner: Optional[str] = None
    deadline: Optional[str] = None


class DeadlineItem(BaseModel):
    date: str
    item: str


class SummaryData(BaseModel):
    summary: str
    decisions: List[str]
    tasks: List[TaskItem]
    deadlines: List[DeadlineItem]


class SummaryUpdateRequest(BaseModel):
    summary: str
    decisions: List[str]
    tasks: List[TaskItem]
    deadlines: List[DeadlineItem]


class SummarizeByIdResponse(BaseModel):
    summary: str
    decisions: List[str]
    tasks: List[TaskItem]
    deadlines: List[DeadlineItem]
