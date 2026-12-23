r"""append_tree tests (HANDOFF 13): the transient x-ref tree verb.

Covers: basic nesting via refs, forward refs, grafting onto an existing
bullet, mixed element types, ref->uuid map resolving to real markers,
sibling order = array order, list-join semantics, existing-uuid stability,
and all-or-nothing atomicity (bad ref / cycle / duplicate ref / bad ref-syntax
write nothing).

Runnable from the repo root: python tests/_tree_test.py
"""
import io, os, re, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

import marko
from marko.block import BlockElement
from uuid_md.marko_doc import MarkoDoc, MARK_RE

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = os.path.join(HERE, "_tree_test.md")
UUID_RE = re.compile(r"\^\[([0-9a-f-]{36})\]")

def fresh(text=None):
    if os.path.exists(TMP):
        os.remove(TMP)
    if text is not None:
        io.open(TMP, "w", encoding="utf-8", newline="").write(text)
    return MarkoDoc(TMP)

def read():
    return io.open(TMP, encoding="utf-8", newline="").read()

def structure(doc_parsed):
    """(type, depth) list for top-level + nested blocks."""
    out = []
    def walk(el, depth):
        for ch in el.children:
            if not isinstance(ch, BlockElement):
                continue
            t = ch.get_type()
            if t == "BlankLine":
                continue
            if t == "ListItem":
                out.append(("bullet", depth))
                for s in ch.children:
                    if isinstance(s, BlockElement) and s.get_type() == "List":
                        walk(s, depth + 1)
            elif t == "List":
                walk(ch, depth)
            elif t == "Heading":
                out.append(("heading", ch.level))
            elif t == "Paragraph":
                out.append(("paragraph", 0))
    walk(doc_parsed, 0)
    return out

def expect_raise(fn, needle, label):
    before = read() if os.path.exists(TMP) else None
    try:
        fn()
    except Exception as e:
        assert needle.lower() in str(e).lower(), f"{label}: wrong error {e!r} (want {needle!r})"
        if before is not None:
            assert read() == before, f"{label}: FAILED ATOMICITY -- file changed"
        print(f"  {label}: refused ({type(e).__name__}), file untouched  OK")
        return
    raise AssertionError(f"{label}: did NOT raise (wanted {needle!r})")

# --- 1. basic tree: root bullet + nested children via refs ---
print("basic tree:")
d = fresh()
result = d.append_tree("root", [
    {"ref": "xTop", "element": "bullet", "content": "**Top** -- a top bullet."},
    {"ref": "xKid1", "element": "bullet", "content": "kid one.", "parent": "xTop"},
    {"ref": "xKid2", "element": "bullet", "content": "kid two.", "parent": "xTop"},
    {"ref": "xGrand", "element": "bullet", "content": "grandchild.", "parent": "xKid1"},
])
assert set(result) == {"xTop", "xKid1", "xKid2", "xGrand"}, f"map wrong: {result}"
text = read()
for ref, uid in result.items():
    assert f"^[{uid}]" in text, f"{ref} uuid {uid} not in document"
struct = structure(marko.parse(text))
bullets = [(t, dep) for t, dep in struct if t == "bullet"]
assert bullets == [("bullet", 0), ("bullet", 1), ("bullet", 2), ("bullet", 1)], \
    f"structure wrong: {bullets}"
print(f"  4 nodes, depths {[dep for _, dep in bullets]} (expect 0,1,2,1)  OK")
print(f"  ref->uuid map: {len(result)} entries, all resolve in document  OK")

# --- 2. forward refs (child listed before parent) ---
print("forward refs:")
d = fresh()
result = d.append_tree("root", [
    {"ref": "xC", "element": "bullet", "content": "child first in array.", "parent": "xP"},
    {"ref": "xP", "element": "bullet", "content": "parent later in array."},
])
struct = structure(marko.parse(read()))
bullets = [(t, dep) for t, dep in struct if t == "bullet"]
assert ("bullet", 1) in bullets, f"forward-ref nesting failed: {bullets}"
print(f"  child-under-parent via forward ref: depths {[dep for _, dep in bullets]}  OK")

# --- 3. mixed element types + heading level ---
print("mixed types:")
d = fresh()
result = d.append_tree("root", [
    {"ref": "xH", "element": "heading", "content": "Section", "level": 2},
    {"ref": "xP", "element": "paragraph", "content": "A paragraph under root."},
    {"ref": "xB", "element": "bullet", "content": "A bullet."},
])
struct = structure(marko.parse(read()))
assert ("heading", 2) in struct and ("paragraph", 0) in struct and ("bullet", 0) in struct, \
    f"mixed types wrong: {struct}"
print(f"  heading L2 + paragraph + bullet in one call  OK")

# --- 4. graft onto an existing bullet ---
print("graft:")
d = fresh()
existing = d.append("root", "bullet", "existing parent.")
result = d.append_tree(existing, [
    {"ref": "xG", "element": "bullet", "content": "grafted child."},
])
text = read()
struct = structure(marko.parse(text))
assert ("bullet", 1) in struct, f"graft failed: {struct}"
assert f"^[{existing}]" in text, "existing element disturbed"
print(f"  child grafted under existing bullet (depth 1), existing id intact  OK")

# --- 5. list-join: two root bullets in one tree join one list ---
print("list-join:")
d = fresh()
d.append("root", "bullet", "pre-existing bullet.")
result = d.append_tree("root", [
    {"ref": "xA", "element": "bullet", "content": "tree bullet A."},
    {"ref": "xB", "element": "bullet", "content": "tree bullet B."},
])
parsed = marko.parse(read())
lists = [c for c in parsed.children if c.get_type() == "List"]
assert len(lists) == 1, f"expected one joined list, got {len(lists)}"
items = [c for c in lists[0].children if c.get_type() == "ListItem"]
assert len(items) == 3, f"expected 3 items in joined list, got {len(items)}"
print(f"  pre-existing + 2 tree bullets = one list of {len(items)}  OK")

# --- 6. existing-uuid stability ---
print("stability:")
d = fresh()
h = d.append("root", "heading", "Stable", level=2)
b1 = d.append("root", "bullet", "first.")
before = set(UUID_RE.findall(read()))
d.append_tree("root", [
    {"ref": "xN1", "element": "bullet", "content": "new one.", "parent": "xN2"},
    {"ref": "xN2", "element": "bullet", "content": "new two."},
])
after = set(UUID_RE.findall(read()))
assert before <= after, f"existing uuids lost: {before - after}"
assert len(after - before) == 2, f"expected exactly 2 new uuids, got {len(after - before)}"
print(f"  existing {len(before)} intact, exactly 2 minted  OK")

# --- 7. atomicity: failures write nothing ---
print("atomicity:")
d = fresh()
d.append("root", "bullet", "baseline bullet.")
base_text = read()
expect_raise(lambda: d.append_tree("root", [
    {"ref": "xOrphan", "element": "bullet", "content": "x.", "parent": "xNoSuch"},
]), "not declared", "undeclared parent ref")
expect_raise(lambda: d.append_tree("root", [
    {"ref": "xA", "element": "bullet", "content": "x.", "parent": "xB"},
    {"ref": "xB", "element": "bullet", "content": "x.", "parent": "xA"},
]), "cycle", "ref cycle")
expect_raise(lambda: d.append_tree("root", [
    {"ref": "xDup", "element": "bullet", "content": "x."},
    {"ref": "xDup", "element": "bullet", "content": "x."},
]), "duplicate", "duplicate ref")
expect_raise(lambda: d.append_tree("root", [
    {"ref": "NoPrefix", "element": "bullet", "content": "x."},
]), "x-prefixed", "ref without x prefix")
expect_raise(lambda: d.append_tree("root", [
    {"ref": "x", "element": "bullet", "content": "x."},
]), "x-prefixed", "ref 'x' alone (too short)")
expect_raise(lambda: d.append_tree("root", [
    {"ref": "xH2", "element": "heading", "content": "x.", "level": 9},
]), "1..6", "heading level out of range")
expect_raise(lambda: d.append_tree("root", [
    {"ref": "xM", "element": "bullet", "content": "two\nlines"},
]), "single-line", "multi-line content")
expect_raise(lambda: d.append_tree("root", [
    {"ref": "xS", "element": "bullet", "content": "x.", "parent": "root-ish"},
]), "not 'root'", "bad parent spec")
assert read() == base_text, "file changed across failed tree calls"
print(f"  all 9 failure modes: file byte-identical after each  OK")

# --- 8. verb-level parent as default for nodes without parent field ---
print("default parent:")
d = fresh()
host = d.append("root", "bullet", "host bullet.")
result = d.append_tree(host, [
    {"ref": "xDef", "element": "bullet", "content": "no parent field -> verb parent."},
])
struct = structure(marko.parse(read()))
assert ("bullet", 1) in struct, f"default-parent graft failed: {struct}"
print(f"  node without parent field defaulted to verb parent (depth 1)  OK")

os.remove(TMP) if os.path.exists(TMP) else None
print("\nALL TREE TESTS PASSED")