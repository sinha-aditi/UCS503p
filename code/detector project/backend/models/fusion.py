import os
import numpy as np

MODELS_DIR = os.path.join(os.path.dirname(__file__), "..", "saved_models")

# Order = LabelEncoder order from training (alphabetical)
AUDIO_CLASSES = ["angry", "calm", "disgust", "fearful", "happy", "neutral", "sad", "surprised"]
# How much each emotion counts toward "stressed" (0 = not, 1 = fully)
EMOTION_STRESS = {
    "angry": 1.0, "disgust": 1.0, "fearful": 1.0, "sad": 1.0,
    "surprised": 0.5,
    "calm": 0.0, "happy": 0.0, "neutral": 0.0,
}
AUDIO_WEIGHTS = np.array([EMOTION_STRESS[c] for c in AUDIO_CLASSES], dtype=np.float32)


def agreement_fusion(scores):
    """
    scores: list of stress scores in [0, 1], one per modality.
    A modality that agrees with the others gets more weight; an outlier gets less.
    """
    scores = np.asarray(scores, dtype=float)
    m = len(scores)
    if m == 1:
        return float(scores[0])
    agree = np.array([
        sum(1 - abs(scores[i] - scores[j]) for j in range(m) if j != i) / (m - 1)
        for i in range(m)
    ])
    return float(np.sum(agree * scores) / np.sum(agree))


class ModelManager:
    def __init__(self):
        self.facial_model = None
        self.audio_model = None
        self.survey_model = None
        self.load_models()

    def load_models(self):
        import tensorflow as tf  # imported here so the module can be tested without TF
        for attr, name in [("facial_model", "facial_model.h5"),
                           ("audio_model", "audio_model.h5"),
                           ("survey_model", "survey_model.h5")]:
            path = os.path.join(MODELS_DIR, name)
            if os.path.exists(path):
                setattr(self, attr, tf.keras.models.load_model(path, compile=False))

    def predict_stress(self, face_tensor=None, audio_tensor=None, survey_tensor=None):
        scores, breakdown = [], {}

        if face_tensor is not None and self.facial_model is not None:
            p = self.facial_model.predict(face_tensor, verbose=0)[0]   # [P(not stressed), P(stressed)]
            s = float(p[1])
            scores.append(s)
            breakdown["facial"] = {"pred_class": "Stressed" if s >= 0.5 else "Not Stressed",
                                   "confidence": max(s, 1 - s), "stress_score": s}

        if audio_tensor is not None and self.audio_model is not None:
            p = self.audio_model.predict(audio_tensor, verbose=0)[0]   # 8 emotion probabilities
            s = float(np.dot(p, AUDIO_WEIGHTS))
            scores.append(s)
            top = int(np.argmax(p))
            breakdown["audio"] = {"pred_class": AUDIO_CLASSES[top],
                                  "confidence": float(p[top]), "stress_score": s}

        if survey_tensor is not None and self.survey_model is not None:
            s = float(self.survey_model.predict(survey_tensor, verbose=0)[0][0])   # sigmoid = P(stressed)
            scores.append(s)
            breakdown["survey"] = {"pred_class": "Stressed" if s >= 0.5 else "Not Stressed",
                                   "confidence": max(s, 1 - s), "stress_score": s}

        if not scores:
            raise ValueError("No valid modality inputs provided for inference.")

        fused = agreement_fusion(scores)
        stressed = fused >= 0.5
        return {
            "stress_level": "Stressed" if stressed else "Not Stressed",
            "confidence": round(fused if stressed else 1 - fused, 4),
            "stress_score": round(fused, 4),
            "modality_breakdown": breakdown,
        }


model_manager = ModelManager()