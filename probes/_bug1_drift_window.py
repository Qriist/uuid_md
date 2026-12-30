"""Bug #1 mechanism probe #3: the drift window, engineered precisely.

_find_owner resolves by base-text marker position. After op 0, the tree
contains fragment-built nodes whose source_spans are fragment-local:
span end ~= 44 + len(content). If a marker's base-text position falls
inside such a span AND the node is walked earlier (op 0's section precedes
P/C), resolution misfires:

  case A: span end in (pos_P, pos_C] -> parent P misresolves to the
          fragment node; sibling C resolves correctly; the scope walk runs
          from the WRONG parent -> bogus "sibling is outside the parent
          bullet's subtree" refusal (the reported failure).
  case B: same window, op 1 WITHOUT sibling (plain parent append) ->
          SILENT misplacement: the bullet lands under the wrong parent.
  case C: span end > pos_C -> both misresolve (sibling==parent identity).
"""
import io
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from uuid_md.marko_doc import MarkoDoc, mint, _find_owner, _bchildren

DOC = """# T

## Goose

- goose seed

## Win

### Sub

- parent bullet P
  - child C
"""


def build():
    tmp = tempfile.mkdtemp(prefix="uuidmd_bug1c_")
    p = os.path.join(tmp, "doc.md")
    out = []
    for ln in DOC.split("\n"):
        m = re.match(r"^(\s*(?:#{1,6}\s+|[-*+]\s+))(.*)$", ln)
        if m:
            ln = f"{m.group(1)}^[{mint()}] {m.group(2)}"
        out.append(ln)
    text = "\n".join(out)
    io.open(p, "w", encoding="utf-8", newline="").write(text)
    u = {}
    for m in re.finditer(r"\^\[([0-9a-f-]{36})\]\s*(.*)", text):
        c = m.group(2).strip()
        if c.startswith("parent bullet"):
            u["P"] = m.group(1)
        elif c.startswith("child C"):
            u["C"] = m.group(1)
        elif c.startswith("Goose"):
            u["goose_h"] = m.group(1)
    return p, text, u


p, text, u = build()
pos_P = text.find(f"^[{u['P']}]")
pos_C = text.find(f"^[{u['C']}]")
print(f"pos_P = {pos_P}, pos_C = {pos_C}")

# fragment span end ~= 44 + len(content) (bullet syntax + marker + content + \n)
# case A window: span end in (pos_P, pos_C]  ->  len in (pos_P-44, pos_C-44]
lo, hi = pos_P - 44, pos_C - 44
lenA = lo + (hi - lo) // 2  # mid-window
print(f"case A content length: {lenA} (window ({lo}, {hi}], span end ~= {44 + lenA})")

print()
print("=== case A: parent misresolves, sibling correct -> bogus scope refusal ===")
pA, _, uA = build()
dA = MarkoDoc(pA)
try:
    dA.apply_ops([
        ("_append_tree_impl", {
            "parent": uA["goose_h"],
            "nodes": [{"ref": "xG", "element": "bullet", "content": "x" * lenA}],
        }),
        ("_mutate_impl", {"parent": uA["P"], "element": "bullet",
                          "content": "anchored", "position": "last",
                          "sibling": uA["C"]}),
    ])
    print("  case A: OK (no misfire -- window missed?)")
except Exception as e:
    print(f"  case A: REFUSED -> {type(e).__name__}: {e}")

print()
print("=== case B: same window, NO sibling -> silent misplacement? ===")
pB, _, uB = build()
dB = MarkoDoc(pB)
try:
    dB.apply_ops([
        ("_append_tree_impl", {
            "parent": uB["goose_h"],
            "nodes": [{"ref": "xG", "element": "bullet", "content": "x" * lenA}],
        }),
        ("_mutate_impl", {"parent": uB["P"], "element": "bullet",
                          "content": "silent-placement-probe", "position": "last"}),
    ])
    tB = io.open(pB, encoding="utf-8").read()
    # where did it land? under P (correct) or under the goose fragment (wrong)?
    lines = tB.split("\n")
    idx = next((i for i, l in enumerate(lines) if "silent-placement-probe" in l), None)
    if idx is None:
        print("  case B: element not found?!")
    else:
        # correct: nested under P (indent 2, after 'child C'); wrong: under goose
        ctx = [re.sub(r"\^\[[0-9a-f-]{36}\]\s*", "", lines[j]) for j in range(max(0, idx - 3), min(len(lines), idx + 2))]
        print("  case B: landed -- context:")
        for c in ctx:
            print(f"    | {c}")
        landed_under_p = idx > next(i for i, l in enumerate(lines) if "child C" in l) and \
            next((i for i, l in enumerate(lines) if "parent bullet" in l), 10**9) < idx
        print(f"  case B: {'SILENT MISPLACEMENT (landed under wrong parent)' if not landed_under_p else 'landed correctly under P'}")
except Exception as e:
    print(f"  case B: REFUSED -> {type(e).__name__}: {e}")

print()
print("=== case C: span end > pos_C -> both misresolve ===")
pC, _, uC = build()
dC = MarkoDoc(pC)
try:
    dC.apply_ops([
        ("_append_tree_impl", {
            "parent": uC["goose_h"],
            "nodes": [{"ref": "xG", "element": "bullet", "content": "x" * (pos_C + 10)}],
        }),
        ("_mutate_impl", {"parent": uC["P"], "element": "bullet",
                          "content": "case-c", "position": "last",
                          "sibling": uC["C"]}),
    ])
    print("  case C: OK (no misfire -- window missed?)")
except Exception as e:
    print(f"  case C: REFUSED -> {type(e).__name__}: {e}")