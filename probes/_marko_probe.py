import io, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import marko
from marko.md_renderer import MarkdownRenderer

# AGENTS.md-shaped sample: heading, subheading, tight bullets, nesting,
# bold, inline code, em-dash, a prose paragraph. LF first, then CRLF variant.
LF = (
    "## Orientation\n"
    "\n"
    "### Terminology\n"
    "\n"
    "- **Strata** — the entity categories / population.\n"
    "- **Backbone** — boring groupings, seeded `no_autolink=1`.\n"
    "  - nested detail under backbone.\n"
    "- plain third bullet.\n"
    "\n"
    "A prose paragraph that should survive.\n"
)

def walk(el, depth=0):
    if not hasattr(el, "get_type"):
        return
    yield el, depth
    for c in getattr(el, "children", []) or []:
        yield from walk(c, depth + 1)

print("=" * 60)
print("PART 1: LF parse — block nodes + source_span slices")
print("=" * 60)
doc = marko.parse(LF)
# find the normalized buffer marko used: doc.source_span is (0, len(buffer))
_, buf_len = doc.source_span
# reconstruct buffer? marko normalizes; for LF input buffer == input.
buf = LF
for el, d in walk(doc):
    t = el.get_type()
    if t in ("Document",):
        continue
    sp = getattr(el, "source_span", None)
    if sp is None:
        print("  " * d + f"{t}: (no span)")
        continue
    s, e = sp
    frag = buf[s:e]
    frag_one = frag.replace("\n", "\\n")
    print("  " * d + f"{t} [{s}:{e}] = {frag_one!r}")

print()
print("=" * 60)
print("PART 2: CRLF parse — do spans map back to ORIGINAL text?")
print("=" * 60)
CRLF = LF.replace("\n", "\r\n")
doc2 = marko.parse(CRLF)
# marko normalizes line endings to \n internally; spans index the NORMALIZED buffer.
# Show: slice CRLF (original) at the same spans -> expect misalignment.
items = []
for el, d in walk(doc2):
    if el.get_type() == "ListItem":
        items.append(el)
print("ListItem count:", len(items))
for el in items[:2]:
    s, e = el.source_span
    print(f"  span [{s}:{e}]")
    print(f"    orig CRLF slice : {CRLF[s:e]!r}")
# normalized buffer length vs original
print("  doc.source_span (buffer len):", doc2.source_span)
print("  len(original CRLF):", len(CRLF), " len(LF):", len(LF))

print()
print("=" * 60)
print("PART 3: round-trip fidelity — parse(LF) -> MarkdownRenderer")
print("=" * 60)
doc3 = marko.parse(LF)
out = MarkdownRenderer().render(doc3)
print("--- rendered ---")
print(out)
print("--- fidelity ---")
print("identical to input:", out == LF)
import difflib
diff = list(difflib.unified_diff(LF.splitlines(), out.splitlines(), "in", "out", lineterm=""))
print("diff lines:", len(diff))
for d in diff[:40]:
    print("   ", d)

print()
print("=" * 60)
print("PART 4: surgical edit via source_span on ORIGINAL raw text")
print("=" * 60)
# Locate the 'plain third bullet.' ListItem in LF doc, replace its text in raw.
target = None
for el, d in walk(doc3):
    if el.get_type() == "ListItem":
        # get its inner text
        txt = MarkdownRenderer().render(el)
        if "plain third bullet" in txt:
            target = el
            break
if target:
    s, e = target.source_span
    print("target span:", target.source_span, "raw slice:", repr(LF[s:e]))
    edited = LF[:s] + "- plain third bullet EDITED.\n" + LF[e:]
    print("edited slice ok:", "- plain third bullet EDITED." in edited)
    # re-parse edited, confirm only that bullet changed
    doc4 = marko.parse(edited)
    bullets = [MarkdownRenderer().render(x) for x, _ in walk(doc4) if x.get_type() == "ListItem"]
    print("bullets after edit:", [b.strip() for b in bullets])
else:
    print("target not found")