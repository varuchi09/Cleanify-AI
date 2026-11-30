from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from enum import Enum


class SeverityLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class IssueType(str, Enum):
    MISSING_VALUE = "Missing Value"
    FORMAT_INCONSISTENCY = "Format Inconsistency"
    DATA_TYPE_ISSUE = "Data Type Issue"
    OUTLIER = "Outlier"
    DATE_FORMAT = "Date Format"
    WHITESPACE = "Whitespace"
    INVALID_FORMAT = "Invalid Format"
    OUT_OF_RANGE = "Out of Range"
    FUTURE_DATE = "Future Date"
    DUPLICATE = "Duplicate"
    CASE_INCONSISTENCY = "Case Inconsistency"


class DataIssue(BaseModel):
    type: IssueType
    severity: SeverityLevel
    column: str
    row: Optional[int] = None
    description: str
    suggestion: str
    # Plain-language LLM explanation (synopsis Objective 5) — filled in by
    # POST /explain/{file_id}, never blocks detection when absent.
    explanation: Optional[str] = None
    # Machine-readable extras: anomaly model scores, fuzzy similarity, ...
    details: Optional[Dict[str, Any]] = None


class IssueOverride(BaseModel):
    """Human-in-the-loop modification (synopsis Objective 6): the reviewer
    supplies their own value for a flagged cell instead of the suggested fix."""
    issue_index: int
    value: str


class CleaningRequest(BaseModel):
    selected_issue_indices: List[int] = Field(default_factory=list)
    auto_fix_all: bool = False
    overrides: List[IssueOverride] = Field(default_factory=list)


class CleaningResult(BaseModel):
    original_rows: int
    cleaned_rows: int
    issues_found: int
    issues_fixed: int
    issues: List[DataIssue]
    preview: List[Dict[str, Any]]
    download_url: Optional[str] = None


class ProfileColumn(BaseModel):
    name: str
    inferred_type: str
    count: int
    missing: int
    missing_pct: float
    unique: int
    cardinality: float
    stats: Optional[Dict[str, Any]] = None
    top_values: Optional[List[Dict[str, Any]]] = None
    samples: List[str] = Field(default_factory=list)


class DatasetProfile(BaseModel):
    """Synopsis Objective 1: column types, distributions, cardinality."""
    rows: int
    columns: int
    total_cells: int
    missing_cells: int
    missing_pct: float
    duplicate_rows: int
    numeric_columns: int
    categorical_columns: int
    column_profiles: List[ProfileColumn]


class FileUploadResponse(BaseModel):
    file_id: str
    filename: str
    rows: int
    columns: List[str]
    preview: List[Dict[str, Any]]
    profile: Optional[DatasetProfile] = None


class ExplainResponse(BaseModel):
    explanations: Dict[str, str]
    model: str
    source: str  # "openrouter" | "unavailable"


class EvaluationResponse(BaseModel):
    """Synopsis Objective 7 evaluation result (free-form nested metrics)."""
    benchmark: Dict[str, Any]
    detection: Dict[str, Any]
    repair: Dict[str, Any]
    downstream: Dict[str, Any]
    models_used: Dict[str, Any]


class HealthResponse(BaseModel):
    status: str
    version: str
