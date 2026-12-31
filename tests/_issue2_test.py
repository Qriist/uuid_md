"""Issue-2 tests (UUID_MD_ISSUE_REPORT_20261228): md_get completeness.

The tool always returns the full clean content (no truncation path exists);
the belt-and-braces `content_length` field lets a client verify that
independently -- a display-side truncation shows up as a length/content
mismatch instead of masquerading as data loss."""
import io
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import uuid_md.mcp_server as srv
from uuid_md.marko_doc import MarkoDoc

failures = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))
    if not cond:
        failures.append(name)


tmp = tempfile.mkdtemp(prefix="uuidmd_i2t_")
p = os.path.join(tmp, "get.md")
io.open(p, "w", newline="").close()
d = MarkoDoc(p)

# --- 1. lengths above the original instance (3,797 chars) return FULL ---
for n, label in [(2_000, "2k"), (3_797, "original-instance-length"), (4_300, "4.3k")]:
    content = "word " * (n // 5)
    content = content.strip()
    u = d.append("root", "bullet", content)
    out = srv.md_get(p, u)
    m = re.search(r"^content_length: (\d+)$", out, re.M)
    c = re.search(r"^content: (.*)$", out, re.M)
    check(f"{label}: content_length field present and exact",
          m is not None and int(m.group(1)) == len(content),
          f"field={m.group(1) if m else None}, actual={len(content)}")
    check(f"{label}: content returned in full",
          c is not None and c.group(1) == content,
          f"returned {len(c.group(1)) if c else 0} of {len(content)}")

# --- 2. content_length counts CLEAN content (no marker, no block syntax) ---
h = d.append("root", "heading", "Short heading", level=2)
out = srv.md_get(p, h)
m = re.search(r"^content_length: (\d+)$", out, re.M)
check("heading content_length is clean-content length",
      m is not None and int(m.group(1)) == len("Short heading"),
      m.group(1) if m else "no field")

# --- 3. field placement: before the content line (survives head-truncation
#        displays alongside the ancestry tail) ---
u2 = d.append("root", "bullet", "placement probe")
out2 = srv.md_get(p, u2)
il = out2.index("content_length:")
ic = out2.index("content:")
# the ancestry tail is now the derived `section:` line (GitHub issue
# uuid_md#1: a top-level bullet under a heading reports its heading chain,
# not "(none -- top level)"); fall back to `ancestors:` for the bullet-chain
# case so the ordering intent holds either way.
ia = out2.index("section:") if "section:" in out2 else out2.index("ancestors:")
check("content_length precedes content, which precedes the ancestry tail",
      il < ic < ia)
check("top-level bullet under a heading reports its section chain",
      "section:" in out2 and "(none -- top level)" not in out2, out2)

# --- 4. simulated display truncation is DETECTABLE via the field ---
u3 = d.append("root", "bullet", "tail token " * 60)  # ~660 chars: genuinely cut
full = srv.md_get(p, u3)
truncated_display = full[:120] + "...[display truncated]..." + full[-60:]
m = re.search(r"^content_length: (\d+)$", truncated_display, re.M)
c = re.search(r"^content: (.*)$", truncated_display, re.M)
check("simulated display really cut the content",
      m is not None and c is not None and int(m.group(1)) != len(c.group(1)),
      f"length={m.group(1) if m else None}, visible={len(c.group(1)) if c else 0}")
detectable = (m is None or c is None or
              (c.group(1) is not None and int(m.group(1)) != len(c.group(1))))
check("truncated display is detectable (length/content mismatch)", detectable)

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all issue-2 checks passed")