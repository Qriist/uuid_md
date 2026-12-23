"""Decisive matrix: nested-bullet wrap survival vs continuation indent and
continuation-line count."""
import io, os, sys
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

def depth_of(txt, frag):
    res = []
    def walk(el, depth):
        for ch in el.children:
            if not isinstance(ch, BlockElement):
                continue
            t = ch.get_type()
            if t == "ListItem":
                p = next((c for c in ch.children if c.get_type() == "Paragraph"), None)
                s, e = p.source_span if p else (0, 0)
                if frag in txt[s:e]:
                    res.append(depth)
                for c2 in ch.children:
                    if c2.get_type() == "List":
                        walk(c2, depth + 1)
            elif t == "List":
                walk(ch, depth)
    walk(marko.parse(txt), 0)
    return res[0] if res else None

def wrap_with(ln, width, cont_spaces):
    indent = ln[: len(ln) - len(ln.lstrip())]
    cont = indent + " " * cont_spaces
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
        out.append(p.replace("\x00", "^[") if first else cont + p.replace("\x00", "^["))
        first = False
    return "\n".join(out), len(pieces)

synth = "  - ^[00000000-0000-0000-0000-000000000001] NESTED bullet long text that wraps around here " * 4

print(f"{'content':10s} {'cont_sp':>7s} {'nlines':>6s}  depth")
for cname, nested in [("real", f73d), ("synth", synth)]:
    for cont_sp in (2, 4, 6):
        wrapped, n = wrap_with(nested, 100, cont_sp)
        ncont = n - 1
        d = depth_of(f738 + "\n" + wrapped + "\n" + f742, "f73d" if cname == "real" else "NESTED")
        print(f"{cname:10s} {cont_sp:>7d} {ncont:>6d}  {d} {'OK' if d == 1 else 'BROKEN'}")