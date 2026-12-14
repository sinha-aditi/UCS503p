import librosa

from .data_loader import load_audio_dataset
from .preprocessing import preprocess
from .model_builder import build_audio_cnn
from .trainer import train_audio_model
from .evaluator import evaluate
from .save_utils import save_json_history, save_pickle


def run_audio_pipeline(audio_dir, model_out, epochs=30, batch_size=32):
    """
    Runs the full audio training pipeline:
      1. Load audio + labels
      2. Preprocess (train/val split)
      3. Build model
      4. Train model
      5. Evaluate model
      6. Save artifacts (model is auto-saved via callback)
    """

    # 1. Load dataset
    X, y, label_encoder = load_audio_dataset(
        base_dir=audio_dir
)


    # 2. Preprocess
    X_train, X_val, y_train, y_val = preprocess(X, y)

    # 3. Build model
    model = build_audio_cnn(
        input_shape=X_train.shape[1:],
        num_classes=y_train.shape[1]
    )

    # 4. Train
    history = train_audio_model(
        model=model,
        X_train=X_train,
        y_train=y_train,
        X_val=X_val,
        y_val=y_val,
        out_path=model_out,
        epochs=epochs,
        batch_size=batch_size
    )

    # 5. Evaluate
    evaluate(model, X_val, y_val, label="Audio Model")

    # 6. Save label encoder + history
    save_pickle(label_encoder, model_out.replace(".h5", "_labels.pkl"))
    save_json_history(history, model_out.replace(".h5", "_history.json"))

    print("\n✅ Audio pipeline completed successfully.")
