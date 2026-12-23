"""Variable hunt #2: continuation-line COUNT. Short top, short nested bullet,
vary number of wrapped continuation lines."""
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

def build(ncont, cont_sp=2, top_len=30, nested_word_len=20):
    top = "- ^[00000000-0000-0000-0000-00000000000a] " + "t" * top_len
    indent = "  "
    cont = indent + " " * cont_sp
    nested = indent + "- ^[00000000-0000-0000-0000-00000000000b] NESTED " + "w" * nested_word_len
    lines = [top, nested]
    for i in range(ncont):
        lines.append(cont + "c" * (nested_word_len + (i % 2) * 3))
    lines.append("- ^[00000000-0000-0000-0000-00000000000c] next top")
    return "\n".join(lines) + "\n"

for cont_sp in (2, 4):
    for ncont in (0, 1, 2, 3, 4):
        txt = build(ncont, cont_sp)
        d = depth_of(txt)
        print(f"cont_sp={cont_sp} ncont={ncont}: depth={d} {'OK' if d == 1 else 'BROKEN'}")