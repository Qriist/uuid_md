import io, sys, re, inspect
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import marko
from marko.md_renderer import MarkdownRenderer

# 1. empirical: which characters does the renderer escape?
print("=== ESCAPE TEST: render paragraphs with assorted punctuation ===")
tests = [
    "plain equals a = b here",
    "double dash -- here",
    "single hyphen - here",
    "plus + and tilde ~",
    "asterisk * and underscore _",
    "angle < and > brackets",
    "backslash \\ literal",
    "dollar $ and percent %",
    "pipe | and hash #mid",
]
for t in tests:
    out = MarkdownRenderer().render(marko.parse(t + "\n")).strip()
    changed = "CHANGED" if out != t else "same"
    print(f"  {changed:7s} in={t!r}")
    if out != t:
        print(f"          out={out!r}")

# 2. source: find the escape logic in the renderer
print()
print("=== RENDERER ESCAPE SOURCE ===")
import marko.md_renderer as mdr
src = inspect.getsource(mdr)
for kw in ["escape", "\\\\", "re.sub", "punctuation", "special"]:
    idxs = [m.start() for m in re.finditer(re.escape(kw), src)]
    if idxs:
        print(f"  keyword {kw!r} found {len(idxs)}x")
# look for a render method handling text/literal
for name in ["render_literal", "render_raw_text", "render_text", "render_paragraph", "escape"]:
    if hasattr(mdr.MarkdownRenderer, name):
        try:
            print(f"  --- MarkdownRenderer.{name} ---")
            print(inspect.getsource(getattr(mdr.MarkdownRenderer, name))[:800])
        except Exception as e:
            print(f"  {name}: {e}")

# 3. how pervasive are escapes in the AGENTS round-trip?
print()
print("=== ESCAPE PERVASIVENESS IN AGENTS ROUND-TRIP ===")
text = io.open("AGENTS.md", encoding="utf-8", newline="").read()
rendered = MarkdownRenderer().render(marko.parse(text))
orig_backslashes = text.count("\\")
rend_backslashes = rendered.count("\\")
print(f"  backslash count  original: {orig_backslashes}   rendered: {rend_backslashes}")
# which char sequences got escaped (rendered backslash + next char)
esc_seq = {}
for m in re.finditer(r"\\(.)", rendered):
    c = m.group(1)
    esc_seq[c] = esc_seq.get(c, 0) + 1
print(f"  escaped char frequency in rendered: {dict(sorted(esc_seq.items(), key=lambda x:-x[1]))}")
# are there backslashes in the ORIGINAL at all? show context if any
if orig_backslashes:
    for m in re.finditer(r".{20}\\.{20}", text):
        print("   orig backslash ctx:", repr(m.group(0)))