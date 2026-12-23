import io, sys, os
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import marko
from uuid_md.marko_doc import MarkoDoc, MARK_RE

TEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_mkdoc_ed_test.md")
if os.path.exists(TEST):
    os.remove(TEST)
doc = MarkoDoc(TEST)

h  = doc.append("root", "heading", "Goal", level=2)
p  = doc.append("root", "paragraph", "Original paragraph text.")
b1 = doc.append("root", "bullet", "**Durable** — SQLite-backed.")
b2 = doc.append("root", "bullet", "**Pointerable** — cross-references.")
sub= doc.append(b2, "bullet", "nested detail under b2.")
sub2=doc.append(b2, "bullet", "second nested detail.")
b3 = doc.append("root", "bullet", "**Malleable** — schema not frozen.")

def read():
    return io.open(TEST, encoding="utf-8", newline="").read()

print("=== initial structure ===")
print(read())

# --- EDIT a bullet (b1): content changes, uuid marker preserved ---
doc.edit(b1, "**Durability** — SQLite-backed, crash-safe.")
t = read()
print("=== after edit(b1) ===")
assert ("^[", t) and (f"^[{b1}]" in t), "b1 marker lost!"
assert "**Durability**" in t, "b1 content not updated"
assert "**Durable** — SQLite-backed." not in t, "old b1 content still present"
# b1 marker still resolves
node = doc.find_by_uuid(b1)
print("  b1 still resolves:", node.get_type() if node else None)
print("  b1 line:", [l for l in t.splitlines() if b1 in l][0][:80])

# --- EDIT a bullet WITH nested children (b2): own text changes, nested survive ---
doc.edit(b2, "**Referential** — cross-references everywhere.")
t = read()
print("=== after edit(b2, has nested) ===")
assert "**Referential**" in t, "b2 not updated"
assert "nested detail under b2." in t, "b2 LOST its nested child!"
assert "second nested detail." in t, "b2 lost its 2nd nested child!"
print("  b2 nested children preserved: OK")

# --- EDIT a heading: level preserved ---
doc.edit(h, "Objective")
t = read()
print("=== after edit(h) ===")
hline = [l for l in t.splitlines() if h in l][0]
print("  heading line:", hline[:60])
assert hline.startswith("## "), "heading level changed!"
assert "Objective" in hline

# --- EDIT a paragraph ---
doc.edit(p, "Revised paragraph text.")
t = read()
assert "Revised paragraph text." in t
print("=== after edit(p): paragraph updated OK ===")

# --- DELETE a leaf bullet (sub2) ---
deleted = doc.delete(sub2)
t = read()
print("=== after delete(sub2) ===")
print(f"  returned content: {deleted!r}")
assert sub2 not in t, "sub2 not deleted"
assert "nested detail under b2." in t, "sibling sub lost!"
assert b2 in t, "b2 lost!"
print("  sub2 deleted, sibling + parent intact: OK")

# --- DELETE a bullet WITH nested children (b2) -> subtree gone ---
deleted = doc.delete(b2)
t = read()
print("=== after delete(b2, has nested) ===")
print(f"  returned content: {deleted!r}")
assert b2 not in t, "b2 not deleted"
assert "nested detail under b2." not in t, "b2's nested child survived subtree delete!"
assert b1 in t and b3 in t, "siblings of b2 lost!"
print("  b2 subtree deleted, siblings intact: OK")

# --- DELETE the last bullet of a list -> empty-list cleanup ---
# current top-level list: b1, b3. delete b3 -> list has only b1. delete b1 -> list empty
doc.delete(b3)
doc.delete(b1)
t = read()
print("=== after deleting all top-level bullets ===")
print(t)
doc2 = marko.parse(t)
lists = [c for c in doc2.children if c.get_type()=="List"]
print(f"  empty List nodes left (expect 0): {len(lists)}")
assert len(lists) == 0, "empty List not cleaned up!"

os.remove(TEST)
print("\nALL EDIT/DELETE TESTS PASSED (cleaned up)")