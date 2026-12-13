# SentinelAI

Real-time helmet and safety-vest monitoring that runs on a laptop GPU. It watches a video, an image or a live camera, speaks a Hindi warning when someone is not wearing a helmet or vest, and logs every violation so it can be queried in plain language.

## What it does

- **Detects** helmet, no-helmet, vest and no-vest with a custom-trained YOLOv8 model.
- **Alerts workers** with a Hindi voice message and an on-screen banner as soon as a violation is confirmed.
- **Web app** to upload a video or image, or connect a webcam or IP camera (RTSP).
- **Tracks and logs** violations to a local SQLite database with a snapshot (`sentinel.py`).
- **Describes the scene** with a small local vision-language model (Ollama).
- **Chat with the log:** ask "how many no-helmet violations today?" and a local LLM turns it into a read-only SQL query.
- **Runs locally.** Video stays on the machine.

## How it works

```
camera / video / image
        |
   YOLOv8 detector  --->  alert rule (5 of the last 20 frames)
        |                        |
   tracking + log           Hindi voice + UI banner
        |
 SQLite  --->  local VLM description  --->  chat (text to SQL)
```

The alert rule stops single-frame glitches from triggering a warning. Each class also has its own confidence threshold, because "no-helmet" is the hardest class to detect.

## Results

| Item | Value |
|---|---|
| Live speed (webcam, YOLOv8s, GTX 1650 4 GB) | about 40 FPS |
| Final model | YOLOv8s trained on Colab, 4 classes: helmet, no-helmet, vest, no-vest |
| First 10-class run, overall mAP50 | 0.54 |
| First run, helmet / vest AP50 | 0.96 / 0.97 |
| First run, no-helmet / no-vest AP50 | 0.38 / 0.66 |

The weak no-helmet score in the first run is why the final model was retrained on four classes only.

## Known limitations

- "No-helmet" is the weakest class. Close-up faces from a laptop camera are harder than the site footage it was trained on.
- Bright clothing, for example a red jersey, can be mistaken for a vest.
- Trained on public images. It needs retraining on footage from the real site before any real deployment.
- The vision model is small and sometimes describes a scene loosely. The violation type always comes from the detector, not from the VLM.

## Privacy

SentinelAI does not identify people. It only checks for protective equipment. Snapshots and the database stay on the local machine and are not part of this repository.

## Setup (Windows, Python 3.11)

```
python -m venv venv
venv\Scripts\activate
python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
python -m pip install -r requirements.txt
mkdir snapshots
```

1. Create the Hindi voice files once (needs internet): `python make_voices.py`
2. Run the web app: `python webapp.py`, then open http://localhost:8000
3. Optional, for descriptions and chat: install [Ollama](https://ollama.com), then run
   `ollama pull llava-phi3` and `ollama pull qwen2.5:1.5b`
4. Optional, full pipeline with logging: `python sentinel.py`, then `python dashboard_lite.py` or `python chat.py`

The trained model `best_ppe4.pt` is included in this repository.

## Files

| File | Purpose |
|---|---|
| `webapp.py` | Web app: upload, live camera, Hindi alerts |
| `sentinel.py` | Camera pipeline with tracking, logging, VLM description and voice |
| `dashboard_lite.py` | Local report dashboard with no extra libraries |
| `chat.py` | Ask questions about the log in plain language |
| `make_voices.py` | Creates the Hindi alert audio files |

## Credits

- Dataset: [PPE Detection](https://universe.roboflow.com/testcasque/ppe-detection-qlq3d) by testcasque on Roboflow Universe, licensed CC BY 4.0.
- Detector: [Ultralytics YOLOv8](https://github.com/ultralytics/ultralytics).
- Local models served with [Ollama](https://ollama.com). Hindi voice from Microsoft Edge neural text to speech.

## Roadmap

- Multiple cameras from a config file
- Person-first helmet check to improve no-helmet accuracy
- Hooter or siren output with an ESP32

Built by Toshit.
