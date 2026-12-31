# TWRP 14.1 Device Tree — Motorola Edge 50 Pro (`eqe`)

Standalone, ROM-agnostic TWRP 14.1 (`minimal-manifest-twrp/platform_manifest_twrp_aosp`, branch `twrp-14.1`) device tree and GitHub Actions builder for the **Motorola Edge 50 Pro (`eqe`, Snapdragon 7 Gen 3 / SM7550 / `crow`)**.

## Highlights

- **GKI header v4 ramdisk-only recovery** (`kernel_sz=0`, LZ4-compressed CPIO, 128 MiB `recovery_a`/`recovery_b` partition limit).
- **FBEv2 + metadata decryption** using `eqe` vendor Keymint, Gatekeeper, QSEECOM, and `weaver-aidl-probe` services (`init.recovery.eqe_decrypt.rc`), with anti-rollback version/patch bypass props (`99.87.36` / `2099-12-31`).
- **Self-contained decrypt init scripts**: `qcom_decrypt`/`qcom_decrypt_fbe` from `device/qcom/twrp-common` are intentionally omitted so they do not overwrite the device-specific `init.recovery.qcom_decrypt.rc` (`start keymint-qti`) or the patched `system/bin/prepdecrypt.sh` (`/dev/block/mapper/*` dynamic partition lookup + `venpatchlevel_device` fix).
- **Hardware support & port ROM compatibility**: Goodix touch firmware/modules (`goodix_brl_mmi.ko`), ADSP/charger/NFC init (`vendor/bin/runatboot.sh`), prebuilt `android.hardware.boot@1.0-impl-1.2-qti.so` + `libboot_control_qti.so`, `android.hardware.health-service.qti`, USB MTP/ADB/OTG (`init.recovery.usb.rc`), `-user` build support (`ro.build.type=user`, unlocked root ADB + permissive recovery), and logical partition `recovery.fstab` including `odm`, `my_product`, `my_stock`, `my_heytap`, `my_region`, `my_bigball`, `my_carrier`, `my_manifest`, `my_engineering`, `my_preload`, and `my_company`.

## Building on GitHub Actions

Push to `main` or manually trigger **Build TWRP 14.1 (eqe)** under the **Actions** tab (with `build_variant` selectable: `user` [default], `userdebug`, or `eng`). The workflow:

1. Runs `scripts/test_tree.py` pre-flight validation on the device tree and workflow patches.
2. Syncs `minimal-manifest-twrp/platform_manifest_twrp_aosp` (`twrp-14.1`, `--depth=1`).
3. Copies this repo into `device/motorola/eqe` and applies upstream `android-14.1` & `-user` recovery fixes (`fscrypt_policy`, `hwservicemanager`, permissive recovery SELinux, unlocked root ADB in recovery).
4. Builds `lunch twrp_eqe-ap2a-user && mka recoveryimage` (auto-detecting the release config from `build/release/build_config/`) with `ALLOW_MISSING_DEPENDENCIES=true`.
5. Verifies the output `recovery.img` header (`ANDROID!`, `hdr_ver=4`, `kernel_sz=0`, `<= 134217728` bytes), LZ4 ramdisk contents, `prop.default` properties, executable bits, and shared library dependencies.
6. Uploads `recovery.img` and `recovery.img.sha256` as workflow artifacts and publishes a full GitHub Release (for `user` builds) or prerelease (for `userdebug`/`eng`).

## Local Build

```bash
repo init --depth=1 -u https://github.com/minimal-manifest-twrp/platform_manifest_twrp_aosp.git -b twrp-14.1
repo sync -c --force-sync --no-tags --no-clone-bundle -j$(nproc)
git clone https://github.com/Abhi-47/twrp_device_motorola_eqe.git device/motorola/eqe
export ALLOW_MISSING_DEPENDENCIES=true
source build/envsetup.sh
lunch twrp_eqe-ap2a-user
mka recoveryimage
```

## Flashing & Disclaimer

> **Test carefully and back up your stock `recovery_a`/`recovery_b` (and `boot`/`init_boot`/`vendor_boot`) before flashing.** CI validates compilation, image header format, size limits, and ramdisk contents only — it does not test on physical hardware.

```bash
# Optional temporary boot test first (if bootloader supports it):
fastboot boot recovery.img

# Flash to active recovery slot:
fastboot flash recovery recovery.img
fastboot reboot recovery
```

## Notes

- `vendor/bin/runatboot.sh` is preserved as extracted from a working `eqe` recovery ramdisk.
- `TW_MAX_BRIGHTNESS` (`2047`) and `TW_DEFAULT_BRIGHTNESS` (`1024`) in `BoardConfig.mk` can be tuned after on-device testing.
