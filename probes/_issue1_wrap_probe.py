import os, sys, tempfile, io, re
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import marko
from uuid_md.marko_doc import MarkoDoc

tmp = tempfile.mkdtemp(prefix="uuidmd_i1_")

def try_case(name, content):
    p = os.path.join(tmp, name)
    io.open(p, "w", newline="").close()
    d = MarkoDoc(p)
    d.append("root", "bullet", "seed")
    try:
        d.append("root", "bullet", content)
    except Exception as e:
        print(f"{name}: WRITE refused: {e}")
        return
    text = io.open(p, encoding="utf-8").read()
    doc = marko.parse(text)
    from marko.block import BlockElement
    def walk(el, hits):
        for ch in el.children or []:
            if not isinstance(ch, BlockElement):
                continue
            t = ch.get_type()
            if t in ("HTMLBlock","CodeBlock","FencedCode","Quote","ThematicBreak","LinkRefDef"):
                hits.append((t, getattr(ch, "source_span", None)))
            walk(ch, hits)
    hits = []
    walk(doc, hits)
    wrapped = any(len(l) > 100 for l in text.split("\n"))
    print(f"{name}: HTMLBlock={any(t=='HTMLBlock' for t,_ in hits)} wrapped={wrapped} hits={hits}")
    if any(t=='HTMLBlock' for t,_ in hits):
        # show the wrapped lines
        for l in text.split("\n"):
            if "<" in l:
                print("   |", l)
        try:
            d.append("root", "bullet", "clean next")
            print("   -> next append OK (no lockout)")
        except Exception as e:
            print(f"   -> next append REFUSED: {e}")

# case A: long single bullet with several tokens, forces wrap
A = ("pipeline stage record: staged/" + "<ID>" + " - " + "<counter:06d>" + " - " + "<title>.txt" + " "
     + "metadata line carrying the source path " + "<src>" + " and the checksum " + "<sum>"
     + " plus a trailing note " + "<note:xyz>" + " to push past the wrap width for certain")
try_case("caseA.md", A)

# case B: many tokens
B = " ".join(f"<tok{i}>" for i in range(20)) + " filler " * 20
try_case("caseB.md", B)

# case C: token near wrap boundary specifically
C = ("x" * 90) + " <ID> " + ("y" * 20) + " <counter:06d> " + ("z" * 20) + " <title>.txt"
try_case("caseC.md", C)