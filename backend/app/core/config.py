"""App settings, read from environment variables or backend/.env."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    # backend/.env, wherever the server is started from (a .env in the current folder overrides it).
    model_config = SettingsConfigDict(env_file=(REPO_ROOT / "backend" / ".env", ".env"), extra="ignore")

    app_env: str = "development"
    database_url: str = "sqlite:///./interview.db"
    cors_origins: str = "http://localhost:5173"
    enable_visual_analysis: bool = False
    # Folder saved by model-training/text/finetune_goemotions.ipynb (experimental text emotion analysis).
    # First that exists: the large-model ensemble (build_ensemble.py), the calibrated BERT
    # (temperature + per-label thresholds, same weights), then the original BERT model.
    text_emotion_model_dir: Path = next(
        p for p in (
            REPO_ROOT / "model-training" / "text" / "outputs" / "text-emotion-ensemble",
            REPO_ROOT / "model-training" / "text" / "outputs" / "text-emotion-bert-calibrated",
            REPO_ROOT / "model-training" / "text" / "outputs" / "bert-goemotions-full" / "model",
        ) if p.is_dir() or p.name == "model"
    )
    # Pretrained Whisper weights for faster-whisper (speech-to-text runs locally on the CPU).
    speech_model_dir: Path = REPO_ROOT / "models" / "checkpoints" / "faster-whisper-small.en"
    # Largest recording accepted by POST /analysis/transcribe.
    max_audio_upload_mb: int = 50
    # Gaze estimation (approximate visual observation; weights trained on MPIIFaceGaze, CC BY-NC-SA 4.0).
    gaze_model_dir: Path = REPO_ROOT / "models" / "checkpoints" / "gaze-mpiifacegaze-resnet-simple"
    # Second gaze model (ETH-XGaze, CC BY-NC-SA 4.0 + terms), averaged with the first. Skipped if absent.
    gaze_eth_model_dir: Path = REPO_ROOT / "models" / "checkpoints" / "gaze-eth-xgaze-resnet18"
    # Answer scoring: sentence encoder (relevance, retrieval) and NLI cross-encoder (key points, conflicts).
    answer_encoder_dir: Path = REPO_ROOT / "models" / "checkpoints" / "bge-base-en-v1.5"
    # The NLI model fine-tuned on SciEntsBank (model-training/answer-scoring) if installed, else the zero-shot one.
    answer_nli_dir: Path = next(
        p for p in (
            REPO_ROOT / "models" / "checkpoints" / "nli-deberta-v3-base-scientsbank",
            REPO_ROOT / "models" / "checkpoints" / "nli-deberta-v3-base",
        ) if (p / "model.safetensors").is_file() or p.name == "nli-deberta-v3-base"
    )
    # Hesitation sounds ("uh", "um") from the audio: WavLM fine-tuned on PodcastFillers
    # (model-training/fillers). Optional: without it, fillers are counted from the transcript.
    filler_model_dir: Path = REPO_ROOT / "models" / "checkpoints" / "filler-wavlm"
    # Load the analysis models in the background when the server starts, so the first answer is not
    # slowed by loading them (about 1 to 3 minutes on a laptop CPU).
    warm_up_models: bool = True
    # Optional: questions written by Google's Gemini API for the role and CV (app/services/gemini_questions.py).
    # Without a key, questions come from the built-in bank. "auto" picks the newest
    # Gemini Flash-Lite model (fast), with other Flash models as fallbacks. The timeout covers all attempts.
    gemini_api_key: str = ""
    gemini_model: str = "auto"
    gemini_timeout_s: float = 45.0
    face_landmarker_path: Path = REPO_ROOT / "models" / "checkpoints" / "mediapipe" / "face_landmarker.task"
    # Kept under Starlette's 1 MB in-memory spool limit, so uploaded frames never touch the disk.
    max_frame_upload_kb: int = 1000


settings = Settings()
