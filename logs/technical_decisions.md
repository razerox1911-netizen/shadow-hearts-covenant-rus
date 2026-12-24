# Technical Decisions Log

## 2026-12-19 — Project Initialization
1. **Original ISOs remain read-only** in `disks/` and are symlinked via `input/disc1.iso` and `input/disc2.iso`.
2. **Disk-space conservation (~84 GB free):** `LSD.PKB` (2.29 GB on D1, 2.75 GB on D2) will be streamed directly from the ISOs instead of extracted loose. Only `SBTD` subtitle tracks and headers will be extracted for analysis/editing.
3. **PAL multi-language target:** Both `SLES_820.30` and `SLES_820.31` are byte-identical PAL v1.02 builds containing `ENG`, `FRE`/`FRA`, `GER` slots. Russian localization targets the `ENG` slot while preserving original voice acting, music, SFX, and disc-change behavior.
4. **Local `xdelta3`:** Compiled from source into `tools/bin/xdelta3` because `xdelta3` is not preinstalled and no passwordless `sudo` is available.
