import io, os, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, _HERE)
_ROOT = os.path.dirname(_HERE)
import marko
from marko.block import BlockElement
from marko_doc import MARK_RE, _find_owner

ORIG = os.path.join(_ROOT, "AGENTS.md")
TARGET = os.path.join(_HERE, "AGENTS_rebuilt.md")
reb = io.open(TARGET, encoding="utf-8", newline="").read()
orig = io.open(ORIG, encoding="utf-8", newline="").read()

print("=== rebuilt file head (first 16 lines) ===")
for ln in reb.splitlines()[:16]:
    print("  |" + ln[:100])

print()
print("=== marker count in rebuilt (expect 97) ===")
print("  ", len(MARK_RE.findall(reb)))

def depth_dist(text):
    doc = marko.parse(text)
    d = {}
    def walk_list(node, depth):
        for it in node.children:
            if isinstance(it, BlockElement) and it.get_type()=="ListItem":
                d[depth] = d.get(depth,0)+1
                for sub in it.children:
                    if isinstance(sub, BlockElement) and sub.get_type()=="List":
                        walk_list(sub, depth+1)
    for c in doc.children:
        if isinstance(c, BlockElement) and c.get_type()=="List":
            walk_list(c, 0)
    return dict(sorted(d.items()))

print()
print("=== bullet depth distribution (nesting fidelity) ===")
print("   original:", depth_dist(orig))
print("   rebuilt :", depth_dist(reb))

# spot-check the .qatena\ backslash bullet
print()
print("=== .qatena backslash bullet ===")
for label, text in [("orig", orig), ("rebuilt", reb)]:
    idx = text.find(".qatena")
    if idx >= 0:
        snippet = text[idx-30:idx+40].replace("\n","\\n")
        print(f"   {label}: ...{snippet}...")
    else:
        print(f"   {label}: .qatena NOT FOUND")

# spot-check depth-2 'order slots' bullet exists in rebuilt
print()
print("=== depth-2 'order slots' bullet in rebuilt ===")
print("   present:", "order slots carry dead endpoints" in reb)

# verify every rebuilt uuid is unique and resolvable
print()
print("=== uuid uniqueness + resolution ===")
uuids = re.findall(r"\^\[([0-9a-f-]{36})\]", reb)
print(f"   markers found: {len(uuids)}  unique: {len(set(uuids))}")
doc = marko.parse(reb)
# resolve a sample of 5 uuids
import random
random.seed(1)
sample = random.sample(uuids, 5)
ok = 0
for u in sample:
    node = _find_owner(reb, doc, u)
    if node is not None:
        ok += 1
print(f"   sampled 5 uuids resolved to a node: {ok}/5")

# total element count re-parse of rebuilt
def count_elements(text):
    doc = marko.parse(text); n=0
    def wl(node):
        nonlocal n
        for it in node.children:
            if isinstance(it,BlockElement) and it.get_type()=="ListItem":
                n+=1
                for sub in it.children:
                    if isinstance(sub,BlockElement) and sub.get_type()=="List": wl(sub)
    for c in doc.children:
        if isinstance(c,BlockElement):
            t=c.get_type()
            if t in ("Heading","SetextHeading","Paragraph"): n+=1
            elif t=="List": wl(c)
    return n
print()
print("=== element counts ===")
print("   original:", count_elements(orig), " rebuilt:", count_elements(reb))
print("   rebuilt file size:", len(reb), "chars vs orig", len(orig), "chars")