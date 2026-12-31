"""Root-first placement edge tests (HANDOFF 17 known edge, fixed 2026-12-31).

The edge: inserting a bullet at document root position "first" on a document
whose FIRST content block is a List but whose TRAILING block is not (e.g.
[List, Para]) used to insert the new List at index 0 -- adjacent to the
existing List, which re-merges into one on re-parse (markdown treats adjacent
same-marker lists as one list; a blank line only makes it loose). Fix: the
"first" intent is honored by joining the existing leading list AT ITS HEAD
(the item becomes the document's first list item) -- the only placement that
is both "first" and non-adjacent-free."""
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import marko

from uuid_md import mcp_server as srv
from uuid_md.marko_doc import MarkoDoc

failures = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))
    if not cond:
        failures.append(name)


tmp = tempfile.mkdtemp(prefix="uuidmd_rootfirst_")


def fresh(name):
    p = os.path.join(tmp, name)
    io.open(p, "w", newline="").close()
    return p


# --- 1. the HANDOFF 17 repro shape: [List, Para] + insert-first ---
p = fresh("edge.md")
d = MarkoDoc(p)
a = d.append("root", "bullet", "first list item")
b = d.append("root", "bullet", "second list item")
para = d.append("root", "paragraph", "a trailing paragraph")
new = d.insert("root", "bullet", "the first insert")

text = io.open(p, encoding="utf-8", newline="").read()
doc = marko.parse(text)
blocks = [c for c in doc.children if c.get_type() != "BlankLine"]
check("edge: no re-merge (one List, not two adjacent)",
      sum(1 for c in blocks if c.get_type() == "List") == 1, str([c.get_type() for c in blocks]))
leading = next(c for c in blocks if c.get_type() == "List")
check("edge: leading list has 3 items", len(leading.children) == 3,
      str(len(leading.children)))
check("edge: the insert is the FIRST item of the leading list",
      text.index("the first insert") < text.index("first list item")
      < text.index("second list item") < text.index("a trailing paragraph"), text)

# --- 2. the fixed point holds on the result ---
d2 = MarkoDoc(p)
before = io.open(p, encoding="utf-8", newline="").read()
d2._emit(d2._parse(before))
after = io.open(p, encoding="utf-8", newline="").read()
check("edge: shaped fixed point on the result", before == after)

# --- 3. uuid stability: the pre-existing items kept their uuids ---
check("edge: pre-existing uuids intact",
      all(u in text for u in (a, b, para)), text)

# --- 4. other root-first shapes are unchanged ---
p2 = fresh("empty.md")
d3 = MarkoDoc(p2)
n = d3.insert("root", "bullet", "first into empty")
t2 = io.open(p2, encoding="utf-8", newline="").read()
check("empty doc: insert-first creates a List at front",
      next(c for c in marko.parse(t2).children
           if c.get_type() != "BlankLine").get_type() == "List", t2)

p3 = fresh("parafirst.md")
d4 = MarkoDoc(p3)
pp = d4.append("root", "paragraph", "starts with a paragraph")
n2 = d4.insert("root", "bullet", "insert before the paragraph")
t3 = io.open(p3, encoding="utf-8", newline="").read()
blocks3 = [c for c in marko.parse(t3).children if c.get_type() != "BlankLine"]
check("para-first doc: new List lands before the paragraph",
      blocks3[0].get_type() == "List" and blocks3[1].get_type() == "Paragraph",
      str([c.get_type() for c in blocks3]))
check("para-first doc: no re-merge (List and Paragraph are distinct)",
      len(blocks3) == 2, str([c.get_type() for c in blocks3]))

# --- 5. append-last on [List, Para] still joins the trailing... wait, no:
#       append-last with a trailing Para creates a NEW list after it ---
p4 = fresh("appendlast.md")
d5 = MarkoDoc(p4)
d5.append("root", "bullet", "item one")
d5.append("root", "paragraph", "a paragraph")
d5.append("root", "bullet", "appended after paragraph")
t4 = io.open(p4, encoding="utf-8", newline="").read()
blocks4 = [c for c in marko.parse(t4).children if c.get_type() != "BlankLine"]
check("append-last after Para: new List after the paragraph, no merge",
      [c.get_type() for c in blocks4] == ["List", "Paragraph", "List"],
      str([c.get_type() for c in blocks4]))

# --- 6. through the MCP surface: the same shape via md_insert ---
p5 = fresh("mcp.md")
d6 = MarkoDoc(p5)
x = d6.append("root", "bullet", "x item")
y = d6.append("root", "bullet", "y item")
pr = d6.append("root", "paragraph", "trailing para")
res = srv.md_insert(p5, "root", "bullet", "mcp first insert")
import json
minted = json.loads(res) if res.strip().startswith("{") else res
t5 = io.open(p5, encoding="utf-8", newline="").read()
blocks5 = [c for c in marko.parse(t5).children if c.get_type() != "BlankLine"]
check("mcp: md_insert first on [List, Para] -- no re-merge",
      sum(1 for c in blocks5 if c.get_type() == "List") == 1,
      str([c.get_type() for c in blocks5]))
check("mcp: the insert heads the leading list",
      t5.index("mcp first insert") < t5.index("x item"), t5)

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all root-first edge checks passed")