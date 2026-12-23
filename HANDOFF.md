# uuid_md — HANDOFF

**Scope:** the marko-based markdown addressing bridge built 2026-12-22. This document is
self-contained — a fresh session can build a basic MCP server from it without any other
project context. The only outside dependency is `uuid7.py`, copied in from Qatena
(standard UUIDv7; swappable for any UUIDv7 source).

**Project goal (one line):** reliable bullet-level addressing + editing of *linear* markdown
files (the kind that live in a repo, e.g. an agent orientation doc), so an AI agent can add /
modify / delete individual bullets without the fragile exact-text edits and over-scope
deletions that hand-editing invites.

**Repo layout (organized 2026-12-22):** `src/uuid_md/` = the importable package (`marko_doc.py`,
`shape.py`, `mcp_server.py`, `uuid7.py`, `__init__.py` re-exports `MarkoDoc` + `MARK_RE`);
`pyproject.toml` at the root (distribution "uuid-md"; HANDOFF 14); `tests/` = the smoke tests;
`AGENTS.md` = the project orientation document, built through the tool in the shaped format
(builder: `poc/build_agents.py` -- ONE-TIME bootstrap; the file is maintained in-place through
the verbs, ruled 2026-12-22, section 12);
`poc/` = `rebuild_poc.py` + `AGENTS_rebuilt.md`; `references/` = the navigation reference scripts;
`probes/` = investigation scaffolding; `mcp_server/` = the dev harness (compatibility launcher
+ client test harness; the packaged server module lives in `src/uuid_md/mcp_server.py`).
File names within each folder are unchanged from the
original dump; paths in this doc reflect the organized layout.

---

## 1. Why this exists / the problem it solves

An agent maintaining a long linear markdown file by hand hits two recurring failure modes:

1. **Exact-text fragility** — find-and-replace editing requires reproducing the target text
   byte-exact; em-dashes, hard-wraps, and whitespace are constant failure points.
2. **Over-scope deletion** — a delete that "removes this bullet" can reach wider than
   intended and destroy unpresented neighbors.

The chosen solution: parse the file into a tree where **every element is addressable**, and
expose four scoped verbs (insert / append / edit / delete) that operate on exactly one element.
Addressing is by an embedded `^[uuid]` marker per element, so no exact-text matching and no
delete can touch anything but the addressed element.

**Why marko** (alternatives were evaluated and rejected):
- It is a proven Python markdown parser (`pip install marko`, v2.2.6 verified) that *also*
  ships a Markdown writer (`MarkdownRenderer`, AST → markdown). So marko does both halves —
  the hard parsing and the serialization — and the glue is thin + auditable.
- It keeps files as **plain linear markdown** (no embedded-database/app requirement, no
  outliner paradigm shift). Rejected alternatives: Blockmark (marker tool, no add/delete,
  a Windows path bug), Logseq/mcp-logseq (best addressing model but requires running Logseq
  + outliner graph, wrong shape for linear repo files), various MCP markdown editors
  (paragraph-level or section-level addressing only — none reached the bullet/listItem level).
- marko's block model gives **listItem as a first-class node** with a source span — that is
  the bullet-level addressability this whole effort hinges on.

---

## 2. What was built (and proven)

### The tool — `marko_doc.py` (`MarkoDoc` class)
Model: **marko parses (markdown → AST) → the tool mutates the AST → `MarkdownRenderer`
serializes back (AST → markdown).** Each mutation re-reads, re-parses, mutates, re-renders,
and re-writes the whole file (the "on disk per call" model).

Four verbs, all addressed by an internal `^[uuid]` marker:

| verb | signature | behavior |
|---|---|---|
| `insert` | `(parent, element, content, **attrs)` | add child as the **first / immediate** child |
| `append` | `(parent, element, content, **attrs)` | add child at the **end** |
| `edit`   | `(uuid, content, **attrs)` | replace content, **uuid kept**; for a bullet, replaces only its OWN text (nested sub-bullets survive) |
| `delete` | `(uuid)` | remove element; a bullet delete removes its **whole subtree**; cleans up a List left empty |

- `parent` = a uuid string, or the literal `"root"` for the document root.
- `element` = `"heading"` (requires `level` attr), `"bullet"`, or `"paragraph"`.
- `content` = clean text (no marker; the marker is internal to the addressing layer).
- Consecutive top-level bullets appended to root **join one list** (list-join logic).
- `insert`/`append` return the minted uuid; `delete` returns the deleted element's clean content.
- `find_by_uuid(uuid)` resolves a uuid to its element node (used internally; exposed).

### The proof-of-concept — `rebuild_poc.py` → `AGENTS_rebuilt.md`
Rebuilt a real ~570-line orientation file (AGENTS.md, read-only) into a new file using
**one `append()` call per element** — 97 calls (11 headings, 4 paragraphs, 82 bullets).

**Semantic parity was verified five independent ways:**
- element sequence exact match (97 == 97: type / level / depth / content)
- bullet depth distribution identical: `{0: 52, 1: 29, 2: 1}`
- 97 unique markers, all resolve to nodes (sampled 5/5)
- edge cases round-trip clean: a `` `.qatena\` `` backslash code-span (no escaping), a
  depth-2 nested bullet
- render is **idempotent** — the rebuilt file is a render fixed-point (re-parse → re-render is
  byte-identical), so future edits converge rather than drift

### edit/delete validated on the real file (`_ed_real_test.py`)
On a throwaway copy of the 97-element rebuilt doc: editing the "Design kernels" bullet
(depth 0, **29 nested children**) preserved all 29 nested children; deleting a depth-1 leaf
removed exactly one bullet (82 → 81) with parent + siblings intact.

---

## 3. marko behaviors discovered (verified — don't re-derive these)

These were established empirically during the build (see `probes/`):

1. **API shape.** `marko.parse(text) -> Document`; block nodes via `doc.children`. Each node
   has `.get_type()` (`"Heading"`, `"List"`, `"ListItem"`, `"Paragraph"`, `"BlankLine"`, ...),
   `.children`, and `.source_span`.
2. **`source_span`** = `(start, end)` indices into the **normalized** source (line terminators
   collapsed to `\n`). For an LF file, buffer == original, so spans map directly. (See the LF
   limitation in §6.)
3. **Block vs inline.** Distinguish with `isinstance(node, marko.block.BlockElement)`. Inline
   children (`RawText`, `StrongEmphasis`, `CodeSpan`, ...) also have `.children` — filter to
   `BlockElement` when walking structure.
4. **List/ListItem structure.** `List.children` = list of `ListItem`. `ListItem.children` =
   `[Paragraph, (optional nested List)]`. A bullet's *own text* is its `Paragraph` child; its
   *sub-bullets* live in a nested `List` child. `List` also carries `.bullet`, `.ordered`,
   `.tight` attrs.
5. **`MarkdownRenderer` reflows but is faithful + idempotent.** Rendering strips the leading
   indent of hard-wrapped continuation lines (so a hard-wrapped bullet becomes single-line) and
   emits compact markdown (no blank lines between blocks). Despite that, re-parse preserves the
   full structure (97 == 97 elements) and render is a fixed-point. Net: output is *semantically*
   faithful and stable, *visually* normalized.
6. **Escaping is contextual, not general.** `MarkdownRenderer.render_literal` prepends `\` only
   to `Literal` nodes, and a `Literal` is only created for a **pre-existing** `\`+punctuation
   escape sequence in the source. Fresh content with no backslashes renders clean. Building each
   element from a fresh fragment (`marko.parse("- ^[uuid] content")`) therefore avoids escapes
   entirely — this is why the rebuild produced zero escape artifacts even though a whole-document
   re-render of some content introduced a few.
7. **The `^[uuid]` marker is tolerated inline.** `^[...]` parses as literal text and survives
   parse → render for bullets, headings, and paragraphs alike (verified). It does not break
   block parsing as long as it sits *after* the block syntax marker (position A, §4).
8. **`marko.parse` is deterministic** — identical input → identical spans every time.
9. **Deps.** `marko` is pip-installable, core has no required extras. `MarkdownRenderer` needs
   no extras. (The optional `toc` extension wants `python-slugify`; not needed here.)

---

## 4. Design decisions (user-ruled — preserve these)

- **Marker = position A:** prepended to the element's *content*, i.e. after the block syntax:
  - bullet: `- ^[uuid] content`
  - heading: `## ^[uuid] Goal`
  - paragraph: `^[uuid] text` (paragraphs have no syntax marker, so marker is at line start)
  - Rationale: a marker *before* the syntax (`^[uuid] - text`) breaks block parsing (the line no
    longer starts with `-`). There is a space between marker and content.
- **Markers are internal** to the addressing layer. Callers pass/receive clean content; the
  marker is embedded on write and stripped on read/compare. (parity strips markers before diffing)
- **`element` = type**, with extra params as needed (heading `level`).
- **List-join:** consecutive top-level bullets append-to-root join a single list.
- **Parents:** `root`, `bullet` (ListItem -- nesting), and -- since the 2026-12-23 ruling (section 16) -- `heading` (section placement over the derived range: the heading plus the sibling run until the next same-or-higher-level heading). Paragraphs are leaves (not parents). The rebuild used `root` for top-level and the parent bullet's uuid for nesting. User: structure preservation is what matters, not the names.
- **insert = first/immediate child; append = last child.**
- **delete scope:** a bullet delete removes its whole subtree (outliner convention); an emptied
  List is removed too.
- **The 80-char hard-wrap was a safeguard against bad hand edits, NOT a hard requirement.** marko's
  normalization (single-line bullets, compact, no blank lines) is acceptable.

---

## 5. Navigation logic (the MCP's read side will need this)

The four verbs mutate, but to use them an agent must first *find* targets (a parent uuid, an
element uuid). That navigation logic already exists in the repo as references:

- **`references/_marko_walk.py`** — `heading_sections(doc)` yields each heading with its section body
  (nodes until the next same-or-higher-level heading); `bullets_in(body)` yields a flattened
  `(depth, ListItem)` list in document order, recursing into nested lists. This is the
  "update a bullet off a TOC" navigation path.
- **`references/_marko_tree.py`** — renders the block-level tree (Document → blocks → nested lists) with
  each node's type + source_span; includes the depth-distribution / determinism / completeness
  checks used to validate the tree.
- **`marko_doc._find_with_ancestors(text, doc, uuid)`** — resolves a uuid to `(element_node,
  ancestors)`, so the caller knows the element and its parent chain. (`_find_owner` returns just
  the node.) Note: it locates the marker position in the raw text and matches it against node
  `source_span`s — see the LF limitation.

A basic MCP server should expose a **navigation/read surface** alongside the verbs, e.g.:
- `list_sections(path)` → heading tree (level + text)
- `list_bullets(path, section?)` → bullets with their uuids + depth (+ content preview)
- `get_element(path, uuid)` → that element's clean content
- (optionally) `search(path, query)` → matching elements with uuids

Without discovery the verbs aren't usable (you can't address a target you can't find).

---

## 6. Limitations / known edges (design around these)

1. **LF-assumed.** Position resolution (`_find_with_ancestors`) finds the marker in the raw text
   and compares against `source_span`s, which are in *normalized* (LF) coordinates. For an LF
   file these align. For a **CRLF** file they would not — the marker position would need
   normalized-coordinate mapping before comparison. All files used here are LF. *If CRLF support
   is wanted, normalize the text for position search (mirror marko's `_preprocess_text`:
   `\r\n`/`\r` → `\n`).*
2. **Element types covered:** heading / bullet / paragraph only. The rebuild encountered nothing
   else. Code blocks, blockquotes, tables, and thematic breaks are **not** handled — extending
   means adding a builder + placement branch per type.
3. **Parent types:** `root`, `bullet` (nesting), and -- since the 2026-12-23
   ruling (section 16) -- `heading` (section placement over the derived range:
   the heading plus sibling blocks up to the next same-or-higher-level
   heading). Paragraphs are leaves.
4. **Content should be clean and single-line.** The builders parse a one-line fragment
   (`- ^[uuid] {content}`); multi-line content could parse as multiple blocks. The rebuild
   normalized extracted content to single-line (whitespace collapsed).
5. **Performance:** every verb re-reads / re-parses / re-renders / re-writes the whole file —
   fine at this size, but O(n²) for many calls on a very large doc. (A batch/append-many verb or
   an in-memory document handle would address this if it matters.)
6. **Marker overhead at scale:** ~38 chars per bullet. At development-mode scale (thousands of
   bullets) that's real size + reading noise. Resolution worth considering: a **marked source**
   (what the tool edits) + a **clean projection** (markers stripped, rendered for reading).
   Note this source→projection split is the same shape as the Qatena autoexport direction — but
   the MCP can be built without deciding that yet.
7. **Idempotent-but-normalized:** because `MarkdownRenderer` reflows, the first write to a
   hard-wrapped file normalizes its formatting (single-line bullets, compact, no blank lines).
   Subsequent writes are stable (fixed-point).

---

## 7. File manifest (what's in this folder + provenance)

| file | role | runs in uuid_md? |
|---|---|---|
| `README.md` | project starter + layout/run summary | — |
| `HANDOFF.md` | this document | — |
| `src/uuid_md/marko_doc.py` | **the core tool** (`MarkoDoc`: insert/append/edit/delete + addressing). Copied from Qatena scratch; import adapted for the package (relative `uuid7` import) | yes |
| `src/uuid_md/shape.py` | emission shaping pass (blank lines + wrap + inline-break collapse); `MarkoDoc._emit` writes through it (HANDOFF §11) | yes |
| `src/uuid_md/uuid7.py` | UUIDv7 source (stdlib-only). Copied from Qatena `qatena/uuid7.py` (read-only origin). **Swap for any UUIDv7 if preferred** | (module) |
| `src/uuid_md/__init__.py` | package init; re-exports `MarkoDoc` + `MARK_RE` | (module) |
| `poc/rebuild_poc.py` | rebuild driver + parity check (usage example). Source doc path is now a **CLI argument** (`python poc\rebuild_poc.py <source.md>`) — the handoff-era default path no longer exists | needs arg |
| `tests/_mkdoc_test.py` | insert/append smoke test (list-join, nesting, idempotence) | yes |
| `tests/_mkdoc_ed_test.py` | edit/delete smoke test (nested-preserve, subtree-delete, empty-list cleanup) | yes |
| `tests/_ed_real_test.py` | edit/delete on the real 97-element doc (reads `poc/AGENTS_rebuilt.md`) | yes |
| `references/_marko_walk.py` | **navigation reference** (`heading_sections`, `bullets_in`). Reads `AGENTS.md` from cwd — adapt path | needs path adapt |
| `references/_marko_tree.py` | **navigation reference** (tree render + structure checks). Reads `AGENTS.md` from cwd — adapt path | needs path adapt |
| `poc/AGENTS_rebuilt.md` | PoC output — a real doc rebuilt through the tool; **sample of the marked format** + parity evidence (97 elements, markers embedded) | (data) |
| `probes/` | investigation scaffolding behind §3 (marker tolerance, escaping, tree structure, parity). Findings are captured in this doc; these are the runnable evidence | reference only |

---

## 8. Dependencies & how to run

- **Python 3** (verified on an Anaconda install).
- **marko** — `pip install marko` (v2.2.6 verified). No extras needed for `MarkdownRenderer`.
- **uuid7.py** — local, stdlib-only (`secrets`, `time`).

Smoke tests (each creates + cleans its own temp file in `tests/`; runnable from the repo root):
```
python tests\_mkdoc_test.py       # insert/append
python tests\_mkdoc_ed_test.py    # edit/delete
python tests\_ed_real_test.py     # edit/delete on the real rebuilt doc
```
All three passed at handoff time and again after the 2026-12-22 reorganization.
The package is importable via `src/` on `sys.path` (`from uuid_md import MarkoDoc`);
the tests self-bootstrap that path.

---

## 9. MCP server surface (implemented 2026-12-22; original proposal below)

Status: surface IMPLEMENTED 2026-12-22 under build discretion ("go ahead and build as you
see fit, incrementally, one tool at a time"): all eight tools + md_ping are live in
`mcp_server/server.py` (mcp 2.x MCPServer, stdio). Each tool was client-tested
(`mcp_server/_tool_test.py`) and the server cycled (extension disable/enable) between
builds. Position #4 was resolved under that discretion: multi-line content is REJECTED
(not normalized). Mutating tools additionally fail closed on a missing file (no surprise
creation) and on leaf parents (headings/paragraphs). Original proposal below.

### Read side (navigation — without this the verbs aren't usable)

| tool | returns | built from |
|---|---|---|
| `md_list_sections(path)` | heading tree: level + uuid + text | `references/_marko_walk.py` `heading_sections` |
| `md_list_bullets(path, section=None)` | bullets in order: uuid + depth + content preview | `bullets_in` |
| `md_get(path, uuid)` | one element: type, level/depth, clean content (marker stripped), ancestors | `_find_with_ancestors` |
| `md_search(path, query)` | matching elements: uuid + type + preview (substring, case-insensitive to start) | new, thin |

### Mutating side (thin wrappers over the four verbs)

| tool | signature | returns |
|---|---|---|
| `md_insert(path, parent, element, content, level=None)` | parent = "root", bullet uuid (nesting), or heading uuid (section -- HANDOFF 16) | minted uuid |
| `md_append(path, parent, element, content, level=None)` | same | minted uuid |
| `md_edit(path, uuid, content, level=None)` | bullet edit keeps children | new clean content |
| `md_delete(path, uuid)` | bullet delete = subtree | deleted content (confirmation/undo visibility) |

### Conversion tools (ruled 2026-12-23, HANDOFF section 15)

| tool | signature | behavior |
|---|---|---|
| `md_convert(source, target)` | plain markdown IN | extract supported elements, one append_tree, fresh markers + shaped emission; source read-only |
| `md_export(path, target)` | clean markdown OUT | strip markers (layout preserved), one-way projection |

Both fail closed: no overwrites (target must not exist); convert additionally
refuses already-marked sources, non-LF sources, and unsupported block content
(all offenders named -- never silently dropped); export refuses non-LF and
duplicate-marker sources.

### Design positions (proposed, flagged for ruling)

1. **Markers stay internal** — every tool takes and returns clean content; uuids are the only
   addressing currency; list previews strip markers. (Per the nonnegotiable ruling.)
2. **Stateless per-call `path`** — instantiate `MarkoDoc(path)` per call, no server-side
   document state; matches the re-read-per-call model.
3. **Fail closed everywhere** — uuid-not-found, unknown element type, heading without `level`,
   leaf-as-parent: explicit errors, never a silent default. (Raise-never-default applied to
   the tool surface.)
4. **Single-line content: reject, don't normalize** — multi-line `content` errors with a clear
   message rather than silently collapsing whitespace. *Judgment call — the open question.*
5. **No batch verb in the prototype** — one call per operation matches the current model;
   batch/append-many can follow if the PoC shows need (§6.5).
6. **Prototype transport**: Python + mcp 2.x (`MCPServer`, stdio). Deliberately boring; the
   surface is the experiment, not the plumbing.

### Prototype cut

All eight tools — the verbs are one-liners over `MarkoDoc`; the real design risk is the read
side (whether list_sections + list_bullets + search give an agent enough to address anything
without reading the raw file).

Carried from the original sketch: keep markers internal; preserve position-A markers and
list-join; return uuids so callers can chain insert→edit; surface the single-line-content and
LF assumptions in tool docs.

---

## 10. Relationship to Qatena (orientation only — not needed to build)

This is a **provisional bridge** for bullet-level markdown editing. The eventual owner of these
documents is intended to be Qatena (a SQLite note store with autoexport that renders files as
projections of stored state). The marked-source / clean-projection idea in §6.6 is the same
shape as that direction. Nothing in this handoff depends on Qatena except the copied `uuid7.py`;
the MCP server can be built and run standalone.

---

## 11. Emission shaping (Phase-1, integrated 2026-12-22)

User rulings (2026-12-22): markers stay inline — nonnegotiable, that is the addressing mechanism (marker *shape* is tunable if ever needed); the clean-projection alternative (§6.6) was rejected as conflicting with inline markers; blank-line breathing room and long-line wrapping are tuned; the glue-rule 1-token width overflow was ruled not worth fiddling with.

`src/uuid_md/shape.py` carries the pass; `MarkoDoc._emit` — collapse inline breaks → render → shape — is now the single write path for all four verbs, so every save lands shaped:

- **blank lines** at block boundaries (before headings; between differing block kinds; between adjacent paragraphs — adjacent paragraphs without a blank line would merge into one on re-parse); idempotent, never doubled; never between bullet lines (list continuity/nesting);
- **hard-wrap at 100 cols**: the line's indent is preserved on every continuation (list items continue at indent+2, the content column; paragraphs reflow flush — an indent would falsely imply nesting); markers are never split; a token that would start a line as markdown syntax (bare `-`/`+`/`*`, number-period, `#`, `>`) glues to the previous line — bounded 1-token width overflow rather than structure change; headings are never wrapped (single-line in markdown);
- **`collapse_inline_breaks`**: a wrapped source parses into `LineBreak` nodes between `RawText` fragments, which the renderer re-emits at column 0 (the ragged re-render the v2 rebuild exposed). Collapsing them before render keeps every emission a clean single-line-per-element render that `shape()` then shapes. Result: **re-emission is a fixed point** — `_emit(parse(shaped_file)) == shaped_file` — verified on the smoke tests and the 97-element v2 rebuild.

Probe evidence: `probes/_shape_probe.py` + the `_wrap_*` bisect trail. The flattening/raggedness investigated there were wrapper-side bugs (indent-eating via `split(" ")` empty pieces, line-start marker tokens, heading wrap, merge cascade) — marko's list parsing was never at fault.

---

## 12. uuid stability (ruled 2026-12-22 — project invariant)

User ruling, verbatim: "yes, in place is important. Whole project is moot if the ids keep shifting."

- **The invariant:** existing element uuids must never shift under in-place maintenance. The verb path (insert/append/edit/delete) provably doesn't: a single edit on AGENTS.md left all 41 markers untouched (symmetric difference zero, order preserved — the check that surfaced the issue, now superseded by the regression test).
- **Where reminting lives:** only in the rebuild/bootstrap scripts, which are wipe-and-rebuild by design — confined to PoC scratch (`rebuild_poc.py`, `rebuild_v2.py`) and the one-time `build_agents.py` bootstrap (deprecated for maintenance; kept as provenance).
- **Maintenance mode:** AGENTS.md (and any living doc) is maintained IN PLACE through the verbs — content changes are `md_edit`/`md_append` on existing uuids, never regeneration. The uuid-stability ruling was itself recorded that way (three in-place bullet edits, marker set verified stable).
- **Regression guard:** `tests/_uuid_stability_test.py` — edit/append/insert/delete each leave existing uuids intact; fail-closed asserts.

---

## 13. External review batch (2026-12-22)

An external consulting review (remote source review; `uuid_md_review_report.md`) produced findings; the user directed consideration, then prioritized **batched writes** over concurrent-writer concerns. Ruled in this session: the **transient x-ref tree verb** (refs are `x`-prefixed labels, request-local only — never written to the document; the uuid is the sole durable identity, per the inline-marker ruling).

### Adopted (built + tested)

- **Atomic writes** — `_save` = temp file in the same directory + fsync + permission preservation + `os.replace`; a failed/interrupted write never truncates the target (`tests/_atomic_write_test.py`: replace-failure and write-failure simulations, original intact, no litter).
- **Duplicate-marker rejection** — document-wide uniqueness check before mutation; per-uuid ambiguity check in `_find_with_ancestors` (every lookup path). Addressing requires uniqueness; copy-pasted markers now fail closed with the offenders named.
- **LF-only enforcement** — `_load` rejects any CR (CRLF or lone) with a diagnostic (HANDOFF 6.1 made fail-closed instead of documented-only).
- **Unsupported-block guard** — mutation refuses documents containing CodeBlock/FencedCode/Quote/ThematicBreak/HTMLBlock/LinkRefDef (HANDOFF 6.2); the whole-document re-emission can't touch constructs outside the supported subset. Read side is unaffected (reads on such documents still work).
- **Validation ranges** — heading levels ints 1..6; content single-line AND no marker-shaped `^[uuid]` text, enforced at the CORE layer (not just MCP).
- **`md_append_tree` / `MarkoDoc.append_tree`** — build a whole element tree in ONE parse/mutate/render/save cycle: `x`-prefixed transient refs, forward refs allowed, sibling order = array order, graft point = root or existing bullet, list-join preserved, returns ref→uuid map; all-or-nothing (9 failure modes verified byte-identical file). `tests/_tree_test.py`.

### Deferred / work items (register: conditional on sign-off)

- **General mixed-op batch verb** (edit/delete + append in one transaction) — the tree verb covers the construction workload; a mixed batch has no workload behind it yet.
- **Concurrency hash** (verify-on-disk before replace) — user deprioritized multi-writer concerns; cheap to add with the atomic-write machinery if ever wanted.
- **Path sandbox** (allowed-root restriction) — deployment hardening for a threat model the sole-user local setup doesn't have.
- **E2E workflow test** (list_sections → list_bullets(section) → get → edit through the MCP client) — the review's test priority #8; not yet written.
- **Goose harness schema caveat** — `md_append_tree`'s `nodes: list` of dicts is exactly the shape the Qatena TWO-PLACE lesson warns about: the goose harness drops object-valued fields inside array items UNLESS declared in the tool schema. Client-side (mcp SDK) transport is verified; harness-side behavior needs checking when exposed (may need an explicit per-field schema declaration).

### Review items considered and not adopted

- `md_get` derived heading ancestry (`section_path`) — agreed real gap (the docstring over-promises; headings are siblings, not AST parents), but it is a usability addition rather than an integrity fix; sequenced after this batch, shape agreed in discussion (derived section_path vs structural bullet_ancestors).

---

## 14. Packaging (2026-12-23)

An external packaging report (remote; `uuid_md_packaging_implementation_report.md`) proposed making the project pip-installable from GitHub so Goose launches by module name instead of a hardcoded checkout path. User adopted it, dropping the clean-venv verification step (install/test directly in the Anaconda env Goose uses).

- **Distribution**: `uuid-md` (pip) / `uuid_md` (import); `pyproject.toml` (setuptools, src layout, version 0.1.0 static, `requires-python >=3.11`, deps `marko>=2.2.6,<3` + `mcp>=2,<3`); console script `uuid-md-mcp`. Wheel verified: five package modules + entry points, no repo-only material (tests/poc/probes/references/mcp_server harness excluded).
- **Server moved into the package**: `mcp_server/server.py` → `src/uuid_md/mcp_server.py` (git mv; content preserved except: sys.path bootstrap removed, `main()` entry point added, docstring updated). Production launch: `python -m uuid_md.mcp_server`. The repo-local `mcp_server/server.py` is now a compatibility launcher (bootstrap lives ONLY there) so the checkout's `_tool_test.py` keeps working without an install; `_tool_test.py` gained a `UUID_MD_LAUNCH=module` mode.
- **Verified**: wheel build + content inspection; install into the Anaconda env (deps already satisfied; `pip check` warnings are pre-existing env conflicts unrelated to this package); import from site-packages; process-level stdio tests in BOTH modes (ping + read + mutation against a disposable file); core suite 7/7 green.
- **Deployment consequence**: after code changes, the installed copy must be refreshed (`pip install --upgrade .` locally, or `pip install --upgrade git+...` for the GitHub form) — Goose's `-m` launch uses site-packages, not the checkout. The user's Goose config swap (path → `-m uuid_md.mcp_server`) is their external step.
- **Refresh gotcha (found 2026-12-23)**: `pip install --upgrade git+...` does NOT refresh an equal-version install — with static versioning (0.1.0), pip considers the requirement satisfied and keeps the old code. Refresh with `pip install --force-reinstall --no-deps "git+...@<commit>"` (or bump the version). Candidate fix when a release process exists: dynamic/VCS-aware versioning — work item.
- **Deferred (work items)**: PyPI publication (needs license choice + release decision — explicitly not invented); tag/commit pinning for reproducible `git+` installs once a release point exists.
- **Scope guardrails honored**: no tool-surface/semantics changes, no core logic changes, no repo paths in package metadata.

---

## 15. convert/export tools (ruled 2026-12-23)

User direction: two more tools bracketing the format -- converting an arbitrary
markdown file INTO uuid_md format, and exporting FROM the format. Ruled design:

1. **`md_convert(source, target)`** -- extract the supported elements
   (headings/bullets/paragraphs, nesting preserved) from a plain markdown
   file and re-emit through one `append_tree` call (fresh markers, shaped
   emission, atomic). Source read-only.
   - Unsupported content: **reject**, naming all offenders (code blocks,
     quotes, thematic breaks, HTML, link-ref defs) -- never silently dropped;
     a lossy opt-in mode was considered and NOT chosen.
   - No overwrites: target must not exist.
   - Already-marked source: reject (it is already our format; reissuing would
     be a confusing remint).
   - LF-only + marker-uniqueness guards apply, as everywhere.
2. **`md_export(path, target)`** -- strip every `^[uuid]` marker (and trailing
   space) into clean plain markdown. **Strip-only, layout preserved** -- the
   source is already shaped; "other tools can prettify if they want." One-way
   projection: the marked file stays the source of truth (this does not
   collide with the inline-marker ruling -- that rejected markers-stripped as
   the EDITING surface, not as an OUTPUT). No overwrites; refuses non-LF and
   duplicate-marker sources.
3. **Names**: `md_convert` / `md_export`.
4. Implementation: core `convert_markdown` / `export_clean` in marko_doc.py
   (+ `_atomic_write` extracted from `_save`, shared); thin MCP wrappers;
   `tests/_convert_export_test.py` (happy paths, all refusal modes, round-trip
   parity). Cross-reference: Qatena's autoexport direction (section 10) is the
   same shape -- files as projections.

---

## 16. Section-aware placement (ruled 2026-12-23)

Trigger: a side session hit the known gap trying to add a rule as a top-level
bullet under a heading's section -- `md_append` with a heading uuid as parent
was rejected (headings were leaves). This closes the first external review's
P2 item ("no direct section-level parent for top-level bullet insertion"),
which had been noted in discussion but never recorded in section 13's
deferred list -- a recording gap, closed here.

**Ruling (user, verbatim):** "I agree on (a), and it should apply to both
`insert` and `append`." -- (a) = make the tool section-aware.

**Semantics:**
- `parent` = heading uuid -> placement over the section's DERIVED RANGE: the
  heading plus the sibling blocks up to (not including) the next top-level
  heading of same-or-higher level -- the same range logic `md_list_bullets`'
  section filter uses. The heading stays a leaf in the AST; this is placement
  over the linear document, not a change to marko's block model.
- `append` = end of the section: a bullet JOINS the section's trailing list;
  anything else is inserted after the section's last content block. Empty
  section: right after the heading.
- `insert` = beginning of the section: a bullet JOINS the section's leading
  list at position 0; anything else goes before the section's first content
  block.
- Deeper sub-headings do NOT terminate the parent section's range.
- Headings/paragraphs with a section parent: same end/start placement.

**Incidental tightening (surfaced, consistent with the parent model):**
headings/paragraphs under a BULLET parent now raise (previously the core
would have appended them into the ListItem's children -- structurally
invalid). The parent model is now explicit and uniform: root | bullet
(nesting, bullets only) | heading (section). Paragraphs remain leaves.

**Tests:** `tests/_section_test.py` -- trailing-list join, new-list-after-
paragraph, leading-list join, empty sections, heading/paragraph into a
section, sub-heading range behavior, tightened parent model, uuid stability,
shaped fixed point. NOTE: the test's content locators search MARKER-STRIPPED
text (`content_of`) -- searching raw text for short patterns like "a5" is
non-deterministic because a uuid's hex can contain the pattern (this bit the
first version of the test; the placement was always correct).

---

## 17. Sibling anchor (ruled 2026-12-23)

Trigger: the side session's report (REPORT_section_append_merge.md) -- section
append merges a pointer bullet into a trailing list when the caller wanted a
standalone block; no positional control beyond section end/start. The design
evolved in discussion into the user's "double anchor" proposal, then was
pinned down by ruling.

**The model (user's words, condensed):** "the parent is there to determine
nesting, the sibling is there to show where in the vertical spread of
elements. That said, it should either join in the referenced sibling's type if
it can or start a new 'block' directly after if it can't."

- **`sibling` parameter** on `md_insert` / `md_append` (uuid) and as a node
  field on `md_append_tree` (xref of an EARLIER node in the call, or an
  existing uuid). When set, it SUPERSEDES the insert/append position
  distinction: the new element goes DIRECTLY AFTER the sibling.
- **Join-or-new-block rule**: a bullet sibling + bullet element JOINS that
  list (next item after the sibling); otherwise a new STANDALONE block starts
  after the sibling's top-level block. (Terminology settled in discussion:
  paragraphs, lists, and headings are block-level siblings in a section's
  vertical spread; bullets are item-level siblings within a list.)
- **Scope refusal (ruled)**: the sibling must resolve within the parent's
  scope -- root = anywhere; section heading = inside the section range (the
  heading itself allowed -> section start); bullet = a strict descendant in
  the bullet's subtree. User ruling: "refuse, doing otherwise means we don't
  know what's going on in the document." Sibling = the parent bullet itself
  is refused; headings/paragraphs under a bullet parent stay refused.
- **Merge refusal (ruled)**: a standalone bullet placed adjacent (ignoring
  blank lines) to another same-marker list would RE-MERGE on re-parse -- a
  property of markdown itself, not of our serialization (adjacent same-marker
  lists are ONE list; a blank line only makes it loose). The tool refuses
  such a placement with a diagnostic naming the adjacency, writing nothing.
  The report's implementation caution is confirmed: standalone-ness survives
  only when a non-list block intervenes or the element joins a list.
- **Tree xref siblings**: an xref sibling must reference an EARLIER node in
  the call (forward xref siblings refused); uuid siblings resolve against the
  existing document. User: "we may be inserting new elements in a random
  place and we want the same finegrained control."
- **Implementation**: `_mutate` sibling branch + `_place_sibling` /
  `_check_sibling_scope` / `_check_merge_adjacency` / `_root_block_of` /
  `_list_containing_item` in marko_doc.py; `append_tree` pass-2 sibling
  resolution (`placed` set enforces ordering). MCP docstrings carry the
  semantics.
- **Tests:** `tests/_sibling_test.py` -- join (top-level + nested + bullet-
  parent scope), the report's validation case (pointer bullet standalone
  between intro paragraph and sub-heading list, round-trip verified), merge
  refusal, all scope refusals, position supersession, new-block-after-list
  (heading element), paragraph-after-paragraph distinctness, section-start
  via sibling=parent-heading, tree xref/uuid siblings, forward-xref refusal,
  stability + fixed point. Suite 10/10.
- **Known pre-existing edge (surfaced, NOT fixed -- needs a ruling):**
  `_place_bullet_root` with position "first" on a document whose FIRST block
  is a List but whose TRAILING block is not (e.g. [List, Para]) inserts the
  new List at index 0 -- adjacent to the existing List -> re-merge on
  re-parse. Pre-dates the sibling work; the sibling path is unaffected (it
  never creates root-first adjacency). Work item.