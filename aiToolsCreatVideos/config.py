from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

from dotenv import load_dotenv


@dataclass
class Config:
    # API Keys
    gemini_api_key: str = ""
    youtube_client_secret_file: str = "client_secret.json"

    # Edge TTS
    edge_tts_voice_ar: str = "ar-SA-HamedNeural"
    edge_tts_voice_en: str = "en-US-GuyNeural"
    edge_tts_rate: str = "+0%"

    # Stable Diffusion
    sd_model_id: str = "stabilityai/stable-diffusion-xl-base-1.0"
    sd_steps: int = 25
    sd_guidance_scale: float = 7.5

    # Video
    background_music_volume: float = 0.25
    ffmpeg_path: str = "ffmpeg"

    # Paths
    output_dir: str = "output"
    temp_dir: str = "temp"
    assets_dir: str = "assets"

    @classmethod
    def load(cls, env_path: str | None = None) -> Config:
        """Load config from .env file."""
        base_dir = os.path.dirname(os.path.abspath(__file__))

        if env_path:
            load_dotenv(env_path)
        else:
            load_dotenv(os.path.join(base_dir, ".env"))

        cfg = cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
            youtube_client_secret_file=os.getenv("YOUTUBE_CLIENT_SECRET_FILE", "client_secret.json"),
            edge_tts_voice_ar=os.getenv("EDGE_TTS_VOICE_AR", "ar-SA-HamedNeural"),
            edge_tts_voice_en=os.getenv("EDGE_TTS_VOICE_EN", "en-US-GuyNeural"),
            edge_tts_rate=os.getenv("EDGE_TTS_RATE", "+0%"),
            sd_model_id=os.getenv("SD_MODEL_ID", "stabilityai/stable-diffusion-xl-base-1.0"),
            sd_steps=int(os.getenv("SD_STEPS", "25")),
            sd_guidance_scale=float(os.getenv("SD_GUIDANCE_SCALE", "7.5")),
            background_music_volume=float(os.getenv("BACKGROUND_MUSIC_VOLUME", "0.25")),
            ffmpeg_path=os.getenv("FFMPEG_PATH", "ffmpeg"),
            output_dir=os.getenv("OUTPUT_DIR", os.path.join(base_dir, "output")),
            temp_dir=os.getenv("TEMP_DIR", os.path.join(base_dir, "temp")),
            assets_dir=os.getenv("ASSETS_DIR", os.path.join(base_dir, "assets")),
        )

        # Make paths absolute
        for attr in ("output_dir", "temp_dir", "assets_dir"):
            path = getattr(cfg, attr)
            if not os.path.isabs(path):
                setattr(cfg, attr, os.path.join(base_dir, path))

        return cfg

    def validate(self) -> list[str]:
        """Return list of validation errors, empty if all good."""
        errors = []
        if not self.gemini_api_key:
            errors.append("GEMINI_API_KEY is not set. Get one from https://aistudio.google.com/apikeys")
        return errors
