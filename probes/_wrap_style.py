"""Variable hunt #3: content style + length. The matrix synth broke; the
word-run build survived. Bisect: prose vs single-word continuation content,
and nested-text length."""
import sys
import marko
from marko.block import BlockElement

def depth_of(txt):
    res = []
    def walk(el, depth):
        for ch in el.children:
            if not isinstance(ch, BlockElement):
                continue
            t = ch.get_type()
            if t == "ListItem":
                p = next((c for c in ch.children if c.get_type() == "Paragraph"), None)
                s, e = p.source_span if p else (0, 0)
                if "NESTED" in txt[s:e]:
                    res.append(depth)
                for c2 in ch.children:
                    if c2.get_type() == "List":
                        walk(c2, depth + 1)
            elif t == "List":
                walk(ch, depth)
    walk(marko.parse(txt), 0)
    return res[0] if res else None

def wrap_lines(ln, width, cont):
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

PROSE = "the quick brown fox jumps over the lazy dog while the cat watches from the window sill"

def build(nested_text, width=100, cont_sp=2, style="prose"):
    top = "- ^[00000000-0000-0000-0000-00000000000a] top bullet here"
    indent = "  "
    cont = indent + " " * cont_sp
    if style == "word":
        nested = indent + "- ^[00000000-0000-0000-0000-00000000000b] NESTED " + nested_text
    else:
        nested = indent + "- ^[00000000-0000-0000-0000-00000000000b] NESTED " + nested_text
    wrapped = wrap_lines(nested, width, cont)
    return top + "\n" + wrapped + "\n- ^[00000000-0000-0000-0000-00000000000c] next top\n"

print("--- prose continuation content, varying length:")
for n in (20, 40, 60, 80, 100, 140, 180):
    txt = build(PROSE[:n])
    d = depth_of(txt)
    print(f"  len={n:4d}: depth={d} {'OK' if d == 1 else 'BROKEN'}")

print("--- single-word continuation content, varying length:")
for n in (20, 40, 60, 80, 100, 140, 180):
    txt = build("x" * n)
    d = depth_of(txt)
    print(f"  len={n:4d}: depth={d} {'OK' if d == 1 else 'BROKEN'}")

print("--- prose, varying wrap width (len=180):")
for w in (40, 60, 80, 100, 120):
    txt = build(PROSE[:180], width=w)
    d = depth_of(txt)
    print(f"  width={w:4d}: depth={d} {'OK' if d == 1 else 'BROKEN'}")