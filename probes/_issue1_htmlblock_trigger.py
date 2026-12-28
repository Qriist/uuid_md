import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import marko
from marko.block import BlockElement

def kinds(t):
    doc = marko.parse(t)
    out = []
    def walk(el):
        for ch in el.children or []:
            if not isinstance(ch, BlockElement):
                continue
            out.append((ch.get_type(), getattr(ch, "source_span", None)))
            walk(ch)
    walk(doc)
    return out

print("A list-continuation:", kinds("- seed\n- plain text <ID> trailing words here ok\n  <title>.txt metadata <src> and <sum> plus trailing note <note:xyz> to push past\n"))
print("B flush para after blank:", kinds("clean\n\n<ID> some angle text here\n"))
print("C indented:", kinds("clean\n\n  <ID> indented angle text here\n"))
print("D top-level bare:", kinds("<ID> bare line at top\n"))
print("E flush after text:", kinds("clean line\n<ID> angle line right after\n"))
print("F single token line:", kinds("clean\n\n<ID>\n"))