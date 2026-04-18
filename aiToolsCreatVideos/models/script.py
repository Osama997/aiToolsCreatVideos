from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class VideoFormat(Enum):
    SHORT = "short"  # 9:16, <60s, 1080x1920
    LONG = "long"    # 16:9, 8-15min, 1920x1080


class Language(Enum):
    ARABIC = "ar"
    ENGLISH = "en"


# Ken Burns effect types
KEN_BURNS_EFFECTS = ["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up"]
TRANSITIONS = ["crossfade", "fade_black", "cut"]


@dataclass
class Scene:
    scene_number: int
    narration_text: str
    image_prompt: str
    image_negative_prompt: str = "blurry, text, watermark, low quality, deformed, ugly, disfigured, bad anatomy, extra limbs"
    duration_seconds: float = 0.0
    ken_burns_effect: str = "zoom_in"
    transition: str = "crossfade"

    # Populated during pipeline
    audio_file: Optional[str] = None
    actual_duration: float = 0.0
    image_file: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "scene_number": self.scene_number,
            "narration_text": self.narration_text,
            "image_prompt": self.image_prompt,
            "image_negative_prompt": self.image_negative_prompt,
            "duration_seconds": self.duration_seconds,
            "ken_burns_effect": self.ken_burns_effect,
            "transition": self.transition,
            "audio_file": self.audio_file,
            "actual_duration": self.actual_duration,
            "image_file": self.image_file,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Scene:
        return cls(
            scene_number=data["scene_number"],
            narration_text=data["narration_text"],
            image_prompt=data["image_prompt"],
            image_negative_prompt=data.get(
                "image_negative_prompt",
                "blurry, text, watermark, low quality, deformed, ugly, disfigured, bad anatomy, extra limbs",
            ),
            duration_seconds=data.get("duration_seconds", 0.0),
            ken_burns_effect=data.get("ken_burns_effect", "zoom_in"),
            transition=data.get("transition", "crossfade"),
            audio_file=data.get("audio_file"),
            actual_duration=data.get("actual_duration", 0.0),
            image_file=data.get("image_file"),
        )


@dataclass
class VideoScript:
    title: str
    description: str
    tags: list[str] = field(default_factory=list)
    language: Language = Language.ARABIC
    format: VideoFormat = VideoFormat.LONG
    scenes: list[Scene] = field(default_factory=list)
    topic: str = ""
    output_file: Optional[str] = None

    @property
    def total_duration(self) -> float:
        return sum(s.actual_duration or s.duration_seconds for s in self.scenes)

    def to_json(self) -> str:
        return json.dumps({
            "title": self.title,
            "description": self.description,
            "tags": self.tags,
            "language": self.language.value,
            "format": self.format.value,
            "topic": self.topic,
            "output_file": self.output_file,
            "scenes": [s.to_dict() for s in self.scenes],
        }, ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, json_str: str) -> VideoScript:
        data = json.loads(json_str)
        return cls(
            title=data["title"],
            description=data["description"],
            tags=data.get("tags", []),
            language=Language(data.get("language", "ar")),
            format=VideoFormat(data.get("format", "long")),
            topic=data.get("topic", ""),
            output_file=data.get("output_file"),
            scenes=[Scene.from_dict(s) for s in data.get("scenes", [])],
        )


@dataclass
class PipelineState:
    script_generated: bool = False
    tts_completed: bool = False
    images_completed: bool = False
    video_assembled: bool = False
    uploaded: bool = False
    script_json: Optional[str] = None
    work_dir: str = ""

    @property
    def script(self) -> Optional[VideoScript]:
        if self.script_json:
            return VideoScript.from_json(self.script_json)
        return None

    @script.setter
    def script(self, value: VideoScript):
        self.script_json = value.to_json()

    def save(self, path: str):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({
                "script_generated": self.script_generated,
                "tts_completed": self.tts_completed,
                "images_completed": self.images_completed,
                "video_assembled": self.video_assembled,
                "uploaded": self.uploaded,
                "script_json": self.script_json,
                "work_dir": self.work_dir,
            }, f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: str) -> PipelineState:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        state = cls()
        state.script_generated = data.get("script_generated", False)
        state.tts_completed = data.get("tts_completed", False)
        state.images_completed = data.get("images_completed", False)
        state.video_assembled = data.get("video_assembled", False)
        state.uploaded = data.get("uploaded", False)
        state.script_json = data.get("script_json")
        state.work_dir = data.get("work_dir", "")
        return state
