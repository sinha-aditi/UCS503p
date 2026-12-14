import os
import joblib
import numpy as np
import pandas as pd

MODELS_DIR = os.path.join(os.path.dirname(__file__), "..", "saved_models")
FEATURES = ["C2", "C3", "C4", "C5", "C6"]   # the 5 survey questions used in training

_encoder = None
_scaler = None


def _load():
    global _encoder, _scaler
    if _encoder is None or _scaler is None:
        _encoder = joblib.load(os.path.join(MODELS_DIR, "survey_encoder.pkl"))
        _scaler = joblib.load(os.path.join(MODELS_DIR, "survey_scaler.pkl"))
    return _encoder, _scaler


def get_survey_options():
    """Allowed answers per question, read from the fitted encoder (so they always match training)."""
    encoder, _ = _load()
    return {f: [str(c) for c in cats] for f, cats in zip(FEATURES, encoder.categories_)}


def preprocess_survey(answers):
    """
    answers: dict like {"C2": "Working", "C3": "Alone", "C4": "Yes", "C5": "No", "C6": "Tired"}
    Returns array of shape (1, n_features, 1) for the survey Conv1D model.
    """
    missing = [f for f in FEATURES if f not in answers or answers[f] in (None, "")]
    if missing:
        raise ValueError(f"Missing survey answers: {missing}")

    encoder, scaler = _load()
    df = pd.DataFrame([{f: answers[f] for f in FEATURES}])
    encoded = encoder.transform(df[FEATURES])      # one-hot
    scaled = scaler.transform(encoded)             # standardise
    return scaled.reshape(1, -1, 1).astype(np.float32)
