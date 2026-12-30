"""FR1 tests (user ruling 2026-12-29): md_move -- uuid-preserving relocate.
Bullet moves with subtree; heading moves with its derived section range;
cycle refusal; honest no-op; readback; batch participation."""
import io
import json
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


def fresh(name="m.md"):
    return os.path.join(tmp, name)


tmp = tempfile.mkdtemp(prefix="uuidmd_fr1_")


def clean(text):
    return re.sub(r"\^\[[0-9a-f-]{36}\]\s*", "", text)


def order_of(text, names):
    c = clean(text)
    return [names.index(n) for n in sorted(names, key=lambda n: c.index(n))]


# --- 1. bullet move with subtree, uuid preserved ---
p = fresh("subtree.md")
io.open(p, "w", newline="").close()
A = srv.md_append(p, "root", "bullet", "A")
B = srv.md_append(p, A, "bullet", "B")
C = srv.md_append(p, B, "bullet", "C")
res = json.loads(srv.md_move(p, B, "root"))
t = io.open(p, encoding="utf-8").read()
check("subtree move: uuid preserved", res["uuid"] == B and B in t)
lines = [l for l in clean(t).split("\n") if l.strip()]
check("subtree move: B now top-level", any(l == "- B" for l in lines), str(lines))
c_clean = clean(t)
check("subtree move: C still under B (C after B, nested)",
      c_clean.index("B") < c_clean.index("C") and any(l == "  - C" for l in lines),
      str(lines))
check("subtree move: readback new_parent=root", res["new_parent"] == "root")

# --- 2. same-parent reorder via sibling anchor ---
p = fresh("reorder.md")
io.open(p, "w", newline="").close()
X = srv.md_append(p, "root", "bullet", "X")
Y = srv.md_append(p, "root", "bullet", "Y")
Z = srv.md_append(p, "root", "bullet", "Z")
res = json.loads(srv.md_move(p, X, "root", sibling=Z))
t = io.open(p, encoding="utf-8").read()
c = clean(t)
check("reorder: order Y Z X", c.index("X") > c.index("Y") > 0 and c.index("Z") < c.index("X"), c)
check("reorder: uuids preserved", X in t and Y in t and Z in t)
check("reorder: not a no-op", res["noop"] is False)

# --- 3. honest no-op: already at the target position, nothing written ---
p = fresh("noop.md")
io.open(p, "w", newline="").close()
X = srv.md_append(p, "root", "bullet", "X")
Y = srv.md_append(p, "root", "bullet", "Y")
before = io.open(p, "rb").read()
res = json.loads(srv.md_move(p, Y, "root", sibling=X))
check("no-op: noop=true", res["noop"] is True, json.dumps(res))
check("no-op: file bytes unchanged", io.open(p, "rb").read() == before)

# --- 4. cycle refusals ---
p = fresh("cycle.md")
io.open(p, "w", newline="").close()
P = srv.md_append(p, "root", "bullet", "P")
K = srv.md_append(p, P, "bullet", "K")
res = srv.md_move(p, P, K)
check("cycle: move under own child refused",
      getattr(res, "is_error", False) and "cycle" in res.content[0].text,
      res.content[0].text if hasattr(res, "content") else repr(res))
res = srv.md_move(p, P, P)
check("cycle: move under itself refused",
      getattr(res, "is_error", False) and "cycle" in res.content[0].text,
      res.content[0].text if hasattr(res, "content") else repr(res))

# --- 5. heading move carries its section range ---
p = fresh("heading.md")
io.open(p, "w", newline="").close()
hA = srv.md_append(p, "root", "heading", "A", level=2)
bA1 = srv.md_append(p, "root", "bullet", "a1")
bA2 = srv.md_append(p, "root", "bullet", "a2")
hB = srv.md_append(p, "root", "heading", "B", level=2)
bB1 = srv.md_append(p, "root", "bullet", "b1")
# move section A to the end of section B
res = json.loads(srv.md_move(p, hA, hB))
t = io.open(p, encoding="utf-8").read()
c = clean(t)
check("heading move: range travels (a1, a2 after hA)",
      c.index("A") < c.index("a1") < c.index("a2"), c)
check("heading move: whole section A now inside B's section (after b1)",
      c.index("b1") < c.index("A"), c)
check("heading move: uuid preserved", hA in t)
check("heading move: readback", res["uuid"] == hA and res["noop"] is False)

# --- 6. heading under a bullet refused ---
p = fresh("hbullet.md")
io.open(p, "w", newline="").close()
hA = srv.md_append(p, "root", "heading", "A", level=2)
P = srv.md_append(p, "root", "bullet", "P")
res = srv.md_move(p, hA, P)
check("heading under bullet refused",
      getattr(res, "is_error", False) and "cannot nest under a bullet" in res.content[0].text,
      res.content[0].text if hasattr(res, "content") else repr(res))

# --- 7. bullet move into a section (heading to_parent) ---
p = fresh("tosec.md")
io.open(p, "w", newline="").close()
hS = srv.md_append(p, "root", "heading", "S", level=2)
P = srv.md_append(p, "root", "bullet", "P")
res = json.loads(srv.md_move(p, P, hS))
t = io.open(p, encoding="utf-8").read()
c = clean(t)
check("section move: P lands after heading S", c.index("S") < c.index("P"), c)
check("section move: uuid preserved", P in t)

# --- 8. move participates in a batch ---
p = fresh("batch.md")
io.open(p, "w", newline="").close()
X = srv.md_append(p, "root", "bullet", "X")
Y = srv.md_append(p, "root", "bullet", "Y")
Z = srv.md_append(p, "root", "bullet", "Z")
key = "01888888-0000-7000-8000-0000000000e1"
res = srv.md_move(p, X, "root", sibling=Z, batch_key=key, batch_index=0, batch_total=1)
res = json.loads(res)
t = io.open(p, encoding="utf-8").read()
c = clean(t)
check("batch move: applied, order Y Z X", c.index("Z") < c.index("X"), c)
check("batch move: noop=false", res["noop"] is False)

# --- 9. paragraph move refused ---
p = fresh("para.md")
io.open(p, "w", newline="").close()
par = srv.md_append(p, "root", "paragraph", "a paragraph")
res = srv.md_move(p, par, "root")
check("paragraph move refused",
      getattr(res, "is_error", False) and "paragraphs are leaves" in res.content[0].text,
      res.content[0].text if hasattr(res, "content") else repr(res))

# --- 10. nested bullet re-parent (depth correction -- the report's use case) ---
p = fresh("depth.md")
io.open(p, "w", newline="").close()
P = srv.md_append(p, "root", "bullet", "P")
K = srv.md_append(p, P, "bullet", "K")  # K nested where it belonged top-level
res = json.loads(srv.md_move(p, K, "root"))
t = io.open(p, encoding="utf-8").read()
c = clean(t)
lines = [l for l in c.split("\n") if l.strip()]
check("depth correction: K now top-level after P",
      c.index("P") < c.index("K") and any(l == "- K" for l in lines), str(lines))
check("depth correction: uuid preserved", K in t)

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all FR1 move checks passed")