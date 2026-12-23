import io, sys, os
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import marko
from uuid_md.marko_doc import MarkoDoc, MARK_RE

TEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_mkdoc_test.md")
if os.path.exists(TEST):
    os.remove(TEST)

doc = MarkoDoc(TEST)

# append a heading, paragraph, then 3 bullets (2nd has a nested sub-bullet)
h = doc.append("root", "heading", "Goal", level=2)
p = doc.append("root", "paragraph", "Build durable note storage.")
b1 = doc.append("root", "bullet", "**Durable** — SQLite-backed.")
b2 = doc.append("root", "bullet", "**Pointerable** — cross-references.")
sub = doc.append(b2, "bullet", "nested detail under b2.")
b3 = doc.append("root", "bullet", "**Malleable** — schema not frozen.")

print("=== rendered test file ===")
print(io.open(TEST, encoding="utf-8", newline="").read())

print("=== checks ===")
text = io.open(TEST, encoding="utf-8", newline="").read()
parsed = marko.parse(text)
# 1. consecutive root bullets joined into ONE list?
lists = [c for c in parsed.children if c.get_type() == "List"]
print(f"  top-level List count (expect 1): {len(lists)}")
if lists:
    items = [c for c in lists[0].children if c.get_type() == "ListItem"]
    print(f"  items in that list (expect 3): {len(items)}")
# 2. nesting: b2 has a nested list with 1 item
def find_item_by_uuid(text, parsed, uuid):
    from uuid_md.marko_doc import _find_owner
    return _find_owner(text, parsed, uuid)
b2_node = find_item_by_uuid(text, parsed, b2)
print(f"  b2 resolves to: {b2_node.get_type() if b2_node else None}")
if b2_node:
    nested = [c for c in b2_node.children if c.get_type() == "List"]
    print(f"  b2 has nested List (expect 1): {len(nested)}")
    if nested:
        nitems = [c for c in nested[0].children if c.get_type() == "ListItem"]
        print(f"  nested items (expect 1): {len(nitems)}")
# 3. markers present, count = 5
print(f"  marker count (expect 5): {len(MARK_RE.findall(text))}")
# 4. insert vs append: insert a bullet at root -> should join list at position 0
ins = doc.insert("root", "bullet", "FIRST bullet via insert.")
text2 = io.open(TEST, encoding="utf-8", newline="").read()
parsed2 = marko.parse(text2)
lists2 = [c for c in parsed2.children if c.get_type() == "List"]
if lists2:
    first_item_text = ""
    for ch in lists2[0].children[0].children:
        if ch.get_type() == "Paragraph":
            s,e = ch.source_span; first_item_text = text2[s:e]
    print(f"  after insert, first list item starts with marker of inserted? {('^[' + ins) in first_item_text}")
    print(f"  list count still 1 (joined)? {len(lists2)}")
# 5. round-trip: the emission pipeline is a fixed point on the shaped file
#    (shape(render(collapse(parse(file)))) == file) -- this is exactly
#    MarkoDoc._emit, so re-saving the file must not change it.
fixed = doc._emit(marko.parse(text2)) == text2
print(f"  emission fixed-point (re-emit == file)? {fixed}")
assert fixed, "shaped file is not an emission fixed point!"

os.remove(TEST)
print("\n(cleaned up test file)")