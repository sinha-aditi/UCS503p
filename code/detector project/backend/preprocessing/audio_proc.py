import os
import tempfile
import librosa
import numpy as np

# These MUST match training (Model_Generation.ipynb): 22.05 kHz, 40 MFCCs, 100 time steps
TARGET_SR = 22050
N_MFCC = 40
MAX_LEN = 100


def preprocess_audio(audio_input):
    """
    Accepts raw bytes (browser recording, webm/ogg/wav), a file-like object, or a file path.
    Returns a numpy array of shape (1, 40, 100, 1) for the audio CNN.
    """
    if hasattr(audio_input, "read"):          # BytesIO / UploadFile-like
        audio_input = audio_input.read()

    if isinstance(audio_input, bytes):
        # Browsers record webm/opus. soundfile can't read that, so write a temp file
        # and let librosa fall back to ffmpeg (installed in the Docker image).
        with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as f:
            f.write(audio_input)
            tmp_path = f.name
        try:
            y, sr = librosa.load(tmp_path, sr=TARGET_SR)
        finally:
            os.remove(tmp_path)
    elif isinstance(audio_input, str):
        y, sr = librosa.load(audio_input, sr=TARGET_SR)
    else:
        raise ValueError("Unsupported audio input format.")

    if len(y) == 0:
        raise ValueError("Audio is empty.")

    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=N_MFCC)
    # pad or crop to exactly 100 time steps, same as training
    mfcc = np.pad(mfcc, ((0, 0), (0, max(0, MAX_LEN - mfcc.shape[1]))), mode="constant")[:, :MAX_LEN]
    return mfcc[np.newaxis, ..., np.newaxis].astype(np.float32)