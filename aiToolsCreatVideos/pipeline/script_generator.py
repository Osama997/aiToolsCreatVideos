from __future__ import annotations

import json
import os
import re
import time

from google import genai
from google.genai import types

from models.script import Language, Scene, VideoFormat, VideoScript


class ScriptGenerator:
    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)
        self._prompts_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "prompts")

    async def generate(
        self,
        topic: str,
        fmt: VideoFormat,
        language: Language = Language.ARABIC,
    ) -> VideoScript:
        """Generate a complete video script from a topic."""
        prompt = self._build_prompt(topic, fmt, language)

        last_error = None
        for attempt in range(3):
            try:
                response = self.client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.85,
                    ),
                )
                script = self._parse_response(response.text, fmt, language)
                script.topic = topic
                return script
            except Exception as e:
                last_error = e
                if attempt < 2:
                    wait = 2 ** (attempt + 1)
                    print(f"  Retry {attempt + 1}/3 in {wait}s... ({e})")
                    time.sleep(wait)

        raise RuntimeError(f"Script generation failed after 3 attempts: {last_error}")

    def _build_prompt(self, topic: str, fmt: VideoFormat, language: Language) -> str:
        if fmt == VideoFormat.LONG:
            template_file = os.path.join(self._prompts_dir, "long_video.txt")
            params = {
                "topic": topic,
                "scene_count": "12-15",
                "min_duration": "8",
                "max_duration": "15",
            }
        else:
            template_file = os.path.join(self._prompts_dir, "short_video.txt")
            params = {
                "topic": topic,
                "scene_count": "3-5",
            }

        with open(template_file, "r", encoding="utf-8") as f:
            template = f.read()

        return template.format(**params)

    def _parse_response(self, text: str, fmt: VideoFormat, language: Language) -> VideoScript:
        """Parse Gemini JSON response into VideoScript."""
        # Try direct JSON parse first
        data = None
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            # Try extracting JSON from markdown code blocks
            match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
            if match:
                data = json.loads(match.group(1))

        if data is None:
            raise ValueError(f"Could not parse JSON from response: {text[:200]}...")

        scenes = []
        for s in data.get("scenes", []):
            scenes.append(Scene(
                scene_number=s["scene_number"],
                narration_text=s["narration_text"],
                image_prompt=s["image_prompt"],
                image_negative_prompt=s.get(
                    "image_negative_prompt",
                    "text, words, letters, watermark, blurry, low quality, deformed, ugly, disfigured",
                ),
                duration_seconds=s.get("duration_seconds", 40.0),
                ken_burns_effect=s.get("ken_burns_effect", "zoom_in"),
                transition=s.get("transition", "crossfade"),
            ))

        return VideoScript(
            title=data.get("title", ""),
            description=data.get("description", ""),
            tags=data.get("tags", []),
            language=language,
            format=fmt,
            scenes=scenes,
        )
