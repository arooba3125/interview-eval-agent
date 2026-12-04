# Interview Practice Agent

Practise interviews out loud. Answer questions on camera and microphone, then review your transcript and the measured delivery of each answer. All analysis runs locally.

## Requirements

- Windows, macOS or Linux
- Python 3.11 or 3.12
- Node.js 20 or newer
- About 1 GB of disk space for the models

## 1. Backend

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pip install -e "../models[speech,text,visual]"
copy .env.example .env                # macOS/Linux: cp .env.example .env
```

## 2. Models

Download the pretrained models into `models/checkpoints/` (about 1.4 GB in total). Run from the `models` folder with the backend environment active:

```powershell
cd ..\models
python -c "from huggingface_hub import snapshot_download as d; d('Systran/faster-whisper-small.en', local_dir='checkpoints/faster-whisper-small.en')"
python -c "from huggingface_hub import snapshot_download as d; d('BAAI/bge-base-en-v1.5', local_dir='checkpoints/bge-base-en-v1.5', allow_patterns=['*.json','*.txt','model.safetensors'])"
python -c "from huggingface_hub import snapshot_download as d; d('MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli', local_dir='checkpoints/nli-deberta-v3-base', allow_patterns=['*.json','spm.model','model.safetensors'])"
python -c "from huggingface_hub import snapshot_download as d; d('hysts/ptgaze-mpiifacegaze-resnet-simple', local_dir='checkpoints/gaze-mpiifacegaze-resnet-simple')"
python -c "from huggingface_hub import snapshot_download as d; d('hysts/ptgaze-eth-xgaze-resnet18', local_dir='checkpoints/gaze-eth-xgaze-resnet18')"
mkdir checkpoints\mediapipe
curl.exe -L -o checkpoints\mediapipe\face_landmarker.task https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task
```

The text emotion model is trained by this project rather than downloaded. To enable it, train it with the notebooks in `model-training/text/` (see [docs/TRAINING.md](docs/TRAINING.md)) or copy an existing `model-training/text/outputs/` folder. Without it, the app runs normally and shows that this analysis is unavailable.

The answer-scoring NLI model fine-tuned on SciEntsBank is also trained by this project (Colab notebook in `model-training/answer-scoring/`, see [docs/TRAINING.md](docs/TRAINING.md)). `check_finetuned.py` installs it to `models/checkpoints/nli-deberta-v3-base-scientsbank`, and the backend uses it when that folder exists. Without it, the backend uses the zero-shot NLI model downloaded above.

The filler model (detects "uh" and "um" in the audio) is also trained by this project: Colab notebook in `model-training/fillers/`, then `install_filler_model.py` (see [docs/TRAINING.md](docs/TRAINING.md)). It is optional; without it, fillers are counted from the transcript.

## 3. Frontend

```powershell
cd ..\frontend
npm install
copy .env.example .env                # optional
```

## 4. Run

Start the backend and the frontend in two terminals:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --port 8000
```

```powershell
cd frontend
npm run dev
```

Open http://localhost:5173. The API documentation is at http://localhost:8000/docs.

The first answer takes longer while the models load (up to about 30 seconds).

## 5. Tests

```powershell
cd backend;  python -m pytest
cd ..\models; python -m pytest tests
cd ..\frontend; npm run build
```

## Configuration

Settings are read from `backend/.env` and `frontend/.env`; the example files list every option. Model folders default to `models/checkpoints/` and `model-training/text/outputs/`.

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): structure, API and data flow
- [docs/MODELS.md](docs/MODELS.md): models, measurements, evaluation results and licences
- [docs/TRAINING.md](docs/TRAINING.md): training and evaluating the text emotion model

The gaze models are trained on datasets licensed for non-commercial research use only (CC BY-NC-SA 4.0). See [docs/MODELS.md](docs/MODELS.md).
