# ^[01a2a0e8-8c3a-73f2-8475-ec2848ebc7fc] uuid_md
^[01a2a0e8-8c3e-7fe3-b6a8-986ac3959a21] Reliable bullet-level addressing + editing of linear markdown
files -- so an AI agent can add, modify, and delete individual bullets without the fragile
exact-text edits and over-scope deletions that hand-editing invites.

## ^[01a2a0e8-8c43-7969-b078-6eccce93913a] Orientation
^[01a2a0e8-8c47-760b-ac77-486191bca8e5] This file is the project's orientation document. It is
emitted through the uuid_md tool itself (one verb call per element), in the shaped format -- future
edits should go through the MarkoDoc verbs by uuid rather than hand-editing. The full design record
lives in HANDOFF.md.

- ^[01a2a0e8-8c4a-7f18-99f1-53025d0cdda2] **The problem it solves** -- hand-editing a long linear
  markdown file hits two recurring failure modes: exact-text fragility (find-and-replace requires
  byte-exact reproduction) and over-scope deletion (a delete reaches wider than presented). Every
  element here carries an inline ^[uuid] marker; the four verbs act on exactly one addressed element.
- ^[01a2a0e8-8c50-73cb-84be-3fb24a86ff25] **The tool** -- src/uuid_md/marko_doc.py: MarkoDoc(path)
  with insert (first child), append (last child), edit (uuid kept; a bullet edit replaces only its
  own text, nested children survive), delete (a bullet delete removes its whole subtree; an emptied
  List is cleaned up). Parents: "root" or a bullet uuid; headings and paragraphs are leaves.
- ^[01a2a0e8-8c54-7490-999f-36d5ddf7e33d] **Addressing** -- markers are internal to the addressing
  layer (position A: after the block syntax, e.g. "- ^[uuid] text"); callers pass and receive clean
  content. Markers stay inline -- ruled nonnegotiable 2026-12-22, that is how addressing works.
- ^[01a2a0e8-8c5a-7ac8-93d5-cda3e7fa10dd] **Emission shaping** -- every save writes through
  MarkoDoc._emit: blank lines at block boundaries + hard-wrap at 100 cols + inline-break collapse;
  re-emission is a fixed point (re-emitting a shaped file returns it byte-identical). Rules and
  rationale: HANDOFF section 11; implementation: src/uuid_md/shape.py.
- ^[01a2a0e8-8c60-7c70-a044-1ac5b6353171] **Verification** -- tests/ smoke tests (insert/append,
  edit/delete, real-file edit/delete) plus poc/rebuild_v2.py (97-element rebuild: sequence parity,
  unique markers, fixed point, edit survival). All passing as of 2026-12-22.
- ^[01a2a0e8-8c67-7e0a-91f3-75fd5a6dce80] **Dependencies** -- Python 3; pip install marko (v2.2.6
  verified); local stdlib-only uuid7.py (swappable for any UUIDv7 source).

## ^[01a2a0e8-8c6d-7765-9b31-24ae30257064] Layout
- ^[01a2a0e8-8c72-7084-88a7-c8a87a7ccfce] src/uuid_md/ -- the package: marko_doc.py (core tool),
  shape.py (emission shaping), uuid7.py (UUIDv7 source). Import with src/ on sys.path: from uuid_md
  import MarkoDoc.
- ^[01a2a0e8-8c77-7d1a-a539-9a5c7132ceb4] tests/ -- smoke tests, runnable from the repo root
  (python tests\_mkdoc_test.py and companions); each creates and cleans its own temp file.
- ^[01a2a0e8-8c7d-7d20-ad46-910f6ce70165] poc/ -- rebuild proof-of-concepts: rebuild_poc.py (v1,
  compact emission) and rebuild_v2.py (shaped emission, the current verification vehicle); emitted
  outputs AGENTS_rebuilt.md and AGENTS_rebuilt_v2.md; build_agents.py (this file's builder).
- ^[01a2a0e8-8c82-7928-98d8-e9dc15544cb7] references/ -- navigation reference scripts
  (heading_sections, bullets_in, tree render); the read side an MCP server would be built from.
- ^[01a2a0e8-8c87-72b8-8fb9-7fde82537050] probes/ -- investigation scaffolding: marko behavior
  findings and the shaping bisect trail; evidence, not shipped code.
- ^[01a2a0e8-8c8d-7d93-8fe1-61ef10caa366] HANDOFF.md -- the self-contained design record: why
  marko, verified marko behaviors, design rulings, limitations, and the MCP shape sketch.

## ^[01a2a0e8-8c92-7481-8354-e1b055387511] Working agreements
^[01a2a0e8-8c98-7bc7-ac2d-1a543bc99eeb] General behavioral flow for agents working in this repo
(adopted 2026-12-22; source record: the Qatena standing rules, with Qatena-specific items excluded).

- ^[01a2a0e8-8c9e-7a3a-a734-a2f6c996e19d] **No self-initiated builds** -- never start a
  build/commit cycle without an explicit order; a correction or discussion turn is not a work order.
  When a correction implies a fix, surface the implied action and wait.
- ^[01a2a0e8-8ca3-7c3c-80b5-fbe8ca3f284e] **Refinement is not a green light** -- while wording is
  open, every user statement refines it; only assent ("agreed", "record it", "go ahead") closes the
  loop and authorizes execution. When a statement could be read either way, surface and ask.
- ^[01a2a0e8-8ca9-7810-aa18-3f4fa6b719b7] **Surface and stop** -- any wrinkle mid-execution
  (ambiguity, scope doubt, surface-first question) halts the run until the user responds; this
  always takes priority over run-to-completion.
- ^[01a2a0e8-8cb0-7859-8f75-48b5e81ed220] **Run to completion** -- once handed a real job, execute
  autonomously; details get hammered out before work begins, not during.
- ^[01a2a0e8-8cb7-7136-ab6a-5224893b14c3] **Surface real problems** -- agreement-first is not
  wanted; question unjustified problems you are not aware of.
- ^[01a2a0e8-8cbf-7673-be69-d33e1471c0a3] **Refuse + inform + STOP, never work around** --
  especially for observation goals: if the user is testing whether something works, the attempt
  itself is the deliverable; no substitute experiments. When corrected to do the literal thing, the
  literal thing is the deliverable.
- ^[01a2a0e8-8cc5-7379-88c3-358ff27669e8] **Face value / scope precision** -- take the user's words
  at their stated scope; no spun conjecture; look at actual code and data before theorizing about
  them.
- ^[01a2a0e8-8ccd-7bef-9638-d4548f2271e5] **Commit means the full chain** -- git add, commit, push;
  commits after a build are always useful, do not ask. Checkpoint granularity bounds the damage of
  an un-stoppable run.
- ^[01a2a0e8-8cd4-7b2e-ab20-39fb90d73428] **Read-before-write** -- never open a file for write
  before the replacement content is fully constructed; a write-before-verify splice truncates the
  target even when the splice itself then raises.
- ^[01a2a0e8-8cdb-785b-b4d4-4128293b56e8] **Raise, never default** -- unknown/unrouted tokens and
  verbs fail closed in tests; never fall through to a default branch.
- ^[01a2a0e8-8ce3-75bc-8bab-0aa5fbb8b1eb] **Deletion scope** -- a delete order's scope is exactly
  the presented chunk of text, never wider; if a delete's wording could reach beyond the presented
  chunk, surface the ambiguity and stop.
- ^[01a2a0e8-8cec-7b43-8f54-7e55ceb12b3a] **Register discipline** -- speak in registers: ruled / in
  discussion / live shape / work items. Candidates are conditional on sign-off, never "queued" as
  fact.
- ^[01a2a0e8-8cf4-777d-9c4a-a6b48eb60f34] **Hold the notes** -- while an idea is being worked out,
  keep it in the conversation; no incremental doc updates as rulings land mid-discussion. Commit the
  settled shape in one pass on explicit ask.
- ^[01a2a0e8-8cfc-7855-8928-ebc9c04c6b01] **Delegation** -- semantic breadth stays in the main
  session; mechanical bulk (5+ files, large outputs) goes to subagents.
- ^[01a2a0e8-8d05-7c0f-a980-1cf44e6d87c3] **No installed base** -- sole user; no migration
  machinery, no backward-compatibility constraints; a missing table or row is fixed directly.

## ^[01a2a0e8-8d0d-7fa9-a033-c8d66ac17095] Status (live shape, 2026-12-22)
- ^[01a2a0e8-8d16-7cbd-a383-dbdc273ed76a] **Built and proven** -- MarkoDoc four verbs + uuid
  addressing; emission shaping integrated (Phase-1, _emit fixed point); 97-element rebuild at parity
  (v1 compact, v2 shaped); all smoke tests passing.
- ^[01a2a0e8-8d1e-759d-98c1-09b5e5b37949] **Ruled** -- markers inline (nonnegotiable); the
  clean-projection alternative rejected as conflicting with inline markers; the glue-rule 1-token
  width overflow not worth fiddling with; paragraphs reflow flush, list continuations at the content
  column.
- ^[01a2a0e8-8d27-762a-8abf-86fca52fa0a8] **Known edges** -- LF-assumed position resolution;
  heading/bullet/paragraph element coverage only (no code blocks, blockquotes, tables); root/bullet
  parents only; single-line content contract; whole-file re-parse per call (O(n^2) at scale).
- ^[01a2a0e8-8d30-7f7b-b9f7-547eba4f5a4a] **Work items (awaiting sign-off)** -- the MCP server
  surface (HANDOFF section 9: four mutating verbs + navigation reads: list_sections, list_bullets,
  get, search); marker-shape tuning if readability still suffers after shaping.
