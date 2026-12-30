"""uuid shape-check test (user ruling 2026-12-30): a malformed uuid must be
distinguishable from a well-formed uuid that is genuinely absent.

  - malformed  -> ValueError ("malformed ...")   [input is not even a uuid]
  - absent     -> KeyError ("... not found")      [valid uuid, no such element]

The gate lives in _find_with_ancestors (the universal lookup chokepoint every
uuid resolution funnels through) plus the section path in md_list_bullets,
which resolves against heading markers separately. Before this ruling both
cases collapsed to 'not found', because a lookup just string-searches for
^[<uuid>] and a malformed string is simply absent."""
import sys
import os
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from uuid_md.marko_doc import MarkoDoc, _require_uuid_shape

failures = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))
    if not cond:
        failures.append(name)


def expect(name, fn, exc_type, substr):
    """fn() must raise exc_type whose message contains substr."""
    try:
        fn()
    except exc_type as e:
        check(name, substr in str(e), f"got {type(e).__name__}: {e}")
    except Exception as e:
        check(name, False, f"wrong exception {type(e).__name__}: {e}")
    else:
        check(name, False, "no exception raised")


def fresh(content):
    fd, path = tempfile.mkstemp(suffix=".md")
    os.close(fd)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    return path


# a well-formed uuid (matches the shape) that is definitely absent from a fixture
ABSENT = "00000000-0000-7000-8000-000000000001"
REAL = "01a2c647-91b8-78e8-8943-8b43beec9ee6"
BAD = "not-a-uuid"

# ---------- core level (marko_doc): exception TYPES are distinct ----------
path = fresh(f"# Goal\n\n- ^[{REAL}] first bullet\n")
try:
    d = MarkoDoc(path)

    # find_by_uuid / the direct helper
    expect("find_by_uuid malformed -> ValueError", lambda: d.find_by_uuid(BAD), ValueError, "malformed")
    check("find_by_uuid absent -> returns None (no raise)", d.find_by_uuid(ABSENT) is None)
    check("find_by_uuid real resolves", d.find_by_uuid(REAL) is not None)
    expect("_require_uuid_shape malformed -> ValueError", lambda: _require_uuid_shape(BAD), ValueError, "malformed")
    _require_uuid_shape(REAL)
    check("_require_uuid_shape valid passes silently", True)

    # edit / delete (primary uuid)
    expect("edit malformed -> ValueError", lambda: d.edit(BAD, "x"), ValueError, "malformed")
    expect("edit absent -> KeyError", lambda: d.edit(ABSENT, "x"), KeyError, "not found")
    expect("delete malformed -> ValueError", lambda: d.delete(BAD), ValueError, "malformed")
    expect("delete absent -> KeyError", lambda: d.delete(ABSENT), KeyError, "not found")

    # move (uuid, to_parent, sibling)
    expect("move malformed uuid -> ValueError", lambda: d.move(BAD, "root"), ValueError, "malformed")
    expect("move absent uuid -> KeyError", lambda: d.move(ABSENT, "root"), KeyError, "not found")
    expect("move malformed to_parent -> ValueError", lambda: d.move(REAL, BAD), ValueError, "malformed")
    expect("move malformed sibling -> ValueError",
           lambda: d.move(REAL, "root", sibling=BAD), ValueError, "malformed")

    # append / insert (parent, sibling)
    expect("append malformed parent -> ValueError", lambda: d.append(BAD, "bullet", "x"), ValueError, "malformed")
    expect("append absent parent -> KeyError", lambda: d.append(ABSENT, "bullet", "x"), KeyError, "not found")
    expect("append malformed sibling -> ValueError",
           lambda: d.append("root", "bullet", "x", sibling=BAD), ValueError, "malformed")
    expect("insert malformed parent -> ValueError", lambda: d.insert(BAD, "bullet", "x"), ValueError, "malformed")

    # no regression: a real element still edits fine
    new_content = d.edit(REAL, "**first bullet** edited")
    check("edit real element still works", "edited" in new_content)
finally:
    os.remove(path)

# ---------- server level (mcp_server): structured error results ----------
# wrap_errors now RETURNS an isError CallToolResult -- a clean message plus a
# structuredContent code -- instead of raising, so the caller distinguishes the
# failure mode by the code (data to branch on) and the message. Covers md_get
# (the chokepoint via the server) and md_list_bullets section (the
# separately-resolved path).
import uuid_md.mcp_server as srv

path2 = fresh(f"## ^[{REAL}] Section\n\n- ^[01a2c647-9955-7bae-a62a-02c0dbdcd0b5] bullet\n")
try:
    def err(fn):
        """Call fn; if it returns an isError CallToolResult, return
        (code, message); else (None, the returned value)."""
        res = fn()
        if hasattr(res, "is_error") and res.is_error:
            code = (res.structured_content or {}).get("code")
            text = res.content[0].text if res.content else ""
            return code, text
        return None, res

    code, m = err(lambda: srv.md_get(path2, BAD))
    check("md_get malformed -> code 'malformed_uuid'", code == "malformed_uuid", str(code))
    check("md_get malformed -> 'malformed' in message", "malformed" in m, m)

    code, m = err(lambda: srv.md_get(path2, ABSENT))
    check("md_get absent -> code 'not_found'", code == "not_found", str(code))
    check("md_get absent -> 'not found' in message", "not found" in m, m)

    code, m = err(lambda: srv.md_list_bullets(path2, section=BAD))
    check("md_list_bullets malformed section -> code 'malformed_uuid'",
          code == "malformed_uuid", str(code))
    check("md_list_bullets malformed section names the role", "section" in m, m)

    code, m = err(lambda: srv.md_list_bullets(path2, section=ABSENT))
    check("md_list_bullets absent section -> code 'not_found'", code == "not_found", str(code))
    check("md_list_bullets absent section -> 'not found' in message", "not found" in m, m)

    # no regression: a real section still lists (a plain string, not an error)
    code, listing = err(lambda: srv.md_list_bullets(path2, section=REAL))
    check("md_list_bullets real section still works",
          code is None and "bullet" in listing, str(listing))
finally:
    os.remove(path2)

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all uuid-shape checks passed")