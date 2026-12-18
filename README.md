# ComfyUI-Testbench

A collection of custom nodes and workflows for systematic, reproducible testing in ComfyUI.

The first included workflow, **LoRA Testbench**, automates comparisons across LoRA training checkpoints, strengths, prompts, seeds, and image resolutions. It is intended for evaluating trained LoRAs, comparing revisions, identifying overtraining, and determining how well a LoRA responds to different prompts and strengths without manually reconfiguring a workflow for each test.

The focus is on evaluation rather than producing polished final images. The supplied workflow deliberately avoids face detailing, upscaling, and additional LoRAs that could obscure the behavior of the model being tested.

## Features

- Automatically discover LoRA files in a user-specified directory.
- Test multiple LoRA files and strengths in a single queued sweep.
- Apply the same strength to the model and CLIP for controlled comparisons.
- Configure up to ten independent prompts, each with an optional negative prompt and resolution override.
- Skip empty prompts automatically without renumbering the remaining connected prompt slots.
- Reuse a common set of seeds across test combinations.
- Centralize frequently changed settings, including resolution, sampling, seed count, and global negative prompt.
- Use the checkpoint's VAE or select an external VAE.
- Save images with customizable filenames that identify their test parameters.
- Use the included custom nodes independently in other workflows.

## Installation

A working ComfyUI installation is required. The included workflow uses native ComfyUI subgraphs, so a version supporting subgraphs is needed.

1. Clone or extract this repository into `ComfyUI/custom_nodes/ComfyUI-Testbench/`.
2. Install the workflow dependencies listed below using ComfyUI Manager or their respective installation instructions.
3. Restart ComfyUI. If upgrading the pre-release nodes, see [Upgrade from the pre-release version](#upgrade-from-the-pre-release-version) before restarting.
4. Open the [LoRA Testbench workflow](workflows/lora_testbench.json) in ComfyUI.

### Workflow dependencies

| Custom node package | Comfy Registry ID | Purpose |
| --- | --- | --- |
| D2 Nodes | `d2-nodes-comfyui` | XY sweep, seed generation, and sampling |
| 1825 Toolkit | `1825toolkit` | Loading LoRAs from a specified filesystem path |
| LoadFiles | `comfyui-loadfiles` | Discovering LoRA files in a directory |

These dependencies are used by the supplied workflow. The Testbench Python helper nodes do not directly import these three packages. KJNodes, Impact Pack, and rgthree are not required by the supplied workflow.

## LoRA Testbench

### Quick start

1. Select a base checkpoint compatible with the LoRAs you want to test.
2. In **Global Test Settings**, enter the directory containing your LoRA files. This is a path on the machine running ComfyUI, not necessarily the machine running your browser. The workflow uses this same path for file discovery and loading.
3. Set the strengths, seed count, initial seed, global resolution, and sampling parameters.
4. Populate the prompt boxes you want to test. Leave unused positive prompts empty. Set local negative prompts or resolution overrides as needed.
5. Leave the VAE selector on **Use checkpoint VAE**, or choose an external VAE if required.
6. Reset the D2 XY Plot index before starting a new sweep. Enable its auto-queue option and queue the workflow.

The file discovery node is configured to find `.safetensors` files. A dedicated testing directory makes it easy to control which LoRAs are included without moving or modifying your primary model collection.

### Sweep order and size

The workflow processes strengths first, then LoRA files, with prompts and seeds inside each combination. This makes it possible to compare different training checkpoints at the same strength before proceeding to the next strength.

For example, five LoRA checkpoints, three strengths, four active prompts, and four seeds produce **240 images**:

```text
5 LoRAs × 3 strengths × 4 prompts × 4 seeds = 240 images
```

Enter strengths as comma-, space-, or newline-separated numbers, such as `0.6, 0.8, 1.0`. Negative strengths, zero, and strengths above 1.0 are accepted. Leaving the field empty uses `1.0`. Percentage notation and range expressions are not supported.

### Prompts, negatives, and resolutions

Each prompt has three settings:

- **Positive prompt:** The text to evaluate. Empty or whitespace-only positives are skipped, even if a local negative is present.
- **Negative prompt:** Optional text appended to the global negative prompt. An empty local negative uses the global negative alone.
- **Resolution:** Select a preset or leave it on `Use global`.

All ten prompt nodes should remain connected. Prompt indices are based on the input order of the D2 XY String To Plot node, not the node title or its position on the canvas. For example, clearing Prompt 02 does not cause Prompt 03 to become Prompt 02 in the output filenames. Physically disconnecting inputs or changing their connection order can change the indices.

### Reproducible comparisons

Use the `increment` seed mode on D2 XY Seed2 to generate a predictable sequence from the initial seed. Keep the base checkpoint, VAE, sampler, scheduler, steps, CFG, prompts, resolutions, and seeds consistent when comparing LoRAs or training epochs.

The same seed does not guarantee identical output across different resolutions, hardware, or software environments. The purpose is to control variables within a test, not to guarantee universal pixel-for-pixel reproducibility.

## Output filenames

The default filename format is:

```text
{lora}__{strength}__p{prompt_index:02d}__s{seed_index:04d}
```

For example:

```text
Example_v01-000020__0.8__p03__s0002_00001_.png
```

This identifies the LoRA file, strength, third prompt slot, and second seed in the generated seed list. The final `_00001_` is ComfyUI's native SaveImage counter, not the seed index.

Available format fields:

| Field | Value |
| --- | --- |
| `{lora}` | LoRA filename without its path or extension |
| `{strength}` | Applied LoRA strength |
| `{prompt_index}` | One-based prompt slot index |
| `{seed_index}` | One-based seed list index |
| `{seed}` | Actual numeric seed |
| `{resolution}` | Image dimensions, e.g. `832x1216` |
| `{width}` | Image width |
| `{height}` | Image height |

Standard numeric formatting is supported, such as `{strength:.2f}` and `{prompt_index:02d}`. The format is for a filename prefix, not a directory path. Invalid filename characters are sanitized. Clearing the format restores the default.

## Resolution presets

The built-in presets are intended as a convenient starting point for SDXL-class models:

| Preset | Width × Height |
| --- | ---: |
| Tall Full Body | 640 × 1536 |
| Full Body | 768 × 1344 |
| Portrait | 832 × 1216 |
| Short Portrait | 896 × 1152 |
| Square | 1024 × 1024 |
| Short Landscape | 1152 × 896 |
| Landscape | 1216 × 832 |
| Wide Landscape | 1344 × 768 |
| Ultrawide Landscape | 1536 × 640 |

To use your own presets, create `lora_test_dimensions.json` in the root of `ComfyUI-Testbench/` (alongside `__init__.py`). The file is a JSON array of label/value entries:

```json
[
  {"label": "Portrait", "value": "832 x 1216"},
  {"label": "Square", "value": "1024 x 1024"}
]
```

A valid custom file replaces the default list rather than extending it. If no valid package-local file exists, Testbench checks for the older `custom_nodes/lora_test_dimensions.json` and then an optional KJNodes `custom_dimensions.json` before using built-in presets. An invalid file generates a server log warning and falls back to the next source. KJNodes is not required. Width and height must be multiples of eight between 16 and 16384; these are input validation limits, not a guarantee that your model or hardware supports every size. Restart ComfyUI and refresh its interface after editing presets.

## Troubleshooting

- **Missing nodes:** Check that Testbench and all three workflow dependencies are installed and restart ComfyUI.
- **No LoRA files found:** Verify the directory path, file permissions, and discovery filter.
- **No active prompts:** Enter a positive prompt in at least one connected prompt box.
- **Unexpected prompt numbering:** Check the input connections in Matrix Prep rather than the visible node titles.
- **Sweep starts partway through:** Reset the D2 XY Plot index before queueing.
- **Stopping a sweep:** Clear the pending queue first, then interrupt the current generation.

## Upgrade from the pre-release version

The custom node IDs have changed to a stable `Testbench` namespace. Workflows created with the original unprefixed IDs need migration once; old IDs are deliberately not registered as aliases. Existing generated images are unaffected, but their embedded workflows still reference the original IDs.

The strength list is now a required connected string input, not a widget on the matrix-preparation node. The supplied workflow already connects it to Global Test Settings.

1. Export your latest workflow as canvas JSON while the old nodes are still installed.
2. Replace the package files and **remove** the old `nodes/lora_strength_sweep.py`. If you have a separately installed standalone `lora_strength_sweep` custom node, remove it from the active `custom_nodes` directory after backing it up.
3. From the Testbench repository, run the migration script against your export:

   ```sh
   python3 scripts/migrate_workflow.py old_workflow.json migrated_workflow.json
   ```

   This creates a new file and never overwrites the original. It preserves positions, connected slots, prompts, and settings. If a legacy strength widget is unconnected, connect a string primitive to it in the old workflow before migrating. The supplied example workflow has already been migrated.

4. Restart ComfyUI, refresh your browser, and load the migrated workflow.
5. Reset D2 XY Plot, run a small sweep, and confirm filenames and generated image settings.

## Development

The root `__init__.py` exports the node registry. Nodes are grouped by responsibility in `nodes/`:

| Module | Responsibility |
| --- | --- |
| `sweep.py` | Strength-first LoRA sweep and decoding |
| `prompts.py` | Prompt payloads, indexing, and negative prompt composition |
| `resolution.py` | Shared resolution presets and validation |
| `seeds.py` | Seed indexing |
| `output.py` | Portable output filename formatting |
| `settings.py` | Native VAE, sampler, and scheduler selectors |

Keep serialized node IDs stable after publication. Display names and menu categories can be changed without renaming the serialized node ID. User-configurable values use widgets; internal processing inputs use sockets.

Run the backend and workflow-structure regression tests with the standard Python library:

```sh
python3 -m unittest discover -s tests -v
```

The tests do not need ComfyUI, CUDA, models, or third-party node packs. Native loader and sampler interfaces are mocked; actual generation and frontend behavior still require a smoke test in ComfyUI.

## Scope and contributions

Testbench is intended to provide reusable testing components and practical example workflows, not to prescribe a single way of generating images. Users are encouraged to adapt the workflows to their own models and evaluation methods.

Bug reports, reproducible test cases, suggestions, and pull requests are welcome. When reporting a problem, include your ComfyUI version, relevant dependency versions, and the error or steps needed to reproduce it. Please remove private paths or other sensitive information from shared workflows and logs.

Development and maintenance are provided on a voluntary, best-effort basis. Support, updates, compatibility fixes, and new features are not guaranteed. Future projects and services may be offered under different licensing or commercial terms.

## License

ComfyUI-Testbench is licensed under the [GNU General Public License v3.0](LICENSE). Third-party dependencies retain their respective licenses.

The project was designed and tested through practical LoRA evaluation, with substantial AI assistance in the implementation and documentation.
