"""Shadow Hearts: Covenant (PAL) Unicode <-> Game single-byte codec & control-code validator."""
import json
import os
import re

TABLE_PATH = os.path.join(os.path.dirname(__file__), "..", "localization", "encoding_table.json")
with open(TABLE_PATH, "r", encoding="utf-8") as _f:
    _TBL = json.load(_f)

EXT_BYTE_TO_CHAR: dict[int, str] = {int(k, 16): v for k, v in _TBL["extended"].items()}
EXT_CHAR_TO_BYTE: dict[str, int] = {v: k for k, v in EXT_BYTE_TO_CHAR.items()}
HOMOGLYPH_TO_BYTE: dict[str, int] = _TBL["homoglyphs"]
ORIG_EXT_BYTE_TO_CHAR: dict[int, str] = {int(k, 16): v for k, v in _TBL["orig_en_extended"].items()}

# Control tokens preserved verbatim during encoding
CTRL_RE = re.compile(r"(%[a-zA-Z]-?\d+|%[0-9]*[dfs]|%s|\$)")
# Engine tags (excludes C printf specifiers) and real C printf specifiers for QA/audit
ENGINE_CTRL_RE = re.compile(r"%(?:t\d+|p\d+|i\d+|m-?\d+|w\d+|c\d+|k\d+|n\d+|f\d+|s\d+|r\d+|v\d+|b\d+|x\d+|l\d+)")
REAL_PF_RE = re.compile(r"%(?:%|[-+#0]*(?:\d+|\*)?(?:\.(?:\d+|\*))?[hlL]?[diuoxXfFeEgGaAcspn])")
SBTD_KERN_RE = re.compile(r"%m-?\d+")
BAD_PATTERNS = re.compile(
    r"(готов\(а\)|сказал/сказала|сказала/сказал|он\(а\)|\(а\)|\(ы\)|\bTODO\b|\bTBD\b)",
    re.IGNORECASE,
)
# Literal \xNN escapes (e.g. Shift-JIS lead bytes 0x81, 0x84, 0x87) restored to raw bytes
HEX_ESC_RE = re.compile(r"\\x([0-9a-fA-F]{2})")


def normalize_ru_punctuation(text: str) -> str:
    """Normalize rare non-table Unicode punctuation into table equivalents."""
    return (
        text.replace("\u00a0", " ")   # nbsp
            .replace("\u2013", "—")   # en-dash -> em-dash
            .replace("\u2014", "—")
            .replace("\u2026", "…")
            .replace("“", "«")
            .replace("”", "»")
            .replace("„", "«")
            .replace("’", "'")
            .replace("‘", "'")
    )


def encode_ru(text: str, strict: bool = True) -> bytes:
    """Encode Russian UTF-8 text into PAL game single-byte representation."""
    text = normalize_ru_punctuation(text)
    out = bytearray()
    pos = 0
    while pos < len(text):
        hm = HEX_ESC_RE.match(text, pos)
        if hm:
            out.append(int(hm.group(1), 16))
            pos = hm.end()
            continue
        m = CTRL_RE.match(text, pos)
        if m:
            tok = m.group(0)
            out.extend(tok.encode("ascii"))
            pos = m.end()
            continue
        ch = text[pos]
        if ch in EXT_CHAR_TO_BYTE:
            out.append(EXT_CHAR_TO_BYTE[ch])
        elif ch in HOMOGLYPH_TO_BYTE:
            out.append(HOMOGLYPH_TO_BYTE[ch])
        elif 0x20 <= ord(ch) <= 0x7E:
            out.append(ord(ch))
        elif ch in ("\n", "\r", "\t"):
            out.append(ord(ch))
        else:
            if strict:
                raise ValueError(f"Unmapped character {ch!r} (U+{ord(ch):04X}) in {text!r}")
            out.append(ord("?"))
        pos += 1
    return bytes(out)


def decode_orig_en(raw: bytes) -> str:
    """Decode original PAL English bytes (ASCII + European extended 0xA6..0xDF)."""
    out = []
    for b in raw:
        if b in ORIG_EXT_BYTE_TO_CHAR:
            out.append(ORIG_EXT_BYTE_TO_CHAR[b])
        elif 0x20 <= b <= 0x7E or b in (0x09, 0x0A, 0x0D):
            out.append(chr(b))
        else:
            out.append(f"\\x{b:02x}")
    return "".join(out)


def decode_ru(raw: bytes) -> str:
    """Decode Russian-encoded game bytes back to UTF-8 (homoglyphs appear as Latin ASCII)."""
    out = []
    for b in raw:
        if b in EXT_BYTE_TO_CHAR:
            out.append(EXT_BYTE_TO_CHAR[b])
        elif 0x20 <= b <= 0x7E or b in (0x09, 0x0A, 0x0D):
            out.append(chr(b))
        else:
            out.append(f"\\x{b:02x}")
    return "".join(out)


def extract_control_codes(text: str) -> list[str]:
    """Return ordered list of control/format codes in a string."""
    return CTRL_RE.findall(text)


def strip_control_codes(text: str) -> str:
    """Remove non-printing control codes (leaving $ newlines as separators)."""
    return re.sub(r"%[a-zA-Z]-?\d+", "", text)
