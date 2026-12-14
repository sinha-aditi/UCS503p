import json, pickle, warnings
warnings.filterwarnings("ignore")

h = json.load(open("project/models/audio_model_history.json"))
print("keys:", list(h.keys()))
for k, v in h.items():
    print(k, "| epochs:", len(v), "| final:", round(v[-1], 4))

le = pickle.load(open("project/models/audio_model_labels.pkl", "rb"))
print("audio classes:", list(le.classes_))
