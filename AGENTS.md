# ^[01a2a0f6-b348-7e15-82d4-3cea61a8b087] uuid_md
^[01a2a0f6-b34b-7bca-a6f9-1573ff1d9a3d] Reliable bullet-level addressing + editing of linear markdown
files -- so an AI agent can add, modify, and delete individual bullets without the fragile
exact-text edits and over-scope deletions that hand-editing invites.

## ^[01a2a0f6-b34f-7bf1-b5a7-4a9d5bf1ce2b] Orientation
^[01a2a0f6-b353-7b18-9e23-a88c63fe2383] This file is the project's orientation document. It is
emitted through the uuid_md tool itself (one verb call per element), in the shaped format -- future
edits should go through the MarkoDoc verbs by uuid rather than hand-editing. The full design record
lives in HANDOFF.md.

- ^[01a2a0f6-b356-7bef-a4d6-01fb87a9f3ea] **The problem it solves** -- hand-editing a long linear
  markdown file hits two recurring failure modes: exact-text fragility (find-and-replace requires
  byte-exact reproduction) and over-scope deletion (a delete reaches wider than presented). Every
  element here carries an inline ^[uuid] marker; the four verbs act on exactly one addressed element.
- ^[01a2a0f6-b359-7207-89e2-81a91aa3e518] **The tool** -- src/uuid_md/marko_doc.py: MarkoDoc(path)
  with insert (first child), append (last child), edit (uuid kept; a bullet edit replaces only its
  own text, nested children survive), delete (a bullet delete removes its whole subtree; an emptied
  List is cleaned up). Parents: "root", a bullet uuid (nesting), or a heading uuid (section
  placement over the derived range -- ruled 2026-12-23, HANDOFF 16); paragraphs are leaves. Sibling
  anchor (ruled 2026-12-23, HANDOFF 17): a `sibling` uuid on insert/append (and a `sibling` field on
  tree nodes -- xref or uuid) positions the new element directly after the referenced element -- it
  JOINS that list when the element is a bullet, else a standalone block starts after the sibling's
  top-level block; the parent scopes the placement, the sibling positions it; scope mismatch and
  re-merge adjacency are refused.
- ^[01a2a0f6-b35d-73ad-b2ee-7bbc46126f13] **Addressing** -- markers are internal to the addressing
  layer (position A: after the block syntax, e.g. "- ^[uuid] text"); callers pass and receive clean
  content. Markers stay inline -- ruled nonnegotiable 2026-12-22, that is how addressing works.
- ^[01a2a0f6-b361-7bee-bd29-a4320688ecc0] **Emission shaping** -- every save writes through
  MarkoDoc._emit: blank lines at block boundaries + hard-wrap at 100 cols + inline-break collapse;
  re-emission is a fixed point (re-emitting a shaped file returns it byte-identical). Rules and
  rationale: HANDOFF section 11; implementation: src/uuid_md/shape.py.
- ^[01a2a0f6-b365-7d91-92cd-e63a3b202fdc] **Verification** -- tests/ smoke tests (insert/append,
  edit/delete, real-file edit/delete, uuid stability) plus poc/rebuild_v2.py (97-element rebuild:
  sequence parity, unique markers, fixed point, edit survival). All passing as of 2026-12-22.
- ^[01a2a0f6-b369-7d9a-9a7f-577bf79a6735] **Dependencies** -- Python 3; pip install marko (v2.2.6
  verified); local stdlib-only uuid7.py (swappable for any UUIDv7 source).

## ^[01a2a0f6-b36e-7386-b357-437ef59c8bd1] Layout
- ^[01a2a0f6-b373-79ad-a099-44cc627cf7ac] src/uuid_md/ -- the package (distribution "uuid-md",
  pyproject.toml at the root): marko_doc.py (core tool), shape.py (emission shaping), mcp_server.py
  (the packaged MCP server module), uuid7.py (UUIDv7 source). Install: pip install git+...; launch
  the server: python -m uuid_md.mcp_server (HANDOFF 14).
- ^[01a2a0f6-b378-7603-89b3-ebda287a6d2a] tests/ -- smoke tests, runnable from the repo root
  (python tests\_mkdoc_test.py and companions); each creates and cleans its own temp file.
- ^[01a2a0f6-b37e-7e6c-8520-f1e1ef390031] poc/ -- rebuild proof-of-concepts: rebuild_poc.py (v1,
  compact emission) and rebuild_v2.py (shaped emission, the current verification vehicle); emitted
  outputs AGENTS_rebuilt.md and AGENTS_rebuilt_v2.md; build_agents.py (this file's ONE-TIME
  bootstrap builder -- re-running it would remint every uuid; AGENTS.md is maintained in-place
  through the verbs, ruled 2026-12-22).
- ^[01a2a0f6-b385-7bf3-8f61-8648a8d07409] references/ -- navigation reference scripts
  (heading_sections, bullets_in, tree render); the read side an MCP server would be built from.
- ^[01a2a0f6-b38a-7848-a78a-32cd3d683e72] mcp_server/ -- the MCP server skeleton (ping only, stdio,
  mcp 2.x); the proposed tool surface + rationale: HANDOFF section 9 (awaiting sign-off).
- ^[01a2a0f6-b391-7fae-8fe6-cd50bff5dd92] probes/ -- investigation scaffolding: marko behavior
  findings and the shaping bisect trail; evidence, not shipped code.
- ^[01a2a0f6-b397-7905-9334-48b65fade273] HANDOFF.md -- the self-contained design record: why
  marko, verified marko behaviors, design rulings, limitations, and the MCP shape sketch.

## ^[01a2a0f6-b39d-7111-a5d6-985b47b9d7eb] Working agreements
^[01a2a0f6-b3a3-7721-9f77-9cfa1c53a433] General behavioral flow for agents working in this repo
(adopted 2026-12-22; source record: the Qatena standing rules, with Qatena-specific items excluded).

- ^[01a2a0f6-b3a9-7124-830f-cbcd342cdfa3] **No self-initiated builds** -- never start a
  build/commit cycle without an explicit order; a correction or discussion turn is not a work order.
  When a correction implies a fix, surface the implied action and wait.
- ^[01a2a0f6-b3ae-7e94-b944-8dc9b01b7e57] **Refinement is not a green light** -- while wording is
  open, every user statement refines it; only assent ("agreed", "record it", "go ahead") closes the
  loop and authorizes execution. When a statement could be read either way, surface and ask.
- ^[01a2a0f6-b3b4-7b65-9b4b-637ce2f689d7] **Surface and stop** -- any wrinkle mid-execution
  (ambiguity, scope doubt, surface-first question) halts the run until the user responds; this
  always takes priority over run-to-completion.
- ^[01a2a0f6-b3ba-7d42-b285-eef816a7bb8c] **Run to completion** -- once handed a real job, execute
  autonomously; details get hammered out before work begins, not during.
- ^[01a2a0f6-b3c0-70bc-9c1d-40269a677081] **Surface real problems** -- agreement-first is not
  wanted; question unjustified problems you are not aware of.
- ^[01a2a0f6-b3c6-7ca2-b806-9dd83bd98ba3] **Refuse + inform + STOP, never work around** --
  especially for observation goals: if the user is testing whether something works, the attempt
  itself is the deliverable; no substitute experiments. When corrected to do the literal thing, the
  literal thing is the deliverable.
- ^[01a2a0f6-b3cc-76e4-a5a4-55aa7ced7b34] **Face value / scope precision** -- take the user's words
  at their stated scope; no spun conjecture; look at actual code and data before theorizing about
  them.
- ^[01a2a0f6-b3d4-7d8d-bdc1-24567f1d8636] **Commit means the full chain** -- git add, commit, push;
  commits after a build are always useful, do not ask. Checkpoint granularity bounds the damage of
  an un-stoppable run.
- ^[01a2a0f6-b3db-73c6-b909-5e4365492236] **Read-before-write** -- never open a file for write
  before the replacement content is fully constructed; a write-before-verify splice truncates the
  target even when the splice itself then raises.
- ^[01a2a0f6-b3e2-78be-b967-9b45df10945e] **Raise, never default** -- unknown/unrouted tokens and
  verbs fail closed in tests; never fall through to a default branch.
- ^[01a2a0f6-b3e9-7e95-8704-0dcd5ee5269f] **Deletion scope** -- a delete order's scope is exactly
  the presented chunk of text, never wider; if a delete's wording could reach beyond the presented
  chunk, surface the ambiguity and stop.
- ^[01a2a0f6-b3f0-7d05-9eba-4ac67d6162a5] **Register discipline** -- speak in registers: ruled / in
  discussion / live shape / work items. Candidates are conditional on sign-off, never "queued" as
  fact.
- ^[01a2a0f6-b3f7-7d3e-9d30-7e5fe6d04085] **Hold the notes** -- while an idea is being worked out,
  keep it in the conversation; no incremental doc updates as rulings land mid-discussion. Commit the
  settled shape in one pass on explicit ask.
- ^[01a2a0f6-b400-7dce-ad0a-b14ebce3025f] **Delegation** -- semantic breadth stays in the main
  session; mechanical bulk (5+ files, large outputs) goes to subagents.
- ^[01a2a0f6-b409-75a8-ba19-999f74cc25bb] **No installed base** -- sole user; no migration
  machinery, no backward-compatibility constraints; a missing table or row is fixed directly.

## ^[01a2a0f6-b412-7f1e-9077-b0723ab80af7] Status (live shape, 2026-12-22)
- ^[01a2a0f6-b41b-7010-baa0-e25a40d951c9] **Built and proven** -- MarkoDoc four verbs + uuid
  addressing; emission shaping integrated (Phase-1, _emit fixed point); 97-element rebuild at parity
  (v1 compact, v2 shaped); all smoke tests passing.
- ^[01a2a0f6-b422-76c1-b39c-a480ed0c6e36] **Ruled** -- markers inline (nonnegotiable); the
  clean-projection alternative rejected as conflicting with inline markers; the glue-rule 1-token
  width overflow not worth fiddling with; paragraphs reflow flush, list continuations at the content
  column; uuid stability is a project invariant (2026-12-22): existing element uuids must never
  shift under in-place maintenance -- AGENTS.md is maintained through the verbs, rebuild scripts are
  bootstrap/PoC-only ("whole project is moot if the ids keep shifting"). Regression:
  tests/_uuid_stability_test.py.
- ^[01a2a0f6-b42b-728e-9597-ce02f9b7b26d] **Known edges** -- LF-assumed position resolution;
  heading/bullet/paragraph element coverage only (no code blocks, blockquotes, tables); root/bullet
  parents only; single-line content contract; whole-file re-parse per call (O(n^2) at scale).
- ^[01a2a0f6-b434-7061-8c37-01a6ccb189a8] **MCP server surface (built 2026-12-22, packaged
  2026-12-23)** -- src/uuid_md/mcp_server.py (mcp 2.x, stdio; production launch: python -m
  uuid_md.mcp_server; repo-compat launcher: mcp_server/server.py): read side md_list_sections /
  md_list_bullets / md_get / md_search; mutating side md_insert / md_append / md_edit / md_delete
  (insert/append take the section `parent` and the positional `sibling` anchor -- HANDOFF 16/17);
  md_append_tree (whole-tree construction in one atomic call via transient x-refs; nodes take a
  `sibling` field); md_convert / md_export (format bracket: plain markdown in, clean projection out
  -- HANDOFF 15); md_ping (carries the server version). Fail-closed everywhere; integrity batch per
  the external review (HANDOFF 13). Details: HANDOFF sections 9 + 14 + 16 + 17.
- ^[01a2a0f6-b43c-768a-8f42-10eb9bb4e400] **Work items (awaiting sign-off)** -- md_get derived
  heading ancestry (section_path); general mixed-op batch verb (the tree verb covers construction;
  no mixed workload yet); e2e workflow test through the MCP client; marker-shape tuning if
  readability still suffers; Goose-harness schema check for md_append_tree's nested node fields
  (HANDOFF 13).
- ^[01a2a112-12b4-7596-a989-273df7a281f4] **External review batch (2026-12-22)** -- an external
  review's findings were triaged; adopted: atomic writes, duplicate-marker rejection, LF-only
  enforcement, unsupported-block guard, validation ranges, and the transient x-ref tree verb;
  deferred items recorded as work items. Ruled by the user: refs are x-prefixed and request-local
  only -- the uuid remains the sole durable identity. Record: HANDOFF 13.
