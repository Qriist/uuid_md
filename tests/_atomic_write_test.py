r"""Atomic-write test (HANDOFF 13): a failed write must never truncate the
target. Simulates a failure between temp-write and replace (os.replace raises)
and mid-write (fdopen content write raises); the original must survive intact
in both cases, with no temp litter.

Runnable from the repo root: python tests/_atomic_write_test.py
"""
import io, os, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

import uuid_md.marko_doc as md
from uuid_md.marko_doc import MarkoDoc

TEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_atomic_write_test.md")
if os.path.exists(TEST):
    os.remove(TEST)

doc = MarkoDoc(TEST)
h = doc.append("root", "heading", "Atomic", level=2)
b = doc.append("root", "bullet", "**Original** -- must survive a failed write.")
original = io.open(TEST, encoding="utf-8", newline="").read()


def temp_litter():
    d = os.path.dirname(os.path.abspath(TEST))
    return [f for f in os.listdir(d) if f.startswith(".marko_doc_")]


# --- failure 1: os.replace raises (temp written + fsynced, replace fails) ---
real_replace = os.replace
os.replace = lambda *a, **k: (_ for _ in ()).throw(OSError("simulated replace failure"))
try:
    doc.edit(b, "**Edited** -- should not land.")
    raise AssertionError("edit should have raised")
except OSError as e:
    assert "simulated" in str(e)
finally:
    os.replace = real_replace

after = io.open(TEST, encoding="utf-8", newline="").read()
assert after == original, "original file was altered by a failed write"
assert not temp_litter(), f"temp litter left behind: {temp_litter()}"
print("failure 1 (replace raises): original intact, no litter  OK")

# --- failure 2: the content write itself fails ---
real_fdopen = os.fdopen
def bad_fdopen(fd, *a, **k):
    f = real_fdopen(fd, *a, **k)
    real_write = f.write
    def write(s):
        raise OSError("simulated write failure")
    f.write = write
    return f
os.fdopen = bad_fdopen
try:
    doc.append("root", "bullet", "should not land.")
    raise AssertionError("append should have raised")
except OSError as e:
    assert "simulated" in str(e)
finally:
    os.fdopen = real_fdopen

after = io.open(TEST, encoding="utf-8", newline="").read()
assert after == original, "original file was altered by a failed write"
assert not temp_litter(), f"temp litter left behind: {temp_litter()}"
print("failure 2 (write raises):   original intact, no litter  OK")

# --- the happy path still works after the failures ---
b2 = doc.append("root", "bullet", "happy path bullet.")
assert "**Original**" in io.open(TEST, encoding="utf-8", newline="").read()
print("happy path after failures:  OK")

os.remove(TEST)
print("\nATOMIC WRITE TEST PASSED")