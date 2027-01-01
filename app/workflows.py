"""Minimal ComfyUI API-format workflow templates."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def _node(class_type: str, inputs: dict[str, Any]) -> dict[str, Any]:
    return {"class_type": class_type, "inputs": inputs}


TEMPLATES: dict[str, dict[str, Any]] = {
    "image.flux2-klein": {
        "1": _node("CheckpointLoaderSimple", {"ckpt_name": "flux2-klein.safetensors"}),
        "2": _node("CLIPTextEncode", {"text": "", "clip": ["1", 1]}),
        "3": _node("CLIPTextEncode", {"text": "", "clip": ["1", 1]}),
        "4": _node("EmptyLatentImage", {"width": 1024, "height": 1024, "batch_size": 1}),
        "5": _node(
            "KSampler",
            {
                "seed": 0,
                "steps": 4,
                "cfg": 1.0,
                "sampler_name": "euler",
                "scheduler": "simple",
                "denoise": 1.0,
                "model": ["1", 0],
                "positive": ["2", 0],
                "negative": ["3", 0],
                "latent_image": ["4", 0],
            },
        ),
        "6": _node("VAEDecode", {"samples": ["5", 0], "vae": ["1", 2]}),
        "7": _node("SaveImage", {"filename_prefix": "lumen", "images": ["6", 0]}),
    },
    "upscale.realesrgan": {
        "1": _node("UpscaleModelLoader", {"model_name": "RealESRGAN_x4plus.pth"}),
        "2": _node("LoadImage", {"image": "input.png"}),
        "3": _node("ImageUpscaleWithModel", {"upscale_model": ["1", 0], "image": ["2", 0]}),
        "4": _node("SaveImage", {"filename_prefix": "lumen_up", "images": ["3", 0]}),
    },
    "video.wan22": {
        "1": _node("UNETLoader", {"unet_name": "wan2.2_ti2v_5B_fp16.safetensors", "weight_dtype": "default"}),
        "2": _node("CLIPTextEncode", {"text": "", "clip": ["1", 0]}),
        "3": _node("EmptyHunyuanLatentVideo", {"width": 832, "height": 480, "length": 49, "batch_size": 1}),
        "4": _node("KSampler", {"seed": 0, "steps": 20, "cfg": 5.0, "model": ["1", 0], "positive": ["2", 0]}),
        "5": _node("SaveAnimatedWEBP", {"filename_prefix": "lumen_wan", "images": ["4", 0]}),
    },
    "music.ace-step": {
        "1": _node("ACEStepGen", {"lyrics": "", "tags": "", "duration": 60, "seed": 0}),
        "2": _node("SaveAudio", {"filename_prefix": "lumen_ace", "audio": ["1", 0]}),
    },
}


REQUIRED_INPUTS = {
    "KSampler": ["seed", "steps", "model"],
    "SaveImage": ["images"],
    "CLIPTextEncode": ["text"],
    "EmptyLatentImage": ["width", "height"],
}


def template_for(kind: str, model: str) -> dict[str, Any]:
    key_model = (model or "").lower()
    if kind == "upscale":
        return deepcopy(TEMPLATES["upscale.realesrgan"])
    if kind == "video":
        return deepcopy(TEMPLATES["video.wan22"])
    if kind in {"music", "sfx"}:
        return deepcopy(TEMPLATES["music.ace-step"])
    if "wan" in key_model:
        return deepcopy(TEMPLATES["video.wan22"])
    return deepcopy(TEMPLATES["image.flux2-klein"])


def fill_workflow(kind: str, model: str, settings: dict[str, Any]) -> dict[str, Any]:
    workflow = template_for(kind, model)
    prompt = str(settings.get("prompt") or settings.get("description") or "")
    negative = str(settings.get("negative") or "")
    for node in workflow.values():
        inputs = node.get("inputs") or {}
        if node.get("class_type") == "CLIPTextEncode":
            if inputs.get("text") == "" and prompt and "neg" not in str(inputs).lower():
                inputs["text"] = prompt
        if "width" in inputs and settings.get("width"):
            inputs["width"] = int(settings["width"])
        if "height" in inputs and settings.get("height"):
            inputs["height"] = int(settings["height"])
        if "steps" in inputs and settings.get("steps"):
            inputs["steps"] = int(settings["steps"])
        if "seed" in inputs:
            seed = int(settings.get("seed") or 0)
            inputs["seed"] = seed if seed >= 0 else 0
        if "cfg" in inputs and settings.get("guidance") is not None:
            inputs["cfg"] = float(settings["guidance"])
        if node.get("class_type") == "CLIPTextEncode" and negative and inputs.get("text") == "":
            inputs["text"] = negative
    return workflow


def check_against_object_info(workflow: dict[str, Any], object_info: dict[str, Any]) -> list[str]:
    problems = []
    for node_id, node in workflow.items():
        class_type = node.get("class_type")
        if class_type not in object_info:
            problems.append(f"node {node_id}: missing class {class_type}")
            continue
        required = REQUIRED_INPUTS.get(class_type, [])
        inputs = node.get("inputs") or {}
        for name in required:
            if name not in inputs:
                problems.append(f"node {node_id}: missing input {name}")
    return problems
