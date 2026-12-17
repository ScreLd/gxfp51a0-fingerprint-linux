# Goodix GXFP51A0 Fingerprint Driver for Linux (Honor MagicBook / Huawei MateBook)

[**English**](README.md) · [**Русский**](README.RU.md)

Native `libfprint` / `fprintd` fingerprint driver with **automatic GPIO pin discovery and self-patching** for **Honor MagicBook X14 (`HONOR NBR-WAX9`)** and compatible laptops equipped with the **Goodix Milan-SPI (`GXFP51A0` / `GF_ST411SEC_APP_14115`)** SPI sensor.

## Supported Linux Distributions
- **Arch Linux / CachyOS** (builds a native `pacman` package)
- **Debian / Ubuntu** (24.04 LTS / 26.04 LTS and newer)
- **Fedora / RHEL-family / openSUSE / Alpine Linux**
- **Other Linux distributions** via `./fingerprint/install.sh --no-install-deps`

## 1. Check Your Scanner
    ls /sys/bus/spi/devices/
    # Expected: spi-GXFP51A0:00

## 2. One-Command Auto-Port & Install
Run as your **regular desktop user** (not `root`):

    git clone https://github.com/ScreLd/gxfp51a0-fingerprint-linux.git
    cd gxfp51a0-fingerprint-linux
    ./setup_fingerprint.py

### How `./setup_fingerprint.py` works without a pre-installed driver
1. **Known Board Presets:** Automatically applies verified pins (`HONOR NBR-WAX9` / `BBR-WAX9`: `Reset=264, IRQ=279`; `MateBook 13 WRTB-WXX9`: `Reset=264, IRQ=48`).
2. **Hardware Auto-Discovery (`./setup_fingerprint.py --scan`):**
   - **Reset Pin:** Tests free GPIO lines with a short reset pulse and sends a raw `GetFirmwareVersion` SPI frame (`SPI_CS_HIGH`) until the chip replies with `GF_ST411SEC_APP_*`.
   - **IRQ Pin:** Prompts you to touch the power button for 4 seconds and monitors free GPIO lines for a `0 -> 1` touch interrupt.
3. **Self-Patching & Safe Build:** Updates `fingerprint/driver/goodix51a0/gx51_transport.h`, recalculates `SOURCE_MANIFEST.sha256`, and builds `libfprint` safely without upgrading existing system packages.

## 3. Enrollment & PAM (sudo / doas / Lock Screen)
1. Enroll your finger: `fprintd-enroll`
2. Add `auth sufficient pam_fprintd.so` as the first `auth` line in `/etc/pam.d/sudo`, `/etc/pam.d/doas`, `/etc/pam.d/greetd`, or `/etc/pam.d/login`.
3. Always keep password login enabled (`sufficient`). Deep S3/S4 suspend recovery is experimental.

## Credits & License
- Based on [GodsQuantum/Huawei-Matebook-13-Linux](https://github.com) and [szlukabence/goodix-fingerprint-spi-linux](https://github.com).
- Scripts & docs: **GPL-2.0-only** (`LICENSE`). Driver code: **LGPL-2.1-or-later** (`LICENSES.md`).
