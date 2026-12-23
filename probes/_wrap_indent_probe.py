"""Mini-probe: which hard-wrap continuation indent does marko preserve for
nested bullets? (The shape probe showed indent+2 flattens nesting.)"""
import sys
import marko
from marko.block import BlockElement

def structure(text):
    out = []
    def walk(el, depth):
        for ch in el.children:
            if not isinstance(ch, BlockElement):
                continue
            t = ch.get_type()
            if t == "ListItem":
                p = next((c for c in ch.children if c.get_type() == "Paragraph"), None)
                s, e = p.source_span if p else (0, 0)
                out.append(("item", depth, text[s:e][:24]))
                for c2 in ch.children:
                    if c2.get_type() == "List":
                        walk(c2, depth + 1)
            elif t == "List":
                walk(ch, depth)
            elif t == "Paragraph":
                s, e = ch.source_span
                out.append(("para", depth, text[s:e][:24]))
            elif t == "CodeBlock":
                out.append(("CODEBLOCK", depth, ""))
    walk(marko.parse(text), 0)
    return out

shapes = {
    "A: cont=indent+2 (current)": """- ^[a] top bullet long text one
  continuation two
  - ^[b] nested bullet long text
    continuation of nested
- ^[c] next top
""",
    "B: nested cont=indent+4": """- ^[a] top bullet long text one
  continuation two
  - ^[b] nested bullet long text
      continuation of nested
- ^[c] next top
""",
    "C: top cont=indent+4, nested cont=indent+6": """- ^[a] top bullet long text one
    continuation two
  - ^[b] nested bullet long text
      continuation of nested
- ^[c] next top
""",
    "D: no wrap of top, nested cont=indent+4": """- ^[a] top bullet long text one
  - ^[b] nested bullet long text
      continuation of nested
- ^[c] next top
""",
    "E: paragraph wrap (lazy, no indent)": """Some paragraph text that is
very long and wraps naturally
across lines here.
- ^[a] bullet after
""",
}

for name, txt in shapes.items():
    print(f"--- {name}")
    for row in structure(txt):
        print("   ", row)