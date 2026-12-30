"""Split-placement tests (HANDOFF 17 amendment, ruled 2026-12-29; issue
report 2026-12-29 issue 2): a NON-BULLET element with a ListItem sibling in
a TOP-LEVEL list SPLITS that list at the sibling -- the block lands directly
after the sibling item, following items move to a new list below. Fallbacks:
nested-list sibling and last-item sibling keep the block-level placement.
Incident shape (the report's malformation): a heading intended BETWEEN list
items used to land after the entire merged top-level list."""
import io
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import marko
from marko.block import BlockElement
from uuid_md.marko_doc import MarkoDoc

failures = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))
    if not cond:
        failures.append(name)


def fresh():
    p = os.path.join(tmp, f"s{len(os.listdir(tmp))}.md")
    io.open(p, "w", newline="").close()
    return p


def build_section(d):
    """## Sec + top-level list [A, B, C, D]; returns (heading_uuid, [a,b,c,d])."""
    h = d.append("root", "heading", "Sec", level=2)
    items = [d.append("root", "bullet", name) for name in ("A", "B", "C", "D")]
    return h, items


def top_level_kinds(doc):
    return [c.get_type() for c in doc.children
            if isinstance(c, BlockElement) and c.get_type() != "BlankLine"]


def clean(text):
    return re.sub(r"\^\[[0-9a-f-]{36}\]\s*", "", text)


tmp = tempfile.mkdtemp(prefix="uuidmd_split_")

# --- 1. split at a middle item: [A,B], H, [C,D] ---
p = fresh()
d = MarkoDoc(p)
h, items = build_section(d)
d.append("root", "heading", "Sub", level=3, sibling=items[1])
text = io.open(p, encoding="utf-8").read()
doc = marko.parse(text)
kinds = top_level_kinds(doc)
check("split middle: Sec heading, list, heading, list at top level",
      kinds == ["Heading", "List", "Heading", "List"], str(kinds))
c = clean(text)
check("split middle: order A B Sub C D",
      c.index("A") < c.index("B") < c.index("Sub") < c.index("C") < c.index("D"))
# the two lists hold the right items
lists = [ch for ch in doc.children if isinstance(ch, BlockElement) and ch.get_type() == "List"]
def item_names(lst):
    out = []
    for it in lst.children:
        if isinstance(it, BlockElement) and it.get_type() == "ListItem":
            para = next((x for x in it.children if isinstance(x, BlockElement)
                         and x.get_type() == "Paragraph"), None)
            raw = para.children[0].children if para else "?"
            out.append(re.sub(r"\^\[[0-9a-f-]{36}\]\s*", "", raw).strip())
    return out
names1, names2 = item_names(lists[0]), item_names(lists[1])
check("split middle: first list [A,B], second [C,D]",
      names1 == ["A", "B"] and names2 == ["C", "D"], f"{names1} / {names2}")

# --- 2. split at the first item: [A], H, [B,C,D] ---
p2 = fresh()
d2 = MarkoDoc(p2)
h2, it2 = build_section(d2)
d2.insert("root", "heading", "Sub", level=3, sibling=it2[0])
doc2 = marko.parse(io.open(p2, encoding="utf-8").read())
kinds2 = top_level_kinds(doc2)
check("split first: heading, list, heading, list", kinds2 == ["Heading", "List", "Heading", "List"], str(kinds2))

# --- 3. last-item sibling: no split, block after the list ---
p3 = fresh()
d3 = MarkoDoc(p3)
h3, it3 = build_section(d3)
d3.append("root", "heading", "Sub", level=3, sibling=it3[3])
text3 = io.open(p3, encoding="utf-8").read()
doc3 = marko.parse(text3)
kinds3 = top_level_kinds(doc3)
check("last item: heading, single list then heading (no split)",
      kinds3 == ["Heading", "List", "Heading"], str(kinds3))

# --- 4. paragraph variant splits too ---
p4 = fresh()
d4 = MarkoDoc(p4)
h4, it4 = build_section(d4)
d4.append("root", "paragraph", "mid note", sibling=it4[1])
doc4 = marko.parse(io.open(p4, encoding="utf-8").read())
kinds4 = top_level_kinds(doc4)
check("paragraph split: heading, list, para, list",
      kinds4 == ["Heading", "List", "Paragraph", "List"], str(kinds4))

# --- 5. nested-list sibling: fallback to block-level, subtree intact ---
p5 = fresh()
d5 = MarkoDoc(p5)
par = d5.append("root", "bullet", "parent bullet")
kid1 = d5.append(par, "bullet", "kid-one")
kid2 = d5.append(par, "bullet", "kid-two")
d5.append("root", "heading", "Sub", level=3, sibling=kid1)  # parent=root, nested sibling
text5 = io.open(p5, encoding="utf-8").read()
doc5 = marko.parse(text5)
# the heading must be a top-level block AFTER the parent bullet's whole block
kids5 = [c for c in doc5.children if isinstance(c, BlockElement) and c.get_type() != "BlankLine"]
types5 = [c.get_type() for c in kids5]
check("nested sibling: heading after the parent's top-level block",
      types5 == ["List", "Heading"], str(types5))
# the parent bullet's subtree survived intact
t5c = clean(text5)
check("nested sibling: subtree intact (kid-one, kid-two still under parent)",
      t5c.index("parent bullet") < t5c.index("kid-one") < t5c.index("kid-two") < t5c.index("Sub"))

# --- 6. tree-call variant: heading node with a document-uuid sibling splits ---
p6 = fresh()
d6 = MarkoDoc(p6)
h6, it6 = build_section(d6)
res6 = d6.append_tree("root", [
    {"ref": "xH", "element": "heading", "content": "TreeSub", "level": 3,
     "sibling": it6[1]},
])
doc6 = marko.parse(io.open(p6, encoding="utf-8").read())
kinds6 = top_level_kinds(doc6)
check("tree call: split via sibling uuid", kinds6 == ["Heading", "List", "Heading", "List"], str(kinds6))

# --- 7. fixed point: re-emission of the split file is byte-identical ---
p7 = fresh()
d7 = MarkoDoc(p7)
h7, it7 = build_section(d7)
d7.append("root", "heading", "Sub", level=3, sibling=it7[1])
t7 = io.open(p7, encoding="utf-8").read()
ltxt, ldoc = d7._load_mut()
check("fixed point after split", d7._emit(ldoc) == ltxt)

# --- 8. bullet-join regression guard: sibling bullet still JOINS (no split) ---
p8 = fresh()
d8 = MarkoDoc(p8)
h8, it8 = build_section(d8)
d8.append("root", "bullet", "E", sibling=it8[1])  # bullet element: joins
doc8 = marko.parse(io.open(p8, encoding="utf-8").read())
kinds8 = top_level_kinds(doc8)
check("bullet sibling still joins (heading + single list, no split)",
      kinds8 == ["Heading", "List"], str(kinds8))
c8 = clean(io.open(p8, encoding="utf-8").read())
check("joined bullet lands directly after the sibling",
      c8.index("B") < c8.index("E") < c8.index("C"))

# --- 9. the incident shape: the new subsection's range is NON-EMPTY ---
# (the report's malformation produced an empty range: heading adjacent to the
#  next same-level heading; the split must leave the following items inside)
p9 = fresh()
d9 = MarkoDoc(p9)
h9, it9 = build_section(d9)
d9.append("root", "heading", "Next", level=2)  # a following same-level heading
sub = d9.append("root", "heading", "Sub", level=3, sibling=it9[1])
# section-range check: the Sub heading's range must contain C and D
t9 = io.open(p9, encoding="utf-8").read()
c9 = clean(t9)
isub = c9.index("Sub")
inext = c9.index("Next")
rng = c9[isub:inext]
check("incident shape: subsection range contains the following items",
      "C" in rng and "D" in rng, repr(rng))

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all split-placement checks passed")