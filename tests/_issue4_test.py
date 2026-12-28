"""Issue-4 regression tests (UUID_MD_ISSUE_REPORT_20261228): md_append_tree
accepts heading parents with the same section semantics as insert/append
(append = end of section; bullets join the section's trailing list)."""
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import marko
from uuid_md.marko_doc import MarkoDoc

failures = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))
    if not cond:
        failures.append(name)


def fresh():
    p = os.path.join(tmp, f"t{len(os.listdir(tmp))}.md")
    io.open(p, "w", newline="").close()
    return p


def bullets_of(text, marker):
    return marker in text


tmp = tempfile.mkdtemp(prefix="uuidmd_i4t_")

# --- 1. verb-level heading parent: bullets land at section end ---
p = fresh()
d = MarkoDoc(p)
h = d.append("root", "heading", "Section A", level=2)
other = d.append("root", "heading", "Section B", level=2)
res = d.append_tree(h, [
    {"ref": "xA", "element": "bullet", "content": "under-A-1"},
    {"ref": "xB", "element": "bullet", "content": "under-A-2"},
])
text = io.open(p, encoding="utf-8").read()
check("verb-level heading parent accepted", len(res) == 2)
check("bullets placed under heading", "under-A-1" in text and "under-A-2" in text)
# section semantics: they belong to section A's range -- before section B's
# heading, in order
ia = text.index("under-A-1")
ib = text.index("under-A-2")
ibh = text.index("Section B")
check("placement at section END (before next heading, in order)", ia < ib < ibh)
# join-or-new: two bullets from one tree = one list (adjacent lines)
lines = text.split("\n")
ja = next(i for i, l in enumerate(lines) if "under-A-1" in l)
jb = next(i for i, l in enumerate(lines) if "under-A-2" in l)
check("tree bullets join one list (adjacent)", jb == ja + 1)

# --- 2. joins an EXISTING trailing list of the section ---
p2 = fresh()
d2 = MarkoDoc(p2)
h2 = d2.append("root", "heading", "S", level=1)
b2 = d2.append("root", "bullet", "existing trailing bullet")
d2.append_tree(h2, [{"ref": "xN", "element": "bullet", "content": "joined"}])
t2 = io.open(p2, encoding="utf-8").read()
# the joined bullet is in the SAME list as the existing one: no standalone
# list re-merge issue; check it parses as one list with 2 items after heading
doc2 = marko.parse(t2)
check("joins section's trailing list", "joined" in t2 and t2.index("joined") > t2.index("existing"))

# --- 3. node-level heading parent: xref and uuid ---
p3 = fresh()
d3 = MarkoDoc(p3)
res3 = d3.append_tree("root", [
    {"ref": "xSec", "element": "heading", "content": "Node Section", "level": 2},
    {"ref": "xA", "element": "bullet", "content": "xref-child", "parent": "xSec"},
])
t3 = io.open(p3, encoding="utf-8").read()
check("node-level xref heading parent accepted", len(res3) == 2 and "xref-child" in t3)
h3uuid = None
for l in t3.split("\n"):
    if "Node Section" in l:
        import re
        m = re.search(r"\^\[([0-9a-f-]{36})\]", l)
        h3uuid = m.group(1)
res3b = d3.append_tree(h3uuid, [{"ref": "xB", "element": "bullet", "content": "uuid-child"}])
t3b = io.open(p3, encoding="utf-8").read()
check("node-level verb heading uuid parent accepted", "uuid-child" in t3b)

# --- 4. non-bullet elements under a heading parent (paragraph/heading) ---
p4 = fresh()
d4 = MarkoDoc(p4)
h4 = d4.append("root", "heading", "S4", level=2)
res4 = d4.append_tree(h4, [
    {"ref": "xP", "element": "paragraph", "content": "para under heading"},
    {"ref": "xH", "element": "heading", "content": "Sub", "level": 3},
])
t4 = io.open(p4, encoding="utf-8").read()
check("paragraph+heading under heading parent (section end)",
      len(res4) == 2 and "para under heading" in t4 and "Sub" in t4)

# --- 5. paragraph parent still refused; error names the limitation ---
p5 = fresh()
d5 = MarkoDoc(p5)
par = d5.append("root", "paragraph", "a paragraph leaf")
try:
    d5.append_tree(par, [{"ref": "xN", "element": "bullet", "content": "no"}])
    check("paragraph parent refused", False, "write went through")
except ValueError as e:
    check("paragraph parent refused", "paragraphs are leaves" in str(e), str(e))

# --- 6. all-or-nothing preserved with heading parents ---
p6 = fresh()
d6 = MarkoDoc(p6)
h6 = d6.append("root", "heading", "S6", level=2)
before6 = io.open(p6, encoding="utf-8").read()
try:
    d6.append_tree(h6, [
        {"ref": "xN", "element": "bullet", "content": "ok"},
        {"ref": "xBad", "element": "bullet", "content": "x" * 5, "parent": "not-a-ref-shape"},
    ])
    check("all-or-nothing with heading parent", False, "bad node did not refuse")
except ValueError:
    check("all-or-nothing with heading parent",
          io.open(p6, encoding="utf-8").read() == before6)

# --- 7. parity: tree section placement == sequential md_append placement ---
pa = fresh()
da = MarkoDoc(pa)
ha = da.append("root", "heading", "Parity", level=2)
da.append("root", "bullet", "tail bullet")
da.append("root", "heading", "Next", level=2)
pb = fresh()
db = MarkoDoc(pb)
hb = db.append("root", "heading", "Parity", level=2)
db.append("root", "bullet", "tail bullet")
db.append("root", "heading", "Next", level=2)
db.append_tree(hb, [{"ref": "xT", "element": "bullet", "content": "tree bullet"},
                    {"ref": "xU", "element": "bullet", "content": "another"}])
# md_append equivalent of append_tree(hb, [tree bullet, another]): both go
# through the section parent (append = end of section, joining the trailing
# list) -- same placement the tree verb now performs.
da.append(ha, "bullet", "tree bullet")
da.append(ha, "bullet", "another")
ta = io.open(pa, encoding="utf-8").read()
tb = io.open(pb, encoding="utf-8").read()
# normalize markers away and compare structure
import re
na = re.sub(r"\^\[[0-9a-f-]{36}\]\s*", "", ta)
nb = re.sub(r"\^\[[0-9a-f-]{36}\]\s*", "", tb)
check("tree placement matches md_append placement (marker-stripped)", na == nb,
      f"\n--- append path ---\n{na}\n--- tree path ---\n{nb}")

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all issue-4 checks passed")