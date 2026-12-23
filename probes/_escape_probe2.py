import io, sys, re, inspect
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import marko
from marko.md_renderer import MarkdownRenderer

# 1. What creates a Literal node? grep the inline parser.
print("=== WHERE IS Literal CREATED? ===")
import marko.inline_parser as ip
src = inspect.getsource(ip)
for m in re.finditer(r".{80}Literal.{120}", src):
    print("  ...", m.group(0).replace("\n"," ")[:200])
print()
import marko.inline as inl
isrc = inspect.getsource(inl.Literal)
print("  Literal class:", isrc[:400])

# 2. test EXACT AGENTS content strings as bullet fragments
print()
print("=== EXACT AGENTS CONTENT AS BULLET FRAGMENT -> render ===")
text = io.open("AGENTS.md", encoding="utf-8", newline="").read()
# pull a few raw bullet source lines that showed escaping
# find the 'one-verb law' bullet raw text
lines = text.split("\n")
samples = []
for i, ln in enumerate(lines):
    if "one-verb law" in ln or "Resolver-cache discipline" in ln or "uuid registries grow BY DESIGN" in ln:
        # capture this bullet + its continuation lines (indented) until next non-indented
        chunk = [ln]
        j = i+1
        while j < len(lines) and (lines[j].startswith("  ") or lines[j].strip()==""):
            if lines[j].strip()=="" : break
            chunk.append(lines[j]); j+=1
        samples.append("\n".join(chunk))
for s in samples[:3]:
    frag = "- " + s.strip().replace("\n  ", " ") + "\n"  # single-line version
    out = MarkdownRenderer().render(marko.parse(frag)).strip()
    has_esc = "\\" in out
    print(f"  escapes={has_esc}")
    if has_esc:
        # show the escaped bits
        for m in re.finditer(r".{15}\\.{15}", out):
            print("     esc ctx:", repr(m.group(0)))
    # also test the MULTI-LINE original form (as it appears in AGENTS)
    frag2 = "- " + s + "\n"
    out2 = MarkdownRenderer().render(marko.parse(frag2)).strip()
    print(f"  (multiline form) escapes={'\\\\' in out2}")

# 3. Does the '=' in 'verb = one' escape when parsed in isolation?
print()
print("=== ISOLATED '=' CONTEXT TESTS ===")
for t in ['verb = one history_id', 'a verb = one', '**bold:** "one verb = one history_id"', 'x = y']:
    frag = "- " + t + "\n"
    out = MarkdownRenderer().render(marko.parse(frag)).strip()
    print(f"  in={t!r}\n  out={out!r}  esc={'\\\\' in out}")