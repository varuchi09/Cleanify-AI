"""
Local end-to-end test of the synopsis-aligned ML pipeline:
profiling -> detection (rules + IsolationForest/LOF + fuzzy) -> clean
(KNN imputation + overrides) -> synthetic-corruption evaluation.

Run from backend/:  venv\\Scripts\\python.exe test_ml_pipeline.py
"""
import json
import time
from collections import Counter
from pathlib import Path

from app.services.cleaning_service import DataCleaningService
from app.services.profiling import profile_dataset
from app.services.evaluation import run_benchmark

SAMPLE = Path(__file__).resolve().parent.parent / "frontend" / "public" / "dummy_db" / "employees_dirty.csv"


def main() -> None:
    content = SAMPLE.read_bytes()
    svc = DataCleaningService()
    rows = svc.load_data(content, "employees_dirty.csv")
    print(f"[1] Loaded {len(rows)} rows, {len(svc.headers)} columns")

    profile = profile_dataset(svc.headers, rows)
    print(f"[2] Profile: {profile['rows']} rows, missing {profile['missing_pct']}%, "
          f"numeric={profile['numeric_columns']} cat={profile['categorical_columns']}, "
          f"dup_rows={profile['duplicate_rows']}")
    types = [(p['name'], p['inferred_type']) for p in profile['column_profiles']]
    print(f"    types: {types}")

    issues = svc.analyze()
    counts = Counter(i.type.value for i in issues)
    print(f"[3] Detected {len(issues)} issues: {dict(counts)}")
    outliers = [i for i in issues if i.type.value == "Outlier"]
    for o in outliers[:5]:
        print(f"    outlier row={o.row} col={o.column} sev={o.severity.value} "
              f"detectors={o.details.get('detectors') if o.details else None}")
    near = [i for i in issues if i.type.value == "Duplicate" and i.details]
    for nd in near[:3]:
        print(f"    near-dup row={nd.row} sim={nd.details.get('similarity')}")

    cleaned, fixes = svc.clean(list(range(len(issues))))
    print(f"[4] Clean: {len(rows)} -> {len(cleaned)} rows, {fixes} fixes applied")
    csv_out = svc.to_csv()
    print(f"    CSV output {len(csv_out)} bytes")

    # Override test: manually set a value
    svc2 = DataCleaningService()
    svc2.load_data(content, "employees_dirty.csv")
    svc2.analyze()
    missing_idx = next((i for i, x in enumerate(svc2.issues) if x.type.value == "Missing Value"), None)
    if missing_idx is not None:
        from app.models.schemas import IssueOverride
        iss = svc2.issues[missing_idx]
        cleaned2, fixes2 = svc2.clean(
            [missing_idx],
            overrides=[IssueOverride(issue_index=missing_idx, value="manual-review@example.com")],
        )
        got = cleaned2[iss.row][iss.column] if iss.row is not None and iss.row < len(cleaned2) else None
        print(f"[5] Override test: set {iss.column}[{iss.row}] -> {got!r} "
              f"({'OK' if got == 'manual-review@example.com' else 'FAIL'})")

    print("[6] Running synthetic-corruption evaluation ...")
    t0 = time.time()
    result = run_benchmark()
    elapsed = time.time() - t0
    print(f"    evaluation took {elapsed:.1f}s")
    det = result["detection"]["overall"]
    print(f"    detection overall: precision={det['precision']} recall={det['recall']} f1={det['f1']} "
          f"(tp={det['tp']} fp={det['fp']} fn={det['fn']})")
    for cat, m in result["detection"]["by_category"].items():
        print(f"      {cat:11s} P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f} "
              f"tp={m['tp']} fp={m['fp']} fn={m['fn']}")
    rep = result["repair"]["overall"]
    print(f"    repair overall: {rep['repaired']}/{rep['injected']} = {rep['accuracy']}")
    for cat, m in result["repair"]["by_category"].items():
        print(f"      {cat:11s} {m['repaired']}/{m['injected']} = {m['accuracy']}")
    for model, m in result["downstream"]["models"].items():
        print(f"    {model}: dirty={m['dirty_accuracy']} cleaned={m['cleaned_accuracy']} "
              f"pristine={m['pristine_accuracy']} improvement={m['improvement']}")
    print(json.dumps(result["benchmark"], indent=2))
    print("[OK] pipeline test complete")


if __name__ == "__main__":
    main()
