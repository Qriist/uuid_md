"""GitHub-issue tests (uuid_md #1, #2, #3): md_get section ancestry,
md_ping tool surface, md_list_sections extent annotation.

#1 -- md_get reports the DERIVED heading chain (section ancestry), so a
      correctly-placed top-level bullet under a heading no longer fires the
      "(none -- top level)" false alarm; nested bullets keep their bullet
      ancestry; a genuinely heading-less element still reads honestly.
#2 -- md_ping carries the registered tool count + names, so a stale client
      can detect surface divergence (the 2026-12-30 skeleton-invisibility
      incident) from a single ping.
#3 -- md_list_sections annotates each heading with its derived-range extent
      (the next same-or-higher-level heading's uuid) and bullet count,
      matching md_list_bullets' section filter.
"""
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


tmp = tempfile.mkdtemp(prefix="uuidmd_gh_")


def fresh(name="t.md"):
    p = os.path.join(tmp, name)
    io.open(p, "w", newline="").close()
    return p


UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}")

# ---------------------------------------------------------------- #1 md_get
p = fresh("get.md")
d = MarkoDoc(p)
h1 = d.append("root", "heading", "Qatena", level=1)
h2 = d.append("root", "heading", "Standing rules", level=2)
h3 = d.append("root", "heading", "Process rules", level=3)
b = d.append(h3, "bullet", "a top-level bullet under a heading")

out = srv.md_get(p, b)
check("#1: top-level bullet under headings reports its section chain",
      "section:" in out and "(none -- top level)" not in out, out)
check("#1: section chain lists all three headings, shallowest first",
      out.index("Qatena") < out.index("Standing rules") < out.index("Process rules"), out)
check("#1: section chain carries each heading's uuid",
      all(u in out for u in (h1, h2, h3)), out)

# nested bullet keeps its bullet ancestry AND gains the section chain
b2 = d.append(b, "bullet", "a nested child")
out2 = srv.md_get(p, b2)
check("#1: nested bullet reports both section chain and bullet ancestry",
      "section:" in out2 and "ancestors:" in out2, out2)
check("#1: nested bullet's ancestry names its parent bullet",
      b in out2, out2)

# depth-2 nesting
b3 = d.append(b2, "bullet", "deeper")
out3 = srv.md_get(p, b3)
check("#1: depth-2 bullet reports section + both bullet ancestors",
      "section:" in out3 and out3.count("  [") >= 3, out3)

# a heading element reports its own heading ancestry (not itself)
outh = srv.md_get(p, h3)
check("#1: H3 heading reports the headings above it, not itself",
      "Qatena" in outh and "Standing rules" in outh and "Process rules" not in outh.split("section:")[1],
      outh)
out1 = srv.md_get(p, h1)
check("#1: top-level H1 reports no section ancestry (honest)",
      "(none -- top level" in out1, out1)

# a genuinely heading-less element still reads honestly
p2 = fresh("nohead.md")
d2 = MarkoDoc(p2)
bno = d2.append("root", "bullet", "outside any heading")
outno = srv.md_get(p2, bno)
check("#1: bullet outside any heading reads honestly (no false chain)",
      "(none -- top level" in outno, outno)

# ---------------------------------------------------------------- #2 md_ping
ping = srv.md_ping()
check("#2: ping carries the tool count",
      re.search(r"\d+ tools:", ping) is not None, ping)
names = sorted(srv.server._tool_manager._tools)
check("#2: ping names every registered tool",
      all(n in ping for n in names), ping)
check("#2: ping still carries the version",
      re.search(r"\d+\.\d+\.\d+", ping) is not None, ping)
check("#2: ping count matches the registered surface",
      f"{len(names)} tools:" in ping, ping)

# ---------------------------------------------------------------- #3 extent
p3 = fresh("ext.md")
d3 = MarkoDoc(p3)
e1 = d3.append("root", "heading", "Root", level=1)
e2 = d3.append("root", "heading", "Alpha", level=2)
d3.append(e2, "bullet", "first")
d3.append(e2, "bullet", "second")
e3 = d3.append("root", "heading", "Alpha deep", level=3)
d3.append(e3, "bullet", "deep one")
e2b = d3.append("root", "heading", "Beta", level=2)

listing = srv.md_list_sections(p3)
check("#3: every heading line carries an extent annotation",
      listing.count("extent:") == 4, listing)
check("#3: Alpha's extent is the next same-or-higher heading (Beta)",
      f"extent: {e2b}" in listing, listing)
check("#3: the last heading's extent is end-of-document",
      "(end of document)" in listing, listing)
check("#3: Alpha deep's extent is also Beta (deeper headings don't terminate)",
      re.search(r"Alpha deep \(extent: " + re.escape(e2b), listing) is not None, listing)

# bullet counts match md_list_bullets' section filter
alpha_bullets = srv.md_list_bullets(p3, section=e2)
alpha_count = len([l for l in alpha_bullets.split("\n") if l.strip() and not l.startswith("(")])
check("#3: Alpha's bullet count matches the section filter",
      f"extent: {e2b}, {alpha_count} bullets" in listing,
      f"listing={listing!r} filter-count={alpha_count}")

# empty-section extent
check("#3: empty Beta section reports 0 bullets",
      re.search(r"Beta \(extent: \(end of document\), 0 bullets\)", listing) is not None,
      listing)

# the skeleton response shares the format (shared renderer)
dst = os.path.join(tmp, "skel.md")
skel_out = srv.md_clone_skeleton(p3, dst)
check("#3: skeleton response carries the same extent annotation",
      skel_out.count("extent:") == 4, skel_out)

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all github-issue checks passed")