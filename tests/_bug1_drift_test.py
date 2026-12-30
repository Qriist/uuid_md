"""Bug #1 regression tests (issue report 2026-12-29): position-resolution
drift inside batch transactions and inside a single append_tree call.

Fragment-built nodes carry fragment-local source_spans; resolving uuid
targets by position in the base text while such nodes sit in the tree can
misresolve. Fixes under test:
- apply_ops re-syncs the (text, tree) pair between ops (re-emit + re-parse);
- append_tree resolves all uuid-addressed parents/siblings against the BASE
  tree before any placement.

The window is computed at runtime from actual marker positions (robust to
uuid length): a fragment node's span end ~= 44 + len(content).
"""
import io
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from uuid_md.marko_doc import MarkoDoc, mint

failures = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))
    if not cond:
        failures.append(name)


DOC = """# T

## Goose

- goose seed

## Win

### Sub

- parent bullet P
  - child C
"""


def build():
    p = os.path.join(tmp, f"d{len(os.listdir(tmp))}.md")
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
        for key, pat in [("P", "parent bullet"), ("C", "child C"),
                         ("goose_h", "Goose"), ("goose_seed", "goose seed")]:
            if c.startswith(pat):
                u[key] = m.group(1)
    return p, text, u


tmp = tempfile.mkdtemp(prefix="uuidmd_bug1r_")
p0, text0, u0 = build()
# marker start = the LAST "^[" before the element's text (its own marker)
pos_P = text0.rfind("^[", 0, text0.find("parent bullet"))
pos_C = text0.rfind("^[", 0, text0.find("child C"))
win_lo, win_hi = pos_P - 44, pos_C - 44  # fragment content-len window
lenA = win_lo + (win_hi - win_lo) // 2


def clean_lines(text):
    return [re.sub(r"\^\[[0-9a-f-]{36}\]\s*", "", l) for l in text.split("\n") if l.strip()]


# --- 1. case A: the reported bogus refusal is gone; placement correct ---
p, text, u = build()
d = MarkoDoc(p)
try:
    d.apply_ops([
        ("_append_tree_impl", {
            "parent": u["goose_h"],
            "nodes": [{"ref": "xG", "element": "bullet", "content": "x" * lenA}],
        }),
        ("_mutate_impl", {"parent": u["P"], "element": "bullet",
                          "content": "anchored-fixed", "position": "last",
                          "sibling": u["C"]}),
    ])
    t = io.open(p, encoding="utf-8").read()
    lines = clean_lines(t)
    ic = next(i for i, l in enumerate(lines) if l.strip().endswith("child C"))
    inew = next((i for i, l in enumerate(lines) if "anchored-fixed" in l), None)
    check("case A: batch succeeds (no bogus refusal)", True)
    check("case A: bullet placed directly after C", inew == ic + 1, f"ic={ic}, inew={inew}")
    check("case A: bullet nested under P (indented)", lines[inew].startswith("  - "), lines[inew])
except Exception as e:
    check("case A: batch succeeds (no bogus refusal)", False, f"{type(e).__name__}: {e}")

# --- 2. case B: silent misplacement is gone; placement correct ---
p, text, u = build()
d = MarkoDoc(p)
try:
    d.apply_ops([
        ("_append_tree_impl", {
            "parent": u["goose_h"],
            "nodes": [{"ref": "xG", "element": "bullet", "content": "x" * lenA}],
        }),
        ("_mutate_impl", {"parent": u["P"], "element": "bullet",
                          "content": "silent-fixed", "position": "last"}),
    ])
    t = io.open(p, encoding="utf-8").read()
    lines = clean_lines(t)
    ip = next(i for i, l in enumerate(lines) if "parent bullet" in l)
    inew = next(i for i, l in enumerate(lines) if "silent-fixed" in l)
    check("case B: bullet landed under P, not under the goose fragment",
          inew > ip and lines[inew].startswith("  - "), f"ip={ip}, inew={inew}, {lines[inew]!r}")
except Exception as e:
    check("case B: placement correct", False, f"{type(e).__name__}: {e}")

# --- 3. case C: span covering both positions resolves correctly ---
p, text, u = build()
pos_C_now = text.find(f"^[{u['C']}]")
d = MarkoDoc(p)
try:
    d.apply_ops([
        ("_append_tree_impl", {
            "parent": u["goose_h"],
            "nodes": [{"ref": "xG", "element": "bullet", "content": "x" * (pos_C_now + 10)}],
        }),
        ("_mutate_impl", {"parent": u["P"], "element": "bullet",
                          "content": "case-c-fixed", "position": "last",
                          "sibling": u["C"]}),
    ])
    t = io.open(p, encoding="utf-8").read()
    lines = clean_lines(t)
    ic = next(i for i, l in enumerate(lines) if l.strip().endswith("child C"))
    inew = next(i for i, l in enumerate(lines) if "case-c-fixed" in l)
    check("case C: batch succeeds with correct placement", inew == ic + 1, f"ic={ic}, inew={inew}")
except Exception as e:
    check("case C: batch succeeds with correct placement", False, f"{type(e).__name__}: {e}")

# --- 4. append_tree INTERNAL drift: uuid sibling resolved against the base
# tree, not against the tree that already holds earlier-placed fragment nodes
p, text, u = build()
d = MarkoDoc(p)
try:
    res = d.append_tree("root", [
        # node 1: a long-content bullet placed in the EARLIER Goose section
        # (fragment span stretched past pos_C); node 2 anchors on C by uuid
        {"ref": "xEarly", "element": "bullet", "content": "y" * (pos_C_now + 10),
         "parent": u["goose_h"]},
        {"ref": "xAnchor", "element": "bullet", "content": "tree-anchor-fixed",
         "sibling": u["C"]},
    ])
    t = io.open(p, encoding="utf-8").read()
    lines = clean_lines(t)
    ic = next(i for i, l in enumerate(lines) if l.strip().endswith("child C"))
    inew = next(i for i, l in enumerate(lines) if "tree-anchor-fixed" in l)
    check("append_tree internal: uuid sibling resolved against base tree",
          inew == ic + 1 and lines[inew].startswith("  - "),
          f"ic={ic}, inew={inew}, {lines[inew]!r}")
except Exception as e:
    check("append_tree internal: uuid sibling resolved against base tree",
          False, f"{type(e).__name__}: {e}")

# --- 5. uuid-addressed parent in the same call also pre-resolved ---
p, text, u = build()
d = MarkoDoc(p)
try:
    res = d.append_tree("root", [
        {"ref": "xEarly", "element": "bullet", "content": "z" * (pos_C_now + 10),
         "parent": u["goose_h"]},
        {"ref": "xUnderP", "element": "bullet", "content": "under-p-fixed",
         "parent": u["P"]},
    ])
    t = io.open(p, encoding="utf-8").read()
    lines = clean_lines(t)
    ip = next(i for i, l in enumerate(lines) if "parent bullet" in l)
    inew = next(i for i, l in enumerate(lines) if "under-p-fixed" in l)
    check("append_tree internal: uuid parent resolved against base tree",
          inew > ip and lines[inew].startswith("  - "),
          f"ip={ip}, inew={inew}, {lines[inew]!r}")
except Exception as e:
    check("append_tree internal: uuid parent resolved against base tree",
          False, f"{type(e).__name__}: {e}")

# --- 6. unknown uuid still fails closed with the same messages ---
p, text, u = build()
d = MarkoDoc(p)
try:
    d.append_tree("root", [{"ref": "xN", "element": "bullet", "content": "n",
                            "sibling": "00000000-0000-7000-8000-000000000000"}])
    check("unknown sibling uuid still refused", False, "no raise")
except KeyError as e:
    check("unknown sibling uuid still refused", "sibling uuid not found" in str(e), str(e))
try:
    d.append_tree("root", [{"ref": "xN", "element": "bullet", "content": "n",
                            "parent": "00000000-0000-7000-8000-000000000000"}])
    check("unknown parent uuid still refused", False, "no raise")
except KeyError as e:
    check("unknown parent uuid still refused", "parent uuid not found" in str(e), str(e))

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all bug-1 drift checks passed")