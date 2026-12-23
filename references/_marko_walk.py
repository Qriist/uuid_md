import io, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import marko

text = io.open("AGENTS.md", encoding="utf-8", newline="").read()
doc = marko.parse(text)

def blocks(el):
    # block-level children only (skip inline/str)
    return [c for c in (getattr(el, "children", []) or []) if hasattr(c, "get_type")]

def is_head(el):
    return el.get_type() in ("Heading", "SetextHeading")

def h_level(h):
    return h.level

def h_text(h):
    s, e = h.source_span
    return text[s:e].strip().lstrip("#").strip()

def own_text(li):
    # the bullet's OWN text = its first Paragraph child's span (excludes nested list)
    for ch in blocks(li):
        if ch.get_type() == "Paragraph":
            s, e = ch.source_span
            return text[s:e].strip()
    return ""

def heading_sections():
    """Yield (heading, section_body_nodes) for every heading.
    A heading's section = sibling nodes after it until the next
    heading of level <= its own (so sub-headings stay inside the
    parent's section but also get their own)."""
    kids = blocks(doc)
    heads = [(i, c) for i, c in enumerate(kids) if is_head(c)]
    for i, h in heads:
        lvl = h_level(h)
        body = []
        j = i + 1
        while j < len(kids):
            cj = kids[j]
            if is_head(cj) and h_level(cj) <= lvl:
                break
            body.append(cj)
            j += 1
        yield h, body

def bullets_in(body):
    """Flattened (depth, ListItem) in document order; recurses into
    nested lists so sub-bullets are yielded too."""
    out = []
    def walk_list(lst, depth):
        for item in blocks(lst):
            if item.get_type() != "ListItem":
                continue
            out.append((depth, item))
            for sub in blocks(item):
                if sub.get_type() == "List":
                    walk_list(sub, depth + 1)
    for node in body:
        if node.get_type() == "List":
            walk_list(node, 0)
    return out

print("=== section overview: heading -> bullet count (all depths) ===")
all_secs = list(heading_sections())
for h, body in all_secs:
    bl = bullets_in(body)
    indent = "  " * (h_level(h) - 1)
    print(f"{indent}L{h_level(h)} {h_text(h)!r}: {len(bl)} bullets")

print()
print("=== detailed walk: 'Terminology' ===")
for h, body in all_secs:
    if h_text(h) == "Terminology":
        bl = bullets_in(body)
        for idx, (depth, li) in enumerate(bl):
            s, e = li.source_span
            ot = own_text(li).replace("\n", " ")
            if len(ot) > 64:
                ot = ot[:64] + "..."
            print(f"  [{idx}] depth={depth} span=({s},{e}) {ot!r}")
        break