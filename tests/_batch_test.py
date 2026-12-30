"""Ordered-batch tests (2026-12-28): batch_key/batch_index/batch_total on the
mutating tools. Covers: order preservation under scrambled arrival, atomic
all-or-nothing, arrival timeout, param validation, and the non-batch path
remaining untouched."""
import io
import os
import re
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

os.environ["UUID_MD_BATCH_TIMEOUT"] = "2"  # short for the timeout test

import uuid_md.mcp_server as srv
from uuid_md.marko_doc import MarkoDoc

failures = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))
    if not cond:
        failures.append(name)


def errmsg(res):
    """The clean message of an error CallToolResult; str(res) otherwise.
    wrap_errors now RETURNS an isError CallToolResult (clean message + a
    structuredContent code) instead of raising, so a batch member inspects the
    returned result rather than catching an exception."""
    if hasattr(res, "is_error") and res.is_error:
        return res.content[0].text if res.content else ""
    return str(res)


def fresh():
    p = os.path.join(tmp, f"b{len(os.listdir(tmp))}.md")
    io.open(p, "w", newline="").close()
    return p


def body_order(path):
    text = io.open(path, encoding="utf-8").read()
    return re.findall(r"^\s*- \^\[[0-9a-f-]{36}\] (\S+)", text, re.M)


tmp = tempfile.mkdtemp(prefix="uuidmd_batcht_")

# --- 1. order preserved under scrambled arrival ---
# Five appends issued with staggered sleeps so ARRIVAL order != index order.
p = fresh()
MarkoDoc(p).append("root", "heading", "Batch", level=1)
KEY = "01888888-0000-7000-8000-0000000000a1"
TOTAL = 5
delays = [0.35, 0.0, 0.25, 0.1, 0.15]  # arrival order differs from indices
results = {}
errors = {}


def member(i):
    time.sleep(delays[i])
    try:
        results[i] = srv.md_append(p, "root", "bullet", f"item-{i}",
                                   batch_key=KEY, batch_index=i, batch_total=TOTAL)
    except Exception as e:
        errors[i] = e


th = [threading.Thread(target=member, args=(i,)) for i in range(TOTAL)]
[t.start() for t in th]
[t.join() for t in th]
order = body_order(p)
check("all 5 batched appends persisted", len(order) == 5, str(order))
check("disk order == batch_index order (arrival was scrambled)",
      order == [f"item-{i}" for i in range(TOTAL)], str(order))
check("no member raised", not errors, str(errors))
check("every member got its own uuid",
      len(set(results.values())) == TOTAL and all(isinstance(v, str) for v in results.values()))

# --- 2. atomicity: a failing op aborts the whole batch, nothing written ---
p2 = fresh()
MarkoDoc(p2).append("root", "bullet", "seed-one")
before = io.open(p2, encoding="utf-8").read()
errs = {}


def member2(i):
    if i == 0:
        res = srv.md_append(p2, "root", "bullet", "batch-good-1",
                            batch_key="01888888-0000-7000-8000-0000000000a2", batch_index=0, batch_total=3)
    elif i == 1:
        res = srv.md_append(p2, "root", "bullet", "batch-bad",
                            batch_key="01888888-0000-7000-8000-0000000000a2", batch_index=1, batch_total=3)
    else:
        # edit a uuid that does not exist -> fails inside the batch
        res = srv.md_edit(p2, "00000000-0000-7000-8000-000000000000", "nope",
                          batch_key="01888888-0000-7000-8000-0000000000a2", batch_index=2, batch_total=3)
    errs[i] = res


th = [threading.Thread(target=member2, args=(i,)) for i in range(3)]
[t.start() for t in th]
[t.join() for t in th]
check("failing batch: all members got an error result",
      len(errs) == 3 and all(getattr(r, "is_error", False) for r in errs.values()),
      str({k: errmsg(v) for k, v in errs.items()}))
check("failing batch: nothing written (atomic)",
      io.open(p2, encoding="utf-8").read() == before)
check("failure names the failing op",
      any("batch op 2" in errmsg(v) for v in errs.values()), str(list(errs.values())))

# --- 3. arrival timeout: incomplete batch fails loudly, applies nothing ---
p3 = fresh()
MarkoDoc(p3).append("root", "bullet", "preexisting")
before3 = io.open(p3, encoding="utf-8").read()
t0 = time.monotonic()
res = srv.md_append(p3, "root", "bullet", "lonely",
                    batch_key="01888888-0000-7000-8000-0000000000a3", batch_index=0, batch_total=2)
elapsed = time.monotonic() - t0
check("incomplete batch raises",
      getattr(res, "is_error", False) and "incomplete" in errmsg(res), errmsg(res))
check("timeout waited ~the configured timeout", 1.5 <= elapsed <= 4.0, f"{elapsed:.2f}s")
check("incomplete batch: nothing written", io.open(p3, encoding="utf-8").read() == before3)
# the key is free again after the abort
srv.md_append(p3, "root", "bullet", "after-abort",
              batch_key="01888888-0000-7000-8000-0000000000a3", batch_index=0, batch_total=1)
check("key reusable after abort (total=1 batch)",
      "after-abort" in io.open(p3, encoding="utf-8").read())

# --- 4. param validation ---
p4 = fresh()
res = srv.md_append(p4, "root", "bullet", "x", batch_key="k", batch_index=0)
check("partial batch params refused",
      getattr(res, "is_error", False) and "together" in errmsg(res), errmsg(res))
res = srv.md_append(p4, "root", "bullet", "x",
                    batch_key="01888888-0000-7000-8000-0000000000a9",
                    batch_index=5, batch_total=3)
check("out-of-range batch_index refused",
      getattr(res, "is_error", False) and "batch_index" in errmsg(res), errmsg(res))

# duplicate index in-flight: same key, same total, both claim index 0
errs4 = {}


def dup_member(i):
    errs4[i] = srv.md_append(p4, "root", "bullet", f"dup-{i}",
                             batch_key="01888888-0000-7000-8000-0000000000a4", batch_index=0, batch_total=2)


th = [threading.Thread(target=dup_member, args=(i,)) for i in range(2)]
[t.start() for t in th]
[t.join() for t in th]
check("duplicate batch_index refused",
      any("already filled" in errmsg(v) for v in errs4.values()),
      str({k: errmsg(v) for k, v in errs4.items()}))
check("duplicate-index batch: the lone slot waiter times out",
      any("incomplete" in errmsg(v) for v in errs4.values()),
      str({k: errmsg(v) for k, v in errs4.items()}))

# --- 4b. batch_key pattern: strict UUIDv7 (Qatena) ---
for bad_key, label in [
    ("not-a-uuid", "free-text"),
    ("01888888-0000-4000-8000-000000000001", "version 4 (not v7)"),
    ("01888888-0000-7000-8000-00000000000G", "non-hex char"),
    ("01888888000070008000000000000001", "no hyphens"),
    ("01888888-0000-7000-8000-00000000000A", "uppercase hex"),
    ("01888888-0000-7000-8000", "truncated"),
]:
    res = srv.md_append(p4, "root", "bullet", "x", batch_key=bad_key,
                        batch_index=0, batch_total=1)
    check(f"batch_key pattern refuses {label}",
          getattr(res, "is_error", False) and "UUIDv7" in errmsg(res), errmsg(res))
# a valid strict uuidv7 key passes validation (total=1 completes at once)
srv.md_append(p4, "root", "bullet", "valid-key",
              batch_key="01888888-0000-7000-8000-0000000000b1",
              batch_index=0, batch_total=1)
check("valid strict UUIDv7 key accepted",
      "valid-key" in io.open(p4, encoding="utf-8").read())

# --- 5. non-batch path untouched ---
p5 = fresh()
u5 = srv.md_append(p5, "root", "bullet", "plain call")
check("non-batch append still works", u5 in io.open(p5, encoding="utf-8").read())

# --- 5b. the uuid tool: strict-pattern mint, suitable as a batch_key ---
import re as _re
_PAT = _re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}")
mints = [srv.uuid() for _ in range(50)]
check("uuid tool: every mint matches the strict pattern",
      all(_PAT.fullmatch(m) for m in mints), str([m for m in mints if not _PAT.fullmatch(m)][:3]))
check("uuid tool: mints are unique", len(set(mints)) == 50)
check("uuid tool: version nibble is 7", all(m[14] == "7" for m in mints))
# end-to-end: a minted key drives a real batch
k = srv.uuid()
srv.md_append(p5, "root", "bullet", "batch-with-minted-key",
              batch_key=k, batch_index=0, batch_total=1)
check("uuid tool: minted key works as batch_key",
      "batch-with-minted-key" in io.open(p5, encoding="utf-8").read())

# --- 6. batch mixing verbs: append + edit + tree in index order ---
p6 = fresh()
h6 = MarkoDoc(p6).append("root", "heading", "Mix", level=2)
errs6 = {}
res6 = {}


def mix_member(i):
    time.sleep(0.05 * (2 - i))  # arrival order reversed vs index
    try:
        if i == 0:
            res6[i] = srv.md_append(p6, "root", "bullet", "first",
                                    batch_key="01888888-0000-7000-8000-0000000000a5", batch_index=0, batch_total=3)
        elif i == 1:
            res6[i] = srv.md_edit(p6, h6, "Mix renamed",
                                  batch_key="01888888-0000-7000-8000-0000000000a5", batch_index=1, batch_total=3)
        else:
            res6[i] = srv.md_append_tree(
                p6, [{"ref": "xT", "element": "bullet", "content": "tree-in-batch"}],
                parent="root", batch_key="01888888-0000-7000-8000-0000000000a5", batch_index=2, batch_total=3)
    except Exception as e:
        errs6[i] = e


th = [threading.Thread(target=mix_member, args=(i,)) for i in range(3)]
[t.start() for t in th]
[t.join() for t in th]
t6 = io.open(p6, encoding="utf-8").read()
check("mixed-verb batch: no errors", not errs6, str({k: str(v) for k, v in errs6.items()}))
check("mixed-verb batch: all landed in order",
      t6.index("Mix renamed") < t6.index("first") < t6.index("tree-in-batch"), t6)

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all batch checks passed")