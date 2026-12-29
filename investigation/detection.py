"""Completion-ordered feature extraction and hybrid request scoring."""

import json
import os
import warnings
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.exceptions import InconsistentVersionWarning

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "shopflow/runs_v2"
MODEL = Path(
    os.getenv(
        "TRACEMIND_MODEL", str(ROOT / "ml_engine/artifacts/anomaly_detector_v2.joblib")
    )
)
LATENCY = ["order_ms", "inventory_ms", "payment_ms"]
FEATURES = [
    "order_ms",
    "inventory_ms",
    "payment_ms",
    "order_ms_mean_10",
    "inventory_ms_mean_10",
    "payment_ms_mean_10",
    "order_ms_std_10",
    "inventory_ms_std_10",
    "payment_ms_std_10",
    "order_ms_zscore_10",
    "inventory_ms_zscore_10",
    "payment_ms_zscore_10",
    "inventory_ms_trend",
    "payment_ms_trend",
    "inventory_ms_change",
    "payment_ms_change",
    "rolling_error_rate",
    "request_gap_ms",
    "rolling_request_gap",
]


def create_temporal_features(df):

    data = df.copy()

    data = data.sort_values("timestamp", kind="stable").reset_index(drop=True)

    columns = ["order_ms", "inventory_ms", "payment_ms"]

    for col in columns:
        history = data[col].shift(1)

        for window in [5, 10, 20]:
            rolling = history.rolling(window=window, min_periods=3)

            data[f"{col}_mean_{window}"] = rolling.mean()

            data[f"{col}_std_{window}"] = rolling.std()

            data[f"{col}_median_{window}"] = rolling.median()

            data[f"{col}_zscore_{window}"] = (
                data[col] - rolling.mean()
            ) / rolling.std().clip(lower=1.0)

        data[f"{col}_change"] = data[col].diff()

        data[f"{col}_trend"] = (
            history.rolling(5, min_periods=3).mean()
            - history.rolling(20, min_periods=3).mean()
        )

    data["is_server_error"] = (data["http_status"].between(500, 599)).astype(int)

    data["rolling_error_rate"] = (
        data["is_server_error"].shift(1).rolling(10, min_periods=3).mean()
    )

    data["request_gap_ms"] = data["timestamp"].diff().dt.total_seconds() * 1000

    data["rolling_request_gap"] = (
        data["request_gap_ms"].shift(1).rolling(10, min_periods=3).mean()
    )

    return data


def validate(frame):
    df = frame[["trace_id", "timestamp", *LATENCY, "http_status"]].copy()
    df["timestamp"] = pd.to_datetime(df.timestamp, utc=True, format="mixed")
    if (
        df.empty
        or df.isna().any().any()
        or df.trace_id.duplicated().any()
        or not np.isfinite(df[LATENCY]).all().all()
        or (df[LATENCY] < 0).any().any()
        or not df.http_status.isin(range(100, 600)).all()
    ):
        raise ValueError("Invalid or duplicate checkout measurements")
    return create_temporal_features(df)


@lru_cache(maxsize=1)
def load_model(path, modified):
    # Only load a trusted, locally trained bundle. No upload endpoint.
    with warnings.catch_warnings():
        warnings.simplefilter("error", InconsistentVersionWarning)
        bundle = joblib.load(path)
    if (
        bundle["features"] != FEATURES
        or bundle["sklearn_version"] != sklearn.__version__
        or not 0 <= bundle["threshold"] <= 1
    ):
        raise ValueError("Model schema or sklearn version mismatch")
    return bundle


def score(frame, path=MODEL):
    df = validate(frame)
    if path.is_file():
        bundle = load_model(path, path.stat().st_mtime_ns)
        df["score"] = bundle["model"].predict_proba(df[FEATURES])[:, 1]
        threshold = float(bundle["threshold"])
        flag = df.score >= threshold
        mode = f"Random Forest {bundle['model_version']} + HTTP"
    else:
        # Explicit demo policy. Never report these flags as model probabilities.
        threshold = None
        mode = "Demo rules + HTTP"
        df["score"] = None
        flag = (df.inventory_ms > 125) | (df.payment_ms > 140) | (df.order_ms > 265)
    df["alert"] = flag | df.is_server_error.astype(bool)
    return df, mode, threshold


def read_run(folder, labelled=False):
    meta = json.loads((folder / "complete.json").read_text())
    frame = pd.read_csv(folder / "features.csv")
    if len(frame) != meta["rows"]:
        raise ValueError("Incomplete run")
    if labelled:
        labels = pd.read_csv(folder / "labels.csv")
        frame = frame.merge(labels, on="trace_id", validate="one_to_one")
        if len(frame) != len(labels) or len(frame) != meta["rows"]:
            raise ValueError("Mismatched labels")
    return frame
