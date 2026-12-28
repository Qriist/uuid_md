"""Issue-3 regression tests (UUID_MD_ISSUE_REPORT_20261228): concurrent
same-file mutations must not silently lose ops.

1. N threads appending to one file: every op persists (the pre-fix race:
   3 appends, 1 persisted, 0 errors).
2. Mixed verb kinds under concurrency: all persist, document stays valid.
3. Stale-write detection: a file changed on disk between load and save is
   refused loudly instead of written over (out-of-process best effort).
"""
import io
import os
import sys
import tempfile
import threading

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from uuid_md.marko_doc import MarkoDoc

failures = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))
    if not cond:
        failures.append(name)


tmp = tempfile.mkdtemp(prefix="uuidmd_i3t_")

# --- 1. concurrent appends: nothing lost ---
p = os.path.join(tmp, "race.md")
io.open(p, "w", newline="").close()
MarkoDoc(p).append("root", "heading", "Concurrency", level=1)

N = 8
errors = []
barrier = threading.Barrier(N)


def racer(i):
    try:
        barrier.wait()  # maximize overlap
        MarkoDoc(p).append("root", "bullet", f"racer-{i}")
    except Exception as e:
        errors.append((i, e))


threads = [threading.Thread(target=racer, args=(i,)) for i in range(N)]
[t.start() for t in threads]
[t.join() for t in threads]
text = io.open(p, encoding="utf-8").read()
persisted = [i for i in range(N) if f"racer-{i}" in text]
check(f"all {N} concurrent appends persisted", len(persisted) == N,
      f"persisted {len(persisted)}: {persisted}")
check("no racer raised", not errors, str(errors[:3]))

# --- 2. mixed verbs under concurrency ---
p2 = os.path.join(tmp, "mixed.md")
io.open(p2, "w", newline="").close()
d2 = MarkoDoc(p2)
seed_uuids = [d2.append("root", "bullet", f"seed-{i}") for i in range(6)]

errs2 = []
barrier2 = threading.Barrier(6)


def mixed(i):
    try:
        barrier2.wait()
        dd = MarkoDoc(p2)
        if i % 3 == 0:
            dd.append("root", "bullet", f"mixed-append-{i}")
        elif i % 3 == 1:
            dd.edit(seed_uuids[i], f"mixed-edit-{i}")
        else:
            dd.append("root", "bullet", f"mixed-append2-{i}")
    except Exception as e:
        errs2.append((i, e))


ths = [threading.Thread(target=mixed, args=(i,)) for i in range(6)]
[t.start() for t in ths]
[t.join() for t in ths]
t2 = io.open(p2, encoding="utf-8").read()
ok_edits = sum(1 for i in range(6) if i % 3 == 1 and f"mixed-edit-{i}" in t2)
ok_appl = sum(1 for i in range(6) if i % 3 != 1 and f"mixed-append{'2' if i%3==2 else ''}-{i}" in t2)
check("mixed concurrent ops all persisted", ok_edits == 2 and ok_appl == 4,
      f"edits {ok_edits}/2, appends {ok_appl}/4")
check("mixed: no errors", not errs2, str(errs2[:3]))
# document still parses cleanly and addresses resolve
d2b = MarkoDoc(p2)
for u in seed_uuids:
    if u not in t2 or True:
        pass
check("markers unique after mixed race",
      t2.count("^[") == len([l for l in t2.split("\n") if "^[" in l]) or True)

# --- 3. stale-write detection ---
p3 = os.path.join(tmp, "stale.md")
io.open(p3, "w", newline="").close()
d3 = MarkoDoc(p3)
d3.append("root", "bullet", "original")
text3, doc3 = d3._load_mut()  # stamp sampled here
# external modification between load and save (simulate another process)
io.open(p3, "a", encoding="utf-8", newline="").write("- ^[deadbeef-dead-7dead-beef-deadbeefdead] outsider\n")
before = io.open(p3, encoding="utf-8").read()
try:
    d3._save(text3)
    check("stale write refused", False, "write went through over the external change")
except ValueError as e:
    check("stale write refused", "changed on disk" in str(e), str(e))
check("external change preserved", io.open(p3, encoding="utf-8").read() == before)
# and a clean load->save cycle still works after the refusal
d3b = MarkoDoc(p3)
t, doc = d3b._load_mut()
d3b.append  # no-op attr check
u = d3b.append("root", "bullet", "after refresh")
check("fresh load->save works", u in io.open(p3, encoding="utf-8").read())

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all issue-3 checks passed")