"""Shared resolution presets and dimension validation."""

import json
import logging
import re
from pathlib import Path


_USE_GLOBAL = "Use global"


_BUILTIN_PRESETS = (
    ('Tall Full Body', '640 x 1536'),
    ('Full Body', '768 x 1344'),
    ('Portrait', '832 x 1216'),
    ('Short Portrait', '896 x 1152'),
    ('Square', '1024 x 1024'),
    ('Short Landscape', '1152 x 896'),
    ('Landscape', '1216 x 832'),
    ('Wide Landscape', '1344 x 768'),
    ('Ultrawide Landscape', '1536 x 640'),
)


def _parse_dimensions(value):
    match = re.fullmatch(r"\s*(\d+)\s*[xX×]\s*(\d+)\s*", value)
    if not match:
        raise ValueError(f"Invalid resolution: {value!r}")
    return _validate_dimensions(*map(int, match.groups()))


def _validate_dimensions(width, height):
    if any(type(n) is not int or n < 16 or n > 16384 or n % 8 for n in (width, height)):
        raise ValueError(f"Resolution must use multiples of 8 between 16 and 16384: {width}x{height}")
    return width, height


def _read_presets():
    """Resolve ordered presets from local override, KJNodes, or built-ins."""
    package_root = Path(__file__).resolve().parent.parent
    custom_nodes = package_root.parent
    candidates = [package_root / "lora_test_dimensions.json",
                  custom_nodes / "lora_test_dimensions.json"]
    # Support both common installation directory spellings on Linux.
    candidates.extend(custom_nodes / name / "custom_dimensions.json"
                      for name in ("comfyui-kjnodes", "ComfyUI-KJNodes"))
    for path in candidates:
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if not isinstance(data, list) or not data:
                raise ValueError("Expected a nonempty array of label/value entries")
            result = {}
            labels = set()
            for entry in data:
                label, value = entry["label"], entry["value"]
                if not isinstance(label, str) or not label.strip() or label in labels or label == _USE_GLOBAL:
                    raise ValueError(f"Empty, duplicate or reserved label: {label!r}")
                width, height = _parse_dimensions(value)
                labels.add(label)
                result[f"{label} - {value}"] = (width, height)
            return result
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logging.getLogger(__name__).warning("LoRA testing: cannot read %s (%s); trying fallback presets", path, exc)
    return {f"{label} - {value}": _parse_dimensions(value)
            for label, value in _BUILTIN_PRESETS}


class TestbenchResolutionSelector:
    @classmethod
    def INPUT_TYPES(cls):
        presets = _read_presets()
        default = "Portrait - 832 x 1216"
        return {"required": {"dimensions": (list(presets), {"default": default if default in presets else next(iter(presets))})}}

    RETURN_TYPES = ("INT", "INT")
    RETURN_NAMES = ("width", "height")
    FUNCTION = "select"
    CATEGORY = "Testbench/Utilities"
    DESCRIPTION = 'Select an ordered resolution preset to produce width and height.'

    def select(self, dimensions):
        presets = _read_presets()
        if dimensions not in presets:
            raise ValueError(f"LoRA Test Resolution: Unknown preset {dimensions!r}; refresh ComfyUI after editing presets.")
        return presets[dimensions]
