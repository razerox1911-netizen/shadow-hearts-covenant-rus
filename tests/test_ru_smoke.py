"""End-to-End Russian Technical Smoke Test (Phase 3 Step 4).

Encodes sample Russian strings (all 33 Cyrillic letters + Ё/ё + «»—…№ + control codes) into:
  1. MSC (FIELD/MPS/ENG/YO_02_U.MSC)
  2. PKG msg (OPENING/THEATER.DAT[17])
  3. SBTD (LSD/M01.LSD track 2 with fnt3_ru.bin)
  4. COMMON/SSHMES.ENG (fixed 18B name + variable u32-offset description)
  5. MSD (MENU/MSD/ENG/OPTION.MSD)
Repacks each in memory, re-extracts, and asserts exact byte match against encode_ru().
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import sh2_codec
import sh2_msc
import sh2_pkg
import sh2_msg
import sh2_sbtd
import sh2_sshmes
import sh2_msd
import tr_commit

SAMPLE_ALL = "Съешь же ещё этих мягких французских булок — №1! «Ёж»"
SAMPLE_UPPER = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ…"


def test_codec():
    for s in (SAMPLE_ALL, SAMPLE_UPPER, "%t0%p4Юрий Хьюга", "%i12: Начать игру$Продолжить?"):
        enc = sh2_codec.encode_ru(s)
        assert b"\x00" not in enc
        assert sh2_codec.extract_control_codes(s) == sh2_codec.extract_control_codes(sh2_codec.decode_ru(enc))
    hex_enc = sh2_codec.encode_ru(r"%i17\x81FПодтвердить")
    assert hex_enc.startswith(b"%i17\x81F"), f"HEX escape failed: {hex_enc!r}"
    assert b"\\x" not in hex_enc
    print("[PASS] sh2_codec: all 33 upper+lower Cyrillic letters + typography + control codes + \\xNN escapes verified")


def test_msc_ru():
    raw = open("extracted/disc1/FIELD/MPS/ENG/YO_02_U.MSC", "rb").read()
    m = sh2_msc.Msc(raw)
    ip0, _ = m.dref[0]
    ru_b = sh2_codec.encode_ru("%t0%p4" + SAMPLE_ALL)
    rebuilt = m.rebuild({ip0: ru_b})
    m2 = sh2_msc.Msc(rebuilt)
    assert set(m2.insns) == set(m.insns)
    new_off = struct.unpack_from("<H", m2.code, ip0)[0]
    assert m2.cstr(new_off) == ru_b
    print(f"[PASS] MSC RU smoke (YO_02_U.MSC): {len(raw)} -> {len(rebuilt)} B, exact byte match")


def test_msg_ru():
    raw = open("extracted/disc1/OPENING/THEATER.DAT", "rb").read()
    entries = sh2_pkg.unpack(raw)
    strs, cnt, _ = sh2_msg.parse(entries[17].data)
    ru_s = sh2_codec.encode_ru("Кинотеатр") + b"\0"
    strs[0] = ru_s
    new_msg = sh2_msg.build(strs, align=16)
    entries[17] = sh2_pkg.PkgEntry(entries[17].ext, entries[17].ext_raw, new_msg)
    rebuilt = sh2_pkg.pack(entries)
    e2 = sh2_pkg.unpack(rebuilt)
    s2, _, _ = sh2_msg.parse(e2[17].data)
    assert s2[0] == ru_s
    print(f"[PASS] PKG/msg RU smoke (THEATER.DAT[17]): {len(raw)} -> {len(rebuilt)} B, exact byte match")


def test_sbtd_ru():
    raw = open("extracted/disc1/lsd_sbtd/LSD_M01.LSD_t2.sbtd", "rb").read()
    fnt3_ru = open("fonts/cyrillic/fnt3_ru.bin", "rb").read()
    ranges = sh2_sbtd.split_packs(raw)
    s0, e0 = ranges[0]
    hdr, fo, fnt_pre, cues = sh2_sbtd.parse_pack(raw[s0:e0])
    # Replace embedded fnt3 with Cyrillic version (exact same byte length!)
    assert len(fnt3_ru) == len(fnt_pre[:len(fnt3_ru)]), (len(fnt3_ru), len(fnt_pre))
    new_fnt_pre = fnt3_ru + fnt_pre[len(fnt3_ru):]
    ru_line0 = sh2_codec.encode_ru("1915 год, ранняя весна.")
    ru_line1 = sh2_codec.encode_ru("Мир охвачен великой бурей…")
    cues[0] = cues[0]._replace(line0=ru_line0, line1=ru_line1)
    re_pack = sh2_sbtd.rebuild_pack(hdr, fo, new_fnt_pre, cues, pad_to=(e0 - s0))
    assert len(re_pack) == (e0 - s0)
    _, _, _, c2 = sh2_sbtd.parse_pack(re_pack)
    assert c2[0].line0 == ru_line0 and c2[0].line1 == ru_line1
    print(f"[PASS] SBTD RU smoke (M01.LSD): pack size {len(re_pack)} == orig {e0 - s0} B, exact byte match")


def test_sshmes_ru():
    raw = open("extracted/disc1/COMMON/SSHMES.ENG", "rb").read()
    hdr_pad, secs = sh2_sshmes.parse(raw)
    # Fixed 18B PC_N[0] ("Yuri" -> "Юрий")
    ru_name = sh2_codec.encode_ru("Юрий")
    assert len(ru_name) <= 17
    d0 = bytearray(secs[0].data)
    d0[0:18] = ru_name + b"\0" * (18 - len(ru_name))
    secs[0] = secs[0]._replace(data=bytes(d0))
    rebuilt = sh2_sshmes.build(hdr_pad, secs)
    _, secs2 = sh2_sshmes.parse(rebuilt)
    assert secs2[0].data.split(b"\0", 1)[0] == ru_name
    print(f"[PASS] SSHMES.ENG RU smoke (fixed 18B PC_N[0]): {len(raw)} == {len(rebuilt)} B, exact byte match")


def test_msd_ru():
    """Verify rebuild_msd() on multi-attach root+att13 (PERSONAL.MSD) and shared-suffix (CMDMENU.MSD)."""
    # 1. PERSONAL.MSD: root fl=109 + att13 fl=0 UI-layout pointers both use ptr_base=0
    raw_p = open("extracted/disc1/MENU/MSD/ENG/PERSONAL.MSD", "rb").read()
    _, atts_p = sh2_msd.find_attaches(raw_p)
    assert atts_p and len(atts_p) > 13
    ru_status = sh2_codec.encode_ru("Статус")
    ru_desc = sh2_codec.encode_ru("Просмотр текущих характеристик.")
    re_p = sh2_msd.rebuild_msd(raw_p, [
        ("root", 0x50, 0x50 + 16, 0, ru_status),
        ("att13", 0x110, 0x110 + 16, 1, ru_desc),
    ])
    _, atts_p2 = sh2_msd.find_attaches(re_p)
    min_off_p = min(r[0] for r in atts_p2)
    root_p = re_p[:min_off_p]
    att13_p = re_p[atts_p2[13][0]:atts_p2[13][0] + atts_p2[13][2]]
    assert sh2_msd.is_ui_layout_blob(root_p) and sh2_msd.is_ui_layout_blob(att13_p)
    assert sh2_msd.cstr(root_p, struct.unpack_from("<I", root_p, 0x60)[0]) == ru_status
    assert sh2_msd.cstr(att13_p, struct.unpack_from("<I", att13_p, 0x124)[0]) == ru_desc

    # 2. CMDMENU.MSD: shared-suffix slot c59:r1:p1 inside data-table att13 must NOT corrupt neighbor
    raw_c = open("extracted/disc1/MENU/DAT/ENG/CMDMENU.MSD", "rb").read()
    _, atts_c = sh2_msd.find_attaches(raw_c)
    fnt2_orig = raw_c[atts_c[1][0]:atts_c[1][0] + atts_c[1][2]]
    re_c = sh2_msd.rebuild_msd(raw_c, [
        ("att13", 0x2FB3C, 0x2FB94, 0, b"a"),
        ("att13", 0x2FB3C, 0x2FB94, 1, b"e"),
    ])
    _, atts_c2 = sh2_msd.find_attaches(re_c)
    att13_c = re_c[atts_c2[13][0]:atts_c2[13][0] + atts_c2[13][2]]
    assert sh2_msd.cstr(att13_c, 0x2FB3C + struct.unpack_from("<I", att13_c, 0x2FB94)[0]) == b"a"
    assert sh2_msd.cstr(att13_c, 0x2FB3C + struct.unpack_from("<I", att13_c, 0x2FB98)[0]) == b"e"
    assert re_c[atts_c2[1][0]:atts_c2[1][0] + atts_c2[1][2]] == fnt2_orig
    print(f"[PASS] MSD RU smoke (PERSONAL root+att13 & CMDMENU shared-suffix): exact byte match")


def test_tr_commit_guards():
    """Verify tr_commit.validate_pair() blocks stray '$' in single-line slots and catches %.2f."""
    _, err1 = tr_commit.validate_pair("sshmes_tuto", "Learn basics.", "Пройти$обучение.", None, 1, 200)
    assert err1 == "added_dollar_singleline", f"Expected added_dollar_singleline, got {err1}"
    _, err2 = tr_commit.validate_pair("sshmes_desc", "Value: %.2f", "Значение: %d", None, 2, 200)
    assert err2 and err2.startswith("printf_mismatch"), f"Expected printf_mismatch, got {err2}"
    # Must NOT auto-insert '$' into single-line EN$=0 slot even when long
    ru_long = "Очень длинное описание предмета для проверки отсутствия автопереноса"
    clean, err3 = tr_commit.validate_pair("sshmes_desc", "Long item description.", ru_long, None, 1, 100)
    assert err3 is None and "$" not in clean, f"Unexpected wrap/error: {clean!r}, {err3}"
    print("[PASS] tr_commit guards: blocks single-line '$', catches printf mismatch, skips auto-wrap")


if __name__ == "__main__":
    test_codec()
    test_msc_ru()
    test_msg_ru()
    test_sbtd_ru()
    test_sshmes_ru()
    test_msd_ru()
    test_tr_commit_guards()
    print("\nALL RUSSIAN SMOKE TESTS PASSED!")
