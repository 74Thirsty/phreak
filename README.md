![Sheen Banner](https://github.com/74Thirsty/74Thirsty/blob/main/assets/phreak.svg)

# PHREAK v5

PHREAK v5 is a developer-grade Android operator console implemented as a Rich-powered terminal UI. It centralises the ADB, Fastboot, and MTK workflows that ship in this repository, bundles the redaction-aware diagnostic collector, and surfaces the operator knowledge base that lives under `docs/`. Optional modules—such as the Mobile Device Management (MDM) integration—remain isolated so the core console can run with minimal dependencies.

> **Heads-up:** PHREAK v5 is intentionally a terminal application. There is no separate GUI binary—the Rich console exposed by the `phreak_v5` package is the primary interface and exposes every workflow described in the source tree.

## Contents

- [Quickstart](#quickstart)
- [Feature Highlights](#feature-highlights)
- [Knowledge Base & Artifacts](#knowledge-base--artifacts)
- [Architecture Overview](#architecture-overview)
- [Control Tower Blueprint](#control-tower-blueprint)
- [Contributing](#contributing)

## Quickstart

1. **Install prerequisites** – Follow the step-by-step instructions in [`docs/INSTALLATION.md`](docs/INSTALLATION.md). Platform tools (`adb`, `fastboot`) must be on your `PATH`.
2. **Install Python dependencies** –
   ```bash
   pip install -r requirements.txt
   ```
   The core console only depends on `rich` (and optionally `keyboard` for the hidden-menu hotkey). Install `requests` if you plan to use the standalone integrations.
3. **Activate your environment** – Optional, but a virtualenv keeps dependencies tidy.
4. **Launch the console** – Connect a device, then run:
   ```bash
   python -m phreak_v5
   ```
5. **Navigate with the keyboard** – Use the numeric shortcuts shown on screen. Press `h` for contextual help, `b` to go back, and `hidden` (or `Ctrl+H` when the `keyboard` package is installed) to surface the hidden operations menu.

Detailed menu walkthroughs live in [`docs/USAGE.md`](docs/USAGE.md).

## Feature Highlights

- **ADB operations** – Shell access, device profiling, smart file push, APK installs, OTA sideload, contact search, USB debugging enablement, and the brand-new diagnostic bundle collector that redacts sensitive identifiers before zipping evidence.
- **Fastboot operations** – Partition flashing/booting, bootloader lock control, automated backups/restores, vbmeta patching, and Magisk auto-root assistance.
- **MTK BootROM tooling** – Guided MediaTek bypass, BROM probing, and partition writes via `mtkclient` (install it separately and update `MTK` in `rich_console.py` if needed).
- **Hack Arsenal** – Wizards for vbmeta patching, BootROM bypass checks, firmware hunting, network unlock triage, and Magisk workflows.
- **Knowledge base** – In-console viewer for cheat sheets, carrier ticket templates, Kotlin telemetry samples, and all installation/usage docs.
- **Hidden menu** – Trigger with `hidden` or `Ctrl+H` to open advanced shell and system-wide fastboot backups.
- **Comprehensive logging** – Every command is journaled to `~/phreak_console.log.jsonl` for auditing. The log writer ships in `phreak_v5/presentation/rich_console.py` and runs even when optional integrations are absent.

## Knowledge Base & Artifacts

The `docs/` directory now ships with publish-ready collateral:

| Document | Description |
| -------- | ----------- |
| [`hidden_commands.md`](docs/hidden_commands.md) | Safe Motorola/Android dialer codes and diagnostic ADB/Fastboot probes. |
| [`carrier_ticket_template.md`](docs/carrier_ticket_template.md) | Copy/paste body for provisioning or carrier escalations. |
| [`android_sdk_sample.md`](docs/android_sdk_sample.md) | Kotlin telemetry collector skeleton for embedding in mobile apps. |
| [`INSTALLATION.md`](docs/INSTALLATION.md) | Host setup, dependency installation, and launch instructions. |
| [`USAGE.md`](docs/USAGE.md) | Menu tour, workflow explanations, and diagnostic bundle guidance. |

Access these references directly from the main menu via **Knowledge base library**. They also double as onboarding material for downstream teams.

## Optional integrations

The console does not import integrations automatically, but the repository hosts self-contained modules under `integrations/` for teams that need them.

### Mobile Device Management (MDM)

The `integrations/mdm` package wraps the open-source `hmdm-server` API with a light Python client:

- `config.py` exposes `MDM_BASE_URL`, `MDM_API_KEY`, and `MDM_TIMEOUT` via environment variables.
- `client.py` depends on `requests` and performs the REST calls.
- `server.py` provides a service wrapper that converts raw responses into dataclasses from `models.py`.
- `tasks.py` contains a simple polling loop suitable for cron-style syncs.
- `cli.py` delivers a Rich-powered, menu-driven shell for live investigations and forensic exports.

To experiment with the MDM integration:

```bash
export MDM_BASE_URL="http://localhost:8080/hmdm"
export MDM_API_KEY="example-token"
pip install requests
python -m integrations.mdm.server  # imports the service and ensures dependencies resolve
python -m integrations.mdm.cli     # launches the interactive dashboard
```

Keep integrations decoupled from the console unless you wire them in deliberately (for example, by importing `integrations.mdm.server.MDMService` inside a `phreak_v5` service).

For a forensic-grade walkthrough—including environment setup, action catalogue, and a sample transcript—see [`docs/MDM_FORENSIC_CLI.md`](docs/MDM_FORENSIC_CLI.md).

## Architecture Overview

The Rich-powered console layers command execution, logging, state management, and the menu renderer:

```mermaid
flowchart TD
    classDef core fill:#ff9999,color:#000,stroke:#ff6666
    classDef ops fill:#99ff99,color:#000,stroke:#66ff66
    classDef ui fill:#9999ff,color:#000,stroke:#6666ff

    subgraph Core["Core Components"]
        direction TB
        Exec["Execution Engine"]:::core
        Log["Logging System"]:::core
        State["State Manager"]:::core
    end

    subgraph Ops["Operations"]
        direction TB
        Basic["Basic Operations"]:::ops
        Adv["Advanced Modifications"]:::ops
        Diag["Diagnostics"]:::ops
    end

    subgraph UI["User Interface"]
        direction TB
        Menu["Menu System"]:::ui
        Display["Display & Input"]:::ui
    end

    Exec --> Basic
    Exec --> Adv
    Exec --> Diag

    Log --> State
    State --> Menu

    Menu --> Display
    Display --> Exec

    %% Legend
    subgraph Legend["Legend"]
        C1[Core Components]:::core
        O1[Operations]:::ops
        U1[UI Elements]:::ui
    end
```

### Command Execution

```python
def run(cmd, action="exec", shell=False, timeout=None, show_spinner=False, spinner_text=None):
    # Handles subprocess management, logging, spinner updates, and LAST status banner.
```

- Rich spinners and progress messaging keep long-running operations transparent.
- Logs are appended to `~/phreak_console.log.jsonl` for later auditing.
- Missing binaries and timeouts are surfaced in the UI without crashing the session.

### Device Detection

```python
def mode():
    if adb says "device": return "adb"
    if fastboot reports a device: return "fastboot"
```

- Automatically detects the current transport mode.
- Surfaces quick status in the UI banner.

### Operation Families

- **Basic operations** – Push, install, sideload, profile devices, capture logcat.
- **Advanced modifications** – vbmeta patching, Magisk flows, BootROM utilities.
- **Diagnostics** – Support bundle generator, contact search, network unlock assistant, and firmware hunting.

## Control Tower Blueprint

Looking toward the long-term PHREAK v5 design? The `phreak_v5` Python package converts the blueprint into runnable scaffolding:

- **Core layer (`phreak_v5.core`)** – Connection matrix, policy engine, command router, audit logging, pluggable secret vault.
- **Operator services (`phreak_v5.services`)** – Device graph orchestrator, forensic hub, firmware store, backup scheduler, heuristic diagnostics, and plugin runtime.
- **Presentation surfaces (`phreak_v5.presentation`)** – Stubs for curses control room, web cockpit exporter, automation API façade, and observability collector.
- **Orchestrator (`phreak_v5.PhreakControlTower`)** – High-level façade for registration, job dispatch, secrets, firmware ingestion, backups, and forensics.

This scaffolding is intentionally light on OEM-specific logic so you can grow the platform alongside the console experience.

## Contributing

1. Fork the repo and create a feature branch.
2. Run `python -m phreak_v5` to exercise changes (no GUI build step required).
3. Add tests or documentation as needed.
4. Submit a pull request with a summary of the changes and relevant diagnostics bundles when applicable.

Bugs, feature requests, and pull requests are welcome. When filing tickets, include the support bundle generated by the diagnostic collector to speed up triage.

<p align="center">
  <img src="https://i.postimg.cc/mP40MxSX/frp.png" width="350">
  <img src="https://i.postimg.cc/LnLcn4j2/mdm.png" width="350">
</p>
