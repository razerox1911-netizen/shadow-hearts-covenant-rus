# Инструкция по воспроизводимой сборке — Shadow Hearts: Covenant RU

## Требования
- Python 3.10+
- `Pillow>=10.0.0` (`pip install -r requirements.txt`)
- `xdelta3` (включая локально собранный `tools/bin/xdelta3` v3.1.0)
- Чистые оригинальные образы PAL:
  - `input/disc1.iso` (`SLES-82030`)
  - `input/disc2.iso` (`SLES-82031`)

## Сборка локализованных ISO
```bash
python3 build.py --disc1 input/disc1.iso --disc2 input/disc2.iso --out-dir build
```
Скрипт читает переводы из `localization/sh2_ru.db` и готовые кириллические шрифты из `fonts/cyrillic/` (повторный перевод не требуется). Оригинальные образы не изменяются.

## Проверка собранных ISO
```bash
python3 tests/verify_built_isos.py
```
Проверяет структуру ISO9660, `SYSTEM.CNF`, `PKFINFO.TBL`, все 4 кириллических шрифта и побайтово сверяет все **73 557** переведённых строк напрямую из собранных образов.

## Создание патчей xdelta3
```bash
./tools/bin/xdelta3 -f -9 -e -s input/disc1.iso build/Shadow_Hearts_Covenant_RU_Disc_1.iso patches/Shadow_Hearts_Covenant_RU_Disc_1.xdelta
./tools/bin/xdelta3 -f -9 -e -s input/disc2.iso build/Shadow_Hearts_Covenant_RU_Disc_2.iso patches/Shadow_Hearts_Covenant_RU_Disc_2.xdelta
```
