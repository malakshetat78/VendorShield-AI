"""Provider-neutral AI contract. Providers turn an AnalysisRequest into an AnalysisOutput and nothing else."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ControlStatus, FindingType


class AIProviderError(Exception):
    """code is safe to show to users; the message is for logs."""

    def __init__(self, code: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.code, self.retryable = code, retryable


@dataclass(frozen=True)
class QuestionInput:
    question_id: str
    text: str
    answer: str  # yes | no | partially | not_applicable | unanswered
    comment: str = ""


@dataclass(frozen=True)
class ControlInput:
    key: str
    name: str
    description: str
    risk_text: str
    recommendation_text: str
    questions: tuple[QuestionInput, ...]


@dataclass(frozen=True)
class DocumentInput:
    document_id: str
    filename: str
    document_type: str
    pages: tuple[str, ...]


@dataclass(frozen=True)
class AnalysisRequest:
    vendor_name: str
    industry: str
    data_access_level: str
    controls: tuple[ControlInput, ...]
    documents: tuple[DocumentInput, ...]


class Evidence(BaseModel):
    model_config = ConfigDict(extra="ignore")
    source: Literal["questionnaire", "document"]
    document_id: str | None = None
    page: int | None = None
    quote: str = Field(default="", max_length=1000)
    stance: Literal["supports", "contradicts", "partial"] = "supports"


class FindingOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")
    finding_type: FindingType
    title: str = Field(max_length=240)
    description: str = Field(max_length=3000)
    recommendation: str = Field(max_length=3000)


class ControlOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")
    control_key: str
    status: ControlStatus
    rationale: str = Field(max_length=3000)
    risk_explanation: str = Field(default="", max_length=3000)
    evidence: list[Evidence] = Field(default_factory=list, max_length=20)
    findings: list[FindingOutput] = Field(default_factory=list, max_length=10)


class AnalysisOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")
    controls: list[ControlOutput] = Field(max_length=100)


@dataclass
class ProviderResult:
    output: AnalysisOutput
    model_id: str
    warnings: list[str] = field(default_factory=list)


class AIProvider(ABC):
    name: str
    is_simulated: bool

    @property
    @abstractmethod
    def model_id(self) -> str: ...

    @abstractmethod
    def analyze(self, request: AnalysisRequest) -> ProviderResult: ...
