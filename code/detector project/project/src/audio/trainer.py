from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau, ModelCheckpoint

def train_audio_model(model, X_train, y_train, X_val, y_val, out_path, epochs=30, batch_size=32):
    """
    Trains the audio CNN with robust callbacks.
    Saves the best model directly during training.
    """

    callbacks = [
        EarlyStopping(
            monitor="val_loss",
            patience=7,
            restore_best_weights=True
        ),
        ReduceLROnPlateau(
            monitor="val_loss",
            factor=0.5,
            patience=3
        ),
        ModelCheckpoint(
            filepath=out_path,
            monitor="val_accuracy",
            save_best_only=True
        )
    ]

    history = model.fit(
        X_train, y_train,
        validation_data=(X_val, y_val),
        epochs=epochs,
        batch_size=batch_size,
        callbacks=callbacks,
        verbose=1
    )

    return history
