# ^[01a2a0ee-6a46-77f9-8078-8fb6b088d89e] uuid_md
^[01a2a0ee-6a49-770e-aadf-a5d2f305bc97] Reliable bullet-level addressing + editing of linear markdown
files -- so an AI agent can add, modify, and delete individual bullets without the fragile
exact-text edits and over-scope deletions that hand-editing invites.

## ^[01a2a0ee-6a4e-7009-825d-96fb7959874b] Orientation
^[01a2a0ee-6a52-73bf-9621-f9e56a56a2ba] This file is the project's orientation document. It is
emitted through the uuid_md tool itself (one verb call per element), in the shaped format -- future
edits should go through the MarkoDoc verbs by uuid rather than hand-editing. The full design record
lives in HANDOFF.md.

- ^[01a2a0ee-6a56-723f-a1c8-240396eceb0c] **The problem it solves** -- hand-editing a long linear
  markdown file hits two recurring failure modes: exact-text fragility (find-and-replace requires
  byte-exact reproduction) and over-scope deletion (a delete reaches wider than presented). Every
  element here carries an inline ^[uuid] marker; the four verbs act on exactly one addressed element.
- ^[01a2a0ee-6a5a-74d0-947b-6b697a9be7ee] **The tool** -- src/uuid_md/marko_doc.py: MarkoDoc(path)
  with insert (first child), append (last child), edit (uuid kept; a bullet edit replaces only its
  own text, nested children survive), delete (a bullet delete removes its whole subtree; an emptied
  List is cleaned up). Parents: "root" or a bullet uuid; headings and paragraphs are leaves.
- ^[01a2a0ee-6a5e-74d4-834f-76b374d3a011] **Addressing** -- markers are internal to the addressing
  layer (position A: after the block syntax, e.g. "- ^[uuid] text"); callers pass and receive clean
  content. Markers stay inline -- ruled nonnegotiable 2026-12-22, that is how addressing works.
- ^[01a2a0ee-6a62-70fd-92b9-1931dbb59a95] **Emission shaping** -- every save writes through
  MarkoDoc._emit: blank lines at block boundaries + hard-wrap at 100 cols + inline-break collapse;
  re-emission is a fixed point (re-emitting a shaped file returns it byte-identical). Rules and
  rationale: HANDOFF section 11; implementation: src/uuid_md/shape.py.
- ^[01a2a0ee-6a67-7fb7-8f25-15dd3c8edfc8] **Verification** -- tests/ smoke tests (insert/append,
  edit/delete, real-file edit/delete) plus poc/rebuild_v2.py (97-element rebuild: sequence parity,
  unique markers, fixed point, edit survival). All passing as of 2026-12-22.
- ^[01a2a0ee-6a6b-7381-9b5f-76dfa952ab1e] **Dependencies** -- Python 3; pip install marko (v2.2.6
  verified); local stdlib-only uuid7.py (swappable for any UUIDv7 source).

## ^[01a2a0ee-6a6f-7779-8863-14967a18fad7] Layout
- ^[01a2a0ee-6a73-7c1e-b9ef-a82ac9494bcd] src/uuid_md/ -- the package: marko_doc.py (core tool),
  shape.py (emission shaping), uuid7.py (UUIDv7 source). Import with src/ on sys.path: from uuid_md
  import MarkoDoc.
- ^[01a2a0ee-6a78-7b45-8ec2-c6fec709170b] tests/ -- smoke tests, runnable from the repo root
  (python tests\_mkdoc_test.py and companions); each creates and cleans its own temp file.
- ^[01a2a0ee-6a7c-7494-bf6f-f9bd393e8d9b] poc/ -- rebuild proof-of-concepts: rebuild_poc.py (v1,
  compact emission) and rebuild_v2.py (shaped emission, the current verification vehicle); emitted
  outputs AGENTS_rebuilt.md and AGENTS_rebuilt_v2.md; build_agents.py (this file's builder).
- ^[01a2a0ee-6a81-7ec3-84e9-a1a1fab94a5e] references/ -- navigation reference scripts
  (heading_sections, bullets_in, tree render); the read side an MCP server would be built from.
- ^[01a2a0ee-6a87-702e-9100-7085a9e5f189] mcp_server/ -- the MCP server skeleton (ping only, stdio,
  mcp 2.x); the proposed tool surface + rationale: HANDOFF section 9 (awaiting sign-off).
- ^[01a2a0ee-6a8c-7f5b-a1ba-d7b2e7c10ec9] probes/ -- investigation scaffolding: marko behavior
  findings and the shaping bisect trail; evidence, not shipped code.
- ^[01a2a0ee-6a91-7740-a742-304be45d75bd] HANDOFF.md -- the self-contained design record: why
  marko, verified marko behaviors, design rulings, limitations, and the MCP shape sketch.

## ^[01a2a0ee-6a97-7c32-ae95-bdd073aba6f3] Working agreements
^[01a2a0ee-6a9c-774f-8ec5-180d26e79a1e] General behavioral flow for agents working in this repo
(adopted 2026-12-22; source record: the Qatena standing rules, with Qatena-specific items excluded).

- ^[01a2a0ee-6aa2-7545-a053-dc393e8eb789] **No self-initiated builds** -- never start a
  build/commit cycle without an explicit order; a correction or discussion turn is not a work order.
  When a correction implies a fix, surface the implied action and wait.
- ^[01a2a0ee-6aa7-729f-917a-47ddbedd8794] **Refinement is not a green light** -- while wording is
  open, every user statement refines it; only assent ("agreed", "record it", "go ahead") closes the
  loop and authorizes execution. When a statement could be read either way, surface and ask.
- ^[01a2a0ee-6aad-76b1-95b3-fae8064acba0] **Surface and stop** -- any wrinkle mid-execution
  (ambiguity, scope doubt, surface-first question) halts the run until the user responds; this
  always takes priority over run-to-completion.
- ^[01a2a0ee-6ab3-7db1-9ebb-34ca8b817a8c] **Run to completion** -- once handed a real job, execute
  autonomously; details get hammered out before work begins, not during.
- ^[01a2a0ee-6ab9-7fd8-b167-373ac70df3de] **Surface real problems** -- agreement-first is not
  wanted; question unjustified problems you are not aware of.
- ^[01a2a0ee-6abf-7302-8932-cd7ce84db31f] **Refuse + inform + STOP, never work around** --
  especially for observation goals: if the user is testing whether something works, the attempt
  itself is the deliverable; no substitute experiments. When corrected to do the literal thing, the
  literal thing is the deliverable.
- ^[01a2a0ee-6ac5-7feb-9082-a6f2fd4b0997] **Face value / scope precision** -- take the user's words
  at their stated scope; no spun conjecture; look at actual code and data before theorizing about
  them.
- ^[01a2a0ee-6acc-7e1d-b5a3-7ffe58b11ff4] **Commit means the full chain** -- git add, commit, push;
  commits after a build are always useful, do not ask. Checkpoint granularity bounds the damage of
  an un-stoppable run.
- ^[01a2a0ee-6ad3-799d-907f-b33822fbdfe0] **Read-before-write** -- never open a file for write
  before the replacement content is fully constructed; a write-before-verify splice truncates the
  target even when the splice itself then raises.
- ^[01a2a0ee-6ada-7045-be5a-e91985bb630a] **Raise, never default** -- unknown/unrouted tokens and
  verbs fail closed in tests; never fall through to a default branch.
- ^[01a2a0ee-6ae0-7a2e-97c1-1ded15465578] **Deletion scope** -- a delete order's scope is exactly
  the presented chunk of text, never wider; if a delete's wording could reach beyond the presented
  chunk, surface the ambiguity and stop.
- ^[01a2a0ee-6ae7-7d89-be35-c45e9909c0c0] **Register discipline** -- speak in registers: ruled / in
  discussion / live shape / work items. Candidates are conditional on sign-off, never "queued" as
  fact.
- ^[01a2a0ee-6aee-78c1-abfd-39bd425d88f5] **Hold the notes** -- while an idea is being worked out,
  keep it in the conversation; no incremental doc updates as rulings land mid-discussion. Commit the
  settled shape in one pass on explicit ask.
- ^[01a2a0ee-6af6-76f6-95d9-b20b0fe04e19] **Delegation** -- semantic breadth stays in the main
  session; mechanical bulk (5+ files, large outputs) goes to subagents.
- ^[01a2a0ee-6afd-74f2-a058-0ae138095dbc] **No installed base** -- sole user; no migration
  machinery, no backward-compatibility constraints; a missing table or row is fixed directly.

## ^[01a2a0ee-6b05-740f-b55a-38b95e38c619] Status (live shape, 2026-12-22)
- ^[01a2a0ee-6b0d-72cd-90d0-5f89da46bdea] **Built and proven** -- MarkoDoc four verbs + uuid
  addressing; emission shaping integrated (Phase-1, _emit fixed point); 97-element rebuild at parity
  (v1 compact, v2 shaped); all smoke tests passing.
- ^[01a2a0ee-6b15-778d-ab51-5774d93406d5] **Ruled** -- markers inline (nonnegotiable); the
  clean-projection alternative rejected as conflicting with inline markers; the glue-rule 1-token
  width overflow not worth fiddling with; paragraphs reflow flush, list continuations at the content
  column.
- ^[01a2a0ee-6b1e-77f2-98f4-6876b1547f39] **Known edges** -- LF-assumed position resolution;
  heading/bullet/paragraph element coverage only (no code blocks, blockquotes, tables); root/bullet
  parents only; single-line content contract; whole-file re-parse per call (O(n^2) at scale).
- ^[01a2a0ee-6b27-7c79-a1be-c729ff889f32] **Work items (awaiting sign-off)** -- the MCP server
  surface (HANDOFF section 9: four mutating verbs + navigation reads: list_sections, list_bullets,
  get, search); marker-shape tuning if readability still suffers after shaping.
