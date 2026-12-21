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
    "_testbench_under_test",
    ROOT / "__init__.py",
    submodule_search_locations=[str(ROOT)],
)
package = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = package
spec.loader.exec_module(package)
N = package.NODE_CLASS_MAPPINGS

from _testbench_under_test.nodes import resolution  # noqa: E402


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

    def test_intermediate_inputs_are_socket_only(self):
        for name in (
            "LoraStrengthSweep",
            "LoraStrengthDecode",
            "PromptIndex",
            "PromptDecode",
            "SeedIndex",
        ):
            schema = node(name).INPUT_TYPES()
            for fields in schema.values():
                for name, (_, properties) in fields.items():
                    self.assertTrue(properties.get("forceInput"), name)


class SweepTests(unittest.TestCase):
    def test_strength_first(self):
        (result,) = node("LoraStrengthSweep").expand(
            "E10.safetensors\nE20.safetensors\nE30.safetensors", ".6, .8\n1"
        )
        self.assertEqual(
            result.splitlines(),
            [
                f"E{epoch}.safetensors|{strength}"
                for strength in (0.6, 0.8, 1.0)
                for epoch in (10, 20, 30)
            ],
        )

    def test_empty_strength(self):
        self.assertEqual(
            node("LoraStrengthSweep").expand("a.safetensors", " \t\n"), ("a.safetensors|1.0",)
        )

    def test_valid_unusual_strengths(self):
        self.assertEqual(node("LoraStrengthSweep").parse_strengths("-0.5 0 1.5"), [-0.5, 0, 1.5])

    def test_bad_strengths(self):
        for value in (",", "80%", "NaN", "inf", "0.4 to 0.8 every .001", ".4-.8"):
            with (
                self.subTest(value=value),
                self.assertRaisesRegex(ValueError, "LoRA Strength Sweep"),
            ):
                node("LoraStrengthSweep").parse_strengths(value)

    def test_no_loras(self):
        with self.assertRaisesRegex(ValueError, "No LoRA filenames") as caught:
            node("LoraStrengthSweep").expand(" \n", "1")
        message = str(caught.exception)
        self.assertIn("Global Test Settings > LoRA directory", message)
        self.assertIn(".safetensors", message)
        self.assertIn("LoRA File Discovery", message)

    def test_decode(self):
        self.assertEqual(
            node("LoraStrengthDecode").decode("a|b.safetensors|0.8"),
            ("a|b.safetensors", 0.8, "0.8"),
        )
        for item in ("a.safetensors", "a|NaN", "|1"):
            with (
                self.subTest(item=item),
                self.assertRaisesRegex(ValueError, "LoRA Strength Decode"),
            ):
                node("LoraStrengthDecode").decode(item)


class PromptTests(unittest.TestCase):
    def test_slot_six_and_negatives_and_resolution(self):
        encode = node("Prompt").encode
        positive = "portrait, café\nline two | test"
        items = [encode(" \n", "Use global", "ignored")[0] for _ in range(5)] + [
            encode(positive, "Square - 1024 x 1024", "bad hands")[0]
        ]
        (chosen,) = node("PromptIndex").index("\n".join(items))
        self.assertNotIn("\n", chosen)
        self.assertEqual(
            node("PromptDecode").decode(chosen, 832, 1216, "bad anatomy, "),
            (positive, "bad anatomy, bad hands", 1024, 1024, 6, "1024x1024"),
        )

    def test_global_resolution_and_negative(self):
        (item,) = node("Prompt").encode("hello", "Use global")
        (chosen,) = node("PromptIndex").index(item)
        self.assertEqual(
            node("PromptDecode").decode(chosen, 640, 1536, "global\nnegative"),
            ("hello", "global\nnegative", 640, 1536, 1, "640x1536"),
        )

    def test_local_only(self):
        (item,) = node("Prompt").encode("hello", "Use global", "local")
        self.assertEqual(node("PromptDecode").decode(item, 640, 1536)[1], "local")

    def test_empty_and_corrupt(self):
        (blank,) = node("Prompt").encode("", "Use global", "negative")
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
        self.assertEqual(
            node("ResolutionSelector").select("Tall Full Body - 640 x 1536"), (640, 1536)
        )
        self.assertEqual(
            node("ResolutionSelector").select("Ultrawide Landscape - 1536 x 640"), (1536, 640)
        )

    def test_package_override_preserves_order_and_is_shared(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "custom_nodes" / "Testbench"
            root.mkdir(parents=True)
            config = root / "lora_test_dimensions.json"
            config.write_text(
                json.dumps(
                    [
                        {"label": "Custom portrait", "value": "800 x 1200"},
                        {"label": "Custom square", "value": "512 x 512"},
                    ]
                ),
                encoding="utf-8",
            )
            with patch.object(resolution, "__file__", str(root / "nodes" / "resolution.py")):
                expected = ["Custom portrait - 800 x 1200", "Custom square - 512 x 512"]
                global_schema = node("ResolutionSelector").INPUT_TYPES()["required"]["dimensions"]
                prompt_schema = node("Prompt").INPUT_TYPES()["required"]["resolution"]
                self.assertEqual(global_schema[0], expected)
                self.assertEqual(global_schema[1]["default"], expected[0])
                self.assertEqual(prompt_schema[0], ["Use global", *expected])
                self.assertEqual(node("ResolutionSelector").select(expected[0]), (800, 1200))
                (item,) = node("Prompt").encode("portrait", expected[1])
                self.assertEqual(node("PromptDecode").decode(item, 800, 1200)[2:4], (512, 512))

    def test_external_presets_and_example_are_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "custom_nodes" / "Testbench"
            root.mkdir(parents=True)
            legacy_data = '[{"label":"External","value":"512 x 512"}]'
            (root.parent / "lora_test_dimensions.json").write_text(legacy_data, encoding="utf-8")
            for name in ("comfyui-kjnodes", "ComfyUI-KJNodes"):
                legacy = root.parent / name
                legacy.mkdir(exist_ok=True)
                (legacy / "custom_dimensions.json").write_text(legacy_data, encoding="utf-8")
            (root / "lora_test_dimensions.example.json").write_text(legacy_data, encoding="utf-8")
            with patch.object(resolution, "__file__", str(root / "nodes" / "resolution.py")):
                self.assertEqual(
                    list(resolution._read_presets()),
                    [f"{label} - {value}" for label, value in resolution._BUILTIN_PRESETS],
                )

    def test_invalid_override_falls_back_with_warning(self):
        invalid = [
            "not JSON",
            "[]",
            '[{"label":"Bad","value":"799 x 1200"}]',
            '[{"label":"Use global","value":"512 x 512"}]',
            '[{"label":"Duplicate","value":"512 x 512"},{"label":"Duplicate","value":"800 x 1200"}]',
            '[{"label":"Missing value"}]',
            '[{"label":"Wrong type","value":512}]',
        ]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "Testbench"
            root.mkdir()
            config = root / "lora_test_dimensions.json"
            with patch.object(resolution, "__file__", str(root / "nodes" / "resolution.py")):
                for data in invalid:
                    with self.subTest(data=data):
                        config.write_text(data, encoding="utf-8")
                        with self.assertLogs(resolution.__name__, level="WARNING") as caught:
                            self.assertEqual(
                                list(resolution._read_presets()),
                                [
                                    f"{label} - {value}"
                                    for label, value in resolution._BUILTIN_PRESETS
                                ],
                            )
                        self.assertIn("using built-in resolution presets", caught.output[0])

    def test_example_matches_built_ins(self):
        example = json.loads(
            (ROOT / "lora_test_dimensions.example.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            example,
            [{"label": label, "value": value} for label, value in resolution._BUILTIN_PRESETS],
        )


class SeedAndFilenameTests(unittest.TestCase):
    def test_indices_and_bounds(self):
        self.assertEqual(
            node("SeedIndex").index([42, 43, 44, 45]), ([42, 43, 44, 45], [1, 2, 3, 4])
        )
        for seeds in ([], [-1], [2**64], [True]):
            with self.assertRaises(ValueError):
                node("SeedIndex").index(seeds)

    def test_filename_socket_order_and_keyword_execution(self):
        schema = node("LoraFilename").INPUT_TYPES()["required"]
        self.assertEqual(
            list(schema),
            [
                "width",
                "height",
                "prompt_index",
                "seed_index",
                "seed",
                "lora",
                "strength",
                "filename_format",
            ],
        )
        # ComfyUI executes using named inputs, independent of socket order.
        self.assertEqual(
            node("LoraFilename").format(
                width=640,
                height=1536,
                prompt_index=6,
                seed_index=3,
                seed=123,
                lora="model-e20.safetensors",
                strength=0.8,
                filename_format="",
            ),
            ("model-e20__0.8__p06__s0003",),
        )

    def test_default_name(self):
        (result,) = node("LoraFilename").format(
            r"C:\LoRAs\model-e20.safetensors", 0.8, 6, 3, 123, 640, 1536, ""
        )
        self.assertEqual(result, "model-e20__0.8__p06__s0003")

    def test_custom_name(self):
        (result,) = node("LoraFilename").format(
            "CON.safetensors", 1, 1, 1, 99, 832, 1216, "{lora}__{seed}__{resolution}"
        )
        self.assertEqual(result, "_CON__99__832x1216")

    def test_invalid_formats(self):
        for fmt in ("{unknown}", "{seed!r}", "{seed:999d}", "{seed:{width}}", "x" * 241):
            with self.subTest(fmt=fmt), self.assertRaises(ValueError):
                node("LoraFilename").format("a.safetensors", 0.8, 1, 1, 99, 832, 1216, fmt)

    def test_combination_count(self):
        # Three LoRAs, three strengths, two active slots, four seeds.
        (y,) = node("LoraStrengthSweep").expand(
            "a.safetensors\nb.safetensors\nc.safetensors", ".6,.8,1"
        )
        encode = node("Prompt").encode
        (x,) = node("PromptIndex").index(
            "\n".join(encode(p, "Use global")[0] for p in ("first", "", "third"))
        )
        seeds, indices = node("SeedIndex").index([100, 101, 102, 103])
        filenames = []
        for y_item in y.splitlines():
            lora, strength, _ = node("LoraStrengthDecode").decode(y_item)
            for x_item in x.splitlines():
                _, _, w, h, p, _ = node("PromptDecode").decode(x_item, 832, 1216)
                for seed, i in zip(seeds, indices):
                    filenames.append(
                        node("LoraFilename").format(lora, strength, p, i, seed, w, h, "")[0]
                    )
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
        samplers.KSampler = types.SimpleNamespace(
            SAMPLERS=["euler_ancestral"], SCHEDULERS=["normal"]
        )
        with patch.dict(
            sys.modules,
            {"nodes": native, "comfy": types.ModuleType("comfy"), "comfy.samplers": samplers},
        ):
            vae = node("VAESelector")
            self.assertEqual(
                vae.INPUT_TYPES()["required"]["vae_name"][0], [vae.USE_CHECKPOINT, "example.vae"]
            )
            self.assertEqual(vae.select("base", vae.USE_CHECKPOINT), ("base",))
            self.assertEqual(vae.select("base", "example.vae"), ("loaded:example.vae",))
            with self.assertRaises(ValueError):
                vae.select(None, vae.USE_CHECKPOINT)
            sampler = node("SamplerSelector")
            self.assertEqual(
                sampler.INPUT_TYPES()["required"]["sampler_name"][0], ["euler_ancestral"]
            )
            self.assertEqual(
                sampler.select("euler_ancestral", "normal"), ("euler_ancestral", "normal")
            )


def _links(graph):
    """Normalize native workflow and subgraph link records."""
    for link in graph["links"]:
        if isinstance(link, list):
            yield tuple(link[:5])
        else:
            yield tuple(
                link[k] for k in ("id", "origin_id", "origin_slot", "target_id", "target_slot")
            )


class WorkflowTests(unittest.TestCase):
    def test_matrix_decode_semantic_connections(self):
        workflow = json.loads((ROOT / "workflows" / "lora_testbench.json").read_text())
        graph = next(
            g for g in workflow["definitions"]["subgraphs"] if g["name"] == "Matrix Decode"
        )
        nodes = {n["id"]: n for n in graph["nodes"]}

        def endpoint(node_id, slot, output):
            if node_id in nodes:
                n = nodes[node_id]
                port = n["outputs" if output else "inputs"][slot]
                return n["type"], port["name"]
            port = graph["inputs" if output else "outputs"][slot]
            return "subgraph", port.get("label") or port["name"]

        connections = {
            (endpoint(a, ai, True), endpoint(b, bi, False)) for _, a, ai, b, bi in _links(graph)
        }
        for name in ("width", "height", "prompt_index"):
            self.assertIn(
                (("TestbenchPromptDecode", name), ("TestbenchLoraFilename", name)), connections
            )
        for name in ("width", "height"):
            self.assertIn(
                (("TestbenchPromptDecode", name), ("EmptyLatentImage", name)), connections
            )
        for name in ("prompt", "negative"):
            self.assertIn((("TestbenchPromptDecode", name), ("subgraph", name)), connections)
        for source, target in (("filename", "lora"), ("strength", "strength")):
            self.assertIn(
                (("TestbenchLoraStrengthDecode", source), ("TestbenchLoraFilename", target)),
                connections,
            )
        for name in ("seed", "seed_index", "filename_format"):
            self.assertIn((("subgraph", name), ("TestbenchLoraFilename", name)), connections)
        self.assertIn((("StringFormat", "STRING"), ("subgraph", "lora_path")), connections)

    def test_shipped_workflow(self):
        workflow = json.loads((ROOT / "workflows" / "lora_testbench.json").read_text())
        graphs = [workflow, *workflow["definitions"]["subgraphs"]]
        seen = set()
        for graph in graphs:
            nodes = {n["id"]: n for n in graph["nodes"]}
            for n in nodes.values():
                if n["type"] in N:
                    seen.add(n["type"])
                    if n["type"] not in ("TestbenchVAESelector", "TestbenchSamplerSelector"):
                        schema = N[n["type"]].INPUT_TYPES()
                        inputs = {**schema.get("required", {}), **schema.get("optional", {})}
                        actual = [port["name"] for port in n.get("inputs", [])]
                        self.assertTrue(set(actual) <= set(inputs))
                        self.assertEqual([name for name in inputs if name in actual], actual)
                        for name, (_, props) in inputs.items():
                            if name not in actual:
                                self.assertFalse(props.get("forceInput"), (n["type"], name))
                                self.assertIn(name, n.get("widgets_values_named", {}))
                        self.assertEqual(
                            list(N[n["type"]].RETURN_TYPES), [port["type"] for port in n["outputs"]]
                        )
                        self.assertEqual(
                            list(N[n["type"]].RETURN_NAMES), [port["name"] for port in n["outputs"]]
                        )
            for link_id, origin, origin_slot, target, target_slot in _links(graph):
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


if __name__ == "__main__":
    unittest.main()
