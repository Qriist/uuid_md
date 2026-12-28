"""Issue-1 regression tests (UUID_MD_ISSUE_REPORT_20261228): angle-bracket
content must never poison the document.

Layer 1 (prevention): shape.py's glue rule keeps <token>s off wrapped-line
starts, so emission can never form an HTMLBlock.
Layer 2 (backstop): MarkoDoc._save re-validates the shaped text; a write
that would introduce an unsupported block is refused at the offending
write.
"""
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import marko
from marko.block import BlockElement
from uuid_md.marko_doc import MarkoDoc
from uuid_md.shape import shape

UNSUPPORTED = ("HTMLBlock", "CodeBlock", "FencedCode", "Quote",
               "ThematicBreak", "LinkRefDef")

failures = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))
    if not cond:
        failures.append(name)


def find_blocks(text, kinds=UNSUPPORTED):
    doc = marko.parse(text)
    found = []

    def walk(el):
        for ch in el.children or []:
            if not isinstance(ch, BlockElement):
                continue
            if ch.get_type() in kinds:
                found.append(ch.get_type())
            walk(ch)
    walk(doc)
    return found


tmp = tempfile.mkdtemp(prefix="uuidmd_i1t_")

# --- 1. the report's poison case: tokens spread across wrapped lines ---
p = os.path.join(tmp, "poison.md")
io.open(p, "w", newline="").close()
d = MarkoDoc(p)
d.append("root", "bullet", "seed bullet")
poison_content = ("pipeline stage record: staged/<ID> - <counter:06d> - <title>.txt "
                  "metadata line carrying the source path <src> and the checksum <sum> "
                  "plus a trailing note <note:xyz> to push past the wrap width for certain")
d.append("root", "bullet", poison_content)
text = io.open(p, encoding="utf-8").read()
check("no unsupported blocks after poison-class write", not find_blocks(text), str(find_blocks(text)))
check("wrapped (multi-line emission exercised)",
      any(l.startswith("  ") for l in text.split("\n")))
# the next mutation must succeed (the report's lockout)
try:
    d.append("root", "bullet", "totally clean next bullet")
    check("next mutation not refused", True)
except Exception as e:
    check("next mutation not refused", False, str(e))
# content fidelity: the written content is byte-faithful (no escaping)
text2 = io.open(p, encoding="utf-8").read()
check("content fidelity preserved (raw tokens intact, unescaped)",
      "<counter:06d>" in text2 and "&lt;" not in text2)
# and the pipeline fixed point holds: re-emitting the file is a no-op
d2 = MarkoDoc(p)
ltxt, ldoc = d2._load_mut()
check("emission fixed point holds on the poisoned-class file", d2._emit(ldoc) == ltxt)

# --- 2. stress: many wrap positions, token at every offset ---
for start in range(0, 60, 7):
    pp = os.path.join(tmp, f"stress_{start}.md")
    io.open(pp, "w", newline="").close()
    dd = MarkoDoc(pp)
    filler = "f" * start
    content = filler + " <ID> " + "g" * 40 + " <counter:06d> " + "h" * 40 + " <title>.txt tail"
    dd.append("root", "bullet", content)
    t = io.open(pp, encoding="utf-8").read()
    if find_blocks(t):
        check(f"stress offset {start}: no HTMLBlock", False, t)
        break
else:
    check("stress sweep: no HTMLBlock at any wrap offset", True)

# --- 3. backstop: _save refuses shaped text that would introduce a block ---
p3 = os.path.join(tmp, "backstop.md")
io.open(p3, "w", newline="").close()
d3 = MarkoDoc(p3)
d3.append("root", "bullet", "clean")
# marko classifies a lone <token> line (after a blank) as HTMLBlock
# (probe: _issue1_htmlblock_trigger.py case F)
poisoned_text = io.open(p3, encoding="utf-8").read() + "\n\n<ID>\n"
before = io.open(p3, encoding="utf-8").read()
try:
    d3._save(poisoned_text)
    check("_save backstop refuses poison", False, "write went through")
except ValueError as e:
    check("_save backstop refuses poison", "offending write" in str(e), str(e))
check("target untouched after refused save",
      io.open(p3, encoding="utf-8").read() == before)

# --- 4. plain < in content is unaffected (glue is conservative, not lossy) ---
p4 = os.path.join(tmp, "plain.md")
io.open(p4, "w", newline="").close()
d4 = MarkoDoc(p4)
c4 = ("a" * 90) + " less-than 5 < greater-than 3 " + "b" * 60 + " <ID> end token position here"
d4.append("root", "bullet", c4)
t4 = io.open(p4, encoding="utf-8").read()
check("bare/comparative < content stays parseable and clean", not find_blocks(t4))

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("all issue-1 checks passed")