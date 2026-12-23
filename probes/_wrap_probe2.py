"""Is f738 (the long top-level bullet above) the wrap-flattening trigger?"""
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

def wrap(ln, width=100):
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
        out.append(p.replace("\x00", "^[") if first else cont + p.replace("\x00", "^["))
        first = False
    return "\n".join(out)

def check(label, top, nested_wrapped):
    frag = top + "\n" + nested_wrapped + "\n" + f742
    d = depth_of(frag, "f73d" if "f73d" in nested_wrapped else "NESTED")
    print(f"{label:55s} depth={d}")

short_top = "- ^[00000000-0000-0000-0000-000000000000] short top bullet"
synth_nested = "  - ^[00000000-0000-0000-0000-000000000001] NESTED bullet long text that wraps around here " * 3
f73d_short = "  - ^[01a29f32-f73d-717c-9d54-7c8eb95d53d2] short nested"

check("short top + real f73d wrapped", short_top, wrap(f73d, 100))
check("short top + real f73d UNwrapped", short_top, f73d)
check("real f738 + synth nested wrapped", f738, wrap(synth_nested, 100))
check("real f738 + real f73d UNwrapped", f738, f73d)
check("real f738 + real f73d wrapped", f738, wrap(f73d, 100))

# truncate f738 content progressively, keep real f73d wrapped
import re
m = re.match(r"^(- \^\[[0-9a-f-]{36}\] )(.*)$", f738)
for cut in (120, 80, 40, 20):
    t2 = m.group(1) + m.group(2)[:cut]
    check(f"real f738 truncated to {cut} chars + f73d wrapped", t2, wrap(f73d, 100))