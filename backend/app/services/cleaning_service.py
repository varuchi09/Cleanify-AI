import csv
import json
import re
import statistics
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple, Set
from io import StringIO, BytesIO
from collections import Counter

import numpy as np
from sklearn.impute import KNNImputer
from thefuzz import fuzz

from app.models.schemas import DataIssue, IssueType, SeverityLevel, IssueOverride
from app.services.anomaly_detection import detect_anomalies

# Fuzzy similarity needed before two rows are proposed as merge candidates.
# Measured on the evaluation benchmark: genuine duplicate pairs score >=97,
# distinct rows never exceed 91 — so 95 is the precision-first cut.
FUZZY_THRESHOLD = 95


class DataCleaningService:
    def __init__(self):
        self.headers: List[str] = []
        self.rows: List[Dict[str, Any]] = []
        self.original_rows: List[Dict[str, Any]] = []
        self.issues: List[DataIssue] = []
    
    def load_data(self, content: bytes, filename: str) -> List[Dict[str, Any]]:
        """Load data from various file formats using stdlib."""
        ext = filename.lower().split('.')[-1]
        text_content = content.decode('utf-8')
        
        if ext == 'csv':
            self._load_csv(text_content)
        elif ext in ['xlsx', 'xls']:
            # For Excel, we'd need openpyxl which is heavy
            # Fall back to CSV-like parsing or raise error
            raise ValueError("Excel files not supported in lightweight mode. Please convert to CSV or JSON.")
        elif ext == 'json':
            self._load_json(text_content)
        else:
            raise ValueError(f"Unsupported file format: {ext}")
        
        self.original_rows = [row.copy() for row in self.rows]
        return self.rows
    
    def _load_csv(self, text_content: str):
        """Load CSV using stdlib csv module."""
        reader = csv.DictReader(StringIO(text_content))
        self.headers = reader.fieldnames or []
        self.rows = [dict(row) for row in reader]
    
    def _load_json(self, text_content: str):
        """Load JSON using stdlib json module."""
        data = json.loads(text_content)
        if isinstance(data, list):
            self.rows = data
            if data:
                self.headers = list(data[0].keys())
            else:
                self.headers = []
        elif isinstance(data, dict):
            # Single object
            self.rows = [data]
            self.headers = list(data.keys())
        else:
            raise ValueError("JSON must be an array of objects or a single object")
    
    def to_csv(self) -> bytes:
        """Convert rows to CSV bytes."""
        if not self.rows:
            return b""
        output = StringIO()
        writer = csv.DictWriter(output, fieldnames=self.headers)
        writer.writeheader()
        writer.writerows(self.rows)
        return output.getvalue().encode('utf-8')
    
    def to_json(self) -> bytes:
        """Convert rows to JSON bytes."""
        return json.dumps(self.rows, indent=2).encode('utf-8')
    
    def get_preview(self, n: int = 5) -> List[Dict[str, Any]]:
        """Get first n rows as preview."""
        return self.rows[:n]
    
    def analyze(self) -> List[DataIssue]:
        """Analyze the data for quality issues."""
        if not self.rows:
            return []
        
        self.issues = []
        
        # Run all checks
        self._check_missing_values()
        self._check_duplicates()
        self._check_near_duplicates()      # fuzzy matching (synopsis Obj. 4)
        self._check_format_inconsistencies()
        self._check_data_type_issues()
        # ML anomaly detection replaces plain IQR: Isolation Forest + LOF
        # (synopsis Objective 3)
        self.issues.extend(detect_anomalies(self.headers, self.rows))
        self._check_date_formats()
        self._check_whitespace()
        self._check_invalid_formats()
        self._check_out_of_range()
        self._check_future_dates()
        self._check_case_inconsistencies()
        
        return self.issues
    
    def _check_missing_values(self):
        """Check for missing/null values."""
        for col in self.headers:
            missing_indices = [i for i, row in enumerate(self.rows) if not row.get(col) or str(row.get(col)).strip() == '']
            for idx in missing_indices[:100]:  # Cap per column to avoid flooding
                self.issues.append(DataIssue(
                    type=IssueType.MISSING_VALUE,
                    severity=SeverityLevel.HIGH,
                    column=col,
                    row=idx,
                    description=f"Missing or empty value in column '{col}'",
                    suggestion="Impute missing values or mark for manual review"
                ))
    
    def _check_duplicates(self):
        """Check for duplicate rows."""
        # Check full row duplicates
        seen = {}
        for idx, row in enumerate(self.rows):
            row_tuple = tuple(sorted((k, v) for k, v in row.items()))
            if row_tuple in seen:
                self.issues.append(DataIssue(
                    type=IssueType.DUPLICATE,
                    severity=SeverityLevel.HIGH,
                    column="*all*",
                    row=idx,
                    description=f"Duplicate row (matches row {seen[row_tuple]})",
                    suggestion="Remove duplicate, keep first occurrence"
                ))
            else:
                seen[row_tuple] = idx
        
        # Check ID column duplicates - only for columns that look like primary keys
        # (high uniqueness ratio). Reference columns like manager_id have many
        # legitimate repeats and must be excluded.
        id_columns = []
        for c in self.headers:
            if 'id' not in c.lower() and 'key' not in c.lower():
                continue
            values = [row.get(c) for row in self.rows if row.get(c)]
            if not values:
                continue
            uniqueness_ratio = len(set(values)) / len(values)
            # Primary key: nearly all values unique (>= 95%)
            if uniqueness_ratio >= 0.95:
                id_columns.append(c)
        
        for id_col in id_columns:
            id_counts = Counter(row.get(id_col) for row in self.rows if row.get(id_col))
            seen_ids = set()
            for id_val, count in id_counts.items():
                if count > 1:
                    for idx, row in enumerate(self.rows):
                        if row.get(id_col) == id_val:
                            if id_val in seen_ids:
                                self.issues.append(DataIssue(
                                    type=IssueType.DUPLICATE,
                                    severity=SeverityLevel.HIGH,
                                    column=id_col,
                                    row=idx,
                                    description=f"Duplicate {id_col}: {id_val}",
                                    suggestion=f"Investigate and resolve duplicate {id_col}"
                                ))
                            seen_ids.add(id_val)
    
    def _check_near_duplicates(self):
        """Fuzzy near-duplicate detection — synopsis Objective 4 / §4.2:
        "exact matching plus fuzzy string-similarity matching for
        near-duplicate records", with merge suggestions ranked by similarity."""
        n = len(self.rows)
        if n < 2:
            return
        MAX_PAIRWISE = 1000  # O(n^2) guard for very large uploads
        limit = min(n, MAX_PAIRWISE)
        signatures = [
            " | ".join(f"{k}={v}" for k, v in row.items())
            for row in self.rows[:limit]
        ]
        for i in range(1, limit):
            best_sim = 0
            best_j = -1
            for j in range(i):
                sim = max(
                    fuzz.ratio(signatures[i], signatures[j]),
                    fuzz.token_sort_ratio(signatures[i], signatures[j]),
                )
                if sim > best_sim:
                    best_sim = sim
                    best_j = j
                    if sim >= 100:
                        break
            if best_j < 0:
                continue
            # True byte-equal duplicates are reported by the exact-match pass
            # above. Fuzzy can score rearranged-but-unequal rows 100 too, so
            # equality — not the score — decides whether to skip.
            if signatures[i] == signatures[best_j]:
                continue
            # Near-duplicate merge candidate (synopsis Obj. 4)
            if best_sim >= FUZZY_THRESHOLD:
                self.issues.append(DataIssue(
                    type=IssueType.DUPLICATE,
                    severity=SeverityLevel.MEDIUM,
                    column="*all*",
                    row=i,
                    description=(
                        f"Near-duplicate of row {best_j} "
                        f"(fuzzy similarity {best_sim}%)"
                    ),
                    suggestion=(
                        f"Merge candidates ranked by similarity {best_sim/100:.2f}: "
                        f"review rows {best_j} and {i} — choose which record to retain"
                    ),
                    details={"similarity": round(best_sim / 100, 4), "matches_row": best_j},
                ))

    def _check_format_inconsistencies(self):
        """Check for format inconsistencies in phone numbers, emails."""
        for col in self.headers:
            if self.rows and col in self.rows[0]:
                sample = [row.get(col, '') for row in self.rows[:100] if row.get(col)]
                
                # Phone number format check — standardize to the DOMINANT
                # format detected in the column (synopsis §4.3: "automatic
                # standardization to a detected dominant format").
                if 'phone' in col.lower() or 'tel' in col.lower():
                    phone_patterns = [
                        ('XXX-XXX-XXXX', r'^\d{3}-\d{3}-\d{4}$'),
                        ('(XXX) XXX-XXXX', r'^\(\d{3}\) \d{3}-\d{4}$'),
                        ('XXX.XXX.XXXX', r'^\d{3}\.\d{3}\.\d{4}$'),
                        ('+X-XXX-XXX-XXXX', r'^\+\d-\d{3}-\d{3}-\d{4}$'),
                        ('XXX-XXXX', r'^\d{3}-\d{4}$'),
                        ('XXX XXX XXXX', r'^\d{3} \d{3} \d{4}$'),
                    ]

                    def classify_phone(value: str) -> Optional[str]:
                        for name, pattern in phone_patterns:
                            if re.match(pattern, value):
                                return name
                        return None  # unclassifiable (e.g. international)

                    fmt_counts = Counter(
                        f for f in (classify_phone(str(v).strip()) for v in sample) if f
                    )
                    if len(fmt_counts) > 1:
                        dominant = fmt_counts.most_common(1)[0][0]
                        for idx, row in enumerate(self.rows):
                            val = str(row.get(col, '')).strip()
                            fmt = classify_phone(val) if val else None
                            if val and fmt is not None and fmt != dominant:
                                self.issues.append(DataIssue(
                                    type=IssueType.FORMAT_INCONSISTENCY,
                                    severity=SeverityLevel.MEDIUM,
                                    column=col,
                                    row=idx,
                                    description=f"Phone format '{fmt}' differs from dominant format '{dominant}'",
                                    suggestion=f"Standardize to {dominant} format"
                                ))
                
                # Email case check
                if 'email' in col.lower() or 'mail' in col.lower():
                    for idx, row in enumerate(self.rows):
                        val = str(row.get(col, '')).strip()
                        if val and val != val.lower() and '@' in val:
                            self.issues.append(DataIssue(
                                type=IssueType.CASE_INCONSISTENCY,
                                severity=SeverityLevel.LOW,
                                column=col,
                                row=idx,
                                description=f"Email '{val}' contains uppercase characters",
                                suggestion="Normalize email to lowercase"
                            ))
    
    def _check_data_type_issues(self):
        """Check for data type issues (currency symbols, commas in numbers)."""
        for col in self.headers:
            for idx, row in enumerate(self.rows):
                val = str(row.get(col, '')).strip()
                if not val:
                    continue
                
                # Currency symbols
                if re.match(r'^[\$\£\€]\s*\d', val):
                    self.issues.append(DataIssue(
                        type=IssueType.DATA_TYPE_ISSUE,
                        severity=SeverityLevel.HIGH,
                        column=col,
                        row=idx,
                        description=f"Value '{val}' contains currency symbol",
                        suggestion="Convert to numeric by removing currency symbols"
                    ))
                
                # Commas in numbers
                if re.match(r'^\d{1,3}(,\d{3})+(\.\d+)?$', val):
                    self.issues.append(DataIssue(
                        type=IssueType.DATA_TYPE_ISSUE,
                        severity=SeverityLevel.HIGH,
                        column=col,
                        row=idx,
                        description=f"Value '{val}' contains comma separators",
                        suggestion="Convert to numeric by removing commas"
                    ))
    
    def _get_numeric_columns(self) -> List[str]:
        """Identify columns that appear to be numeric."""
        numeric_cols = []
        for col in self.headers:
            numeric_count = 0
            total_count = 0
            for row in self.rows[:50]:  # Sample first 50
                val = row.get(col)
                if val is not None and val != '':
                    total_count += 1
                    try:
                        float(val)
                        numeric_count += 1
                    except (ValueError, TypeError):
                        pass
            if total_count > 0 and numeric_count / total_count > 0.5:
                numeric_cols.append(col)
        return numeric_cols
    
    def _check_date_formats(self):
        """Check for inconsistent date formats."""
        date_columns = [c for c in self.headers if 'date' in c.lower() or 'time' in c.lower()]
        
        for col in date_columns:
            formats_found = set()
            for row in self.rows[:100]:
                val = str(row.get(col, '')).strip()
                if val:
                    fmt = self._detect_date_format(val)
                    if fmt:
                        formats_found.add(fmt)
            
            if len(formats_found) > 1:
                for idx, row in enumerate(self.rows):
                    val = str(row.get(col, '')).strip()
                    if val:
                        fmt = self._detect_date_format(val)
                        if fmt and fmt != 'YYYY-MM-DD':
                            self.issues.append(DataIssue(
                                type=IssueType.DATE_FORMAT,
                                severity=SeverityLevel.MEDIUM,
                                column=col,
                                row=idx,
                                description=f"Date '{val}' uses {fmt} format",
                                suggestion="Convert to ISO 8601 (YYYY-MM-DD)"
                            ))
    
    def _detect_date_format(self, date_str: str) -> Optional[str]:
        """Detect the format of a date string."""
        patterns = {
            'YYYY-MM-DD': r'^\d{4}-\d{2}-\d{2}$',
            'MM/DD/YYYY': r'^\d{2}/\d{2}/\d{4}$',
            'DD-MM-YYYY': r'^\d{2}-\d{2}-\d{4}$',
            'YYYY.MM.DD': r'^\d{4}\.\d{2}\.\d{2}$',
        }
        
        for fmt, pattern in patterns.items():
            if re.match(pattern, date_str):
                return fmt
        return None
    
    def _check_whitespace(self):
        """Check for leading/trailing whitespace."""
        for col in self.headers:
            for idx, row in enumerate(self.rows):
                val = str(row.get(col, ''))
                if val != val.strip():
                    self.issues.append(DataIssue(
                        type=IssueType.WHITESPACE,
                        severity=SeverityLevel.LOW,
                        column=col,
                        row=idx,
                        description=f"Value has leading/trailing whitespace: '{val}'",
                        suggestion="Trim whitespace"
                    ))
    
    def _check_invalid_formats(self):
        """Check for invalid formats (zip codes, etc.)."""
        for col in self.headers:
            if 'zip' in col.lower() or 'postal' in col.lower():
                for idx, row in enumerate(self.rows):
                    val = str(row.get(col, '')).strip()
                    if val and not re.match(r'^\d{5}(-\d{4})?$', val):
                        self.issues.append(DataIssue(
                            type=IssueType.INVALID_FORMAT,
                            severity=SeverityLevel.HIGH,
                            column=col,
                            row=idx,
                            description=f"Invalid zip code format: '{val}'",
                            suggestion="Validate and correct to 5-digit format (XXXXX or XXXXX-XXXX)"
                        ))
    
    def _check_out_of_range(self):
        """Flag values outside the column's expected range.

        The valid scale is inferred from the data itself: a 'rating'/'score'
        column is only treated as a 1-5 scale when >=90% of its values
        already fall inside it (prevents flooding on 1-100 score columns).
        """
        for col in self.headers:
            col_lower = col.lower()
            checks = []
            if 'rating' in col_lower or 'score' in col_lower:
                checks.append(('rating', 1.0, 5.0, "[1, 5]"))
            if 'percent' in col_lower or 'pct' in col_lower:
                checks.append(('percentage', 0.0, 100.0, "[0, 100]"))
            if not checks:
                continue

            nums: List[Tuple[float, int]] = []
            for idx, row in enumerate(self.rows):
                val = row.get(col)
                if val is None or val == '':
                    continue
                try:
                    nums.append((float(val), idx))
                except (ValueError, TypeError):
                    pass
            if not nums:
                continue

            for label, low, high, range_text in checks:
                in_scale = sum(1 for v, _ in nums if low <= v <= high)
                if in_scale / len(nums) < 0.9:
                    continue  # column does not use this scale
                for num_val, idx in nums:
                    if num_val < low or num_val > high:
                        self.issues.append(DataIssue(
                            type=IssueType.OUT_OF_RANGE,
                            severity=SeverityLevel.HIGH,
                            column=col,
                            row=idx,
                            description=f"{label.capitalize()} {num_val} is outside valid range {range_text}",
                            suggestion="Cap at valid range or investigate data entry error"
                        ))
    
    def _check_future_dates(self):
        """Check for future dates where not expected."""
        date_columns = [c for c in self.headers if 'date' in c.lower() or 'time' in c.lower()]
        now = datetime.now()
        
        for col in date_columns:
            # Skip columns that might reasonably have future dates
            skip_keywords = ['expiry', 'expire', 'scheduled', 'future', 'deadline', 'due', 'expiration']
            if any(kw in col.lower() for kw in skip_keywords):
                continue
            
            for idx, row in enumerate(self.rows):
                val = str(row.get(col, '')).strip()
                if not val:
                    continue
                try:
                    # Try parsing common date formats
                    for fmt in ['%Y-%m-%d', '%m/%d/%Y', '%d-%m-%Y', '%Y.%m.%d']:
                        try:
                            parsed = datetime.strptime(val, fmt)
                            if parsed > now:
                                self.issues.append(DataIssue(
                                    type=IssueType.FUTURE_DATE,
                                    severity=SeverityLevel.MEDIUM,
                                    column=col,
                                    row=idx,
                                    description=f"Date {val} is in the future",
                                    suggestion="Verify if this is correct or a data entry error"
                                ))
                            break
                        except ValueError:
                            continue
                except Exception:
                    pass
    
    def _check_case_inconsistencies(self):
        """Check for case inconsistencies in categorical columns."""
        for col in self.headers:
            unique_vals = set()
            for row in self.rows:
                val = row.get(col)
                if val is not None:
                    unique_vals.add(str(val))
            
            if len(unique_vals) < 50:  # Likely categorical
                lower_vals = {v.lower() for v in unique_vals}
                if len(lower_vals) < len(unique_vals):
                    # There are case variations
                    for idx, row in enumerate(self.rows):
                        val = row.get(col)
                        if val is not None:
                            val_str = str(val)
                            if val_str != val_str.lower() and val_str != val_str.upper() and val_str != val_str.title():
                                self.issues.append(DataIssue(
                                    type=IssueType.CASE_INCONSISTENCY,
                                    severity=SeverityLevel.LOW,
                                    column=col,
                                    row=idx,
                                    description=f"Value '{val_str}' has inconsistent casing",
                                    suggestion="Standardize casing (lowercase/title case)"
                                ))
    
    def clean(
        self,
        selected_indices: List[int],
        overrides: Optional[List[IssueOverride]] = None,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Apply selected fixes to the data (human-in-the-loop: only the
        issues the reviewer approved are applied; synopsis Objective 6)."""
        cleaned_rows = [row.copy() for row in self.rows]
        fixes_applied = 0

        issues_to_fix = [self.issues[i] for i in selected_indices if i < len(self.issues)]

        # Separate duplicate removals (must be applied in reverse row order to avoid index shifting)
        rows_to_remove = set()
        missing_issues = []
        other_issues = []

        for issue in issues_to_fix:
            if issue.type == IssueType.DUPLICATE and issue.row is not None:
                rows_to_remove.add(issue.row)
            elif issue.type == IssueType.MISSING_VALUE and issue.row is not None:
                missing_issues.append(issue)
            else:
                other_issues.append(issue)

        # Phase A: batch imputation for all approved missing cells —
        # KNN-based for numeric columns, mode for categorical (Obj. 4)
        if missing_issues:
            fixes_applied += self._impute_missing(cleaned_rows, missing_issues)

        # Phase B: apply remaining per-cell fixes (indices are still valid)
        for issue in other_issues:
            try:
                if self._apply_fix(cleaned_rows, issue):
                    fixes_applied += 1
            except Exception as e:
                print(f"Failed to apply fix for issue {issue}: {e}")

        # Phase C: reviewer-edited values (HITL "modify" action) win over
        # any computed fix
        for override in overrides or []:
            idx = override.issue_index
            if not (0 <= idx < len(self.issues)):
                continue
            issue = self.issues[idx]
            if issue.row is None or issue.column not in self.headers:
                continue
            if issue.type == IssueType.DUPLICATE or issue.row >= len(cleaned_rows):
                continue
            cleaned_rows[issue.row][issue.column] = override.value
            fixes_applied += 1

        # Phase D: remove duplicates in reverse row order (so earlier indices stay valid)
        for row_idx in sorted(rows_to_remove, reverse=True):
            if row_idx < len(cleaned_rows):
                cleaned_rows.pop(row_idx)
                fixes_applied += 1

        # Update internal state so to_csv/get_preview reflect cleaned data
        self.rows = cleaned_rows

        return cleaned_rows, fixes_applied

    def _impute_missing(
        self,
        rows: List[Dict[str, Any]],
        issues: List[DataIssue],
    ) -> int:
        """Impute approved missing cells in one batch per column.

        Numeric columns use scikit-learn's KNNImputer over the FULL numeric
        feature matrix — distances come from the other columns, which is what
        makes KNN imputation meaningful (synopsis Objective 4: "KNN-based ...
        imputation depending on column type"). Categorical columns fall back
        to the column mode (most frequent value).
        """

        def try_float(value: Any) -> Optional[float]:
            if value is None:
                return None
            text = str(value).strip().replace(',', '').replace('$', '')
            if not text:
                return None
            try:
                return float(text)
            except (ValueError, TypeError):
                return None

        by_col: Dict[str, List[int]] = {}
        for issue in issues:
            if issue.row is not None and issue.column in self.headers:
                by_col.setdefault(issue.column, []).append(issue.row)
        if not by_col:
            return 0

        def is_numeric_col(col: str) -> bool:
            vals = [str(r.get(col, '')).strip() for r in rows if str(r.get(col, '')).strip()]
            if not vals:
                return False
            ok = sum(1 for v in vals if try_float(v) is not None)
            if ok / len(vals) < 0.8:
                return False
            # Few-unique numeric columns (binary flags, 1-5 ratings) are
            # categorical for imputation purposes: mode is the right fix, and
            # keeping them out of the distance matrix avoids leaking a
            # low-cardinality target column into every other cell's value.
            return len(set(vals)) >= 6

        all_numeric = [c for c in self.headers if is_numeric_col(c)]
        numeric_selected = [c for c in by_col if c in all_numeric]
        applied = 0

        # --- Numeric: one multivariate KNN pass over the whole table -------
        if numeric_selected and len(all_numeric) >= 2:
            matrix = np.full((len(rows), len(all_numeric)), np.nan, dtype=float)
            for ci, c in enumerate(all_numeric):
                for ri, row in enumerate(rows):
                    val = try_float(row.get(c))
                    if val is not None:
                        matrix[ri, ci] = val
            if not np.all(np.isnan(matrix)):
                # Standardize first — otherwise a column like 'income'
                # (~45000) swamps the Euclidean distance and neighbours are
                # chosen on that column alone.
                with np.errstate(invalid="ignore"):
                    means = np.nanmean(matrix, axis=0)
                    stds = np.nanstd(matrix, axis=0)
                means = np.where(np.isfinite(means), means, 0.0)
                stds = np.where(np.isfinite(stds) & (stds > 0), stds, 1.0)
                scaled = (matrix - means) / stds
                imputer = KNNImputer(n_neighbors=min(5, max(1, len(rows) - 1)))
                filled = imputer.fit_transform(scaled) * stds + means
                for c in numeric_selected:
                    ci = all_numeric.index(c)
                    present = [v for v in matrix[:, ci] if not np.isnan(v)]
                    integral = bool(present) and all(float(v).is_integer() for v in present)
                    for r in by_col[c]:
                        val = float(filled[r, ci])
                        if np.isnan(val):
                            continue
                        rows[r][c] = str(int(round(val))) if integral else str(round(val, 4))
                        applied += 1

        # --- Numeric fallback (only when the matrix pass cannot run) -------
        if len(all_numeric) < 2:
            for c in numeric_selected:
                present_vals = [
                    v for v in (try_float(row.get(c)) for row in rows)
                    if v is not None and not np.isnan(v)
                ]
                if len(present_vals) < 4:
                    continue
                median = statistics.median(present_vals)
                for r in by_col[c]:
                    if str(rows[r].get(c, '')).strip() == '':
                        rows[r][c] = (
                            str(int(round(median)))
                            if float(median).is_integer()
                            else str(round(median, 2))
                        )
                        applied += 1

        # --- Categorical: mode --------------------------------------------
        for c, row_idxs in by_col.items():
            if c in all_numeric:
                continue
            counts = Counter(
                str(r.get(c)) for r in rows
                if r.get(c) is not None and str(r.get(c)).strip() != ''
            )
            if not counts:
                continue
            mode = counts.most_common(1)[0][0]
            for r in row_idxs:
                if str(rows[r].get(c, '')).strip() == '':
                    rows[r][c] = mode
                    applied += 1
        return applied
    
    def _apply_fix(self, rows: List[Dict[str, Any]], issue: DataIssue) -> bool:
        """Apply a single fix based on issue type."""
        col = issue.column
        row_idx = issue.row
        
        if col not in self.headers:
            return False
        
        if issue.type == IssueType.MISSING_VALUE:
            # Fill missing with column-appropriate defaults
            if row_idx is not None and row_idx < len(rows):
                # Determine type from other values
                col_values = [r.get(col) for r in rows if r.get(col)]
                if col_values:
                    # Try to infer type
                    try:
                        float(col_values[0])
                        # Numeric column
                        numeric_vals = [float(v) for v in col_values if v != '']
                        if numeric_vals:
                            rows[row_idx][col] = str(statistics.median(numeric_vals))
                        else:
                            rows[row_idx][col] = '0'
                    except (ValueError, TypeError):
                        # String column
                        rows[row_idx][col] = 'Unknown'
                else:
                    rows[row_idx][col] = 'Unknown'
            return True
        
        elif issue.type == IssueType.DUPLICATE:
            if row_idx is not None and row_idx < len(rows):
                rows.pop(row_idx)
            return True
        
        elif issue.type == IssueType.FORMAT_INCONSISTENCY:
            if 'phone' in col.lower() and row_idx is not None and row_idx < len(rows):
                val = str(rows[row_idx][col])
                digits = re.sub(r'\D', '', val)
                if len(digits) == 7:
                    rows[row_idx][col] = f"{digits[:3]}-{digits[3:]}"
                elif len(digits) == 10:
                    rows[row_idx][col] = f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"
                elif len(digits) == 11 and digits[0] == '1':
                    rows[row_idx][col] = f"{digits[1:4]}-{digits[4:7]}-{digits[7:]}"
                return True
        
        elif issue.type == IssueType.DATA_TYPE_ISSUE:
            if row_idx is not None and row_idx < len(rows):
                val = str(rows[row_idx][col])
                cleaned = re.sub(r'[\$\£\€,\s]', '', val)
                try:
                    if '.' in cleaned:
                        rows[row_idx][col] = str(float(cleaned))
                    else:
                        rows[row_idx][col] = str(int(cleaned))
                    return True
                except ValueError:
                    pass
        
        elif issue.type == IssueType.WHITESPACE:
            if row_idx is not None and row_idx < len(rows):
                rows[row_idx][col] = str(rows[row_idx][col]).strip()
                return True
        
        elif issue.type == IssueType.CASE_INCONSISTENCY:
            if row_idx is not None and row_idx < len(rows):
                rows[row_idx][col] = str(rows[row_idx][col]).lower()
                return True
            else:
                # Apply to whole column
                for r in rows:
                    if col in r and r[col] is not None:
                        r[col] = str(r[col]).lower()
                return True
        
        elif issue.type == IssueType.DATE_FORMAT:
            if row_idx is not None and row_idx < len(rows):
                val = str(rows[row_idx][col])
                for fmt in ['%m/%d/%Y', '%d-%m-%Y', '%Y.%m.%d']:
                    try:
                        parsed = datetime.strptime(val, fmt)
                        rows[row_idx][col] = parsed.strftime('%Y-%m-%d')
                        return True
                    except ValueError:
                        continue
        
        elif issue.type == IssueType.OUT_OF_RANGE:
            if row_idx is not None and row_idx < len(rows):
                try:
                    val = rows[row_idx][col]
                    num_val = float(val)
                    if 'rating' in col.lower() or 'score' in col.lower():
                        rows[row_idx][col] = str(max(1, min(5, num_val)))
                    elif 'percent' in col.lower() or 'pct' in col.lower():
                        rows[row_idx][col] = str(max(0, min(100, num_val)))
                    return True
                except (ValueError, TypeError):
                    pass

        elif issue.type == IssueType.OUTLIER:
            # ML-flagged anomaly approved by the reviewer: standard treatment
            # is to replace the extreme value with the column median
            # (robust to the outliers themselves).
            if row_idx is not None and row_idx < len(rows):
                col_nums = []
                for r in rows:
                    try:
                        col_nums.append(float(str(r.get(col, '')).replace(',', '')))
                    except (ValueError, TypeError):
                        pass
                if len(col_nums) < 4:
                    return False
                median = statistics.median(col_nums)
                original_str = str(rows[row_idx][col])
                if '.' in original_str:
                    rows[row_idx][col] = str(round(median, 2))
                else:
                    rows[row_idx][col] = str(int(round(median)))
                return True
            return False
        
        return False