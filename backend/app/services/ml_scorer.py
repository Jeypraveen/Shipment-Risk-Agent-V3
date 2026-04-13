"""
ML baseline scoring. Loads a pre-trained LightGBM model from disk.
Falls back to a weighted heuristic formula when the model file is missing
(so the system runs immediately after cloning, before training).
"""

import os
import numpy as np
from app.models.schemas import ShipmentData
from app.config import get_settings

settings = get_settings()
_model = None
_scaler = None


def load_model() -> bool:
    global _model, _scaler
    path = settings.MODEL_PATH
    scaler_path = path.replace("model.joblib", "scaler.joblib")

    print(f"[ML] Trying model path: {path}")
    print(f"[ML] Model exists: {os.path.exists(path)}")
    print(f"[ML] Scaler exists: {os.path.exists(scaler_path)}")

    if os.path.exists(path):
        try:
            import joblib
            _model = joblib.load(path)
            if os.path.exists(scaler_path):
                _scaler = joblib.load(scaler_path)
            print("[ML] Model loaded successfully")
            return True
        except Exception as e:
            print(f"[ML] Model load failed: {e}")
            return False

    print("[ML] Model file not found")
    return False


def _build_feature_vector(shipment: ShipmentData) -> np.ndarray:
    cargo_value_tier = (
        3 if shipment.cargo_value_usd > 1_000_000 else
        2 if shipment.cargo_value_usd > 500_000 else
        1 if shipment.cargo_value_usd > 100_000 else 0
    )
    cargo_type_risk = {
        "perishables": 0.8, "hazmat": 0.85, "electronics": 0.6,
        "vehicles": 0.4, "bulk": 0.3, "general": 0.35,
    }.get(shipment.cargo_type.value, 0.35)

    return np.array([[
        1 - shipment.carrier_reliability_index,   # carrier unreliability
        min(shipment.route_delay_p95 / 10, 1.0),  # route delay norm
        float(shipment.temp_controlled),
        float(bool(shipment.hazmat_class)),
        cargo_type_risk,
        cargo_value_tier / 3,
        min(shipment.vessel_size_teu / 25000, 1.0),
        min(shipment.historical_avg_transit_days / 40, 1.0),
    ]])


def predict_base_score(shipment: ShipmentData) -> int:
    if _model is not None:
        try:
            feats = _build_feature_vector(shipment)
            if _scaler:
                feats = _scaler.transform(feats)
            prob = float(_model.predict(feats)[0])
            return min(max(round(prob * 100), 0), 100)
        except Exception:
            pass

    # ── Heuristic fallback ────────────────────────────────────────────────────
    score = 20.0  # baseline
    score += (1 - shipment.carrier_reliability_index) * 30
    score += min(shipment.route_delay_p95 / 10, 1.0) * 20
    if shipment.temp_controlled:
        score += 8
    if shipment.hazmat_class:
        score += 10
    cargo_add = {
        "perishables": 8, "hazmat": 10, "electronics": 4,
        "vehicles": 2, "bulk": 0, "general": 0,
    }.get(shipment.cargo_type.value, 0)
    score += cargo_add
    return min(max(round(score), 0), 100)


def is_model_loaded() -> bool:
    return _model is not None
