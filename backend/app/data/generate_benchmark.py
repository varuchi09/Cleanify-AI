"""
Generate the clean benchmark dataset used by the synthetic-corruption
evaluation (synopsis methodology §4.1):

    "taking publicly available, clean tabular datasets ... and synthetically
     injecting controlled corruption ... Because the original clean values are
     known, this provides ground truth against which detection and repair
     accuracy can be measured."

The generated table has real signal so a downstream classifier trained on it
genuinely degrades when corruption is injected (synopsis §4.5).

Run:  py -3.11 backend/app/data/generate_benchmark.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
N_ROWS = 300
OUT = Path(__file__).parent / "benchmark_clean.csv"


def main() -> None:
    rng = np.random.default_rng(SEED)

    age = rng.integers(22, 61, N_ROWS)
    experience_years = np.clip((age - 22) // 2 + rng.integers(-3, 4, N_ROWS), 0, 38)
    income = (
        30000
        + experience_years * 2200
        + rng.normal(0, 9000, N_ROWS)
        + (age - 40) * 350
    ).round(2)
    score = np.clip(rng.normal(65, 15, N_ROWS), 1, 100).round(1)

    departments = np.array(["Engineering", "Sales", "Marketing", "Finance", "Operations"])
    department = departments[rng.integers(0, len(departments), N_ROWS)]

    hire_year = rng.integers(2012, 2025, N_ROWS)
    hire_month = rng.integers(1, 13, N_ROWS)
    hire_day = rng.integers(1, 28, N_ROWS)
    hire_date = [
        f"{y:04d}-{m:02d}-{d:02d}" for y, m, d in zip(hire_year, hire_month, hire_day)
    ]

    phone = [
        f"{rng.integers(200, 999)}-{rng.integers(200, 999)}-{rng.integers(1000, 9999)}"
        for _ in range(N_ROWS)
    ]

    # Target with genuine (noisy) signal from age / experience / score / income
    logit = (
        0.045 * (score - 65)
        + 0.06 * experience_years
        + 0.03 * (age - 40)
        + 0.00002 * (income - income.mean())
        + rng.normal(0, 1.2, N_ROWS)
    )
    approved = (logit > 0).astype(int)

    df = pd.DataFrame({
        "id": [f"EMP{i:04d}" for i in range(1, N_ROWS + 1)],
        "age": age,
        "income": income,
        "experience_years": experience_years,
        "score": score,
        "department": department,
        "hire_date": hire_date,
        "phone": phone,
        "approved": approved,
    })

    df.to_csv(OUT, index=False)
    print(f"Wrote {OUT} ({len(df)} rows, target balance: {df['approved'].value_counts().to_dict()})")


if __name__ == "__main__":
    main()
