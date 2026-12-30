"""FR3 tests (user ruling 2026-12-29): create-if-missing key on the five
mutating verbs. Absent = fail-loud; present + missing = create, then mutate
(rollback on failure); present + exists = proceed. Create-mode responses are
JSON with baked-in markers: created + SHA512 (post-write file digest)."""
import hashlib
import io
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import uuid_md.mcp_server as srv

failures = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))
    if not cond:
        failures.append(name)


def fresh(name="f.md"):
    return os.path.join(tmp, name)


tmp = tempfile.mkdtemp(prefix="uuidmd_fr3_")


def sha512_of(path):
    with open(path, "rb") as f:
        return hashlib.sha512(f.read()).hexdigest()


# --- 1. absent create: missing file still fails loud ---
p = fresh("absent.md")
res = srv.md_append(p, "root", "bullet", "no create")
check("absent create: missing file fails loud",
      getattr(res, "is_error", False) and "no such file" in res.content[0].text,
      res.content[0].text if hasattr(res, "content") else repr(res))

# --- 2. create=True + missing: mint, mutate, JSON markers ---
p = fresh("mint.md")
out = srv.md_append(p, "root", "bullet", "first element", create=True)
obj = json.loads(out)
check("create mode: created=true marker", obj.get("created") is True, out)
check("create mode: uuid marker present", isinstance(obj.get("uuid"), str) and len(obj["uuid"]) == 36)
check("create mode: SHA512 matches post-write file", obj.get("SHA512") == sha512_of(p), out)
check("create mode: file exists with the element",
      os.path.exists(p) and "first element" in io.open(p, encoding="utf-8").read())

# --- 3. create=True + existing: proceed, created=false ---
u = obj["uuid"]
out2 = srv.md_append(p, "root", "bullet", "second element", create=True)
obj2 = json.loads(out2)
check("create on existing: created=false", obj2.get("created") is False, out2)
check("create on existing: SHA512 fresh", obj2.get("SHA512") == sha512_of(p))

# --- 4. create absent: bare uuid (markers omitted) ---
out3 = srv.md_append(p, "root", "bullet", "third element")
check("create absent: bare uuid response", len(out3) == 36 and out3 != out, out3)

# --- 5. parent dir missing: fail loud, no hidden mkdir ---
p_missing_dir = os.path.join(tmp, "no_such_dir", "x.md")
res = srv.md_append(p_missing_dir, "root", "bullet", "x", create=True)
check("missing parent dir refused",
      getattr(res, "is_error", False) and "parent directory does not exist" in res.content[0].text,
      res.content[0].text if hasattr(res, "content") else repr(res))

# --- 6. create mode + non-root parent on a new file: refused ---
p = fresh("gate.md")
res = srv.md_append(p, "00000000-0000-7000-8000-000000000000", "bullet", "x", create=True)
check("create mode non-root parent on new file refused",
      getattr(res, "is_error", False) and "must be 'root'" in res.content[0].text,
      res.content[0].text if hasattr(res, "content") else repr(res))

# --- 7. rollback: mutation failure on a just-minted file removes it ---
p = fresh("rollback.md")
res = srv.md_edit(p, "00000000-0000-7000-8000-000000000000", "nope", create=True)
check("rollback: edit failure raises", getattr(res, "is_error", False))
check("rollback: just-minted file removed", not os.path.exists(p))

# --- 8. create + batch params: refused ---
p = fresh("batchgate.md")
io.open(p, "w", newline="").write("# x\n")
res = srv.md_append(p, "root", "bullet", "x", create=True,
                    batch_key="01888888-0000-7000-8000-000000000001",
                    batch_index=0, batch_total=1)
check("create + batch refused",
      getattr(res, "is_error", False) and "not combined" in res.content[0].text,
      res.content[0].text if hasattr(res, "content") else repr(res))

# --- 9. all five verbs: create mode on an existing file, markers correct ---
p = fresh("five.md")
io.open(p, "w", newline="").close()  # empty seed file
srv.md_append(p, "root", "heading", "H", level=2)
bu = srv.md_append(p, "root", "bullet", "B")
for label, call in [
    ("md_append", lambda: srv.md_append(p, "root", "bullet", "extra", create=True)),
    ("md_insert", lambda: srv.md_insert(p, "root", "bullet", "early", create=True)),
    ("md_edit", lambda: srv.md_edit(p, bu, "B edited", create=True)),
    ("md_delete", lambda: srv.md_delete(p, bu, create=True)),
]:
    out = call()
    obj = json.loads(out)
    key = "nodes" if label == "md_append_tree" else ("uuid" if "append" in label or "insert" in label else "content")
    check(f"{label}: created=false + payload + SHA512",
          obj.get("created") is False and key in obj and obj.get("SHA512") == sha512_of(p),
          out[:120])
# append_tree create mode
out = srv.md_append_tree(p, [{"ref": "xT", "element": "bullet", "content": "tree"}], create=True)
obj = json.loads(out)
check("md_append_tree: created=false + nodes + SHA512",
      obj.get("created") is False and "xT" in obj.get("nodes", {}) and obj.get("SHA512") == sha512_of(p),
      out[:120])
# append_tree on a MISSING file with create
p = fresh("tree_mint.md")
out = srv.md_append_tree(p, [{"ref": "xT", "element": "bullet", "content": "minted tree"}], create=True)
obj = json.loads(out)
check("md_append_tree create on missing: created=true + file minted",
      obj.get("created") is True and os.path.exists(p) and "minted tree" in io.open(p, encoding="utf-8").read(),
      out[:120])

# --- 10. minted state: empty file parses clean (second call proceeds) ---
p = fresh("second.md")
srv.md_append(p, "root", "bullet", "one", create=True)
out = srv.md_append(p, "root", "bullet", "two", create=True)
obj = json.loads(out)
check("minted file accepts a second create-mode call",
      obj.get("created") is False and "one" in io.open(p, encoding="utf-8").read()
      and "two" in io.open(p, encoding="utf-8").read())

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all FR3 create checks passed")