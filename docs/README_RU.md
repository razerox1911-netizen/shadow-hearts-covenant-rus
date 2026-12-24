# Shadow Hearts: Covenant — Русская локализация (PAL)

Полноценная текстовая локализация обоих дисков **Shadow Hearts: Covenant** (Sony PlayStation 2, **PAL SLES-82030 / SLES-82031, v1.02**) с английского языка на русский с оригинальными кириллическими шрифтами.

- Переведено и интегрировано **73 557** строк (сюжет, диалоги, все 156 кат-сцен и FMV-роликов, меню, предметы, навыки, бестиарий, библиотека, системные сообщения и титульная текстура «Нажмите START»).
- Оригинальная английская озвучка, музыка, звуковые эффекты и штатная смена дисков полностью сохранены.
- Перевод заменяет **английский (ENG)** языковой слот PAL-издания.

## Поддерживаемые исходные образы (чистые ISO)
- **Диск 1 (`SLES-82030`):** SHA-256 `305019da0223dec5747f63f5a1b53ef0f6d7adbe45c44dda340cd6555a6b9107`
- **Диск 2 (`SLES-82031`):** SHA-256 `bd62e29f41c37e24235b9d8d04483b5e23bb42fa3c980dde16b2778a749bdbd0`

*(Полные контрольные суммы приведены в [CHECKSUMS.txt](CHECKSUMS.txt).)*

## Как применить патчи

### Linux
```bash
xdelta3 -d -s "original_disc1.iso" patches/Shadow_Hearts_Covenant_RU_Disc_1.xdelta "Shadow_Hearts_Covenant_RU_Disc_1.iso"
xdelta3 -d -s "original_disc2.iso" patches/Shadow_Hearts_Covenant_RU_Disc_2.xdelta "Shadow_Hearts_Covenant_RU_Disc_2.iso"
```

### Windows
Используйте `Delta Patcher` / `xdeltaUI` или командную строку `xdelta3.exe`:
```bat
xdelta3.exe -d -s "original_disc1.iso" patches\Shadow_Hearts_Covenant_RU_Disc_1.xdelta "Shadow_Hearts_Covenant_RU_Disc_1.iso"
xdelta3.exe -d -s "original_disc2.iso" patches\Shadow_Hearts_Covenant_RU_Disc_2.xdelta "Shadow_Hearts_Covenant_RU_Disc_2.iso"
```

## Запуск в PCSX2
1. Откройте `Shadow_Hearts_Covenant_RU_Disc_1.iso` в PCSX2 (используйте собственный легальный BIOS PS2).
2. Выберите **English** язык игры (если система PS2/эмулятор настроены на другой язык PAL).
3. При запросе смены диска выберите `Shadow_Hearts_Covenant_RU_Disc_2.iso`.

## Проверка результата после патчинга
- `Shadow_Hearts_Covenant_RU_Disc_1.iso` SHA-256: `bab2ca6f29d83be85df16d5190c0205adbed86a5e83577b8b97d62b989205624`
- `Shadow_Hearts_Covenant_RU_Disc_2.iso` SHA-256: `fac8cdae835f561f66eb44124dba6f4024c6a87cf6ffb672fad32f70a01cd311`
