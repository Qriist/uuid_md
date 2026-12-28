import sys, os, io, tempfile, difflib
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from uuid_md.marko_doc import MarkoDoc
from uuid_md.shape import shape

tmp = tempfile.mkdtemp()
p = os.path.join(tmp, "fp.md")
io.open(p, "w", newline="").close()
d = MarkoDoc(p)
d.append("root", "bullet", "seed bullet")
c = ("pipeline stage record: staged/<ID> - <counter:06d> - <title>.txt "
     "metadata line carrying the source path <src> and the checksum <sum> "
     "plus a trailing note <note:xyz> to push past the wrap width for certain")
d.append("root", "bullet", c)
text = io.open(p, encoding="utf-8").read()
shaped = shape(text)
for i, (a, b) in enumerate(zip(text.split("\n"), shaped.split("\n"))):
    if a != b:
        print(f"line {i}:\n  in : {a!r}\n  out: {b!r}")
print("len equal:", len(text) == len(shaped))