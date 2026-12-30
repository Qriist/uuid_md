import io

SECTION = """
## 19. md_clone_skeleton (ruled 2026-12-29, follow-on to the FR batch)

The skeletal verb deferred after FR2: heading-skeleton clone.

- `md_clone_skeleton(source_path, dest_path, remint=False)`: the heading
  tree of a source file cloned into a NEW destination -- headings only
  (no bullets/paragraphs), document order, levels and text preserved.
- Destination MUST NOT exist: AUTO-FAIL (creates; never writes over --
  distinct from FR3's create-or-proceed key). Parent dir must exist (FR3
  discipline). Rollback of the just-minted destination on failure.
- UUID policy (user ruling: optional flag, both modes): default PRESERVES
  source heading uuids (fresh dest = no collision; FR2 policy uniform;
  migrations stay reference-valid); remint=True mints fresh uuids for
  every heading. Marker-less source headings mint in BOTH modes.
- Empty source is fine: empty file created, response is the empty-listing
  marker.
- Source guard posture: listing verbs' (no subset guard -- the skeleton
  reads heading spans only, never re-emits the source).
- Dual-file locking per the FR2 ruling; both locks before any read, held
  through the response build.
- Response: the md_list_sections format rendered against the NEW file --
  the format is now SHARED (marko_doc.list_sections), so the skeleton's
  output is literally the listing of the new file; its uuids are the new
  file's addressing handles (chainable immediately).
- Tests: tests/_skeleton_test.py (20 checks). Suite 21/21.
"""

p = "HANDOFF.md"
t = io.open(p, encoding="utf-8", newline="").read()
if not t.endswith("\n"):
    t += "\n"
t += SECTION.lstrip("\n")
t = t.replace("\r\n", "\n")
io.open(p, "w", encoding="utf-8", newline="").write(t)
print("appended; LF-only:", "\r" not in t)