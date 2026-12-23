r"""Build the project's own AGENTS.md through the uuid_md system.

DEPRECATED FOR MAINTENANCE (ruled 2026-12-22): this is a ONE-TIME bootstrap
builder. uuid stability is a project invariant -- re-running this script would
wipe the file and remint every uuid ("whole project is moot if the ids keep
shifting"). AGENTS.md is maintained IN PLACE through the MarkoDoc verbs
(insert/append/edit/delete); do not re-run this against a living AGENTS.md.
It is kept as provenance for how the file was first emitted.

One MarkoDoc verb per element -- the file is emitted in the shaped format
with freshly minted markers, so future sessions can address and edit its
bullets by uuid instead of hand-editing.

Usage: python poc\build_agents.py   (bootstrap only -- see DEPRECATED above)
"""
import io, os, re, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "src"))

from uuid_md import MarkoDoc, MARK_RE

AGENTS = os.path.abspath(os.path.join(_HERE, "..", "AGENTS.md"))
if os.path.exists(AGENTS):
    os.remove(AGENTS)

doc = MarkoDoc(AGENTS)

# ---------- header ----------
doc.append("root", "heading", "uuid_md", level=1)
doc.append("root", "paragraph",
    "Reliable bullet-level addressing + editing of linear markdown files -- so an AI agent "
    "can add, modify, and delete individual bullets without the fragile exact-text edits and "
    "over-scope deletions that hand-editing invites.")

# ---------- orientation ----------
doc.append("root", "heading", "Orientation", level=2)
doc.append("root", "paragraph",
    "This file is the project's orientation document. It is emitted through the uuid_md tool "
    "itself (one verb call per element), in the shaped format -- future edits should go "
    "through the MarkoDoc verbs by uuid rather than hand-editing. The full design record lives "
    "in HANDOFF.md.")
doc.append("root", "bullet",
    "**The problem it solves** -- hand-editing a long linear markdown file hits two recurring "
    "failure modes: exact-text fragility (find-and-replace requires byte-exact reproduction) "
    "and over-scope deletion (a delete reaches wider than presented). Every element here "
    "carries an inline ^[uuid] marker; the four verbs act on exactly one addressed element.")
doc.append("root", "bullet",
    "**The tool** -- src/uuid_md/marko_doc.py: MarkoDoc(path) with insert (first child), "
    "append (last child), edit (uuid kept; a bullet edit replaces only its own text, nested "
    "children survive), delete (a bullet delete removes its whole subtree; an emptied List is "
    "cleaned up). Parents: \"root\" or a bullet uuid; headings and paragraphs are leaves.")
doc.append("root", "bullet",
    "**Addressing** -- markers are internal to the addressing layer (position A: after the "
    "block syntax, e.g. \"- ^[uuid] text\"); callers pass and receive clean content. Markers "
    "stay inline -- ruled nonnegotiable 2026-12-22, that is how addressing works.")
doc.append("root", "bullet",
    "**Emission shaping** -- every save writes through MarkoDoc._emit: blank lines at block "
    "boundaries + hard-wrap at 100 cols + inline-break collapse; re-emission is a fixed point "
    "(re-emitting a shaped file returns it byte-identical). Rules and rationale: HANDOFF "
    "section 11; implementation: src/uuid_md/shape.py.")
doc.append("root", "bullet",
    "**Verification** -- tests/ smoke tests (insert/append, edit/delete, real-file edit/delete) "
    "plus poc/rebuild_v2.py (97-element rebuild: sequence parity, unique markers, fixed point, "
    "edit survival). All passing as of 2026-12-22.")
doc.append("root", "bullet",
    "**Dependencies** -- Python 3; pip install marko (v2.2.6 verified); local stdlib-only "
    "uuid7.py (swappable for any UUIDv7 source).")

# ---------- layout ----------
doc.append("root", "heading", "Layout", level=2)
doc.append("root", "bullet",
    "src/uuid_md/ -- the package: marko_doc.py (core tool), shape.py (emission shaping), "
    "uuid7.py (UUIDv7 source). Import with src/ on sys.path: from uuid_md import MarkoDoc.")
doc.append("root", "bullet",
    "tests/ -- smoke tests, runnable from the repo root (python tests\\_mkdoc_test.py and "
    "companions); each creates and cleans its own temp file.")
doc.append("root", "bullet",
    "poc/ -- rebuild proof-of-concepts: rebuild_poc.py (v1, compact emission) and "
    "rebuild_v2.py (shaped emission, the current verification vehicle); emitted outputs "
    "AGENTS_rebuilt.md and AGENTS_rebuilt_v2.md; build_agents.py (this file's builder).")
doc.append("root", "bullet",
    "references/ -- navigation reference scripts (heading_sections, bullets_in, tree render); "
    "the read side an MCP server would be built from.")
doc.append("root", "bullet",
    "mcp_server/ -- the MCP server skeleton (ping only, stdio, mcp 2.x); the proposed tool "
    "surface + rationale: HANDOFF section 9 (awaiting sign-off).")
doc.append("root", "bullet",
    "probes/ -- investigation scaffolding: marko behavior findings and the shaping bisect "
    "trail; evidence, not shipped code.")
doc.append("root", "bullet",
    "HANDOFF.md -- the self-contained design record: why marko, verified marko behaviors, "
    "design rulings, limitations, and the MCP shape sketch.")

# ---------- working agreements ----------
doc.append("root", "heading", "Working agreements", level=2)
doc.append("root", "paragraph",
    "General behavioral flow for agents working in this repo (adopted 2026-12-22; source "
    "record: the Qatena standing rules, with Qatena-specific items excluded).")
doc.append("root", "bullet",
    "**No self-initiated builds** -- never start a build/commit cycle without an explicit "
    "order; a correction or discussion turn is not a work order. When a correction implies a "
    "fix, surface the implied action and wait.")
doc.append("root", "bullet",
    "**Refinement is not a green light** -- while wording is open, every user statement "
    "refines it; only assent (\"agreed\", \"record it\", \"go ahead\") closes the loop and "
    "authorizes execution. When a statement could be read either way, surface and ask.")
doc.append("root", "bullet",
    "**Surface and stop** -- any wrinkle mid-execution (ambiguity, scope doubt, surface-first "
    "question) halts the run until the user responds; this always takes priority over "
    "run-to-completion.")
doc.append("root", "bullet",
    "**Run to completion** -- once handed a real job, execute autonomously; details get "
    "hammered out before work begins, not during.")
doc.append("root", "bullet",
    "**Surface real problems** -- agreement-first is not wanted; question unjustified problems "
    "you are not aware of.")
doc.append("root", "bullet",
    "**Refuse + inform + STOP, never work around** -- especially for observation goals: if "
    "the user is testing whether something works, the attempt itself is the deliverable; no "
    "substitute experiments. When corrected to do the literal thing, the literal thing is the "
    "deliverable.")
doc.append("root", "bullet",
    "**Face value / scope precision** -- take the user's words at their stated scope; no spun "
    "conjecture; look at actual code and data before theorizing about them.")
doc.append("root", "bullet",
    "**Commit means the full chain** -- git add, commit, push; commits after a build are "
    "always useful, do not ask. Checkpoint granularity bounds the damage of an un-stoppable "
    "run.")
doc.append("root", "bullet",
    "**Read-before-write** -- never open a file for write before the replacement content is "
    "fully constructed; a write-before-verify splice truncates the target even when the splice "
    "itself then raises.")
doc.append("root", "bullet",
    "**Raise, never default** -- unknown/unrouted tokens and verbs fail closed in tests; never "
    "fall through to a default branch.")
doc.append("root", "bullet",
    "**Deletion scope** -- a delete order's scope is exactly the presented chunk of text, "
    "never wider; if a delete's wording could reach beyond the presented chunk, surface the "
    "ambiguity and stop.")
doc.append("root", "bullet",
    "**Register discipline** -- speak in registers: ruled / in discussion / live shape / work "
    "items. Candidates are conditional on sign-off, never \"queued\" as fact.")
doc.append("root", "bullet",
    "**Hold the notes** -- while an idea is being worked out, keep it in the conversation; no "
    "incremental doc updates as rulings land mid-discussion. Commit the settled shape in one "
    "pass on explicit ask.")
doc.append("root", "bullet",
    "**Delegation** -- semantic breadth stays in the main session; mechanical bulk (5+ files, "
    "large outputs) goes to subagents.")
doc.append("root", "bullet",
    "**No installed base** -- sole user; no migration machinery, no backward-compatibility "
    "constraints; a missing table or row is fixed directly.")

# ---------- status ----------
doc.append("root", "heading", "Status (live shape, 2026-12-22)", level=2)
doc.append("root", "bullet",
    "**Built and proven** -- MarkoDoc four verbs + uuid addressing; emission shaping "
    "integrated (Phase-1, _emit fixed point); 97-element rebuild at parity (v1 compact, v2 "
    "shaped); all smoke tests passing.")
doc.append("root", "bullet",
    "**Ruled** -- markers inline (nonnegotiable); the clean-projection alternative rejected "
    "as conflicting with inline markers; the glue-rule 1-token width overflow not worth "
    "fiddling with; paragraphs reflow flush, list continuations at the content column.")
doc.append("root", "bullet",
    "**Known edges** -- LF-assumed position resolution; heading/bullet/paragraph element "
    "coverage only (no code blocks, blockquotes, tables); root/bullet parents only; "
    "single-line content contract; whole-file re-parse per call (O(n^2) at scale).")
doc.append("root", "bullet",
    "**MCP server surface (built 2026-12-22 under build discretion)** -- mcp_server/server.py "
    "(mcp 2.x, stdio): read side md_list_sections / md_list_bullets / md_get / md_search; "
    "mutating side md_insert / md_append / md_edit / md_delete; md_ping. Fail-closed "
    "everywhere; multi-line content rejected (position #4, resolved under discretion); "
    "mutators refuse missing files and leaf parents. Proposal + rationale: HANDOFF section 9.")
doc.append("root", "bullet",
    "**Work items (awaiting sign-off)** -- marker-shape tuning if readability still suffers "
    "after shaping; a batch/append-many verb if the PoC shows the need (HANDOFF 6.5).")

# ---------- verify ----------
text = io.open(AGENTS, encoding="utf-8", newline="").read()
markers = re.findall(r"\^\[([0-9a-f-]{36})\]", text)
lines = text.split("\n")
print(f"built: {AGENTS}")
print(f"  markers: {len(markers)} | unique: {len(set(markers))}")
print(f"  max line length: {max(len(ln) for ln in lines)}")
print(f"  blank lines: {sum(1 for ln in lines if not ln.strip())}")
fixed = doc._emit(__import__("marko").parse(text)) == text
print(f"  emission fixed-point: {fixed}")
print("\n--- head of file ---")
print("\n".join(lines[:14]))