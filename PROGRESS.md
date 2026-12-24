# Shadow Hearts: Covenant (PAL) — Russian Localization Progress

- **Started:** 2026-12-19
- **Source Disc 1:** `disks/Shadow Hearts 2 Covenant CD1.iso` (SLES-82030, PAL, VER 1.02)
- **Source Disc 2:** `disks/Shadow Hearts 2 Covenant CD2.iso` (SLES-82031, PAL, VER 1.02)
- **Target:** Literary Russian localization of the PAL English language slot for both discs, with custom Cyrillic fonts, full verification, and two verified `xdelta3` patches.

## Phase Status
- [x] Phase 1: Workspace Setup, ISO Identification & Toolchain Build *(done)*
- [x] Phase 2: Complete PAL Resource & Format Reverse Engineering + Round-Trip Verification *(done — all tests PASS)*
- [x] Checkpoint 1: Plan Review Hand-back *(done)*
- [x] Phase 3: Cyrillic Font Creation & Visual Verification *(done — all 4 fonts match original style & exact byte sizes, RU smoke tests PASS)*
- [x] Phase 4: Master Translation Database, Character DB & Glossary *(done — 87,323 rows in `localization/sh2_ru.db`)*
- [x] Checkpoint 2: Plan Review Hand-back *(done)*
- [x] Phase 5: Full Literary Russian Translation, Editing & QA *(done — 73,557 translated, 0 pending, 13,766 skipped)*
  - Wave 1 (System, Names, Plates, Desc, Battle, Menus, PKG msg): **100% done**
  - Wave 2 (Library & Bestiary `msd_library`): **100% done**
  - Wave 3 (Cutscene Subtitles `sbtd_cutscene`, all 156 Disc 1 & 2 LSDs): **100% done**
  - Wave 4 (`msc_ui` + `msc_dialogue`, all 546 maps): **100% done**
  - QA Audit (`tools/qa_translation.py` + `tools/check_build_budgets.py`): **0** encode errors, **0** ctrl errors, **0** byte-limit errors, **0** bad hacks, **0** true gender errors, **0/156** SBTD overflows, **0/546** MSC 64 KB overflows.
- [x] Checkpoint 3: Plan Review Hand-back *(done)*
- [x] Phase 6: Graphical UI Texture Localization *(done — `OPENING/OPENING.DAT[10]` «Нажмите START»)*
- [x] Phase 7: Resource Repacking, ISO Assembly & Post-Build Re-Extraction Verification *(done — **73,557 OK, 0 BAD**)*
- [x] Phase 8: xdelta3 Patch Creation & Reverse-Apply Verification *(done — both 1.7 MB patches match built ISOs bit-for-bit)*
- [x] Phase 9: Documentation & Release Staging *(done — staged in `Shadow Hearts Covenant RU/`)*

## Environment Notes
- OS: Ubuntu 26.04.1 LTS
- Python: 3.14.4, Pillow: 12.1.1, sqlite3, gcc/g++, make/cmake, git, curl, ffmpeg
- Free disk space: ~84 GB (do NOT extract multi-GB `LSD.PKB` wholesale; read on demand)
- No passwordless `sudo`; `xdelta3` will be compiled locally into `tools/bin/xdelta3`.
- No PCSX2 / PS2 BIOS installed; no Google Drive CLI configured. Final deliverables staged locally in `Shadow Hearts Covenant RU/`.

## 2026-12-19 — Live PCSX2 v2.9.241 Verification (COMPLETED)
- Emulator: `pcsx2/pcsx2.AppImage` (`PCSX2 v2.9.241`, Software renderer `Renderer = 13`, `xvfb-run` + `QT_QPA_PLATFORM=xcb`, `-datapath "$PWD/pcsx2"`).
- BIOS: user-supplied `SCPH-70012_BIOS_V12_USA_200.BIN` (4 MiB, USA v12).
- Disc 1 (`SLES-82030`): **PASS** — title texture («Нажмите START»), `fnt2` (Options, Continue/Load `SAVELOAD.DAT`), `fnt3` (M01.LSD italic subtitles & Nicolai/Karin cutscene subtitles), `fnt4` (movie pause overlay + Triangle icon), Europe World Map (`Башня Апоина`, `△: Меню`, `✕: Подтвердить`).
- Disc 2 (`SLES-82031`): **PASS** — clean boot, title screen, Main Menu, `New Game` prompt (`Place Shadow Hearts II DISC 1 in the disc tray.`).
- Live disc switch (`Disc 2 → Disc 1`): **PASS** — swapped via `Система → Сменить диск → Из файла…`; log confirmed `SLES-82031 → SLES-82030`, Disc 1 opening FMV started automatically with zero errors/crashes.
- Clean screenshots (13 PNGs) saved to `screenshots/pcsx2/` and copied to `Shadow Hearts Covenant RU/screenshots/pcsx2/`.
- Updated `tests/run_pcsx2_smoke.sh`, `docs/TEST_REPORT.md`, `docs/KNOWN_ISSUES.md`, and their copies in `Shadow Hearts Covenant RU/docs/`.

## 2026-12-19 — Font Stroke-Weight & Readability Calibration (v1.1)
- Root cause: original reused ASCII homoglyphs (`А,В,Е,К,М,Н,О,Р,С,Т,Х,а,е,о,р,с,х`) were heavier/taller than the generated Cyrillic glyphs (`0xA6..0xDD`); `fnt3` used cursive `NimbusRoman-BoldItalic` making `п/т/г/д` resemble `n/m/r/g`; `fnt2` clipped `Ё`/`Й` dots and sat 2px above baseline.
- Redesigned `tools/build_cyrillic_fonts.py`: exact vertical cap/x-height mapping from high-res `Н`/`н`, calibrated 2bpp AA thresholds, oblique-sheared `DejaVuSerif-Bold` (`shear=0.21`) for `fnt3`, crisp unclipped `Ё/Й/ё/й` diacritics, clean descenders, and labeled atlases (`fnt{2,3,4,5}_ru_atlas.png` + `comparison_all_fonts.png` + `font_map_before_after.png`).
- Rebuilt both ISOs (`73 557 OK, 0 BAD`):
  - Disc 1 SHA-256: `3ba31807ab22724c5c0244bc4d00b1ef3e48a05f4358805e6db081bb8299e5c9`
  - Disc 2 SHA-256: `39fc0d743b4784ac8e3cc821d178171b82e328d49ac953f3c54c1f6beaf8340c`
- Regenerated & reverse-verified both `xdelta3` patches (1.8 MB each, exact SHA-256 match).
- Re-verified updated fonts live in PCSX2 v2.9.241 (`02_disc1_options_fnt2.png`, `03_disc1_saveload_fnt2.png`, `04_disc1_cutscene_subtitles_fnt3_1.png`, `04_disc1_cutscene_subtitles_fnt3_2.png`, `04_disc1_cutscene_subtitles_fnt3_karin.png`, `05_disc1_movie_pause_fnt4.png`).

## 2026-12-19 — Variant 3 Full Single-Weight Font Normalization (v1.2)
- Applied Variant 3 to `tools/build_cyrillic_fonts.py`: re-rendered ALL visible ASCII (`0x21..0x7E`) + all 49 Cyrillic/typography glyphs (`0xA6..0xDD`) from one unified typeface per slot (`fnt2`: `DejaVuSans-Bold` outlined, `fnt3`: `DejaVuSerif-Bold` oblique `shear=0.20`, `fnt4`: `DejaVuSans-Bold` AA, `fnt5`: `DejaVuSerif-Bold` AA + shadow).
- Rebuilt both ISOs (`73 557 OK, 0 BAD`):
  - Disc 1 SHA-256: `c4dc724f4470d965f89809d3813cd76c629e50eb87bdb21ecb7eaeea1fdb2c51`
  - Disc 2 SHA-256: `930893ef1c11c0cde83c0e043fd830c38c28b8ee3860b5efc32a725a232a5b2f`
- Regenerated & reverse-verified both `xdelta3` patches (1.8 MB each, exact SHA-256 match):
  - Disc 1 patch SHA-256: `038778122e29a8d8378d450f65d0cbfe26b1101c9f5efb172f9cb385b2f32dc1`
  - Disc 2 patch SHA-256: `b880c28a76791b4c69391a7593160cc7c8c6ea94bf8f5d5dba0ee48857a20c68`
- Re-verified Variant 3 fonts live in PCSX2 v2.9.241 (`02_disc1_options_fnt2.png`, `03_disc1_saveload_fnt2.png`, `04_disc1_cutscene_subtitles_fnt3_1.png`, `04_disc1_cutscene_subtitles_fnt3_2.png`, `04_disc1_cutscene_subtitles_fnt3_karin.png`, `05_disc1_movie_pause_fnt4.png`).
- Synced everything into `Shadow Hearts Covenant RU/`.

## 2026-12-20 — Cutscene Freeze (`SBTD hdr[4:6]`) & `CMDMENU.MSD` Bloat Fix (v1.3)
- Root cause of `bugs/1 scene` (`N001.LSD` freeze at `cue[2]`): `SBTD` header u16 at offset `0x04` stores `max_chars_per_line` (`40` in `N001.LSD`); 41-char Russian `cue[2]` overflowed the glyph buffer and corrupted cutscene state.
- Fixed `tools/sh2_sbtd.py` to dynamically update `hdr[4:6]` to `max(orig_max_chars, max_ru_visible_len)` across all 156 LSDs on both discs.
- Fixed `tools/sh2_msd.py` to compactly reuse existing chunk string pools (`CMDMENU.MSD` shrunk from `636,336 B` → `496,896 B`, vs `495,468 B` orig).
- Rebuilt both ISOs (`73 557 OK, 0 BAD`) & verified both `xdelta3` patches (1.8 MB each, exact SHA-256 match).
- Live-verified `N001.LSD` in PCSX2: plays smoothly past full 41-char `cue[2]` through General and Karin with zero freeze.

## 2026-12-20 — v1.4: Исправление фриза первого боя (`bugs/2 battle`), `CMDMENU.MSD` и кириллица в боевых баннерах
- **Причина фриза первого боя (`Vif1: Unknown VifCmd! [23]`):** перенос строки `$` в однострочной записи `SSHMES:39_TUTO:2` (модальное окно «Основы боя» в `COMMON/SSHMES.ENG`). Удалены лишние `$` во всех 232 однострочных записях `SSHMES.ENG` (`EN$=0`).
- **Исправление `sh2_msd.py` (`fl == 109`):** указатели в UI-чанках с `fl == 109` отсчитываются от начала секции (`0 + ptr`), а не от начала чанка; пересобраны 121 строка в `CMDMENU.MSD`, `CBKEY.MSD`, `GRAVE.MSD`, `ITEM.MSD`, `NENTRY.MSD`, `SCORE.MSD`.
- **Боевой шрифт баннеров (`BTLDATA/BTL_000.ENG[0]` + `BATTLE.BIN`):** добавлены 48 кириллических курсивных глифов с тенями и градиентом + 5-байтный ремап в `BATTLE.BIN` (`0x286c80`).
- **Сборка и проверка:** оба ISO пересобраны (`73 561 OK, 0 BAD`), патчи `xdelta3` (`1.6 MB` каждый) прошли обратную проверку SHA-256, командное меню, модальное окно «Основы боя» и боевая демонстрация с баннером «Демонстрация» подтверждены вживую в PCSX2 с нулём ошибок `Vif1`.

## 2026-12-20 — v1.5: Полный статический аудит совместимости с движком (`audit_engine_compat.py`)
- Исправлены 7 классов ошибок: восстановление `\xNN` в сырые байты (1 587 строк), обобщение адресации UI-чанков `MSD` (`0x61 <= fl <= 0x7A`: `CREST.MSD`, `MAGIC.MSD`), удаление `$` в 46 однострочных записях Библиотеки (`c21`/`c22`) и `MSC:WE_04_U:0x29b7`, возврат 124 отладочных строк `MSC` с `0x0A`, сокращение 13 строк `SBTD` до `<= 44` символов, добавление заглавной `Ё` в боевой шрифт баннеров (`66/66` кириллицы, `BATTLE.BIN` diff = 6 B), создание постоянного проверятеля `tests/audit_engine_compat.py`.
- Оба ISO пересобраны (`73 564 OK, 0 BAD`, `ALL ENGINE-COMPATIBILITY CHECKS PASSED`), патчи `xdelta3` (`1.6 MB` каждый) прошли обратную проверку SHA-256 и синхронизированы в `Shadow Hearts Covenant RU/`.

## 2026-12-20 — v1.6: Доперевод 268 строк меню/системы и выравнивание боевого шрифта баннеров (`bugs/3 text`)
- Исправлен обход корневых (`root`) секций многосекционных `.MSD` и UI-вложений с `fl == 0` (`PERSONAL.MSD att13`): добавлены и переведены **222** строки меню (9 файлов) + **2** единицы `SCORE.MSD` (`КМ`/`УДР`) + **44** загрузочных сообщения о карте памяти `OPENING/OPENING.DAT[32]`. Итого **73 832** строки, `pending=0`.
- Перестроен боевой шрифт баннеров `BTLDATA/BTL_000.ENG[0]` + таблица `BATTLE.BIN` (`49 B`): перестановка 49 кириллических глифов по ширине ячеек + единая базовая линия (`y = 27`) и высота для всей латиницы и кириллицы без вертикального сжатия.
- Оба ISO пересобраны (`73 832 OK, 0 BAD`, `ALL ENGINE-COMPATIBILITY CHECKS PASSED`), патчи `xdelta3` (`1.6 MB` каждый) прошли обратную проверку SHA-256 и синхронизированы в `Shadow Hearts Covenant RU/`. Живые скриншоты PCSX2: `11_disc1_personal_status.png`, `12_disc1_battle_banner_fixed.png`.

## 2026-12-23 — v1.6.1: Рефакторинг и защита от регрессий по `ponytail-audit`
- Выполнены все пункты P0/P1/P2 без изменения данных перевода и патчей v1.6: защита однострочных `$` и `printf` в `tools/tr_commit.py`, ленивый кэш в `tools/build_battle_banner_font.py`, атомарный `patch_iso()` через `.tmp` + `os.replace()`, единые regex-константы в `tools/sh2_codec.py`, общие `read_lsd_sbtd()` / `pkf_dircount()` / `pkf_read()`, новые тесты `test_msd_ru()` и `test_tr_commit_guards()`, удаление мёртвого кода, `--apply` для миграционных скриптов и усиленные проверки в `tests/run_pcsx2_smoke.sh`.
- Все тесты прошли: `test_roundtrip.py` OK, `test_ru_smoke.py` OK, `verify_built_isos.py` `73 832 OK, 0 BAD`, `audit_engine_compat.py` `ALL ENGINE-COMPATIBILITY CHECKS PASSED (0 ISSUES)!`.

## 2026-12-24 — v1.6.2: Ревью взаимодействия движка с переводом
- Проанализированы `graphify-out/graph.json`, метрики `fnt2..fnt5`, ширина диалогов (`fnt5`: 0 строк шире `EN max 479 px` с `lp+w+1`), позиционирование субтитров `SBTD` (0 выходов за правый край `694 px`) и все 8 флагов рода из QA (все ложноположительные — табличка предыдущего говорящего).
- Сокращены **32** широких UI-строки (включая 13 заголовков `Name` → `Имя`, `41 px`), чтобы каждая укладывалась в ширину оригинальной английской колонки (`EN_max`).
- Пересобраны оба ISO (`Disc 1: f95b34c74f1e6d2be924cf8198fd767f4e9ac289cf9696bfb8b8e3abcb25bc63`, `Disc 2: 709557e0f95dacc761b1a207623887e6fc76e20219a79f8e2ebef72166afdc62`), проверены `verify_built_isos.py` (`73 832 OK, 0 BAD`) и `audit_engine_compat.py` (`0 ISSUES`).
- Пересобраны и проверены обратным применением оба патча `xdelta3`:
  - `Shadow_Hearts_Covenant_RU_Disc_1.xdelta`: `0ed50124ac7500f66cfe45960801a1868d5eb990fe2d9e45ab744365f21b2bbd`
  - `Shadow_Hearts_Covenant_RU_Disc_2.xdelta`: `bc1553396abcc344c331a3ee3602b420d4c92f894eeed349b7e4c1727342205a`
- Синхронизированы в `Shadow Hearts Covenant RU/` (живой тест в PCSX2 для этих 32 текстовых правок повторно не запускался).
- **Дополнение к v1.6.2 (заставка-дисклеймер):** локализована общая для обоих дисков 8bpp-текстура `OPENING/OPENING.DAT[0]` (`640×448`) + добавлена подпись в правом нижнем углу «Переведено razerox1911, версия 1.6.2, 2026 год». ISO пересобраны (`Disc 1: 7378e9fd…`, `Disc 2: 77a9f8ee…`), патчи `xdelta3` (`af9ecd66…` / `6ccf8acd…`) проверены обратным применением и синхронизированы в `Shadow Hearts Covenant RU/`.
