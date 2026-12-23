import io, sys, re
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import marko
from marko.md_renderer import MarkdownRenderer
from marko.block import BlockElement

UUID = "0194a1b2-3c4d-7e5f-8a9b-0c1d2e3f4a5b"
MARK = f"^[{UUID}]"

def bchildren(el):
    return [c for c in (getattr(el, "children", []) or []) if isinstance(c, BlockElement)]

# ---- 1. marker tolerance: parse -> render, does the marker survive + structure hold? ----
print("=== 1. MARKER TOLERANCE ===")
for label, md in [
    ("bullet",   f"- {MARK} **Durable** — SQLite-backed, local-first.\n"),
    ("heading",  f"## {MARK} Goal\n"),
    ("paragraph",f"{MARK} A prose paragraph.\n"),
]:
    doc = marko.parse(md)
    out = MarkdownRenderer().render(doc)
    ok_mark = MARK in out
    # re-parse and check structure preserved
    doc2 = marko.parse(out)
    types = [c.get_type() for c in doc2.children if isinstance(c, BlockElement)]
    print(f"  {label:9s}: marker_survives={ok_mark}  reparse_types={types}")
    if not ok_mark:
        print(f"     rendered: {out!r}")

# ---- 2. introspect List / ListItem structure for mutation ----
print()
print("=== 2. LIST/LISTITEM STRUCTURE ===")
doc = marko.parse("- a\n- b\n  - a1\n")
lst = doc.children[0]
print("  List attrs:", [a for a in dir(lst) if not a.startswith('__')])
print("  List.children types:", [c.get_type() for c in lst.children])
item = lst.children[0]
print("  ListItem.children types:", [c.get_type() for c in item.children])
print("  List has 'children' list (mutable)?", isinstance(lst.children, list))
# nested list location
nested = [c for c in item.children if c.get_type()=="List"]
print("  nested List found under item[0]:", bool(nested))

# ---- 3. round-trip fidelity at the ELEMENT-LIST level (real AGENTS.md) ----
print()
print("=== 3. ROUND-TRIP FIDELITY (AGENTS.md, element-list level) ===")
text = io.open("AGENTS.md", encoding="utf-8", newline="").read()

MARK_RE = re.compile(r"\^\[[0-9a-fA-F-]{36}\]\s*")

def norm(s):
    return re.sub(r"\s+", " ", s).strip()

def item_content(item):
    # own text = first Paragraph child's raw span, marker stripped, normalized
    for ch in item.children:
        if isinstance(ch, BlockElement) and ch.get_type() == "Paragraph":
            s, e = ch.source_span
            raw = text[s:e]
            raw = MARK_RE.sub("", raw, count=1)
            return norm(raw)
    return ""

def heading_content(h):
    s, e = h.source_span
    raw = text[s:e]
    raw = re.sub(r"^#+\s*", "", raw)
    raw = MARK_RE.sub("", raw, count=1)
    return norm(raw)

def para_content(p):
    s, e = p.source_span
    raw = text[s:e]
    raw = MARK_RE.sub("", raw, count=1)
    return norm(raw)

def extract(text_src):
    doc = marko.parse(text_src)
    # need a text accessor bound to this doc's source; use a closure over the source
    els = []
    def walk_list(node, depth):
        for it in node.children:
            if not (isinstance(it, BlockElement) and it.get_type()=="ListItem"): continue
            # content via inline text render (marker-stripped)
            els.append(("bullet", None, depth, content_of(it)))
            for sub in it.children:
                if isinstance(sub, BlockElement) and sub.get_type()=="List":
                    walk_list(sub, depth+1)
    def content_of(el):
        # use the element's own inline content rendered to text, marker stripped
        # gather raw source span of the element's *content* region
        if el.get_type()=="Heading":
            s,e = el.source_span; raw = text_src[s:e]; raw = re.sub(r"^#+\s*","",raw)
        elif el.get_type()=="Paragraph":
            s,e = el.source_span; raw = text_src[s:e]
        else:  # ListItem
            raw = ""
            for ch in el.children:
                if isinstance(ch, BlockElement) and ch.get_type()=="Paragraph":
                    s,e = ch.source_span; raw = text_src[s:e]; break
        raw = MARK_RE.sub("", raw, count=1)
        return norm(raw)
    def walk_blocks(nodes):
        for n in nodes:
            if not isinstance(n, BlockElement): continue
            t = n.get_type()
            if t in ("Heading","SetextHeading"):
                els.append(("heading", n.level, None, content_of(n)))
            elif t == "Paragraph":
                els.append(("paragraph", None, None, content_of(n)))
            elif t == "List":
                walk_list(n, 0)
            elif t == "ThematicBreak":
                els.append(("thematic", None, None, "---"))
    walk_blocks(doc.children)
    return els

orig_els = extract(text)
rendered = MarkdownRenderer().render(marko.parse(text))
rendered_els = extract(rendered)
print(f"  original elements: {len(orig_els)}")
print(f"  rendered elements: {len(rendered_els)}")
print(f"  element-lists identical: {orig_els == rendered_els}")
if orig_els != rendered_els:
    # show first few diffs
    shown = 0
    for i,(a,b) in enumerate(zip(orig_els, rendered_els)):
        if a != b:
            print(f"   diff@{i}: orig={a}")
            print(f"            rend={b}")
            shown += 1
            if shown >= 5: break
    if len(orig_els) != len(rendered_els):
        print(f"   LENGTH MISMATCH orig={len(orig_els)} rend={len(rendered_els)}")

# ---- 4. renderer blank-line / structure handling ----
print()
print("=== 4. RENDERER STRUCTURE (blank lines between blocks) ===")
sample = "## H1\npara text\n- b1\n- b2\n  - sub\n## H2\n"
out = MarkdownRenderer().render(marko.parse(sample))
print("  rendered:")
for ln in out.splitlines():
    print("    |"+ln)
print("  re-parse types:", [c.get_type() for c in marko.parse(out).children if isinstance(c, BlockElement)])