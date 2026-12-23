"""Phase-1 shaping pass, extracted from _shape_probe.py (the corrected
reference implementation): blank lines at block boundaries + hard-wrap at a
width, with indent preservation, marker protection, marker-like-token merge,
and headings left unwrapped."""
import re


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