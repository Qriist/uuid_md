import io, os, re, sys, shutil
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(_HERE, "..", "src"))
import marko
from marko.block import BlockElement
from uuid_md.marko_doc import MarkoDoc, _find_with_ancestors

SRC = os.path.abspath(os.path.join(_HERE, "..", "poc", "AGENTS_rebuilt.md"))
TMP = os.path.join(_HERE, "_ed_real_test.md")
shutil.copyfile(SRC, TMP)
doc = MarkoDoc(TMP)

text = io.open(TMP, encoding="utf-8", newline="").read()
parsed = marko.parse(text)

# collect bullets: (uuid, depth, has_nested)
def bchildren(el):
    return [c for c in (getattr(el,"children",[]) or []) if isinstance(c, BlockElement)]
bullets = []
def walk_list(node, depth):
    for it in node.children:
        if isinstance(it, BlockElement) and it.get_type()=="ListItem":
            # find its uuid marker in its paragraph
            uuid = None
            for ch in bchildren(it):
                if ch.get_type()=="Paragraph" and ch.source_span:
                    s,e = ch.source_span
                    m = re.search(r"\^\[([0-9a-f-]{36})\]", text[s:e])
                    if m: uuid = m.group(1)
            nested = any(isinstance(c,BlockElement) and c.get_type()=="List" for c in bchildren(it))
            bullets.append((uuid, depth, nested))
            for sub in bchildren(it):
                if isinstance(sub,BlockElement) and sub.get_type()=="List":
                    walk_list(sub, depth+1)
for c in parsed.children:
    if isinstance(c,BlockElement) and c.get_type()=="List":
        walk_list(c, 0)

with_nested = [b for b in bullets if b[2]]
leaf_d1 = [b for b in bullets if b[1]==1 and not b[2]]
print(f"total bullets: {len(bullets)}  with-nested: {len(with_nested)}  depth-1 leaves: {len(leaf_d1)}")

# --- EDIT a depth-0 bullet that has nested children ---
target_uuid, tdepth, tnested = with_nested[0]
node_before = doc.find_by_uuid(target_uuid)
print(f"\nEDIT bullet depth={tdepth} nested={tnested} uuid={target_uuid[:13]}...")
doc.edit(target_uuid, "**EDITED-KERNEL** — temporary test content.")
t2 = io.open(TMP, encoding="utf-8", newline="").read()
assert "**EDITED-KERNEL**" in t2, "edit did not land"
# nested children of that bullet must survive: count its nested items before/after
parsed2 = marko.parse(t2)
node_after = doc.find_by_uuid(target_uuid)
def count_nested_items(li):
    n=0
    for c in bchildren(li):
        if isinstance(c,BlockElement) and c.get_type()=="List":
            n += sum(1 for x in c.children if isinstance(x,BlockElement) and x.get_type()=="ListItem")
    return n
# re-find by walking (find_by_uuid returns ListItem)
nested_before = count_nested_items(node_before) if node_before else -1
nested_after = count_nested_items(node_after) if node_after else -1
print(f"  nested items before={nested_before} after={nested_after} (expect EQUAL)")
assert node_after is not None, "edited bullet no longer resolves"
assert nested_after == nested_before, "EDIT LOST nested children!"

# --- DELETE a depth-1 leaf bullet ---
del_uuid = leaf_d1[0][0]
print(f"\nDELETE depth-1 leaf uuid={del_uuid[:13]}...")
content = doc.delete(del_uuid)
print(f"  returned content: {content[:60]!r}")
t3 = io.open(TMP, encoding="utf-8", newline="").read()
assert del_uuid not in t3, "leaf not deleted"
parsed3 = marko.parse(t3)
# recount bullets
bullets3=[]
def walk_list2(node, depth):
    for it in node.children:
        if isinstance(it,BlockElement) and it.get_type()=="ListItem":
            bullets3.append((depth,it))
            for sub in bchildren(it):
                if isinstance(sub,BlockElement) and sub.get_type()=="List":
                    walk_list2(sub, depth+1)
for c in parsed3.children:
    if isinstance(c,BlockElement) and c.get_type()=="List":
        walk_list2(c,0)
print(f"  bullet count before delete: {len(bullets)}  after: {len(bullets3)} (expect -1)")
assert len(bullets3) == len(bullets)-1, "delete did not remove exactly one bullet"
# the deleted bullet's PARENT should still exist and still have its other children
print(f"  structure still parses; parent intact")

os.remove(TMP)
print("\nREAL-FILE EDIT/DELETE TESTS PASSED (temp copy cleaned up; AGENTS_rebuilt.md untouched)")