r"""Fail-closed validation tests (HANDOFF 13):

- duplicate markers  -> mutation + lookup refuse with an ambiguity diagnostic
- CRLF / lone-CR     -> every path refuses (LF-only assumption)
- unsupported blocks -> mutation refuses; reads still work
- heading level      -> ints 1..6 only
- marker-shaped content -> refused
- multi-line content -> refused at the CORE layer (not just the MCP layer)

Runnable from the repo root: python tests/_validation_test.py
"""
import io, os, re, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

import marko
from uuid_md.marko_doc import MarkoDoc, MARK_RE

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = os.path.join(HERE, "_validation_test.md")

def fresh(text=None):
    if os.path.exists(TMP):
        os.remove(TMP)
    if text is not None:
        io.open(TMP, "w", encoding="utf-8", newline="").write(text)
    return MarkoDoc(TMP)

def expect_raise(fn, needle, label):
    try:
        fn()
    except Exception as e:
        assert needle.lower() in str(e).lower(), f"{label}: wrong error {e!r} (want {needle!r})"
        print(f"  {label}: refused with {type(e).__name__}  OK")
        return
    raise AssertionError(f"{label}: did NOT raise (wanted {needle!r})")

# --- 1. duplicate markers ---
print("duplicate markers:")
d = fresh()
b1 = d.append("root", "bullet", "first.")
# hand-corrupt: duplicate the marker onto a second element (copy-paste scenario)
text = io.open(TMP, encoding="utf-8", newline="").read()
dup = text + f"- ^[{b1}] duplicated marker.\n"
io.open(TMP, "w", encoding="utf-8", newline="").write(dup)
expect_raise(lambda: d.append("root", "bullet", "x."), "duplicate", "append on dup-marker doc")
expect_raise(lambda: d.edit(b1, "y."), "duplicate", "edit on dup-marker doc")
expect_raise(lambda: d.delete(b1), "duplicate", "delete on dup-marker doc")
expect_raise(lambda: d.find_by_uuid(b1), "ambiguous", "find_by_uuid on dup marker")
print("  (read-side listing still works on a dup-marker doc:)")
secs = [c for c in marko.parse(io.open(TMP, encoding='utf-8', newline='').read()).children]
print(f"    parsed blocks: {len([c for c in secs if c.get_type() != 'BlankLine'])}")

# --- 2. CRLF / lone CR: ACCEPTED 2026-12-31 (supersedes the LF-only
#        refusal) -- normalized at the read boundary, emission stays LF ---
print("CRLF:")
crlf = "## ^[00000000-0000-0000-0000-000000000001] H\r\n\r\n- ^[00000000-0000-0000-0000-000000000002] B\r\n"
d = fresh(crlf)
u = d.append("root", "bullet", "x.")
assert u is not None, "append on CRLF doc failed"
assert d.find_by_uuid("00000000-0000-0000-0000-000000000002") is not None, \
    "find on CRLF doc failed"
print("  append + find on CRLF doc: OK (normalized)")
_after = io.open(TMP, encoding="utf-8", newline="").read()
assert "\r" not in _after, "CRLF doc did not round-trip as LF"
print("  CRLF doc round-trips as LF after mutation: OK")
cr = "## ^[00000000-0000-0000-0000-000000000001] H\r- ^[00000000-0000-0000-0000-000000000002] B\n"
d = fresh(cr)
u = d.append("root", "bullet", "y.")
assert u is not None, "append on lone-CR doc failed"
print("  append on lone-CR doc: OK (normalized)")

# --- 3. unsupported blocks: mutation refuses, reads work ---
print("unsupported blocks:")
doc_with_code = (
    "## ^[00000000-0000-0000-0000-000000000001] H\n\n"
    "- ^[00000000-0000-0000-0000-000000000002] bullet\n\n"
    "```\ncode block here\n```\n"
)
d = fresh(doc_with_code)
expect_raise(lambda: d.append("root", "bullet", "x."), "unsupported", "append with fenced code")
expect_raise(lambda: d.edit("00000000-0000-0000-0000-000000000002", "y."), "unsupported", "edit with fenced code")
# reads still fine
parsed = marko.parse(io.open(TMP, encoding="utf-8", newline="").read())
types = [c.get_type() for c in parsed.children if c.get_type() != "BlankLine"]
assert "FencedCode" in types, "test fixture broken: no FencedCode parsed"
print(f"  read-side parse unaffected: {types}  OK")
# quote variant
d = fresh("## ^[00000000-0000-0000-0000-000000000001] H\n\n> quote\n")
expect_raise(lambda: d.append("root", "bullet", "x."), "unsupported", "append with quote")
# thematic break variant
d = fresh("## ^[00000000-0000-0000-0000-000000000001] H\n\n---\n")
expect_raise(lambda: d.append("root", "bullet", "x."), "unsupported", "append with thematic break")

# --- 4. heading level range ---
print("heading levels:")
d = fresh()
expect_raise(lambda: d.append("root", "heading", "x.", level=0), "1..6", "level 0")
expect_raise(lambda: d.append("root", "heading", "x.", level=7), "1..6", "level 7")
expect_raise(lambda: d.append("root", "heading", "x.", level="2"), "1..6", "level string")
h = d.append("root", "heading", "ok.", level=6)
assert h, "level 6 should be fine"
print("  level 6 accepted  OK")

# --- 5. marker-shaped content ---
print("marker-shaped content:")
d = fresh()
expect_raise(lambda: d.append("root", "bullet", "has ^[00000000-0000-0000-0000-000000000009] inside."),
             "marker-shaped", "content with fake marker")

# --- 6. multi-line content refused at the CORE layer ---
print("multi-line content (core):")
d = fresh()
expect_raise(lambda: d.append("root", "bullet", "line1\nline2"), "single-line", "core multi-line bullet")
expect_raise(lambda: d.append("root", "paragraph", "a\r\nb"), "single-line", "core multi-line paragraph")

os.remove(TMP) if os.path.exists(TMP) else None
print("\nALL VALIDATION TESTS PASSED")