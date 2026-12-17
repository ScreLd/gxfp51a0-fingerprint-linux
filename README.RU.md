# Драйвер сканера отпечатков Goodix GXFP51A0 для Linux (Honor MagicBook / Huawei MateBook)

[**English**](README.md) · [**Русский**](README.RU.md)

Нативный драйвер `libfprint` / `fprintd` с **автоматическим поиском пинов GPIO и автопатчем исходников** для **Honor MagicBook X14 (`HONOR NBR-WAX9`)** и совместимых ноутбуков со сканером **Goodix Milan-SPI (`GXFP51A0` / `GF_ST411SEC_APP_14115`)**.

## Поддерживаемые дистрибутивы Linux
- **Arch Linux / CachyOS** (собирает нативный пакет для `pacman`)
- **Debian / Ubuntu** (24.04 LTS / 26.04 LTS и новее)
- **Fedora / RHEL-family / openSUSE / Alpine Linux**
- **Любой другой дистрибутив Linux** через флаг `./fingerprint/install.sh --no-install-deps`

## 1. Проверка наличия сканера
Убедитесь, что в системе виден SPI-сенсор `GXFP51A0`:
    ls /sys/bus/spi/devices/
    # Ожидаемый вывод: spi-GXFP51A0:00

## 2. Автоматическое портирование и установка в одну команду
Запускайте скрипт от **обычного пользователя** (**не** через `sudo` и не от `root`):

    git clone https://github.com/ScreLd/gxfp51a0-fingerprint-linux.git
    cd gxfp51a0-fingerprint-linux
    ./setup_fingerprint.py

### Как `./setup_fingerprint.py` находит пины и сканирует палец без установленного драйвера?
Даже если ваша модель ноутбука ещё не добавлена в базу профилей, скрипт работает напрямую с контроллерами ядра `/dev/gpiochip0` и `/dev/spidev*` на аппаратном уровне:
1. **Проверка известных плат:** для известных моделей применяются проверенные пины (`HONOR NBR-WAX9` / `BBR-WAX9`: `Reset=264, IRQ=279`; `MateBook 13 WRTB-WXX9`: `Reset=264, IRQ=48`).
2. **Аппаратный автопоиск (`./setup_fingerprint.py --scan`):**
   - **Поиск линии Reset:** подаёт короткий импульс сброса на свободные линии GPIO и отправляет по SPI команду `GetFirmwareVersion` (`SPI_CS_HIGH`), пока чип не ответит строкой `GF_ST411SEC_APP_*`.
   - **Поиск линии IRQ (касания):** удерживая чип включённым, скрипт просит **приложить палец к кнопке питания на 4 секунды** и отслеживает, какая свободная линия GPIO сменит уровень с `0` на `1`.
3. **Автопатч и безопасная сборка:** обновляет `fingerprint/driver/goodix51a0/gx51_transport.h`, пересчитывает `SOURCE_MANIFEST.sha256` и собирает пакет без изменения или обновления существующих системных пакетов.

## 3. Запись отпечатка и настройка входа (sudo / doas / экран блокировки)
1. Запишите отпечаток пальца (прикладывайте подушечку пальца к кнопке питания на ~1 секунду для каждого этапа): `fprintd-enroll`
2. Добавьте строку `auth sufficient pam_fprintd.so` первой строкой `auth` в `/etc/pam.d/sudo`, `/etc/pam.d/doas`, `/etc/pam.d/greetd` или `/etc/pam.d/login`.
3. **Важно:** всегда оставляйте вход по паролю (`sufficient`). Выход из глубокого сна S3/S4 является экспериментальным и может занимать несколько секунд.

## Благодарности и лицензия
- Основано на [GodsQuantum/Huawei-Matebook-13-Linux](https://github.com) и исследованиях [szlukabence/goodix-fingerprint-spi-linux](https://github.com).
- Скрипты установки и документация распространяются под **GPL-2.0-only** (`LICENSE`), код драйвера `libfprint` — под **LGPL-2.1-or-later** (`LICENSES.md`).
