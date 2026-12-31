"""One-shot: append HANDOFF section 20 (the 2026-12-31 batch record)."""
import io

section = """
---

## 20. Edge fix + schema declaration + CRLF acceptance (2026-12-31, user-permissioned batch)

Three improvements from the post-0.15.0 review, executed on user permission
("you have permission to tackle 1,2,3"):

- **Root-first placement edge (HANDOFF 17 known edge, FIXED):** inserting a
  bullet at document root position "first" on a document whose FIRST content
  block is a List but whose TRAILING block is not (e.g. [List, Para]) used to
  insert the new List at index 0 -- adjacent to the existing List, which
  re-merges into one on re-parse (markdown treats adjacent same-marker lists
  as one list; a blank line only makes it loose -- verified: only a
  different-kind block between two lists separates them). Fix: the "first"
  intent is honored by JOINING the existing leading list AT ITS HEAD (the
  item becomes the document's first list item) -- the only placement that is
  both "first" and re-merge-free. Other shapes unchanged: empty doc gets a
  List at front; para-first doc gets the new List at index 0 (no adjacency
  issue). Implementation: _place_bullet_root's first branch. Tests:
  tests/_rootfirst_test.py (11 checks incl. the MCP-surface shape).
- **md_append_tree node schema DECLARED (HANDOFF 13 caveat, CLOSED):** the
  nodes array's items were an empty schema -- the shape that bit the Goose
  harness (object-valued fields inside array items dropped unless declared).
  The hardening block now declares each node's fields (ref/element/content
  required; level/parent/sibling/uuid optional; additionalProperties: false
  per item). Runtime validation in append_tree remains the semantic
  authority (x-ref ordering, cycles, scope); the schema is the structural
  declaration beside it, making the verb self-describing to any harness.
  Tests: tests/_schema_hardening_test.py (extended, wire-level included).
- **CRLF acceptance (SUPERSEDES the 2026-12-28 LF-only enforcement, user
  permission 2026-12-31):** CRLF inputs are now ACCEPTED, not refused. A
  _normalize_lf helper (\\r\\n -> \\n, then lone \\r -> \\n, mirroring marko's
  _preprocess_text order) runs at the read boundary: MarkoDoc._load,
  _read_lf, mcp_server._load_text. Position resolution's LF coordinates
  then map directly. Emission stays LF -- a mutated CRLF file round-trips
  as LF (the shaped fixed point is LF); the normalization is an input
  accommodation, not a silent content change. Export/convert from CRLF
  sources work (targets are LF). _file_sha512 unchanged (digests of what's
  on disk -- the FR3 contract). Tests: tests/_crlf_test.py (14 checks);
  tests/_validation_test.py + tests/_convert_export_test.py updated from
  refusal assertions to acceptance assertions.
- Suite 27/27 green. Version 0.16.0 (minor: three behavior changes).
"""

with io.open("HANDOFF.md", encoding="utf-8", newline="") as f:
    t = f.read()
with io.open("HANDOFF.md", "w", encoding="utf-8", newline="") as f:
    f.write(t.rstrip("\n") + "\n" + section)
print("HANDOFF section 20 appended")