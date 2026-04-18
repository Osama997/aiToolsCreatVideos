from __future__ import annotations

import asyncio
import json
import os
import subprocess

import edge_tts

from models.script import Language, Scene


class TTSEngine:
    def __init__(
        self,
        voice_ar: str = "ar-SA-HamedNeural",
        voice_en: str = "en-US-GuyNeural",
        rate: str = "+0%",
        ffprobe_path: str = "ffprobe",
    ):
        self.voice_ar = voice_ar
        self.voice_en = voice_en
        self.rate = rate
        self.ffprobe_path = ffprobe_path

    async def generate_all(
        self,
        scenes: list[Scene],
        language: Language,
        output_dir: str,
    ) -> list[Scene]:
        """Generate audio for all scenes. Returns scenes with audio_file and actual_duration set."""
        os.makedirs(output_dir, exist_ok=True)
        voice = self.voice_ar if language == Language.ARABIC else self.voice_en

        for scene in scenes:
            audio_path = os.path.join(output_dir, f"scene_{scene.scene_number:03d}.mp3")

            communicate = edge_tts.Communicate(
                text=scene.narration_text,
                voice=voice,
                rate=self.rate,
            )
            await communicate.save(audio_path)

            scene.audio_file = audio_path
            scene.actual_duration = self._get_duration(audio_path)
            print(f"    Scene {scene.scene_number}: {scene.actual_duration:.1f}s")

        return scenes

    def _get_duration(self, audio_path: str) -> float:
        """Get audio duration in seconds using ffprobe."""
        try:
            result = subprocess.run(
                [
                    self.ffprobe_path,
                    "-v", "error",
                    "-show_entries", "format=duration",
                    "-of", "json",
                    audio_path,
                ],
                capture_output=True,
                text=True,
            )
            data = json.loads(result.stdout)
            return float(data["format"]["duration"])
        except Exception:
            # Fallback: estimate from file size (MP3 ~16KB/s for speech)
            size = os.path.getsize(audio_path)
            return size / 16000.0
