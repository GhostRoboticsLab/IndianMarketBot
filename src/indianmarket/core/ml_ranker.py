"""ML ranker scaffold — score swing setups by predicted 15-day forward return.

This is a *scaffold*, not a production model. It lets you:

  1. Extract features from precalc_technicals output (extract_features).
  2. Generate forward-return labels from price history (build_training_set).
  3. Train a tiny logistic-regression-via-numpy ranker (fit_ranker).
  4. Save / load the model as JSON (a vector of weights + feature names).
  5. Score new setups at inference time (predict_score).

When ENABLED, the swing engine combines the heuristic score with the model
output (configurable weighting). When DISABLED or no model file is present,
the heuristic stays in charge.

For a serious model, swap fit_ranker for xgboost / lightgbm in `[ml]` extras —
the feature extractor and serialization are stable contracts.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


log = logging.getLogger("indianmarket.ml_ranker")


# Feature order is part of the model contract. Bump MODEL_VERSION if you
# change this list, and refuse-to-load old artefacts.
FEATURE_NAMES = (
    "rsi",
    "rsi_delta",
    "macd_hist",
    "macd_hist_delta",
    "sma20_rel",        # close / SMA20 - 1
    "sma50_rel",
    "sma200_rel",
    "atr_pct",          # ATR / close
    "vol_ratio",        # volume / Avg_Vol_20
    "high_52w_gap",     # (high_52w - close) / close
)
MODEL_VERSION = 1


@dataclass(frozen=True)
class RankerModel:
    weights: list[float]
    bias: float
    feature_names: tuple[str, ...]
    version: int = MODEL_VERSION

    def to_json(self) -> str:
        return json.dumps({
            "version": self.version, "bias": self.bias,
            "weights": self.weights, "feature_names": list(self.feature_names),
        }, indent=2)

    @classmethod
    def from_json(cls, raw: str) -> "RankerModel":
        d = json.loads(raw)
        if d.get("version") != MODEL_VERSION:
            raise ValueError(f"model version {d.get('version')} != current {MODEL_VERSION}")
        if tuple(d["feature_names"]) != FEATURE_NAMES:
            raise ValueError("model feature_names don't match current FEATURE_NAMES")
        return cls(
            weights=list(d["weights"]),
            bias=float(d["bias"]),
            feature_names=tuple(d["feature_names"]),
        )


# ---------------------------------------------------------------------------
# Feature extraction
# ---------------------------------------------------------------------------

def extract_features(tech_row: pd.Series) -> np.ndarray | None:
    """Pull a fixed-shape feature vector from a row of precalc_technicals output.

    Returns None if any required indicator is NaN.
    """
    needed = ("Close", "RSI", "MACD_Hist", "SMA_20", "SMA_50", "SMA_200",
              "ATR", "Avg_Vol_20", "Volume", "High_52W",
              "Prev_RSI", "Prev_MACD_Hist")
    for k in needed:
        if k not in tech_row or pd.isna(tech_row[k]):
            return None

    close = float(tech_row["Close"])
    if close <= 0:
        return None

    feats = np.array([
        float(tech_row["RSI"]) / 100.0,
        (float(tech_row["RSI"]) - float(tech_row["Prev_RSI"])) / 100.0,
        float(tech_row["MACD_Hist"]) / close,
        (float(tech_row["MACD_Hist"]) - float(tech_row["Prev_MACD_Hist"])) / close,
        close / float(tech_row["SMA_20"]) - 1.0,
        close / float(tech_row["SMA_50"]) - 1.0,
        close / float(tech_row["SMA_200"]) - 1.0,
        float(tech_row["ATR"]) / close,
        (float(tech_row["Volume"]) / max(float(tech_row["Avg_Vol_20"]), 1.0)) - 1.0,
        (float(tech_row["High_52W"]) - close) / close,
    ], dtype=np.float64)
    return feats


def build_training_set(
    tech_by_ticker: dict[str, pd.DataFrame],
    *,
    forward_days: int = 15,
    label_threshold_pct: float = 5.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Generate (X, y) from per-ticker precalc'd histories.

    Label is 1 iff the forward-`forward_days` close return ≥ `label_threshold_pct`%.

    Skips rows where features can't be extracted or the forward window doesn't fit.
    """
    feats_list = []
    labels = []
    threshold = label_threshold_pct / 100.0
    for ticker, df in tech_by_ticker.items():
        if df is None or df.empty:
            continue
        closes = df["Close"].values
        n = len(df)
        for i in range(200, n - forward_days):           # need 200-DMA + forward window
            row = df.iloc[i]
            f = extract_features(row)
            if f is None:
                continue
            future_ret = (closes[i + forward_days] - closes[i]) / closes[i]
            feats_list.append(f)
            labels.append(1 if future_ret >= threshold else 0)
    if not feats_list:
        return np.empty((0, len(FEATURE_NAMES))), np.empty((0,))
    return np.vstack(feats_list), np.array(labels, dtype=np.int8)


# ---------------------------------------------------------------------------
# Tiny logistic-regression fitter (numpy only, no sklearn dep)
# ---------------------------------------------------------------------------

def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def fit_ranker(
    X: np.ndarray, y: np.ndarray,
    *, learning_rate: float = 0.1, epochs: int = 400, l2: float = 0.01,
) -> RankerModel:
    """Logistic regression via batch gradient descent. Sufficient for a
    scaffold; swap out for sklearn's LogisticRegression / xgboost in
    `core/ml_ranker.py` when you're ready for production."""
    if X.size == 0:
        raise ValueError("empty training set")
    n_samples, n_features = X.shape
    if n_features != len(FEATURE_NAMES):
        raise ValueError(f"X has {n_features} features, expected {len(FEATURE_NAMES)}")
    if y.shape != (n_samples,):
        raise ValueError(f"y shape {y.shape} doesn't match X rows {n_samples}")

    # Standardise features in-place (zero mean, unit std) so the optimiser
    # converges. Save the means/stds back into the bias term by re-fitting
    # on standardised inputs and then folding them out.
    mu = X.mean(axis=0)
    sigma = X.std(axis=0)
    sigma[sigma == 0] = 1.0
    Xs = (X - mu) / sigma

    w = np.zeros(n_features)
    b = 0.0
    for _ in range(epochs):
        z = Xs @ w + b
        p = _sigmoid(z)
        grad_w = (Xs.T @ (p - y)) / n_samples + l2 * w
        grad_b = (p - y).mean()
        w -= learning_rate * grad_w
        b -= learning_rate * grad_b

    # Fold standardisation into raw-feature weights so prediction uses raw X.
    raw_w = w / sigma
    raw_b = b - (mu * w / sigma).sum()
    return RankerModel(
        weights=raw_w.tolist(), bias=float(raw_b),
        feature_names=FEATURE_NAMES,
    )


def predict_score(model: RankerModel, features: np.ndarray) -> float:
    """Return P(forward return ≥ threshold) for a single feature row."""
    w = np.array(model.weights)
    z = float(features @ w + model.bias)
    return float(_sigmoid(np.array([z]))[0])


# ---------------------------------------------------------------------------
# Persistence helpers
# ---------------------------------------------------------------------------

def save_model(model: RankerModel, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(model.to_json())
    return p


def load_model(path: str | Path) -> RankerModel:
    return RankerModel.from_json(Path(path).read_text())
