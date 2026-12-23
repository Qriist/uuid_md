"""Isolate the wrap-flattening trigger in the real f73d bullet."""
import io, os, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_HERE = os.path.dirname(os.path.abspath(__file__))
import marko
from marko.block import BlockElement

SRC = os.path.abspath(os.path.join(_HERE, "..", "poc", "AGENTS_rebuilt.md"))
text = io.open(SRC, encoding="utf-8", newline="").read()
lines = text.split("\n")
f738 = next(ln for ln in lines if "f738-7d8c" in ln)
f73d = next(ln for ln in lines if "f73d-717c" in ln)
f742 = next(ln for ln in lines if "f742-723a" in ln)

def depth_of_bullet(txt, uuid_frag):
    """Parse; return depth of the bullet containing uuid_frag, or None."""
    res = []
    def walk(el, depth):
        for ch in el.children:
            if not isinstance(ch, BlockElement):
                continue
            t = ch.get_type()
            if t == "ListItem":
                p = next((c for c in ch.children if c.get_type() == "Paragraph"), None)
                s, e = p.source_span if p else (0, 0)
                if uuid_frag in txt[s:e]:
                    res.append(depth)
                for c2 in ch.children:
                    if c2.get_type() == "List":
                        walk(c2, depth + 1)
            elif t == "List":
                walk(ch, depth)
    walk(marko.parse(txt), 0)
    return res[0] if res else None

def wrap(ln, width):
    indent = ln[: len(ln) - len(ln.lstrip())]
    cont = indent + "  "
    protected = ln.replace("^[", "\x00")
    pieces, cur = [], ""
    for word in protected.split(" "):
        cand = (cur + " " + word) if cur else word
        if len(cand) > width and cur:
            pieces.append(cur); cur = word
        else:
            cur = cand
    if cur:
        pieces.append(cur)
    out, first = [], True
    for p in pieces:
        out.append(p.replace("\x00", "^[") if first else cont + p.replace("\x00", "^[") )
        first = False
    return "\n".join(out)

print("unwrapped f73d depth:", depth_of_bullet(f738 + "\n" + f73d + "\n" + f742, "f73d"))
for w in (200, 150, 120, 110, 100, 80):
    frag = f738 + "\n" + wrap(f73d, w) + "\n" + f742
    print(f"wrapped f73d @ {w}: depth =", depth_of_bullet(frag, "f73d"))

# bold-span hypothesis: strip the ** pairs from f73d, wrap at 100
plain = f73d.replace("**", "")
frag = f738 + "\n" + wrap(plain, 100) + "\n" + f742
print("f73d without ** wrapped @100: depth =", depth_of_bullet(frag, "f73d"))

# what does the wrapped f73d@100 actually look like?
print("\nwrapped f73d @100 lines:")
for ln in wrap(f73d, 100).split("\n"):
    print(f"  |{ln}")