from __future__ import annotations

import glob
import os
import random
import re
from datetime import datetime

from config import Config
from models.script import Language, PipelineState, VideoFormat, VideoScript
from pipeline.image_generator import ImageGenerator
from pipeline.script_generator import ScriptGenerator
from pipeline.tts_engine import TTSEngine
from pipeline.video_builder import VideoBuilder
from pipeline.youtube_uploader import YouTubeUploader


def _slugify(text: str) -> str:
    """Create a safe directory name from text."""
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s]+", "_", text.strip())
    return text[:40] or "video"


class PipelineOrchestrator:
    def __init__(self, config: Config):
        self.config = config
        self.script_gen = ScriptGenerator(config.gemini_api_key)
        self.tts = TTSEngine(
            voice_ar=config.edge_tts_voice_ar,
            voice_en=config.edge_tts_voice_en,
            rate=config.edge_tts_rate,
            ffprobe_path=config.ffmpeg_path.replace("ffmpeg", "ffprobe"),
        )
        self.img_gen = ImageGenerator(
            model_id=config.sd_model_id,
            num_steps=config.sd_steps,
            guidance_scale=config.sd_guidance_scale,
        )
        self.video_builder = VideoBuilder(ffmpeg_path=config.ffmpeg_path)
        self.uploader = YouTubeUploader(config.youtube_client_secret_file)

    async def run(
        self,
        topic: str,
        fmt: VideoFormat = VideoFormat.LONG,
        language: Language = Language.ARABIC,
        upload: bool = False,
        privacy: str = "private",
        resume_dir: str | None = None,
    ) -> str:
        """Run the full pipeline. Returns path to final video."""

        # Setup work directory
        if resume_dir:
            work_dir = resume_dir
            state_path = os.path.join(work_dir, "state.json")
            state = PipelineState.load(state_path)
            print(f"Resuming from: {work_dir}")
        else:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            slug = _slugify(topic)
            work_dir = os.path.join(self.config.temp_dir, f"{timestamp}_{slug}")
            os.makedirs(work_dir, exist_ok=True)
            state = PipelineState(work_dir=work_dir)
            state_path = os.path.join(work_dir, "state.json")

        try:
            # ── Step 1: Generate Script ──
            if not state.script_generated:
                print(f"\n[1/5] Generating script for: {topic}")
                script = await self.script_gen.generate(topic, fmt, language)
                script.topic = topic
                state.script = script
                state.script_generated = True
                state.save(state_path)
                print(f"  Title: {script.title}")
                print(f"  Scenes: {len(script.scenes)}")
            else:
                script = state.script
                print(f"\n[1/5] Script loaded from cache ({len(script.scenes)} scenes)")

            # ── Step 2: Generate Voice ──
            if not state.tts_completed:
                print("\n[2/5] Generating voiceover...")
                audio_dir = os.path.join(work_dir, "audio")
                script.scenes = await self.tts.generate_all(
                    script.scenes, language, audio_dir
                )
                total = sum(s.actual_duration for s in script.scenes)
                print(f"  Total audio: {total:.1f}s ({total/60:.1f}min)")
                state.script = script
                state.tts_completed = True
                state.save(state_path)
            else:
                script = state.script
                print("\n[2/5] Audio loaded from cache")

            # ── Step 3: Generate Images (GPU) ──
            if not state.images_completed:
                print("\n[3/5] Generating images (this takes a while)...")
                img_dir = os.path.join(work_dir, "images")
                script.scenes = self.img_gen.generate_all(
                    script.scenes, fmt, img_dir
                )
                state.script = script
                state.images_completed = True
                state.save(state_path)
            else:
                script = state.script
                print("\n[3/5] Images loaded from cache")

            # ── Step 4: Build Video ──
            if not state.video_assembled:
                print("\n[4/5] Building video...")
                music_path = self._pick_music()
                name = _slugify(script.topic or topic)
                output_name = f"{name}_{fmt.value}.mp4"
                output_path = os.path.join(self.config.output_dir, output_name)
                os.makedirs(self.config.output_dir, exist_ok=True)

                script.output_file = self.video_builder.build(
                    script, fmt, music_path, output_path
                )
                state.script = script
                state.video_assembled = True
                state.save(state_path)
                print(f"  Video saved: {script.output_file}")
            else:
                script = state.script
                print(f"\n[4/5] Video already built: {script.output_file}")

            # ── Step 5: Upload ──
            if upload and not state.uploaded:
                print("\n[5/5] Uploading to YouTube...")
                self.uploader.authenticate()
                url = self.uploader.upload(script, script.output_file, privacy=privacy)
                state.uploaded = True
                state.save(state_path)
                print(f"  Published: {url}")
            elif not upload:
                print("\n[5/5] Upload skipped (use --upload to publish)")
            else:
                print("\n[5/5] Already uploaded")

            print(f"\nDone! Video: {script.output_file}")
            return script.output_file

        except Exception as e:
            state.save(state_path)
            print(f"\nPipeline failed: {e}")
            print(f"Resume with: python main.py --resume \"{work_dir}\"")
            raise

    def _pick_music(self) -> str | None:
        """Pick a random background music file from assets/music/."""
        music_dir = os.path.join(self.config.assets_dir, "music")
        if not os.path.isdir(music_dir):
            return None
        files = glob.glob(os.path.join(music_dir, "*.mp3"))
        if not files:
            return None
        return random.choice(files)
