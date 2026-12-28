"""shape — emission shaping for uuid_md: blank lines at block boundaries +
hard-wrap at a fixed width, with the structural safety rules the probes
established (2026-12-22):

- indent preservation: a wrapped line's indent is kept on every continuation
  (list items continue at indent+2, the content column; paragraphs reflow
  flush -- an indent would falsely imply nesting);
- marker protection: a ^[uuid] marker is never split;
- marker-word glue: a token that would START a line as markdown syntax
  (bare -, +, *, number-period, #, >, or an angle-bracket <token>) glues to
  the previous piece instead -- overflowing the width by one token rather
  than changing structure (the <token> rule closes the 2026-12-28 HTMLBlock
  poison class: line-initial angle tokens parse as HTMLBlock and brick the
  document's mutability);
- headings are never wrapped (single-line in markdown).

Also provides collapse_inline_breaks: parsing a wrapped file embeds the hard
line-breaks as LineBreak nodes between RawText fragments, which the renderer
would re-emit at column 0 (ragged). Collapsing them before render keeps every
MarkoDoc save a clean single-line-per-element render that shape() then shapes.

Scope caveat (HANDOFF §6.2): documents without code blocks / blockquotes /
tables -- the tool's element coverage. CodeBlock content is left untouched by
collapse_inline_breaks, but wrap_long operates on physical lines.

The shaped form is intended to be a fixed point of the emission pipeline:
shape(render(collapse(parse(shaped_file)))) == shaped_file.
"""
import re

from marko.inline import LineBreak, RawText

WRAP_WIDTH = 100

# A wrapped line must never START with a token that markdown reinterprets as
# block syntax: list bullets (- + *), ordered markers, headings (#), quotes
# (>), or angle-bracket tokens (<tag>). The last one is the 2026-12-28 poison
# class (UUID_MD_ISSUE_REPORT issue 1): marko classifies a line-initial
# <token> as an HTMLBlock, which the supported-subset guard then refuses --
# bricking every later mutation of the document. Glue keeps the line-start
# impossible; token interiors are never split anyway (word-based wrapping).
_MARKER_WORD = re.compile(r"^[-+*]$|^\d+[.)]$|^[#>]|^<")
_LIST_LINE = re.compile(r"^\s*([-*+]|\d+[.)])\s")


def collapse_inline_breaks(doc):
    """Collapse hard-wrapped inline text back to single lines (in place).

    Walks the AST; replaces every LineBreak node with a single-space RawText
    and collapses whitespace runs in RawText nodes. CodeBlock nodes are
    skipped (their newlines are content). Returns the doc.
    """
    def walk(el):
        kids = getattr(el, "children", None)
        if not isinstance(kids, list):
            return
        if el.get_type() == "CodeBlock":
            return
        new_kids = []
        for c in kids:
            if isinstance(c, LineBreak):
                new_kids.append(RawText(" "))
            elif isinstance(c, RawText):
                c.children = re.sub(r"\s+", " ", c.children)
                new_kids.append(c)
            else:
                walk(c)
                new_kids.append(c)
        el.children = new_kids

    walk(doc)
    return doc


def add_blank_lines(rendered):
    """Blank line before each heading; between adjacent blocks of different
    kinds; and between two paragraph lines (adjacent paragraphs without a
    blank line merge into one on re-parse). Idempotent: an existing blank
    line is never doubled. Bullet lines never get blank lines between them
    (that would break list continuity / nesting)."""
    lines = rendered.split("\n")
    out = []
    prev_kind = None
    for ln in lines:
        kind = ("heading" if ln.startswith("#") else
                "bullet" if _LIST_LINE.match(ln) else
                "para" if ln.strip() else "?")
        if out and out[-1].strip():  # previous line is non-blank
            if kind == "heading":
                out.append("")
            elif kind == "para" and prev_kind in ("bullet", "para"):
                out.append("")
            elif kind == "bullet" and prev_kind == "para":
                out.append("")
        out.append(ln)
        if kind != "?":
            prev_kind = kind
    return "\n".join(out)


def wrap_long(rendered, width=WRAP_WIDTH):
    """Hard-wrap lines longer than width at word boundaries, per the safety
    rules in the module docstring."""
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
        if _LIST_LINE.match(body):
            cont = indent + "  "
        else:
            cont = indent
        # protect markers from being split
        protected = body.replace("^[", "\x00")
        avail = width - len(cont)
        pieces = []
        cur = ""
        for word in protected.split(" "):
            if cur and _MARKER_WORD.match(word):
                # glue: a syntax-starting token must not begin a line
                cur = cur + " " + word
                continue
            cand = (cur + " " + word) if cur else word
            if len(cand) > avail and cur:
                pieces.append(cur)
                cur = word
            else:
                cur = cand
        if cur:
            pieces.append(cur)
        out.append(indent + pieces[0].replace("\x00", "^[") if pieces else ln)
        for p in pieces[1:]:
            out.append(cont + p.replace("\x00", "^[") + "")
    return "\n".join(out)


def shape(text, width=WRAP_WIDTH):
    """The full emission shaping pass: blank lines + hard-wrap."""
    return wrap_long(add_blank_lines(text), width)