# Contributing to ComfyUI-Testbench

Testbench is a small, reusable collection of testing nodes and workflows for ComfyUI. Bug reports, improvements, and focused pull requests are welcome. See the [README](README.md) for installation, workflow usage, and project scope.

## Development workflow

- Keep `main` stable. Create a short-lived branch from the latest `main`, such as `feature/prompt-validation`, `fix/filename-format`, `refactor/node-cleanup`, or `docs/setup-instructions`.
- Keep each change focused. Separate mechanical formatting from functional changes when possible.
- Use clear commit messages, preferably Conventional Commits (for example, `fix: handle empty strengths` or `docs: clarify cancellation`).
- Open a pull request against `main`, describe the change and how it was tested, and wait for all CI checks to pass before merging. Do not bypass the branch rules.
- Discuss major features, new runtime dependencies, or breaking interface changes in an issue before investing significant time in implementation.

## Local checks

Python 3.10 or newer is supported. A separate development virtual environment is recommended; do not modify your ComfyUI runtime just to install linting tools.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

On Windows PowerShell, activate the environment with `.\.venv\Scripts\Activate.ps1`.

Run these commands from the repository root:

```sh
ruff check .
ruff format --check .
python -m unittest discover -s tests -v
```

For mechanical fixes:

```sh
ruff check --fix .
ruff format .
```

Review the diff after automatic fixes. Do not enable unsafe fixes to silence errors. Ruff configuration is in `pyproject.toml`: Python 3.10 target, 100-character preferred width, ordinary Python style and error checks, unused imports, and sorted imports. Long user-facing strings are not subject to a hard line-length limit. Add targeted lint exceptions only when justified.

CI checks formatting and linting once, runs regression tests on Linux with Python 3.10–3.14 and on Windows with Python 3.13, and reuses these checks before a Registry release. The tests do not require a running ComfyUI installation, GPU, models, or external node packs.

## Code and workflow guidelines

- Use clear names and small, focused functions. Prefer the standard library and native ComfyUI interfaces.
- Use type annotations on new or substantially modified public functions where practical. Document non-obvious behavior and provide actionable validation errors.
- Maintain stable serialized node IDs, input names, types, and output ordering. Changing socket positions can break saved workflows even when node logic is otherwise compatible.
- Keep widget controls for values users should edit and sockets for internal processing. Preserve blank-prompt handling, prompt indices, seed alignment, strength-first ordering, and portable filename defaults.
- Write regression tests for fixes and new behavior, including failure cases.
- Keep workflow edits readable. Use subgraphs for internal details when helpful, preserve layout and reroutes, and check both default spline and straight link render modes.
- For changes to node interfaces or workflows, load the updated workflow in ComfyUI, test representative prompts, generate a small matrix, check output filenames, and verify the cancellation and reset behavior. Unit tests do not replace this smoke test.
- Do not commit personal prompt collections, local resolution overrides, model files, output images, private paths, API keys, or machine-specific configuration.
- Runtime dependencies must be justified. Linting and publishing tools belong in their separate requirements files, not the project's runtime dependency list.

## Dependency updates

Dependabot opens weekly PRs for GitHub Actions and the Python tooling requirements. Review these like any other change; do not automatically merge them. If Ruff changes formatter behavior, include the resulting mechanical changes in the same reviewed update.

## Release process (maintainer)

1. Finish and merge the release changes through a PR, leaving a tested, release-ready `main`.
2. Set the intended stable version in `pyproject.toml` (for example, `0.1.0`) as part of the release PR.
3. Confirm the public workflow has been sanitized and validate it in a clean ComfyUI environment with the documented workflow dependencies.
4. Update local `main` and create the matching annotated Git tag:

   ```sh
   git switch main
   git pull --ff-only
   git tag -a v0.1.0 -m "Release v0.1.0"
   git push origin v0.1.0
   ```

   Substitute the actual release version and push only one release tag at a time.
5. The publishing workflow checks that the tag matches the version, verifies the commit is already on `main`, reruns linting and the test matrix on the tagged commit, and publishes that commit to the Comfy Registry. The release tooling is installed on the runner; no local comfy-cli installation is required.
6. Inspect the GitHub Actions results and confirm the intended version is available in the Registry. Create the matching GitHub release with its notes and update any distribution listings as needed.

Only stable `vMAJOR.MINOR.PATCH` tags are supported by the automated publishing workflow at present. Ordinary commits, PRs, and metadata-only changes do not publish. Never move or reuse a tag for a successfully published version: fix issues through a new release.

The maintainer must configure the GitHub repository secret `COMFYUI_REGISTRY_ACCESS_TOKEN` with a Comfy Registry publisher API key. Never put the token in the repository, logs, or workflow inputs. Only the publish job receives it. Configure a GitHub ruleset for release tags if additional contributors gain tag-push access.

## Reporting issues

Include ComfyUI and frontend versions, Testbench and any relevant workflow-dependency versions, the operating system, clear reproduction steps, and the relevant error or log. Redact private prompts, paths, and credentials.

Contributions are made under the project's [GPL-3.0 license](LICENSE).
