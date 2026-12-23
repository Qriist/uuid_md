# ^[01a2a0e0-acda-78bf-a9f4-9595c665f4cb] Paragraph vs bullet -- generated demo
^[01a2a0e0-acde-72a6-93e9-835ad0994aad] This file was built entirely through MarkoDoc verbs
(append/insert), one call per element, with freshly minted uuid markers -- no hand-authored markdown
anywhere in its creation. The shaping pass (blank lines + hard-wrap) was then applied on top, the
same way the Phase-1 integration would apply it on every save.

## ^[01a2a0e0-ace2-7de4-bead-714c65f550de] A paragraph
^[01a2a0e0-ace4-79df-b665-029b17168433] Paragraphs are a single flat block: one run of content with
no syntax marker of their own -- the marker sits at line start. Hard-wrapping a paragraph is
structurally invisible: the parser glues continuation lines back into the same block no matter where
they break, because there is no surrounding grammar for them to leak into. That is why paragraphs
are the safe half of the wrap rule.

## ^[01a2a0e0-ace7-7b5d-a2d8-bb72e588e249] Bullets
^[01a2a0e0-acea-7f97-95a3-da983c2fee07] Bullets are containers. The dash marker makes the line a list
item; the item's own text is an inner paragraph, and any sub-bullets hang off it as a nested list.
That hierarchy is what paragraphs cannot have -- and what makes wrapping a bullet a grammar decision
instead of a free reflow.

- ^[01a2a0e0-aced-7e55-b26d-58de5d8ce94e] A top-level bullet with deliberately long content so the
  wrap pass has something to chew on: the marker sits AFTER the dash syntax marker (position A), so
  block parsing still sees a list even though the line runs past one hundred columns and comes back
  for several more lines of continuation text at the content-column indent.
  - ^[01a2a0e0-acf1-7b86-8aac-12214702acea] A nested bullet, two-space indented under its parent:
    this is the hierarchy paragraphs cannot have, and the reason wrapping bullets needed the indent
    preservation fix -- a wrapped continuation that loses its indent demotes the whole bullet to top
    level, which is exactly the flattening the earlier probes misread as a marko quirk when it was
    really the wrapper eating whitespace.
  - ^[01a2a0e0-acf4-774a-9e7b-e973841f746f] A second nested sibling under the same parent, carrying
    text long enough to wrap as well, so both children of this bullet demonstrate the wrapped-nested
    shape side by side rather than only one of them being wrapped while its sibling stays on a
    single long line.
- ^[01a2a0e0-acf7-7435-ae8a-f61acf7c1f7b] A marker-safety demo bullet: its text contains a plus
  sign mid-sentence -- the wrap split used to land DISABLE + ENABLE style tokens at a line start,
  and a continuation beginning with + dash-star or a number-period would have been parsed as a
  brand-new list item; the merge rule now pulls such pieces back into the previous line, overflowing
  the width instead of changing the structure.
- ^[01a2a0e0-acfb-7cfb-b171-14287e44d2f0] One more top-level bullet to show list-join: consecutive
  top-level bullets appended to root join a single list, the same behavior the rebuild PoC relied on
  when it emitted eighty-two bullets through ninety-seven total calls.
