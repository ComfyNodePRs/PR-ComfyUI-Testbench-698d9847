"""Backend and workflow regression tests with no running ComfyUI required."""
import importlib.util
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
# Load via a synthetic package, exactly as a custom node package. Do not import
# the top-level ComfyUI "nodes" module until a native-dependent method is used.
spec = importlib.util.spec_from_file_location(
    "_testbench_under_test", ROOT / "__init__.py",
    submodule_search_locations=[str(ROOT)],
)
package = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = package
spec.loader.exec_module(package)
N = package.NODE_CLASS_MAPPINGS

from _testbench_under_test.nodes import resolution

migration_spec = importlib.util.spec_from_file_location(
    "_testbench_migration", ROOT / "scripts" / "migrate_workflow.py"
)
migration = importlib.util.module_from_spec(migration_spec)
migration_spec.loader.exec_module(migration)


# Keep user-specific preset files or other installed node packs from affecting
# deterministic tests. Tests for custom presets set their own temporary paths.
def setUpModule():
    global _isolated_presets, _preset_patch
    _isolated_presets = tempfile.TemporaryDirectory()
    base = Path(_isolated_presets.name) / "custom_nodes" / "Testbench"
    _preset_patch = patch.object(resolution, "__file__", str(base / "nodes" / "resolution.py"))
    _preset_patch.start()


def tearDownModule():
    _preset_patch.stop()
    _isolated_presets.cleanup()


def node(name):
    return N["Testbench" + name]()


class RegistryTests(unittest.TestCase):
    def test_registry(self):
        self.assertEqual(len(N), 10)
        self.assertEqual(set(N), set(package.NODE_DISPLAY_NAME_MAPPINGS))
        self.assertTrue(all(key.startswith("Testbench") for key in N))
        self.assertTrue(all(cls.CATEGORY.startswith("Testbench/") for cls in N.values()))
        self.assertTrue(all(cls.DESCRIPTION for cls in N.values()))
        self.assertFalse(set(N) & set(migration.NODE_IDS))
        self.assertEqual(set(migration.NODE_IDS.values()), set(N))

    def test_intermediate_inputs_are_socket_only(self):
        for name in ("LoraStrengthSweep", "LoraStrengthDecode", "PromptIndex", "PromptDecode", "SeedIndex"):
            schema = node(name).INPUT_TYPES()
            for fields in schema.values():
                for name, (_, properties) in fields.items():
                    self.assertTrue(properties.get("forceInput"), name)


class SweepTests(unittest.TestCase):
    def test_strength_first(self):
        result, = node("LoraStrengthSweep").expand("E10.safetensors\nE20.safetensors\nE30.safetensors", ".6, .8\n1")
        self.assertEqual(result.splitlines(), [
            f"E{epoch}.safetensors|{strength}" for strength in (0.6, 0.8, 1.0)
            for epoch in (10, 20, 30)
        ])

    def test_empty_strength(self):
        self.assertEqual(node("LoraStrengthSweep").expand("a.safetensors", " \t\n"), ("a.safetensors|1.0",))

    def test_valid_unusual_strengths(self):
        self.assertEqual(node("LoraStrengthSweep").parse_strengths("-0.5 0 1.5"), [-0.5, 0, 1.5])

    def test_bad_strengths(self):
        for value in (",", "80%", "NaN", "inf", "0.4 to 0.8 every .001", ".4-.8"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "LoRA Strength Sweep"):
                node("LoraStrengthSweep").parse_strengths(value)

    def test_no_loras(self):
        with self.assertRaisesRegex(ValueError, "No LoRA filenames"):
            node("LoraStrengthSweep").expand(" \n", "1")

    def test_decode(self):
        self.assertEqual(node("LoraStrengthDecode").decode("a|b.safetensors|0.8"), ("a|b.safetensors", 0.8, "0.8"))
        for item in ("a.safetensors", "a|NaN", "|1"):
            with self.subTest(item=item), self.assertRaisesRegex(ValueError, "LoRA Strength Decode"):
                node("LoraStrengthDecode").decode(item)


class PromptTests(unittest.TestCase):
    def test_slot_six_and_negatives_and_resolution(self):
        encode = node("Prompt").encode
        positive = "portrait, café\nline two | test"
        items = [encode(" \n", "Use global", "ignored")[0] for _ in range(5)] + [
            encode(positive, "Square - 1024 x 1024", "bad hands")[0]]
        chosen, = node("PromptIndex").index("\n".join(items))
        self.assertNotIn("\n", chosen)
        self.assertEqual(node("PromptDecode").decode(chosen, 832, 1216, "bad anatomy, "),
                         (positive, 1024, 1024, "1024x1024", 6, "bad anatomy, bad hands"))

    def test_global_resolution_and_negative(self):
        item, = node("Prompt").encode("hello", "Use global")
        chosen, = node("PromptIndex").index(item)
        self.assertEqual(node("PromptDecode").decode(chosen, 640, 1536, "global\nnegative"),
                         ("hello", 640, 1536, "640x1536", 1, "global\nnegative"))

    def test_local_only(self):
        item, = node("Prompt").encode("hello", "Use global", "local")
        self.assertEqual(node("PromptDecode").decode(item, 640, 1536)[-1], "local")

    def test_empty_and_corrupt(self):
        blank, = node("Prompt").encode("", "Use global", "negative")
        with self.assertRaisesRegex(ValueError, "No non-empty prompts"):
            node("PromptIndex").index(blank)
        for corrupted in ("not encoded", "LTP1_!!!"):
            with self.assertRaises(ValueError):
                node("PromptIndex").index(corrupted)
            with self.assertRaises(ValueError):
                node("PromptDecode").decode(corrupted, 640, 1536)


class ResolutionTests(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(len(resolution._BUILTIN_PRESETS), 9)
        self.assertEqual(node("ResolutionSelector").select("Tall Full Body - 640 x 1536"), (640, 1536))
        self.assertEqual(node("ResolutionSelector").select("Ultrawide Landscape - 1536 x 640"), (1536, 640))

    def test_package_override_and_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "custom_nodes" / "Testbench"
            root.mkdir(parents=True)
            config = root / "lora_test_dimensions.json"
            config.write_text('[{"label":"Custom","value":"800 x 1200"}]')
            with patch.object(resolution, "__file__", str(root / "nodes" / "resolution.py")):
                self.assertEqual(resolution._read_presets(), {"Custom - 800 x 1200": (800, 1200)})
                config.write_text('[{"label":"Bad","value":"799 x 1200"}]')
                with self.assertLogs(resolution.__name__, level="WARNING"):
                    self.assertEqual(len(resolution._read_presets()), 9)
                legacy = root.parent / "comfyui-kjnodes"
                legacy.mkdir()
                (legacy / "custom_dimensions.json").write_text('[{"label":"Legacy","value":"512 x 512"}]')
                config.unlink()
                self.assertEqual(resolution._read_presets(), {"Legacy - 512 x 512": (512, 512)})


class SeedAndFilenameTests(unittest.TestCase):
    def test_indices_and_bounds(self):
        self.assertEqual(node("SeedIndex").index([42, 43, 44, 45]), ([42, 43, 44, 45], [1, 2, 3, 4]))
        for seeds in ([], [-1], [2**64], [True]):
            with self.assertRaises(ValueError):
                node("SeedIndex").index(seeds)

    def test_default_name(self):
        result, = node("LoraFilename").format(r"C:\LoRAs\model-e20.safetensors", .8, 6, 3, 123, 640, 1536, "")
        self.assertEqual(result, "model-e20__0.8__p06__s0003")

    def test_custom_name(self):
        result, = node("LoraFilename").format("CON.safetensors", 1, 1, 1, 99, 832, 1216, "{lora}__{seed}__{resolution}")
        self.assertEqual(result, "_CON__99__832x1216")

    def test_invalid_formats(self):
        for fmt in ("{unknown}", "{seed!r}", "{seed:999d}", "{seed:{width}}", "x" * 241):
            with self.subTest(fmt=fmt), self.assertRaises(ValueError):
                node("LoraFilename").format("a.safetensors", .8, 1, 1, 99, 832, 1216, fmt)

    def test_combination_count(self):
        # Three LoRAs, three strengths, two active slots, four seeds.
        y, = node("LoraStrengthSweep").expand("a.safetensors\nb.safetensors\nc.safetensors", ".6,.8,1")
        encode = node("Prompt").encode
        x, = node("PromptIndex").index("\n".join(encode(p, "Use global")[0] for p in ("first", "", "third")))
        seeds, indices = node("SeedIndex").index([100, 101, 102, 103])
        filenames = []
        for y_item in y.splitlines():
            lora, strength, _ = node("LoraStrengthDecode").decode(y_item)
            for x_item in x.splitlines():
                _, w, h, _, p, _ = node("PromptDecode").decode(x_item, 832, 1216)
                for seed, i in zip(seeds, indices):
                    filenames.append(node("LoraFilename").format(lora, strength, p, i, seed, w, h, "")[0])
        self.assertEqual(len(filenames), 72)
        self.assertEqual(len(set(filenames)), 72)
        self.assertEqual(filenames[0], "a__0.6__p01__s0001")
        self.assertEqual(filenames[-1], "c__1.0__p03__s0004")


class NativeAdapterTests(unittest.TestCase):
    def test_vae_and_sampler_delegation(self):
        native = types.ModuleType("nodes")
        class VAELoader:
            @classmethod
            def INPUT_TYPES(cls):
                return {"required": {"vae_name": (["example.vae"],)}}
            def load_vae(self, name):
                return ("loaded:" + name,)
        native.VAELoader = VAELoader
        samplers = types.ModuleType("comfy.samplers")
        samplers.KSampler = types.SimpleNamespace(SAMPLERS=["euler_ancestral"], SCHEDULERS=["normal"])
        with patch.dict(sys.modules, {"nodes": native, "comfy": types.ModuleType("comfy"), "comfy.samplers": samplers}):
            vae = node("VAESelector")
            self.assertEqual(vae.INPUT_TYPES()["required"]["vae_name"][0], [vae.USE_CHECKPOINT, "example.vae"])
            self.assertEqual(vae.select("base", vae.USE_CHECKPOINT), ("base",))
            self.assertEqual(vae.select("base", "example.vae"), ("loaded:example.vae",))
            with self.assertRaises(ValueError):
                vae.select(None, vae.USE_CHECKPOINT)
            sampler = node("SamplerSelector")
            self.assertEqual(sampler.INPUT_TYPES()["required"]["sampler_name"][0], ["euler_ancestral"])
            self.assertEqual(sampler.select("euler_ancestral", "normal"), ("euler_ancestral", "normal"))


class WorkflowTests(unittest.TestCase):
    def test_shipped_workflow(self):
        workflow = json.loads((ROOT / "workflows" / "lora_testbench.json").read_text())
        graphs = [workflow, *workflow["definitions"]["subgraphs"]]
        seen = set()
        for graph in graphs:
            nodes = {n["id"]: n for n in graph["nodes"]}
            for n in nodes.values():
                self.assertNotIn(n["type"], migration.NODE_IDS)
                if n["type"] in N:
                    seen.add(n["type"])
                    if n["type"] not in ("TestbenchVAESelector", "TestbenchSamplerSelector"):
                        schema = N[n["type"]].INPUT_TYPES()
                        inputs = {**schema.get("required", {}), **schema.get("optional", {})}
                        self.assertEqual(set(inputs), {port["name"] for port in n["inputs"]})
                        self.assertEqual(list(N[n["type"]].RETURN_TYPES), [port["type"] for port in n["outputs"]])
            for link_id, origin, origin_slot, target, target_slot in migration._links(graph):
                if origin in nodes:
                    self.assertIn(link_id, nodes[origin]["outputs"][origin_slot]["links"])
                else:
                    self.assertEqual(origin, graph.get("inputNode", {}).get("id"))
                    self.assertIn(link_id, graph["inputs"][origin_slot]["linkIds"])
                if target in nodes:
                    self.assertEqual(link_id, nodes[target]["inputs"][target_slot]["link"])
                else:
                    self.assertEqual(target, graph.get("outputNode", {}).get("id"))
                    self.assertIn(link_id, graph["outputs"][target_slot]["linkIds"])
        self.assertEqual(seen, set(N))
        self.assertEqual(workflow, migration.migrate(workflow))

    def test_migration_keeps_wiring_and_settings(self):
        # Minimal native subgraph with one promoted strength widget.
        sg = {"id": "subgraph", "inputNode": {"id": -10},
              "nodes": [{"id": 7, "type": "LoraStrengthSweep", "pos": [100, 200],
                         "inputs": [{"name": "filenames", "link": 10},
                                    {"name": "strengths", "link": 11, "widget": {"name": "strengths"}}],
                         "widgets_values": [".6,.8"], "widgets_values_named": {"strengths": ".6,.8"}}],
              "links": [{"id": 11, "origin_id": -10, "origin_slot": 0, "target_id": 7, "target_slot": 1}]}
        g = {"id": "main", "nodes": [{"id": 19, "type": "subgraph", "pos": [1, 2],
                                     "inputs": [{"name": "strengths", "link": 25, "widget": {"name": "strengths"}},
                                                {"name": "seed", "link": 26, "widget": {"name": "seed"}}],
                                     "widgets_values": [".6,.8", 123], "widgets_values_named": {"strengths": ".6,.8", "seed": 123}}],
             "definitions": {"subgraphs": [sg]}, "links": [[25, 2, 0, 19, 0, "STRING"]]}
        out = migration.migrate(g)
        self.assertEqual(out["links"], g["links"])
        self.assertEqual(out["nodes"][0]["pos"], [1, 2])
        self.assertEqual(out["nodes"][0]["widgets_values"], [123])
        self.assertEqual(out["nodes"][0]["inputs"][0]["link"], 25)
        self.assertNotIn("widget", out["nodes"][0]["inputs"][0])
        self.assertEqual(out["definitions"]["subgraphs"][0]["nodes"][0]["type"], "TestbenchLoraStrengthSweep")
        self.assertEqual(g["definitions"]["subgraphs"][0]["nodes"][0]["type"], "LoraStrengthSweep")


if __name__ == "__main__":
    unittest.main()
