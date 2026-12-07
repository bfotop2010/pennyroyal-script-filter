"""Run INSIDE a GPU-less container of the production image (see README). Usage: test_hook_in_container.py MODE
MODE on      : env set, hook + ids mounted   -> module patched in parent AND spawned child, from_schedule_batch bans rows
MODE off     : env unset                     -> module identical to upstream (no _penny attrs)
MODE noanchor: upstream file altered         -> loads UNPATCHED (fail-open) with WARNING on stderr
MODE noids   : env points to a missing file  -> patched code, ban disabled (fail-open), ERROR on stderr"""
import inspect, multiprocessing as mp, os, sys, types
import torch
assert not torch.cuda.is_available(), "must run without a GPU"
mode = sys.argv[1]
import sglang.srt.sampling.sampling_batch_info as m
from sglang.srt.sampling.sampling_params import SamplingParams
patched = hasattr(m, "_penny_script_ban_rows")
print(f"[{mode}] file={m.__file__} patched={patched} ids={len(m._PENNY_BAN_IDS) if patched and m._PENNY_BAN_IDS else None}")

def child(q):
    import sglang.srt.sampling.sampling_batch_info as c
    q.put((hasattr(c, "_penny_script_ban_rows"), len(c._PENNY_BAN_IDS) if getattr(c, "_PENNY_BAN_IDS", None) else None))

def req(custom=None):
    r = types.SimpleNamespace(sampling_params=SamplingParams(max_new_tokens=8, temperature=0.6, top_p=0.95, top_k=20, custom_params=custom))
    r.custom_logit_processor = None; r.return_sampling_mask = False; r.grammar = None
    return r

def full(mod):
    ex = types.SimpleNamespace(deterministic=types.SimpleNamespace(enable_deterministic_inference=False),
                               features=types.SimpleNamespace(enable_custom_logit_processor=False))
    mod.get_exec = lambda: ex
    class Batch(types.SimpleNamespace): pass
    b = Batch(reqs=[req(), req({"script_ban": False}), req({"thinking_budget": 8192})], device="cpu", has_grammar=False, return_logprob=False)
    info = mod.SamplingBatchInfo.from_schedule_batch(b, 248320)
    lb = info.logit_bias
    return None if lb is None else [int((lb[i] != 0).sum()) for i in range(lb.shape[0])]

if __name__ == "__main__":
    if mode == "on":
        assert patched and len(m._PENNY_BAN_IDS) == 103330
        assert "OFFICE PATCH pennyroyal script ban" in inspect.getsource(m)
        ctx = mp.get_context("spawn"); q = ctx.Queue(); p = ctx.Process(target=child, args=(q,)); p.start(); p.join()
        cres = q.get(); print("spawned child:", cres); assert cres == (True, 103330)
        rows = full(m); print("from_schedule_batch nonzero per row:", rows); assert rows == [103330, 0, 103330]
        # line identity with the file on disk (tracebacks stay readable)
        disk = open(m.__file__).read().splitlines(); mem = m.__spec__.loader.get_source(m.__name__).splitlines()
        diff = [i + 1 for i, (a, b) in enumerate(zip(disk, mem)) if a != b]; print("lines differing from disk:", diff); assert len(diff) == 3
    elif mode == "off":
        assert not patched; rows = full(m); print("from_schedule_batch:", rows); assert rows is None
    elif mode == "noanchor":
        assert not patched; rows = full(m); print("from_schedule_batch:", rows); assert rows is None
    elif mode == "noids":
        assert patched and m._PENNY_BAN_IDS is None; rows = full(m); print("from_schedule_batch:", rows); assert rows is None
    print(f"[{mode}] PASS")
