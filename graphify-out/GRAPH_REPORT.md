# Graph Report - Shadow Hearts 2 Covenant CD  (2026-12-23)

## Corpus Check
- Large corpus: 562 files · ~275,368 words. Semantic extraction will be expensive (many Claude tokens). Consider running on a subfolder.

## Summary
- 328 nodes · 676 edges · 34 communities (17 shown, 17 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 12 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Bitmap Fonts (fnt1–fnt5)
- ISO Build Pipeline
- Roundtrip & Format Tests
- ISO & PKFINFO.TBL Layer
- Static Engine Audit (v1.5)
- Text Width & Overflow QA
- Battle Banner Font (v1.6)
- MSD/MDT String Extraction
- SBTD Cutscenes & v1.3 Fix
- Changelog & Bugfix History
- PS2 TEX & Title Graphic
- MSC Bytecode Parser
- Release Patches & ELFs
- Translation DB & Glossary Core
- Harmonixer Characters
- Sapientes Gladio Characters
- Crest Magic & Solomon
- Fusion & Graveyard
- Albert Simon
- Alice Elliot
- Anastasia Romanov
- Gepetto
- Grigori Rasputin
- Joachim Valentine
- Karin Koenig
- Keith Valentine
- Lucia
- Masaji Kato
- Ouka
- Roger Bacon
- Apoina Tower
- Domremy
- Sanity Points (SP)

## God Nodes (most connected - your core abstractions)
1. `main()` - 15 edges
2. `main()` - 15 edges
3. `IsoReader` - 14 edges
4. `compute_btl_table_and_atlas()` - 13 edges
5. `encode_ru()` - 12 edges
6. `PrefixedFont` - 12 edges
7. `patch_iso()` - 11 edges
8. `build_lsd_sbtd_patches()` - 9 edges
9. `main()` - 9 edges
10. `audit_isos()` - 9 edges

## Surprising Connections (you probably didn't know these)
- `build_shared_overrides()` --references--> `IsoReader`  [EXTRACTED]
  build.py → tools/sh2_iso.py
- `build_lsd_sbtd_patches()` --references--> `IsoReader`  [EXTRACTED]
  build.py → tools/sh2_iso.py
- `verify_sbtd_on_iso()` --references--> `IsoReader`  [EXTRACTED]
  tests/verify_built_isos.py → tools/sh2_iso.py
- `verify_sbtd_on_iso()` --references--> `PkfTable`  [EXTRACTED]
  tests/verify_built_isos.py → tools/sh2_pkf.py
- `Release v1.5 (Static Engine-Compatibility Audit)` --implements--> `Bugfix: Restored 124 Debug printf MSC Strings (0x0A)`  [EXTRACTED]
  PROGRESS.md → docs/CHANGELOG.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **v1.4–v1.6 Engine Compatibility Bugfix & Audit Chain** — progress_v1_4, progress_v1_5, progress_v1_6, docs_changelog_bug_battle_vif1_freeze, docs_changelog_bug_cmdmenu_ui_layout, docs_changelog_bug_raw_xnn_escapes, docs_changelog_bug_jumping_banner_font, docs_changelog_bug_missed_opening_dat_32, tests_audit_engine_compat [EXTRACTED 1.00]
- **Cyrillic Font Normalization & Battle Banner Pipeline** — progress_v1_1, progress_v1_2, progress_v1_6, tools_build_cyrillic_fonts, tools_build_battle_banner_font, docs_technical_report_fnt2, docs_technical_report_fnt3, docs_technical_report_fnt4, docs_technical_report_fnt5, docs_changelog_btl_000_eng, docs_changelog_battle_bin [EXTRACTED 1.00]
- **PAL RU Build, Repacking & Verification Pipeline** — build, docs_localization_report_sh2_ru_db, tools_sh2_msc, tools_sh2_sbtd, tools_sh2_msd, tools_sh2_sshmes, tools_sh2_iso, tests_verify_built_isos, docs_build_instructions_xdelta3 [EXTRACTED 1.00]

## Communities (34 total, 17 thin omitted)

### Community 0 - "Bitmap Fonts (fnt1–fnt5)"
Cohesion: 0.08
Nodes (24): fnt1 Auxiliary Bitmap Font, fnt2 UI/Menu Bitmap Font, fnt3 Cutscene Subtitle Bitmap Font, fnt4 Battle/System Bitmap Font, fnt5 Field Dialogue Bitmap Font, Release v1.1 (Font Stroke-Weight Calibration), Release v1.2 (Variant 3 Full Single-Weight Font Normalization), QT_QPA_PLATFORM (+16 more)

### Community 1 - "ISO Build Pipeline"
Cohesion: 0.09
Nodes (10): build_lsd_sbtd_patches(), build_shared_overrides(), main(), sha256_file(), PKG Container & msg Tables, Pillow>=10.0.0, main(), verify_sbtd_on_iso() (+2 more)

### Community 2 - "Roundtrip & Format Tests"
Cohesion: 0.11
Nodes (18): test_msc(), test_msd(), test_pkg_and_msg(), test_sbtd(), test_sshmes(), init_db(), main(), build() (+10 more)

### Community 3 - "ISO & PKFINFO.TBL Layer"
Cohesion: 0.11
Nodes (11): PKFINFO.TBL, test_pkfinfo(), IsoReader, patch_iso(), _pkf_find(), _pkf_search(), decode_name(), encode_name() (+3 more)

### Community 4 - "Static Engine Audit (v1.5)"
Cohesion: 0.11
Nodes (13): Bugfix: Restored 124 Debug printf MSC Strings (0x0A), Bugfix: Raw \xNN Escapes in encode_ru (1,587 rows), Bugfix: Shortened 13 SBTD Subtitles to <=44 Chars, MSC Field Script Format, Release v1.5 (Static Engine-Compatibility Audit), audit_db(), audit_isos(), test_codec() (+5 more)

### Community 5 - "Text Width & Overflow QA"
Cohesion: 0.14
Nodes (13): check_box_fit(), load_font(), measure_line_px(), render_box(), draw_str(), render_smoke_preview(), encode_ru(), normalize_ru_punctuation() (+5 more)

### Community 6 - "Battle Banner Font (v1.6)"
Cohesion: 0.13
Nodes (13): BATTLE.BIN Glyph Remap Table (0x286c80), BTLDATA/BTL_000.ENG[0] Battle Banner Atlas, build_battle_banner_tex0(), _calibrate_font_size(), _compose_cell(), compute_btl_table_and_atlas(), clear_cell(), draw_cell() (+5 more)

### Community 7 - "MSD/MDT String Extraction"
Cohesion: 0.12
Nodes (14): MSD/MDT Menu & Library Format, is_skip_string(), add_row(), extract_msd_file(), walk_blob(), decode_orig_en(), extract_control_codes(), chunks() (+6 more)

### Community 8 - "SBTD Cutscenes & v1.3 Fix"
Cohesion: 0.18
Nodes (10): Bugfix: CMDMENU.MSD Size Bloat, Bugfix: N001.LSD Cutscene Freeze (SBTD hdr[4:6]), SBTD Cutscene Subtitle Format, Release v1.3 (SBTD Freeze & CMDMENU Bloat Fix), check_sbtd_budgets(), parse_pack(), rebuild_pack(), SbtdCue (+2 more)

### Community 9 - "Changelog & Bugfix History"
Cohesion: 0.17
Nodes (10): Bugfix: First Battle VIF1 Freeze (SSHMES.ENG stray $), Bugfix: MSD UI-Layout Pointer Base (fl=109 / 0x61..0x7A / fl=0), Bugfix: Jumping Battle Banner Font & Capital Ё, Bugfix: Missed OPENING.DAT[32] (44 MC Messages), OPENING/OPENING.DAT (Title [10] & MC Messages [32]), COMMON/SSHMES.ENG, PCSX2 v2.9.241 Live Smoke Verification, Release v1.0.0 (Full PAL RU Localization) (+2 more)

### Community 10 - "PS2 TEX & Title Graphic"
Cohesion: 0.31
Nodes (4): csm1(), decode_tex(), encode_tex_8bpp(), make_press_start_ru()

### Community 11 - "MSC Bytecode Parser"
Cohesion: 0.31
Nodes (3): check_msc_budgets(), Msc, u16()

### Community 12 - "Release Patches & ELFs"
Cohesion: 0.47
Nodes (3): xdelta3 Binary Patching (tools/bin/xdelta3), SLES-82030 / SLES-82031 (PAL v1.02 ELFs), PKB Archive Format

### Community 13 - "Translation DB & Glossary Core"
Cohesion: 0.33
Nodes (4): localization/sh2_ru.db, Blanca (Бланка), Ring Soul (Дух Кольца), Judgment Ring (Кольцо Суда)

### Community 14 - "Harmonixer Characters"
Cohesion: 0.67
Nodes (3): Kurando Inugami (Курандо Инугами), Yuri Hyuga (Юрий Хьюга), Harmonixer (Гармониксер)

### Community 15 - "Sapientes Gladio Characters"
Cohesion: 0.67
Nodes (3): Nicolai Conrad (Николай Конрад), Veronica Vera (Вероника Вера), Sapientes Gladio (Сапиентес Гладио)

### Community 16 - "Crest Magic & Solomon"
Cohesion: 0.67
Nodes (3): Solomon (Соломон), Crest Magic (Магия Печатей), Solomon's Key (Ключ Соломона)

## Knowledge Gaps
- **40 isolated node(s):** `QT_QPA_PLATFORM`, `XDG_CONFIG_HOME`, `Release v1.0.0 (Full PAL RU Localization)`, `PCSX2 v2.9.241 Live Smoke Verification`, `Pillow>=10.0.0` (+35 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 120 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **17 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `patch_iso()` connect `ISO & PKFINFO.TBL Layer` to `Roundtrip & Format Tests`?**
  _High betweenness centrality (0.035) - this node is a cross-community bridge._
- **What connects `QT_QPA_PLATFORM`, `XDG_CONFIG_HOME`, `Release v1.0.0 (Full PAL RU Localization)` to the rest of the system?**
  _40 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Bitmap Fonts (fnt1–fnt5)` be split into smaller, more focused modules?**
  _Cohesion score 0.08414634146341464 - nodes in this community are weakly interconnected._
- **Why does `Release v1.5 (Static Engine-Compatibility Audit)` connect `Static Engine Audit (v1.5)` to `Bitmap Fonts (fnt1–fnt5)`, `Changelog & Bugfix History`?**
  _High betweenness centrality (0.034) - this node is a cross-community bridge._
- **Should `ISO Build Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.08906882591093117 - nodes in this community are weakly interconnected._
- **Why does `main()` connect `Roundtrip & Format Tests` to `SBTD Cutscenes & v1.3 Fix`, `ISO Build Pipeline`, `MSC Bytecode Parser`, `MSD/MDT String Extraction`?**
  _High betweenness centrality (0.034) - this node is a cross-community bridge._
- **Should `Roundtrip & Format Tests` be split into smaller, more focused modules?**
  _Cohesion score 0.10952380952380952 - nodes in this community are weakly interconnected._