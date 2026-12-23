import importlib.util as iu
import io, contextlib
s = iu.spec_from_file_location("ws", r"F:\Projects\uuid_md\probes\_wrap_style.py")
m = iu.module_from_spec(s)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    s.loader.exec_module(m)
t = m.build(m.PROSE[:20])
print("build(20) repr:")
print(repr(t))
print("depth_of(build(20)):", m.depth_of(t))
hand = ("- ^[00000000-0000-0000-0000-00000000000a] top bullet here\n"
        "  - ^[00000000-0000-0000-0000-00000000000b] NESTED the quick brown fox \n"
        "- ^[00000000-0000-0000-0000-00000000000c] next top\n")
print("depth_of(hand):", m.depth_of(hand))
print("build(20) == hand:", t == hand)