"""FR2 tests (user ruling 2026-12-29): md_clone -- byte-faithful element
copy. Subtree/range cloning, uuid policy (preserve cross-file, re-mint on
collision), SHA512 digest verification, create/rollback, dual-lock sanity
(same-file clone must not deadlock)."""
import hashlib
import io
import json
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


def fresh(name="c.md"):
    p = os.path.join(tmp, name)
    io.open(p, "w", newline="").close()
    return p


tmp = tempfile.mkdtemp(prefix="uuidmd_fr2_")


def clean(text):
    return re.sub(r"\^\[[0-9a-f-]{36}\]\s*", "", text)


# --- 1. bullet clone cross-file: subtree + uuid preserved + digests equal ---
src = fresh("src.md")
dst = fresh("dst.md")
P = srv.md_append(src, "root", "bullet", "parent item")
K = srv.md_append(src, P, "bullet", "kid item")
G = srv.md_append(src, K, "bullet", "grandkid item")
out = srv.md_clone(src, P, dst)
res = json.loads(out)
check("clone: cloned uuids returned", len(res["cloned"]) == 3, out)
check("clone: uuids PRESERVED cross-file",
      res["cloned"] == [P, K, G], out)
dt = io.open(dst, encoding="utf-8").read()
check("clone: subtree structure in dest",
      "parent item" in dt and "kid item" in dt and "grandkid item" in dt)
lines = [l for l in clean(dt).split("\n") if l.strip()]
check("clone: nesting depth preserved",
      any(l == "  - kid item" for l in lines) and any(l == "    - grandkid item" for l in lines),
      str(lines))
check("clone: SHA512 digests equal", res["source_sha512"] == res["dest_sha512"], out)
check("clone: content_length matches source content",
      res["content_length"] == len("parent item\nkid item\ngrandkid item"), out)

# --- 2. same-file clone: uuids RE-MINTED (collision), content identical ---
out = srv.md_clone(src, P, src)
res = json.loads(out)
check("same-file clone: uuids re-minted",
      all(u not in (P, K, G) for u in res["cloned"]), out)
st = io.open(src, encoding="utf-8").read()
check("same-file clone: content duplicated", st.count("parent item") == 2, out)
check("same-file clone: digests equal", res["source_sha512"] == res["dest_sha512"])

# --- 3. heading clone: derived section range travels ---
src = fresh("src_h.md")
dst = fresh("dst_h.md")
h = srv.md_append(src, "root", "heading", "Sec", level=2)
b1 = srv.md_append(src, "root", "bullet", "sec bullet one")
b2 = srv.md_append(src, "root", "bullet", "sec bullet two")
other = srv.md_append(src, "root", "heading", "Other", level=2)
out = srv.md_clone(src, h, dst)
res = json.loads(out)
dt = io.open(dst, encoding="utf-8").read()
c = clean(dt)
check("heading clone: range cloned (heading + both bullets)",
      "Sec" in c and "sec bullet one" in c and "sec bullet two" in c, out)
check("heading clone: range stops before next same-level heading",
      "Other" not in c, out)
check("heading clone: uuids preserved", res["cloned"][0] == h, out)
check("heading clone: digests equal", res["source_sha512"] == res["dest_sha512"])

# --- 4. dest_parent = bullet (nested clone) ---
src = fresh("src_n.md")
dst = fresh("dst_n.md")
P = srv.md_append(src, "root", "bullet", "clone-me")
host = srv.md_append(dst, "root", "bullet", "host bullet")
out = srv.md_clone(src, P, dst, dest_parent=host)
res = json.loads(out)
dt = io.open(dst, encoding="utf-8").read()
lines = [l for l in clean(dt).split("\n") if l.strip()]
check("nested clone: lands under host", any(l == "  - clone-me" for l in lines), str(lines))
check("nested clone: uuid preserved", res["cloned"] == [P], out)

# --- 5. dest_sibling anchor ---
src = fresh("src_s.md")
dst = fresh("dst_s.md")
P = srv.md_append(src, "root", "bullet", "anchored clone")
A = srv.md_append(dst, "root", "bullet", "A")
B = srv.md_append(dst, "root", "bullet", "B")
out = srv.md_clone(src, P, dst, dest_sibling=A)
dt = io.open(dst, encoding="utf-8").read()
c = clean(dt)
check("sibling clone: lands directly after A",
      c.index("A") < c.index("anchored clone") < c.index("B"), c)

# --- 6. create=True mints a missing destination ---
src = fresh("src_c.md")
P = srv.md_append(src, "root", "bullet", "mint target")
dst = os.path.join(tmp, "minted_dest.md")
out = srv.md_clone(src, P, dst, create=True)
res = json.loads(out)
check("create clone: dest minted + content", os.path.exists(dst) and "mint target" in io.open(dst, encoding="utf-8").read())
check("create clone: digests equal", res["source_sha512"] == res["dest_sha512"])

# --- 7. missing dest without create: fail loud ---
try:
    srv.md_clone(src, P, os.path.join(tmp, "nope.md"))
    check("missing dest without create refused", False, "no raise")
except Exception as e:
    check("missing dest without create refused", "no such file" in str(e), str(e))

# --- 8. rollback: failed clone removes a just-minted dest ---
src = fresh("src_r.md")
P = srv.md_append(src, "root", "bullet", "rb")
dst = os.path.join(tmp, "rollback_dest.md")
try:
    # dest_parent = nonexistent uuid -> append_tree fails -> rollback
    srv.md_clone(src, P, dst, create=True,
                 dest_parent="00000000-0000-7000-8000-000000000000")
    check("rollback: failure raises", False, "no raise")
except Exception:
    check("rollback: failure raises", True)
    check("rollback: just-minted dest removed", not os.path.exists(dst))

# --- 9. same-file clone does not deadlock (dual-lock dedupe) ---
src = fresh("src_d.md")
P = srv.md_append(src, "root", "bullet", "deadlock probe")
try:
    out = srv.md_clone(src, P, src)
    check("same-file clone: no deadlock, completes", "cloned" in out)
except Exception as e:
    check("same-file clone: no deadlock, completes", False, str(e))

# --- 10. paragraph clone refused ---
src = fresh("src_p.md")
dst = fresh("dst_p.md")
par = srv.md_append(src, "root", "paragraph", "a paragraph")
try:
    srv.md_clone(src, par, dst)
    check("paragraph clone refused", False, "no raise")
except Exception as e:
    check("paragraph clone refused", "cannot clone element type" in str(e), str(e))

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all FR2 clone checks passed")