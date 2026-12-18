"""Minimal ComfyUI helpers for strength-first LoRA sweeps."""
import math
import re
import base64
import json
import logging
import ntpath
import string
from pathlib import Path

class LoraStrengthSweep:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "filenames": ("STRING", {"forceInput": True}),
            "strengths": ("STRING", {"default": "0.6, 0.8, 1.0", "multiline": True}),
        }}
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("y_items",)
    FUNCTION = "expand"
    CATEGORY = "testing/LoRA"

    def expand(self, filenames, strengths):
        files = [f.strip() for f in filenames.splitlines() if f.strip()]
        if not files:
            raise ValueError(
                "LoRA Strength Sweep: No LoRA filenames received. "
                "Check the input directory, filename filter, and filename node connection."
            )
        values = self.parse_strengths(strengths)
        return ("\n".join(f"{f}|{v}" for v in values for f in files),)

    @staticmethod
    def parse_strengths(strengths):
        text = strengths.strip()
        if not text:
            return [1.0]
        tokens = [s for s in re.split(r"[,\s]+", text) if s]
        if not tokens:
            raise ValueError(
                "LoRA Strength Sweep: No numbers in the strengths field. "
                "Enter numbers such as 0.6, 0.8, 1.0, or clear the field to use 1.0."
            )
        values = []
        for index, token in enumerate(tokens, 1):
            # Bound the displayed token length to keep errors readable.
            shown = repr(token if len(token) <= 80 else token[:77] + "...")
            try:
                value = float(token)
            except ValueError:
                hint = ("Use decimals instead of percentages (e.g. 0.8 instead of 80%). "
                        if "%" in token else "")
                raise ValueError(
                    f"LoRA Strength Sweep: Invalid strength entry {index}: {shown}. "
                    f"{hint}Enter numbers separated by commas, spaces, or newlines "
                    "(e.g. 0.6, 0.8, 1.0). Range expressions and natural-language "
                    "instructions are not supported. Leave blank to use 1.0."
                ) from None
            if not math.isfinite(value):
                raise ValueError(
                    f"LoRA Strength Sweep: Strength entry {index} ({shown}) is not finite. "
                    "Use a finite number; NaN and infinity are not supported."
                )
            values.append(value)
        return values

class LoraStrengthDecode:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"item": ("STRING", {"forceInput": True})}}
    RETURN_TYPES = ("STRING", "FLOAT", "STRING")
    RETURN_NAMES = ("filename", "strength", "strength_text")
    FUNCTION = "decode"
    CATEGORY = "testing/LoRA"

    def decode(self, item):
        filename, strength = item.rsplit("|", 1)
        value = float(strength)
        return (filename, value, str(value))


# Resolution helpers. Keep the KJNodes configuration optional for these nodes.
# Both resolution selectors use the same ordered preset reader.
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
    custom_nodes = Path(__file__).resolve().parent
    candidates = [custom_nodes / "lora_test_dimensions.json"]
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


class LoraTestPrompt:
    """Package positive text, optional negative text and resolution for a D2 X-axis item."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "prompt": ("STRING", {"default": "", "multiline": True}),
            "resolution": ([_USE_GLOBAL, *_read_presets()], {"default": _USE_GLOBAL}),
        }, "optional": {
            "negative": ("STRING", {"default": "", "multiline": True,
                                    "tooltip": "Optional prompt-specific negative, appended to the global negative. Blank uses global only."}),
        }}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("item",)
    FUNCTION = "encode"
    CATEGORY = "testing/LoRA"

    def encode(self, prompt, resolution, negative=""):
        if resolution == _USE_GLOBAL:
            dimensions = None
        else:
            presets = _read_presets()
            if resolution not in presets:
                raise ValueError(f"Unknown resolution {resolution!r}; refresh ComfyUI after editing presets.")
            dimensions = presets[resolution]
        # D2 separates X items by newlines. Base64 keeps arbitrary prompt text,
        # including literal newlines, commas, unicode and delimiters, intact.
        payload = json.dumps({"prompt": prompt, "dimensions": dimensions, "negative": negative}, ensure_ascii=False)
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


class LoraTestPromptDecode:
    """Resolve the selected positive, effective negative and dimensions."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "item": ("STRING", {"forceInput": True}),
            "global_width": ("INT", {"forceInput": True}),
            "global_height": ("INT", {"forceInput": True}),
        }, "optional": {
            "global_negative": ("STRING", {"default": "", "forceInput": True}),
        }}

    RETURN_TYPES = ("STRING", "INT", "INT", "STRING", "INT", "STRING")
    RETURN_NAMES = ("prompt", "width", "height", "resolution_text", "prompt_index", "negative")
    FUNCTION = "decode"
    CATEGORY = "testing/LoRA"

    def decode(self, item, global_width, global_height, global_negative=""):
        if not item.startswith("LTP1_"):
            raise ValueError("Expected an encoded LoRA Test Prompt item from the D2 X axis.")
        try:
            payload = json.loads(base64.b64decode(item[5:], altchars=b"-_", validate=True).decode("utf-8"))
            prompt = payload["prompt"]
            negative = _combine_negatives(global_negative, payload.get("negative", ""))
            dimensions = payload["dimensions"]
            prompt_index = payload.get("prompt_index", 1)
            if type(prompt_index) is not int or prompt_index < 1:
                raise ValueError("Prompt index must be a positive integer")
            if not isinstance(prompt, str):
                raise ValueError("Prompt must be text")
            width, height = _validate_dimensions(*(dimensions if dimensions is not None else (global_width, global_height)))
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"Invalid LoRA Test Prompt item: {exc}") from exc
        return (prompt, width, height, f"{width}x{height}", prompt_index, negative)



class LoraTestResolution:
    @classmethod
    def INPUT_TYPES(cls):
        presets = _read_presets()
        default = "Portrait - 832 x 1216"
        return {"required": {"dimensions": (list(presets), {"default": default if default in presets else next(iter(presets))})}}

    RETURN_TYPES = ("INT", "INT")
    RETURN_NAMES = ("width", "height")
    FUNCTION = "select"
    CATEGORY = "testing/LoRA"

    def select(self, dimensions):
        presets = _read_presets()
        if dimensions not in presets:
            raise ValueError(f"LoRA Test Resolution: Unknown preset {dimensions!r}; refresh ComfyUI after editing presets.")
        return presets[dimensions]


class LoraTestPromptIndex:
    """Skip blank prompt payloads while retaining one-based connected slot indices."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"items": ("STRING", {"forceInput": True})}}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("x_items",)
    FUNCTION = "index"
    CATEGORY = "testing/LoRA"

    def index(self, items):
        result = []
        for i, item in enumerate((x.strip() for x in items.splitlines() if x.strip()), 1):
            try:
                if not item.startswith("LTP1_"):
                    raise ValueError("Expected LoRA Test Prompt output")
                payload = json.loads(base64.b64decode(item[5:], altchars=b"-_", validate=True).decode("utf-8"))
                if not isinstance(payload, dict) or not isinstance(payload.get("prompt"), str) or "dimensions" not in payload:
                    raise ValueError("Invalid prompt payload")
                # Keep encoded blank items until this point so the slot index is
                # stable even when an earlier connected prompt is cleared.
                if not payload["prompt"].strip():
                    continue
                payload["prompt_index"] = i
                result.append("LTP1_" + base64.urlsafe_b64encode(json.dumps(payload, ensure_ascii=False).encode("utf-8")).decode("ascii"))
            except (ValueError, TypeError, KeyError) as exc:
                raise ValueError(f"LoRA Test Prompt Index: Invalid entry {i}: {exc}") from exc
        if not result:
            raise ValueError("LoRA Test Prompt Index: No non-empty prompts received. Enter text in at least one connected LoRA Test Prompt node before starting the sweep.")
        return ("\n".join(result),)


class LoraTestSeedIndex:
    """Keep actual seeds and their one-based list positions aligned."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"seeds": ("INT", {"forceInput": True})}}

    INPUT_IS_LIST = True
    OUTPUT_IS_LIST = (True, True)
    RETURN_TYPES = ("INT", "INT")
    RETURN_NAMES = ("seed", "seed_index")
    FUNCTION = "index"
    CATEGORY = "testing/LoRA"

    def index(self, seeds):
        if not seeds or any(type(s) is not int or not 0 <= s <= 2**64 - 1 for s in seeds):
            raise ValueError("LoRA Test Seed Index: Expected a nonempty list of integer seeds between 0 and 2^64-1.")
        return (list(seeds), list(range(1, len(seeds) + 1)))


_DEFAULT_FILENAME = "{lora}__{strength}__p{prompt_index:02d}__s{seed_index:04d}"
_FILENAME_FIELDS = ("lora", "strength", "prompt_index", "seed_index", "seed", "resolution", "width", "height")


def _filename_component(value):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", value).strip().rstrip(". ")
    if not value:
        raise ValueError("LoRA Test Filename: Filename is empty after sanitizing invalid characters.")
    if re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]|CONIN\$|CONOUT\$)", value.split(".", 1)[0].rstrip(" ")):
        value = "_" + value
    return value


class LoraTestFilename:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "lora": ("STRING", {"forceInput": True}),
            "strength": ("FLOAT", {"forceInput": True}),
            "prompt_index": ("INT", {"forceInput": True}),
            "seed_index": ("INT", {"forceInput": True}),
            "seed": ("INT", {"forceInput": True}),
            "width": ("INT", {"forceInput": True}),
            "height": ("INT", {"forceInput": True}),
            "filename_format": ("STRING", {"default": _DEFAULT_FILENAME, "multiline": False}),
        }}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("filename_prefix",)
    FUNCTION = "format"
    CATEGORY = "testing/LoRA"

    def format(self, lora, strength, prompt_index, seed_index, seed, width, height, filename_format):
        if not math.isfinite(strength) or min(prompt_index, seed_index) < 1:
            raise ValueError("LoRA Test Filename: Strength must be finite and indices must be positive.")
        basename = ntpath.basename(lora)
        if basename.lower().endswith(".safetensors"):
            basename = basename[:-len(".safetensors")]
        else:
            basename = ntpath.splitext(basename)[0]
        fields = dict(lora=_filename_component(basename), strength=float(strength), prompt_index=prompt_index,
                      seed_index=seed_index, seed=seed, resolution=f"{width}x{height}", width=width, height=height)
        template = filename_format.strip() or _DEFAULT_FILENAME
        try:
            parts = []
            for literal, field, spec, conversion in string.Formatter().parse(template):
                parts.append(literal)
                if field is None:
                    continue
                if field not in fields:
                    raise ValueError(f"Unknown field {field!r}. Available fields: {', '.join(_FILENAME_FIELDS)}.")
                if conversion or "{" in spec or "}" in spec:
                    raise ValueError("Conversions and nested format fields are not supported.")
                if any(int(n) > 240 for n in re.findall(r"\d+", spec)):
                    raise ValueError("Format widths and precisions must not exceed 240.")
                parts.append(format(fields[field], spec))
            prefix = _filename_component("".join(parts))
            # SaveImage appends its counter and extension; leave headroom on common filesystems.
            if len(prefix.encode("utf-8")) > 240:
                raise ValueError("Filename prefix exceeds 240 UTF-8 bytes. Shorten the format or LoRA basename.")
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"LoRA Test Filename: {exc}") from None
        return (prefix,)


class LoraTestVAE:
    """Checkpoint VAE by default; delegate external loading to ComfyUI's native loader."""
    USE_CHECKPOINT = "Use checkpoint VAE"

    @classmethod
    def INPUT_TYPES(cls):
        from nodes import VAELoader
        names = VAELoader.INPUT_TYPES()["required"]["vae_name"][0]
        return {"required": {"checkpoint_vae": ("VAE", {"forceInput": True}),
                             "vae_name": ([cls.USE_CHECKPOINT, *names], {"default": cls.USE_CHECKPOINT})}}

    RETURN_TYPES = ("VAE",)
    RETURN_NAMES = ("vae",)
    FUNCTION = "select"
    CATEGORY = "testing/LoRA"

    def select(self, checkpoint_vae, vae_name):
        if vae_name == self.USE_CHECKPOINT:
            if checkpoint_vae is None:
                raise ValueError("LoRA Test VAE: Checkpoint has no VAE; select an external VAE.")
            return (checkpoint_vae,)
        from nodes import VAELoader
        return VAELoader().load_vae(vae_name)


class LoraTestSamplerChoices:
    """Pass through ComfyUI's native sampler/scheduler dropdowns."""
    @classmethod
    def INPUT_TYPES(cls):
        from comfy.samplers import KSampler
        return {"required": {"sampler_name": (KSampler.SAMPLERS, {"default": "euler_ancestral"}),
                             "scheduler": (KSampler.SCHEDULERS, {"default": "normal"})}}

    RETURN_TYPES = ("COMBO", "COMBO")
    RETURN_NAMES = ("sampler_name", "scheduler")
    FUNCTION = "select"
    CATEGORY = "testing/LoRA"

    def select(self, sampler_name, scheduler):
        return (sampler_name, scheduler)


NODE_CLASS_MAPPINGS = {
    "LoraStrengthSweep": LoraStrengthSweep,
    "LoraStrengthDecode": LoraStrengthDecode,
    "LoraTestPrompt": LoraTestPrompt,
    "LoraTestPromptDecode": LoraTestPromptDecode,
    "LoraTestResolution": LoraTestResolution,
    "LoraTestPromptIndex": LoraTestPromptIndex,
    "LoraTestSeedIndex": LoraTestSeedIndex,
    "LoraTestFilename": LoraTestFilename,
    "LoraTestVAE": LoraTestVAE,
    "LoraTestSamplerChoices": LoraTestSamplerChoices,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "LoraStrengthSweep": "LoRA Strength Sweep",
    "LoraStrengthDecode": "LoRA Strength Decode",
    "LoraTestPrompt": "LoRA Test Prompt",
    "LoraTestPromptDecode": "LoRA Test Prompt Decode",
    "LoraTestResolution": "LoRA Test Resolution",
    "LoraTestPromptIndex": "LoRA Test Prompt Index",
    "LoraTestSeedIndex": "LoRA Test Seed Index",
    "LoraTestFilename": "LoRA Test Filename",
    "LoraTestVAE": "LoRA Test VAE",
    "LoraTestSamplerChoices": "LoRA Test Sampler Choices",
}
