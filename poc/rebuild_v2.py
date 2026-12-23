"""Rebuild v2 -- the same one-verb-per-element rebuild as rebuild_poc.py, plus
the new shaping pass (blank lines + hard-wrap @100).

Source:  poc/AGENTS_rebuilt.md (the 97-element marked doc; the original
         external source file is gone, and using the rebuilt doc keeps content
         identical to the parity evidence).
Target:  poc/AGENTS_rebuilt_v2.md (fresh minted markers; the original file is
         left untouched as evidence).

Verification: element-sequence parity (normalized, markers stripped), marker
uniqueness/count, depth distribution, max line length, and a tool-edit
survival check on the SHAPED file (temp copy; the shaping pass is not yet
integrated into MarkoDoc._save, so the tool's own post-edit write is compact
-- expected until Phase 1).

Usage: python poc\rebuild_v2.py [source.md] [target.md]
"""
import io, os, re, shutil, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "src"))
sys.path.insert(0, os.path.join(_HERE, "..", "probes"))

import marko
from marko.block import BlockElement
from uuid_md.marko_doc import MarkoDoc, MARK_RE
from _shape_probe_lib import add_blank_lines, wrap_long

ORIG = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(_HERE, "AGENTS_rebuilt.md")
TARGET = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.join(_HERE, "AGENTS_rebuilt_v2.md")


def norm(s):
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


# ---------- REBUILD ----------
def rebuild():
    if os.path.exists(TARGET):
        os.remove(TARGET)
    orig_text = io.open(ORIG, encoding="utf-8", newline="").read()
    doc = marko.parse(orig_text)
    tgt = MarkoDoc(TARGET)

    counters = {"heading": 0, "paragraph": 0, "bullet": 0, "skipped": 0}
    unhandled = []

    def process_list(list_node, parent_uuid):
        for item in list_node.children:
            if not (isinstance(item, BlockElement) and item.get_type() == "ListItem"):
                continue
            content = item_content(orig_text, item)
            my_uuid = tgt.append(parent_uuid, "bullet", content)
            counters["bullet"] += 1
            for sub in item.children:
                if isinstance(sub, BlockElement) and sub.get_type() == "List":
                    process_list(sub, my_uuid)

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
            process_list(child, "root")
        elif t == "BlankLine":
            counters["skipped"] += 1
        else:
            unhandled.append((t, _slice(orig_text, child.source_span)[:40]))

    print("=== rebuild ===")
    print(f"  source: {ORIG}")
    print(f"  target: {TARGET}")
    print(f"  appended: {counters}")
    print(f"  unhandled block types: {unhandled if unhandled else 'none'}")

    # --- the NEW part: shape the tool's output (blank lines + wrap @100) ---
    raw = io.open(TARGET, encoding="utf-8", newline="").read()
    shaped = wrap_long(add_blank_lines(raw), 100)
    io.open(TARGET, "w", encoding="utf-8", newline="").write(shaped)
    print("  shaping pass applied (blank lines + wrap @100)")
    return counters, unhandled


# ---------- EXTRACT ----------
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
    return els


# ---------- VERIFY ----------
def parity():
    print("\n=== parity ===")
    src_els = extract_elements(ORIG)
    reb_els = extract_elements(TARGET)
    print(f"  element count: source={len(src_els)}  rebuilt={len(reb_els)}")
    same = src_els == reb_els
    print(f"  exact match (normalized, markers stripped): {same}")
    if not same:
        shown = 0
        for i in range(min(len(src_els), len(reb_els))):
            if src_els[i] != reb_els[i]:
                print(f"   diff@{i}: src={src_els[i]}\n            reb={reb_els[i]}")
                shown += 1
                if shown >= 5:
                    break
    return same


def structure_checks():
    print("\n=== structure ===")
    text = io.open(TARGET, encoding="utf-8", newline="").read()
    markers = re.findall(r"\^\[([0-9a-f-]{36})\]", text)
    print(f"  markers: {len(markers)} | unique: {len(set(markers))}")
    els = extract_elements(TARGET)
    depths = {}
    for kind, lvl, depth, c in els:
        if kind == "bullet":
            depths[depth] = depths.get(depth, 0) + 1
    print(f"  bullet depth distribution: {depths}")
    lines = text.split("\n")
    print(f"  max line length: {max(len(ln) for ln in lines)}")
    print(f"  blank lines: {sum(1 for ln in lines if not ln.strip())}")


def edit_survival():
    print("\n=== tool-edit survival on the shaped file (temp copy) ===")
    TMP = TARGET + ".edittest"
    shutil.copyfile(TARGET, TMP)
    doc = MarkoDoc(TMP)
    text = io.open(TMP, encoding="utf-8", newline="").read()
    d = marko.parse(text)
    # find a depth-0 bullet WITH nested children
    target_uuid = None
    def find(el):
        nonlocal target_uuid
        for ch in el.children:
            if not isinstance(ch, BlockElement):
                continue
            if ch.get_type() == "ListItem":
                has_nested = any(isinstance(s, BlockElement) and s.get_type() == "List"
                                 for s in ch.children)
                if has_nested and target_uuid is None:
                    p = next((c for c in ch.children if c.get_type() == "Paragraph"), None)
                    if p:
                        s, e = p.source_span
                        m = re.search(r"\^\[([0-9a-f-]{36})\]", text[s:e])
                        if m:
                            target_uuid = m.group(1)
            find(ch)
    find(d)
    if target_uuid is None:
        print("  no nested bullet found -- SKIPPED")
        return
    els_before = extract_elements(TMP)
    doc.edit(target_uuid, "V2-EDIT-PROBE")
    els_after = extract_elements(TMP)
    print(f"  edited bullet: {target_uuid[:13]}...")
    print(f"  element count: before={len(els_before)} after={len(els_after)}")
    edited = any(c == "V2-EDIT-PROBE" for *_, c in els_after)
    same_count = len(els_before) == len(els_after)
    print(f"  edit landed: {edited} | count preserved: {same_count}")
    os.remove(TMP)


if __name__ == "__main__":
    rebuild()
    parity()
    structure_checks()
    edit_survival()