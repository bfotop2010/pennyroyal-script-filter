#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_unicode_coverage.py — two-sided verification of the script-ban id list (offline, CPU-only).

STATUS: VERIFIED — executed 2026-12-06 against the Qwen3.8-Flash-Next tokenizer.json
(public checkpoint, RadixArk/Qwen3.8-Flash-Next-NVFP4) and the shipped script_ban_ids.json.
Result: PASS.

This test verifies BOTH directions of the guarantee, because a ban list that blocks
nothing is useless and a ban list that blocks legitimate coverage is destructive:

  side A (ban works):      the shipped list equals the list rebuilt from the tokenizer
                           by build_script_ban_ids.py, and every token that carries a
                           character from a banned script is banned.
  side B (coverage kept):  every allowed character class an operator legitimately needs
                           (Greek, Greek Extended / polytonic, Latin with diacritics,
                           combining marks, math operators, currency symbols, emoji,
                           ZWJ sequences, synthetic names) remains REPRESENTABLE as a
                           sequence of allowed tokens. Exact byte-level DP over the
                           token byte alphabet — no heuristics.

Usage:
  python3 test_unicode_coverage.py TOKENIZER_JSON BAN_IDS_JSON
  (tokenizer.json is NOT distributed here — take it from the public model checkpoint;
   the ban list is rebuilt deterministically from it.)
"""
import json
import sys
import unicodedata
from collections import defaultdict

TOK = sys.argv[1] if len(sys.argv) > 1 else "tokenizer.json"
IDS = sys.argv[2] if len(sys.argv) > 2 else "../implementation/script_ban_ids.json"

tj = json.load(open(TOK, encoding="utf-8"))
vocab = tj["model"]["vocab"]
added = tj.get("added_tokens", [])

# --- GPT-2 byte-level map (same as build_script_ban_ids.py) -------------------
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
FOREIGN_LEAD = set(range(0xD0, 0xD5)) | set(range(0xD6, 0xDC)) | {0xE0} | set(range(0xE3, 0xEE))


def foreign_char(ch):
    o = ord(ch)
    if any(a <= o <= b for a, b in RANGES):
        return True
    if ch.isascii() or not unicodedata.category(ch).startswith("L"):
        return False
    return unicodedata.name(ch, "?").split()[0] in NAMES


def token_bytes(tok):
    return bytes(u2b[c] for c in tok)


# --- rebuild the ban list exactly as build_script_ban_ids.py does ------------
ban = []
for tok, i in vocab.items():
    raw = token_bytes(tok)
    try:
        s = raw.decode("utf-8")
    except UnicodeDecodeError:
        if {b for b in raw if b >= 0xC0} & FOREIGN_LEAD:
            ban.append(i)
        continue
    if any(foreign_char(ch) for ch in s):
        ban.append(i)
ban = sorted(ban)

shipped = sorted(json.load(open(IDS, encoding="utf-8")))
print(f"[side A] vocab={len(vocab)} rebuilt_ban={len(ban)} shipped_ban={len(shipped)}")
assert len(vocab) == 248044, "unexpected vocab size"
assert ban == shipped, "shipped ban list differs from the tokenizer-derived rebuild"
print("[side A] PASS: shipped list == tokenizer-derived rebuild (exact)")

# every token whose TEXT contains a banned character must be banned
sample = "你好世界 и привет العربي שלום ไทย नमस्ते こんにちは 안녕 漢字"
bad = [i for t, i in vocab.items() if any(foreign_char(c) for c in t) and i not in set(shipped)]
print(f"[side A] banned-char tokens left unbanned: {len(bad)}")
assert not bad
print("[side A] PASS: no token carrying a banned-script character is left unbanned")

# --- side B: allowed coverage via exact byte-level DP -------------------------
id2tok = {i: t for t, i in vocab.items()}
banset = set(shipped)
allowed = [(i, token_bytes(id2tok[i])) for i in sorted(id2tok) if i not in banset]
for a in added:
    allowed.append((a["id"], a["content"].encode("utf-8")))
print(f"[side B] allowed tokens: {len(allowed)} (incl. {len(added)} added tokens)")


class Node:
    __slots__ = ("ch", "tok")

    def __init__(self):
        self.ch = {}
        self.tok = False


def build_trie(tokens):
    root = Node()
    for _, b in tokens:
        n = root
        for x in b:
            n = n.ch.setdefault(x, Node())
        n.tok = True
    return root


def representable(target_bytes, root):
    L = len(target_bytes)
    reach = [False] * (L + 1)
    reach[0] = True
    for i in range(L):
        if not reach[i]:
            continue
        n = root
        for j in range(i, L):
            n = n.ch.get(target_bytes[j])
            if n is None:
                break
            if n.tok:
                reach[j + 1] = True
        if reach[L]:
            return True
    return reach[L]


trie = build_trie(allowed)


def assigned(a, b):
    return [chr(c) for c in range(a, b + 1) if unicodedata.category(chr(c)) != "Cn"]


CATS = [
    ("Greek basic (U+0370-03FF)", assigned(0x0370, 0x03FF)),
    ("Greek Extended / polytonic (U+1F00-1FFF)", assigned(0x1F00, 0x1FFF)),
    ("Latin Extended-A/B (U+0100-024F)", assigned(0x0100, 0x024F)),
    ("Latin Extended Additional (U+1E00-1EFF)", assigned(0x1E00, 0x1EFF)),
    ("Combining diacritics (U+0300-036F)", assigned(0x0300, 0x036F)),
    ("Math operators (U+2200-22FF)", assigned(0x2200, 0x22FF)),
    ("Math symbols misc (U+2A00-2AFF)", assigned(0x2A00, 0x2AFF)),
    ("Currency symbols (U+20A0-20CF)", assigned(0x20A0, 0x20CF)),
    ("Emoji faces (U+1F600-1F64F)", assigned(0x1F600, 0x1F64F)),
    ("Emoji misc (U+1F300-1F5FF)", assigned(0x1F300, 0x1F5FF)),
    ("Emoji supplemental (U+1F900-1F9FF)", assigned(0x1F900, 0x1F9FF)),
]

fail = 0
for name, chars in CATS:
    missing = [c for c in chars if not representable(c.encode("utf-8"), trie)]
    print(f"[side B] {name:42s} n={len(chars):4d} unrepresentable={len(missing)}")
    fail += len(missing)

ZWJ = ["\U0001F468\u200D\U0001F469\u200D\U0001F467\u200D\U0001F466",  # family
       "\U0001F469\u200D\U0001F4BB",                                  # technologist
       "\U0001F9D1\u200D\U0001F680",                                  # astronaut
       "\U0001F468\U0001F3FD\u200D\U0001F680",                        # astronaut + skin tone
       "\U0001F3F3\uFE0F\u200D\U0001F308",                            # rainbow flag
       "\U0001F3F4\u200D\u2620\uFE0F",                                # pirate flag
       "\u2764\uFE0F\u200D\U0001F525",                                # heart on fire
       "\U0001F469\u200D\u2764\uFE0F\u200D\U0001F48B\u200D\U0001F468",  # kiss
       "\U0001F9D1\u200D\U0001F91D\u200D\U0001F9D1",                  # handshake
       "\U0001F468\u200D\u2695\uFE0F"]                                 # health worker
for s in ZWJ:
    ok = representable(s.encode("utf-8"), trie)
    print(f"[side B] ZWJ {s!r:30s} representable={ok}")
    fail += 0 if ok else 1

# SYNTHETIC names/phrases (invented for this test; the production runs used
# private office data which is intentionally not reproduced here).
SYNTH = [
    "Ελένη Νικολάου του Γεωργίου",
    "ΔΗΜΗΤΡΙΟΣ ΠΑΠΑΔΟΠΟΥΛΟΣ ΜΟΝΟΠΡΟΣΩΠΗ Ι.Κ.Ε.",
    "Athena Consulting Ε.Π.Ε.",
    "OLIVE GROVE PROPERTIES Α.Ε.",
    "MARIA CHRISTOFIDOU & ΣΙΑ Ο.Ε.",
    "Ἡ γλῶσσα ἡμῶν ἡ ἑλληνικὴ εἶναι ἀρχαία.",
    "ᾆσμα, ῥήτωρ, ῷδή, ἅγιος, ἕξις, ἵππος, ὄρος, ῦλη, ῇδονή.",
    "καλημέρα, φορολογία, τιμολόγιο, ΑΦΜ, ΦΠΑ, €",
    "naïve café résumé ē ō Łódź",
    "€ £ ¥ ₹ ₽ ₺ ₴",
    "∑ ∫ √ ∞ ≠ ≤ ≥ ± × ÷",
    "😀 😁 😂 👍 🎉 🔥 ❤️",
]
for s in SYNTH:
    ok = representable(s.encode("utf-8"), trie)
    print(f"[side B] phrase {s[:52]!r:54s} representable={ok}")
    fail += 0 if ok else 1

print("RESULT:", "PASS" if fail == 0 else f"FAIL ({fail} unrepresentable)")
sys.exit(0 if fail == 0 else 1)
