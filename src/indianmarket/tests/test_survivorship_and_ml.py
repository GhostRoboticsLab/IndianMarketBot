"""Tests for survivorship-bias scaffold + ML ranker."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from indianmarket.core.indicators import precalc_technicals
from indianmarket.core.ml_ranker import (
    FEATURE_NAMES, RankerModel, build_training_set, extract_features,
    fit_ranker, load_model, predict_score, save_model,
)
from indianmarket.core.survivorship import UniverseProvider, write_sample_csv


# --- survivorship ----------------------------------------------------------

def test_universe_provider_fallback_when_no_csv(tmp_path):
    up = UniverseProvider(csv_path=None)
    out = up.at_date("2024-01-01")
    assert len(out) > 0
    assert not up.is_pit


def test_universe_provider_loads_csv(tmp_path):
    csv = tmp_path / "constituents.csv"
    write_sample_csv(csv)
    up = UniverseProvider(csv)
    assert up.is_pit
    # 2020-04-01 row had YESBANK in it
    out = up.at_date("2020-04-01")
    assert "YESBANK.NS" in out
    # 2021-04-01 row dropped YESBANK
    out2 = up.at_date("2021-04-01")
    assert "YESBANK.NS" not in out2
    assert "TCS.NS" in out2


def test_universe_provider_forward_fills_membership(tmp_path):
    """Asking for a date between observations carries forward the prior snapshot."""
    csv = tmp_path / "constituents.csv"
    write_sample_csv(csv)
    up = UniverseProvider(csv)
    mid = up.at_date("2020-09-01")    # between 2020-04 and 2021-04 -> uses 2020 snapshot
    assert "YESBANK.NS" in mid


def test_universe_provider_rejects_malformed_csv(tmp_path):
    csv = tmp_path / "bad.csv"
    csv.write_text("foo,bar\n1,2\n")
    with pytest.raises(ValueError, match="missing columns"):
        UniverseProvider(csv)


# --- ml ranker --------------------------------------------------------------

def _trend_df(start: float, end: float, n: int = 300, seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    base = np.linspace(start, end, n) + rng.normal(0, 0.5, n)
    idx = pd.date_range("2023-01-01", periods=n, freq="B")
    return pd.DataFrame({
        "Open": base * 0.999, "High": base * 1.012, "Low": base * 0.988,
        "Close": base, "Volume": rng.integers(800_000, 1_200_000, n),
    }, index=idx)


def test_extract_features_returns_fixed_shape():
    df = precalc_technicals(_trend_df(100, 200, 260))
    row = df.iloc[-1]
    f = extract_features(row)
    assert f is not None
    assert f.shape == (len(FEATURE_NAMES),)
    assert np.isfinite(f).all()


def test_extract_features_returns_none_on_nan():
    df = precalc_technicals(_trend_df(100, 200, 50))      # too short → NaN indicators
    row = df.iloc[-1]
    assert extract_features(row) is None


def test_build_training_set_shapes():
    tech = {f"T{i}.NS": precalc_technicals(_trend_df(100, 150 + 20 * i, 400, seed=i))
            for i in range(3)}
    X, y = build_training_set(tech, forward_days=15, label_threshold_pct=5.0)
    assert X.shape[1] == len(FEATURE_NAMES)
    assert X.shape[0] == y.shape[0]
    assert X.shape[0] > 0
    assert set(y.tolist()) <= {0, 1}


def test_fit_and_predict_round_trip(tmp_path):
    """Train a model on a clearly-trending universe, save+load, predict."""
    tech = {f"T{i}.NS": precalc_technicals(_trend_df(100, 200, 400, seed=i + 1))
            for i in range(4)}
    X, y = build_training_set(tech)
    if X.shape[0] == 0 or y.sum() == 0 or y.sum() == y.shape[0]:
        pytest.skip("synthetic data didn't produce a usable training mix")

    model = fit_ranker(X, y, epochs=200)
    p = save_model(model, tmp_path / "model.json")
    loaded = load_model(p)
    assert loaded.feature_names == FEATURE_NAMES
    assert loaded.version == 1

    # Predict on one sample
    score = predict_score(loaded, X[0])
    assert 0.0 <= score <= 1.0


def test_model_version_mismatch_rejected(tmp_path):
    bad = '{"version": 99, "bias": 0.0, "weights": [], "feature_names": []}'
    p = tmp_path / "bad.json"
    p.write_text(bad)
    with pytest.raises(ValueError, match="version"):
        load_model(p)
