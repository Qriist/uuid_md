"""Rebuild AGENTS.md into a scratch file using marko_doc's insert/append,
one call per element, then verify semantic parity.

Reads the real AGENTS.md READ-ONLY. Writes only the scratch target.
"""
import io, os, re, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "src"))

import marko
from marko.block import BlockElement
from uuid_md.marko_doc import MarkoDoc, MARK_RE

# The source orientation doc lives outside this project; pass its path in.
# (The handoff-era default, F:\Projects\AGENTS.md, no longer exists.)
if len(sys.argv) < 2:
    sys.exit("usage: python rebuild_poc.py <path-to-source-markdown>")
ORIG = sys.argv[1]
TARGET = os.path.join(_HERE, "AGENTS_rebuilt.md")


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _slice(text, span):
    s, e = span
    return text[s:e]


def heading_content(text, h):
    raw = _slice(text, h.source_span)
    raw = re.sub(r"^#+\s*", "", raw)
    raw = MARK_RE.sub("", raw, count=1)
    return norm(raw)


def para_content(text, p):
    raw = _slice(text, p.source_span)
    raw = MARK_RE.sub("", raw, count=1)
    return norm(raw)


def item_content(text, item):
    for ch in item.children:
        if isinstance(ch, BlockElement) and ch.get_type() == "Paragraph":
            raw = _slice(text, ch.source_span)
            raw = MARK_RE.sub("", raw, count=1)
            return norm(raw)
    return ""


def bchildren(el):
    return [c for c in (getattr(el, "children", []) or []) if isinstance(c, BlockElement)]


# ---------- REBUILD ----------
def rebuild():
    if os.path.exists(TARGET):
        os.remove(TARGET)
    orig_text = io.open(ORIG, encoding="utf-8", newline="").read()
    doc = marko.parse(orig_text)
    tgt = MarkoDoc(TARGET)

    counters = {"heading": 0, "paragraph": 0, "bullet": 0, "skipped": 0}
    unhandled = []

    def process_list2(list_node, parent_uuid):
        for item in list_node.children:
            if not (isinstance(item, BlockElement) and item.get_type() == "ListItem"):
                continue
            content = item_content(orig_text, item)
            my_uuid = tgt.append(parent_uuid, "bullet", content)
            counters["bullet"] += 1
            for sub in item.children:
                if isinstance(sub, BlockElement) and sub.get_type() == "List":
                    process_list2(sub, my_uuid)

    for child in doc.children:
        if not isinstance(child, BlockElement):
            continue
        t = child.get_type()
        if t in ("Heading", "SetextHeading"):
            tgt.append("root", "heading", heading_content(orig_text, child), level=child.level)
            counters["heading"] += 1
        elif t == "Paragraph":
            tgt.append("root", "paragraph", para_content(orig_text, child))
            counters["paragraph"] += 1
        elif t == "List":
            process_list2(child, "root")
        elif t == "BlankLine":
            counters["skipped"] += 1
        elif t == "ThematicBreak":
            unhandled.append(("ThematicBreak", _slice(orig_text, child.source_span)[:40]))
        else:
            unhandled.append((t, _slice(orig_text, child.source_span)[:40]))

    print("=== rebuild ===")
    print(f"  appended: {counters}")
    print(f"  unhandled block types: {unhandled if unhandled else 'none'}")
    return counters, unhandled


# ---------- PARITY ----------
def extract_elements(path):
    text = io.open(path, encoding="utf-8", newline="").read()
    doc = marko.parse(text)
    els = []

    def process_list(list_node, depth):
        for item in list_node.children:
            if not (isinstance(item, BlockElement) and item.get_type() == "ListItem"):
                continue
            els.append(("bullet", None, depth, item_content(text, item)))
            for sub in item.children:
                if isinstance(sub, BlockElement) and sub.get_type() == "List":
                    process_list(sub, depth + 1)

    for child in doc.children:
        if not isinstance(child, BlockElement):
            continue
        t = child.get_type()
        if t in ("Heading", "SetextHeading"):
            els.append(("heading", child.level, None, heading_content(text, child)))
        elif t == "Paragraph":
            els.append(("paragraph", None, None, para_content(text, child)))
        elif t == "List":
            process_list(child, 0)
        elif t == "ThematicBreak":
            els.append(("thematic", None, None, "---"))
    return els


def unescape(s):
    # resolve markdown backslash escapes (\= -> =, \` -> `, etc.)
    return re.sub(r'\\([!"#$%&\'()*+,\-./:;<=>?@\[\\\]^_`{|}~])', r"\1", s)


def parity():
    print()
    print("=== parity ===")
    orig_els = extract_elements(ORIG)
    reb_els = extract_elements(TARGET)
    print(f"  element count: original={len(orig_els)}  rebuilt={len(reb_els)}")
    same = orig_els == reb_els
    print(f"  exact match (normalized, markers stripped): {same}")
    if not same:
        # try with escapes resolved
        orig_u = [(k, l, d, unescape(c)) for (k, l, d, c) in orig_els]
        reb_u = [(k, l, d, unescape(c)) for (k, l, d, c) in reb_els]
        same_u = orig_u == reb_u
        print(f"  match after unescaping backslash escapes: {same_u}")
        # show first few diffs (raw)
        shown = 0
        n = min(len(orig_els), len(reb_els))
        for i in range(n):
            if orig_els[i] != reb_els[i]:
                print(f"   diff@{i}:")
                print(f"     orig={orig_els[i]}")
                print(f"     reb ={reb_els[i]}")
                shown += 1
                if shown >= 6:
                    break
        if len(orig_els) != len(reb_els):
            print(f"   LENGTH MISMATCH")
    return same


if __name__ == "__main__":
    rebuild()
    parity()