import io

SECTION = """
## 18. FR batch + bug-1 fix (ruled 2026-12-29)

Issue report 2026-12-29 (two issues + three feature requests). Outcomes:

- **Bug-1 fix (shipped 0.9.1):** position-resolution drift inside batch
  transactions -- fragment-built nodes carry fragment-local source_spans;
  marker positions falling inside such spans misresolved (bogus scope
  refusals, or SILENT misplacement when no scope check runs). Fixes:
  apply_ops re-syncs the (text, tree) pair between ops (re-emit + re-parse);
  append_tree pre-resolves all uuid-addressed parents/siblings against the
  base tree before placement. Reproduced verbatim + the worse silent
  variant; probes/_bug1_*.py.
- **FR1 md_move (0.10.0):** uuid-preserving relocate. Bullet moves with
  its subtree; heading moves with its DERIVED SECTION RANGE (a heading
  moved alone would silently re-parent its content); destination = root /
  bullet / heading-section with the insert/append anchor rules (incl. the
  list-split amendment); cycle refusal; honest no-op; readback
  {uuid, new_parent, index, noop}; batch participation. No create key
  (the element must exist).
- **FR2 md_clone (0.10.0):** byte-faithful element copy -- content bytes
  read from the SOURCE file's spans, never through caller reconstruction
  (the transcription-drift class the report documented). Bullet clones
  with subtree; heading clones its section range (NO heading-only mode --
  a skeletal verb is planned after this batch, user ruling). UUID policy:
  preserve when no destination collision, re-mint on collision (same-file
  always re-mints). Digests: SHA512 over the joined clean content, source
  side and destination read-back (user ruling: SHA512, not SHA256).
  Lock discipline (ruling): BOTH files' locks acquired BEFORE any read
  (deterministic sorted order -- deadlock-proof), held until AFTER all
  hashing (_dual_file_lock). append_tree gained an optional node `uuid`
  preserve-field (validated: shape, no in-call duplicate, no base-text
  collision).
- **FR3 create key (0.10.0):** create-if-missing on all five mutating
  verbs. Absent = fail-loud (unchanged); present + missing = mint an empty
  file (parent dir must exist -- no hidden mkdir) then mutate, with
  rollback of the just-minted file on failure; present + exists = proceed.
  Create-mode responses are JSON with baked-in markers (user ruling: JSON
  keys, not mixed payload): created + SHA512 (post-write file digest);
  markers omitted when create absent. NOT combined with batch params.
- Tests: tests/_bug1_drift_test.py (9), _fr1_move_test.py (23),
  _fr2_clone_test.py (23), _fr3_create_test.py (20). Suite 20/20.
"""

p = "HANDOFF.md"
t = io.open(p, encoding="utf-8", newline="").read()
if not t.endswith("\n"):
    t += "\n"
t += SECTION.lstrip("\n")
t = t.replace("\r\n", "\n")
io.open(p, "w", encoding="utf-8", newline="").write(t)
print("appended; LF-only:", "\r" not in t)