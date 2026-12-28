import sys, os, io, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from uuid_md.marko_doc import MarkoDoc
p = os.path.join(tempfile.mkdtemp(), "x.md")
io.open(p, "w", newline="").close()
d = MarkoDoc(p)
par = d.append("root", "paragraph", "leafy")
try:
    d.append_tree(par, [{"ref": "xN", "element": "bullet", "content": "no"}])
    print("NO RAISE")
except Exception as e:
    print(type(e).__name__, repr(str(e)), "'leaf' in:", "leaf" in str(e))