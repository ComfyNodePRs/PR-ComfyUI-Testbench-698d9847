"""Strength-first LoRA matrix preparation and decoding."""

import math
import re


class TestbenchLoraStrengthSweep:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "filenames": ("STRING", {"forceInput": True}),
                "strengths": (
                    "STRING",
                    {
                        "forceInput": True,
                        "tooltip": "Connect numeric strengths separated by commas, spaces or newlines. Blank uses 1.0.",
                    },
                ),
            }
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("y_items",)
    FUNCTION = "expand"
    CATEGORY = "Testbench/LoRA"
    DESCRIPTION = "Expand filenames and numeric strengths in strength-first order."

    def expand(self, filenames, strengths):
        files = [f.strip() for f in filenames.splitlines() if f.strip()]
        if not files:
            raise ValueError(
                "LoRA Strength Sweep: No LoRA filenames received. "
                "In the Testbench workflow, check Global Test Settings > LoRA directory. "
                "Ensure the directory exists, contains matching LoRA files (normally .safetensors), "
                "and the LoRA File Discovery output is connected to the sweep. "
                "If using this node independently, check the filename source and its filter."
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
                hint = (
                    "Use decimals instead of percentages (e.g. 0.8 instead of 80%). "
                    if "%" in token
                    else ""
                )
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


class TestbenchLoraStrengthDecode:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"item": ("STRING", {"forceInput": True})}}

    RETURN_TYPES = ("STRING", "FLOAT", "STRING")
    RETURN_NAMES = ("filename", "strength", "strength_text")
    FUNCTION = "decode"
    CATEGORY = "Testbench/LoRA"
    DESCRIPTION = "Split a sweep item into its LoRA filename and numeric strength."

    def decode(self, item):
        try:
            filename, strength = item.rsplit("|", 1)
            value = float(strength)
            if not filename.strip() or not math.isfinite(value):
                raise ValueError("Expected a filename and finite strength")
        except (AttributeError, ValueError) as exc:
            raise ValueError(
                "LoRA Strength Decode: Expected a filename|strength item from LoRA Strength Sweep."
            ) from exc
        return (filename, value, str(value))
