"""OFFICE ENGINE PATCH: pennyroyal "script ban" (2026-12-06, owner-approved).

WHAT  Hard-bans the tokens of writing systems the office never writes (CJK, Cyrillic, Arabic,
      Thai, Hebrew, Indic, ... — list in script_ban_ids.json, built by build_script_ban_ids.py)
      so a Greek answer can no longer leak "την相应 άδεια" / "χρειается" (OWUI deep, measured
      06/12: CJK in 39% of Greek answers, Cyrillic 4.6%).
HOW   Loaded at interpreter start via zz_office_script_ban.pth (bind-mounted into the venv's
      site-packages). If $PENNYROYAL_SCRIPT_BAN_IDS is set, an import hook patches the module
      sglang.srt.sampling.sampling_batch_info IN MEMORY when it is imported (the file on disk and
      the image are never modified). The patch only changes how the existing per-row logit_bias
      tensor is created, so filter/merge and the NEXTN verify path apply it unchanged.
      Line numbers of the patched module are IDENTICAL to the file on disk (3 lines edited in
      place, helpers appended after the last line) so tracebacks stay forensically readable.
UPGRADE  Re-applies by itself to whatever SGLang the image ships. If the anchors are gone the
      module loads UNPATCHED and stderr says "[office-script-ban] WARNING NOT APPLIED" —
      FAIL-OPEN BY DESIGN: the engine must always start. probe/postcut_check.py
      check 7 (script_ban) fails loudly in that case.
OFF   Unset PENNYROYAL_SCRIPT_BAN_IDS (compose override) and recreate. Per request:
      custom_params={"script_ban": false}. A client logit_bias entry for a banned id wins.
LEDGER  Maintained in the operator's engine-patch ledger (see accompanying docs).
"""
import os
import sys

TARGET = "sglang.srt.sampling.sampling_batch_info"
MARK = "OFFICE PATCH pennyroyal script ban"

OLD = (
    "        logit_bias = None\n"
    "        if any(r.sampling_params.logit_bias is not None for r in reqs):\n"
    "            logit_bias = torch.zeros(len(reqs), vocab_size, device=device)\n"
)
NEW = (
    "        logit_bias = None; _penny_rows = _penny_script_ban_rows(reqs)  # " + MARK + "\n"
    "        if _penny_rows or any(r.sampling_params.logit_bias is not None for r in reqs):\n"
    "            logit_bias = _penny_new_logit_bias(len(reqs), vocab_size, device, _penny_rows)\n"
)
TAIL = '''

# ---------------------------------------------------------------------------
# OFFICE PATCH pennyroyal script ban — appended in memory by office_script_ban_hook.py
# (see the engine-patch ledger maintained by the operator). Not part of upstream SGLang.
# ---------------------------------------------------------------------------
_PENNY_BAN_VALUE = -10000.0
_PENNY_BAN_INDEX = {}


def _penny_load_ban_ids():
    import json as _json
    import os as _os
    import sys as _sys

    path = _os.environ.get("PENNYROYAL_SCRIPT_BAN_IDS", "").strip()
    if not path:
        return None
    try:
        with open(path) as f:
            ids = sorted({int(x) for x in _json.load(f)})
    except Exception as e:  # fail-open: never stop the engine over the ban list
        _sys.stderr.write("[office-script-ban] ERROR cannot load %s (%r) - ban DISABLED pid=%d\\n" % (path, e, _os.getpid()))
        return None
    _sys.stderr.write("[office-script-ban] ON: %d token ids from %s pid=%d\\n" % (len(ids), path, _os.getpid()))
    _sys.stderr.flush()
    return ids


_PENNY_BAN_IDS = _penny_load_ban_ids()


def _penny_script_ban_rows(reqs):
    if not _PENNY_BAN_IDS:
        return []
    rows = []
    for i, r in enumerate(reqs):
        cp = r.sampling_params.custom_params
        if isinstance(cp, dict) and cp.get("script_ban") is False:
            continue
        rows.append(i)
    return rows


def _penny_script_ban_index(device, vocab_size):
    key = (str(device), int(vocab_size))
    idx = _PENNY_BAN_INDEX.get(key)
    if idx is None:
        ids = [i for i in _PENNY_BAN_IDS if 0 <= i < vocab_size]  # never index past the logits row
        idx = torch.tensor(ids, dtype=torch.long, device=device)
        _PENNY_BAN_INDEX[key] = idx
    return idx


def _penny_new_logit_bias(bs, vocab_size, device, rows):
    lb = torch.zeros(bs, vocab_size, device=device)
    if rows:
        lb[
            torch.tensor(rows, dtype=torch.long, device=device)[:, None],
            _penny_script_ban_index(device, vocab_size)[None, :],
        ] = _PENNY_BAN_VALUE
    return lb
'''


def _log(msg):
    sys.stderr.write("[office-script-ban] %s pid=%d\n" % (msg, os.getpid()))
    sys.stderr.flush()


def patch_source(src):
    """Return (patched_source or None, reason). Pure text, no imports: testable anywhere."""
    if MARK in src:
        return src, "already patched"
    n = src.count(OLD)
    if n != 1:
        return None, "anchor (logit_bias block) found %d times, expected 1" % n
    out = src.replace(OLD, NEW, 1)
    if not out.endswith("\n"):
        out += "\n"
    return out + TAIL, "patched"


class _Loader:
    def __init__(self, origin):
        self.origin = origin
        self._src = None

    def create_module(self, spec):
        return None

    def get_source(self, fullname):
        return self._src

    def exec_module(self, module):
        with open(self.origin, encoding="utf-8") as f:
            original = f.read()
        patched, why = patch_source(original)
        if patched is not None:
            try:
                code = compile(patched, self.origin, "exec")
                self._src = patched
                exec(code, module.__dict__)
                try:  # tracebacks/inspect show the PATCHED text (mtime None = never re-read from disk)
                    import linecache

                    linecache.cache[self.origin] = (len(patched), None, patched.splitlines(True), self.origin)
                except Exception:
                    pass
                _log("applied to %s (%s)" % (TARGET, why))
                return
            except Exception as e:  # fail-open
                _log("WARNING NOT APPLIED: patched module failed (%r) - loading UNPATCHED upstream" % (e,))
                for k in [k for k in module.__dict__ if not k.startswith("__")]:
                    del module.__dict__[k]
        else:
            _log("WARNING NOT APPLIED: %s - loading UNPATCHED upstream; re-port the patch" % why)
        self._src = original
        exec(compile(original, self.origin, "exec"), module.__dict__)


class _Finder:
    def find_spec(self, fullname, path=None, target=None):
        if fullname != TARGET:
            return None
        spec = None
        for f in sys.meta_path:
            if f is self or not hasattr(f, "find_spec"):
                continue
            try:
                spec = f.find_spec(fullname, path, target)
            except Exception:
                spec = None
            if spec is not None:
                break
        if spec is None or not (spec.origin or "").endswith(".py"):
            return spec
        spec.loader = _Loader(spec.origin)
        return spec


if os.environ.get("PENNYROYAL_SCRIPT_BAN_IDS", "").strip() and not any(isinstance(f, _Finder) for f in sys.meta_path):
    sys.meta_path.insert(0, _Finder())
