#!/usr/bin/env python3
"""Pre-flight validation suite for twrp_device_motorola_eqe and its CI workflow."""

from __future__ import annotations

import ast
import pathlib
import re
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET


REPO = pathlib.Path(__file__).resolve().parent.parent
RECOVERY_ROOT = REPO / "recovery" / "root"

EM_AARCH64 = 183
ET_DYN = 3
ET_EXEC = 2

# Services provided by AOSP/TWRP base build rather than recovery/root prebuilts
BUILT_BY_TWRP_SERVICES = {
    "adbd",
    "boot-hal-1-2",
    "charger",
    "keystore",
    "keystore_auth",
    "logd",
    "recovery",
    "usbd",
    "qseecomd",
    "android.hardware.gatekeeper@1.0-service",
    "android.hardware.gatekeeper@1.0-service-qti",
    "android.hardware.gatekeeper-service-qti",
    "android.hardware.keymaster@3.0-service",
    "android.hardware.keymaster@3.0-service-qti",
    "android.hardware.keymaster@4.0-service",
    "android.hardware.keymaster@4.0-service-qti",
    "android.hardware.keymaster@4.1-service",
    "android.hardware.keymaster@4.1-service-qti",
    "android.hardware.keymaster@4.1-service.citadel",
    "android.hardware.security.keymint-service-qti",
}


def parse_make_vars(path: pathlib.Path) -> dict[str, str]:
    """Extract simple Makefile variable assignments (supporting line continuations)."""
    raw_lines = path.read_text().splitlines()
    joined: list[str] = []
    buf = ""
    for line in raw_lines:
        stripped = line.rstrip()
        if buf:
            buf += " " + stripped.lstrip()
        else:
            buf = stripped
        if buf.endswith("\\"):
            buf = buf[:-1].rstrip()
        else:
            joined.append(buf)
            buf = ""
    if buf:
        joined.append(buf)

    vars_map: dict[str, str] = {}
    for line in joined:
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_]+)\s*(:=|\+=|\?=|=)\s*(.*)$", s)
        if not m:
            continue
        key, op, val = m.group(1), m.group(2), m.group(3).strip()
        if op == "+=":
            prev = vars_map.get(key, "")
            vars_map[key] = f"{prev} {val}".strip() if prev else val
        elif op == "?=":
            vars_map.setdefault(key, val)
        else:
            vars_map[key] = val
    return vars_map


def check_makefiles(errors: list[str]) -> tuple[dict[str, str], dict[str, str]]:
    """Validate BoardConfig.mk, device.mk, twrp_eqe.mk, AndroidProducts.mk, and Android.mk."""
    required_files = [
        "Android.mk",
        "AndroidProducts.mk",
        "BoardConfig.mk",
        "device.mk",
        "twrp_eqe.mk",
        "system.prop",
    ]
    for rel in required_files:
        if not (REPO / rel).is_file():
            errors.append(f"Missing required device tree file: {rel}")

    board = parse_make_vars(REPO / "BoardConfig.mk")
    device = parse_make_vars(REPO / "device.mk")
    twrp_mk = parse_make_vars(REPO / "twrp_eqe.mk")
    products_mk = parse_make_vars(REPO / "AndroidProducts.mk")

    if board.get("DEVICE_PATH") != "device/motorola/eqe":
        errors.append(f"BoardConfig.mk DEVICE_PATH={board.get('DEVICE_PATH')!r} != 'device/motorola/eqe'")

    # AndroidProducts.mk & twrp_eqe.mk alignment
    prod_name = twrp_mk.get("PRODUCT_NAME")
    prod_device = twrp_mk.get("PRODUCT_DEVICE")
    if prod_name != "twrp_eqe":
        errors.append(f"twrp_eqe.mk PRODUCT_NAME={prod_name!r} != 'twrp_eqe'")
    if prod_device != "eqe":
        errors.append(f"twrp_eqe.mk PRODUCT_DEVICE={prod_device!r} != 'eqe'")

    pmf = products_mk.get("PRODUCT_MAKEFILES", "")
    if "twrp_eqe.mk" not in pmf:
        errors.append("AndroidProducts.mk PRODUCT_MAKEFILES does not reference twrp_eqe.mk")

    choices = products_mk.get("COMMON_LUNCH_CHOICES", "").split()
    if not choices:
        errors.append("AndroidProducts.mk COMMON_LUNCH_CHOICES is empty")
    for ch in choices:
        if not re.match(rf"^{re.escape(prod_name or 'twrp_eqe')}-[a-z0-9_]+-(user|userdebug|eng)$", ch):
            errors.append(f"Invalid twrp-14.1 lunch choice format (expected <product>-<release>-<variant>): {ch}")

    twrp_txt = (REPO / "twrp_eqe.mk").read_text()
    for needed_inherit in ("device/motorola/eqe/device.mk", "vendor/twrp/config/common.mk"):
        if needed_inherit not in twrp_txt:
            errors.append(f"twrp_eqe.mk does not inherit {needed_inherit}")

    # GKI header v4 & recovery image settings
    expected_board = {
        "TARGET_ARCH": "arm64",
        "TARGET_NO_KERNEL": "true",
        "BOARD_EXCLUDE_KERNEL_FROM_RECOVERY_IMAGE": "true",
        "BOARD_USES_GENERIC_KERNEL_IMAGE": "true",
        "BOARD_BOOT_HEADER_VERSION": "4",
        "BOARD_KERNEL_PAGESIZE": "4096",
        "BOARD_RAMDISK_USE_LZ4": "true",
        "BOARD_RECOVERYIMAGE_PARTITION_SIZE": "134217728",
        "TW_INCLUDE_CRYPTO": "true",
        "TW_INCLUDE_CRYPTO_FBE": "true",
        "TW_INCLUDE_FBE_METADATA_DECRYPT": "true",
        "TW_USE_FSCRYPT_POLICY": "2",
    }
    for k, v in expected_board.items():
        if board.get(k) != v:
            errors.append(f"BoardConfig.mk {k}={board.get(k)!r} != {v!r}")

    if "TW_DEVICE_VERSION" not in board or not board.get("TW_DEVICE_VERSION"):
        errors.append("BoardConfig.mk TW_DEVICE_VERSION is empty")
    if board.get("TW_MAX_BRIGHTNESS") != "16128":
        errors.append(f"BoardConfig.mk TW_MAX_BRIGHTNESS={board.get('TW_MAX_BRIGHTNESS')!r} != '16128'")
    if board.get("TW_FRAMERATE") != "144":
        errors.append(f"BoardConfig.mk TW_FRAMERATE={board.get('TW_FRAMERATE')!r} != '144'")
    if not board.get("TW_CUSTOM_CPU_TEMP_PATH"):
        errors.append("BoardConfig.mk missing TW_CUSTOM_CPU_TEMP_PATH")
    if board.get("TW_NO_HAPTICS") != "true":
        errors.append(f"BoardConfig.mk TW_NO_HAPTICS={board.get('TW_NO_HAPTICS')!r} != 'true'")
    if "--os_version" not in board.get("BOARD_MKBOOTIMG_ARGS", ""):
        errors.append("BoardConfig.mk BOARD_MKBOOTIMG_ARGS missing --os_version")

    if "BOARD_INCLUDE_RECOVERY_DTBO" in board:
        errors.append(
            "BoardConfig.mk defines BOARD_INCLUDE_RECOVERY_DTBO; Makefile uses ifdef and passes empty --recovery_dtbo"
        )

    if board.get("PLATFORM_VERSION") != board.get("PLATFORM_VERSION_LAST_STABLE"):
        errors.append(
            f"BoardConfig.mk PLATFORM_VERSION ({board.get('PLATFORM_VERSION')}) != "
            f"PLATFORM_VERSION_LAST_STABLE ({board.get('PLATFORM_VERSION_LAST_STABLE')})"
        )

    try:
        super_sz = int(board["BOARD_SUPER_PARTITION_SIZE"])
        group_sz = int(board["BOARD_MOT_DP_GROUP_SIZE"])
        if group_sz > super_sz:
            errors.append(f"BOARD_MOT_DP_GROUP_SIZE ({group_sz}) exceeds BOARD_SUPER_PARTITION_SIZE ({super_sz})")
    except (KeyError, ValueError) as exc:
        errors.append(f"Invalid super partition sizes in BoardConfig.mk: {exc}")

    # device.mk checks
    for k in ("ENABLE_VIRTUAL_AB", "AB_OTA_UPDATER", "PRODUCT_USE_DYNAMIC_PARTITIONS", "PRODUCT_BUILD_RECOVERY_IMAGE"):
        if device.get(k) != "true":
            errors.append(f"device.mk {k}={device.get(k)!r} != 'true'")
    if "recovery" not in device.get("AB_OTA_PARTITIONS", "").split():
        errors.append("device.mk AB_OTA_PARTITIONS missing 'recovery'")

    # Fstab path references
    for label, val in [("BoardConfig.mk", board.get("TARGET_RECOVERY_FSTAB", "")), ("device.mk", device.get("TARGET_RECOVERY_FSTAB", ""))]:
        rel = val.replace("$(DEVICE_PATH)", "device/motorola/eqe").replace("$(LOCAL_PATH)", "device/motorola/eqe")
        if not rel.startswith("device/motorola/eqe/"):
            errors.append(f"{label} TARGET_RECOVERY_FSTAB unexpected path: {val}")
        else:
            fpath = REPO / rel.removeprefix("device/motorola/eqe/")
            if not fpath.is_file():
                errors.append(f"{label} TARGET_RECOVERY_FSTAB missing file: {fpath}")

    return board, device


def check_system_prop(board: dict[str, str], errors: list[str]) -> None:
    """Validate system.prop syntax, uniqueness, and version/patch alignment."""
    props: dict[str, str] = {}
    for ln, raw in enumerate((REPO / "system.prop").read_text().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            errors.append(f"system.prop:{ln}: invalid property line (missing '='): {line}")
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if k in props:
            errors.append(f"system.prop:{ln}: duplicate property {k!r}")
        props[k] = v

    pairs = [
        ("ro.build.version.release", board.get("PLATFORM_VERSION_LAST_STABLE")),
        ("ro.build.version.release_or_codename", board.get("PLATFORM_VERSION")),
        ("ro.build.version.security_patch", board.get("PLATFORM_SECURITY_PATCH")),
        ("ro.vendor.build.security_patch", board.get("VENDOR_SECURITY_PATCH")),
    ]
    for prop_key, board_val in pairs:
        if props.get(prop_key) != board_val:
            errors.append(
                f"system.prop {prop_key}={props.get(prop_key)!r} != BoardConfig.mk value {board_val!r}"
            )

    for forbidden in ("ro.build.type", "ro.debuggable", "ro.secure", "ro.adb.secure"):
        if forbidden in props:
            errors.append(f"system.prop must not override {forbidden!r} (causes duplicate sysprop with -user/-eng)")

    for usb_key in ("ro.recovery.usb.vid", "ro.recovery.usb.adb.pid", "ro.recovery.usb.fastboot.pid"):
        if not props.get(usb_key):
            errors.append(f"system.prop missing {usb_key!r} required for recovery ADB/fastbootd USB configfs")


def check_fstab_and_flags(errors: list[str]) -> None:
    """Validate recovery.fstab and twrp.flags structure and required entries."""
    fstab = RECOVERY_ROOT / "system" / "etc" / "recovery.fstab"
    flags = RECOVERY_ROOT / "system" / "etc" / "twrp.flags"
    if not fstab.is_file():
        errors.append("Missing recovery/root/system/etc/recovery.fstab")
        return
    if not flags.is_file():
        errors.append("Missing recovery/root/system/etc/twrp.flags")
        return

    mounts: dict[str, list[list[str]]] = {}
    for ln, raw in enumerate(fstab.read_text().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        cols = line.split()
        if len(cols) < 5:
            errors.append(f"recovery.fstab:{ln}: expected >=5 columns, got {len(cols)}: {line}")
            continue
        mounts.setdefault(cols[1], []).append(cols)

    for req in (
        "/system",
        "/system_ext",
        "/product",
        "/my_product",
        "/my_stock",
        "/my_heytap",
        "/my_region",
        "/my_bigball",
        "/my_carrier",
        "/my_manifest",
        "/odm",
        "/odm_dlkm",
        "/vendor",
        "/vendor_dlkm",
        "/system_dlkm",
        "/metadata",
        "/data",
        "/misc",
    ):
        if req not in mounts:
            errors.append(f"recovery.fstab missing mount point {req}")

    for dyn in (
        "/system",
        "/system_ext",
        "/product",
        "/my_product",
        "/my_stock",
        "/my_heytap",
        "/my_region",
        "/my_bigball",
        "/my_carrier",
        "/my_manifest",
        "/my_engineering",
        "/my_preload",
        "/my_company",
        "/odm",
        "/odm_dlkm",
        "/vendor",
        "/vendor_dlkm",
        "/system_dlkm",
    ):
        for cols in mounts.get(dyn, []):
            if "logical" not in cols[4]:
                errors.append(f"recovery.fstab dynamic partition {dyn} missing 'logical' flag")

    data_entries = mounts.get("/data", [])
    if not data_entries:
        errors.append("recovery.fstab missing /data")
    else:
        data_flags = data_entries[0][4]
        for token in ("fileencryption=", "metadata_encryption=", "wrappedkey", "keydirectory=/metadata/vold/metadata_encryption"):
            if token not in data_flags:
                errors.append(f"recovery.fstab /data missing {token!r}")

    flag_mounts: set[str] = set()
    for ln, raw in enumerate(flags.read_text().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        cols = line.split()
        if len(cols) < 4:
            errors.append(f"twrp.flags:{ln}: expected >=4 columns, got {len(cols)}: {line}")
            continue
        flag_mounts.add(cols[0])
    for req in ("/boot", "/init_boot", "/vendor_boot", "/recovery", "/dtbo", "/vbmeta", "/metadata", "/misc"):
        if req not in flag_mounts:
            errors.append(f"twrp.flags missing partition {req}")


def check_scripts_and_rc(errors: list[str]) -> None:
    """Validate shell scripts, executable bits, init .rc imports/services/insmods, and XMLs."""
    for sh in sorted(RECOVERY_ROOT.rglob("*.sh")):
        mode = sh.stat().st_mode
        if (mode & 0o111) == 0:
            errors.append(f"Script lacks executable bit: {sh.relative_to(REPO)} ({oct(mode)})")
        res = subprocess.run(["sh", "-n", str(sh)], capture_output=True, text=True)
        if res.returncode != 0:
            errors.append(f"Shell syntax error in {sh.relative_to(REPO)}: {res.stderr.strip()}")

    prep = (RECOVERY_ROOT / "system" / "bin" / "prepdecrypt.sh").read_text()
    if "/dev/block/mapper/vendor" not in prep:
        errors.append("prepdecrypt.sh missing /dev/block/mapper/vendor lookup")
    if '"$venpatchlevel" = "$venpatchlevel_device"' not in prep:
        errors.append("prepdecrypt.sh missing venpatchlevel_device comparison fix")
    if "ro.system.build.version.release" not in prep or '[ -n "$sdkver" ]' not in prep:
        errors.append("prepdecrypt.sh missing port ROM fallback or empty sdkver guard")

    usb_rc = (RECOVERY_ROOT / "init.recovery.usb.rc").read_text()
    if "on fs && property:ro.debuggable=0" not in usb_rc:
        errors.append("init.recovery.usb.rc missing 'on fs && property:ro.debuggable=0' ADB start trigger")

    qdec = (RECOVERY_ROOT / "init.recovery.qcom_decrypt.rc").read_text()
    if "start keymint-qti" not in qdec:
        errors.append("init.recovery.qcom_decrypt.rc missing 'start keymint-qti'")
    if "init.recovery.services.qcom_decrypt.rc" in qdec:
        errors.append("init.recovery.qcom_decrypt.rc still imports stale init.recovery.services.qcom_decrypt.rc")
    qcom_rc = (RECOVERY_ROOT / "init.recovery.qcom.rc").read_text()
    if "bootstrap/linker64" not in qcom_rc:
        errors.append("init.recovery.qcom.rc missing /system/bin/bootstrap/linker64 symlink setup")
    if qcom_rc.find("panel_event_notifier.ko") < 0 or qcom_rc.find("panel_event_notifier.ko") > qcom_rc.find("goodix_brl_mmi.ko"):
        errors.append("init.recovery.qcom.rc must insmod panel_event_notifier.ko before goodix_brl_mmi.ko")
    for req_etc in (
        "system/etc/vintf/manifest.xml",
        "system/etc/task_profiles.json",
        "vendor/etc/vintf/manifest/android.hardware.boot@1.2.xml",
        "vendor_dlkm/lib/modules/panel_event_notifier.ko",
    ):
        if not (RECOVERY_ROOT / req_etc).is_file():
            errors.append(f"Missing required recovery/root file: {req_etc}")

    # Parse .rc files
    defined_services: set[str] = set()
    for rc in sorted(RECOVERY_ROOT.rglob("*.rc")):
        for line in rc.read_text(errors="ignore").splitlines():
            m = re.match(r"^\s*service\s+(\S+)\s+(/\S+)", line)
            if m:
                defined_services.add(m.group(1))

    for rc in sorted(RECOVERY_ROOT.rglob("*.rc")):
        rel_rc = rc.relative_to(REPO)
        is_top_eqe = rc.name in ("init.recovery.eqe_decrypt.rc", "init.recovery.qcom.rc")
        for ln, line in enumerate(rc.read_text(errors="ignore").splitlines(), 1):
            m_imp = re.match(r"^\s*import\s+(/\S+)", line)
            if m_imp:
                target = RECOVERY_ROOT / m_imp.group(1).lstrip("/")
                if not target.is_file():
                    errors.append(f"{rel_rc}:{ln}: imported file missing in recovery/root: {m_imp.group(1)}")

            m_ins = re.match(r"^\s*insmod\s+(/\S+)", line)
            if m_ins:
                mod = m_ins.group(1)
                target = RECOVERY_ROOT / mod.lstrip("/")
                if not mod.endswith(".ko"):
                    errors.append(f"{rel_rc}:{ln}: insmod target is not a .ko module: {mod}")
                elif not target.is_file():
                    errors.append(f"{rel_rc}:{ln}: insmod module missing in recovery/root: {mod}")

            m_svc = re.match(r"^\s*service\s+\S+\s+(/\S+)", line)
            if m_svc and is_top_eqe:
                bin_rel = m_svc.group(1).lstrip("/")
                target = RECOVERY_ROOT / bin_rel
                if not target.is_file():
                    errors.append(f"{rel_rc}:{ln}: service binary missing in recovery/root: /{bin_rel}")

            m_start = re.match(r"^\s*start\s+(\S+)", line)
            if m_start:
                svc = m_start.group(1)
                if svc not in defined_services and svc not in BUILT_BY_TWRP_SERVICES:
                    errors.append(f"{rel_rc}:{ln}: start references undefined service {svc!r}")

    # Validate runatboot.sh insmod paths too
    runatboot = RECOVERY_ROOT / "vendor" / "bin" / "runatboot.sh"
    for ln, line in enumerate(runatboot.read_text().splitlines(), 1):
        s = line.strip()
        if s.startswith("#"):
            continue
        m = re.search(r"insmod\s+(/\S+)", s)
        if m:
            mod = m.group(1)
            target = RECOVERY_ROOT / mod.lstrip("/")
            if not mod.endswith(".ko") or not target.is_file():
                errors.append(f"runatboot.sh:{ln}: missing or invalid insmod module {mod}")

    # Validate XML files
    for xml_path in sorted(RECOVERY_ROOT.rglob("*.xml")):
        try:
            ET.parse(xml_path)
        except ET.ParseError as exc:
            errors.append(f"Invalid XML {xml_path.relative_to(REPO)}: {exc}")


def check_prebuilt_elfs(errors: list[str]) -> None:
    """Validate prebuilt ELF headers (ARM64) and executable permissions."""
    required_bins = [
        "vendor/bin/hw/android.hardware.gatekeeper@1.0-service-qti",
        "vendor/bin/hw/android.hardware.security.keymint-service-qti",
        "vendor/bin/hw/android.hardware.health-service.qti",
        "vendor/bin/weaver-aidl-probe",
        "vendor/bin/qseecomd",
        "vendor/bin/ssgtzd",
        "vendor/lib64/hw/android.hardware.boot@1.0-impl-1.2-qti.so",
        "vendor/lib64/libboot_control_qti.so",
        "vendor_dlkm/lib/modules/goodix_brl_mmi.ko",
    ]
    for rel in required_bins:
        if not (RECOVERY_ROOT / rel).is_file():
            errors.append(f"Missing required prebuilt in recovery/root: {rel}")

    for p in sorted(RECOVERY_ROOT.rglob("*")):
        if not p.is_file():
            continue
        data = p.read_bytes()[:64]
        if data[:4] != b"\x7fELF":
            continue
        if len(data) < 20 or data[4] != 2 or data[5] != 1:
            errors.append(f"Non-ELF64-LSB prebuilt: {p.relative_to(REPO)}")
            continue
        e_type, e_machine = struct.unpack("<HH", data[16:20])
        if e_machine != EM_AARCH64:
            errors.append(f"Prebuilt is not AArch64 (e_machine={e_machine}): {p.relative_to(REPO)}")
        if p.name.endswith(".so"):
            if e_type != ET_DYN:
                errors.append(f"Shared library is not ET_DYN: {p.relative_to(REPO)}")
        elif "bin/" in str(p):
            if e_type not in (ET_EXEC, ET_DYN):
                errors.append(f"Binary is not ET_EXEC/ET_DYN: {p.relative_to(REPO)}")
            if (p.stat().st_mode & 0o111) == 0:
                errors.append(f"Binary lacks executable bit: {p.relative_to(REPO)}")


def check_workflow(errors: list[str]) -> None:
    """Validate workflow YAML syntax (when PyYAML is installed) and embedded Python blocks."""
    wf = REPO / ".github" / "workflows" / "build-twrp.yml"
    if not wf.is_file():
        errors.append("Missing .github/workflows/build-twrp.yml")
        return
    txt = wf.read_text()

    try:
        import yaml  # type: ignore
    except ImportError:
        yaml = None

    if yaml is not None:
        try:
            doc = yaml.safe_load(txt)
            jobs = doc.get("jobs", {})
            if "test-tree" not in jobs:
                errors.append("build-twrp.yml missing 'test-tree' preflight job")
            build_job = jobs.get("build", {})
            needs = build_job.get("needs")
            if needs != "test-tree" and (not isinstance(needs, list) or "test-tree" not in needs):
                errors.append("build-twrp.yml 'build' job must depend on 'test-tree' via needs: test-tree")
            # NOTE: PyYAML (YAML 1.1) parses unquoted 'on:' key as boolean True
            on_block = doc.get("on") if "on" in doc else doc.get(True, {})
            variant_input = on_block.get("workflow_dispatch", {}).get("inputs", {}).get("build_variant", {})
            if variant_input.get("default") != "user":
                errors.append(f"build-twrp.yml build_variant default={variant_input.get('default')!r} != 'user'")
        except Exception as exc:
            errors.append(f"Invalid YAML in build-twrp.yml: {exc}")

    blocks = re.findall(r"          python3 - <<'PY'\n(.*?)\n          PY", txt, re.S)
    if not blocks:
        errors.append("No embedded python3 patch blocks found in build-twrp.yml")
    for idx, blk in enumerate(blocks):
        code = "\n".join(line[10:] if line.startswith("          ") else line for line in blk.splitlines())
        try:
            ast.parse(code)
        except SyntaxError as exc:
            errors.append(f"SyntaxError in build-twrp.yml python block {idx}: {exc}")


def main() -> int:
    errors: list[str] = []
    board, _ = check_makefiles(errors)
    check_system_prop(board, errors)
    check_fstab_and_flags(errors)
    check_scripts_and_rc(errors)
    check_prebuilt_elfs(errors)
    check_workflow(errors)

    if errors:
        print(f"TREE VALIDATION FAILED ({len(errors)} error(s)):")
        for err in errors:
            print(f"  - {err}")
        return 1

    print("ALL DEVICE TREE & WORKFLOW PRE-FLIGHT CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
