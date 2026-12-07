#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_byte_sequences.py — byte-level completeness of the token ban (offline, CPU-only).

STATUS: VERIFIED — executed 2026-12-06 against the Qwen3.8-Flash-Next tokenizer.json.
Result: PASS (expected counts reproduced: 281 allowed partial-byte tokens,
4,237 banned codepoints reachable by allowed-token combinations).

Why this test exists: the ban list removes every token whose decoded text contains
a banned-script character, plus byte-fallback tokens carrying a foreign lead byte.
A ByteLevel BPE vocabulary also contains "partial" tokens that are invalid UTF-8 on
their own but can be CONCATENATED with other allowed tokens to form the byte
sequence of a banned codepoint. This test measures that residual surface
exhaustively. It documents a known limitation, not a failure: the shipped design
intentionally leaves these paths open because closing them (banning all partial-byte
tokens) breaks legitimate coverage (see KNOWN_LIMITATIONS.md, the rejected v2).

Usage:
  python3 test_byte_sequences.py TOKENIZER_JSON [BAN_IDS_JSON]
"""
import collections
import json
import sys
import unicodedata

TOK = sys.argv[1] if len(sys.argv) > 1 else "tokenizer.json"
IDS = sys.argv[2] if len(sys.argv) > 2 else "../implementation/script_ban_ids.json"

tj = json.load(open(TOK, encoding="utf-8"))
vocab = tj["model"]["vocab"]
id2tok = {i: t for t, i in vocab.items()}

_bs = list(range(ord("!"), ord("~") + 1)) + list(range(ord("\u00a1"), ord("\u00ac") + 1)) + list(range(ord("\u00ae"), ord("\u00ff") + 1))
_cs = _bs[:]
_n = 0
for b in range(256):
    if b not in _bs:
        _bs.append(b)
        _cs.append(256 + _n)
        _n += 1
u2b = {chr(c): b for b, c in zip(_bs, _cs)}

RANGES = [(0x4E00, 0x9FFF), (0x3400, 0x4DBF), (0xF900, 0xFAFF), (0x20000, 0x2FFFF), (0x3040, 0x30FF),
          (0x31F0, 0x31FF), (0xAC00, 0xD7AF), (0x1100, 0x11FF), (0x3130, 0x318F), (0x0400, 0x052F),
          (0x0E00, 0x0E7F), (0x0600, 0x06FF), (0x0750, 0x077F), (0xFB50, 0xFEFF), (0x0590, 0x05FF),
          (0x0900, 0x09FF), (0x3000, 0x303F), (0xFF00, 0xFFEF)]
NAMES = {"ARMENIAN", "GEORGIAN", "ETHIOPIC", "TIBETAN", "MONGOLIAN", "KHMER", "LAO", "MYANMAR",
         "SINHALA", "TAMIL", "TELUGU", "KANNADA", "MALAYALAM", "GUJARATI", "GURMUKHI", "ORIYA",
         "SYRIAC", "THAANA", "NKO", "CHEROKEE", "CANADIAN", "OGHAM", "RUNIC", "YI", "BOPOMOFO",
         "HANGUL", "CJK", "KATAKANA", "HIRAGANA", "TIFINAGH", "JAVANESE", "BALINESE", "SUNDANESE",
         "IDEOGRAPHIC"}


def foreign_char(ch):
    o = ord(ch)
    if any(a <= o <= b for a, b in RANGES):
        return True
    if ch.isascii() or not unicodedata.category(ch).startswith("L"):
        return False
    return unicodedata.name(ch, "?").split()[0] in NAMES


def tbytes(tok):
    return bytes(u2b[c] for c in tok)


banset = set(json.load(open(IDS, encoding="utf-8")))
allowed = [(i, tbytes(id2tok[i])) for i in sorted(id2tok) if i not in banset]
# decoded validity decides "partial"
decoded = {}
for i, b in allowed:
    try:
        decoded[i] = b.decode("utf-8")
    except UnicodeDecodeError:
        decoded[i] = None
partial = [(i, b) for i, b in allowed if decoded[i] is None]
print(f"[measure] allowed={len(allowed)} allowed_partial-byte={len(partial)}")
assert len(partial) == 281, "expected 281 allowed partial-byte tokens"

# index allowed tokens by byte prefix / suffix (up to 3 bytes)
pref = collections.defaultdict(list)
suff = collections.defaultdict(list)
for i, b in allowed:
    for k in range(1, min(3, len(b)) + 1):
        pref[b[:k]].append((i, b))
        suff[b[-k:]].append((i, b))

seqs = []
for a, z in RANGES:
    for cp in range(a, z + 1):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        ch = chr(cp)
        if foreign_char(ch):
            seqs.append(ch.encode("utf-8"))
seqs = sorted(set(seqs))


def find_combo(seq):
    for k in range(1, len(seq)):
        if suff.get(seq[:k]) and pref.get(seq[k:]):
            return "2"
    for k in range(1, len(seq) - 1):
        for j in range(k + 1, len(seq)):
            if suff.get(seq[:k]) and pref.get(seq[k:j]) and pref.get(seq[j:]):
                return "3"
    return None


reachable = sum(1 for s in seqs if find_combo(s))
leads = collections.Counter(s[0] for s in seqs if find_combo(s))
print(f"[measure] banned codepoints reachable by allowed-token combos: {reachable}")
print(f"[measure] by lead byte: " + ", ".join(f"{hex(k)}={v}" for k, v in sorted(leads.items())))
assert reachable == 4237, "expected 4237 reachable banned codepoints"
assert dict(leads) == {0xDD: 48, 0xE1: 256, 0xEF: 1696, 0xF0: 2237}, \
    f"unexpected lead-byte distribution: {dict(leads)}"

# concrete documented paths
CONCRETE = {
    "U+20000": ("F0 A0 80 80", ["F0", "A0 80", "80"]),
    "U+FF00": ("EF BC 80", ["EF", "BC 80"]),
    "U+FF21": ("EF BC A1", ["EF BC", "A1"]),
    "U+0750": ("DD 90", ["DD", "90"]),
}
for cp, (hexs, parts) in CONCRETE.items():
    ok = True
    for p in parts:
        pb = bytes.fromhex(p.replace(" ", ""))
        if not pref.get(pb):
            ok = False
    print(f"[path] {cp} utf8={hexs} reachable={ok}")
    assert ok, f"{cp} path not found among allowed tokens"

print("RESULT: PASS — measured values match the documented production analysis")
print("NOTE: this documents the KNOWN byte-level residual surface; the ban was")
print("      intentionally NOT closed by banning partial-byte tokens (see")
print("      KNOWN_LIMITATIONS.md: the rejected v2 design).")
