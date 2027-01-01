"""Map ComfyUI websocket events onto job progress stages."""

from __future__ import annotations

from typing import Any

FINISH_NODES = {
    "VAEDecode",
    "VAEDecodeTiled",
    "VAEDecodeAudio",
    "SaveImage",
    "SaveAudio",
    "SaveVideo",
    "SaveWEBM",
    "VHS_VideoCombine",
}


def map_comfy_event(event: dict[str, Any], workflow: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Return progress, stage and message for a ComfyUI websocket payload."""
    if not isinstance(event, dict):
        return None
    kind = str(event.get("type") or "")
    data = event.get("data") if isinstance(event.get("data"), dict) else event
    if kind == "progress" or ("value" in data and "max" in data and kind in {"", "progress"}):
        value = float(data.get("value") or 0)
        maximum = float(data.get("max") or 0)
        if maximum <= 0:
            return None
        ratio = max(0.0, min(1.0, value / maximum))
        finishing = value >= maximum
        return {
            "progress": 0.92 if finishing else 0.08 + 0.82 * ratio,
            "stage": "finishing" if finishing else "sampling",
            "message": "Finishing: decode and save" if finishing else f"Sampling {int(value)}/{int(maximum)}",
            "finishing": finishing,
        }
    if kind == "executing":
        node = data.get("node")
        if node in {None, ""}:
            return {
                "progress": 0.96,
                "stage": "finishing",
                "message": "Finishing: decode and save",
                "finishing": True,
            }
        class_type = ""
        if workflow and str(node) in workflow:
            class_type = str((workflow.get(str(node)) or {}).get("class_type") or "")
        if class_type in FINISH_NODES or class_type.startswith("Save") or "Decode" in class_type:
            return {
                "progress": 0.94,
                "stage": "finishing",
                "message": f"Finishing: {class_type or 'decode and save'}",
                "finishing": True,
            }
        return {
            "progress": None,
            "stage": "running",
            "message": f"Running {class_type or node}",
            "finishing": False,
        }
    return None
