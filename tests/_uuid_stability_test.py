r"""uuid stability regression test -- the project invariant (ruled 2026-12-22):

    element uuids must never shift under in-place maintenance.

"If the ids keep shifting the whole project is moot." The verb path (insert /
append / edit / delete) must never remint or disturb an existing element's
marker; only NEW elements mint. This test pins that, fail-closed.

Runnable from the repo root: python tests\_uuid_stability_test.py
"""
import io, os, re, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from uuid_md.marko_doc import MarkoDoc

MARK = re.compile(r"\^\[([0-9a-f-]{36})\]")
TEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_uuid_stability_test.md")
if os.path.exists(TEST):
    os.remove(TEST)

doc = MarkoDoc(TEST)


def markers():
    return MARK.findall(io.open(TEST, encoding="utf-8", newline="").read())


def content_of(uuid):
    from uuid_md.marko_doc import _find_owner
    import marko
    text = io.open(TEST, encoding="utf-8", newline="").read()
    node = _find_owner(text, marko.parse(text), uuid)
    assert node is not None, f"{uuid} does not resolve"
    return node


# --- build a small document ---
h = doc.append("root", "heading", "Stability", level=2)
p = doc.append("root", "paragraph", "Original paragraph.")
b1 = doc.append("root", "bullet", "**One** -- first bullet.")
b2 = doc.append("root", "bullet", "**Two** -- second bullet, will be nested under.")
sub = doc.append(b2, "bullet", "nested child of b2.")

base = markers()
assert len(base) == 5, f"expected 5 markers, got {len(base)}"

# --- EDIT: content changes, EVERY uuid must be untouched ---
doc.edit(b1, "**One** -- edited in place.")
after = markers()
assert set(after) == set(base), f"EDIT shifted markers: {set(base) ^ set(after)}"
assert b1 in after, "edited element's own uuid lost"

# --- APPEND: exactly ONE new marker, all existing untouched ---
b3 = doc.append("root", "bullet", "**Three** -- appended.")
after = markers()
assert set(after) - set(base) == {b3}, f"APPEND minted extra markers: {set(after) - set(base)}"
assert set(base) - set(after) == set(), f"APPEND lost existing markers: {set(base) - set(after)}"

# --- INSERT (nested): exactly ONE new marker, existing untouched ---
sub2 = doc.insert(b2, "bullet", "inserted first child of b2.")
after = markers()
assert set(after) - set(base) == {b3, sub2}, "INSERT minted extra markers"
assert set(base) - set(after) == set(), "INSERT lost existing markers"

# --- DELETE: the deleted uuid is gone, every OTHER uuid untouched ---
deleted = doc.delete(sub)
assert sub not in markers(), "deleted element still present"
rest = set(base) - {sub}
assert rest <= set(markers()), f"DELETE disturbed others: {rest - set(markers())}"

# --- the edited content actually landed (not just marker stability) ---
text = io.open(TEST, encoding="utf-8", newline="").read()
assert "**One** -- edited in place." in text, "edit content did not land"
assert "nested child of b2." not in text, "subtree delete did not remove content"

os.remove(TEST)
print("UUID STABILITY TEST PASSED (edit/append/insert/delete all leave existing uuids intact)")