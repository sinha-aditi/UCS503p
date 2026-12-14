![Tiet Logo](assets/tiet-logo.svg){ .tiet-logo }

**UCS503: Software Engineering (Project)**  
**TIET Patiala**

# StressSense: Multimodal Stress Detection & Adaptive Wellness Assistant

**Author(s)**:

* Aditi Sinha (`1024030024`)
* Sajneet Kaur Grewal (`1024030016`)

StressSense is a privacy-first web application combining multimodal ML (**Face**, **Voice**, **Survey**) with a safety-guarded AI wellness chatbot (**DistilBERT** + **Google Gemini**) and adaptive calming interventions (**Breathing**, **5-4-3-2-1 Grounding**, **PMR**, and **Guided Journaling**).

## Architecture Overview

| Component | Dataset | Model | Purpose |
| :--- | :--- | :--- | :--- |
| **Face** | FER2013 (~30k images) | 2D CNN (TensorFlow/Keras) | Facial expression stress scoring |
| **Voice** | RAVDESS (2,880 clips) | CNN on 40 MFCCs (Librosa) | Vocal stress scoring |
| **Survey** | instantQuestionnaires | 1D CNN (TensorFlow/Keras) | Self-reported stress scoring |
| **Intent Router** | Custom wellness dataset (685 rows) | Fine-tuned DistilBERT | Intent routing & medical/off-topic guardrails |
| **LLM** | Pre-trained | Google Gemini | Empathetic chat & journal trigger reflection |

## Installation & Usage

```shell
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
./venv/bin/python3 -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
