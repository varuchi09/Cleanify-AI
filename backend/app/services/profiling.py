"""
Dataset profiling — synopsis Objective 1:

    "To design a system that automatically profiles a tabular dataset and
     identifies its column types, distributions, and cardinality."

Pure-stdlib implementation so profiling stays fast and dependency-light.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Optional

# Patterns used for column type inference
_DATE_PATTERNS = (
    re.compile(r"^\d{4}-\d{2}-\d{2}$"),
    re.compile(r"^\d{2}/\d{2}/\d{4}$"),
    re.compile(r"^\d{2}-\d{2}-\d{4}$"),
    re.compile(r"^\d{4}\.\d{2}\.\d{2}$"),
)
_BOOL_VALUES = {"true", "false", "yes", "no"}
_INT_RE = re.compile(r"^[+-]?\d+$")


def _parse_float(value: Any) -> Optional[float]:
    """Lenient numeric parse (tolerates currency symbols / thousands commas)."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    text = text.replace(",", "").replace("$", "").replace("£", "").replace("€", "")
    try:
        return float(text)
    except (ValueError, TypeError):
        return None


def _looks_int(value: Any) -> bool:
    return bool(_INT_RE.match(str(value).strip()))


def _is_date(value: Any) -> bool:
    text = str(value).strip()
    return any(p.match(text) for p in _DATE_PATTERNS)


def infer_column_type(name: str, values: List[Any]) -> str:
    """Infer a semantic column type from observed values."""
    non_empty = [v for v in values if v is not None and str(v).strip() != ""]
    if not non_empty:
        return "empty"

    n = len(non_empty)
    str_vals = [str(v).strip() for v in non_empty]
    unique = len(set(str_vals))
    lname = name.lower()

    n_float = sum(1 for v in non_empty if _parse_float(v) is not None)
    n_int = sum(1 for v in non_empty if _looks_int(v))
    n_date = sum(1 for v in non_empty if _is_date(v))
    n_bool = sum(1 for v in str_vals if v.lower() in _BOOL_VALUES)

    if n_date / n > 0.8:
        return "date"
    if n_bool / n > 0.8 and n_int / n < 0.8:
        return "boolean"

    # Identifier columns: name suggests a key AND values are (nearly) unique
    if ("id" in lname or "key" in lname or "code" in lname) and unique / n > 0.9:
        return "id"

    if n_int / n > 0.9:
        return "integer"
    if n_float / n > 0.8:
        return "float"
    if unique <= 50 and unique / n < 0.5:
        return "categorical"
    return "text"


def _numeric_stats(values: List[float]) -> Dict[str, Any]:
    ordered = sorted(values)
    n = len(ordered)
    stats: Dict[str, Any] = {
        "min": ordered[0],
        "max": ordered[-1],
        "mean": round(sum(ordered) / n, 4),
        "median": round(ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2, 4),
        "q1": round(ordered[n // 4], 4),
        "q3": round(ordered[(3 * n) // 4], 4),
    }
    if n > 1:
        mean = stats["mean"]
        stats["std"] = round((sum((v - mean) ** 2 for v in ordered) / (n - 1)) ** 0.5, 4)
    else:
        stats["std"] = 0.0
    return stats


def profile_column(name: str, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Profile a single column: type, missingness, cardinality, distribution."""
    values = [row.get(name) for row in rows]
    total = len(values)
    non_empty = [v for v in values if v is not None and str(v).strip() != ""]
    missing = total - len(non_empty)
    str_vals = [str(v).strip() for v in non_empty]
    unique = len(set(str_vals))

    col_type = infer_column_type(name, values)
    profile: Dict[str, Any] = {
        "name": name,
        "inferred_type": col_type,
        "count": total,
        "missing": missing,
        "missing_pct": round(100 * missing / total, 2) if total else 0.0,
        "unique": unique,
        "cardinality": round(unique / len(non_empty), 4) if non_empty else 0.0,
        "stats": None,
        "top_values": None,
        "samples": str_vals[:5],
    }

    if col_type in ("integer", "float", "id") :
        nums = [n for n in (_parse_float(v) for v in non_empty) if n is not None]
        # Only attach stats when the column is genuinely numeric-dominant
        if col_type in ("integer", "float") and len(nums) >= max(2, int(0.8 * len(non_empty))):
            profile["stats"] = _numeric_stats(nums)
    if col_type in ("categorical", "boolean", "text", "date", "id"):
        counts = Counter(str_vals).most_common(5)
        profile["top_values"] = [{"value": v, "count": c} for v, c in counts]

    return profile


def profile_dataset(headers: List[str], rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Full dataset profile (synopsis Objective 1)."""
    if not rows:
        return {
            "rows": 0,
            "columns": len(headers),
            "total_cells": 0,
            "missing_cells": 0,
            "missing_pct": 0.0,
            "duplicate_rows": 0,
            "numeric_columns": 0,
            "categorical_columns": 0,
            "column_profiles": [],
        }

    column_profiles = [profile_column(col, rows) for col in headers]

    total_cells = len(rows) * len(headers)
    missing_cells = sum(p["missing"] for p in column_profiles)

    # Exact duplicate rows
    seen: Counter = Counter(tuple(sorted((k, str(v)) for k, v in row.items())) for row in rows)
    duplicate_rows = sum(c - 1 for c in seen.values() if c > 1)

    type_counts = Counter(p["inferred_type"] for p in column_profiles)
    return {
        "rows": len(rows),
        "columns": len(headers),
        "total_cells": total_cells,
        "missing_cells": missing_cells,
        "missing_pct": round(100 * missing_cells / total_cells, 2) if total_cells else 0.0,
        "duplicate_rows": duplicate_rows,
        "numeric_columns": type_counts.get("integer", 0) + type_counts.get("float", 0),
        "categorical_columns": type_counts.get("categorical", 0) + type_counts.get("boolean", 0),
        "column_profiles": column_profiles,
    }
