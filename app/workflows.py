"""ComfyUI API workflows matching VideoScope's graphs for the models on CUBE-ALIEN."""

from __future__ import annotations

from typing import Any

NEG_VIDEO = (
    "vivid oversaturated colors, overexposed, static, blurry details, subtitles, watermark, text, letters, logo, "
    "painting, still image, grayish, worst quality, low quality, JPEG artifacts, ugly, deformed, flicker, jitter, shaky camera, morphing"
)
NEG_PEOPLE = "people, person, human, man, woman, face, silhouette, figure walking into frame, hands, fingers, text, letters, words, subtitles, "
ANIM_NEG = (
    "blurry details, static, still image, frozen, subtitles, watermark, text, letters, logo, worst quality, low quality, "
    "JPEG artifacts, ugly, deformed, flicker, jitter, morphing, melting, extra limbs, distorted face, shaky camera"
)
LTX_NEG = "pc game, console game, video game, cartoon, childish, ugly, blurry, low quality, watermark, text, subtitles, deformed"
MUSIC_NEG = "low quality, noise, distortion, vocals, speech, singing, clipping"

LTX25 = {
    "unet": "ltx-2.5-22b-distilled-UD-Q2_K_XL.gguf",
    "clip": "gemma4-12b-with-proj-ltx-2.5-bf16.safetensors",
    "vae": "ltx-2.5-video-vae-conv-bf16.safetensors",
    "avae": "ltx-2.5-audio-vae-bf16.safetensors",
    "up": "ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
}

PONY_CKPT = "ponyRealism_V23.safetensors"
JUGGERNAUT_CKPT = "Juggernaut-XI-byRunDiffusion.safetensors"


def _seed(settings: dict[str, Any]) -> int:
    seed = int(settings.get("seed") or 0)
    return seed if seed >= 0 else 0


def wf_flux_klein(prompt: str, w: int, h: int, steps: int, seed: int, prefix: str) -> dict[str, Any]:
    return {
        "70": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux-2-klein-4b-fp8.safetensors", "weight_dtype": "default"}},
        "71": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b.safetensors", "type": "flux2", "device": "default"}},
        "72": {"class_type": "VAELoader", "inputs": {"vae_name": "flux2-vae.safetensors"}},
        "74": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["71", 0]}},
        "76": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["74", 0]}},
        "63": {"class_type": "CFGGuider", "inputs": {"cfg": 1.0, "model": ["70", 0], "positive": ["74", 0], "negative": ["76", 0]}},
        "61": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "62": {"class_type": "Flux2Scheduler", "inputs": {"steps": steps, "width": w, "height": h}},
        "66": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "73": {"class_type": "RandomNoise", "inputs": {"noise_seed": int(seed)}},
        "64": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["73", 0], "guider": ["63", 0], "sampler": ["61", 0], "sigmas": ["62", 0], "latent_image": ["66", 0]}},
        "65": {"class_type": "VAEDecode", "inputs": {"samples": ["64", 0], "vae": ["72", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["65", 0]}},
    }


def wf_zimage(prompt: str, w: int, h: int, steps: int, seed: int, prefix: str) -> dict[str, Any]:
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "z_image_turbo_bf16.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b.safetensors", "type": "lumina2", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "4": {"class_type": "ModelSamplingAuraFlow", "inputs": {"shift": 3.0, "model": ["1", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "6": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["5", 0]}},
        "7": {"class_type": "EmptySD3LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "8": {"class_type": "KSampler", "inputs": {"seed": int(seed), "steps": steps, "cfg": 1.0, "sampler_name": "res_multistep", "scheduler": "simple", "denoise": 1.0, "model": ["4", 0], "positive": ["5", 0], "negative": ["6", 0], "latent_image": ["7", 0]}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["9", 0]}},
    }


def wf_sdxl(prompt: str, w: int, h: int, steps: int, seed: int, prefix: str, neg: str = "", ckpt: str = JUGGERNAUT_CKPT) -> dict[str, Any]:
    neg_txt = neg or "blurry, lowres, deformed, jpeg artifacts, watermark, text"
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": neg_txt, "clip": ["1", 1]}},
        "4": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "5": {"class_type": "KSampler", "inputs": {"seed": int(seed), "steps": steps, "cfg": 4.5, "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": 1.0, "model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0]}},
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["6", 0]}},
    }


def wf_flux1_gguf(prompt: str, w: int, h: int, steps: int, seed: int, prefix: str) -> dict[str, Any]:
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "flux1-dev-Q4_K_S.gguf"}},
        "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "clip_l.safetensors", "clip_name2": "t5xxl_fp8_e4m3fn_scaled.safetensors", "type": "flux", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "FluxGuidance", "inputs": {"guidance": 3.5, "conditioning": ["4", 0]}},
        "6": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}},
        "7": {"class_type": "EmptySD3LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "8": {"class_type": "KSampler", "inputs": {"seed": int(seed), "steps": steps, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0, "model": ["1", 0], "positive": ["5", 0], "negative": ["6", 0], "latent_image": ["7", 0]}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["9", 0]}},
    }


def wf_upscale(img: str, prefix: str) -> dict[str, Any]:
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": img}},
        "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": "RealESRGAN_x4plus.pth"}},
        "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["3", 0]}},
    }


def wf_wan(prompt: str, img: str | None, seed: int, prefix: str, w: int = 832, h: int = 480, length: int = 49, steps: int = 20, neg: str = "") -> dict[str, Any]:
    graph: dict[str, Any] = {
        "37": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan2.2_ti2v_5B_fp16.safetensors", "weight_dtype": "default"}},
        "38": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan", "device": "default"}},
        "39": {"class_type": "VAELoader", "inputs": {"vae_name": "wan2.2_vae.safetensors"}},
        "48": {"class_type": "ModelSamplingSD3", "inputs": {"shift": 8, "model": ["37", 0]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["38", 0]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": ANIM_NEG + ((", " + neg) if neg else ""), "clip": ["38", 0]}},
        "55": {"class_type": "Wan22ImageToVideoLatent", "inputs": {"width": w, "height": h, "length": length, "batch_size": 1, "vae": ["39", 0]}},
        "3": {"class_type": "KSampler", "inputs": {"seed": int(seed), "steps": steps, "cfg": 5, "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1, "model": ["48", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["55", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["39", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["8", 0]}},
    }
    if img:
        graph["56"] = {"class_type": "LoadImage", "inputs": {"image": img}}
        graph["55"]["inputs"]["start_image"] = ["56", 0]
    return graph


def wf_ltxv(prompt: str, img: str, seed: int, prefix: str, w: int = 768, h: int = 432, length: int = 49, steps: int = 8) -> dict[str, Any]:
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "ltxv-2b-0.9.8-distilled-fp8.safetensors"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "t5xxl_fp8_e4m3fn_scaled.safetensors", "type": "ltxv", "device": "default"}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG_PEOPLE + NEG_VIDEO, "clip": ["2", 0]}},
        "5": {"class_type": "LoadImage", "inputs": {"image": img}},
        "6": {"class_type": "LTXVImgToVideo", "inputs": {"positive": ["3", 0], "negative": ["4", 0], "vae": ["1", 2], "image": ["5", 0], "width": w, "height": h, "length": length, "batch_size": 1, "strength": 1.0}},
        "7": {"class_type": "LTXVConditioning", "inputs": {"positive": ["6", 0], "negative": ["6", 1], "frame_rate": 24.0}},
        "8": {"class_type": "KSampler", "inputs": {"seed": int(seed), "steps": steps, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1, "model": ["1", 0], "positive": ["7", 0], "negative": ["7", 1], "latent_image": ["6", 2]}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["1", 2]}},
        "10": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["9", 0]}},
    }


def wf_ltx25(prompt: str, img: str, seed: int, prefix: str, w: int = 1024, h: int = 576, length: int = 49, steps: int = 8, neg: str = "", upscaler: bool = True, audio: bool = False, fps: int = 24) -> dict[str, Any]:
    length = 8 * max(1, round((int(length) - 1) / 8)) + 1
    sw, sh = ((w // 2) // 32 * 32, (h // 2) // 32 * 32) if upscaler else (w // 32 * 32, h // 32 * 32)
    graph: dict[str, Any] = {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": LTX25["unet"]}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": LTX25["clip"], "type": "ltxv", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": LTX25["vae"]}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": LTX25["avae"]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "Use the provided start image as the first frame. " + prompt, "clip": ["2", 0]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": LTX_NEG + ((", " + neg) if neg else ""), "clip": ["2", 0]}},
        "7": {"class_type": "LTXVConditioning", "inputs": {"positive": ["5", 0], "negative": ["6", 0], "frame_rate": float(fps)}},
        "8": {"class_type": "LoadImage", "inputs": {"image": img}},
        "9": {"class_type": "LTXVPreprocess", "inputs": {"image": ["8", 0], "img_compression": 18}},
        "10": {"class_type": "EmptyLTXVLatentVideo", "inputs": {"width": sw, "height": sh, "length": length, "batch_size": 1}},
        "11": {"class_type": "LTXVImgToVideoInplace", "inputs": {"vae": ["3", 0], "image": ["9", 0], "latent": ["10", 0], "strength": 0.7, "bypass": False}},
        "12": {"class_type": "LTXVEmptyLatentAudio", "inputs": {"audio_vae": ["4", 0], "frames_number": length, "frame_rate": int(fps), "batch_size": 1}},
        "13": {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": ["11", 0], "audio_latent": ["12", 0]}},
        "14": {"class_type": "LTXVDualCFGGuider", "inputs": {"model": ["1", 0], "positive": ["7", 0], "negative": ["7", 1], "video_cfg": 1.0, "audio_cfg": 1.0}},
        "15": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler_ancestral"}},
        "16": {"class_type": "ManualSigmas", "inputs": {"sigmas": "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"}},
        "17": {"class_type": "RandomNoise", "inputs": {"noise_seed": int(seed)}},
        "18": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["17", 0], "guider": ["14", 0], "sampler": ["15", 0], "sigmas": ["16", 0], "latent_image": ["13", 0]}},
        "19": {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["18", 0]}},
    }
    vid, aud = ["19", 0], ["19", 1]
    if upscaler:
        graph.update({
            "20": {"class_type": "LatentUpscaleModelLoader", "inputs": {"model_name": LTX25["up"]}},
            "21": {"class_type": "LTXVLatentUpsampler", "inputs": {"samples": ["19", 0], "upscale_model": ["20", 0], "vae": ["3", 0]}},
            "22": {"class_type": "LTXVImgToVideoInplace", "inputs": {"vae": ["3", 0], "image": ["9", 0], "latent": ["21", 0], "strength": 1.0, "bypass": False}},
            "23": {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": ["22", 0], "audio_latent": ["19", 1]}},
            "24": {"class_type": "ManualSigmas", "inputs": {"sigmas": "0.85, 0.7250, 0.4219, 0.0"}},
            "25": {"class_type": "RandomNoise", "inputs": {"noise_seed": 42}},
            "26": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["25", 0], "guider": ["14", 0], "sampler": ["15", 0], "sigmas": ["24", 0], "latent_image": ["23", 0]}},
            "27": {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["26", 0]}},
        })
        vid, aud = ["27", 0], ["27", 1]
    graph["30"] = {"class_type": "VAEDecodeTiled", "inputs": {"samples": vid, "vae": ["3", 0], "tile_size": 512, "overlap": 64, "temporal_size": 64, "temporal_overlap": 16}}
    graph["31"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["30", 0]}}
    if audio:
        graph["32"] = {"class_type": "LTXVAudioVAEDecode", "inputs": {"samples": aud, "audio_vae": ["4", 0]}}
        graph["33"] = {"class_type": "SaveAudio", "inputs": {"audio": ["32", 0], "filename_prefix": prefix + "_audio"}}
    return graph


def wf_framepack(prompt: str, img: str, seed: int, prefix: str, seconds: float = 2.0, steps: int = 25) -> dict[str, Any]:
    """ComfyUI-FramePackWrapper graph used with the installed FramePack nodes."""
    return {
        "1": {"class_type": "LoadFramePackModel", "inputs": {"model": "FramePackI2V_HY_fp8_e4m3fn.safetensors"}},
        "2": {"class_type": "LoadImage", "inputs": {"image": img}},
        "3": {"class_type": "FramePackSampler", "inputs": {
            "model": ["1", 0],
            "image": ["2", 0],
            "prompt": prompt,
            "negative_prompt": "",
            "steps": int(steps),
            "seed": int(seed),
            "total_second_length": float(seconds),
            "gpu_memory_preservation": 6.0,
        }},
        "4": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["3", 0]}},
    }


def wf_ace15(tags: str, lyrics: str, seconds: float, seed: int, bpm: int = 110, key: str = "C major", prefix: str = "lumen_music") -> dict[str, Any]:
    return {
        "104": {"class_type": "UNETLoader", "inputs": {"unet_name": "acestep_v1.5_turbo.safetensors", "weight_dtype": "default"}},
        "105": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "qwen_0.6b_ace15.safetensors", "clip_name2": "qwen_1.7b_ace15.safetensors", "type": "ace", "device": "default"}},
        "106": {"class_type": "VAELoader", "inputs": {"vae_name": "ace_1.5_vae.safetensors"}},
        "78": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["104", 0], "shift": 3}},
        "94": {"class_type": "TextEncodeAceStepAudio1.5", "inputs": {
            "clip": ["105", 0], "tags": tags, "lyrics": lyrics, "seed": int(seed), "bpm": int(bpm),
            "duration": float(seconds), "timesignature": "4", "language": "en", "keyscale": key,
            "generate_audio_codes": True, "cfg_scale": 2.0, "temperature": 0.85, "top_p": 0.9, "top_k": 0, "min_p": 0.0,
        }},
        "47": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["94", 0]}},
        "98": {"class_type": "EmptyAceStep1.5LatentAudio", "inputs": {"seconds": float(seconds), "batch_size": 1}},
        "3": {"class_type": "KSampler", "inputs": {"model": ["78", 0], "positive": ["94", 0], "negative": ["47", 0], "latent_image": ["98", 0], "seed": int(seed), "steps": 8, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "18": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["3", 0], "vae": ["106", 0]}},
        "107": {"class_type": "SaveAudio", "inputs": {"audio": ["18", 0], "filename_prefix": prefix}},
    }


def wf_sao(prompt: str, seconds: float, seed: int, prefix: str = "lumen_sfx", steps: int = 50) -> dict[str, Any]:
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "stable-audio-open-1.0.safetensors"}},
        "10": {"class_type": "CLIPLoader", "inputs": {"clip_name": "t5_base.safetensors", "type": "stable_audio", "device": "default"}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["10", 0]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": MUSIC_NEG, "clip": ["10", 0]}},
        "13": {"class_type": "ConditioningStableAudio", "inputs": {"positive": ["6", 0], "negative": ["7", 0], "seconds_start": 0.0, "seconds_total": float(seconds)}},
        "11": {"class_type": "EmptyLatentAudio", "inputs": {"seconds": float(seconds), "batch_size": 1}},
        "3": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "positive": ["13", 0], "negative": ["13", 1], "latent_image": ["11", 0], "seed": int(seed), "steps": steps, "cfg": 5.0, "sampler_name": "dpmpp_3m_sde_gpu", "scheduler": "exponential", "denoise": 1.0}},
        "12": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "20": {"class_type": "SaveAudio", "inputs": {"audio": ["12", 0], "filename_prefix": prefix}},
    }


def fill_workflow(kind: str, model: str, settings: dict[str, Any]) -> dict[str, Any]:
    prompt = str(settings.get("prompt") or settings.get("description") or settings.get("tags") or "")
    negative = str(settings.get("negative") or "")
    seed = _seed(settings)
    width = int(settings.get("width") or (832 if kind == "video" else 1024))
    height = int(settings.get("height") or (480 if kind == "video" else 1024))
    steps = int(settings.get("steps") or (4 if kind == "image" else 20))
    prefix = str(settings.get("prefix") or f"lumen_{kind}")
    key = (model or "").lower()
    image_name = str(settings.get("start_image_name") or settings.get("image_name") or "")

    if kind == "upscale":
        return wf_upscale(image_name or "input.png", prefix)
    if kind in {"music", "sfx"}:
        seconds = float(settings.get("length") or 30)
        if "stable" in key or kind == "sfx":
            return wf_sao(prompt, seconds, seed, prefix=prefix, steps=int(settings.get("steps") or 50))
        lyrics = str(settings.get("lyrics") or ("[Instrumental]" if settings.get("instrumental") else ""))
        return wf_ace15(prompt, lyrics, seconds, seed, bpm=int(settings.get("bpm") or 110), key=str(settings.get("key") or "C major"), prefix=prefix)
    if kind == "video":
        frames = int(settings.get("frames") or 49)
        if "framepack" in key:
            if not image_name:
                raise ValueError("FramePack needs a start image.")
            return wf_framepack(prompt, image_name, seed, prefix, seconds=float(settings.get("length") or 2), steps=steps)
        if "ltx-2.5" in key or "ltx25" in key or key == "ltx-2.5":
            if not image_name:
                raise ValueError("LTX-2.5 needs a start image.")
            return wf_ltx25(prompt, image_name, seed, prefix, w=width, h=height, length=frames, steps=steps, neg=negative, audio=bool(settings.get("audio")))
        if "ltx" in key:
            if not image_name:
                raise ValueError("LTX-Video needs a start image.")
            return wf_ltxv(prompt, image_name, seed, prefix, w=width, h=height, length=frames, steps=steps)
        return wf_wan(prompt, image_name or None, seed, prefix, w=width, h=height, length=frames, steps=steps, neg=negative)

    if "z-image" in key or "zimage" in key:
        return wf_zimage(prompt, width, height, steps or 8, seed, prefix)
    if "juggernaut" in key:
        return wf_sdxl(prompt, width, height, steps or 30, seed, prefix, neg=negative, ckpt=str(settings.get("ckpt") or JUGGERNAUT_CKPT))
    if "pony" in key:
        return wf_sdxl(prompt, width, height, steps or 30, seed, prefix, neg=negative, ckpt=str(settings.get("ckpt") or PONY_CKPT))
    if "flux1" in key or "flux.1" in key or "gguf" in key:
        return wf_flux1_gguf(prompt, width, height, steps or 20, seed, prefix)
    return wf_flux_klein(prompt, width, height, steps or 4, seed, prefix)


def check_against_object_info(workflow: dict[str, Any], object_info: dict[str, Any]) -> list[str]:
    problems = []
    for node_id, node in workflow.items():
        class_type = node.get("class_type")
        if class_type not in object_info:
            problems.append(f"ComfyUI is missing node {class_type} (workflow node {node_id}). Install the matching custom node or model pack.")
    return problems
