"""ComfyUI-native VAE, sampler and scheduler selection."""


class TestbenchVAESelector:
    """Checkpoint VAE by default; delegate external loading to ComfyUI's native loader."""

    USE_CHECKPOINT = "Use checkpoint VAE"

    @classmethod
    def INPUT_TYPES(cls):
        from nodes import VAELoader

        names = VAELoader.INPUT_TYPES()["required"]["vae_name"][0]
        return {
            "required": {
                "checkpoint_vae": ("VAE", {"forceInput": True}),
                "vae_name": ([cls.USE_CHECKPOINT, *names], {"default": cls.USE_CHECKPOINT}),
            }
        }

    RETURN_TYPES = ("VAE",)
    RETURN_NAMES = ("vae",)
    FUNCTION = "select"
    CATEGORY = "Testbench/Utilities"
    DESCRIPTION = "Use the checkpoint VAE or select an external VAE."

    def select(self, checkpoint_vae, vae_name):
        if vae_name == self.USE_CHECKPOINT:
            if checkpoint_vae is None:
                raise ValueError("LoRA Test VAE: Checkpoint has no VAE; select an external VAE.")
            return (checkpoint_vae,)
        from nodes import VAELoader

        return VAELoader().load_vae(vae_name)


class TestbenchSamplerSelector:
    """Pass through ComfyUI's native sampler/scheduler dropdowns."""

    @classmethod
    def INPUT_TYPES(cls):
        from comfy.samplers import KSampler

        return {
            "required": {
                "sampler_name": (KSampler.SAMPLERS, {"default": "euler_ancestral"}),
                "scheduler": (KSampler.SCHEDULERS, {"default": "normal"}),
            }
        }

    RETURN_TYPES = ("COMBO", "COMBO")
    RETURN_NAMES = ("sampler_name", "scheduler")
    FUNCTION = "select"
    CATEGORY = "Testbench/Utilities"
    DESCRIPTION = "Select a native ComfyUI sampler and scheduler."

    def select(self, sampler_name, scheduler):
        return (sampler_name, scheduler)
