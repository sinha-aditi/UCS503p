from src.audio.pipeline import run_audio_pipeline

if __name__ == "__main__":
    run_audio_pipeline(
        audio_dir="datasets/Audio/archiveaudio",
        model_out="project/models/audio_model.keras",
        epochs=80,
        batch_size=32
    )
