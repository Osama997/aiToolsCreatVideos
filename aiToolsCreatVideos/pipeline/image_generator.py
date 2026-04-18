from __future__ import annotations

import gc
import os
from typing import Optional

import torch
from diffusers import StableDiffusionXLPipeline
from PIL import Image

from models.script import Scene, VideoFormat


class ImageGenerator:
    def __init__(
        self,
        model_id: str = "stabilityai/stable-diffusion-xl-base-1.0",
        num_steps: int = 25,
        guidance_scale: float = 7.5,
    ):
        self.model_id = model_id
        self.num_steps = num_steps
        self.guidance_scale = guidance_scale
        self._pipe: Optional[StableDiffusionXLPipeline] = None

    def _load_model(self):
        """Load SDXL with all memory optimizations for 8GB VRAM."""
        print("    Loading Stable Diffusion XL model...")
        self._pipe = StableDiffusionXLPipeline.from_pretrained(
            self.model_id,
            torch_dtype=torch.float16,
            variant="fp16",
            use_safetensors=True,
        )
        # Critical memory optimizations for 8GB VRAM
        self._pipe.enable_attention_slicing("auto")
        self._pipe.enable_vae_slicing()
        self._pipe.enable_vae_tiling()
        self._pipe.to("cuda")

        vram = torch.cuda.memory_allocated() / 1024**3
        print(f"    Model loaded. VRAM used: {vram:.1f}GB")

    def _unload_model(self):
        """Free all GPU memory."""
        if self._pipe is not None:
            self._pipe.to("cpu")
            del self._pipe
            self._pipe = None
        torch.cuda.empty_cache()
        gc.collect()
        print("    GPU memory released.")

    def generate_all(
        self,
        scenes: list[Scene],
        fmt: VideoFormat,
        output_dir: str,
    ) -> list[Scene]:
        """Generate images for all scenes."""
        os.makedirs(output_dir, exist_ok=True)
        self._load_model()

        try:
            # Dimensions based on format
            if fmt == VideoFormat.LONG:
                width, height = 1024, 576   # ~16:9
            else:
                width, height = 576, 1024   # ~9:16

            # Quality-boosting suffix appended to every prompt
            quality_suffix = (
                ", masterpiece, best quality, ultra sharp, professional photography"
            )

            for scene in scenes:
                print(f"    Generating image for scene {scene.scene_number}...")

                prompt = scene.image_prompt + quality_suffix

                image = self._pipe(
                    prompt=prompt,
                    negative_prompt=scene.image_negative_prompt,
                    width=width,
                    height=height,
                    num_inference_steps=self.num_steps,
                    guidance_scale=self.guidance_scale,
                ).images[0]

                # Upscale to final video resolution for sharper Ken Burns
                if fmt == VideoFormat.LONG:
                    image = image.resize((1920, 1080), Image.LANCZOS)
                else:
                    image = image.resize((1080, 1920), Image.LANCZOS)

                img_path = os.path.join(output_dir, f"scene_{scene.scene_number:03d}.png")
                image.save(img_path, "PNG")
                scene.image_file = img_path

            return scenes
        finally:
            self._unload_model()
