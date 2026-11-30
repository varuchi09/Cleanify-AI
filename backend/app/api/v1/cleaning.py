from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from typing import List
import uuid
import io

from app.models.schemas import (
    FileUploadResponse,
    CleaningRequest,
    CleaningResult,
    DataIssue,
    ExplainResponse,
    EvaluationResponse,
    HealthResponse,
)
from app.services.cleaning_service import DataCleaningService
from app.services.profiling import profile_dataset
from app.services.explanation_layer import explain_issues
from app.services.evaluation import run_benchmark

router = APIRouter()

# In-memory storage for demo (use Redis/database in production)
file_storage: dict[str, bytes] = {}
service_storage: dict[str, DataCleaningService] = {}


@router.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(status="healthy", version="1.0.0")


@router.post("/upload", response_model=FileUploadResponse)
async def upload_file(file: UploadFile = File(...)):
    """Upload a data file for analysis."""
    # Validate file extension
    allowed_extensions = {".csv", ".json"}  # Excel not supported in lightweight mode
    file_ext = "." + file.filename.split(".")[-1].lower()
    
    if file_ext not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format. Allowed: {', '.join(allowed_extensions)}"
        )
    
    # Read file content
    content = await file.read()
    
    # Validate file size (100MB max)
    if len(content) > 100 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large. Max size: 100MB")
    
    # Generate file ID
    file_id = str(uuid.uuid4())
    
    # Store file content
    file_storage[file_id] = content
    
    # Initialize cleaning service and load data
    service = DataCleaningService()
    try:
        rows = service.load_data(content, file.filename)
    except Exception as e:
        del file_storage[file_id]
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {str(e)}")
    
    # Store service instance
    service_storage[file_id] = service

    # Dataset profile — synopsis Objective 1 (types, distributions,
    # cardinality) returned alongside the upload so the UI can render
    # it without a second round-trip.
    profile = profile_dataset(service.headers, rows)

    return FileUploadResponse(
        file_id=file_id,
        filename=file.filename,
        rows=len(rows),
        columns=service.headers,
        preview=rows[:5],
        profile=profile,
    )


@router.post("/analyze/{file_id}", response_model=List[DataIssue])
def analyze_file(file_id: str):
    """Analyze uploaded file for data quality issues.

    Sync endpoint (threadpool): fits Isolation Forest / LOF, which is CPU
    work that must not run on the event loop."""
    if file_id not in service_storage:
        raise HTTPException(status_code=404, detail="File not found")
    
    service = service_storage[file_id]
    issues = service.analyze()
    
    return issues


@router.post("/explain/{file_id}", response_model=ExplainResponse)
def explain_file(file_id: str):
    """Generate plain-language explanations for the detected issues via the
    LLM explanation layer (synopsis Objective 5).

    Deliberately a sync endpoint: the OpenRouter call blocks for up to 120 s,
    which must happen in FastAPI's threadpool instead of on the event loop
    (otherwise every other request queues behind it)."""
    if file_id not in service_storage:
        raise HTTPException(status_code=404, detail="File not found")

    service = service_storage[file_id]
    if not service.issues:
        raise HTTPException(status_code=400, detail="Run analysis first")

    explanations = explain_issues(service.issues, filename=file_id)
    if explanations:
        # Attach explanations back onto the stored issues so later responses
        # (clean result) also carry them.
        for key, text in explanations.items():
            idx = int(key)
            if 0 <= idx < len(service.issues):
                service.issues[idx].explanation = text
        return ExplainResponse(explanations=explanations, model="openrouter", source="openrouter")

    return ExplainResponse(explanations={}, model="unavailable", source="unavailable")


@router.post("/evaluate", response_model=EvaluationResponse)
def evaluate_system():
    """Run the synthetic-corruption benchmark (synopsis Objective 7):
    detection precision/recall, repair accuracy, and downstream model
    performance on dirty vs cleaned data.

    Sync endpoint (threadpool) — the sklearn benchmark takes ~13 s."""
    try:
        result = run_benchmark()
    except FileNotFoundError:
        raise HTTPException(status_code=500, detail="Benchmark dataset missing")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Evaluation failed: {str(e)}")
    return EvaluationResponse(**result)


@router.post("/clean/{file_id}", response_model=CleaningResult)
def clean_file(file_id: str, request: CleaningRequest):
    """Apply selected cleaning fixes to the file.

    Sync endpoint (threadpool): KNN imputation + O(n²) fuzzy comparison are
    CPU work that must not run on the event loop."""
    if file_id not in service_storage:
        raise HTTPException(status_code=404, detail="File not found")
    
    service = service_storage[file_id]
    
    # Determine which issues to fix
    if request.auto_fix_all:
        selected_indices = list(range(len(service.issues)))
    else:
        selected_indices = request.selected_issue_indices
    
    # Apply cleaning (approved issues + any reviewer-edited values)
    cleaned_rows, fixes_applied = service.clean(selected_indices, overrides=request.overrides)
    
    # Create new service instance for cleaned data
    cleaned_service = DataCleaningService()
    cleaned_service.headers = service.headers
    cleaned_service.rows = cleaned_rows
    cleaned_service.original_rows = service.original_rows
    
    # Store cleaned service for download
    service_storage[f"{file_id}_cleaned"] = cleaned_service
    
    return CleaningResult(
        original_rows=len(service.original_rows),
        cleaned_rows=len(cleaned_rows),
        issues_found=len(service.issues),
        issues_fixed=fixes_applied,
        issues=service.issues,
        preview=cleaned_rows[:5],
        download_url=f"/api/v1/download/{file_id}_cleaned"
    )


@router.get("/download/{file_id}")
async def download_cleaned_file(file_id: str, format: str = "csv"):
    """Download the cleaned file."""
    if file_id not in service_storage:
        raise HTTPException(status_code=404, detail="File not found")
    
    service = service_storage[file_id]
    
    if format == "csv":
        content = service.to_csv()
        media_type = "text/csv"
        filename = "cleaned_data.csv"
    elif format == "json":
        content = service.to_json()
        media_type = "application/json"
        filename = "cleaned_data.json"
    else:
        raise HTTPException(status_code=400, detail="Unsupported format. Use 'csv' or 'json'")
    
    return StreamingResponse(
        io.BytesIO(content),
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.get("/preview/{file_id}")
async def get_preview(file_id: str, rows: int = 10):
    """Get a preview of the data."""
    if file_id not in service_storage:
        raise HTTPException(status_code=404, detail="File not found")
    
    service = service_storage[file_id]
    return service.get_preview(rows)


@router.delete("/file/{file_id}")
async def delete_file(file_id: str):
    """Delete uploaded file and associated data."""
    if file_id in file_storage:
        del file_storage[file_id]
    if file_id in service_storage:
        del service_storage[file_id]
    if f"{file_id}_cleaned" in service_storage:
        del service_storage[f"{file_id}_cleaned"]
    
    return {"message": "File deleted successfully"}