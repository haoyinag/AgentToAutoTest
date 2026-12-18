# Android + Maestro Quickstart Guide

CaseToRun v0.1 includes a native `MaestroAdapter` for Android emulators and physical devices.

## Prerequisites

1. **Android Platform Tools (`adb`)** installed and available on `PATH`.
2. **Maestro CLI (`maestro`)** installed (`maestro --version` succeeds).
3. An Android emulator or USB-debugging device visible in `adb devices`.
4. A target Android / React Native APK installed on the device (for example, any open-source sample app such as the official React Native / Expo sample or Android Sunflower / Wikipedia sample app).

## Workflow

1. **Preflight check**:
   ```bash
   casetorun preflight --adapter maestro
   ```
   Verifies `maestro`, `adb`, and at least one `device` in `online` state.

2. **Import your test cases**:
   ```bash
   casetorun import path/to/your_cases.xmind --out .casetorun/cases.json
   ```

3. **Generate or review Maestro YAML flows** (using your own Claude Code / Codex session via `casetorun init-agent`, or manually):
   - Place flows under `.casetorun/flows/`
   - Bind each Acceptance Criterion (`ac_id`) in `.casetorun/bindings.json`
   - Ensure every flow contains explicit assertions (`assertVisible`, `assertNotVisible`, etc.)

4. **Static Policy Check**:
   ```bash
   casetorun check --cases .casetorun/cases.json --bindings .casetorun/bindings.json
   ```

5. **Execute deterministically (zero AI required)**:
   ```bash
   casetorun run --cases .casetorun/cases.json --bindings .casetorun/bindings.json --adapter maestro
   ```

6. **Inspect evidence & report**:
   Open `.casetorun/runs/<run_id>/report.html` in any browser.
