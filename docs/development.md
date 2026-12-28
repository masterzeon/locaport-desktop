# Developing Loca-Port

Use [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org/) 20 or newer and Git. GitHub runs the checks with Python 3.12 and Node.js 24. Run the following from the repository root once per clone.

```sh
uv venv --python 3.12
uv pip install -r requirements-dev.txt
uv run --no-project pre-commit install --install-hooks
uv run --no-project pre-commit run --all-files
```

The first run downloads the hook environments and application dependencies. Make sure Git can find `uv` and `node` when committing from an editor. Keep the virtual environment in place. If you recreate it, reinstall the hook.

## What runs

[The shared configuration](../.pre-commit-config.yaml) checks staged files for merge markers, case conflicts, broken symlinks, private keys, large files, invalid JSON or YAML, Python syntax, lint errors, whitespace and line endings. Keep generated packages in the ignored `dist/` directory.

Ruff formats Python to 79 columns and fixes safe lint issues. Flake8 checks for remaining E501 violations. Split long comments and string literals by hand if the formatter cannot wrap them safely. If a hook edits a file, review the diff, stage your intended changes again and retry the commit.

Every commit checks JavaScript syntax and runs the browser controls, Python smoke tests, [release notes tests](../tests/test_release_notes.py) and [Mac retry tests](../tests/test_retry_macos.py), even for documentation changes.

GitHub runs `pre-commit run --all-files --show-diff-on-failure` on pushes to main, pull requests targeting main, version tags and manual runs. The [release workflow](../.github/workflows/release.yml) requires a successful check before packaging. Only manual runs and version tag pushes build packages.

## Run a test suite directly

```sh
uv run --isolated --python 3.12 --with-requirements requirements.txt python -m unittest discover -s tests -v
node --test tests/controls.test.cjs
```

[The smoke tests](../tests/test_smoke.py) simulate device discovery, pairing, developer tunnels, location changes and failures. [The control tests](../tests/controls.test.cjs) exercise button states and requests without a browser. Neither suite needs a phone. Verify real USB and Wi-Fi behavior separately using the [README](../README.md#connect-by-usb).

For release builds and the final package checks, see [Packaging Loca-Port](releases.md).
