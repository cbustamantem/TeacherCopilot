from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4
from pydantic import BaseModel, Field, ConfigDict, model_validator


def now():
    return datetime.now(timezone.utc)

ActivityType = Literal['quiz', 'true_false', 'conceptual_question', 'coding_exercise']

class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')

class SessionCreate(StrictModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    subject: str = Field(min_length=1, max_length=200)
    planned_topic: str = Field(min_length=1, max_length=500)

class Analysis(StrictModel):
    topic: str
    concepts: list[str]
    summary: str
    should_suggest_activity: bool
    activity_type: ActivityType | None
    reason: str
    confidence: float = Field(ge=0, le=1)

    @model_validator(mode='after')
    def validate_suggestion(self):
        if self.should_suggest_activity and self.activity_type is None:
            raise ValueError('An activity type is required for suggestions')
        return self

class Question(StrictModel):
    question: str
    options: list[str] = Field(min_length=4, max_length=4)
    correct_answer: int = Field(ge=0, le=3)
    explanation: str

class CodeExample(StrictModel):
    title: str
    type: Literal['code_example']
    language: str
    code: str
    explanation: str
    expected_output: str

class Quiz(StrictModel):
    title: str
    type: Literal['quiz']
    example: CodeExample | None = None
    questions: list[Question] = Field(min_length=3, max_length=3)

class TrueFalseQuestion(StrictModel):
    question: str
    correct_answer: int = Field(ge=0, le=1)
    explanation: str

class TrueFalseQuiz(StrictModel):
    title: str
    type: Literal['true_false']
    example: CodeExample | None = None
    questions: list[TrueFalseQuestion] = Field(min_length=3, max_length=3)

class TrueFalseWithExample(TrueFalseQuiz):
    example: CodeExample

class WrittenActivity(StrictModel):
    title: str
    type: Literal['conceptual_question', 'coding_exercise']
    prompt: str
    expected_answer: str

class ActivityRequest(StrictModel):
    type: ActivityType = 'quiz'

class Chunk(BaseModel):
    session_id: str
    chunk_id: str
    timestamp: datetime
    transcript: str

class Information(StrictModel):
    title: str
    type: Literal['information']
    example_code: CodeExample | None = None
    content: str
    concepts: list[str]
    example: str

class VoiceCommand(BaseModel):
    command_id: str = Field(default_factory=lambda: str(uuid4()))
    type: Literal['quiz', 'true_false', 'information', 'code_example', 'class_diagram', 'summary', 'finish_event']
    topic: str
    language: str | None = None
    status: Literal['pending', 'completed', 'failed'] = 'pending'
    result: Quiz | TrueFalseQuiz | Information | CodeExample | None = None
    error: str | None = None

class Session(BaseModel):
    session_id: str = Field(default_factory=lambda: str(uuid4()))
    subject: str
    planned_topic: str
    active: bool = True
    command_chunks: int = 0
    command_buffer: str = ''
    bot_armed: bool = False
    command_defer_until_chunks: int = 0
    voice_commands: list[VoiceCommand] = Field(default_factory=list)
    transcript: str = ''
    chunks: list[Chunk] = Field(default_factory=list)
    summary: str = ''
    concepts: list[str] = Field(default_factory=list)
    analysis: Analysis | None = None
    suggestion: Analysis | None = None
    last_suggested_activity: Analysis | None = None
    last_suggestion_at: datetime | None = None
    last_analysis_at: datetime | None = None
    analyzed_chunks: int = 0
    activity: Quiz | TrueFalseQuiz | WrittenActivity | None = None
