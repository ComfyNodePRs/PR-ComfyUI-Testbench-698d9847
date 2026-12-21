"""Portable output filename formatting."""

import math
import ntpath
import re
import string

_DEFAULT_FILENAME = "{lora}__{strength}__p{prompt_index:02d}__s{seed_index:04d}"


_FILENAME_FIELDS = (
    "lora",
    "strength",
    "prompt_index",
    "seed_index",
    "seed",
    "resolution",
    "width",
    "height",
)


def _filename_component(value):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", value).strip().rstrip(". ")
    if not value:
        raise ValueError(
            "LoRA Test Filename: Filename is empty after sanitizing invalid characters."
        )
    if re.fullmatch(
        r"(?i:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]|CONIN\$|CONOUT\$)",
        value.split(".", 1)[0].rstrip(" "),
    ):
        value = "_" + value
    return value


class TestbenchLoraFilename:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "width": ("INT", {"forceInput": True}),
                "height": ("INT", {"forceInput": True}),
                "prompt_index": ("INT", {"forceInput": True}),
                "seed_index": ("INT", {"forceInput": True}),
                "seed": ("INT", {"forceInput": True}),
                "lora": ("STRING", {"forceInput": True}),
                "strength": ("FLOAT", {"forceInput": True}),
                "filename_format": ("STRING", {"default": _DEFAULT_FILENAME, "multiline": False}),
            }
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("filename_prefix",)
    FUNCTION = "format"
    CATEGORY = "Testbench/LoRA"
    DESCRIPTION = "Generate a portable, customizable image filename prefix for a test."

    def format(
        self, lora, strength, prompt_index, seed_index, seed, width, height, filename_format
    ):
        if not math.isfinite(strength) or min(prompt_index, seed_index) < 1:
            raise ValueError(
                "LoRA Test Filename: Strength must be finite and indices must be positive."
            )
        basename = ntpath.basename(lora)
        if basename.lower().endswith(".safetensors"):
            basename = basename[: -len(".safetensors")]
        else:
            basename = ntpath.splitext(basename)[0]
        fields = dict(
            lora=_filename_component(basename),
            strength=float(strength),
            prompt_index=prompt_index,
            seed_index=seed_index,
            seed=seed,
            resolution=f"{width}x{height}",
            width=width,
            height=height,
        )
        template = filename_format.strip() or _DEFAULT_FILENAME
        try:
            parts = []
            for literal, field, spec, conversion in string.Formatter().parse(template):
                parts.append(literal)
                if field is None:
                    continue
                if field not in fields:
                    raise ValueError(
                        f"Unknown field {field!r}. Available fields: {', '.join(_FILENAME_FIELDS)}."
                    )
                if conversion or "{" in spec or "}" in spec:
                    raise ValueError("Conversions and nested format fields are not supported.")
                if any(int(n) > 240 for n in re.findall(r"\d+", spec)):
                    raise ValueError("Format widths and precisions must not exceed 240.")
                parts.append(format(fields[field], spec))
            prefix = _filename_component("".join(parts))
            # SaveImage appends its counter and extension; leave headroom on common filesystems.
            if len(prefix.encode("utf-8")) > 240:
                raise ValueError(
                    "Filename prefix exceeds 240 UTF-8 bytes. Shorten the format or LoRA basename."
                )
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"LoRA Test Filename: {exc}") from None
        return (prefix,)
