"""
Generates synthetic training data for the LightGBM baseline model.
Run: python -m ml.generate_data
Output: ml/training_data.csv
"""

import numpy as np
import pandas as pd
import os

RNG = np.random.default_rng(42)
N = 5000


def generate() -> pd.DataFrame:
    carrier_reliability   = RNG.uniform(0.5, 1.0, N)
    route_delay_p95_norm  = RNG.beta(2, 5, N)          # skewed low — most routes OK
    temp_controlled       = RNG.choice([0, 1], N, p=[0.7, 0.3])
    hazmat                = RNG.choice([0, 1], N, p=[0.85, 0.15])
    cargo_type_risk       = RNG.choice(
        [0.8, 0.85, 0.6, 0.4, 0.3, 0.35], N,
        p=[0.15, 0.05, 0.20, 0.10, 0.20, 0.30],
    )
    cargo_value_tier_norm = RNG.choice([0, 1/3, 2/3, 1], N, p=[0.3, 0.4, 0.2, 0.1])
    vessel_size_norm      = RNG.uniform(0.2, 1.0, N)
    transit_days_norm     = RNG.uniform(0.1, 1.0, N)

    # Ground truth delay probability (deterministic formula + noise)
    delay_prob = (
        0.05
        + (1 - carrier_reliability) * 0.30
        + route_delay_p95_norm       * 0.20
        + temp_controlled            * 0.08
        + hazmat                     * 0.10
        + cargo_type_risk            * 0.10
        + cargo_value_tier_norm      * 0.05
        + RNG.normal(0, 0.04, N)     # noise
    )
    delay_prob = np.clip(delay_prob, 0.01, 0.99)

    return pd.DataFrame({
        "carrier_unreliability":  1 - carrier_reliability,
        "route_delay_p95_norm":   route_delay_p95_norm,
        "temp_controlled":        temp_controlled,
        "hazmat":                 hazmat,
        "cargo_type_risk":        cargo_type_risk,
        "cargo_value_tier_norm":  cargo_value_tier_norm,
        "vessel_size_norm":       vessel_size_norm,
        "transit_days_norm":      transit_days_norm,
        "delay_probability":      delay_prob,
    })


if __name__ == "__main__":
    os.makedirs("ml", exist_ok=True)
    df = generate()
    out = "ml/training_data.csv"
    df.to_csv(out, index=False)
    print(f"Generated {len(df)} rows → {out}")
    print(df.describe().to_string())
