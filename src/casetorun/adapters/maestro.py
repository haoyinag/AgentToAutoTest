"""Maestro CLI adapter for Android UI automation."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from casetorun.adapters.base import TestAdapter
from casetorun.core.models import (
    AcceptanceCriterion,
    EvidenceItem,
    EvidenceType,
    ExecutionAttempt,
    PreflightCheck,
    PreflightResult,
    ScriptBinding,
    TestStatus,
)
from casetorun.evidence.store import EvidenceStore


class MaestroAdapter(TestAdapter):
    """Executes Maestro YAML flows against a connected Android emulator or device."""

    name = "maestro"

    def preflight(self) -> PreflightResult:
        checks: list[PreflightCheck] = []

        maestro_bin = shutil.which("maestro")
        checks.append(
            PreflightCheck(
                name="maestro_cli",
                passed=maestro_bin is not None,
                message=f"Found maestro at {maestro_bin}" if maestro_bin else "maestro CLI not found on PATH.",
            )
        )

        adb_bin = shutil.which("adb")
        checks.append(
            PreflightCheck(
                name="adb_cli",
                passed=adb_bin is not None,
                message=f"Found adb at {adb_bin}" if adb_bin else "adb not found on PATH.",
            )
        )

        devices = self._list_android_devices(adb_bin) if adb_bin else []
        checks.append(
            PreflightCheck(
                name="android_device",
                passed=len(devices) > 0,
                message=(
                    f"Connected Android devices: {', '.join(devices)}"
                    if devices
                    else "No online Android emulator/device found via 'adb devices'."
                ),
            )
        )

        return PreflightResult(
            adapter=self.name,
            passed=all(c.passed for c in checks),
            checks=checks,
        )

    def device_info(self) -> dict[str, Any]:
        adb_bin = shutil.which("adb")
        devices = self._list_android_devices(adb_bin) if adb_bin else []
        return {
            "platform": "android",
            "maestro_bin": shutil.which("maestro"),
            "adb_bin": adb_bin,
            "devices": devices,
        }

    def execute(
        self,
        binding: ScriptBinding,
        ac: AcceptanceCriterion,
        script_file: Path,
        run_dir: Path,
        attempt_dir: Path,
        attempt_number: int,
        evidence_store: EvidenceStore,
    ) -> ExecutionAttempt:
        started = datetime.now(UTC)
        t0 = time.monotonic()
        maestro_bin = shutil.which("maestro")

        if not maestro_bin:
            finished = datetime.now(UTC)
            return ExecutionAttempt(
                attempt_number=attempt_number,
                adapter=self.name,
                script_path=str(script_file),
                started_at=started,
                finished_at=finished,
                duration_ms=int((time.monotonic() - t0) * 1000),
                raw_status=TestStatus.BLOCKED,
                error_message="maestro CLI is not available on PATH.",
            )

        debug_dir = attempt_dir / "maestro_debug"
        debug_dir.mkdir(parents=True, exist_ok=True)

        cmd = [maestro_bin, "test", "--debug-output", str(debug_dir), str(script_file)]
        env = os.environ.copy()
        env.update(binding.env_vars)

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=binding.timeout_seconds,
                env=env,
            )
            exit_code = proc.returncode
            combined_log = f"$ {' '.join(cmd)}\n\n--- STDOUT ---\n{proc.stdout}\n\n--- STDERR ---\n{proc.stderr}\n"
            raw_status, summary, err_msg = self._classify_result(exit_code, proc.stdout, proc.stderr)
        except subprocess.TimeoutExpired as exc:
            exit_code = -1
            stdout_str = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            stderr_str = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
            combined_log = f"$ {' '.join(cmd)}\n\nTIMEOUT after {binding.timeout_seconds}s\n{stdout_str}\n{stderr_str}"
            raw_status = TestStatus.ERROR
            summary = f"Maestro execution timed out after {binding.timeout_seconds}s."
            err_msg = summary
        except OSError as exc:
            exit_code = -1
            combined_log = f"$ {' '.join(cmd)}\n\nOS ERROR: {exc}\n"
            raw_status = TestStatus.BLOCKED
            summary = f"Failed to launch maestro: {exc}"
            err_msg = summary

        finished = datetime.now(UTC)
        duration_ms = int((time.monotonic() - t0) * 1000)

        evidence: list[EvidenceItem] = [
            evidence_store.write_text_evidence(
                run_dir=run_dir,
                attempt_dir=attempt_dir,
                filename="maestro.log",
                content=combined_log,
                evidence_type=EvidenceType.LOG,
                description="Redacted Maestro stdout/stderr execution log",
            )
        ]

        # Collect any screenshots Maestro saved into debug_dir
        for png in sorted(debug_dir.rglob("*.png")):
            if png.is_file() and png.stat().st_size > 0:
                evidence.append(
                    evidence_store.register_file(
                        run_dir=run_dir,
                        file_path=png,
                        evidence_type=EvidenceType.SCREENSHOT,
                        description=f"Maestro screenshot: {png.name}",
                    )
                )

        return ExecutionAttempt(
            attempt_number=attempt_number,
            adapter=self.name,
            script_path=str(script_file),
            started_at=started,
            finished_at=finished,
            duration_ms=duration_ms,
            raw_status=raw_status,
            exit_code=exit_code,
            summary=summary,
            expected_value=ac.expected or None,
            error_message=err_msg,
            evidence=evidence,
        )

    @staticmethod
    def _classify_result(
        exit_code: int, stdout: str, stderr: str
    ) -> tuple[TestStatus, str, str | None]:
        if exit_code == 0:
            return TestStatus.PASS, "Maestro flow completed successfully.", None

        text = f"{stdout}\n{stderr}".lower()
        if any(k in text for k in ("no devices", "device offline", "adb", "unable to connect")):
            return TestStatus.BLOCKED, "Android device/environment unavailable during Maestro run.", text[:400]
        if any(k in text for k in ("syntax", "yaml", "unknown command", "invalid flow", "parse")):
            return TestStatus.ERROR, "Maestro script syntax or command error.", text[:400]
        if any(k in text for k in ("assertion", "not visible", "failed", "element not found")):
            return TestStatus.FAIL, "Maestro assertion failed on target app.", text[:400]
        return TestStatus.ERROR, f"Maestro exited with non-zero code {exit_code}.", text[:400]

    @staticmethod
    def _list_android_devices(adb_bin: str | None) -> list[str]:
        if not adb_bin:
            return []
        try:
            proc = subprocess.run(
                [adb_bin, "devices"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired):
            return []

        devices: list[str] = []
        for line in proc.stdout.splitlines()[1:]:
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1] == "device":
                devices.append(parts[0])
        return devices
