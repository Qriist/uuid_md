"""md_clone_skeleton tests (user ruling 2026-12-29): heading-skeleton clone
into a NEW destination (auto-fail if it exists). Headings only; response =
md_list_sections format against the new file; uuid preserve-by-default /
remint flag; marker-less headings minted in both modes; empty source fine;
rollback on failure."""
import io
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import uuid_md.mcp_server as srv

failures = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))
    if not cond:
        failures.append(name)


tmp = tempfile.mkdtemp(prefix="uuidmd_skel_")


def fresh(name="s.md"):
    p = os.path.join(tmp, name)
    io.open(p, "w", newline="").close()
    return p


def dest(name="d.md"):
    """A destination path that does NOT exist yet (skeleton auto-fail)."""
    return os.path.join(tmp, name)


UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}")

# --- 1. basic skeleton: headings only, order/levels/text preserved ---
src = fresh("src.md")
dst = dest("dst.md")
h1 = srv.md_append(src, "root", "heading", "Root", level=1)
h2 = srv.md_append(src, "root", "heading", "Alpha", level=2)
srv.md_append(src, "root", "bullet", "bullet that must NOT appear")
srv.md_append(src, "root", "paragraph", "paragraph that must NOT appear")
h3 = srv.md_append(src, "root", "heading", "Alpha deep", level=3)
h2b = srv.md_append(src, "root", "heading", "Beta", level=2)

out = srv.md_clone_skeleton(src, dst)
dt = io.open(dst, encoding="utf-8").read()
check("skeleton: no bullet/paragraph content in dest",
      "must NOT appear" not in dt, dt)
check("skeleton: all four headings present in order",
      dt.index("Root") < dt.index("Alpha") < dt.index("Alpha deep") < dt.index("Beta"), dt)
check("skeleton: levels preserved",
      "[1]" in out and "  [2]" in out and "    [3]" in out, out)
# response == md_list_sections(new file), literally
listing = srv.md_list_sections(dst)
check("skeleton: response IS the md_list_sections format of the new file",
      out == listing, f"resp={out!r} listing={listing!r}")

# --- 2. default: uuids PRESERVED ---
check("preserve mode: dest uuids == source uuids",
      h1 in dt and h2 in dt and h3 in dt and h2b in dt, dt)

# --- 3. remint=True: fresh uuids ---
dst2 = dest("dst_remint.md")
out2 = srv.md_clone_skeleton(src, dst2, remint=True)
dt2 = io.open(dst2, encoding="utf-8").read()
src_uuids = {h1, h2, h3, h2b}
dest_uuids = set(UUID_RE.findall(dt2))
check("remint mode: no source uuid carried", not (dest_uuids & src_uuids), str(dest_uuids))
check("remint mode: all headings have fresh uuids", len(dest_uuids) == 4, str(dest_uuids))
check("remint mode: structure identical",
      [re.sub(r"\(extent: [^)]*\)", "(extent: X)",
              re.sub(r"^\s*\[\d\] [0-9a-f-]{36} ", "", l))
       for l in out2.split("\n")] ==
      [re.sub(r"\(extent: [^)]*\)", "(extent: X)",
              re.sub(r"^\s*\[\d\] [0-9a-f-]{36} ", "", l))
       for l in out.split("\n")],
      f"{out2!r} vs {out!r}")

# --- 4. marker-less headings minted in BOTH modes ---
src3 = fresh("src_nomark.md")
io.open(src3, "w", encoding="utf-8", newline="").write(
    "# Plain heading\n\n## Another plain\n\n- bullet\n")
dst3 = dest("dst_nomark.md")
out3 = srv.md_clone_skeleton(src3, dst3)
dt3 = io.open(dst3, encoding="utf-8").read()
u3 = set(UUID_RE.findall(dt3))
check("marker-less: minted in preserve mode", len(u3) == 2 and "(no marker)" not in out3,
      f"{u3} / {out3!r}")
dst4 = dest("dst_nomark2.md")
out4 = srv.md_clone_skeleton(src3, dst4, remint=True)
dt4 = io.open(dst4, encoding="utf-8").read()
check("marker-less: minted in remint mode too", len(set(UUID_RE.findall(dt4))) == 2)

# --- 5. existing destination: auto-fail ---
res = srv.md_clone_skeleton(src, dst)  # dst exists from test 1
check("existing dest: auto-fail",
      getattr(res, "is_error", False) and "destination exists" in res.content[0].text,
      res.content[0].text if hasattr(res, "content") else repr(res))

# --- 6. missing source: fail loud ---
res = srv.md_clone_skeleton(os.path.join(tmp, "nope.md"), dest("dst6.md"))
check("missing source: fail loud",
      getattr(res, "is_error", False) and "no such file" in res.content[0].text,
      res.content[0].text if hasattr(res, "content") else repr(res))

# --- 7. missing parent dir: fail loud ---
res = srv.md_clone_skeleton(src, os.path.join(tmp, "no_dir", "x.md"))
check("missing parent dir: fail loud",
      getattr(res, "is_error", False) and "parent directory" in res.content[0].text,
      res.content[0].text if hasattr(res, "content") else repr(res))

# --- 8. empty source: file created + empty-listing marker ---
src5 = fresh("src_empty.md")
io.open(src5, "w", newline="").close()
dst5 = dest("dst_empty.md")
out5 = srv.md_clone_skeleton(src5, dst5)
check("empty source: file created", os.path.exists(dst5))
check("empty source: empty-listing marker", out5 == "(no headings found)", out5)

# --- 9. unsupported blocks in source do NOT refuse (listing posture) ---
src6 = fresh("src_html.md")
io.open(src6, "w", encoding="utf-8", newline="").write(
    "# Heading with html\n\n<div>some html block</div>\n\n## Sub heading\n")
dst6 = dest("dst_html.md")
out6 = srv.md_clone_skeleton(src6, dst6)
check("unsupported source blocks: skeleton proceeds",
      "Heading with html" in out6 and "Sub heading" in out6, out6)

# --- 10. rollback: duplicate source markers -> append_tree refuses -> dest removed ---
src7 = fresh("src_dup.md")
dupe = "01888888-0000-7000-8000-0000000000ff"
io.open(src7, "w", encoding="utf-8", newline="").write(
    f"# ^[{dupe}] First\n\n## ^[{dupe}] Duplicate marker\n")
dst7 = dest("dst_dup.md")
res = srv.md_clone_skeleton(src7, dst7)
check("rollback: duplicate-marker source raises", getattr(res, "is_error", False))
check("rollback: just-minted dest removed", not os.path.exists(dst7))

# --- 11. new file's handles are chainable ---
listing_of_new = srv.md_list_bullets(dst)  # no bullets -> marker
uuid_line = [l for l in out.split("\n") if "Alpha" in l and "[2]" in l][0]
alpha_uuid = UUID_RE.search(uuid_line).group(0)
sec_out = srv.md_list_bullets(dst, section=alpha_uuid)  # empty section is fine
check("chainability: new uuid works as section filter", "section heading not found" not in str(sec_out), sec_out)
g = srv.md_get(dst, alpha_uuid)
check("chainability: md_get on a skeleton uuid", "Alpha" in g, g)

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all skeleton-clone checks passed")