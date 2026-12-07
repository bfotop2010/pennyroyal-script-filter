#!/usr/bin/env python3
"""Build the pennyroyal script-ban id list from tokenizer.json (offline, CPU, no engine).
Bans every token whose text contains a letter of a writing system the office never writes:
Han/Kana/Hangul (+CJK punctuation & fullwidth forms), Cyrillic, Arabic, Hebrew, Thai, Devanagari/Bengali,
other Asian/African scripts (by Unicode name), and byte-fallback tokens carrying a lead byte of those ranges.
Keeps: Greek, ASCII, Latin with diacritics, digits, punctuation, symbols, emoji, special/added tokens.
Usage: build_script_ban_ids.py TOKENIZER_JSON OUT_JSON"""
import json, sys, unicodedata
tj = json.load(open(sys.argv[1])); vocab = tj["model"]["vocab"]
bs = list(range(ord("!"), ord("~") + 1)) + list(range(ord("¡"), ord("¬") + 1)) + list(range(ord("®"), ord("ÿ") + 1))
cs = bs[:]; n = 0
for b in range(256):
    if b not in bs: bs.append(b); cs.append(256 + n); n += 1
u2b = {chr(c): b for b, c in zip(bs, cs)}
RANGES = [(0x4E00, 0x9FFF), (0x3400, 0x4DBF), (0xF900, 0xFAFF), (0x20000, 0x2FFFF), (0x3040, 0x30FF), (0x31F0, 0x31FF),
          (0xAC00, 0xD7AF), (0x1100, 0x11FF), (0x3130, 0x318F), (0x0400, 0x052F), (0x0E00, 0x0E7F), (0x0600, 0x06FF),
          (0x0750, 0x077F), (0xFB50, 0xFEFF), (0x0590, 0x05FF), (0x0900, 0x09FF), (0x3000, 0x303F), (0xFF00, 0xFFEF)]
NAMES = {"ARMENIAN", "GEORGIAN", "ETHIOPIC", "TIBETAN", "MONGOLIAN", "KHMER", "LAO", "MYANMAR", "SINHALA", "TAMIL", "TELUGU",
         "KANNADA", "MALAYALAM", "GUJARATI", "GURMUKHI", "ORIYA", "SYRIAC", "THAANA", "NKO", "CHEROKEE", "CANADIAN", "OGHAM",
         "RUNIC", "YI", "BOPOMOFO", "HANGUL", "CJK", "KATAKANA", "HIRAGANA", "TIFINAGH", "JAVANESE", "BALINESE", "SUNDANESE", "IDEOGRAPHIC"}
FOREIGN_LEAD = set(range(0xD0, 0xD5)) | set(range(0xD6, 0xDC)) | {0xE0} | set(range(0xE3, 0xEE))
def foreign_char(ch):
    o = ord(ch)
    if any(a <= o <= b for a, b in RANGES): return True
    if ch.isascii() or not unicodedata.category(ch).startswith("L"): return False
    return unicodedata.name(ch, "?").split()[0] in NAMES
ban = []
for tok, i in vocab.items():
    raw = bytes(u2b[c] for c in tok)
    try: s = raw.decode("utf-8")
    except UnicodeDecodeError:
        if {b for b in raw if b >= 0xC0} & FOREIGN_LEAD: ban.append(i)
        continue
    if any(foreign_char(ch) for ch in s): ban.append(i)
ban = sorted(ban); json.dump(ban, open(sys.argv[2], "w"))
print(f"vocab {len(vocab)} -> banned {len(ban)}")
