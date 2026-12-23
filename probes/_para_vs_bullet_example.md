# Paragraph vs bullet — shape example

A short sample for eyeballing the two element kinds and how the Phase-1 shaping
would treat them. Not committed; scratch for the format discussion.

## A paragraph (flat run of content)

^[01a29f32-f70f-70fc-ac2b-fcfb56ac40cc] Paragraphs are a single flat block: one
^[01a29f32-f70f-70fc-ac2b-fcfb56ac40cc] run of content with no syntax marker of
their own — the marker sits at line start. Hard-wrapping a paragraph is
structurally invisible: the parser glues continuation lines back into the same
block no matter where they break, because there is no surrounding grammar for
them to leak into.

## A bullet (container: own text + optional children)

^[01a29f32-f712-789d-920c-f00ff31a5c9f] Bullets are containers. The `- ` marker
makes the line a list item; the item's own text is an inner paragraph, and any
sub-bullets hang off it as a nested list.

- ^[01a29f32-f720-72f6-b1db-596e5a304e3e] A top-level bullet: the marker sits
  AFTER the `- ` syntax marker (position A), so block parsing still sees a list.
  - ^[01a29f32-f725-7bb8-a95b-58239c0569a4] A nested bullet: two-space indent
    makes it a child of the bullet above. This is the hierarchy paragraphs
    cannot have — and the reason wrapping bullets is the risky half: the
    continuation lines live in the same space where the parser decides
    "still this item's text, or a sibling, or a nested list?"

## What Phase-1 shaping would do to this file

- The two paragraphs above would be re-wrapped at ~100 cols (safe — lazy
  continuations, structure can't drift).
- The bullets would stay single-line (unsafe until the marko continuation
  quirk is understood):

- ^[01a29f32-f72a-7a62-8917-2afc150b2f2b] Bullets stay one long line under Phase 1 even when they run past 100 columns, because wrapping them mid-text is what the probes showed marko re-attaching inconsistently.

- ^[01a29f32-f72f-737f-88d7-99800f8f6406] Blank lines at block boundaries would
  appear after shaping — breathing room between heading/paragraph/list
  transitions, verified safe for parity and editing.