# uuid_md

Addressable markdown files — bullet-level addressing + editing of linear markdown
via embedded `^[uuid]` markers and four scoped verbs (insert / append / edit / delete).

Full design record: [HANDOFF.md](HANDOFF.md).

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
python poc\rebuild_poc.py <source-markdown-path>   # one-shot rebuild PoC
```

Requires Python 3 and `pip install marko` (v2.2.6 verified).