"""Bug #1 repro (issue report 2026-12-29): sibling-scope validation refusing
a documented-valid anchor inside a batch transaction.

Reported shape: op 0 = append_tree appending bullets to a DIFFERENT section
heading EARLIER in the document; op 1 = append(parent=P, sibling=C) where C
is P's direct child (last child). Observed in production: refused with
"sibling is outside the parent bullet's subtree"; the same shape succeeds
non-batched.

This probe: (1) builds the described document; (2) runs the exact batch via
apply_ops; (3) runs the non-batch equivalent; (4) on refusal, instruments the
resolution (what _find_owner returns for P and C, P's children, spans).
"""
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import marko
from uuid_md.marko_doc import (MarkoDoc, _find_with_ancestors, _find_owner,
                               _bchildren)

DOC = """# Top

## Goose harness behavior

- goose bullet one
- goose bullet two

## win-stdio harness

### win-stdio subsection

- parent bullet P
  - child C
- bullet after P

## Terminology

- strata bullet
"""


def build():
    tmp = tempfile.mkdtemp(prefix="uuidmd_bug1_")
    p = os.path.join(tmp, "doc.md")
    io.open(p, "w", encoding="utf-8", newline="").write(DOC)
    # add markers to every element so addressing works
    d = MarkoDoc(p)
    text = io.open(p, encoding="utf-8").read()
    # re-emit through the tool to mint markers: convert-style -- simplest:
    # use append_tree on the plain text? No: build markers by re-emitting via
    # MarkoDoc verbs is complex; instead mint markers directly with a helper
    # that inserts ^[uuid] after each block syntax.
    import re
    from uuid_md.marko_doc import mint
    lines = text.split("\n")
    out = []
    for ln in lines:
        m = re.match(r"^(\s*(?:#{1,6}\s+|[-*+]\s+))(.*)$", ln)
        if m and not ln.startswith("^["):
            ln = f"{m.group(1)}^[{mint()}] {m.group(2)}"
        out.append(ln)
    io.open(p, "w", encoding="utf-8", newline="").write("\n".join(out))
    return p


def find_uuids(p):
    """Locate P (parent bullet), C (its child), the Goose heading, and a
    top-level bullet after P."""
    text = io.open(p, encoding="utf-8").read()
    d = MarkoDoc(p)
    doc = marko.parse(text)
    import re
    uuids = {}
    for m in re.finditer(r"\^\[([0-9a-f-]{36})\]\s*(.*)", text):
        content = m.group(2).strip()
        if content.startswith("parent bullet"):
            uuids["P"] = m.group(1)
        elif content.startswith("child C"):
            uuids["C"] = m.group(1)
        elif content.startswith("Goose harness"):
            uuids["goose_h"] = m.group(1)
        elif content.startswith("bullet after P"):
            uuids["after_P"] = m.group(1)
    return uuids


def run_batch(p, P, C, goose_h):
    d = MarkoDoc(p)
    ops = [
        ("_append_tree_impl", {
            "parent": goose_h,
            "nodes": [{"ref": f"xG{i}", "element": "bullet",
                       "content": f"goose addition {i}"} for i in range(6)],
        }),
        ("_mutate_impl", {
            "parent": P, "element": "bullet", "content": "new anchored bullet",
            "position": "last", "sibling": C,
        }),
    ]
    try:
        results = d.apply_ops(ops)
        return ("OK", results)
    except Exception as e:
        return ("REFUSED", e)


def instrument(p, P, C, goose_h):
    """Re-run op 0 manually, then inspect what op 1's resolution sees."""
    d = MarkoDoc(p)
    text, doc = d._load_mut()
    # op 0
    d._append_tree_impl(parent=goose_h, nodes=[
        {"ref": f"xG{i}", "element": "bullet", "content": f"goose addition {i}"}
        for i in range(6)], preloaded=(text, doc), save=False)
    # op 1 resolution, step by step
    node_P = _find_owner(text, doc, P)
    node_C = _find_owner(text, doc, C)
    print("  P resolved to:", None if node_P is None else node_P.get_type())
    print("  C resolved to:", None if node_C is None else node_C.get_type())
    if node_P is not None and node_C is not None:
        print("  C is P?", node_C is node_P)
        print("  C in P's subtree?",
              any(ch is node_C for ch in _walk(node_P)))
        print("  P children types:",
              [c.get_type() for c in _bchildren(node_P)])
        print("  P para span:", _span_of(node_P))
        print("  C para span:", _span_of(node_C))
        pos_P = text.find(f"^[{P}]")
        pos_C = text.find(f"^[{C}]")
        print("  base-text pos P:", pos_P, " pos C:", pos_C)
        print("  P span contains pos_P:", _span_of(node_P))
        print("  C span contains pos_C:", _span_of(node_C))


def _walk(el):
    for ch in _bchildren(el):
        yield ch
        yield from _walk(ch)


def _span_of(el):
    t = el.get_type()
    if t == "ListItem":
        para = next((c for c in _bchildren(el) if c.get_type() == "Paragraph"), None)
        return para.source_span if para else None
    return el.source_span


print("=== non-batch baseline (op 1 alone) ===")
p = build()
u = find_uuids(p)
d = MarkoDoc(p)
try:
    r = d.append(u["P"], "bullet", "non-batch anchored", sibling=u["C"])
    print("  non-batch sibling append: OK ->", r)
except Exception as e:
    print(f"  non-batch sibling append: REFUSED -> {type(e).__name__}: {e}")

print()
print("=== batch: op 0 append_tree (earlier section) + op 1 sibling append ===")
p2 = build()
u2 = find_uuids(p2)
status, res = run_batch(p2, u2["P"], u2["C"], u2["goose_h"])
print(f"  batch result: {status}")
if status == "REFUSED":
    print(f"  error: {type(res).__name__}: {res}")
    print()
    print("=== instrumented re-run ===")
    p3 = build()
    u3 = find_uuids(p3)
    instrument(p3, u3["P"], u3["C"], u3["goose_h"])

print()
print("=== variant: op 0 = single md_append to the earlier section ===")
p4 = build()
u4 = find_uuids(p4)
d4 = MarkoDoc(p4)
try:
    d4.apply_ops([
        ("_mutate_impl", {"parent": u4["goose_h"], "element": "bullet",
                          "content": "goose addition via section",
                          "position": "last"}),
        ("_mutate_impl", {"parent": u4["P"], "element": "bullet",
                          "content": "variant anchored", "position": "last",
                          "sibling": u4["C"]}),
    ])
    print("  variant batch: OK")
except Exception as e:
    print(f"  variant batch: REFUSED -> {type(e).__name__}: {e}")

print()
print("=== variant: op 0 to a LATER section (Terminology) ===")
p5 = build()
import re
text5 = io.open(p5, encoding="utf-8").read()
term_h = None
for m in re.finditer(r"\^\[([0-9a-f-]{36})\]\s*(.*)", text5):
    if m.group(2).strip().startswith("Terminology"):
        term_h = m.group(1)
d5 = MarkoDoc(p5)
try:
    d5.apply_ops([
        ("_append_tree_impl", {
            "parent": term_h,
            "nodes": [{"ref": f"xT{i}", "element": "bullet",
                       "content": f"term addition {i}"} for i in range(6)],
        }),
        ("_mutate_impl", {"parent": u5["P"] if (u5 := find_uuids(p5)) else None,
                          "element": "bullet", "content": "later-variant anchored",
                          "position": "last", "sibling": u5["C"]}),
    ])
    print("  later-section batch: OK")
except Exception as e:
    print(f"  later-section batch: REFUSED -> {type(e).__name__}: {e}")