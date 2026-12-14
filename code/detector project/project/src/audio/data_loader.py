import os
import numpy as np
import librosa
from sklearn.preprocessing import LabelEncoder


# Emotion mapping for RAVDESS
emotion_map = {
    "01": "neutral",
    "02": "calm",
    "03": "happy",
    "04": "sad",
    "05": "angry",
    "06": "fearful",
    "07": "disgust",
    "08": "surprised"
}


def load_audio_dataset(base_dir, n_mfcc=40, sr=16000, max_len=16000):
    """
    Loads all RAVDESS audio files and extracts MFCC features.
    Automatically extracts emotion labels from filenames.
    """

    X = []
    y = []

    # Loop through Actor_01, Actor_02, ...
    for actor_folder in sorted(os.listdir(base_dir)):
        actor_path = os.path.join(base_dir, actor_folder)
        if not os.path.isdir(actor_path):
            continue

        # Loop through .wav files
        for file in os.listdir(actor_path):
            if not file.endswith(".wav"):
                continue

            full_path = os.path.join(actor_path, file)

            # Extract emotion ID from filename
            parts = file.split("-")
            emotion_id = parts[2]   # third number in filename

            if emotion_id not in emotion_map:
                continue

            label = emotion_map[emotion_id]
            y.append(label)


            # Load audio
            wav, _ = librosa.load(full_path, sr=sr)

            # Pad/trim
            if len(wav) < max_len:
                wav = np.pad(wav, (0, max_len - len(wav)))
            else:
                wav = wav[:max_len]

            # Mel Spectrogram extraction
            mel = librosa.feature.melspectrogram(
                y=wav,
                sr=sr,
                n_mels=128,
                fmax=8000
            )

            # Convert to log scale (much better for CNNs)
            mel_db = librosa.power_to_db(mel, ref=np.max)

            # Normalize
            mel_db = (mel_db - mel_db.mean()) / (mel_db.std() + 1e-6)

            # Expand channel dim
            X.append(mel_db[..., np.newaxis])


    X = np.array(X)
    y = np.array(y)

    # Encode labels
    encoder = LabelEncoder()
    y_enc = encoder.fit_transform(y)
    y_onehot = np.eye(len(encoder.classes_))[y_enc]

    return X, y_onehot, encoder
