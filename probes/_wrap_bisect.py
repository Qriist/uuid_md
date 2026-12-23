"""Bisect the wrap-flattening trigger: remove candidate tokens from the real
f73d bullet one at a time; wrap at 100; check whether nesting survives."""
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

def depth_of_bullet(txt, frag="f73d"):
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

def check(label, f73d_line):
    frag = f738 + "\n" + wrap(f73d_line, 100) + "\n" + f742
    d = depth_of_bullet(frag)
    print(f"{label:45s} depth={d} {'OK' if d == 1 else 'BROKEN'}")
    return d

print("baseline f73d length:", len(f73d))
check("real, unwrapped", f73d)
check("real, wrapped @100", f73d)

# token removals (content only; marker + indent preserved)
import re
m = re.match(r"^(\s*- \^\[[0-9a-f-]{36}\] )(.*)$", f73d)
prefix, content = m.group(1), m.group(2)

tests = [
    ('remove "" pairs', lambda c: c.replace('""', "XX")),
    ("remove backticks", lambda c: c.replace("`", "")),
    ("remove -- sequences", lambda c: c.replace("--", "-")),
    ('remove quoted "eh its fine"', lambda c: c.replace('"eh its fine"', "XX")),
    ("remove all double-quotes", lambda c: c.replace('"', "")),
    ("remove + signs", lambda c: c.replace("+", "")),
    ("remove / slashes", lambda c: c.replace("/", "")),
    ("remove 2026-11-30", lambda c: c.replace("2026-11-30", "XX")),
    ("remove parens", lambda c: c.replace("(", "").replace(")", "")),
    ("remove : colons", lambda c: c.replace(":", "")),
    ("remove , commas", lambda c: c.replace(",", "")),
    ("remove . periods", lambda c: c.replace(".", "")),
    ("lorem only (same len)", lambda c: prefix + "lorem ipsum " * (len(content) // 12)),
]
for label, fn in tests:
    check(label, prefix + fn(content))