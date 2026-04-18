from __future__ import annotations

import glob
import os
import subprocess
import tempfile

from models.script import Scene, VideoFormat, VideoScript


class VideoBuilder:
    """Builds the final video using FFmpeg: Ken Burns animation + concatenation + audio mixing."""

    # Ken Burns filter templates
    # Each operates on a pre-scaled image (3x output resolution for smooth zoom/pan)
    EFFECTS = {
        "zoom_in": (
            "zoompan=z='min(1+0.0008*in,1.4)'"
            ":x='iw/2-(iw/zoom/2)'"
            ":y='ih/2-(ih/zoom/2)'"
            ":d={frames}:s={w}x{h}:fps={fps}"
        ),
        "zoom_out": (
            "zoompan=z='if(eq(on,1),1.4,max(zoom-0.0008,1.0))'"
            ":x='iw/2-(iw/zoom/2)'"
            ":y='ih/2-(ih/zoom/2)'"
            ":d={frames}:s={w}x{h}:fps={fps}"
        ),
        "pan_left": (
            "zoompan=z='1.2'"
            ":x='iw*0.15*(1-in/{frames})'"
            ":y='ih/2-(ih/zoom/2)'"
            ":d={frames}:s={w}x{h}:fps={fps}"
        ),
        "pan_right": (
            "zoompan=z='1.2'"
            ":x='iw*0.15*(in/{frames})'"
            ":y='ih/2-(ih/zoom/2)'"
            ":d={frames}:s={w}x{h}:fps={fps}"
        ),
        "pan_up": (
            "zoompan=z='1.2'"
            ":x='iw/2-(iw/zoom/2)'"
            ":y='ih*0.15*(1-in/{frames})'"
            ":d={frames}:s={w}x{h}:fps={fps}"
        ),
    }

    def __init__(self, ffmpeg_path: str = "ffmpeg"):
        self.ffmpeg_path = ffmpeg_path
        self.fps = 30

    def build(
        self,
        script: VideoScript,
        fmt: VideoFormat,
        music_path: str | None,
        output_path: str,
    ) -> str:
        """Build the complete video. Returns path to final MP4."""
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

        work_dir = os.path.dirname(output_path)
        clips_dir = os.path.join(work_dir, "_clips")
        os.makedirs(clips_dir, exist_ok=True)

        if fmt == VideoFormat.LONG:
            out_w, out_h = 1920, 1080
        else:
            out_w, out_h = 1080, 1920

        # Phase A: Create animated scene clips
        clip_paths = []
        for scene in script.scenes:
            clip_path = os.path.join(clips_dir, f"clip_{scene.scene_number:03d}.mp4")
            self._build_scene_clip(scene, out_w, out_h, clip_path)
            clip_paths.append(clip_path)
            print(f"    Clip {scene.scene_number}/{len(script.scenes)} done")

        # Phase B: Concatenate all clips
        concat_path = os.path.join(work_dir, "_concatenated.mp4")
        self._concatenate_clips(clip_paths, concat_path)
        print("    Concatenation done")

        # Phase C: Add background music (if provided)
        if music_path and os.path.exists(music_path):
            self._add_background_music(concat_path, music_path, output_path)
            print("    Background music mixed")
        else:
            # No music — just copy
            os.replace(concat_path, output_path)
            print("    No background music — skipped")

        # Cleanup temp files
        for f in clip_paths:
            _safe_remove(f)
        _safe_remove(concat_path)
        _safe_remove_dir(clips_dir)

        return output_path

    def _build_scene_clip(
        self,
        scene: Scene,
        out_w: int,
        out_h: int,
        output_path: str,
    ):
        """Create one animated clip: image + Ken Burns + audio + fade in/out."""
        duration = scene.actual_duration + 0.5  # small padding
        total_frames = int(duration * self.fps)

        effect_template = self.EFFECTS.get(scene.ken_burns_effect, self.EFFECTS["zoom_in"])
        effect = effect_template.format(
            frames=total_frames,
            w=out_w,
            h=out_h,
            fps=self.fps,
        )

        # Fade in first 0.4s, fade out last 0.4s
        fade_in = "fade=t=in:st=0:d=0.4"
        fade_out_start = max(0, duration - 0.4)
        fade_out = f"fade=t=out:st={fade_out_start:.2f}:d=0.4"

        # Scale image up first (3x) for smoother zoompan, then apply effect
        filter_complex = (
            f"[0:v]scale={out_w * 3}:{out_h * 3}:flags=lanczos,"
            f"{effect},"
            f"{fade_in},{fade_out},"
            f"format=yuv420p[v]"
        )

        cmd = [
            self.ffmpeg_path,
            "-loop", "1",
            "-i", scene.image_file,
            "-i", scene.audio_file,
            "-filter_complex", filter_complex,
            "-map", "[v]",
            "-map", "1:a",
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "18",           # High quality
            "-profile:v", "high",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            "-y",
            output_path,
        ]
        self._run_ffmpeg(cmd)

    def _concatenate_clips(self, clip_paths: list[str], output_path: str):
        """Concatenate clips using concat demuxer (lossless)."""
        # Write filelist
        filelist_path = output_path + ".filelist.txt"
        with open(filelist_path, "w", encoding="utf-8") as f:
            for path in clip_paths:
                # FFmpeg concat needs forward slashes and escaped quotes
                safe_path = path.replace("\\", "/")
                f.write(f"file '{safe_path}'\n")

        cmd = [
            self.ffmpeg_path,
            "-f", "concat",
            "-safe", "0",
            "-i", filelist_path,
            "-c", "copy",
            "-y",
            output_path,
        ]
        self._run_ffmpeg(cmd)
        _safe_remove(filelist_path)

    def _add_background_music(
        self,
        video_path: str,
        music_path: str,
        output_path: str,
        music_volume: float = 0.25,
    ):
        """Mix background music under narration with volume ducking."""
        # Loop music to match video length, reduce volume
        filter_complex = (
            f"[1:a]volume={music_volume}[music];"
            f"[0:a][music]amix=inputs=2:duration=first:dropout_transition=3[aout]"
        )

        cmd = [
            self.ffmpeg_path,
            "-i", video_path,
            "-stream_loop", "-1",
            "-i", music_path,
            "-filter_complex", filter_complex,
            "-map", "0:v",
            "-map", "[aout]",
            "-c:v", "copy",         # Don't re-encode video
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            "-y",
            output_path,
        ]
        self._run_ffmpeg(cmd)

    def _run_ffmpeg(self, cmd: list[str]):
        """Run an FFmpeg command, raise on failure."""
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"FFmpeg failed (exit {result.returncode}):\n{result.stderr[-1000:]}"
            )


def _safe_remove(path: str):
    try:
        os.remove(path)
    except OSError:
        pass


def _safe_remove_dir(path: str):
    try:
        os.rmdir(path)
    except OSError:
        pass
