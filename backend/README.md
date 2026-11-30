# AI Data Cleaning Assistant - Backend

Python FastAPI backend for intelligent data cleaning and quality assessment.

## Features

- **Multi-format Support**: CSV, Excel (.xlsx, .xls), JSON
- **Automated Quality Analysis**: Detects 12+ types of data quality issues
- **AI-Powered Suggestions**: Intelligent fix recommendations
- **Interactive Cleaning**: Select specific issues to fix
- **RESTful API**: Easy integration with frontend

## Detected Issue Types

| Category | Issues Detected |
|----------|----------------|
| **Completeness** | Missing values, NULL detection |
| **Uniqueness** | Duplicate rows, duplicate IDs |
| **Consistency** | Format inconsistencies (phone, email, dates), case variations |
| **Validity** | Data type issues, invalid formats (zip codes), out-of-range values |
| **Accuracy** | Statistical outliers (IQR method), future dates |

## Quick Start

### Prerequisites

- Python 3.10+
- pip or poetry

### Installation

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Copy environment file
cp .env.example .env
# Edit .env with your API keys (optional)
```

### Running the Server

```bash
# Development mode with auto-reload
uvicorn app.main:app --reload --port 8000

# Production mode
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The API will be available at:
- **API**: http://localhost:8000
- **Docs (Swagger)**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **Health Check**: http://localhost:8000/api/v1/health

## API Endpoints

### File Upload
```bash
POST /api/v1/upload
Content-Type: multipart/form-data

# Returns file_id for subsequent operations
```

### Analyze Data Quality
```bash
POST /api/v1/analyze/{file_id}

# Returns list of detected issues with severity and suggestions
```

### Clean Data
```bash
POST /api/v1/clean/{file_id}
Content-Type: application/json

{
  "selected_issue_indices": [0, 1, 5],
  "auto_fix_all": false
}

# Returns cleaning results and download URL
```

### Download Cleaned Data
```bash
GET /api/v1/download/{file_id}?format=csv

# Returns cleaned file as download
```

### Preview Data
```bash
GET /api/v1/preview/{file_id}?rows=10

# Returns first N rows of data
```

## Project Structure

```
backend/
├── app/
│   ├── api/
│   │   └── v1/
│   │       └── cleaning.py      # API endpoints
│   ├── core/
│   │   └── config.py            # Configuration settings
│   ├── models/
│   │   └── schemas.py           # Pydantic models
│   ├── services/
│   │   └── cleaning_service.py  # Core cleaning logic
│   └── main.py                  # FastAPI app entry point
├── requirements.txt
├── .env.example
└── README.md
```

## Data Cleaning Service Details

The `DataCleaningService` class implements comprehensive data quality checks:

### Missing Value Detection
- Identifies NULL/NaN values in all columns
- Suggests imputation strategies per column type

### Duplicate Detection
- Full row duplicates
- Primary key / ID column duplicates

### Format Standardization
- Phone numbers: Multiple formats → XXX-XXXX
- Emails: Uppercase → lowercase
- Dates: Multiple formats → ISO 8601 (YYYY-MM-DD)

### Data Type Correction
- Currency strings ($92,000) → numeric (92000)
- Comma-separated numbers (87,500.00) → float (87500.0)

### Outlier Detection (IQR Method)
- Mild outliers: 1.5 × IQR
- Extreme outliers: 3.0 × IQR
- Column-specific analysis

### Range Validation
- Ratings/Scores: [1, 5]
- Percentages: [0, 100]
- Custom range rules

### Whitespace Cleaning
- Leading/trailing spaces in string columns

## Testing with Sample Data

The project includes sample datasets in `../dummy_db/`:

```bash
# Test with the dirty employee data
curl -X POST "http://localhost:8000/api/v1/upload" \
  -F "file=@../dummy_db/employees_dirty.sql"

# Then analyze
curl -X POST "http://localhost:8000/api/v1/analyze/{file_id}"

# Clean selected issues
curl -X POST "http://localhost:8000/api/v1/clean/{file_id}" \
  -H "Content-Type: application/json" \
  -d '{"selected_issue_indices": [0, 1, 2], "auto_fix_all": false}'
```

## Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `OPENAI_API_KEY` | OpenAI API key for LLM features | No |
| `ANTHROPIC_API_KEY` | Anthropic API key for LLM features | No |

## Extending the Service

To add new issue detectors:

1. Add new `IssueType` in `app/models/schemas.py`
2. Implement `_check_<issue_type>()` method in `DataCleaningService`
3. Call the new method in `analyze()`
4. Add fix logic in `_apply_fix()`

## License

MIT License