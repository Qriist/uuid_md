r"""Sibling-anchored placement tests (ruled 2026-12-23, HANDOFF 17):

parent scopes, sibling positions -- the new element goes DIRECTLY AFTER the
sibling: JOIN the sibling's type if it can (bullet sibling + bullet element
joins that list, next item after the sibling), else a new standalone block
starts after the sibling's top-level block. Refusals: scope mismatch
(sibling outside the parent's range/subtree; sibling = parent bullet
itself), re-merge adjacency (standalone bullet next to a same-marker list),
forward xref sibling in a tree, sibling = missing uuid.

Includes the report's validation case: a pointer bullet after a section's
intro paragraph, before a sub-heading's list -- standalone on re-parse.

NOTE: content locators search MARKER-STRIPPED text (uuid hex can contain
search patterns -- the section-test lesson).

Runnable from the repo root: python tests/_sibling_test.py
"""
import io, os, re, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

import marko
from marko.block import BlockElement
from uuid_md.marko_doc import MarkoDoc, MARK_RE

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = os.path.join(HERE, "_sibling_test.md")
MARK = re.compile(r"\^\[([0-9a-f-]{36})\]")

if os.path.exists(TMP):
    os.remove(TMP)

doc = MarkoDoc(TMP)

# ---- fixture ----
# ## Section A
#   Intro paragraph A.        (para_intro -- followed by a list: merge-refusal case)
#   - a1 / - a2 (with - a2 child nested under a2)
#   ### Sub A1
#   - sub bullet.
# ## Report Case
#   Intro paragraph RC.       (para_rc -- followed by a heading: the report's case)
#   ### Terminology
#   - term1 / - term2
# ## Section B
#   - b1 bullet.
h_title = doc.append("root", "heading", "Title", level=1)
h_a = doc.append("root", "heading", "Section A", level=2)
para_intro = doc.append("root", "paragraph", "Intro paragraph A.")
a1 = doc.append("root", "bullet", "a1 bullet.")
a2 = doc.append("root", "bullet", "a2 bullet.")
a2c = doc.append(a2, "bullet", "a2 child bullet.")
sub_h = doc.append("root", "heading", "Sub A1", level=3)
sub_b = doc.append("root", "bullet", "sub bullet.")
h_rc = doc.append("root", "heading", "Report Case", level=2)
para_rc = doc.append("root", "paragraph", "Intro paragraph RC.")
term_h = doc.append("root", "heading", "Terminology", level=3)
term1 = doc.append("root", "bullet", "term1.")
term2 = doc.append("root", "bullet", "term2.")
h_b = doc.append("root", "heading", "Section B", level=2)
b1 = doc.append("root", "bullet", "b1 bullet.")

def read():
    return io.open(TMP, encoding="utf-8", newline="").read()

def content_of(el, text=None):
    """Marker-stripped, whitespace-normalized text of a node."""
    t = text if text is not None else read()
    s, e = el.source_span
    return re.sub(r"\s+", " ", MARK_RE.sub("", t[s:e], count=1)).strip()

def item_text(it, text=None):
    """A ListItem's OWN text (its paragraph child's span -- the ListItem
    span would include the '- ' marker and any nested sub-items)."""
    t = text if text is not None else read()
    para = next((c for c in it.children
                 if isinstance(c, BlockElement) and c.get_type() == "Paragraph"), None)
    if para is None:
        return ""
    s, e = para.source_span
    return re.sub(r"\s+", " ", MARK_RE.sub("", t[s:e], count=1)).strip()

def top_blocks(text=None):
    t = text if text is not None else read()
    return [c for c in marko.parse(t).children
            if isinstance(c, BlockElement) and c.get_type() != "BlankLine"]

def list_items(lst):
    return [c for c in lst.children if isinstance(c, BlockElement)
            and c.get_type() == "ListItem"]

def find_list_containing(content_probe, text=None):
    for blk in top_blocks(text):
        if blk.get_type() == "List" and any(
                content_probe in content_of(it, text) for it in list_items(blk)):
            return blk
    return None

def expect_raise(fn, needle, label):
    before = read()
    try:
        fn()
    except Exception as e:
        assert needle.lower() in str(e).lower(), f"{label}: wrong error {e!r} (want {needle!r})"
        assert read() == before, f"{label}: FILE CHANGED on refusal"
        print(f"  {label}: refused ({type(e).__name__}), file untouched  OK")
        return
    raise AssertionError(f"{label}: did NOT raise (wanted {needle!r})")

before_markers = set(MARK.findall(read()))

# ---- 1. join: bullet sibling + bullet element -> next item in that list ----
j1 = doc.append("root", "bullet", "joined after a1.", sibling=a1)
items = list_items(find_list_containing("a1 bullet."))
contents = [item_text(it) for it in items]
assert contents == ["a1 bullet.", "joined after a1.", "a2 bullet."], f"join failed: {contents}"
print("1. join: bullet sibling + bullet element joins that list after the sibling  OK")

# ---- 2. join a nested list (sibling = depth-1 bullet) ----
j2 = doc.append("root", "bullet", "joined after a2 child.", sibling=a2c)
# a2's nested list: find it
def find_nested(text, parent_content):
    for blk in top_blocks(text):
        if blk.get_type() == "List":
            for it in list_items(blk):
                if parent_content in content_of(it, text):
                    for s in it.children:
                        if isinstance(s, BlockElement) and s.get_type() == "List":
                            return [item_text(x, text) for x in list_items(s)]
    return None
nested = find_nested(read(), "a2 bullet.")
assert nested == ["a2 child bullet.", "joined after a2 child."], f"nested join failed: {nested}"
print("2. join: nested-list sibling joins after the sibling item  OK")

# ---- 3. join under a bullet parent (scope: sibling inside subtree) ----
j3 = doc.append(a2, "bullet", "joined under a2 scope.", sibling=a2c)
nested = find_nested(read(), "a2 bullet.")
assert nested == ["a2 child bullet.", "joined under a2 scope.", "joined after a2 child."], \
    f"bullet-parent join failed: {nested}"
print("3. join: bullet parent scopes, sibling positions inside the subtree  OK")

# ---- 4. the report's validation case: pointer bullet after intro paragraph,
#         before the sub-heading's list -> standalone, in between ----
p1 = doc.append(h_rc, "bullet", "Pointer bullet after intro.", sibling=para_rc)
blocks = top_blocks()
i_para = next(i for i, b in enumerate(blocks)
              if b.get_type() == "Paragraph" and "Intro paragraph RC" in content_of(b))
i_new = i_para + 1
i_termh = next(i for i, b in enumerate(blocks)
               if b.get_type() == "Heading" and b.level == 3
               and "Terminology" in content_of(b))
assert blocks[i_new].get_type() == "List" and "Pointer bullet" in content_of(blocks[i_new]), \
    "pointer bullet not standalone directly after the intro paragraph"
assert i_new < i_termh, "pointer bullet not before the Terminology heading"
# standalone on RE-PARSE: the new list must be a distinct List node (it is, by
# position) AND the file must round-trip: re-emit must not merge it
doc2 = MarkoDoc(TMP)
assert doc2._emit(marko.parse(read())) == read(), "round-trip merged/moved the pointer"
print("4. report case: standalone pointer bullet between intro paragraph and sub-heading  OK")

# ---- 5. merge refusal: standalone bullet adjacent to a same-marker list ----
expect_raise(lambda: doc.append(h_a, "bullet", "would merge.", sibling=para_intro),
             "re-merge", "merge adjacency (para_intro followed by a list)")

# ---- 6. scope refusals ----
expect_raise(lambda: doc.append(h_a, "bullet", "x.", sibling=b1),
             "outside the parent section", "sibling outside parent section")
expect_raise(lambda: doc.append(a1, "bullet", "x.", sibling=a2c),
             "outside the parent bullet", "sibling outside bullet subtree")
expect_raise(lambda: doc.append(a1, "bullet", "x.", sibling=a1),
             "parent bullet itself", "sibling = parent bullet")
expect_raise(lambda: doc.append(a1, "heading", "x.", level=3, sibling=a2),
             "cannot nest under a bullet", "heading sibling under bullet parent")
expect_raise(lambda: doc.append("root", "bullet", "x.", sibling="00000000-0000-0000-0000-000000000000"),
             "sibling uuid not found", "missing sibling uuid")

# ---- 7. position superseded: insert with sibling lands AFTER the sibling ----
i1 = doc.insert("root", "bullet", "inserted after a2.", sibling=a2)
items = list_items(find_list_containing("a1 bullet."))
contents = [item_text(it) for it in items]
assert "inserted after a2." in contents, "insert-with-sibling lost"
idx_a2 = contents.index("a2 bullet.")
idx_i1 = contents.index("inserted after a2.")
assert idx_i1 == idx_a2 + 1, f"insert did not land directly after sibling: {contents}"
print("7. position superseded: insert with sibling lands directly after the sibling  OK")

# ---- 8. new block after a bullet's list (heading element, root parent) ----
h_after = doc.append("root", "heading", "After The List", level=3, sibling=a2)
blocks = top_blocks()
i_list = next(i for i, b in enumerate(blocks)
              if b.get_type() == "List" and "a1 bullet." in content_of(b))
assert blocks[i_list + 1].get_type() == "Heading" and "After The List" in content_of(blocks[i_list + 1]), \
    "heading not placed directly after the bullet's list block"
print("8. new block after a bullet's top-level list (heading element)  OK")

# ---- 9. paragraph sibling + paragraph element -> separate paragraphs ----
p2 = doc.append("root", "paragraph", "Second paragraph after RC.", sibling=para_rc)
blocks = top_blocks()
i_p = next(i for i, b in enumerate(blocks)
           if b.get_type() == "Paragraph" and "Intro paragraph RC" in content_of(b))
assert blocks[i_p + 1].get_type() == "Paragraph" and "Second paragraph" in content_of(blocks[i_p + 1])
# shaping keeps them separate (blank line between paragraphs -> distinct on re-parse)
paras = [b for b in blocks if b.get_type() == "Paragraph"]
assert len(paras) >= 2
print("9. paragraph sibling + paragraph element: distinct blocks after shaping  OK")

# ---- 10. sibling = the parent heading itself -> section start ----
# (Section A starts with a paragraph -> no adjacent-list merge; Section B
#  starts with a list, which the merge rule correctly refuses -- see 5)
s_start = doc.append(h_a, "bullet", "at section A start.", sibling=h_a)
blocks = top_blocks()
i_ha = next(i for i, b in enumerate(blocks)
            if b.get_type() == "Heading" and "Section A" in content_of(b))
assert blocks[i_ha + 1].get_type() == "List" and "at section A start" in content_of(blocks[i_ha + 1]), \
    "section-start placement failed"
print("10. sibling = parent heading -> new block at section start  OK")

# ---- 11. tree: xref sibling (join), forward-xref refusal, uuid sibling ----
tree_res = doc.append_tree("root", [
    {"ref": "xTreeA", "element": "bullet", "content": "tree-a bullet."},
    {"ref": "xTreeB", "element": "bullet", "content": "tree-b bullet.", "sibling": "xTreeA"},
])
# xTreeA joined b1's list (root placement); xTreeB joined after xTreeA
def b1_list_cs():
    for blk in top_blocks():
        if blk.get_type() == "List":
            cs = [item_text(it) for it in list_items(blk)]
            if "b1 bullet." in cs:
                return cs
    return None

b_list = b1_list_cs()
assert b_list is not None and b_list.index("tree-b bullet.") == b_list.index("tree-a bullet.") + 1, \
    f"tree xref sibling placement failed: {b_list}"
print("11a. tree: xref sibling joins after the referenced node  OK")

expect_raise(lambda: doc.append_tree("root", [
    {"ref": "xFwd1", "element": "bullet", "content": "fwd one.", "sibling": "xFwd2"},
    {"ref": "xFwd2", "element": "bullet", "content": "fwd two."},
]), "earlier node", "tree: forward xref sibling")

doc.append_tree("root", [
    {"ref": "xUuidSib", "element": "bullet", "content": "after b1 via uuid sibling.", "sibling": b1},
])
b_list = b1_list_cs()
assert b_list.index("after b1 via uuid sibling.") == b_list.index("b1 bullet.") + 1, \
    f"tree uuid sibling placement failed: {b_list}"
print("11b. tree: uuid sibling (existing document element)  OK")

# ---- 12. stability + fixed point ----
after = set(MARK.findall(read()))
assert before_markers <= after, f"existing uuids lost: {before_markers - after}"
doc3 = MarkoDoc(TMP)
assert doc3._emit(marko.parse(read())) == read(), "shaped fixed point broken"
print(f"12. stability: {len(before_markers)} existing intact, {len(after) - len(before_markers)} minted; fixed point True  OK")

os.remove(TMP) if os.path.exists(TMP) else None
print("\nALL SIBLING TESTS PASSED")