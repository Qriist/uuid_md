# Reproduction harness for UUID_MD_ISSUE_REPORT_20261228.md (investigation only).
import os, sys, tempfile, threading, io, traceback
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from uuid_md.marko_doc import MarkoDoc

tmp = tempfile.mkdtemp(prefix="uuidmd_issue_")

def fresh(name):
    p = os.path.join(tmp, name)
    io.open(p, "w", newline="").close()
    return p

print("=== ISSUE 1: angle-bracket content poisoning ===")
p1 = fresh("issue1.md")
d = MarkoDoc(p1)
# seed some clean content so we have a real document
h = d.append("root", "heading", "Orientation", level=1)
b1 = d.append("root", "bullet", "clean seed bullet")
# the poisoning write (report's minimal repro)
poison = d.append("root", "bullet",
                  "staged/<ID> - <counter:06d> - <title>.txt files copied")
print("poisoning write: OK ->", poison)
print("--- on-disk tail ---")
print(io.open(p1, encoding="utf-8").read()[-300:])
try:
    d.append("root", "bullet", "totally clean next bullet")
    print("second append: OK  <-- no poisoning observed??")
except Exception as e:
    print(f"second append: REFUSED -> {type(e).__name__}: {e}")

print()
print("=== ISSUE 2: md_get truncation on poisoned vs clean long content ===")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import marko
from uuid_md.mcp_server import _content_of
from uuid_md.marko_doc import _find_with_ancestors

# clean long content, direct MarkoDoc-level check (server md_get needs the
# mcp framework import; we exercise the same span logic instead)
p2 = fresh("issue2.md")
d2 = MarkoDoc(p2)
long_clean = "word " * 760  # ~3800 chars, no angle brackets
bc = d2.append("root", "bullet", long_clean.strip())
t2 = io.open(p2, encoding="utf-8").read()
doc2 = marko.parse(t2)
own, anc = _find_with_ancestors(t2, doc2, bc)
para = next(c for c in own.children if c.get_type() == "Paragraph")
got = _content_of(t2, para.source_span)
print(f"clean long bullet: wrote {len(long_clean.strip())} chars, md_get-path returned {len(got)} chars",
      "FULL" if got == long_clean.strip() else "TRUNCATED")

# poisoned file: what does the same span logic return for the poisoned bullet?
t1 = io.open(p1, encoding="utf-8").read()
try:
    doc1 = marko.parse(t1)
    own1, _ = _find_with_ancestors(t1, doc1, poison)
    if own1 is None:
        print("poisoned bullet: NOT FOUND by addressing (parse broke structure)")
    else:
        para1 = next((c for c in own1.children if c.get_type() == "Paragraph"), None)
        if para1 is None:
            print("poisoned bullet: no paragraph child (structure changed)")
        else:
            got1 = _content_of(t1, para1.source_span)
            print(f"poisoned bullet span returned {len(got1)} chars: {got1[-60:]!r}")
except Exception as e:
    print(f"poisoned bullet read raised: {type(e).__name__}: {e}")

print()
print("=== ISSUE 3: concurrent same-file mutations ===")
p3 = fresh("issue3.md")
d3 = MarkoDoc(p3)
d3.append("root", "heading", "Concurrency", level=1)
errors = []
def racer(i):
    try:
        dd = MarkoDoc(p3)
        dd.append("root", "bullet", f"racer-{i}")
    except Exception as e:
        errors.append((i, e))
ts = [threading.Thread(target=racer, args=(i,)) for i in range(3)]
[t.start() for t in ts]
[t.join() for t in ts]
final = io.open(p3, encoding="utf-8").read()
persisted = [f"racer-{i}" for i in range(3) if f"racer-{i}" in final]
print(f"3 concurrent appends: {len(persisted)} persisted ({persisted}); errors: {len(errors)}")
for i, e in errors:
    print(f"  racer {i}: {type(e).__name__}: {e}")

print()
print("=== ISSUE 4: append_tree heading parent ===")
p4 = fresh("issue4.md")
d4 = MarkoDoc(p4)
h4 = d4.append("root", "heading", "Section A", level=2)
try:
    d4.append_tree(h4, [{"ref": "xNode", "element": "bullet", "content": "under heading"}])
    print("append_tree under heading: OK")
except Exception as e:
    print(f"append_tree under heading: REFUSED -> {type(e).__name__}: {e}")
# and via a node-level parent field
try:
    d4.append_tree("root", [{"ref": "xSec", "element": "heading", "content": "S", "level": 2},
                            {"ref": "xN", "element": "bullet", "content": "b", "parent": "xSec"}])
    print("append_tree bullet parent=heading-xref: OK")
except Exception as e:
    print(f"append_tree bullet parent=heading-xref: REFUSED -> {type(e).__name__}: {e}")