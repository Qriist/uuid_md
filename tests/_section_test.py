r"""Section-aware placement tests (ruled 2026-12-23, HANDOFF 16):

parent = heading uuid -> placement over the section's derived range (the
heading plus sibling blocks up to the next same-or-higher-level heading).
append = end of section (bullets join the section's trailing list);
insert = beginning of section (bullets join the leading list at 0).

Covers: trailing-list join, new-list-after-paragraph, leading-list join,
empty sections, heading/paragraph elements into a section, deeper
sub-headings not terminating the range, the tightened parent model
(paragraph parent rejected; heading/paragraph under a bullet rejected),
uuid stability, and the shaped fixed point.

Runnable from the repo root: python tests/_section_test.py
"""
import io, os, re, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

import marko
from marko.block import BlockElement
from uuid_md.marko_doc import MarkoDoc, MARK_RE

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = os.path.join(HERE, "_section_test.md")
MARK = re.compile(r"\^\[([0-9a-f-]{36})\]")

if os.path.exists(TMP):
    os.remove(TMP)

doc = MarkoDoc(TMP)

# ---- build a document with two sections ----
h_title = doc.append("root", "heading", "Title", level=1)
h_a = doc.append("root", "heading", "Section A", level=2)
a1 = doc.append("root", "bullet", "a1 bullet.")
a2 = doc.append("root", "bullet", "a2 bullet.")
para_a = doc.append("root", "paragraph", "Section A paragraph.")
h_b = doc.append("root", "heading", "Section B", level=2)
b1 = doc.append("root", "bullet", "b1 bullet.")

def read():
    return io.open(TMP, encoding="utf-8", newline="").read()

def markers():
    return set(MARK.findall(read()))

def text_of(el):
    t = read()
    s, e = el.source_span if hasattr(el, "source_span") and el.source_span else (0, 0)
    return t[s:e]

def content_of(el):
    """Item text with the ^[uuid] marker STRIPPED -- searching raw text for
    content patterns is non-deterministic: a uuid can contain the pattern
    (e.g. "a5" inside hex). Always search content, never raw."""
    return MARK_RE.sub("", text_of(el))

before = markers()

# ---- 1. append bullet to section A: ends with a paragraph -> new list
#         after the paragraph, still inside section A (before the B heading) ----
a3 = doc.append(h_a, "bullet", "a3 appended to section A.")
t = read()
# structural check: parse and verify a3 is a top-level bullet between
# para_a and the B heading
parsed = marko.parse(t)
top = [c for c in parsed.children
       if isinstance(c, BlockElement) and c.get_type() != "BlankLine"]
types = [c.get_type() for c in top]
# expect: H1, H2(A), List(a1,a2), Para, List(a3), H2(B), List(b1)
assert types.count("List") == 3, f"expected 3 top-level lists, got {types}"
lists = [c for c in top if c.get_type() == "List"]
items_mid = [c for c in lists[1].children if c.get_type() == "ListItem"]
assert len(items_mid) == 1 and "a3" in content_of(items_mid[0]), "a3 not in its own list"
# a3 must sit between the paragraph and the B heading in document order
i_para = next(i for i, c in enumerate(top)
              if c.get_type() == "Paragraph" and "Section A paragraph" in text_of(c))
i_b = next(i for i, c in enumerate(top)
           if c.get_type() == "Heading" and c.level == 2 and "Section B" in text_of(c))
order_ok = i_para < top.index(lists[1]) < i_b
assert order_ok, f"a3 list not between para and B heading: {types}"
print("1. append-to-section (trailing paragraph): new list after para, in-section  OK")

# ---- 2. append another bullet to section A: now the trailing block is a
#         List -> a4 JOINS it (list-join within the section) ----
a4 = doc.append(h_a, "bullet", "a4 joins a3's list.")
t = read()
parsed = marko.parse(t)
top = [c for c in parsed.children
       if isinstance(c, BlockElement) and c.get_type() != "BlankLine"]
lists = [c for c in top if c.get_type() == "List"]
mid = lists[1]
items = [c for c in mid.children if c.get_type() == "ListItem"]
assert len(items) == 2, f"expected a3+a4 joined (2), got {len(items)}"
assert "a4" in content_of(items[1]), "a4 not joined at the end"
print("2. append-to-section (trailing list): list-join within the section  OK")

# ---- 3. insert bullet into section A: leading block is List(a1,a2) ->
#         joins it at position 0 ----
a0 = doc.insert(h_a, "bullet", "a0 inserted at section start.")
t = read()
parsed = marko.parse(t)
top = [c for c in parsed.children
       if isinstance(c, BlockElement) and c.get_type() != "BlankLine"]
lists = [c for c in top if c.get_type() == "List"]
first_items = [c for c in lists[0].children if c.get_type() == "ListItem"]
assert len(first_items) == 3, f"expected a0+a1+a2 joined, got {len(first_items)}"
assert "a0" in content_of(first_items[0]), "a0 not at position 0 of the leading list"
print("3. insert-to-section (leading list): joins at position 0  OK")

# ---- 4. heading + paragraph elements into a section ----
sub_h = doc.append(h_a, "heading", "Sub A", level=3)
para_in = doc.insert(h_a, "paragraph", "Paragraph at section start.")
t = read()
parsed = marko.parse(t)
top = [c for c in parsed.children
       if isinstance(c, BlockElement) and c.get_type() != "BlankLine"]
types = [c.get_type() for c in top]
assert sub_h in [m for m in MARK.findall(t)], "sub-heading uuid missing"
assert para_in in MARK.findall(t), "inserted paragraph uuid missing"
# Sub A (level 3) must sit INSIDE section A's range (before the B heading)
idx_sub = next(i for i, c in enumerate(top)
               if c.get_type() == "Heading" and c.level == 3)
idx_b = next(i for i, c in enumerate(top)
             if c.get_type() == "Heading" and c.level == 2 and "Section B" in text_of(c))
assert idx_sub < idx_b, "level-3 sub-heading escaped section A"
print("4. heading/paragraph elements into a section (sub-heading stays in range)  OK")

# ---- 5. empty section: append + insert both land right after the heading ----
h_c = doc.append("root", "heading", "Section C", level=2)
h_d = doc.append("root", "heading", "Section D", level=2)
c_bullet = doc.append(h_c, "bullet", "c in empty section.")
t = read()
parsed = marko.parse(t)
top = [c for c in parsed.children
       if isinstance(c, BlockElement) and c.get_type() != "BlankLine"]
idx_c = next(i for i, c in enumerate(top) if "Section C" in text_of(c))
idx_d = next(i for i, c in enumerate(top) if "Section D" in text_of(c))
between = top[idx_c + 1:idx_d]
assert len(between) == 1 and between[0].get_type() == "List", \
    f"expected one list right after C heading, got {[c.get_type() for c in between]}"
print("5. empty section: append lands right after the heading  OK")

# ---- 6. deeper sub-headings do NOT terminate the parent section ----
# Section A now contains: list(a0,a1,a2), para_in, Sub A (h3) + its content?,
# list(a3,a4). Append a bullet to Section A -> end of the WHOLE A range
# (after the h3 sub-heading's content), still before B.
a5 = doc.append(h_a, "bullet", "a5 at end of A's full range.")
t = read()
parsed = marko.parse(t)
top = [c for c in parsed.children
       if isinstance(c, BlockElement) and c.get_type() != "BlankLine"]
idx_a5 = next(i for i, c in enumerate(top)
              if c.get_type() == "List"
              and any(isinstance(it, BlockElement) and it.get_type() == "ListItem"
                      and "a5" in content_of(it) for it in c.children))
idx_b = next(i for i, c in enumerate(top)
             if c.get_type() == "Heading" and c.level == 2 and "Section B" in text_of(c))
idx_sub = next(i for i, c in enumerate(top)
               if c.get_type() == "Heading" and c.level == 3)
assert idx_sub < idx_a5 < idx_b, f"a5 not at end of A's range: sub={idx_sub} a5={idx_a5} b={idx_b}"
print("6. section range spans deeper sub-headings; append lands at range end  OK")

# ---- 7. tightened parent model ----
def expect_raise(fn, needle, label):
    try:
        fn()
    except Exception as e:
        assert needle.lower() in str(e).lower(), f"{label}: wrong error {e!r}"
        print(f"  {label}: refused ({type(e).__name__})  OK")
        return
    raise AssertionError(f"{label}: did NOT raise")

expect_raise(lambda: doc.append(para_a, "bullet", "x."), "paragraph",
             "paragraph parent")
expect_raise(lambda: doc.append(a1, "heading", "x.", level=3), "cannot nest",
             "heading under bullet")
expect_raise(lambda: doc.insert(para_a, "bullet", "x."), "paragraph",
             "paragraph parent (insert)")

# ---- 8. stability + fixed point ----
after = markers()
assert before <= after, f"existing uuids lost: {before - after}"
print(f"8. stability: {len(before)} existing intact, {len(after) - len(before)} minted  OK")
doc2 = MarkoDoc(TMP)
assert doc2._emit(marko.parse(read())) == read(), "shaped fixed point broken"
print("   fixed point: True")

os.remove(TMP) if os.path.exists(TMP) else None
print("\nALL SECTION TESTS PASSED")