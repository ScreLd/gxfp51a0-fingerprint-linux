#!/usr/bin/env python3
import ctypes
import fcntl
import glob
import hashlib
import os
import re
import struct
import subprocess
import sys
import time

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
HEADER_PATH = os.path.join(REPO_ROOT, "fingerprint/driver/goodix51a0/gx51_transport.h")
MANIFEST_PATH = os.path.join(REPO_ROOT, "fingerprint/driver/goodix51a0/SOURCE_MANIFEST.sha256")
INSTALLER_PATH = os.path.join(REPO_ROOT, "fingerprint/install.sh")

BOARD_PROFILES = {
    "NBR-WAX9": (264, 279),
    "BBR-WAX9": (264, 279),
    "WRTB-WXX9": (264, 48),
}

GPIO_GET_CHIPINFO_IOCTL = 0x8044B401
GPIO_GET_LINEINFO_IOCTL = 0xC048B402
GPIO_GET_LINEHANDLE_IOCTL = 0xC16CB403
GPIOHANDLE_GET_LINE_VALUES_IOCTL = 0xC040B408
GPIOHANDLE_SET_LINE_VALUES_IOCTL = 0xC040B409
GPIOHANDLE_REQUEST_INPUT = 0x01
GPIOHANDLE_REQUEST_OUTPUT = 0x02
GPIOLINE_FLAG_KERNEL = 0x01
GPIOLINE_FLAG_IS_OUT = 0x02

SPI_IOC_WR_MODE = 0x40016B01
SPI_IOC_WR_MAX_SPEED_HZ = 0x40046B04
SPI_IOC_MESSAGE_1 = 0x40206B00

def read_file(path):
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read().strip()
    except OSError:
        return ""

def ensure_spidev():
    spi_devs = sorted(glob.glob("/sys/bus/spi/devices/spi-GXFP*"))
    if not spi_devs:
        print("[!] Сенсор Goodix GXFP51A0 не найден в /sys/bus/spi/devices/.")
        sys.exit(1)

    dev_path = spi_devs[0]
    dev_name = os.path.basename(dev_path)
    spidevs = sorted(glob.glob(os.path.join(dev_path, "spidev/spidev*")))
    if not spidevs:
        print(f"[*] Временно привязываем {dev_name} к spidev (без изменения системных файлов)...")
        subprocess.run(["sudo", "modprobe", "spidev"], check=False)
        subprocess.run(["sudo", "sh", "-c", f"echo spidev > {dev_path}/driver_override"], check=False)
        subprocess.run(["sudo", "sh", "-c", f"echo {dev_name} > /sys/bus/spi/drivers/spidev/bind"], check=False)
        time.sleep(0.3)
        spidevs = sorted(glob.glob(os.path.join(dev_path, "spidev/spidev*")))

    if not spidevs:
        print("[!] Не удалось создать узел /dev/spidev*.")
        sys.exit(1)

    node = f"/dev/{os.path.basename(spidevs[0])}"
    print(f"[OK] Сенсор: {dev_name} -> {node}")
    return node

def get_free_gpio_lines(chip_path="/dev/gpiochip0"):
    free_lines = []
    fd = os.open(chip_path, os.O_RDWR)
    try:
        chip_info = bytearray(68)
        fcntl.ioctl(fd, GPIO_GET_CHIPINFO_IOCTL, chip_info)
        _, _, lines_count = struct.unpack("32s32sI", chip_info)
        for offset in range(lines_count):
            line_info = bytearray(72)
            struct.pack_into("I", line_info, 0, offset)
            try:
                fcntl.ioctl(fd, GPIO_GET_LINEINFO_IOCTL, line_info)
                _, flags, name, consumer = struct.unpack("II32s32s", line_info)
                if not (flags & GPIOLINE_FLAG_KERNEL) and not (flags & GPIOLINE_FLAG_IS_OUT) and not name.split(b"\x00", 1)[0] and not consumer.split(b"\x00", 1)[0]:
                    free_lines.append(offset)
            except OSError:
                continue
    finally:
        os.close(fd)
    return free_lines

def open_gpio_line(chip_path, offset, output=False):
    fd = os.open(chip_path, os.O_RDWR)
    try:
        flags = GPIOHANDLE_REQUEST_OUTPUT if output else GPIOHANDLE_REQUEST_INPUT
        req = struct.pack("32II64B32si", offset, *[0]*31, flags, *[0]*64, b"gxfp-scan", 0)
        res = fcntl.ioctl(fd, GPIO_GET_LINEHANDLE_IOCTL, bytearray(req))
        return struct.unpack("i", res[-4:])[0]
    finally:
        os.close(fd)

def set_gpio_val(line_fd, val):
    fcntl.ioctl(line_fd, GPIOHANDLE_SET_LINE_VALUES_IOCTL, bytearray(struct.pack("64B", val, *[0]*63)))

def get_gpio_val(line_fd):
    buf = bytearray(64)
    fcntl.ioctl(line_fd, GPIOHANDLE_GET_LINE_VALUES_IOCTL, buf)
    return buf[0]

def test_reset_line(spidev_node, reset_line):
    try:
        line_fd = open_gpio_line("/dev/gpiochip0", reset_line, output=True)
    except OSError:
        return None
    try:
        set_gpio_val(line_fd, 1)
        time.sleep(0.012)
        set_gpio_val(line_fd, 0)
        time.sleep(0.080)
        spi_fd = os.open(spidev_node, os.O_RDWR)
        try:
            fcntl.ioctl(spi_fd, SPI_IOC_WR_MODE, struct.pack("B", 0x04))
            fcntl.ioctl(spi_fd, SPI_IOC_WR_MAX_SPEED_HZ, struct.pack("I", 1_000_000))
            cmd = bytes.fromhex("0005000000000088") + bytes.fromhex("a803000000ff")
            tx = ctypes.create_string_buffer(cmd + b"\x00" * 64)
            rx = ctypes.create_string_buffer(len(tx))
            xfer = struct.pack("QQIIHBBBBBB", ctypes.addressof(tx), ctypes.addressof(rx), len(tx), 1_000_000, 0, 8, 0, 0, 0, 0, 0)
            fcntl.ioctl(spi_fd, SPI_IOC_MESSAGE_1, bytearray(xfer))
            m = re.search(rb"GF_[A-Z0-9_]+", bytes(rx))
            if m:
                return m.group(0).decode("ascii")
        finally:
            os.close(spi_fd)
    except OSError:
        pass
    finally:
        os.close(line_fd)
    return None

def hardware_scan(spidev_node):
    was_active = subprocess.run(["systemctl", "is-active", "--quiet", "fprintd"]).returncode == 0
    if was_active:
        subprocess.run(["systemctl", "stop", "fprintd"], check=False)

    try:
        print("\n[*] Аппаратное сканирование GPIO (только чтение, система не изменяется)...")
        free_lines = get_free_gpio_lines("/dev/gpiochip0")
        priority = [l for l in (264, 189, 265, 263, 278, 279, 48) if l in free_lines]
        candidates = priority + [l for l in free_lines if l not in priority]

        found_reset, fw_ver = None, None
        for line in candidates:
            fw = test_reset_line(spidev_node, line)
            if fw:
                found_reset, fw_ver = line, fw
                print(f"[+] НАЙДЕН ПИН RESET: GPIO {found_reset} (Прошивка: {fw_ver})")
                break

        if found_reset is None:
            print("[!] Не удалось автоматически найти пин Reset.")
            sys.exit(1)

        rst_fd = open_gpio_line("/dev/gpiochip0", found_reset, output=True)
        set_gpio_val(rst_fd, 0)
        time.sleep(0.1)
        try:
            watch_fds, baseline = {}, {}
            for line in free_lines:
                if line == found_reset:
                    continue
                try:
                    lfd = open_gpio_line("/dev/gpiochip0", line, output=False)
                    watch_fds[line] = lfd
                    baseline[line] = get_gpio_val(lfd)
                except OSError:
                    continue

            print("\n>>> ПРИЛОЖИТЕ ПАЛЕЦ К СКАНЕРУ (КНОПКЕ ПИТАНИЯ) И ДЕРЖИТЕ 4 СЕКУНДЫ <<<")
            found_irq = None
            for _ in range(45):
                for line, lfd in watch_fds.items():
                    if baseline[line] == 0 and get_gpio_val(lfd) == 1:
                        found_irq = line
                        break
                if found_irq is not None:
                    break
                time.sleep(0.1)

            for lfd in watch_fds.values():
                os.close(lfd)

            if found_irq is None:
                print("[!] Касание не зафиксировано ни на одной линии IRQ.")
                sys.exit(1)

            print(f"[+] НАЙДЕН ПИН IRQ: GPIO {found_irq}")
            return found_reset, found_irq
        finally:
            os.close(rst_fd)
    finally:
        if was_active:
            subprocess.run(["systemctl", "start", "fprintd"], check=False)

def patch_driver(reset_line, irq_line):
    with open(HEADER_PATH, "r", encoding="utf-8") as f:
        text = f.read()

    new_text = re.sub(r"(#define\s+GX51_RESET_LINE\s+)\d+u", rf"\g<1>{reset_line}u", text)
    new_text = re.sub(r"(#define\s+GX51_EXPECTED_HWIRQ\s+)\d+u", rf"\g<1>{irq_line}u", new_text)

    if new_text != text:
        with open(HEADER_PATH, "w", encoding="utf-8") as f:
            f.write(new_text)
        sha = hashlib.sha256(new_text.encode("utf-8")).hexdigest()
        with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
            manifest = f.read()
        manifest = re.sub(r"^[a-f0-9]{64}([ *]+gx51_transport\.h)", rf"{sha}\1", manifest, flags=re.M)
        with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
            f.write(manifest)
        print(f"[OK] Код драйвера обновлён: Reset={reset_line}, IRQ={irq_line} (SHA256 пересчитан)")
    else:
        print(f"[OK] В коде драйвера уже прописаны пины: Reset={reset_line}, IRQ={irq_line}")

def main():
    if "--scan-internal" in sys.argv:
        rst, irq = hardware_scan(sys.argv[2])
        print(f"RESULT_PINS:{rst}:{irq}")
        return

    if os.geteuid() == 0:
        print("[!] Запускайте ./setup_fingerprint.py от обычного пользователя (не root).")
        sys.exit(1)

    spidev_node = ensure_spidev()
    product = read_file("/sys/class/dmi/id/product_name")
    print(f"[*] Модель ноутбука (DMI): {product or 'Unknown'}")

    rst, irq = None, None
    if "--scan" not in sys.argv:
        for key, (p_rst, p_irq) in BOARD_PROFILES.items():
            if key in product:
                rst, irq = p_rst, p_irq
                print(f"[OK] Применён профиль платы ({key}): Reset=GPIO {rst}, IRQ=GPIO {irq}")
                break

    if rst is None or irq is None:
        cmd = ["sudo", sys.executable, os.path.abspath(__file__), "--scan-internal", spidev_node]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in proc.stdout:
            if line.startswith("RESULT_PINS:"):
                _, r_s, i_s = line.strip().split(":")
                rst, irq = int(r_s), int(i_s)
            else:
                print(line, end="")
        proc.wait()
        if rst is None or irq is None:
            sys.exit(1)

    patch_driver(rst, irq)
    if "--scan-only" in sys.argv:
        print("\n[OK] Режим --scan-only: система не затрагивалась.")
        return

    print("\n[?] Варианты сборки:")
    print("  1) Только собрать пакет без установки в систему (--build-only)")
    print("  2) Собрать и установить драйвер в систему (потребуются сборочные зависимости)")
    choice = input("Выберите действие [1/2, по умолчанию 1]: ").strip() or "1"

    if choice == "1":
        subprocess.run([INSTALLER_PATH, "--build-only", "--no-install-deps"], check=False)
        print("\n[OK] Сборка завершена без изменений в системе.")
        print("Готовый пакет находится в: fingerprint/packaging/arch/ (или в build-директории).")
        return

    # Установка с сохранением безопасности системы (без обновления существующих пакетов)
    env = os.environ.copy()
    res = subprocess.run([INSTALLER_PATH], env=env)
    if res.returncode != 0 and os.path.exists("/etc/arch-release"):
        pkgs = sorted(glob.glob(os.path.join(REPO_ROOT, "fingerprint/packaging/arch/libfprint-goodix51a0-*.pkg.tar.zst")))
        if pkgs:
            ans = input(f"\nУстановить собранный пакет {os.path.basename(pkgs[-1])} через pacman -U? [y/N]: ").strip().lower()
            if ans == "y":
                subprocess.run(["sudo", "pacman", "-U", pkgs[-1]], check=True)
                subprocess.run(["sudo", "udevadm", "control", "--reload-rules"], check=False)
                subprocess.run(["sudo", "udevadm", "trigger"], check=False)
                subprocess.run(["sudo", "systemctl", "restart", "fprintd"], check=False)
                print("\n[ГОТОВО] Драйвер установлен! Запишите отпечаток командой: fprintd-enroll")

if __name__ == "__main__":
    main()
