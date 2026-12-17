"""App settings, read from environment variables or backend/.env."""
from pathlib import Path  # load Path from file path tools

from pydantic_settings import BaseSettings, SettingsConfigDict  # load BaseSettings, SettingsConfigDict from pydantic_settings

REPO_ROOT = Path(__file__).resolve().parents[3]  # the main project folder, three levels above this one


class Settings(BaseSettings):  # all settings of the server in one place
    # backend/.env, wherever the server is started from (a .env in the current folder overrides it).
    model_config = SettingsConfigDict(env_file=(REPO_ROOT / "backend" / ".env", ".env"), extra="ignore")  # where to read the settings from; ignore unknown ones

    app_env: str = "development"  # the server runs in development mode by default
    database_url: str = "sqlite:///./interview.db"  # the database file
    cors_origins: str = "http://localhost:5173"  # the website address that may call this server
    enable_visual_analysis: bool = False  # the early visual analysis is switched off
    # Folder saved by model-training/text/finetune_goemotions.ipynb (experimental text emotion analysis).
    # First that exists: the large-model ensemble (build_ensemble.py), the calibrated BERT
    # (temperature + per-label thresholds, same weights), then the original BERT model.
    text_emotion_model_dir: Path = next(  # folder of the text emotion model: take the first one that exists
        p for p in (  # check these folders in order
            REPO_ROOT / "model-training" / "text" / "outputs" / "text-emotion-ensemble",  # best choice: RoBERTa and BERT together
            REPO_ROOT / "model-training" / "text" / "outputs" / "text-emotion-bert-calibrated",  # second choice: BERT with corrected probabilities
            REPO_ROOT / "model-training" / "text" / "outputs" / "bert-goemotions-full" / "model",  # last choice: the first BERT model
        ) if p.is_dir() or p.name == "model"  # accept a folder if it exists, or the last one in any case
    )  # end of text_emotion_model_dir
    # Pretrained Whisper weights for faster-whisper (speech-to-text runs locally on the CPU).
    speech_model_dir: Path = REPO_ROOT / "models" / "checkpoints" / "faster-whisper-small.en"  # folder of the Whisper speech-to-text model
    # Largest recording accepted by POST /analysis/transcribe.
    max_audio_upload_mb: int = 50  # largest recording in megabytes
    # Gaze estimation (approximate visual observation; weights trained on MPIIFaceGaze, CC BY-NC-SA 4.0).
    gaze_model_dir: Path = REPO_ROOT / "models" / "checkpoints" / "gaze-mpiifacegaze-resnet-simple"  # folder of the first gaze model
    # Second gaze model (ETH-XGaze, CC BY-NC-SA 4.0 + terms), averaged with the first. Skipped if absent.
    gaze_eth_model_dir: Path = REPO_ROOT / "models" / "checkpoints" / "gaze-eth-xgaze-resnet18"  # folder of the second gaze model
    # Answer scoring: sentence encoder (relevance, retrieval) and NLI cross-encoder (key points, conflicts).
    answer_encoder_dir: Path = REPO_ROOT / "models" / "checkpoints" / "bge-base-en-v1.5"  # folder of the BGE sentence model (finds similar meaning)
    # The NLI model fine-tuned on SciEntsBank (model-training/answer-scoring) if installed, else the zero-shot one.
    answer_nli_dir: Path = next(  # folder of the answer scoring model: take the first one that exists
        p for p in (  # check these folders in order
            REPO_ROOT / "models" / "checkpoints" / "nli-deberta-v3-base-scientsbank",  # best choice: our fine-tuned model
            REPO_ROOT / "models" / "checkpoints" / "nli-deberta-v3-base",  # second choice: the original model without our training
        ) if (p / "model.safetensors").is_file() or p.name == "nli-deberta-v3-base"  # accept it if the weights file exists, or the last one in any case
    )  # end of answer_nli_dir
    # Hesitation sounds ("uh", "um") from the audio: WavLM fine-tuned on PodcastFillers
    # (model-training/fillers). Optional: without it, fillers are counted from the transcript.
    filler_model_dir: Path = REPO_ROOT / "models" / "checkpoints" / "filler-wavlm"  # folder of our fine-tuned "uh"/"um" model
    # Load the analysis models in the background when the server starts, so the first answer is not
    # slowed by loading them (about 1 to 3 minutes on a laptop CPU).
    warm_up_models: bool = True  # load the models when the server starts
    # Optional: questions written by Google's Gemini API for the role and CV (app/services/gemini_questions.py).
    # Without a key, questions come from the built-in bank. "auto" picks the newest
    # Gemini Flash-Lite model (fast), with other Flash models as fallbacks. The timeout covers all attempts.
    gemini_api_key: str = ""  # secret key for Gemini (empty means not used)
    gemini_model: str = "auto"  # which Gemini model to use
    gemini_timeout_s: float = 45.0  # longest waiting time for Gemini, in seconds
    face_landmarker_path: Path = REPO_ROOT / "models" / "checkpoints" / "mediapipe" / "face_landmarker.task"  # the file of the MediaPipe face finder
    # Kept under Starlette's 1 MB in-memory spool limit, so uploaded frames never touch the disk.
    max_frame_upload_kb: int = 1000  # largest camera picture in kilobytes


settings = Settings()  # one shared settings object for the whole server
