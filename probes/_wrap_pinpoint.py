"""Pinpoint why wrapped nesting flattens in the REAL doc but not in mini shapes."""
import io, os, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "src"))
import marko
from marko.block import BlockElement
from marko.md_renderer import MarkdownRenderer

sys.path.insert(0, _HERE)

def wrap_long(rendered, width=100):
    """Same wrapper as _shape_probe (duplicated to avoid re-running that script)."""
    out = []
    for ln in rendered.split("\n"):
        if len(ln) <= width:
            out.append(ln)
            continue
        indent = ln[: len(ln) - len(ln.lstrip())]
        cont = indent + "  "
        protected = ln.replace("^[", "\x00")
        pieces = []
        cur = ""
        for word in protected.split(" "):
            cand = (cur + " " + word) if cur else word
            if len(cand) > width and cur:
                pieces.append(cur)
                cur = word
            else:
                cur = cand
        if cur:
            pieces.append(cur)
        first = True
        for p in pieces:
            p = p.replace("\x00", "^[")
            out.append(p if first else cont + p)
            first = False
    return "\n".join(out)

SRC = os.path.abspath(os.path.join(_HERE, "..", "poc", "AGENTS_rebuilt.md"))
text = io.open(SRC, encoding="utf-8", newline="").read()
base = MarkdownRenderer().render(marko.parse(text))
lines = base.split("\n")

# locate f738 (top), f73d (nested), f742 (top)
def find_line(prefix):
    for i, ln in enumerate(lines):
        if prefix in ln:
            return i
    return None

i738 = find_line("f738-7d8c")
i73d = find_line("f73d-717c")
i742 = find_line("f742-723a")
print(f"line indices: f738={i738} f73d={i73d} f742={i742}")
frag = "\n".join(lines[i738:i742 + 1])
wrapped = wrap_long(frag, 100)

def structure(txt):
    out = []
    def walk(el, depth):
        for ch in el.children:
            if not isinstance(ch, BlockElement):
                continue
            t = ch.get_type()
            if t == "ListItem":
                p = next((c for c in ch.children if c.get_type() == "Paragraph"), None)
                s, e = p.source_span if p else (0, 0)
                out.append(("item", depth, txt[s:e][:30].replace("\n", "\\n")))
                for c2 in ch.children:
                    if c2.get_type() == "List":
                        walk(c2, depth + 1)
            elif t == "List":
                walk(ch, depth)
    walk(marko.parse(txt), 0)
    return out

print("\n--- exact real fragment, wrapped at 100:")
for r in structure(wrapped):
    print("   ", r)

# variant: nested bullet's continuation at 6 spaces instead of 4
v = wrapped.replace("\n    (live-verified", "\n      (live-verified")
print("\n--- nested cont at 6 spaces:")
for r in structure(v):
    print("   ", r)

# variant: drop the top bullet's continuation lines (keep f738 single line)
v2_lines = []
in738 = False
for ln in wrapped.split("\n"):
    if "f738-7d8c" in ln:
        in738 = True
        v2_lines.append(ln)
        continue
    if in738 and ln.startswith("  ") and not ln.startswith("    ") and "f73d" not in ln:
        continue  # drop f738 continuation
    in738 = False
    v2_lines.append(ln)
print("\n--- f738 single-line, nested cont at 4:")
for r in structure("\n".join(v2_lines)):
    print("   ", r)

# synthetic: two continuation lines on top bullet, then nested
syn = """- ^[a] top bullet long text that wraps
  continuation line two
  continuation line three
  - ^[b] nested bullet long text
    continuation of nested
- ^[c] next top
"""
print("\n--- synthetic: top with TWO continuations:")
for r in structure(syn):
    print("   ", r)