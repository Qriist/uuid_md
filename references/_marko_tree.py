import io, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import marko
from marko.block import BlockElement

text = io.open("AGENTS.md", encoding="utf-8", newline="").read()

def bchildren(el):
    return [c for c in (getattr(el, "children", []) or []) if isinstance(c, BlockElement)]

def snippet(el):
    t = el.get_type()
    if not el.source_span:
        return ""
    s, e = el.source_span
    if t == "Heading":
        return text[s:e].strip()[:56]
    if t == "ListItem":
        for ch in bchildren(el):
            if ch.get_type() == "Paragraph" and ch.source_span:
                ps, pe = ch.source_span
                return text[ps:pe].strip().replace("\n", " ")[:56]
        return ""
    if t == "Paragraph":
        return text[s:e].strip().replace("\n", " ")[:56]
    return ""

def render(el, depth, out):
    t = el.get_type()
    s, e = el.source_span if el.source_span else (-1, -1)
    sn = snippet(el)
    out.append("  " * depth + f"{t} [{s},{e}] " + (repr(sn) if sn else ""))
    for ch in bchildren(el):
        render(ch, depth + 1, out)

def collect(el, pred, acc):
    if pred(el):
        acc.append(el)
    for ch in bchildren(el):
        collect(ch, pred, acc)

doc = marko.parse(text)

# ---- render the block-level tree ----
out = []
render(doc, 0, out)
print("=== block-level tree (Document -> blocks; inline nodes not expanded) ===")
print("\n".join(out))

# ---- reliability checks ----
print()
print("=== reliability checks ===")
headings, items, paras = [], [], []
collect(doc, lambda e: e.get_type() in ("Heading", "SetextHeading"), headings)
collect(doc, lambda e: e.get_type() == "ListItem", items)
collect(doc, lambda e: e.get_type() == "Paragraph", paras)
print(f"headings: {len(headings)}   ListItems: {len(items)}   Paragraphs: {len(paras)}")

# determinism: parse again, compare every ListItem span in order
doc2 = marko.parse(text)
items2 = []
collect(doc2, lambda e: e.get_type() == "ListItem", items2)
spans1 = [e.source_span for e in items]
spans2 = [e.source_span for e in items2]
print(f"determinism (re-parse spans identical): {spans1 == spans2}")

# completeness: every ListItem span is non-None and within bounds; spans ordered & non-overlapping at depth 0
none_spans = [e for e in items if e.source_span is None]
print(f"ListItems with None span: {len(none_spans)}")
in_bounds = all(0 <= s < e <= len(text) for s, e in (e.source_span for e in items) if s is not None)
print(f"all spans within [0,{len(text)}]: {in_bounds}")

# nesting depth distribution
depth_count = {}
def depthwalk(el, d):
    if el.get_type() == "ListItem":
        depth_count[d] = depth_count.get(d, 0) + 1
    for ch in bchildren(el):
        depthwalk(ch, d + (1 if el.get_type() == "ListItem" else 0))
depthwalk(doc, 0)
print(f"ListItem depth distribution: {dict(sorted(depth_count.items()))}")