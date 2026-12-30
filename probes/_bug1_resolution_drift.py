"""Bug #1 mechanism probe #2: position-resolution drift inside apply_ops.

Hypothesis: _find_owner resolves markers by position in the BASE text, but
op 0's fragment-built nodes carry fragment-local source_spans (offsets
~0..90). If a marker's base-text position falls inside such a span AND the
fragment node is walked EARLIER (op 0 targets a section before P/C), the
resolution misfires: either the sibling resolves to a fragment node (bogus
scope refusal -- the reported failure) or the parent does (SILENT
misplacement -- worse).

Requires: P/C markers within the first ~100 chars (small document), op 0
targeting an EARLIER section, fragment content long enough to span the
marker positions.
"""
import io
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import marko
from uuid_md.marko_doc import MarkoDoc, mint, _find_owner, _bchildren

# A small document: P and C near the top; an EARLIER section (Goose) for op 0.
DOC = """# T

## Goose

- goose seed

## Win

### Sub

- parent bullet P
  - child C
"""


def build(doc_text=DOC):
    tmp = tempfile.mkdtemp(prefix="uuidmd_bug1b_")
    p = os.path.join(tmp, "doc.md")
    lines = doc_text.split("\n")
    out = []
    for ln in lines:
        m = re.match(r"^(\s*(?:#{1,6}\s+|[-*+]\s+))(.*)$", ln)
        if m:
            ln = f"{m.group(1)}^[{mint()}] {m.group(2)}"
        out.append(ln)
    text = "\n".join(out)
    io.open(p, "w", encoding="utf-8", newline="").write(text)
    return p, text


def find_uuids(text):
    u = {}
    for m in re.finditer(r"\^\[([0-9a-f-]{36})\]\s*(.*)", text):
        c = m.group(2).strip()
        if c.startswith("parent bullet"):
            u["P"] = m.group(1)
        elif c.startswith("child C"):
            u["C"] = m.group(1)
        elif c.startswith("Goose"):
            u["goose_h"] = m.group(1)
        elif c.startswith("goose seed"):
            u["goose_seed"] = m.group(1)
    return u


def positions(text, u):
    for k in ("P", "C"):
        print(f"  base-text pos {k}: {text.find('^[[' + str)[:0] or text.find('^[%s]' % u[k])}")


print("=== document marker positions ===")
p, text = build()
u = find_uuids(text)
for k in ("P", "C", "goose_h", "goose_seed"):
    print(f"  {k}: pos {text.find('^[%s]' % u[k])}")

print()
print("=== batch: op 0 append_tree long-content bullets to Goose (EARLIER) ===")
# fragment spans: "- ^[uuid] <content>\n" -- long content pushes the span end
# past the P/C marker positions.
d = MarkoDoc(p)
ops = [
    ("_append_tree_impl", {
        "parent": u["goose_h"],
        "nodes": [{"ref": f"xG{i}", "element": "bullet",
                   "content": "goose addition with deliberately long content to stretch the fragment span"}
                  for i in range(6)],
    }),
    ("_mutate_impl", {
        "parent": u["P"], "element": "bullet", "content": "anchored new bullet",
        "position": "last", "sibling": u["C"],
    }),
]
try:
    results = d.apply_ops(ops)
    print("  result: OK -- no misfire with this geometry")
    # check WHERE the new bullet landed (silent misplacement check)
    t = io.open(p, encoding="utf-8").read()
    print("  new bullet under P's subtree?",
          "anchored new bullet" in t)
    for i, ln in enumerate(t.split("\n")):
        if ln.strip():
            print(f"    {i:2d}| {re.sub(r'^\^\[[0-9a-f-]{36}\]\s*', '', ln)}")
except Exception as e:
    print(f"  result: REFUSED -> {type(e).__name__}: {e}")
    # instrument: what did op 1 resolve?
    def descendants(el):
        for ch in _bchildren(el):
            yield ch
            yield from descendants(ch)
    p2, text2 = build()
    u2 = find_uuids(text2)
    d2 = MarkoDoc(p2)
    tt, doc = d2._load_mut()
    d2._append_tree_impl(parent=u2["goose_h"], nodes=[
        {"ref": f"xG{i}", "element": "bullet",
         "content": "goose addition with deliberately long content to stretch the fragment span"}
        for i in range(6)], preloaded=(tt, doc), save=False)
    node_P = _find_owner(tt, doc, u2["P"])
    node_C = _find_owner(tt, doc, u2["C"])
    print("  --- instrumented ---")
    print("  P resolved type:", node_P.get_type() if node_P is not None else None,
          "span:", getattr(node_P, "source_span", None))
    c_span = None
    if node_C is not None:
        c_span = next((c.source_span for c in _bchildren(node_C)
                       if c.get_type() == "Paragraph"), None)
    print("  C resolved type:", node_C.get_type() if node_C is not None else None,
          "span:", c_span)
    if node_P is not None and node_C is not None:
        print("  C under P?", any(ch is node_C for ch in descendants(node_P)))

print()
print("=== control: same batch, op 0 content SHORT (fragment spans stay small) ===")
p3, text3 = build()
u3 = find_uuids(text3)
d3 = MarkoDoc(p3)
try:
    d3.apply_ops([
        ("_append_tree_impl", {
            "parent": u3["goose_h"],
            "nodes": [{"ref": f"xG{i}", "element": "bullet", "content": f"g{i}"}
                      for i in range(6)],
        }),
        ("_mutate_impl", {"parent": u3["P"], "element": "bullet",
                          "content": "control anchored", "position": "last",
                          "sibling": u3["C"]}),
    ])
    print("  control batch: OK")
except Exception as e:
    print(f"  control batch: REFUSED -> {type(e).__name__}: {e}")