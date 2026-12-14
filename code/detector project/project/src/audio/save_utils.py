#Saves files generated
import os
import pickle

#Function to ensure the selected directory exists
def ensure_dir(path: str):
    directory = os.path.dirname(path)
    if directory and not os.path.exists(directory):
        os.makedirs(directory, exist_ok=True)

#Function to save model to the specified path
def save_model(model, path):
    ensure_dir(path)
    model.save(path)
    print(f"[saved] model => {path}")

#Saves JSON history (Curves, accuracy, logs) to revisit later
def save_json_history(history, path):
    ensure_dir(path)
    import json
    with open(path, "w") as f:
        json.dump(history.history, f, indent=2)
    print(f"[saved] history => {path}")

#Function to save multiple python objects, dictonaries etc.
def save_pickle(obj, path):
    ensure_dir(path)
    with open(path, "wb") as f:
        pickle.dump(obj, f)
    print(f"[saved] pickle => {path}")
