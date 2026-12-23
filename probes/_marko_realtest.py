import io, sys, difflib
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import marko
from marko.md_renderer import MarkdownRenderer
import marko.source as s
import inspect

print("=== _preprocess_text (normalization) ===")
try:
    print(inspect.getsource(s._preprocess_text))
except Exception as e:
    print("could not get source:", e)

def walk(el):
    if not hasattr(el, "get_type"):
        return
    yield el
    for c in getattr(el, "children", []) or []:
        yield from walk(c)

files = ["AGENTS.md", "SPEC.md", "DESIGN.md", "OPERATIONS.md", "README.md"]
for f in files:
    try:
        orig = io.open(f, encoding="utf-8", newline="").read()
    except FileNotFoundError:
        continue
    doc = marko.parse(orig)
    out = MarkdownRenderer().render(doc)
    n_items = sum(1 for e in walk(doc) if e.get_type() == "ListItem")
    n_head = sum(1 for e in walk(doc) if e.get_type() in ("Heading", "SetextHeading"))
    identical = (out == orig)
    print()
    print(f"=== {f} ===")
    print(f"  ListItems: {n_items}   Headings: {n_head}   chars: {len(orig)}")
    print(f"  round-trip byte-identical: {identical}")
    if not identical:
        ol, rl = orig.splitlines(), out.splitlines()
        diff = list(difflib.unified_diff(ol, rl, "orig", "rendered", lineterm="", n=0))
        # count changed content lines (skip header/@@ markers)
        changed = [d for d in diff if d[:1] in "+-" and not d.startswith(("+++","---"))]
        print(f"  diff hunks lines: {len(changed)}")
        for d in diff[:30]:
            print("    ", d[:120])