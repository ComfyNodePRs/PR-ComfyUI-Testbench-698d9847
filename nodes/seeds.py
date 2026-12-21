"""Seed list indexing."""


class TestbenchSeedIndex:
    """Keep actual seeds and their one-based list positions aligned."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"seeds": ("INT", {"forceInput": True})}}

    INPUT_IS_LIST = True
    OUTPUT_IS_LIST = (True, True)
    RETURN_TYPES = ("INT", "INT")
    RETURN_NAMES = ("seed", "seed_index")
    FUNCTION = "index"
    CATEGORY = "Testbench/Utilities"
    DESCRIPTION = "Pair seeds with their one-based positions in the seed list."

    def index(self, seeds):
        if not seeds or any(type(s) is not int or not 0 <= s <= 2**64 - 1 for s in seeds):
            raise ValueError(
                "LoRA Test Seed Index: Expected a nonempty list of integer seeds between 0 and 2^64-1."
            )
        return (list(seeds), list(range(1, len(seeds) + 1)))
