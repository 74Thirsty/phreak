# AGENTS.md

## What this is

PHREAK v5: a Rich-powered terminal UI for Android operator workflows (ADB, Fastboot, MTK, diagnostics). The `phreak_v5` Python package is the entire application — there is no separate GUI binary.

## Quick commands

```bash
python -m phreak_v5          # launch the console
pip install -r requirements.txt  # install deps (rich, keyboard)
```

No formal test runner, linter, or typecheck is configured. CI workflows (`.github/workflows/`) are placeholders.

## Repo structure

- `phreak_v5/` — main package. Entry: `phreak_v5/__main__.py` → `presentation/rich_console.py`
- `phreak_v5/core/` — connection matrix, policy engine, command router, audit logging, vault
- `phreak_v5/services/` — device graph, enrollment, firmware, forensics, backup, ML diagnostics, plugins, unlock, Motorola enterprise
- `phreak_v5/presentation/` — Rich console (`rich_console.py`), plus stubs for curses, web, API, observability
- `services/` — root-level legacy module (device modifications, diag collector). Separate from `phreak_v5/services/`
- `integrations/` — separate MDMPatcher project (Swift/Xcode), not part of the Python package
- `tests/` — test files plus some non-test helper modules. No pytest config found
- `docs/` — installation, usage, architecture docs
- `enrollment_artifacts/` — generated JSON/PNG output from enrollment workflows

## Gotchas

- `services/device_modificartions.py` — note the typo ("modificartions"). This is intentional legacy naming, do not rename without checking callers.
- No `pyproject.toml` or `setup.py` — dependencies are managed via `requirements.txt` only.
- `phreak/` directory exists but is empty — ignore it.
- Python 3.10+ required (uses `slots=True` dataclasses, type union syntax).
- `keyboard` package is optional (for Ctrl+H hotkey). The `hidden` text command always works.
- `integrations/` is a completely separate codebase — do not import from it or modify it when working on `phreak_v5`.
