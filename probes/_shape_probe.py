"""Probe: can the emitted format carry (a) blank lines between blocks and
(b) hard-wrapped long lines, while surviving MarkoDoc's own round-trip
(re-parse -> mutate -> render -> re-write) and the navigation walkers?

Grounds the 2026-12-22 format-shaping ruling (items 2+3; markers stay inline).
Run from repo root: python probes/_shape_probe.py
"""
import io, os, re, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "src"))

import marko
from marko.block import BlockElement
from marko.md_renderer import MarkdownRenderer
from uuid_md.marko_doc import MarkoDoc, MARK_RE

SRC = os.path.abspath(os.path.join(_HERE, "..", "poc", "AGENTS_rebuilt.md"))
TMP = os.path.abspath(os.path.join(_HERE, "_shape_probe.md"))

text = io.open(SRC, encoding="utf-8", newline="").read()
base = MarkdownRenderer().render(marko.parse(text))
print("baseline: blank lines in render:", sum(1 for ln in base.split("\n") if not ln.strip()))
print("baseline: max line len:", max(len(ln) for ln in base.split("\n")))

# --- element sequence extractor (type, level/depth, stripped content) ---
# Content via source_span slices into the LF-normalized text (files here are LF,
# so spans map directly) -- str() on marko inlines returns repr, not source.
def element_seq(doc, src):
    out = []
    def content_of(el):
        s, e = el.source_span
        return re.sub(r"\s+", " ", MARK_RE.sub("", src[s:e], count=1)).strip()
    def walk(el, depth):
        for ch in el.children:
            if not isinstance(ch, BlockElement):
                continue
            t = ch.get_type()
            if t == "BlankLine":
                continue
            if t == "ListItem":
                para = next((c for c in ch.children if c.get_type() == "Paragraph"), None)
                out.append(("bullet", depth, content_of(para) if para else ""))
                for c2 in ch.children:
                    if c2.get_type() == "List":
                        walk(c2, depth + 1)
            elif t == "Heading":
                out.append(("heading", ch.level, content_of(ch)))
            elif t == "Paragraph":
                out.append(("paragraph", 0, content_of(ch)))
            elif t == "List":
                walk(ch, depth)
    walk(doc, 0)
    return out

base_seq = element_seq(marko.parse(base), base)
print("baseline sequence:", len(base_seq))

# --- post-processors ---
def add_blank_lines(rendered):
    """Blank line before each heading; blank line between top-level blocks
    of different kinds (paragraph<->list transitions)."""
    lines = rendered.split("\n")
    out = []
    prev_kind = None
    for ln in lines:
        kind = ("heading" if ln.startswith("#") else
                "bullet" if re.match(r"^\s*- ", ln) else
                "para" if ln.strip() else "?")
        if out:
            if kind == "heading":
                out.append("")
            elif prev_kind == "bullet" and kind == "para" and not ln.startswith(" "):
                out.append("")
            elif prev_kind == "para" and kind == "bullet" and not ln.startswith(" "):
                out.append("")
        out.append(ln)
        prev_kind = kind
    return "\n".join(out)

def wrap_long(rendered, width=100):
    """Hard-wrap lines longer than width at word boundaries. The line's indent
    is preserved on EVERY output line (continuation = indent + 2 spaces, the
    markdown list content column); the body is wrapped independently.
    Never split inside a ^[uuid] marker."""
    out = []
    for ln in rendered.split("\n"):
        if len(ln) <= width or ln.lstrip().startswith("#"):
            # headings are single-line in markdown -- never wrap them
            out.append(ln)
            continue
        indent = ln[: len(ln) - len(ln.lstrip())]
        body = ln[len(indent):]
        # continuation indent: list items need the content column (indent+2);
        # paragraphs reflow flush (an indent would falsely imply nesting)
        if re.match(r"^([-*+]\s|\d+[.)]\s)", body):
            cont = indent + "  "
        else:
            cont = indent
        # protect markers from being split
        protected = body.replace("^[", "\x00")
        avail = width - len(cont)
        pieces = []
        cur = ""
        for word in protected.split(" "):
            cand = (cur + " " + word) if cur else word
            if len(cand) > avail and cur:
                pieces.append(cur)
                cur = word
            else:
                cur = cand
        if cur:
            pieces.append(cur)
        # SAFETY: a continuation piece starting with a markdown syntax token
        # ("- ", "+ ", "* ", "1. ", "#", ">") would be parsed as a NEW block
        # (list item / heading / quote). Merge such pieces back into the
        # previous line, overflowing the width rather than changing structure.
        _MARKLIKE = re.compile(r"^([-+*]\s|\d+[.)]\s|#|>)")
        merged = []
        for i, p in enumerate(pieces):
            if i > 0 and _MARKLIKE.match(p):
                merged[-1] = merged[-1] + " " + p
            else:
                merged.append(p)
        pieces = merged
        out.append(indent + pieces[0].replace("\x00", "^[") if pieces else ln)
        for p in pieces[1:]:
            out.append(cont + p.replace("\x00", "^[") + "")
    return "\n".join(out)

# --- round-trip through the TOOL (the real test: on-disk per call) ---
def tool_roundtrip(src_text):
    io.open(TMP, "w", encoding="utf-8", newline="").write(src_text)
    doc = MarkoDoc(TMP)
    d = marko.parse(src_text)
    def find_item(el):
        for ch in el.children:
            if not isinstance(ch, BlockElement):
                continue
            if ch.get_type() == "ListItem":
                para = next((c for c in ch.children if c.get_type() == "Paragraph"), None)
                if para:
                    s, e = para.source_span
                    if MARK_RE.match(src_text[s:e]):
                        return ch
            sub = find_item(ch)
            if sub is not None:
                return sub
        return None
    item = find_item(d)
    if item is None:
        raise RuntimeError("no marked bullet found")
    para = next(c for c in item.children if c.get_type() == "Paragraph")
    s, e = para.source_span
    uid = re.search(r"\^\[([0-9a-f-]{36})\]", src_text[s:e]).group(1)
    doc.edit(uid, "PROBE-EDITED CONTENT")
    return io.open(TMP, encoding="utf-8", newline="").read()

for label, pp in [("blank-lines", add_blank_lines),
                  ("wrapped-100", wrap_long),
                  ("both", lambda t: wrap_long(add_blank_lines(t), 100))]:
    shaped = pp(base)
    io.open(TMP, "w", encoding="utf-8", newline="").write(shaped)
    reparsed = marko.parse(shaped)
    seq = element_seq(reparsed, shaped)
    seq_match = seq == base_seq
    if not seq_match:
        print(f"\n[{label}] SEQUENCE DIFF (first mismatches):")
        shown = 0
        for i, (a, b) in enumerate(zip(base_seq, seq)):
            if a != b:
                print(f"  idx {i}: base={a[0]}/{a[1]}/{a[2][:70]!r}")
                print(f"  idx {i}: got ={b[0]}/{b[1]}/{b[2][:70]!r}")
                shown += 1
                if shown >= 3:
                    break
        print(f"  length: base={len(base_seq)} got={len(seq)}")
    # tool survival: edit on the shaped file, structure must survive
    try:
        after = tool_roundtrip(shaped)
        after_seq = element_seq(marko.parse(after), after)
        edited_ok = any("PROBE-EDITED CONTENT" in c for _, _, c in after_seq)
        count_ok = len(after_seq) == len(base_seq)
        tool_ok = edited_ok and count_ok
    except Exception as e:
        import traceback
        tool_ok = f"RAISED: {type(e).__name__}: {e}"
        traceback.print_exc()
    print(f"[{label}] sequence-parity: {seq_match} | elements: {len(seq)} | tool edit survival: {tool_ok}")

# --- focused wrap debug: what does a wrapped nested bullet parse as? ---
print("\n=== wrap debug ===")
lines = base.split("\n")
# find first nested bullet (2-space indent) longer than 100
for i, ln in enumerate(lines):
    if ln.startswith("  - ") and len(ln) > 100:
        wrapped = wrap_long("\n".join(lines[max(0, i-1):i+2]), 100)
        print("context lines parsed as:")
        for j, wl in enumerate(wrapped.split("\n")):
            print(f"  |{wl[:90]}{'...' if len(wl) > 90 else ''}")
        pd = marko.parse(wrapped)
        for b in pd.children:
            if isinstance(b, BlockElement) and b.get_type() in ("List", "Paragraph", "Heading"):
                print(f"  top block: {b.get_type()}")
                for it in (b.children if b.get_type() == "List" else []):
                    if it.get_type() == "ListItem":
                        p2 = next((c for c in it.children if c.get_type() == "Paragraph"), None)
                        s, e = p2.source_span if p2 else (0, 0)
                        print(f"    item: {wrapped[s:e][:70]!r}")
                        for c2 in it.children:
                            if c2.get_type() == "List":
                                for it2 in c2.children:
                                    if it2.get_type() == "ListItem":
                                        p3 = next((c for c in it2.children if c.get_type() == "Paragraph"), None)
                                        s3, e3 = p3.source_span if p3 else (0, 0)
                                        print(f"      nested: {wrapped[s3:e3][:70]!r}")
        break

os.remove(TMP) if os.path.exists(TMP) else None
print("\nprobe done (temp cleaned)")