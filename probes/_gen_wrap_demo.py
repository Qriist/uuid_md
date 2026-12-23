"""Generate a paragraph-vs-bullet demo file THROUGH the uuid_md system
(MarkoDoc append/insert verbs only -- no hand-authored markdown), then apply
the Phase-1 shaping pass (blank lines + hard-wrap @100) so bullet wrapping
can be verified by eye.

Output: probes/_wrap_demo.md   (uncommitted scratch)
Verify: element-sequence parity before/after shaping, marker count,
        max line length, and that every marker still resolves.
"""
import io, os, re, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "src"))

import marko
from marko.block import BlockElement
from uuid_md.marko_doc import MarkoDoc, MARK_RE
from _shape_probe_lib import add_blank_lines, wrap_long  # shaping pass

OUT = os.path.abspath(os.path.join(_HERE, "_wrap_demo.md"))

# ---- 1. BUILD through the tool: one verb per element, fresh minted uuids ----
doc = MarkoDoc(OUT)
if os.path.exists(OUT):
    os.remove(OUT)

h1 = doc.append("root", "heading", "Paragraph vs bullet -- generated demo", level=1)
doc.append("root", "paragraph",
    "This file was built entirely through MarkoDoc verbs (append/insert), one call per "
    "element, with freshly minted uuid markers -- no hand-authored markdown anywhere in "
    "its creation. The shaping pass (blank lines + hard-wrap) was then applied on top, "
    "the same way the Phase-1 integration would apply it on every save.")

h2a = doc.append("root", "heading", "A paragraph", level=2)
doc.append("root", "paragraph",
    "Paragraphs are a single flat block: one run of content with no syntax marker of "
    "their own -- the marker sits at line start. Hard-wrapping a paragraph is "
    "structurally invisible: the parser glues continuation lines back into the same "
    "block no matter where they break, because there is no surrounding grammar for "
    "them to leak into. That is why paragraphs are the safe half of the wrap rule.")

h2b = doc.append("root", "heading", "Bullets", level=2)
doc.append("root", "paragraph",
    "Bullets are containers. The dash marker makes the line a list item; the item's own "
    "text is an inner paragraph, and any sub-bullets hang off it as a nested list. That "
    "hierarchy is what paragraphs cannot have -- and what makes wrapping a bullet a "
    "grammar decision instead of a free reflow.")

b_top = doc.append("root", "bullet",
    "A top-level bullet with deliberately long content so the wrap pass has something "
    "to chew on: the marker sits AFTER the dash syntax marker (position A), so block "
    "parsing still sees a list even though the line runs past one hundred columns and "
    "comes back for several more lines of continuation text at the content-column indent.")

b_nest1 = doc.append(b_top, "bullet",
    "A nested bullet, two-space indented under its parent: this is the hierarchy "
    "paragraphs cannot have, and the reason wrapping bullets needed the indent "
    "preservation fix -- a wrapped continuation that loses its indent demotes the "
    "whole bullet to top level, which is exactly the flattening the earlier probes "
    "misread as a marko quirk when it was really the wrapper eating whitespace.")

doc.append(b_top, "bullet",
    "A second nested sibling under the same parent, carrying text long enough to wrap "
    "as well, so both children of this bullet demonstrate the wrapped-nested shape "
    "side by side rather than only one of them being wrapped while its sibling stays "
    "on a single long line.")

b_top2 = doc.append("root", "bullet",
    "A marker-safety demo bullet: its text contains a plus sign mid-sentence -- the "
    "wrap split used to land DISABLE + ENABLE style tokens at a line start, and a "
    "continuation beginning with + dash-star or a number-period would have been "
    "parsed as a brand-new list item; the merge rule now pulls such pieces back into "
    "the previous line, overflowing the width instead of changing the structure.")

doc.append("root", "bullet",
    "One more top-level bullet to show list-join: consecutive top-level bullets "
    "appended to root join a single list, the same behavior the rebuild PoC relied on "
    "when it emitted eighty-two bullets through ninety-seven total calls.")

# ---- 2. Shape the tool's output (blank lines + wrap @100), in place ----
raw = io.open(OUT, encoding="utf-8", newline="").read()

def seq_of(txt):
    src = txt
    out = []
    def content_of(el):
        s, e = el.source_span
        return re.sub(r"\s+", " ", MARK_RE.sub("", src[s:e], count=1)).strip()
    def walk(el, depth):
        for ch in el.children:
            if not isinstance(ch, BlockElement):
                continue
            t = ch.get_type()
            if t == "BlankLine":
                continue
            if t == "ListItem":
                p = next((c for c in ch.children if c.get_type() == "Paragraph"), None)
                out.append(("bullet", depth, content_of(p) if p else ""))
                for c2 in ch.children:
                    if c2.get_type() == "List":
                        walk(c2, depth + 1)
            elif t == "Heading":
                out.append(("heading", ch.level, content_of(ch)))
            elif t == "Paragraph":
                out.append(("paragraph", 0, content_of(ch)))
            elif t == "List":
                walk(ch, depth)
    walk(marko.parse(src), 0)
    return out

before = seq_of(raw)
shaped = wrap_long(add_blank_lines(raw), 100)
io.open(OUT, "w", encoding="utf-8", newline="").write(shaped)

# ---- 3. Verify ----
after = seq_of(shaped)
markers = re.findall(MARK_RE.pattern, shaped)
print("elements before shaping:", len(before))
print("elements after shaping: ", len(after))
print("sequence parity:        ", before == after)
print("markers in file:        ", len(markers), "| unique:", len(set(markers)))
print("max line length:        ", max(len(ln) for ln in shaped.split("\n")))
print("blank lines:            ", sum(1 for ln in shaped.split("\n") if not ln.strip()))
print("wrapped bullet lines (>100 chars pre-wrap existed):",
      sum(1 for ln in raw.split("\n") if len(ln) > 100))
print("\n--- shaped file ---")
print(shaped)