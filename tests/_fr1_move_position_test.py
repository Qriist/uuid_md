"""md_move position/no-op fixes (2026-12-30 report): issue 1 (noop never
fired for section destinations) and issue 2 (position='first' inert for
bullets). The report's exact repros + the completed matrix variants."""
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


tmp = tempfile.mkdtemp(prefix="uuidmd_mv2_")


def fresh(name="m.md"):
    p = os.path.join(tmp, name)
    io.open(p, "w", newline="").close()
    return p


def clean(text):
    return re.sub(r"\^\[[0-9a-f-]{36}\]\s*", "", text)


def items_in(lines, indent):
    return [l.strip()[2:] for l in lines if l.startswith(indent + "- ")]


# --- 1. report issue 1 repro: single bullet in a section, move to same
#       section at last -> noop true, bytes unchanged ---
p = fresh("noop_sec.md")
h = srv.md_append(p, "root", "heading", "Sec", level=2)
B = srv.md_append(p, "root", "bullet", "only bullet")
before = io.open(p, "rb").read()
res = json.loads(srv.md_move(p, B, h, position="last"))
check("issue-1 repro: section no-op detected", res["noop"] is True, json.dumps(res))
check("issue-1 repro: bytes unchanged", io.open(p, "rb").read() == before)

# --- 2. section no-op matrix: non-trailing / non-last -> NOT a no-op ---
p = fresh("noop_matrix.md")
h = srv.md_append(p, "root", "heading", "Sec", level=2)
B1 = srv.md_append(p, "root", "bullet", "B1")
B2 = srv.md_append(p, "root", "bullet", "B2")
res = json.loads(srv.md_move(p, B2, h, position="last"))  # already trailing last
check("matrix: trailing-last bullet IS a no-op", res["noop"] is True, json.dumps(res))
res = json.loads(srv.md_move(p, B1, h, position="last"))  # first item -> moves to end
check("matrix: first item at last is NOT a no-op", res["noop"] is False, json.dumps(res))
c = clean(io.open(p, encoding="utf-8").read())
check("matrix: order now B2 B1", c.index("B2") < c.index("B1"), c)

# --- 3. report issue 2 repro: cross-section move with position='first' ---
p = fresh("first_pos.md")
hMS = srv.md_append(p, "root", "heading", "MS", level=2)
m3 = srv.md_append(p, "root", "bullet", "m3")
hT = srv.md_append(p, "root", "heading", "T", level=2)
t = srv.md_append(p, "root", "bullet", "t-item")
res = json.loads(srv.md_move(p, t, hMS, position="first"))
c = clean(io.open(p, encoding="utf-8").read())
check("issue-2 repro: t-item BEFORE m3 in MS", c.index("t-item") < c.index("m3"), c)
check("issue-2 repro: index reflects requested position", res["index"] == 0,
      json.dumps(res))
check("issue-2 repro: noop false (a real move)", res["noop"] is False)

# --- 4. section first with an existing leading list ---
p = fresh("first_list.md")
hS = srv.md_append(p, "root", "heading", "S", level=2)
A = srv.md_append(p, "root", "bullet", "A")
Bb = srv.md_append(p, "root", "bullet", "B")
hOther = srv.md_append(p, "root", "heading", "Other", level=2)
D = srv.md_append(p, "root", "bullet", "D")
res = json.loads(srv.md_move(p, D, hS, position="first"))
lines = [l for l in clean(io.open(p, encoding="utf-8").read()).split("\n") if l.strip()]
check("section first: D joins the leading list at 0",
      lines.index("- D") < lines.index("- A"), str(lines))
check("section first: A B still after D", lines.index("- D") < lines.index("- A") < lines.index("- B"), str(lines))

# --- 5. root + first: mirrors _place_bullet_root -- join the trailing list
#        at 0 when the trailing block is a List; else a new list at index 0 ---
p = fresh("root_first.md")
hZ = srv.md_append(p, "root", "heading", "Zsec", level=2)
Z = srv.md_append(p, "root", "bullet", "Z")  # joins Zsec's section list? no --
# (Z appended with parent=root AFTER the heading: new list after the heading)
X = srv.md_append(p, "root", "bullet", "X")
Y = srv.md_append(p, "root", "bullet", "Y")
# current top-level: [Heading Zsec, List[Z, X, Y]] -- trailing block IS a
# List; move Z to root first -> joins the trailing list at 0 (already there)
res = json.loads(srv.md_move(p, Z, "root", position="first"))
check("root first (trailing List): Z already at 0 -> no-op", res["noop"] is True,
      json.dumps(res))
# now a non-trailing standalone case: build [List[C], Heading H, List[A,B]]
p = fresh("root_first2.md")
C = srv.md_append(p, "root", "bullet", "C")
hH = srv.md_append(p, "root", "heading", "H", level=2)
A = srv.md_append(p, "root", "bullet", "A")
B = srv.md_append(p, "root", "bullet", "B")
res = json.loads(srv.md_move(p, C, "root", position="first"))
lines = [l for l in clean(io.open(p, encoding="utf-8").read()).split("\n") if l.strip()]
# trailing block is List[A,B] -> C joins it at 0; C's old list dropped
check("root first (trailing List, detached): C joins at 0",
      "- C" in lines and lines.index("- C") < lines.index("- A"), str(lines))
# and the non-List-trailing branch: [Heading-only tail] -> new list at index 0
p = fresh("root_first3.md")
hA = srv.md_append(p, "root", "heading", "A", level=2)
hB = srv.md_append(p, "root", "heading", "B", level=2)
hC = srv.md_append(p, "root", "heading", "C", level=2)
res = json.loads(srv.md_move(p, hC, "root", position="first"))
lines = [l for l in clean(io.open(p, encoding="utf-8").read()).split("\n") if l.strip()]
check("heading root+first: C block moved to top", lines[0] == "## C", str(lines))

# --- 6. ListItem destination + first ---
p = fresh("item_first.md")
P = srv.md_append(p, "root", "bullet", "P")
K1 = srv.md_append(p, P, "bullet", "K1")
K2 = srv.md_append(p, P, "bullet", "K2")
res = json.loads(srv.md_move(p, K2, P, position="first"))
lines = [l for l in clean(io.open(p, encoding="utf-8").read()).split("\n") if l.strip()]
check("item dest first: K2 before K1 under P",
      lines.index("  - K2") < lines.index("  - K1"), str(lines))

# --- 7. sibling-anchored section no-op ---
p = fresh("sib_noop.md")
h = srv.md_append(p, "root", "heading", "Sec", level=2)
A = srv.md_append(p, "root", "bullet", "A")
B = srv.md_append(p, "root", "bullet", "B")
before = io.open(p, "rb").read()
res = json.loads(srv.md_move(p, B, h, sibling=A))  # B already directly after A
check("sibling section no-op detected", res["noop"] is True, json.dumps(res))
check("sibling section no-op: bytes unchanged", io.open(p, "rb").read() == before)

# --- 8. heading root+first no-op ---
p = fresh("h_first.md")
h1 = srv.md_append(p, "root", "heading", "First", level=1)
h2 = srv.md_append(p, "root", "heading", "Second", level=1)
res = json.loads(srv.md_move(p, h1, "root", position="first"))
check("heading root+first no-op detected", res["noop"] is True, json.dumps(res))

# --- 9. section first no-op (already leading first) ---
p = fresh("sec_first_noop.md")
h = srv.md_append(p, "root", "heading", "Sec", level=2)
A = srv.md_append(p, "root", "bullet", "A")
B = srv.md_append(p, "root", "bullet", "B")
before = io.open(p, "rb").read()
res = json.loads(srv.md_move(p, A, h, position="first"))
check("section first no-op detected", res["noop"] is True, json.dumps(res))
check("section first no-op: bytes unchanged", io.open(p, "rb").read() == before)

# --- 10. repeat the report's observed-shape move: idempotent second call ---
p = fresh("idem.md")
hMS = srv.md_append(p, "root", "heading", "MS", level=2)
m3 = srv.md_append(p, "root", "bullet", "m3")
hT = srv.md_append(p, "root", "heading", "T", level=2)
t = srv.md_append(p, "root", "bullet", "t-item")
srv.md_move(p, t, hMS, position="first")
res2 = json.loads(srv.md_move(p, t, hMS, position="first"))  # repeat
check("repeat move: second call is now a no-op", res2["noop"] is True, json.dumps(res2))

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all move position/no-op checks passed")