"""CRLF acceptance tests (2026-12-31 ruling: CRLF inputs are accepted, not
refused -- supersedes the 2026-12-28 LF-only enforcement).

Position resolution assumes LF coordinates; the read boundary now normalizes
(\\r\\n and lone \\r -> \\n, mirroring marko's _preprocess_text). Emission
stays LF: a mutated CRLF file round-trips as LF (the shaped fixed point is
LF). Reads on CRLF files work; mutations work; digests are of what's on
disk (unchanged contract)."""
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import marko

from uuid_md import mcp_server as srv
from uuid_md.marko_doc import MarkoDoc, convert_markdown, export_clean

failures = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))
    if not cond:
        failures.append(name)


tmp = tempfile.mkdtemp(prefix="uuidmd_crlf_")


def crlf(path, text):
    """Write text with CRLF terminators."""
    io.open(path, "w", encoding="utf-8", newline="").write(text.replace("\n", "\r\n"))


# --- 1. read-side tools work on a CRLF file ---
p = os.path.join(tmp, "crlf.md")
crlf(p, "# ^[01a2a0f6-b348-7e15-82d4-3cea61a8b087] Heading\r\n\r\n- ^[01a2a0f6-b34b-7bca-a6f9-1573ff1d9a3d] bullet one\r\n- ^[01a2a0f6-b353-7b18-9e23-a88c63fe2383] bullet two\r\n")
out = srv.md_list_sections(p)
check("read: md_list_sections on CRLF", "[1]" in out and "Heading" in out, out)
out = srv.md_list_bullets(p)
check("read: md_list_bullets on CRLF", "bullet one" in out and "bullet two" in out, out)
out = srv.md_get(p, "01a2a0f6-b34b-7bca-a6f9-1573ff1d9a3d")
check("read: md_get on CRLF", "type:" in out and "bullet one" in out, out)

# --- 2. mutation works on a CRLF file; emission is LF ---
p2 = os.path.join(tmp, "mutate.md")
crlf(p2, "# Heading\r\n\r\n- bullet one\r\n")
d = MarkoDoc(p2)
u = d.append("root", "bullet", "appended to a CRLF file")
after = io.open(p2, encoding="utf-8", newline="").read()
check("mutate: append on CRLF succeeds", u is not None, str(u))
check("mutate: emission is LF (no CR remains)", "\r" not in after, repr(after[:80]))
check("mutate: original content survived", "bullet one" in after, after)
doc = marko.parse(after)
check("mutate: re-parse structure intact",
      any(c.get_type() == "List" for c in doc.children), str(doc.children))

# --- 3. the full round-trip: CRLF in, LF out, fixed point holds ---
d2 = MarkoDoc(p2)
before = io.open(p2, encoding="utf-8", newline="").read()
d2._emit(d2._parse(before))
after2 = io.open(p2, encoding="utf-8", newline="").read()
check("round-trip: shaped fixed point on the LF result", before == after2)

# --- 4. lone-CR normalization (marko's order: \r\n then \r) ---
p3 = os.path.join(tmp, "lonecr.md")
io.open(p3, "w", encoding="utf-8", newline="").write("# H\r\r- b\r\n")
out = srv.md_list_bullets(p3)
check("lone CR: normalized and readable", "b" in out, out)

# --- 5. LF-only files are unaffected (normalization is idempotent) ---
p4 = os.path.join(tmp, "lf.md")
io.open(p4, "w", encoding="utf-8", newline="").write("# H\n\n- b\n")
d4 = MarkoDoc(p4)
u4 = d4.append("root", "bullet", "lf untouched")
t4 = io.open(p4, encoding="utf-8", newline="").read()
check("LF file: unchanged behavior", "\r" not in t4 and "lf untouched" in t4, t4)

# --- 6. export from a CRLF source works (target is LF) ---
p5 = os.path.join(tmp, "exp_src.md")
crlf(p5, "# H\r\n\r\n- ^[01a2a0f6-b348-7e15-82d4-3cea61a8b087] marked bullet\r\n")
tgt = os.path.join(tmp, "exp_out.md")
res = export_clean(p5, tgt)
check("export: CRLF source exports", res["markers_stripped"] == 1, str(res))
tout = io.open(tgt, encoding="utf-8", newline="").read()
check("export: target is LF and clean", "\r" not in tout and "^[" not in tout, tout)

# --- 7. convert from a CRLF source works (target is LF, shaped) ---
p6 = os.path.join(tmp, "conv_src.md")
crlf(p6, "# Plain heading\r\n\r\n- plain bullet\r\n")
tgt2 = os.path.join(tmp, "conv_out.md")
res2 = convert_markdown(p6, tgt2)
check("convert: CRLF source converts", res2.get("elements", 0) >= 2, str(res2))
tout2 = io.open(tgt2, encoding="utf-8", newline="").read()
check("convert: target is LF and marked", "\r" not in tout2 and "^[" in tout2, tout2)

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all CRLF checks passed")