"""
ML anomaly detection — synopsis Objective 3:

    "To implement machine-learning-based anomaly detection (Isolation Forest,
     Local Outlier Factor) to identify outlier values and records without
     relying on labelled data."

Methodology §4.2: "Isolation Forest and Local Outlier Factor applied per
numerical column and across multivariate feature combinations."

Both models are unsupervised and shipped by scikit-learn; Isolation Forest
follows Liu, Ting & Zhou (2008), cited in the synopsis literature review.
"""
from __future__ import annotations

import warnings
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor

from app.models.schemas import DataIssue, IssueType, SeverityLevel
from app.services.profiling import infer_column_type

RANDOM_STATE = 42          # reproducible detections (synopsis §4.1 benchmark)
CONTAMINATION = 0.04         # expected outlier fraction per model (precision-first)
MIN_UNIVARIATE = 6          # minimum points to fit a 1-D model
MIN_LOF = 10                # LOF needs enough neighbours to be meaningful
MIN_MULTIVARIATE = 10       # minimum complete rows for the multivariate pass
MIN_CARDINALITY = 6         # skip near-binary/low-cardinality numeric columns


def _to_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    text = str(value).strip().replace(",", "").replace("$", "")
    if not text:
        return None
    try:
        return float(text)
    except (ValueError, TypeError):
        return None


def _numeric_columns(headers: List[str], rows: List[Dict[str, Any]]) -> Dict[str, List[Optional[float]]]:
    """Return {column: per-row float value (None when not parseable)} for
    columns that are numeric-dominant and actually vary.

    Identifier-like columns (zip codes, employee numbers — high uniqueness +
    id/key/code in the name) are excluded: a distant zip code is not a data
    error. Low-cardinality columns (binary targets etc.) are also skipped.
    """
    numeric: Dict[str, List[Optional[float]]] = {}
    for col in headers:
        values = [_to_float(row.get(col)) for row in rows]
        present = [v for v in values if v is not None]
        if len(present) < MIN_UNIVARIATE:
            continue
        if len(present) / len(values) <= 0.5:
            continue
        if len(set(present)) < 2:      # constant column — nothing to isolate
            continue
        raw_values = [row.get(col) for row in rows]
        if infer_column_type(col, raw_values) == "id":
            continue
        if len(set(present)) < MIN_CARDINALITY:
            continue
        numeric[col] = values
    return numeric


def detect_anomalies(headers: List[str], rows: List[Dict[str, Any]]) -> List[DataIssue]:
    """Run Isolation Forest + Local Outlier Factor per numeric column and on
    the multivariate numeric feature space. Returns aggregated DataIssues."""
    if not rows:
        return []

    numeric = _numeric_columns(headers, rows)
    if not numeric:
        return []

    # (column, row) -> {"detectors": set, "scores": {detector: score}}
    flags: Dict[Tuple[str, int], Dict[str, Any]] = {}

    def mark(col: str, row_idx: int, detector: str, score: float) -> None:
        entry = flags.setdefault((col, row_idx), {"detectors": set(), "scores": {}})
        entry["detectors"].add(detector)
        entry["scores"][detector] = round(float(score), 4)

    # ------------------------------------------------------------------ #
    # 1. Univariate pass — one model pair per numerical column
    # ------------------------------------------------------------------ #
    for col, values in numeric.items():
        pairs = [(i, v) for i, v in enumerate(values) if v is not None]
        if len(pairs) < MIN_UNIVARIATE:
            continue
        row_idx = [i for i, _ in pairs]
        arr = np.asarray([v for _, v in pairs], dtype=float).reshape(-1, 1)

        # Isolation Forest
        if float(np.ptp(arr)) > 0:
            iso = IsolationForest(
                n_estimators=100,
                contamination=CONTAMINATION,
                random_state=RANDOM_STATE,
            )
            pred = iso.fit_predict(arr)
            scores = iso.decision_function(arr)
            for pos, i in enumerate(row_idx):
                if pred[pos] == -1:
                    mark(col, i, "Isolation Forest", scores[pos])

        # Local Outlier Factor
        if len(arr) >= MIN_LOF:
            lof = LocalOutlierFactor(
                n_neighbors=min(20, len(arr) - 1),
                contamination=CONTAMINATION,
            )
            with warnings.catch_warnings():
                # Duplicate values in a column make LOF's k-distance graph
                # degenerate; results remain usable for flagging.
                warnings.filterwarnings(
                    "ignore", message="Duplicate values are leading to incorrect results"
                )
                pred = lof.fit_predict(arr)
            scores = lof.negative_outlier_factor_
            for pos, i in enumerate(row_idx):
                if pred[pos] == -1:
                    mark(col, i, "Local Outlier Factor", scores[pos])

    # ------------------------------------------------------------------ #
    # 2. Multivariate pass — both models over the combined feature space
    # ------------------------------------------------------------------ #
    cols = list(numeric.keys())
    complete: List[int] = []
    matrix_rows: List[List[float]] = []
    for i in range(len(rows)):
        vals = [numeric[c][i] for c in cols]
        if all(v is not None for v in vals):
            complete.append(i)
            matrix_rows.append([float(v) for v in vals])

    if len(cols) >= 2 and len(complete) >= MIN_MULTIVARIATE:
        M = np.asarray(matrix_rows, dtype=float)
        if float(np.ptp(M)) > 0:
            # Standardize features: LOF is distance-based and would otherwise
            # be decided by the largest-magnitude column alone.
            std = M.std(axis=0)
            std[std == 0] = 1.0
            mean = M.mean(axis=0)
            z = np.abs((M - mean) / std)
            Ms = (M - mean) / std

            def strongest_feature(pos: int) -> str:
                return cols[int(np.argmax(z[pos]))]

            if float(np.ptp(M, axis=0).max()) > 0:
                iso = IsolationForest(
                    n_estimators=100,
                    contamination=CONTAMINATION,
                    random_state=RANDOM_STATE,
                )
                pred = iso.fit_predict(Ms)
                scores = iso.decision_function(Ms)
                for pos, i in enumerate(complete):
                    if pred[pos] == -1:
                        mark(strongest_feature(pos), i, "Isolation Forest (multivariate)", scores[pos])

            if len(complete) >= MIN_MULTIVARIATE:
                lof = LocalOutlierFactor(
                    n_neighbors=min(20, len(complete) - 1),
                    contamination=CONTAMINATION,
                )
                with warnings.catch_warnings():
                    warnings.filterwarnings(
                        "ignore", message="Duplicate values are leading to incorrect results"
                    )
                    pred = lof.fit_predict(Ms)
                scores = lof.negative_outlier_factor_
                for pos, i in enumerate(complete):
                    if pred[pos] == -1:
                        mark(strongest_feature(pos), i, "Local Outlier Factor (multivariate)", scores[pos])

    # ------------------------------------------------------------------ #
    # 3. Aggregate flags into DataIssues
    # ------------------------------------------------------------------ #
    issues: List[DataIssue] = []
    for (col, row_idx), info in sorted(flags.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        detectors = info["detectors"]
        has_iso = any(d.startswith("Isolation Forest") for d in detectors)
        has_lof = any(d.startswith("Local Outlier Factor") for d in detectors)
        # Model agreement (both families flag the point) => higher severity
        severity = SeverityLevel.HIGH if (has_iso and has_lof) else SeverityLevel.MEDIUM
        value = rows[row_idx].get(col)
        detector_list = ", ".join(sorted(detectors))
        issues.append(DataIssue(
            type=IssueType.OUTLIER,
            severity=severity,
            column=col,
            row=row_idx,
            description=(
                f"ML anomaly detection flagged value '{value}' in column '{col}' "
                f"as an outlier ({detector_list})"
            ),
            suggestion=(
                "If incorrect, approve to replace it with the column median "
                "(robust outlier treatment); reject to keep the value. "
                "Flagged without labels by Isolation Forest / Local Outlier Factor"
            ),
            details={
                "detectors": sorted(detectors),
                "scores": info["scores"],
                "models_agree": has_iso and has_lof,
            },
        ))
    return issues
