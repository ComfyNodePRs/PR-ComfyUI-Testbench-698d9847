"""Prompt payload encoding, filtering, indexing and decoding."""

import base64
import json

from .resolution import _USE_GLOBAL, _read_presets, _validate_dimensions


class TestbenchPrompt:
    """Package positive text, optional negative text and resolution for a D2 X-axis item."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "prompt": ("STRING", {"default": "", "multiline": True}),
                "resolution": ([_USE_GLOBAL, *_read_presets()], {"default": _USE_GLOBAL}),
            },
            "optional": {
                "negative": (
                    "STRING",
                    {
                        "default": "",
                        "multiline": True,
                        "tooltip": "Optional prompt-specific negative, appended to the global negative. Blank uses global only.",
                    },
                ),
            },
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("item",)
    FUNCTION = "encode"
    CATEGORY = "Testbench/Prompts"
    DESCRIPTION = "Package a positive prompt, optional local negative and resolution override."

    def encode(self, prompt, resolution, negative=""):
        if resolution == _USE_GLOBAL:
            dimensions = None
        else:
            presets = _read_presets()
            if resolution not in presets:
                raise ValueError(
                    f"Unknown resolution {resolution!r}; refresh ComfyUI after editing presets."
                )
            dimensions = presets[resolution]
        # D2 separates X items by newlines. Base64 keeps arbitrary prompt text,
        # including literal newlines, commas, unicode and delimiters, intact.
        payload = json.dumps(
            {"prompt": prompt, "dimensions": dimensions, "negative": negative}, ensure_ascii=False
        )
        item = "LTP1_" + base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii")
        return (item,)


def _combine_negatives(global_negative, local_negative):
    """Append the local negative to the global negative without empty separators."""
    if not isinstance(global_negative, str) or not isinstance(local_negative, str):
        raise ValueError("Global and prompt-specific negatives must be text.")
    # Preserve existing conditioning text exactly if only one field is populated.
    if not global_negative.strip():
        return local_negative if local_negative.strip() else ""
    if not local_negative.strip():
        return global_negative
    # Avoid double commas at the join; leave internal formatting untouched.
    left = global_negative.rstrip(" ,\t\r\n")
    right = local_negative.lstrip(" ,\t\r\n")
    return ", ".join(part for part in (left, right) if part.strip())


class TestbenchPromptDecode:
    """Resolve the selected positive, effective negative and dimensions."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "item": ("STRING", {"forceInput": True}),
                "global_width": ("INT", {"forceInput": True}),
                "global_height": ("INT", {"forceInput": True}),
            },
            "optional": {
                "global_negative": ("STRING", {"default": "", "forceInput": True}),
            },
        }

    RETURN_TYPES = ("STRING", "STRING", "INT", "INT", "INT", "STRING")
    RETURN_NAMES = ("prompt", "negative", "width", "height", "prompt_index", "resolution_text")
    FUNCTION = "decode"
    CATEGORY = "Testbench/Prompts"
    DESCRIPTION = (
        "Resolve the selected prompt, effective negative, dimensions and original slot index."
    )

    def decode(self, item, global_width, global_height, global_negative=""):
        if not item.startswith("LTP1_"):
            raise ValueError("Expected an encoded LoRA Test Prompt item from the D2 X axis.")
        try:
            payload = json.loads(
                base64.b64decode(item[5:], altchars=b"-_", validate=True).decode("utf-8")
            )
            prompt = payload["prompt"]
            negative = _combine_negatives(global_negative, payload.get("negative", ""))
            dimensions = payload["dimensions"]
            prompt_index = payload.get("prompt_index", 1)
            if type(prompt_index) is not int or prompt_index < 1:
                raise ValueError("Prompt index must be a positive integer")
            if not isinstance(prompt, str):
                raise ValueError("Prompt must be text")
            width, height = _validate_dimensions(
                *(dimensions if dimensions is not None else (global_width, global_height))
            )
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"Invalid LoRA Test Prompt item: {exc}") from exc
        return (prompt, negative, width, height, prompt_index, f"{width}x{height}")


class TestbenchPromptIndex:
    """Skip blank prompt payloads while retaining one-based connected slot indices."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"items": ("STRING", {"forceInput": True})}}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("x_items",)
    FUNCTION = "index"
    CATEGORY = "Testbench/Prompts"
    DESCRIPTION = "Skip empty positive prompts without renumbering connected prompt slots."

    def index(self, items):
        result = []
        for i, item in enumerate((x.strip() for x in items.splitlines() if x.strip()), 1):
            try:
                if not item.startswith("LTP1_"):
                    raise ValueError("Expected LoRA Test Prompt output")
                payload = json.loads(
                    base64.b64decode(item[5:], altchars=b"-_", validate=True).decode("utf-8")
                )
                if (
                    not isinstance(payload, dict)
                    or not isinstance(payload.get("prompt"), str)
                    or "dimensions" not in payload
                ):
                    raise ValueError("Invalid prompt payload")
                # Keep encoded blank items until this point so the slot index is
                # stable even when an earlier connected prompt is cleared.
                if not payload["prompt"].strip():
                    continue
                payload["prompt_index"] = i
                result.append(
                    "LTP1_"
                    + base64.urlsafe_b64encode(
                        json.dumps(payload, ensure_ascii=False).encode("utf-8")
                    ).decode("ascii")
                )
            except (ValueError, TypeError, KeyError) as exc:
                raise ValueError(f"LoRA Test Prompt Index: Invalid entry {i}: {exc}") from exc
        if not result:
            raise ValueError(
                "LoRA Test Prompt Index: No non-empty prompts received. Enter text in at least one connected LoRA Test Prompt node before starting the sweep."
            )
        return ("\n".join(result),)
