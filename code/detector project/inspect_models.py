import tensorflow as tf

for n in ["facial", "audio", "survey"]:
    m = tf.keras.models.load_model(f"backend/saved_models/{n}_model.h5", compile=False)
    print(f"\n===== {n} =====")
    print("input:", m.input_shape, "| output:", m.output_shape)
    m.summary()
