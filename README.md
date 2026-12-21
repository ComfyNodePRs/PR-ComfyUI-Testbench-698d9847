# ComfyUI-Testbench

[![Tests](https://github.com/draven-sol/ComfyUI-Testbench/actions/workflows/tests.yml/badge.svg)](https://github.com/draven-sol/ComfyUI-Testbench/actions/workflows/tests.yml)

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

A working, up-to-date ComfyUI installation is required. The supplied workflow uses native subgraphs, reroutes, and native widgets; older frontends may not load or edit it correctly. The Python helper nodes require no additional pip packages.

From your ComfyUI installation directory:

```sh
cd custom_nodes
git clone https://github.com/draven-sol/ComfyUI-Testbench.git
```

Alternatively, extract the repository so its root `__init__.py` is at `ComfyUI/custom_nodes/ComfyUI-Testbench/__init__.py`.

1. Install the three workflow dependencies listed below through ComfyUI Manager or their respective installation instructions.
2. Restart ComfyUI and refresh the browser.
3. Open the [LoRA Testbench workflow](workflows/lora_testbench.json) in ComfyUI.

For existing installations, back up customized workflows and local resolution presets before updating. After updating the node package, restart ComfyUI, refresh the browser, and load the matching supplied workflow as a fresh file rather than reusing an older open tab.

### Workflow dependencies

| Custom node package | Comfy Registry ID | Purpose |
| --- | --- | --- |
| D2 Nodes | `d2-nodes-comfyui` | XY sweep, seed generation, and sampling |
| 1825 Toolkit | `1825toolkit` | Loading LoRAs from a specified filesystem path |
| LoadFiles | `comfyui-loadfiles` | Discovering LoRA files in a directory |

These dependencies are used by the supplied workflow. The Testbench Python helper nodes do not directly import these three packages. KJNodes, Impact Pack, and rgthree are not required by the supplied workflow.

## LoRA Testbench

### Quick start

1. In **Model Loader**, select a base checkpoint compatible with the LoRAs you want to test. Leave the VAE selector on **Use checkpoint VAE** unless you have a reason to override it.
2. In **Global Test Settings**, enter the **LoRA directory** containing the files to test. This is a directory on the machine running ComfyUI, not necessarily the machine running your browser. The same path is used for file discovery and LoRA loading. A trailing slash is not required.
3. Set your global resolution, strengths, **Seed Count**, initial seed, steps, CFG, sampler, scheduler, and any global negative prompt. Seed Count is the number of seeds generated and reused for every test combination.
4. Populate the prompt boxes you want to test. Leave unused positive prompts empty. Set local negative prompts and per-prompt resolution overrides as needed.
5. In **Test Matrix**, reset the D2 XY Plot index before starting a new sweep. Enable its auto-queue option and click **Run** once.

Start with a small batch: one or two LoRAs, one or two active prompts, and one seed. Confirm your output files and settings before queuing a larger matrix. The **Save** group uses ComfyUI's normal image output directory.

LoRA File Discovery is configured to find `.safetensors` files. A dedicated testing directory makes it easy to control which LoRAs are included without changing your primary model collection.

### Stop a sweep

Stopping only the current generation may allow the rest of the sweep to continue.

1. Turn off **auto_queue** on D2 XY Plot.
2. Clear the pending queue.
3. Interrupt the currently running generation, if any.
4. Wait until the queue is idle.
5. Reset the D2 XY Plot index before the next independent sweep, and enable auto-queue again when ready to run.

Images already saved are not removed. A new sweep will not automatically skip images from an earlier partial run.

### Workflow layout

Most users only need **Global Test Settings**, **Prompts**, **Model Loader**, and the D2 XY Plot reset and auto-queue controls in **Test Matrix**. Matrix Prep and Matrix Decode are native subgraphs containing the internal processing nodes. Render and Save are ready to use without changing them.

When editing the workflow, try searching ComfyUI Settings for **Link Render Mode** and selecting **Straight**. The workflow is designed to remain usable with ordinary spline links, but straight links may make dense routing easier to follow. This is a visual preference and does not change generation results.

### Sweep order and size

The workflow processes strengths first, then LoRA files, with prompts and seeds inside each combination. This makes it possible to compare different training checkpoints at the same strength before proceeding to the next strength.

For example, five LoRA checkpoints, three strengths, four active prompts, and four seeds produce **240 images**:

```text
5 LoRAs × 3 strengths × 4 prompts × 4 seeds = 240 images
```

Enter an explicit list of strengths separated by commas, spaces, or newlines, such as `0.6, 0.8, 1.0`. Finite negative strengths, zero, and strengths above 1.0 are accepted. Leaving the field empty uses `1.0`. Percentages, ranges such as `0.4-0.8`, natural-language instructions, NaN, and infinity are not supported. A strength of zero is a useful comparison against the base checkpoint.

### Prompts, negatives, and resolutions

Each prompt has three settings:

- **Positive prompt:** The text to evaluate. Empty or whitespace-only positives are skipped, even if a local negative is present.
- **Negative prompt:** Optional text appended to the global negative prompt. An empty local negative uses the global negative alone.
- **Resolution:** Select a preset or leave it on `Use global`.

All ten prompt nodes should remain connected. Prompt indices are based on the input order of the D2 XY String To Plot node, not the node title or its position on the canvas. For example, clearing Prompt 02 does not cause Prompt 03 to become Prompt 02 in the output filenames. Physically disconnecting inputs or changing their connection order can change the indices.

### Reproducible comparisons

Use the `increment` seed mode on D2 XY Seed2 to generate a predictable sequence from the initial seed. Keep the base checkpoint, VAE, sampler, scheduler, steps, CFG, prompts, resolutions, and seeds consistent when comparing LoRAs or training epochs.

Seed indices are one-based positions in the generated list, not the numeric seed values. The same seed does not guarantee identical output across different resolutions, hardware, or software environments. The purpose is to control variables within a test, not to guarantee universal pixel-for-pixel reproducibility.

## Output filenames

The default filename format is:

```text
{lora}__{strength}__p{prompt_index:02d}__s{seed_index:04d}
```

For example:

```text
Example_v01-000020__0.8__p03__s0002_00001_.png
```

This identifies the LoRA file, strength, third prompt slot, and second seed in the generated seed list. The final `_00001_` is ComfyUI's native SaveImage counter, not the seed index. Resolution and the full numeric seed are intentionally omitted from the default prefix, but either can be included using the fields below.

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

### Custom presets

The default presets work without creating a file. To customize them:

1. Copy [`lora_test_dimensions.example.json`](lora_test_dimensions.example.json) in the package root to `lora_test_dimensions.json` (alongside `__init__.py`).
2. Edit the labels, dimensions, and ordering as desired.
3. Restart ComfyUI and refresh the browser.

The override is a JSON array of label/value entries. Here is a minimal example:

```json
[
  {"label": "Portrait", "value": "832 x 1216"},
  {"label": "Square", "value": "1024 x 1024"}
]
```

A valid custom file completely replaces the built-in list, preserving the order in the JSON. Both the global resolution selector and each prompt use the same presets; prompt selectors also offer `Use global`. Labels must be nonempty and unique, and `Use global` is reserved. Width and height must be multiples of eight between 16 and 16384. These validation limits do not guarantee that every size is supported by your model or GPU.

The example is not loaded automatically. If the local override is missing or invalid, Testbench uses the built-in presets; invalid files produce a warning in the ComfyUI server log. No other custom-node package or parent-directory preset files are read. The user-specific file is ignored by Git, so the example can be updated independently of personal settings. If you remove or rename a preset referenced in an existing workflow, reselect a valid resolution after restarting.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| Missing nodes | Install Testbench and all three workflow dependencies, then restart ComfyUI and refresh. |
| No LoRA filenames received | Check **Global Test Settings → LoRA directory**, file permissions, matching `.safetensors` files, and the LoRA File Discovery filter and connection. |
| No active prompts | Enter positive text in at least one connected prompt box. |
| Invalid strength list | Supply explicit finite numbers separated by commas, spaces, or newlines; clear the field for a single test at 1.0. |
| Unexpected prompt numbering | Check the order of the connected inputs in Matrix Prep; changing the prompt box title does not change its filename index. |
| Sweep starts partway through | Reset D2 XY Plot before starting an independent sweep. |
| Sweep continues after interrupting | Follow the [stop a sweep](#stop-a-sweep) steps above. |
| Unknown resolution preset | Check the local override, restart and refresh, then reselect a valid preset. |
| Workflow connections look wrong after updating | Restart, refresh, and open the matching workflow JSON as a fresh file instead of reusing an earlier open tab. |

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

Keep serialized node IDs, input names, and output positions stable after publication. Display names and menu categories can be changed without renaming the serialized node ID. User-configurable values use widgets; internal processing inputs use sockets. Coordinate any necessary interface changes with workflow links and regression tests, since existing workflows may depend on positional sockets.

Run the backend and workflow-structure regression tests with the standard Python library:

```sh
python3 -m unittest discover -s tests -v
```

The tests do not need ComfyUI, CUDA, models, or third-party node packs. Native loader and sampler interfaces are mocked. GitHub Actions runs the same suite on pushes to `main`, pull requests targeting `main`, and manual runs, using a Linux Python-version matrix and Windows.

The suite covers strength parsing and ordering, prompt slot retention, negative composition, per-prompt resolutions, file naming, seed indexing, and workflow connection integrity. These checks do not replace a real ComfyUI smoke test: validate the graph in the frontend, generate a small matrix, and verify cancellation, index reset, settings, and filenames before a release.

The `pyproject.toml` contains the Comfy Registry metadata. Testbench is installed as a ComfyUI custom-node package, not as a standalone PyPI application. Registry publishing is triggered by an explicit release tag matching the version in `pyproject.toml`. Ordinary code pushes do not publish. See the [contribution guide in the repository](https://github.com/draven-sol/ComfyUI-Testbench/blob/main/CONTRIBUTING.md) for development checks and the release process.

## Scope and contributions

Testbench is intended to provide reusable testing components and practical example workflows, not to prescribe a single way of generating images. Users are encouraged to adapt the workflows to their own models and evaluation methods.

Bug reports, reproducible test cases, suggestions, and pull requests are welcome. When reporting a problem, include your ComfyUI version, relevant dependency versions, and the error or steps needed to reproduce it. Please remove private paths or other sensitive information from shared workflows and logs.

Development and maintenance are provided on a voluntary, best-effort basis. Support, updates, compatibility fixes, and new features are not guaranteed. Future projects and services may be offered under different licensing or commercial terms.

## License

ComfyUI-Testbench is licensed under the [GNU General Public License v3.0](LICENSE). Third-party dependencies retain their respective licenses.

The project was designed and tested through practical LoRA evaluation, with substantial AI assistance in the implementation and documentation.
