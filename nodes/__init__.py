"""Register Testbench nodes with stable serialized IDs."""

from .output import TestbenchLoraFilename
from .prompts import TestbenchPrompt, TestbenchPromptDecode, TestbenchPromptIndex
from .resolution import TestbenchResolutionSelector
from .seeds import TestbenchSeedIndex
from .settings import TestbenchSamplerSelector, TestbenchVAESelector
from .sweep import TestbenchLoraStrengthDecode, TestbenchLoraStrengthSweep

NODE_CLASS_MAPPINGS = {
    "TestbenchLoraStrengthSweep": TestbenchLoraStrengthSweep,
    "TestbenchLoraStrengthDecode": TestbenchLoraStrengthDecode,
    "TestbenchPrompt": TestbenchPrompt,
    "TestbenchPromptDecode": TestbenchPromptDecode,
    "TestbenchPromptIndex": TestbenchPromptIndex,
    "TestbenchSeedIndex": TestbenchSeedIndex,
    "TestbenchLoraFilename": TestbenchLoraFilename,
    "TestbenchResolutionSelector": TestbenchResolutionSelector,
    "TestbenchVAESelector": TestbenchVAESelector,
    "TestbenchSamplerSelector": TestbenchSamplerSelector,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "TestbenchLoraStrengthSweep": "LoRA Strength Sweep",
    "TestbenchLoraStrengthDecode": "LoRA Strength Decode",
    "TestbenchPrompt": "Test Prompt",
    "TestbenchPromptDecode": "Prompt Decode",
    "TestbenchPromptIndex": "Prompt Index",
    "TestbenchSeedIndex": "Seed Index",
    "TestbenchLoraFilename": "LoRA Test Filename",
    "TestbenchResolutionSelector": "Resolution Selector",
    "TestbenchVAESelector": "VAE Selector",
    "TestbenchSamplerSelector": "Sampler & Scheduler Selector",
}
