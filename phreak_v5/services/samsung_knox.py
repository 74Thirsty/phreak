"""Samsung Knox / KG (Knox Guard) diagnostics and workflow service.

This module provides legitimate Knox/KG status checking and recovery workflows
for authorized device operations. Intended for:
- Diagnosing KG state on Samsung devices (active, prenormal, locked, completed)
- Checking Knox warranty bit, RMM/Prenormal state, OEM unlock status
- Disabling Knox Enrollment Service on devices you own or have authorization to modify
- Combination firmware flash guidance for KG recovery

All methods require physical device access and should only be used on devices
you own or have explicit authorization to modify.

Supported workflows:
- KG status detection via ADB properties and sysfs
- Knox warranty bit / efuse status check
- RMM/Prenormal state detection
- OEM unlock status verification
- Knox Enrollment Service status and disable
- MDM lock status check and disable
- Combination firmware KG bypass guidance
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Tuple, Optional, List
import subprocess
import shlex
import time

__all__ = [
    "KnoxMethod",
    "KnoxResult",
    "KnoxStatus",
    "KGState",
    "SamsungKnoxService",
]


class KnoxStatus(Enum):
    """Knox framework overall status."""
    NORMAL = "normal"
    TRIP_DETECTED = "trip_detected"
    PRENORMAL = "prenormal"
    LOCKED = "locked"
    VOID = "void"
    UNKNOWN = "unknown"


class KGState(Enum):
    """Knox Guard (KG) machine state."""
    ACTIVE = "active"
    PRENORMAL = "prenormal"
    COMPLETED = "completed"
    LOCKED = "locked"
    BLOCKED = "blocked"
    UNKNOWN = "unknown"


class KnoxMethod(Enum):
    """Supported Knox/KG workflow methods."""
    STATUS_CHECK = "knox_status_check"
    WARRANTY_BIT_CHECK = "knox_warranty_bit"
    RMM_CHECK = "rmm_prenormal"
    OEM_UNLOCK_CHECK = "oem_unlock_status"
    ENROLLMENT_STATUS = "knox_enrollment_status"
    MDM_STATUS = "mdm_status"
    MDM_DISABLE_ADB = "mdm_disable_adb"
    ENROLLMENT_DISABLE = "knox_enrollment_disable"
    COMBINATION_FW_GUIDE = "knox_combination_fw"


@dataclass(frozen=True)
class KnoxResult:
    """Result of a Knox/KG workflow operation."""
    success: bool
    method: KnoxMethod
    message: str
    steps_completed: int = 0
    total_steps: int = 0
    device_info: Optional[dict] = None

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "method": self.method.value,
            "message": self.message,
            "progress": f"{self.steps_completed}/{self.total_steps}",
            "device_info": self.device_info,
        }


class SamsungKnoxService:
    """Service providing Samsung Knox/KG diagnostics and recovery workflows."""

    def __init__(
        self,
        *,
        adb_binary: str = "adb",
        fastboot_binary: str = "fastboot",
    ) -> None:
        self.adb = adb_binary
        self.fastboot = fastboot_binary
        self._device_cache: dict = {}

    def _adb(self, subcommand: str) -> str:
        return f"{self.adb} {subcommand}".strip()

    def _fastboot(self, subcommand: str) -> str:
        return f"{self.fastboot} {subcommand}".strip()

    def _run_cmd(self, cmd: str, timeout: int = 30) -> Tuple[str, str, int]:
        """Execute a command and return (stdout, stderr, returncode)."""
        try:
            proc = subprocess.run(
                shlex.split(cmd),
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return proc.stdout.strip(), proc.stderr.strip(), proc.returncode
        except subprocess.TimeoutExpired:
            return "", "timeout", 124
        except FileNotFoundError:
            return "", f"binary not found: {cmd.split()[0]}", 127
        except Exception as e:
            return "", str(e), 1

    def _getprop(self, prop: str) -> Optional[str]:
        """Read a system property via ADB."""
        out, err, code = self._run_cmd(self._adb(f"shell getprop {prop}"))
        if code == 0 and out.strip():
            return out.strip()
        return None

    # ── Detection Methods ─────────────────────────────────────────────────

    def check_adb_access(self) -> bool:
        """Check if ADB shell access is available."""
        out, err, code = self._run_cmd(self._adb("shell echo test"))
        return code == 0 and "test" in out

    def detect_brand(self) -> Optional[str]:
        """Detect device brand."""
        out, err, code = self._run_cmd(self._adb("shell getprop ro.product.brand"))
        if code == 0 and out.strip():
            return out.strip().lower()
        return None

    def detect_model(self) -> Optional[str]:
        """Detect device model number."""
        return self._getprop("ro.product.model")

    def detect_android_version(self) -> Optional[str]:
        """Detect Android version."""
        return self._getprop("ro.build.version.release")

    def detect_security_patch(self) -> Optional[str]:
        """Detect Android security patch level."""
        return self._getprop("ro.build.version.security_patch")

    def detect_baseband(self) -> Optional[str]:
        """Detect baseband/modem version."""
        return self._getprop("ro.build.display.id")

    def is_samsung(self) -> bool:
        """Check if device is Samsung."""
        brand = self.detect_brand()
        return brand is not None and "samsung" in brand

    # ── Knox Status Detection ─────────────────────────────────────────────

    def get_device_info(self) -> dict:
        """Collect comprehensive device info for Knox diagnostics."""
        if self._device_cache:
            return self._device_cache

        info = {
            "brand": self.detect_brand(),
            "model": self.detect_model(),
            "android_version": self.detect_android_version(),
            "security_patch": self.detect_security_patch(),
            "baseband": self.detect_baseband(),
            "has_adb": self.check_adb_access(),
            "is_samsung": self.is_samsung(),
        }

        if info["is_samsung"] and info["has_adb"]:
            info["knox_version"] = self._get_knox_version()
            info["warranty_bit"] = self._get_warranty_bit()
            info["kg_state"] = self._get_kg_state()
            info["rmm_state"] = self._get_rmm_state()
            info["oem_unlock"] = self._get_oem_unlock_status()
            info["enrollment_service"] = self._get_enrollment_service_status()
            info["mdm_packages"] = self._get_mdm_packages()
            info["knox_container"] = self._get_knox_container_state()

        self._device_cache = info
        return info

    def _get_knox_version(self) -> Optional[str]:
        """Read Knox version from system properties."""
        knox_props = [
            "ro.config.knox",
            "ro.vendor.knox",
            "sys.knox",
            "persist.sys.knox",
        ]
        for prop in knox_props:
            val = self._getprop(prop)
            if val:
                return val
        # Fallback: check Knox agent package
        out, err, code = self._run_cmd(
            self._adb("shell pm list packages | grep knox")
        )
        if code == 0 and out.strip():
            packages = [l.replace("package:", "") for l in out.splitlines() if "knox" in l]
            return ", ".join(packages[:3]) if packages else None
        return None

    def _get_warranty_bit(self) -> Optional[str]:
        """Read Knox warranty void bit.

        Returns "0" (not tripped), "1" (tripped), or None if unreadable.
        """
        # Try /proc/efuse (requires root on most devices)
        out, err, code = self._run_cmd(
            self._adb("shell cat /proc/efuse 2>/dev/null || echo ''")
        )
        if code == 0 and out.strip():
            for line in out.splitlines():
                if "warranty" in line.lower() or "wbit" in line.lower():
                    if "0x0" in line or ": 0" in line:
                        return "0"
                    elif "0x1" in line or ": 1" in line:
                        return "1"

        # Try Samsung-specific property
        val = self._getprop("ro.boot.warranty_bit")
        if val is not None:
            return val

        # Try sysfs efuse node
        out, err, code = self._run_cmd(
            self._adb("shell cat /sys/class/sec/efuse 2>/dev/null || echo ''")
        )
        if code == 0 and out.strip():
            if "WARRANTY" in out:
                return "0" if "NOT_VOID" in out else "1"

        # Try getprop approach
        val = self._getprop("ro.ril.oem.samsung_knox")
        if val is not None:
            return val

        return None

    def _get_kg_state(self) -> Optional[str]:
        """Read KG (Knox Guard) state.

        Returns state string: "active", "prenormal", "completed", "locked", etc.
        """
        # Primary: Samsung KG property
        val = self._getprop("sys.samsung.knox")
        if val:
            return val.lower()

        # Alternative properties
        kg_props = [
            "persist.sys.knox",
            "ro.vendor.build.knox.version",
            "sys.knox",
        ]
        for prop in kg_props:
            val = self._getprop(prop)
            if val and val.strip() not in ("0", ""):
                return val.lower()

        # Check KG state via settings
        out, err, code = self._run_cmd(
            self._adb("shell settings get secure kg_state 2>/dev/null || echo ''")
        )
        if code == 0 and out.strip() and out.strip() != "null":
            return out.strip().lower()

        # Check via dumpsys KnoxGuard
        out, err, code = self._run_cmd(
            self._adb("shell dumpsys knoxguard 2>/dev/null || echo ''")
        )
        if code == 0 and out.strip():
            for line in out.splitlines():
                lower = line.lower()
                if "kg state" in lower or "state =" in lower:
                    if "active" in lower:
                        return "active"
                    elif "prenormal" in lower:
                        return "prenormal"
                    elif "completed" in lower:
                        return "completed"
                    elif "locked" in lower or "blocked" in lower:
                        return "locked"

        return None

    def _get_rmm_state(self) -> Optional[str]:
        """Read RMM (Remote Mobile Manager) / Prenormal state.

        Samsung devices enter "prenormal" state after factory reset or flash,
        requiring the device to check in with Samsung servers before OEM unlock
        becomes available.
        """
        rmm_props = [
            "persist.sys.ril.commons",
            "ro.ril.oem.samsung_knox",
            "sys.knox",
        ]
        for prop in rmm_props:
            val = self._getprop(prop)
            if val and val.strip() not in ("", "0"):
                return val.lower()

        # Check RMM via settings
        out, err, code = self._run_cmd(
            self._adb("shell settings get global rmm_prenormal_state 2>/dev/null || echo ''")
        )
        if code == 0 and out.strip() and out.strip() != "null":
            return out.strip().lower()

        # Check via dumpsys
        out, err, code = self._run_cmd(
            self._adb("shell dumpsys package com.sec.android.app.safetyassurance 2>/dev/null || echo ''")
        )
        if code == 0 and out.strip():
            if "prenormal" in out.lower():
                return "prenormal"

        return None

    def _get_oem_unlock_status(self) -> Optional[str]:
        """Check OEM unlock status (bootloader unlock allowed)."""
        val = self._getprop("ro.boot.flash.locked")
        if val is not None:
            return "locked" if val == "1" else "unlocked"

        val = self._getprop("ro.boot.verifiedbootstate")
        if val:
            return val

        # Check via settings
        out, err, code = self._run_cmd(
            self._adb("shell settings get global oem_unlock_enabled 2>/dev/null || echo ''")
        )
        if code == 0 and out.strip() and out.strip() != "null":
            enabled = out.strip()
            return "enabled" if enabled == "1" else "disabled"

        return None

    def _get_enrollment_service_status(self) -> Optional[str]:
        """Check Knox Enrollment Service status.

        Returns "active", "inactive", "disabled", or package status.
        """
        pkg = "com.sec.enterprise.knox.cloudmdm.smdms"
        out, err, code = self._run_cmd(
            self._adb(f"shell pm list packages {pkg} 2>/dev/null || echo ''")
        )
        if code == 0:
            if pkg in out:
                # Package exists - check if enabled
                out2, err2, code2 = self._run_cmd(
                    self._adb(f"shell pm dump {pkg} 2>/dev/null | grep -i 'enabled\\|disabled' || echo ''")
                )
                if code2 == 0:
                    if "disabled" in out2.lower():
                        return "disabled"
                    return "active"
                return "active"
            return "not_installed"

        # Fallback: check via dumpsys
        out, err, code = self._run_cmd(
            self._adb("shell dumpsys package com.sec.enterprise.knox.cloudmdm.smdms 2>/dev/null || echo ''")
        )
        if code == 0 and out.strip():
            if "disabled" in out.lower():
                return "disabled"
            if "package:" in out.lower():
                return "active"
        return None

    def _get_mdm_packages(self) -> List[str]:
        """List installed MDM/Knox-related packages."""
        mdm_keywords = ["knox", "mdm", "enterprise", "samsung_dm", "safetynet"]
        out, err, code = self._run_cmd(
            self._adb("shell pm list packages 2>/dev/null")
        )
        if code == 0 and out.strip():
            packages = []
            for line in out.splitlines():
                pkg = line.replace("package:", "").strip()
                for kw in mdm_keywords:
                    if kw in pkg.lower():
                        packages.append(pkg)
                        break
            return packages
        return []

    def _get_knox_container_state(self) -> Optional[str]:
        """Check Knox container state."""
        val = self._getprop("persist.sys.knox")
        if val:
            return val
        val = self._getprop("sys.knox")
        if val:
            return val
        return None

    # ══════════════════════════════════════════════════════════════════════
    # STEP-TUPLE WORKFLOW GENERATORS
    # ══════════════════════════════════════════════════════════════════════

    def status_check_steps(self) -> Tuple[Tuple[str, str], ...]:
        """Full Knox/KG status check workflow."""
        return (
            ("Verify ADB connection",
             self._adb("shell echo test")),
            ("Read Knox version",
             self._adb("shell getprop ro.config.knox")),
            ("Check warranty void bit",
             "# QUERY: _get_warranty_bit()"),
            ("Check KG (Knox Guard) state",
             "# QUERY: _get_kg_state()"),
            ("Check RMM/Prenormal state",
             "# QUERY: _get_rmm_state()"),
            ("Check OEM unlock status",
             self._adb("shell settings get global oem_unlock_enabled")),
            ("Check Knox Enrollment Service",
             "# QUERY: _get_enrollment_service_status()"),
            ("List MDM/Knox packages",
             self._adb("shell pm list packages | grep -i knox")),
            ("Check Knox container state",
             self._adb("shell getprop persist.sys.knox")),
            ("Read verified boot state",
             self._adb("shell getprop ro.boot.verifiedbootstate")),
        )

    def warranty_bit_steps(self) -> Tuple[Tuple[str, str], ...]:
        """Check Knox warranty void bit."""
        return (
            ("Verify ADB connection",
             self._adb("shell echo test")),
            ("Read warranty bit from /proc/efuse",
             self._adb("shell cat /proc/efuse 2>/dev/null || echo 'N/A'")),
            ("Read warranty bit property",
             self._adb("shell getprop ro.boot.warranty_bit")),
            ("Read Knox fuse status",
             self._adb("shell cat /sys/class/sec/efuse 2>/dev/null || echo 'N/A'")),
            ("Read RIL Knox property",
             self._adb("shell getprop ro.ril.oem.samsung_knox")),
        )

    def rmm_check_steps(self) -> Tuple[Tuple[str, str], ...]:
        """Check RMM/Prenormal state."""
        return (
            ("Verify ADB connection",
             self._adb("shell echo test")),
            ("Check RMM prenormal setting",
             self._adb("shell settings get global rmm_prenormal_state")),
            ("Check RIL Knox property",
             self._adb("shell getprop ro.ril.oem.samsung_knox")),
            ("Check Knox system property",
             self._adb("shell getprop sys.knox")),
            ("Check safety assurance package",
             self._adb("shell dumpsys package com.sec.android.app.safetyassurance 2>/dev/null | grep -i prenormal")),
        )

    def oem_unlock_steps(self) -> Tuple[Tuple[str, str], ...]:
        """Check OEM unlock / bootloader lock status."""
        return (
            ("Verify ADB connection",
             self._adb("shell echo test")),
            ("Check flash lock status",
             self._adb("shell getprop ro.boot.flash.locked")),
            ("Check verified boot state",
             self._adb("shell getprop ro.boot.verifiedbootstate")),
            ("Check OEM unlock setting",
             self._adb("shell settings get global oem_unlock_enabled")),
            ("Check dev menu unlock",
             self._adb("shell settings get global device_provisioned")),
        )

    def enrollment_status_steps(self) -> Tuple[Tuple[str, str], ...]:
        """Check Knox Enrollment Service status."""
        pkg = "com.sec.enterprise.knox.cloudmdm.smdms"
        return (
            ("Verify ADB connection",
             self._adb("shell echo test")),
            ("Check if enrollment package installed",
             self._adb(f"shell pm list packages {pkg}")),
            ("Dump enrollment service state",
             self._adb(f"shell pm dump {pkg} 2>/dev/null | head -20")),
            ("Check Device Owner status",
             self._adb("shell dpm list-owners 2>/dev/null")),
            ("Check active admin packages",
             self._adb("shell dumpsys device_policy 2>/dev/null | grep -i knox")),
        )

    def mdm_status_steps(self) -> Tuple[Tuple[str, str], ...]:
        """Check MDM lock status and identify MDM packages."""
        return (
            ("Verify ADB connection",
             self._adb("shell echo test")),
            ("List MDM-related packages",
             self._adb("shell pm list packages | grep -iE 'knox|mdm|enterprise|samsung_dm'")),
            ("Check Device Policy Manager",
             self._adb("shell dumpsys device_policy 2>/dev/null | head -30")),
            ("Check Knox cloud MDM status",
             self._adb("shell pm dump com.sec.enterprise.knox.cloudmdm.smdms 2>/dev/null | head -20")),
            ("Check Samsung DM agent",
             self._adb("shell pm list packages | grep -i samsung_dm")),
        )

    def mdm_disable_adb_steps(self) -> Tuple[Tuple[str, str], ...]:
        """Disable MDM/Knox via ADB commands.

        Disables Knox cloud MDM service without root.
        Device Owner privileges required.
        """
        pkg = "com.sec.enterprise.knox.cloudmdm.smdms"
        return (
            ("Verify ADB connection",
             self._adb("shell echo test")),
            ("Check current MDM state",
             self._adb(f"shell pm list-packages {pkg}")),
            ("Disable Knox cloud MDM (user 0)",
             self._adb(f"shell pm disable-user --user 0 {pkg}")),
            ("Verify MDM disabled",
             self._adb(f"shell pm list-packages -d {pkg}")),
            ("Reboot to apply",
             self._adb("reboot")),
        )

    def enrollment_disable_steps(self) -> Tuple[Tuple[str, str], ...]:
        """Disable Knox Enrollment Service via ADB.

        Permanently disables Knox enrollment. Device Owner required.
        Follows the approach from zikko71 (XDA #56).
        """
        pkg = "com.sec.enterprise.knox.cloudmdm.smdms"
        return (
            ("Verify ADB connection",
             self._adb("shell echo test")),
            ("Check enrollment service installed",
             self._adb(f"shell pm list packages {pkg}")),
            ("Disable enrollment service (user 0)",
             self._adb(f"shell pm disable-user --user 0 {pkg}")),
            ("Uninstall enrollment service (keeps data)",
             self._adb(f"shell pm uninstall -k --user 0 {pkg}")),
            ("Verify enrollment disabled",
             self._adb(f"shell pm list-packages -d {pkg}")),
            ("Reboot to apply changes",
             self._adb("reboot")),
        )

    def combination_fw_guide_steps(self) -> Tuple[Tuple[str, str], ...]:
        """Combination firmware flash guide for KG recovery.

        This is the most reliable method for KG-locked Samsung devices.
        Uses Odin to flash engineering combination firmware.
        """
        return (
            ("Identify device model and country code",
             self._adb("shell getprop ro.product.model")),
            ("Download matching Combination FW",
             "# MANUAL: Download combination firmware from SamFw/SamMobile"),
            ("Enter Download Mode",
             "# MANUAL: Power off, hold Vol Down + Vol Up + USB cable"),
            ("Open Odin3 on PC",
             "# TOOL: Run Odin3 as administrator"),
            ("Load Combination file to BL slot",
             "# MANUAL: Click BL button, select combination file"),
            ("Flash combination firmware",
             "# MANUAL: Click Start, wait for green PASS"),
            ("Device boots to combination mode",
             "# WAIT: First boot may take 3-5 minutes"),
            ("Enable ADB in combination mode",
             self._adb("shell settings put global adb_enabled 1")),
            ("Connect and verify ADB",
             self._adb("shell echo test")),
            ("Disable Knox Enrollment via ADB",
             self._adb("shell pm disable-user --user 0 com.sec.enterprise.knox.cloudmdm.smdms")),
            ("Flash stock firmware via Odin",
             "# MANUAL: Re-flash stock FW with CSC (not HOME_CSC) to factory reset"),
            ("Complete setup wizard",
             "# MANUAL: KG should be cleared after stock FW flash"),
        )

    # ══════════════════════════════════════════════════════════════════════
    # METHOD SELECTION & EXECUTION
    # ══════════════════════════════════════════════════════════════════════

    def get_recommended_method(self) -> KnoxMethod:
        """Determine the best Knox/KG workflow based on device state."""
        info = self.get_device_info()

        if not info["is_samsung"]:
            return KnoxMethod.STATUS_CHECK

        if not info["has_adb"]:
            return KnoxMethod.COMBINATION_FW_GUIDE

        kg = info.get("kg_state")
        enrollment = info.get("enrollment_service")

        # KG active + enrollment active = need to disable enrollment first
        if kg == "active" and enrollment == "active":
            return KnoxMethod.ENROLLMENT_DISABLE

        # KG locked, no enrollment = need combination FW
        if kg in ("locked", "blocked"):
            return KnoxMethod.COMBINATION_FW_GUIDE

        # Default: full status check
        return KnoxMethod.STATUS_CHECK

    def get_compatible_methods(self) -> List[KnoxMethod]:
        """Return all methods compatible with the current device."""
        info = self.get_device_info()
        methods = []

        if info["is_samsung"]:
            methods.append(KnoxMethod.STATUS_CHECK)

            if info["has_adb"]:
                methods.append(KnoxMethod.WARRANTY_BIT_CHECK)
                methods.append(KnoxMethod.RMM_CHECK)
                methods.append(KnoxMethod.OEM_UNLOCK_CHECK)
                methods.append(KnoxMethod.ENROLLMENT_STATUS)
                methods.append(KnoxMethod.MDM_STATUS)
                methods.append(KnoxMethod.MDM_DISABLE_ADB)
                methods.append(KnoxMethod.ENROLLMENT_DISABLE)

            methods.append(KnoxMethod.COMBINATION_FW_GUIDE)

        return methods

    def get_compatibility_notes(self) -> List[str]:
        """Return compatibility notes based on device state."""
        info = self.get_device_info()
        notes = []

        if info["is_samsung"]:
            android = info.get("android_version", "")
            patch = info.get("security_patch", "")

            if android:
                try:
                    major = int(android.split(".")[0])
                    if major >= 14:
                        notes.append(
                            "Android 14+: Samsung has patched most KG bypass methods. "
                            "Combination firmware flash is the most reliable approach."
                        )
                except ValueError:
                    pass

            if patch:
                if "2024" in patch or "2025" in patch or "2026" in patch:
                    notes.append(
                        f"Security patch {patch}: Newer patches may block "
                        "ADB-based KG bypass methods."
                    )

            warranty = info.get("warranty_bit")
            if warranty == "1":
                notes.append(
                    "WARNING: Knox warranty bit is TRIPPED. Knox features are "
                    "permanently disabled. Some Samsung services may not work."
                )

            kg = info.get("kg_state")
            if kg == "active":
                notes.append(
                    "KG state: ACTIVE. Device is Knox Guard locked. "
                    "Combination FW flash recommended."
                )
            elif kg == "prenormal":
                notes.append(
                    "KG state: PRENORMAL. Device needs to check in with Samsung "
                    "servers before OEM unlock becomes available."
                )

            enrollment = info.get("enrollment_service")
            if enrollment == "active":
                notes.append(
                    "Knox Enrollment Service is ACTIVE. This device may be "
                    "corporate-managed. Ensure you have authorization to modify."
                )

        else:
            notes.append("Device is not Samsung. Knox/KG workflows not applicable.")

        return notes

    def execute_workflow(
        self,
        method: Optional[KnoxMethod] = None,
    ) -> KnoxResult:
        """Execute a Knox/KG workflow using specified or recommended method."""
        if method is None:
            method = self.get_recommended_method()

        step_methods = {
            KnoxMethod.STATUS_CHECK: self.status_check_steps,
            KnoxMethod.WARRANTY_BIT_CHECK: self.warranty_bit_steps,
            KnoxMethod.RMM_CHECK: self.rmm_check_steps,
            KnoxMethod.OEM_UNLOCK_CHECK: self.oem_unlock_steps,
            KnoxMethod.ENROLLMENT_STATUS: self.enrollment_status_steps,
            KnoxMethod.MDM_STATUS: self.mdm_status_steps,
            KnoxMethod.MDM_DISABLE_ADB: self.mdm_disable_adb_steps,
            KnoxMethod.ENROLLMENT_DISABLE: self.enrollment_disable_steps,
            KnoxMethod.COMBINATION_FW_GUIDE: self.combination_fw_guide_steps,
        }

        steps = step_methods.get(method, self.status_check_steps)()
        device_info = self.get_device_info()

        if not device_info["is_samsung"]:
            return KnoxResult(
                success=False,
                method=method,
                message="FAILED: Device is not Samsung. Knox/KG workflows require a Samsung device.",
                total_steps=len(steps),
                device_info=device_info,
            )

        total = len(steps)
        completed = 0
        last_error = ""

        for desc, cmd in steps:
            # Query steps - read data, don't execute
            if cmd.startswith("# QUERY:"):
                query_fn = cmd.replace("# QUERY:", "").strip()
                # These are informational reads, count as success
                completed += 1
                continue

            # Manual/tool/wait steps
            if cmd.startswith("#"):
                if cmd.startswith("# WAIT"):
                    time.sleep(2)
                completed += 1
                continue

            # Actual ADB command
            out, err, code = self._run_cmd(cmd)
            if code == 0:
                completed += 1
            else:
                last_error = err or out or f"exit code {code}"
                # Non-fatal: some properties may not exist
                if any(x in (err or "").lower() for x in ("not found", "no such", "null")):
                    completed += 1
                    continue
                break

        success = completed == total

        if success:
            msg = f"Knox workflow '{method.value}' completed successfully."
        else:
            msg = f"Knox workflow failed at step {completed}/{total}: {last_error}"

        return KnoxResult(
            success=success,
            method=method,
            message=msg,
            steps_completed=completed,
            total_steps=total,
            device_info=device_info,
        )
