import io, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import marko

orig = io.open("AGENTS.md", encoding="utf-8", newline="").read()
doc = marko.parse(orig)

def walk(el):
    if not hasattr(el, "get_type"):
        return
    yield el
    for c in getattr(el, "children", []) or []:
        yield from walk(c)

# Find the ListItem whose own paragraph contains "Strata".
target_li = None
target_para = None
for el in walk(doc):
    if el.get_type() == "ListItem":
        for ch in getattr(el, "children", []) or []:
            if hasattr(ch, "get_type") and ch.get_type() == "Paragraph":
                txt = marko.render(ch)  # html, just to probe content
                if "Strata" in (ch.children and "".join(str(c) for c in []) or ""):
                    pass
        # simpler: check the ListItem span slice in the raw text
        s, e = el.source_span
        if "Strata" in orig[s:e] and target_li is None:
            target_li = el
            # its own paragraph = first Paragraph child
            for ch in getattr(el, "children", []) or []:
                if hasattr(ch, "get_type") and ch.get_type() == "Paragraph":
                    target_para = ch
                    break

print("target ListItem span:", target_li.source_span)
ps, pe = target_para.source_span
print("target Paragraph span:", target_para.source_span)
print("paragraph raw slice:", repr(orig[ps:pe]))

# Surgical splice: replace ONLY the paragraph's inner text region.
# The paragraph span includes the trailing newline; edit the content before it.
new_para_text = "**Strata** — EDITED-IN-MEMORY probe text.\n"
# Replace the whole ListItem's own paragraph but keep nested children: build edit
# on the paragraph span only.
edited = orig[:ps] + new_para_text + orig[pe:]

# Verify: (a) the edit landed, (b) everything OUTSIDE the paragraph span is identical.
outside_identical = (edited[:ps] == orig[:ps]) and (edited[ps+len(new_para_text):] == orig[pe:])
print("outside-span bytes identical:", outside_identical)

# Re-parse the edited text; confirm the bullet changed and others didn't.
doc2 = marko.parse(edited)
bullets = []
for el in walk(doc2):
    if el.get_type() == "ListItem":
        s, e = el.source_span
        bullets.append(edited[s:e].strip().splitlines()[0][:60])
print("first 4 bullets after in-memory edit:")
for b in bullets[:4]:
    print("   ", b)
print("EDITED probe present:", any("EDITED-IN-MEMORY" in b for b in bullets))
print("NO FILE WRITTEN — probe was in-memory only.")