"""
Trains the LightGBM baseline risk model and saves artifacts to ml/.
Run: python -m ml.train
Outputs: ml/model.joblib, ml/scaler.joblib, ml/feature_importance.csv
"""

import os
import sys
import numpy as np
import pandas as pd
from ml.generate_data import generate

# Silences the wmic core-count warning from joblib/loky
os.environ['LOKY_MAX_CPU_COUNT'] = '4' 

os.makedirs("ml", exist_ok=True)
DATA_PATH   = "ml/training_data.csv"
MODEL_PATH  = "ml/model.joblib"
SCALER_PATH = "ml/scaler.joblib"

FEATURES = [
    "carrier_unreliability",
    "route_delay_p95_norm",
    "temp_controlled",
    "hazmat",
    "cargo_type_risk",
    "cargo_value_tier_norm",
    "vessel_size_norm",
    "transit_days_norm",
]
TARGET = "delay_probability"


def train():
    # ── Generate data if missing ──────────────────────────────────────────────
    if not os.path.exists(DATA_PATH):
        print("Training data not found — generating…")
        from ml.generate_data import generate
        df = generate()
        df.to_csv(DATA_PATH, index=False)
    else:
        df = pd.read_csv(DATA_PATH)

    print(f"Training on {len(df)} samples, {len(FEATURES)} features")

    X = df[FEATURES].values
    y = df[TARGET].values

    # ── Train/test split ──────────────────────────────────────────────────────
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import mean_absolute_error, r2_score

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )

    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s  = scaler.transform(X_test)

    # ── LightGBM ─────────────────────────────────────────────────────────────
    import lightgbm as lgb

    model = lgb.LGBMRegressor(
        n_estimators=300,
        learning_rate=0.05,
        max_depth=6,
        num_leaves=31,
        subsample=0.8,
        colsample_bytree=0.8,
        reg_alpha=0.1,
        reg_lambda=0.1,
        random_state=42,
        verbose=-1,
    )
    model.fit(
        X_train_s, y_train,
        eval_set=[(X_test_s, y_test)],
        callbacks=[lgb.early_stopping(30, verbose=False), lgb.log_evaluation(period=-1)],
    )

    # ── Evaluate ──────────────────────────────────────────────────────────────
    preds = model.predict(X_test_s)
    mae   = mean_absolute_error(y_test, preds)
    r2    = r2_score(y_test, preds)
    print(f"MAE: {mae:.4f}  |  R²: {r2:.4f}")

    # ── Save ──────────────────────────────────────────────────────────────────
    import joblib
    joblib.dump(model,  MODEL_PATH)
    joblib.dump(scaler, SCALER_PATH)
    print(f"Model saved → {MODEL_PATH}")
    print(f"Scaler saved → {SCALER_PATH}")

    # ── Feature importance ────────────────────────────────────────────────────
    fi = pd.DataFrame({
        "feature":   FEATURES,
        "importance": model.feature_importances_,
    }).sort_values("importance", ascending=False)
    fi.to_csv("ml/feature_importance.csv", index=False)
    print("\nFeature importance:")
    print(fi.to_string(index=False))


if __name__ == "__main__":
    train()