# uuid_md

Addressable markdown files — bullet-level addressing + editing of linear markdown
via embedded `^[uuid]` markers and four scoped verbs (insert / append / edit / delete).

Full design record: [HANDOFF.md](HANDOFF.md).

## Install (MCP server)

Requires Python 3.11+.

```powershell
python -m pip install --upgrade "git+https://github.com/Qriist/uuid_md.git"
```

Launch the server (stdio):

```powershell
python -m uuid_md.mcp_server
```

Goose extension config (the installed module name — no repository path):

```yaml
uuid_md:
  name: uuid_md
  cmd: python
  args:
  - -m
  - uuid_md.mcp_server
  enabled: true
  type: stdio
  timeout: 300
```

`python` must resolve to the environment the package was installed into. The MCP
tools receive document paths as tool arguments — installing the package neither
chooses nor relocates your markdown documents.

Line endings: CRLF inputs are accepted and normalized to LF at the read
boundary (emission is always LF, so a mutated file round-trips as LF). Plain
LF files are unaffected.

A console script `uuid-md-mcp` is also defined (usable if the environment's
Scripts directory is on PATH); the `python -m` form avoids that dependency.

## Repository development

## Layout

```
src/uuid_md/        the core tool (MarkoDoc) + local uuid7 source — importable package
tests/              smoke tests (insert/append, edit/delete, real-file edit/delete)
poc/                rebuild proof-of-concept + its 97-element marked output
references/         navigation reference scripts (heading sections, bullet walk, tree render)
probes/             investigation scaffolding behind the marko findings (HANDOFF §3)
```

## Run

```
python tests\_mkdoc_test.py       # insert/append
python tests\_mkdoc_ed_test.py    # edit/delete
python tests\_ed_real_test.py     # edit/delete on the real rebuilt doc
python tests\_uuid_stability_test.py  # uuid stability invariant
python tests\_atomic_write_test.py    # atomic writes (failed-write simulation)
python tests\_validation_test.py      # fail-closed validation (dupes/CRLF-acceptance/unsupported/ranges)
python tests\_tree_test.py             # append_tree (transient x-ref tree verb)
python poc\rebuild_poc.py <source-markdown-path>   # one-shot rebuild PoC
python mcp_server\_tool_test.py <tool_name> ["json-args"]   # MCP client harness
```

Requires Python 3 and `pip install marko` (v2.2.6 verified); the MCP server
additionally requires `mcp` 2.x.