r"""convert/export tests (HANDOFF 15, ruled 2026-12-23):

- md_convert: plain markdown -> uuid_md format (fresh markers, shaped);
  refusals: existing target, already-marked source, non-LF source,
  unsupported content (offenders named), no supported elements.
- md_export: strip markers -> clean markdown, layout preserved;
  refusals: existing target, non-LF source, duplicate markers.
- round-trip: convert then export reproduces the fixture's content.

Runnable from the repo root: python tests/_convert_export_test.py
"""
import io, os, re, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

import marko
from marko.block import BlockElement
from uuid_md.marko_doc import (MarkoDoc, MARK_RE, convert_markdown, export_clean)

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "_ce_fixture.md")
CONV = os.path.join(HERE, "_ce_converted.md")
EXP = os.path.join(HERE, "_ce_exported.md")

FIXTURE = """# Title heading

Intro paragraph for the fixture document.

## Section one

- **First** -- a top bullet with enough words to matter for the check.
  - nested child of the first bullet.
  - second nested child.
- **Second** -- another top bullet.

## Section two

Final paragraph of the fixture.
"""

MARK = re.compile(r"\^\[([0-9a-f-]{36})\]")

# startup cleanup: stale artifacts from a previous crashed run must not
# block a fresh one (the no-overwrite rule applies to the tool, not the test)
def cleanup():
    for p in (SRC, CONV, EXP, os.path.join(HERE, "_ce_x.md")):
        if os.path.exists(p):
            os.remove(p)

cleanup()
io.open(SRC, "w", encoding="utf-8", newline="").write(FIXTURE)

def read(p):
    return io.open(p, encoding="utf-8", newline="").read()

def elements_of(text):
    """(kind, level/depth, content) sequence, normalized."""
    out = []
    def content_of(el):
        s, e = el.source_span
        return re.sub(r"\s+", " ", MARK_RE.sub("", text[s:e], count=1)).strip()
    def walk_list(lst, depth):
        for it in lst.children:
            if not isinstance(it, BlockElement) or it.get_type() != "ListItem":
                continue
            para = next((c for c in it.children
                         if isinstance(c, BlockElement) and c.get_type() == "Paragraph"), None)
            out.append(("bullet", depth, content_of(para) if para else ""))
            for s in it.children:
                if isinstance(s, BlockElement) and s.get_type() == "List":
                    walk_list(s, depth + 1)
    doc = marko.parse(text)
    for ch in doc.children:
        if not isinstance(ch, BlockElement):
            continue
        t = ch.get_type()
        if t in ("Heading", "SetextHeading"):
            raw = text[ch.source_span[0]:ch.source_span[1]]
            raw = re.sub(r"^#+\s*", "", raw)
            out.append(("heading", ch.level, re.sub(r"\s+", " ", MARK_RE.sub("", raw, count=1)).strip()))
        elif t == "Paragraph":
            out.append(("paragraph", 0, content_of(ch)))
        elif t == "List":
            walk_list(ch, 0)
    return out

def expect_raise(fn, needle, label):
    try:
        fn()
    except Exception as e:
        assert needle.lower() in str(e).lower(), f"{label}: wrong error {e!r} (want {needle!r})"
        print(f"  {label}: refused ({type(e).__name__})  OK")
        return
    raise AssertionError(f"{label}: did NOT raise (wanted {needle!r})")

# --- 1. convert happy path ---
print("convert:")
summary = convert_markdown(SRC, CONV)
print(f"  summary: {summary}")
assert summary["elements"] == 9, f"expected 9 elements, got {summary['elements']}"
conv_text = read(CONV)
assert "\r" not in conv_text, "converted file is not LF"
markers = MARK.findall(conv_text)
assert len(markers) == 9 and len(set(markers)) == 9, "marker count/uniqueness broken"
# element parity vs the fixture (normalized)
assert elements_of(conv_text) == elements_of(FIXTURE), "element sequence parity broken"
# shaped: fixed point under re-emission
doc = MarkoDoc(CONV)
assert doc._emit(marko.parse(conv_text)) == conv_text, "converted file is not an emission fixed point"
print(f"  9/9 markers unique, sequence parity, fixed point  OK")

# --- 2. convert refusals ---
print("convert refusals:")
expect_raise(lambda: convert_markdown(SRC, CONV), "overwrite", "existing target")
expect_raise(lambda: convert_markdown(CONV, os.path.join(HERE, "_ce_x.md")),
             "already contains uuid markers", "already-marked source")
expect_raise(lambda: convert_markdown(os.path.join(HERE, "_ce_nope.md"),
                                      os.path.join(HERE, "_ce_x.md")),
             "no such file", "missing source")
# unsupported content: code block named
io.open(SRC, "w", encoding="utf-8", newline="").write(
    "# H\n\n- bullet.\n\n```\ncode = True\n```\n")
expect_raise(lambda: convert_markdown(SRC, os.path.join(HERE, "_ce_x.md")),
             "FencedCode", "unsupported code block (named)")
# quote variant
io.open(SRC, "w", encoding="utf-8", newline="").write("# H\n\n> quote\n")
expect_raise(lambda: convert_markdown(SRC, os.path.join(HERE, "_ce_x.md")),
             "Quote", "unsupported quote (named)")
# CRLF source: ACCEPTED 2026-12-31 (supersedes the LF-only refusal) --
# normalized at the read boundary; the converted target is LF
io.open(SRC, "w", encoding="utf-8", newline="").write("# H\r\n\r\n- b\r\n")
if os.path.exists(os.path.join(HERE, "_ce_x.md")):
    os.remove(os.path.join(HERE, "_ce_x.md"))
_summary = convert_markdown(SRC, os.path.join(HERE, "_ce_x.md"))
_crlf_out = io.open(os.path.join(HERE, "_ce_x.md"), encoding="utf-8", newline="").read()
assert "\r" not in _crlf_out, "CRLF convert target is not LF"
assert "^[" in _crlf_out, "CRLF convert target lacks markers"
print("  CRLF source converts (normalized, LF target)  OK")
os.remove(os.path.join(HERE, "_ce_x.md"))
# no supported elements
io.open(SRC, "w", encoding="utf-8", newline="").write("\n\n   \n")
expect_raise(lambda: convert_markdown(SRC, os.path.join(HERE, "_ce_x.md")),
             "no supported elements", "empty source")

# --- 3. export ---
print("export:")
io.open(SRC, "w", encoding="utf-8", newline="").write(FIXTURE)
if os.path.exists(CONV):
    os.remove(CONV)  # fresh target for the export section's conversion
summary = convert_markdown(SRC, CONV)
exp = export_clean(CONV, EXP)
print(f"  export summary: {exp}")
assert exp["markers_stripped"] == 9, f"expected 9 stripped, got {exp['markers_stripped']}"
exp_text = read(EXP)
assert not MARK_RE.search(exp_text), "markers survive in export"
assert "\r" not in exp_text, "export is not LF"
# strip-only: layout preserved -- same physical line count as the source shape
assert len(exp_text.split("\n")) == len(read(CONV).split("\n")), "export changed line layout"
# content intact (spot check: every fixture element's content appears, normalized)
for kind, lvl, content in elements_of(FIXTURE):
    probe = content[:40]
    assert re.sub(r"\s+", " ", probe) in re.sub(r"\s+", " ", exp_text) or \
           probe.split("--")[0].strip() in exp_text, f"content lost in export: {probe!r}"
print(f"  9 markers stripped, layout preserved, content intact  OK")

# --- 4. export refusals ---
print("export refusals:")
expect_raise(lambda: export_clean(CONV, EXP), "overwrite", "existing target")
# CRLF source: ACCEPTED 2026-12-31 (supersedes the LF-only refusal) --
# normalized at the read boundary; the exported target is LF
io.open(SRC, "w", encoding="utf-8", newline="").write("# H\r\n")
if os.path.exists(os.path.join(HERE, "_ce_x.md")):
    os.remove(os.path.join(HERE, "_ce_x.md"))
export_clean(SRC, os.path.join(HERE, "_ce_x.md"))
_crlf_exp = io.open(os.path.join(HERE, "_ce_x.md"), encoding="utf-8", newline="").read()
assert "\r" not in _crlf_exp, "CRLF export target is not LF"
print("  CRLF source exports (normalized, LF target)  OK")
os.remove(os.path.join(HERE, "_ce_x.md"))
io.open(SRC, "w", encoding="utf-8", newline="").write(
    read(CONV) + "- ^[" + MARK.findall(read(CONV))[0] + "] duplicate.\n")
expect_raise(lambda: export_clean(SRC, os.path.join(HERE, "_ce_x.md")),
             "duplicate", "duplicate markers")

# --- 5. round-trip: convert -> export reproduces fixture content ---
print("round-trip:")
io.open(SRC, "w", encoding="utf-8", newline="").write(FIXTURE)
for p in (CONV, EXP):
    if os.path.exists(p):
        os.remove(p)  # fresh targets
convert_markdown(SRC, CONV)
export_clean(CONV, EXP)
rt = elements_of(read(EXP))
assert rt == elements_of(FIXTURE), "round-trip element parity broken"
print(f"  fixture -> convert -> export: element parity {len(rt)}=={len(rt)}  OK")

cleanup()
print("\nALL CONVERT/EXPORT TESTS PASSED")