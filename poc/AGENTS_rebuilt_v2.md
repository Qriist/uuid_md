# ^[01a2a0e2-de37-7155-93e1-7c7765521f82] Qatena
^[01a2a0e2-de3a-769f-9f49-c1ab6ada3409] SQLite-based note storage for local AI agents, tailored to
the freeform needs of complex personal creative projects.

## ^[01a2a0e2-de3e-7a95-970c-be5ff9b28b9a] Goal
^[01a2a0e2-de42-7afb-a40f-19c6d5ea2664] Build durable, bulletizable, pointerable, and *malleable*
note storage.

- ^[01a2a0e2-de46-7dd0-bd75-654aea0671fe] **Durable** — SQLite-backed, local-first, crash-safe
  writes; safe for agents to touch repeatedly.
- ^[01a2a0e2-de49-765c-8565-6d7792100d55] **Bulletizable** — notes decompose into individually
  addressable units (bullets) that can be created, edited, moved, and deleted.
- ^[01a2a0e2-de4c-7bf9-9dc9-3662ba7f2d0c] **Pointerable** — first-class cross-references between
  notes and bullets that agents can create, follow, and traverse.
- ^[01a2a0e2-de4f-73bb-90d6-d3172dc0625b] **Malleable** — schema and structure are not frozen;
  notes can be split, merged, and restructured without migration pain.

## ^[01a2a0e2-de52-7beb-98ab-b2c7da4fb0bf] Standing rules
- ^[01a2a0e2-de56-7765-99de-ad32e9e1c695] **Design kernels (lifted 2026-12-21 from the
  re-architecture record during the AGENTS.md surgery; the consolidation pass settles their final
  home):**
  - ^[01a2a0e2-de59-7c0e-bba5-86341c96bea5] **The equip / acquire / saga surface is FROZEN**
    (live-verified 2026-11-30): any change to it requires a new ruling. (equip = one birth write +
    genesis + mirror, the saga event only when supplied; acquire = birth-ONLY timeline, no
    per-entity rows, no saga row; saga = label omitted is a read, set/change mints one row,
    set-identical is a checked zero-event no-op, null/""/non-string is validation_failed, a saga can
    never be cleared -- a saga existing at all implies a human in the loop who cared to set it; it
    exists to keep the file findable -- conflicts reject duplicate_name.) The
    `historical_vambrace_ops` overlap with genesis (equip/acquire rows ride both the table and the
    birth frame; the saga label is the one payload living nowhere else in the history layer) was
    surfaced 2026-12-19 and ruled STAYS as-is -- "eh its fine" (uniformity; tiny).
  - ^[01a2a0e2-de5d-7b10-b364-c0fca4127d2e] **The 1:1 mirror invariant:** every `history` row has
    its `history_refs` mirror in the same spanning transaction — the same set in both files, never
    out of sync. None. Ever. `history_refs` is the lightweight bridge between the live and history
    databases (user's words: "designed as the lightweight bridge between the live and history
    database. It doesn't do us any good if it's labeling an `intention` op as a `chain` op") —
    SUBJECT-ONLY, not a fan-out.
  - ^[01a2a0e2-de61-7c64-9bff-f3f24f2c09a1] **A potential write transaction always mints; read-only
    transactions mint nothing** — every request mints its `write_id`, whether or not rows land.
  - ^[01a2a0e2-de67-79b9-9487-9129e9c6d58d] **Zero-event writes RETURN their minted-but-unrecorded
    `write_id`** (ties to the Pending suppression item).
  - ^[01a2a0e2-de6c-71d4-b5f6-a3220e2b0a19] **NO field overloading:** one history row per
    row-modifying event — a row's modification is never re-expressed as multiple field events. (The
    live shape carries this further: `history` rows are identity-only; the payloads live in the
    family tables.)
  - ^[01a2a0e2-de70-79f2-9fe7-438d6dc875dc] **`updated` is a sidekick, never an independent
    claim:** machine timestamps move only with a write whose content rows are already claimed — and
    every no-op path of every verb is a true no-op at disk level (lifted from the 2026-12-01 OPEN
    EDGE ruling + the J1 audit).
  - ^[01a2a0e2-de75-7ea0-9ef6-ca509ac0c9a7] **Cascades ride on the verb:** verb-inherent
    consequences (cascade deletes, map rows, retarget pairs) are modified-but-unclaimed — replay
    re-fires the recorded verb and re-derives them. The unclaimed set IS the replay-re-derived set
    (the full-bijection formulation; encoded in the stress test + SPEC §3.17).
  - ^[01a2a0e2-de7a-71a3-b297-5c63b31e0acc] **A deliberate, discrete entity-relationship action
    mints its own row; an inherent consequence of an aggregate operation doesn't** (settled
    2026-12-06: a standalone move mints; merge's membership union mints NOTHING — the union is
    preservation, not relocation; split's memberships are intrinsic to chain-birth).
  - ^[01a2a0e2-de7f-7f6b-aa75-6ef3ed3e3b49] **Rewinds are forward-replay-in-place** of write_ids
    from birth until the desired boundary, then hot-swap the live db — never a backwards
    differential; rewinds exist ONLY at write_id granularity, at the boundary of a completely
    executed write (the design contract for the Pending rewind machinery).
  - ^[01a2a0e2-de84-772b-ba0f-a04b427a5bcd] **The recording philosophy (user's words,
    2026-12-01):** "the history table isn't recording events; it's recording the function parameters
    that created the disk at that point in time."
  - ^[01a2a0e2-de8b-7263-ab2c-624fac97db53] **Raise, never default, on dispatch/routing** (user's
    words, 2026-12-06): "the routing issue should raise in tests rather than default. Too much
    opaque data getting flung around, can't let it go to the wrong place; we'd never find it."
    Unknown/unrouted tokens and verbs RAISE (fail-closed in tests) -- never fall through to a
    default branch.
  - ^[01a2a0e2-de90-7757-8f4e-6cb3a3f43de4] **The one-verb law (user's words, 2026-12-02):** "one
    user-requestable verb = one history_id. The ONLY time that is not true is when specific
    operations have parameters [that] allow you to also describe discrete unrelated actions at the
    same time. In those cases we have to very carefully distinguish the convenience ride-along verbs
    from the primary requested event." A write's history rows = the PRIMARY (the requested verb's
    own row) + the RIDE-ALONGS (each in its own family op, under its own entity's uuid); everything
    inherent to the verb mints NO row — unclaimed, re-derived when the recorded verb is re-fired on
    replay. (The per-verb row sets: SPEC §3.17 + OPERATIONS.md; the replay refinement: "the eventual
    replay mechanism more or less re-fires the same history_id-anchored functions, so automatic
    derived consequences *inherent to the verb itself* don't need to be recorded.")
  - ^[01a2a0e2-de97-702a-8848-9c18459e1eb4] **Emission order: a reference is never emitted before
    its referent exists** (the rescue's pen-birth row precedes the edge that references it; a move's
    fresh-destination put ride-along precedes its move rows).
  - ^[01a2a0e2-de9e-74f4-91ea-24eec05fdbb1] **The family subject principle:** the anchor row
    carries the subject — the family tables NEVER repeat it (the JOIN walk derives it); a family
    table carries the payload + the NON-SUBJECT endpoints (user: "it was derived on the JOIN walk
    due to being the subject"). This is the structural rule behind every family table's shape
    (`historical_reblades` carries only `dst`; `historical_intention_moves` carries both endpoints
    but not the source intention).
  - ^[01a2a0e2-dea5-782d-a7c8-5224082ab4ed] **Any recorded op needs a visible tool surface**
    (user's words, 2026-12-06): every op the history records gets a user-callable action — an op
    that only lives inside another verb's ride-along is not enough (`intention / attach` exists as a
    standalone surface for exactly this reason).
  - ^[01a2a0e2-dead-747e-b233-54390c11125a] **Edge family rows are LOAD-BEARING; entity deletes
    stand on the uuid alone** (lifted from the reblade visit-6 record, 2026-12-21): an edge has NO
    single-uuid identity, so its family row completes the (src, dst, kind) triple for replay's
    re-fire; a death row records only the dead endpoint, note NULL ("since replay doesn't care.
    Making it care would involve caching from the live on an otherwise straightforward delete").
    Family rows carry POST-IMAGES (new values only), never deltas -- "post-image, same as we've done
    essentially everywhere else."
  - ^[01a2a0e2-deb5-77b5-923a-a076ab283509] **TWO-PLACE discipline (user ruling 2026-12-10,
    permanent):** the batch `args_<verb>` schema and the standalone tool schemas are TWO PLACES --
    any tool-surface change updates BOTH. "We'll have to keep the per-op arg `batch` schema and make
    sure to update in both places on any future tool surface changes. It's the only reliable way for
    it to function within the Goose harness. Mostly harmless now that we know but still requires
    code discipline." (Recorded in SPEC 3.9 + the DESIGN batch bullet.)
  - ^[01a2a0e2-debd-7032-9e60-966f942e189e] **UNIFORM SHAPE (user ruling 2026-12-18):** one row
    shape per op token -- no call-site exceptions. A convenience ride-along performing a discrete
    action mints the SAME rows as the standalone verb (the split's `move_rulings` dispositions mint
    `ruling / move` rows identical to a standalone move); the recorded shape never varies by call
    site.
  - ^[01a2a0e2-dec5-7b26-9dfe-95bff7fb08f1] **The recording criterion (user words, 2026-12-18):**
    "we're recording what's needed for replay, not what's needed to reconstruct the database in a
    vacuum." -- every request field of every write verb is (a) recorded somewhere (history row /
    family table / order twin / genesis birth frame) or (b) directly derivable from the verb's
    mechanics on replay. (The full sweep's per-field classifications:
    scratch/HISTORY_FIELD_SWEEP.md.)
  - ^[01a2a0e2-decc-75d3-a18f-69b1d018aa0c] **Naming convention (user ruling 2026-12-18,
    verbatim):** "ids that are uuid-based can retain the '<thing>_id' moniker. The rare ids that are
    digit-based will be `<thing>_ordinal`." -- governs column naming: which moniker a column takes.
  - ^[01a2a0e2-ded4-7a47-8dc9-83d105db9755] **Rename treatment (user rulings 2026-12-18,
    verbatim):** SCOPE -- "unless explicitly mentioned for whatever reason, the column renames apply
    to their live AND historical tables." (governs ALL future renames: live table + its historical
    twin, unless the user carves an exception.) MATCHING -- the surface-first rule: anything that
    DIRECTLY corresponds / FKs to the column AND shares the exact name gets renamed as we go; FKs
    with DIFFERENT names are surfaced before renaming, since they might have a reason for the
    difference.
  - ^[01a2a0e2-dedc-7ca3-a801-70c5ba9d0ff2] **Surface-and-stop (user working agreement,
    2026-12-18):** when there is a wrinkle to surface (a surface-first question, an ambiguity, a
    scope doubt), SURFACE IT AND STOP -- never begin edits until the user has responded. (Sibling of
    no-self-initiated-builds: that covers build initiation; this covers edit initiation on any
    wrinkle.)
  - ^[01a2a0e2-dee4-7eea-b58f-66cbafbaf863] **The self-contained-lookup principle (user ruling
    2026-12-18, verbatim):** "We want lookup tables to be self-contained within each db per whatever
    is actually getting looked up" -- every register gets a seeded historical twin: "You'll need to
    add a historical_reblade_kinds table that gets directly seeded on equip at the same time as its
    live counterpart. You can extrapolate that pattern for any future lookup tables that don't
    already exist (and there will be some)."
  - ^[01a2a0e2-deeb-7dbd-bac4-9c164e4a926c] **Resolver-cache discipline (user rulings
    2026-12-18):** ordinal resolvers are per-VAMBRACE-cached ("Cache it per-vambrace"; the internals
    stay invisible -- "I'm not intending for the user to have access to these internal states so
    that's fine"); a register frozen per vambrace (no user-facing register writes exist) makes a
    lazily-built entry valid for the process lifetime -- a future register-write path MUST
    invalidate the cache; a miss RAISES (fail-closed). Resolvers are REGISTER-SPECIFIC only -- "must
    not be used generically for all ordinals. We'll have more ordinals later as we normalize
    content" -- no generic ordinal funnel.
  - ^[01a2a0e2-def2-7597-844f-c5e8c8a9d8b6] **View convention (user rulings 2026-12-19,
    verbatim):** the `v<Table>` prefix -- "As a general convention, I prefer
    vOpen_items/vHistorical_open_items/ etc. It helps disambiguate in my db viewer." NO `_view`
    suffix. Views DENORMALIZE ordinals back to their register's TEXT: "expect the actual plain text
    values, but do it through a stored view that denormalizes the text. We almost never want to
    check against ordinals because that doesn't tell us if we're storing correctly." -- the
    CHECK/REVIEW surfaces read the views; PRODUCTION rendering keeps the register-JOIN shape. NO
    stripping aliases (user correction: "Don't strip away the type label in the view. That
    completely defeats the renames we did.") -- a view exposes the register's disambiguated column
    name AS-IS.
  - ^[01a2a0e2-defa-7658-a5a2-e9d0df723ffd] **The history car's verb-aware ordinals (user rulings
    2026-12-19):** ordinals ASSIGNED BY THE VERB at write time (freeform values / uuids /
    move-notes) are distinct from SEEDED register values (states / kinds / ops) -- replay is
    verb-aware (a re-fired verb re-registers its own values). NO FKs on the family car: "There's
    zero reason to use FKs in the history car so zero reason to constraint a verb-aware ordinal" --
    the family tables + order twins carry ordinal references UNCONSTRAINED. (The timeline tables are
    the exception -- history / history_refs carry FKs, the op-3 shape.)
  - ^[01a2a0e2-df02-715e-bff9-0a23c012f9b3] **The two uuid registries are INDEPENDENT sequences:**
    the main `uuids` and the sidecar `historical_uuids` hold DIFFERENT ordinal assignments
    (sidecar-only registrations like move-notes vs main-only ones like entity mints) -- sidecar
    reads join `historical_uuids`, main reads join `uuids`; NEVER cross-file (the pass-A _trace
    lesson: a main-space ordinal keyed a sidecar query, trace entries vanished silently).
  - ^[01a2a0e2-df0b-777e-9028-569a2823ba18] **The uuid registries grow BY DESIGN (user ruling
    2026-12-19):** every registration is PINNED by the append-only timeline (each entity mint is a
    write whose history rows FK the subject ordinal; preserved incoming reblades
    - ^[01a2a0e2-df14-7f14-9635-6d659cd20ceb] order slots carry dead endpoints' ordinals) -- a GC
      sweep would find ~zero safe candidates; REUSE is absolutely off the table (timeline identity).
      "I think it's probably fine. We've done extensive normalization elsewhere." -- growth is
      tiny-row + bounded by write volume; no GC machinery; if timeline volume ever matters, the
      lever is the rewind/compaction work, not pruning.
  - ^[01a2a0e2-df1e-730a-967e-05406e8c1acd] **API ids are type-specific (user ruling 2026-12-20,
    verbatim):** "The API should return the actual type. ie, `chain_id` instead of `id`." -- Qatena
    tracks entities by type-specific ids, so the client receives `<type>_id`; a bare `id` is
    type-ambiguous. get = the investigatory probe (spans the uuid space; keeps bare `id` + gains a
    top-level `space` key -- "We may not know the type of uuid"); list = input-scoped (the caller
    supplies `space`, so items carry `<type>_id`, no space key).
- ^[01a2a0e2-df28-7e5c-96f9-4ca09aca9510] **Server cycle procedure (goose harness, recorded
  2026-12-09):** killing the MCP server PID does NOT auto-respawn it; the extension manager DISABLE +
  ENABLE cycle does (fresh PID, current code). A probe against a killed-but-not cycled server hits a
  STALE process — always cycle after a build that must be live.
- ^[01a2a0e2-df33-7843-8dab-98deca2a94ca] **Batch-call serialization (goose harness; resolution
  2026-12-21):** the client does NOT "discover" nested objects -- object-valued fields inside array
  items are dropped UNLESS explicitly declared in the tool schema; explicitly-declared nested
  objects ARE honored. Hence the batch tool's extraordinarily detailed per-verb `args_<verb>` schema
  (every field declared; verified lossless through the interface). Scalars and top-level argument
  structures pass through untouched. This supersedes the 2026-12-09 "regardless of schema"
  boundary-map reading.
- ^[01a2a0e2-df3d-77a5-a8de-752fef59ff61] **Stress RAM-disk + sweep ops (user rulings
  2026-12-08):** the RAM-disk layer rides ManagedDrive (`mdrive`; MEMORY-ONLY, no elevation) in
  `run_stress.py` -- the launcher owns the lifecycle at its `__main__` entry (NEVER call `sweep()`
  directly -- it bypasses the mount lifecycle). CADENCE: the general case is `--sweep 100` (~2.5m on
  20 threads); the 10000-seed campaign fires ONLY for regression probes after a family or feature is
  complete. Do NOT re-chase disk-side settings (compression etc.) for speed -- the test is CPU-bound
  and ManagedDrive serializes concurrent same-file reads. The ImDisk line is CLOSED (investigation
  record: `scratch/RAMDISK_PLAN.md`).
- ^[01a2a0e2-df48-7e4a-94a3-2af05573d921] **Presentation-scope rule for deletions (user ruling,
  2026-12-21, AGENTS.md cleanup):** a delete order's scope is EXACTLY the presented chunk of text —
  never wider. Unpresented items are NEVER deleted; if a delete order's wording could reach beyond
  the presented chunk, SURFACE the ambiguity and stop — never resolve it toward the broader reading
  and execute. (Born from the chain-cluster over-scope incident of 2026-12-21: seven unpresented
  entries deleted on an ambiguous "everything in this section," restored under this ruling.) Scoped
  to this cleanup and any future iteration of it.
- ^[01a2a0e2-df52-7f1f-b82c-cbc43a0a4c2f] **No installed base — I am the sole user.** Qatena is
  developed by its only user, for that user. There are no "pre-build", "legacy", or "existing"
  populations of vambraces: no migration machinery for a nonexistent cohort, no
  backward-compatibility constraints, no "someone might have the old shape" arguments. If a database
  file is missing a table or row, the fix is direct — rewrite it in place, or re-equip. GitHub is in
  use because the interface makes revision checkpoints easy, not for care of distribution: no
  releases, no user-facing compatibility surface. (Standing directive, restated 2026-11-29 after
  recurring across compactions: the pre-build cohort framing stops being a factor in design.)
- ^[01a2a0e2-df5c-7d46-b0b6-e3af8b9c34c6] **"Commit" means the full chain:** `git add` → `git
  commit` → `git push` to `origin`. Stop at a local commit only if explicitly asked for local-only.
  Commits after a build are always useful — do not ask (user 2026-12-01): the full chain on every
  build; it makes rewinds after a bad build or misaligned intent much simpler. Load-bearing rather
  than merely tidy (user 2026-12-22): a stop request may not interrupt a running build, so the
  checkpoint is the defense that makes an un-stoppable run survivable — the damage of a bad or
  unwanted run is bounded by checkpoint granularity, not run length (wasted machine time + rewind to
  the last checkpoint, not lost work). Complements no-self-initiated-builds: that rule prevents the
  unwanted run from starting; this one bounds the damage if it runs anyway.
- ^[01a2a0e2-df65-7791-bad4-2b62cae08691] **Surface fit-wrestling before multi-hour commitments
  (user 2026-12-08 working agreement):** verifying technical limits before committing to a plan is
  GOOD behavior, endorsed — but when deliberation flags a potential mismatch between a
  user-specified parameter and the machine (e.g. thread count vs core count), the flag must be
  surfaced VISIBLY before launching any long-running or unattended run, even when a quick check
  (cpu_count, RAM) resolves it green on current hardware. Rationale (user): the check resolves the
  agent's uncertainty about THIS machine; it does not resolve whether the directive itself is wrong
  (typo, stale assumption) — only the user can catch that, and an unattended run removes their
  ability to catch it in flight; the launch is the last checkpoint. The concrete test (user's): a
  typoed "200 threads" would have passed every correctness gate (the batch passes at ANY speed) and
  silently crawled the machine. THE TWO QUESTIONS: "does this parameter fit this machine?" (agent
  checks answer it) vs "is this parameter the one the user meant?" (only the user answers it) — a
  green check on the first says nothing about the second; do not let silent resolution of the first
  extinguish the second. Shape — REFINED by the user 2026-12-08, same session: the green-case defect
  is specifically the LACK OF COMMUNICATIVE EMIT, not the decision flow (verify -> green -> proceed
  is endorsed; no flag ritual needed). Verification runs that inform a plan decision about the
  user's machine get narrated in visible text -- at minimum a one-liner beside the tool call
  ("checking machine fit"); a buried cpu_count call is invisible verification, and the user
  routinely expands tool calls to audit but should not have to -- the thread must be
  self-explanatory about what is being checked and why. The emit is not about alarm: silence makes
  "verified and fine" indistinguishable from "never checked" from the transcript alone. A REAL
  mismatch (the check comes back red / oversubscribed) still gets the pre-launch flag: one visible
  line -- parameter-vs-hardware reading + ETA/memory estimate + "proceed as-stated or adjust?" --
  before any multi-hour/ unattended launch. Correctness health checks gate correctness; parameter
  fit is emitted separately. (Context: the 20-thread sweep — the monologue wrestled 4-core
  contention scenarios, cpu_count=32 resolved it silently with no narration, the campaign launched
  unattended; the verification was visible only inside the tool call the user happened to expand,
  and the concern surfaced only AFTER the fact as context.)
- ^[01a2a0e2-df6e-79d4-8f92-51b67db759ac] **Face value / scope precision (user 2026-12-01, restated
  twice):** take the user's words at their stated scope — do not extend them (the O1-label episode:
  he said the *label* was unknown; the substance had been reviewed; extending that to "the judgment
  call was pending" was wrong). No spun conjecture: look at the actual code / data before theorizing
  about it.
- ^[01a2a0e2-df78-7958-9c46-2c8a8bdbc147] **Surface real problems (user 2026-11-29 working
  agreement):** "I don't care that you questioned the call. It is actually far less useful for me
  for you to NOT question if there's an unjustified problem that I am not aware of." —
  agreement-first is not wanted.
- ^[01a2a0e2-df82-7dc0-864c-4c61f6e3e836] **Refuse + inform + STOP — never work around (user
  2026-12-11 working agreement, after the reblade_put harness test):** when there is good reason to
  believe an instruction will not work the way the user expects, the proper course is to INFORM and
  then DO NOTHING ELSE — an outright refusal is not required, but neither is a quiet workaround.
  Incident: asked to attempt the `reblade_put` call (the session's tool list still carried the
  pre-rename names), I judged it un-callable and instead wrote a raw-wire script proving server-side
  behavior — the user was testing my interaction with the harness ITSELF, and the script replaced
  that observation with my own experiment, invalidating the measurement. Rules: (1) "I'm curious
  whether X works" → the attempt IS the deliverable; report what happened, failure included. (2)
  Workarounds belong to outcome goals ("make X happen"), and even there only flagged + approved
  first — NEVER to observation goals. (3) When corrected to do the literal thing, the literal thing
  is the deliverable — no extra experiments dressed on top of the ask.
- ^[01a2a0e2-df8f-737e-93b8-ed4d2442c13d] **No self-initiated builds (user directive,
  2026-12-22):** NEVER initiate a build/commit cycle without an explicit order -- a
  record-correction, an adjudication reply, or a discussion turn is NOT a work order. When a
  correction implies a fix, SURFACE the implied action and WAIT for the order. (Born of the STAGE 1b
  FK episode: a ruling-correction during surgery adjudication was read as a build order; the full
  edit/gates/commit cycle ran unprompted. The user: "You have to stop jumping the gun on builds.
  This is getting old.") The build-adjacent rules ("commits after a build -- do not ask"; "no
  installed base -- fix direct") govern the EXECUTION of ordered work, never its initiation.
  Two-sided, in the user's words: details get hammered out BEFORE work begins -- never start before
  we're on the same page; once handed a real job, run to completion (the user does not mind
  autonomous execution). The surface-and-stop rule ALWAYS takes priority over the run-to-completion
  side: a wrinkle mid-execution stops the run -- surface and halt.
- ^[01a2a0e2-df9b-7916-b1f5-5a5d18db91b0] **Refinement is not a green light (user directive,
  2026-12-22):** while a wording dialogue is OPEN -- phrasing, clauses, directive text under
  refinement -- every user statement refines it, INCLUDING statements that read like directives ("it
  needs a further clause..."). A refinement does not close the loop and does not authorize
  execution; the agent drafts/adjusts, presents, and waits. The test is the speech-act type, not the
  sentence's shape: ASSENT to the presented proposal ("agreed," "record it," "add that," "go ahead")
  closes the loop -- the proposal as presented is the contract -- and execution then runs to
  completion (two-sided, per the no-self-initiated-builds rule, surface-and-stop always taking
  priority). REFINEMENT keeps it open. When a statement could be read as EITHER, surface the
  ambiguity and ask -- never resolve toward execution. Applies broadly: AGENTS / SPEC / DESIGN /
  OPERATIONS / code comments. (Born of the "further clause" episode: a wording adjustment to a
  proposed clause was read as approval-with-edit, and the agent recorded immediately. Sibling of
  hold-the-notes: that governs ideas mid-discussion; this governs wording mid-refinement.)
- ^[01a2a0e2-dfa7-743e-a01b-5f9e2c3e9f20] **Delegation: semantic breadth stays in the main session
  (user, 2026-12-22):** when the full semantic breadth of the ongoing discussion matters more than
  the literal mechanical execution, the MAIN SESSION handles the work -- e.g. doc edits for
  readability (semantic: they carry the discussion's context) vs doc edits for code alignment
  (mechanical: the artifact is the truth).
- ^[01a2a0e2-dfb1-7a79-8aef-6b0096504283] **Register discipline (correction arc 2026-12-01, "keep
  this"):** speak in registers — **ruled** (specific user rulings) / **in discussion** (everything
  else) / **live shape** (observable in the current code and data) / **work items** (candidate,
  conditional on sign-off — never "queued" as fact). The design stops being in discussion when the
  USER says so, not when the agent feels the pieces are in place. Correction moments: a "currently"
  claim contradicted by the live table; "the rebuilt shape" ("rebuild" is a work item, not a state;
  partial rulings ≠ a settled design); narrating upcoming disk moves as scheduled work.
- ^[01a2a0e2-dfbc-7b59-b15f-ba8b31f5006c] Repo: `github.com/Qriist/Qatena`.
- ^[01a2a0e2-dfc7-7561-98fd-a3c837ab6e02] **Design discussion: hold the notes (user 2026-12-01).**
  While an idea is being worked out, keep it in the conversation — NO incremental AGENTS.md /
  scratch updates as rulings land mid-discussion. Orientation already eats ~a quarter of context on
  this refactor, and re-reading it after each small commit forces compaction roughly every 10
  exchanges — SEVERELY less helpful than fully teasing out an idea over ~50 exchanges and committing
  to disk in one batched pass when asked. Less repetition, less rework, better code. It also shrinks
  the user's blind spot: they cannot tell what survived a compaction, so mid- discussion writes
  (often half-baked) poison the next orientation. Commit only on explicit ask ("record it", "commit
  the ruling", sign-off) — the final settled shape, one pass.
- ^[01a2a0e2-dfd3-7d8b-bb59-3bbbf86c4f76] **Test vambrace hygiene (user 2026-12-04, refined same
  day)**: completely wipe the test vambraces at the START of each rebuild unless asked not to for a
  specific comparison — "There is absolutely no value in retrofitting old vambraces." Refined after
  the ruling-verb pass: the last-emitted test vambrace of the verification pass STAYS in `.qatena\`
  (saga-named) so the user can put eyeballs on the verified state before the next pass. Refined
  2026-12-05 (user: "let's use the .qatena dir for the manual reviews"): review-run passes keep
  their full artifacts in the dated run dir, but the final vambrace is ALSO copied to `.qatena\`
  (WAL-checkpointed) for the manual review. Refined 2026-12-18 (user: "please emit the stable pair
  as we go so I can see changes"): re-emit the stable pair AFTER EVERY BUILD -- the `.qatena\` pair
  must reflect the current build at all times, not just at pass ends.
- ^[01a2a0e2-dfdf-7a4a-bed9-8a1a8820f419] **Test anchoring (user 2026-12-05)**: row-level test
  lookups that verify a specific sidecar `history` row anchor on `history_id` (the row's identity),
  NEVER on `write_id` (the request's identity) — a `write_id` row-filter only passes by
  one-row-per-request luck. `write_id`'s legitimate test use is request-grain: verifying the row SET
  of a request (incl. its `write_index` ordinals) — "verifying the contents of a request at the
  scale of a request." Row lookups capture the pre-call max `history_id` (the dense sequence makes
  it the row count) and verify the row at/after that bound. Built 2026-12-05 (`ce7ff89`): the saga
  conflict test split (the dedupe pin alone / the recording pin at `pre + 1`), `test_ruling`'s
  `_anchor` re-anchored to the pre-call bound (11 call sites), `max_history_id()` in
  tests/helpers.py; suite 555 OK.
- ^[01a2a0e2-dfeb-7f20-86aa-7116ee247422] **Read-before-write (standing lesson, 2026-11-27):** a
  helper that mutates a project file must read and verify its payload FIRST -- never open for write
  before the replacement content is fully constructed. A write-before-verify splice truncates the
  target even when the splice itself then raises. The 2026-12-18 ref-suite incident extended it: the
  discipline is NOT optional in gitignored scratch tooling either -- a truncation there is invisible
  to git and silent to the test runner.

## ^[01a2a0e2-dff8-782a-abe0-7129c98ce443] Local, uncommitted workspace
- ^[01a2a0e2-e005-7042-9fd2-1157b8db76ce] `import_reference/` (gitignored, local-only): where the
  source database being migrated from lives, plus Python shims that act as the general starting
  basis for the design. Expect to diverge from and expand on those particulars as Qatena's own
  design takes shape.
- ^[01a2a0e2-e012-70dd-a484-ea78548bf352] Nothing inside `import_reference/` is ever committed.

## ^[01a2a0e2-e01e-7525-b219-7c4b28720ec2] Orientation
^[01a2a0e2-e02b-75bc-8b18-b801c686d8c8] This file is the project's orientation document. Architecture
decisions and status updates get recorded here (or in a document it points to) as the project
develops.

### ^[01a2a0e2-e036-7ecd-80ee-a6fc155bc262] Terminology
- ^[01a2a0e2-e042-778f-b4a7-1eae376dce18] **Strata** — the entity categories / population:
  intentions, chains, blades, open_items, and rulings. The content-bearing entities that make up the
  note structure; the first four are also the alias-registry sources for name-refs (rulings joined
  2026-12-18 as the fifth content-bearing entity, with its own fourth ordering axis --
  `ruling_order`; rulings are NEVER autolink targets).
- ^[01a2a0e2-e04e-7118-8ebe-c4de035e420a] **chain_intention_map** — the MANY-TO-MANY mapping table
  between chains and intentions (the membership mechanism behind strata -- attach/detach/move ride
  it, merge's membership union writes it). Its compound name is descriptive (it maps chains ↔
  intentions), not a pre-rename leftover.
- ^[01a2a0e2-e05a-72d3-bed4-d52adc29cf82] **Backbone** — the "boring backbone" groupings: a narrow
  slice of the *intention* space, the very common creative terms (e.g. "character", "locations")
  seeded with `no_autolink=1` so user content never auto name-refs to them. This is the mechanism by
  which the dedicated `terms` space was abandoned — common terms live as flagged intentions, not in
  their own space.
- ^[01a2a0e2-e068-79aa-90ea-c883e586f764] **Armory / vambrace** (user 2026-12-05): "armory" is
  NEVER used in reference to a single vambrace — one vambrace does not constitute an armory. The MCP
  server is the armory (the collection); the database is the vambrace. The terms are kept distinct
  so there's no confusion in analysis. Consequence for naming: per-vambrace sidecar tables carry the
  `historical_` prefix (`historical_vambrace_ops`), never an `armory_` prefix for a per-vambrace
  table.

## ^[01a2a0e2-e075-76f8-928d-5bca8ad9cd20] Decisions

### ^[01a2a0e2-e082-7a43-9b30-2ff190990001] Interim solution: the scratch folder is a hidden repo (Qriist/Qatena-scratch, user-directed 2026-12-18)
- ^[01a2a0e2-e08f-7f67-9130-6697cb199128] **What**: `scratch/` is now its own git repo (nested
  inside the main working tree; the main repo ignores `scratch/` wholesale, so the nested repo is
  invisible to it -- no submodule entanglement). Remote:
  https://github.com/Qriist/Qatena-scratch.git ("hidden repo" per the user; the decoupling of
  `import_reference/` is DEFERRED to later -- the user: "We'll work on decoupling the import
  reference later. Interim solution: scratch folder can be made into a hidden repo.").
- ^[01a2a0e2-e09c-782a-a0f2-129be96500f6] **SHA-256**: the remote repo is SHA-256 (its initial
  commit beb075b, a README, was pushed from a sha256 repo; the sha1 client negotiation failed with
  "mismatched algorithms: client sha1; server sha256") -- the local scratch repo was re-initialized
  `--object-format=sha256` to match; `core.autocrlf=false` locally (bytes commit as-is; the scratch
  files mix LF and CRLF).
- ^[01a2a0e2-e0a9-7c4d-9546-d6307f3eda82] **Tracked vs ignored** (scratch/.gitignore): tracked =
  the tooling + docs + reports as-is (~158 files: ref_tests/, review_plan.py, review_run.py,
  emit_verified_vambrace.py, the HANDOFF/design/sweep docs, the reports, the throwaway scripts --
  the folder's state, safety-netted). Ignored (bulky ephemera): `review_runs/` (~207 MB, disposable
  by design), `_shape_measure/` (~22 MB), `diagnostics_*.json` (52+13 MB), `__pycache__/`, `*.pyc`.
- ^[01a2a0e2-e0b8-7059-b24a-03fd5e3903e4] **State**: initial snapshot f982e5a rebased onto the
  remote README and pushed (master, tracking set). This is the recovery path the truncation incident
  removed: a future scratch-side loss is recoverable via this repo's history. NOTE: the ref suite's
  five lost tests (see the truncation-incident entry) predate this repo -- their contents remain
  unrecoverable; the user chose RECONSTRUCTION (2026-12-18): rebuilt + 81 passed + committed here as
  7ff6410 (reports/ untracked -- regenerated per run).

## ^[01a2a0e2-e0c8-7ab8-bec8-9ba4da76476d] Pending
^[01a2a0e2-e0d9-7372-aef8-c354c3f180c6] The consolidated queue (user-approved shape, 2026-12-21). The
detailed entries stay where they were written -- this section is the index + the state.

### ^[01a2a0e2-e0e9-7e7c-9650-81580637f1ff] Work items -- awaiting the user's word
- ^[01a2a0e2-e0f9-71e0-98c5-c6633e9f3fe9] **deflected_writes fix** (2026-11-30): clear must DELETE
  (flip-not-delete superseded) + the matching is too strict (canonical-args equality defeats
  re-issue after compaction). The bad-argument-rejection caching asymmetry rides with it.
  `deflected_writes` is off-limits until this pass. Purpose (user's words): the cache is a safeguard
  against losing semantic information on a failed hail-mary request that forced agent
  auto-compaction -- it was NEVER supposed to be a permanent register of junk json strings. Clear
  semantics: both the auto path (the identical-success in-tx clear) and the manual path
  (exactly-one-of id/group_id, no implicit bulk) must DELETE the row -- the docs' "eraser" is
  literal intent. Consequences: the `state`/`cleared_at` columns become vestigial and drop (no
  installed base -- the live review vambraces get the one-off direct fix or re-equip); the `list`
  space `deflected_write` loses its `state` filter; re-clear of an absent row/group settles as
  `not_found`; the mass-deletion denial stands (only row/group-scoped erasure). Matching: strict
  canonical-args equality defeats the purpose -- a natural re-issue after compaction often carries
  semantically-equivalent-but-canonically-different args (optional params present vs absent, null vs
  "" vs missing, value representation); live evidence (2026-11-30): the same failed minimal put
  parked TWO rows (`name:""` and `name:null`, the transport collapsing the null) -- a re-issue in
  either encoding matches at most one. Decide the matching policy (semantic core vs identity-bearing
  args vs a normalized matching form) and rework deflection + auto-clear on it.
- ^[01a2a0e2-e109-7593-93ed-6bd522ef7779] **write_id response suppression** (2026-11-30): default
  off, per-vambrace toggle; entangled with the OPEN question -- should any row-less write return a
  write_id at all? Minting is unchanged (the write_id is still minted per request and recorded when
  rows land); only its RETURN in responses becomes toggle-gated.
- ^[01a2a0e2-e118-78d1-83e8-7478413a7d0a] **no-op response markers** (2026-11-30): a no-op write
  returns the full record + a dangling write_id; nothing marks "unchanged". Interacts with the
  suppression item.
- ^[01a2a0e2-e128-7b5b-9098-1ddc5e36408d] **name-ref SYNC option** (2026-11-30): retroactive
  name-refs for later-created strata -- blades written before a stratum existed were never rebladed
  to it. Interaction with stratum seeding: strata are normally seeded `no_autolink=1`, so a stratum
  sync is an explicit OPT-IN, not the normal auto path. Candidate options: (a) an optional parameter
  on the individual `put` of the stratum entry; (b) a vambrace-level bulk operation.
  Design/investigation only -- do not build yet.
- ^[01a2a0e2-e137-71c6-9c0a-78b14c3af010] **bulk-export ruled-at discrimination** (2026-12-18):
  exports render `ruled-at` edges via ruling semantics, not as ordinary reblades -- the edges still
  emit; only the rendering differs (user's framing: "if kind=ruled-at, format as a ruling, otherwise
  format as a reblade. It's literally just presentation."). Grounding: the body->note proposal was
  REJECTED -- `body` STAYS on the ruling entity (reblades are the many-attachment mechanism; their
  notes annotate links, not entity content). Concrete sharpening: autoexport's `_reblade_layer`
  queries reblades with NO kind filter, so an intention-rooted register's 'out' layer carries
  ruled-at edges into the sig'd stack.
- ^[01a2a0e2-e145-7cfe-9f83-f46dd69b4562] **ruling_states seed extension** (2026-12-03): candidate
  states (proposed/superseded/deferred/obsolete) deferred, not rejected.
- ^[01a2a0e2-e153-73a5-924e-425c3599737d] **equip default-set minting** (Ruling 3 follow-up,
  2026-11-30): the constant stratum set equip should mint is unimplemented; the provisional term
  list (Locations/Characters/Plot/Themes/Notes) stands provisional. When it lands, stratum rows mint
  as `op='intention'`, never the request-level `equip` (the 2026-11-30 pitfall: each row carries its
  own event identity -- the stratum is an intention creation, the same principle under which the
  saga row keeps `op='saga'`).
- ^[01a2a0e2-e163-761b-b7ab-91640c778f78] **rewind / replay machinery** (the old "PENDING 7"):
  forward-replay-in-place at write_id boundaries + the regenesis birth frame + the replay-vs-live-FK
  cascade pitfall + the reblade `reordered` replay semantics (recording side built, mechanism
  unbuilt). Scattered across entries; consolidated here. The cascade pitfall (user's words): "We
  shouldn't mint delete rows, but we SHOULD be mindful of manually replicating the live table's ON
  CASCADE DELETE if we need to during replay (pretty sure we don't, but still a pitfall to check
  later at the right time)." The mechanism: replay reproduces cascades only if the replay execution
  environment does too (FK enabled + the same DDL). Sweep inputs (2026-12-18 field sweep): minted
  uuids are recoverable as the anchor row's subject (history `subject_uuid` /
  `subject_uuid_ordinal`) -- no dedicated payload slot; the replay machinery must decide
  reproduce-vs-remint. And chain_split's new-chain uuid recovery rides the as-is twin firing --
  unconditional only while blades[] stays required ("split is fine, we've got the targets
  somewhere").
- ^[01a2a0e2-e172-743d-9ded-3bb02eb6bf53] **autoexport rollback edge case** (deferred from the
  2026-12-04 ruling, rescued 2026-12-21): an export's source uuid not existing post-rollback — to be
  dealt with when the replay mechanism is built; a safety-net item so the oversight can't happen.
- ^[01a2a0e2-e182-7ac0-85f2-52fbe460ab09] **autoexport reexamination** (carried by NAME since
  2026-11-30; re-added 2026-12-22 after falling out of the Pending consolidation): the original
  never had a written description beyond the name. Scoping context: the ref suite's reconstruction
  (2026-12-18, "NO mechanism defects surfaced") may have partly discharged it; the 2026-12-04 ruling
  (register/deregister out of history tracking) + the root_uuid normalization (2026-12-19) also
  touched the mechanism. Scope to be settled at pickup.
- ^[01a2a0e2-e191-7a35-9276-ac837d843da8] **stress redesign** (2026-12-08, deferred -- "that's the
  proper answer"; user: "It is not a stress test if it's not actually stressing the code."): the
  registry fix traded VARIANCE (the stress) for reproducibility -- one fixed trajectory per code
  version; the variance was never the defect, the trajectory-DEPENDENT PRECONDITIONS were. The probe
  design is what makes a step trajectory-independent: the step has NO precondition, only a
  prediction that gets checked -- the pool decides the branch (ru_delete / ru_detach probe the
  ruling pool -> success / refusal / INERT per what's offered; zero trajectory-dependent
  preconditions remain in the tail). Coherent shape (deferred, NOT built): (1) generalize
  state-honest steps (audit the remaining precondition asserts); (2) restore variance via per-run
  seed variation -- the seed channel is BUILT (`run_stress.py [SEED]` / `--sweep [N]`, repo root);
  (3) reproducibility via logging (seed + picked ids -- the registries already track them). Do NOT
  build now.
- ^[01a2a0e2-e1a1-7723-a925-32b95c081945] **op-token variance qualifier** (raised 2026-12-21):
  extend the op vocabulary with a THIRD component for tokens whose processing varies by call shape
  -- e.g. `ruling / put` recording full vs parents-only vs body-only variance explicitly (`ruling /
  put / full`, `ruling / put / parent`, `ruling / put / body` in that vein), instead of replay
  inferring the variance from the accompanying family/twin rows. The MECHANISM is the point; `ruling
  / put` is the example -- others will arise when they arise. The `historical_ops` register shape
  (op_class / op_action / + qualifier) and which tokens carry qualifiers are design questions for
  pickup time.
- ^[01a2a0e2-e1b1-738b-bc7f-1f9bd834b41d] **import_reference decoupling** (2026-12-18): deferred to
  later.
- ^[01a2a0e2-e1c0-769f-9d6f-dde831085bba] **failed_seeds.json gitignore** (2026-12-08): unruled
  question at repo root.
- ^[01a2a0e2-e1d2-7165-aef8-af32da66dcfd] **terminology consistency pass** (raised 2026-12-22,
  user-directed, NOT started): a docs + comment sweep for terminology consistency across AGENTS /
  SPEC / DESIGN / OPERATIONS. Known items: (1) the Strata Terminology entry's "first four"
  alias-registry claim is factually wrong (blades are NOT a source; the historical fourth source was
  the `terms` space, dropped in favor of no_autolink intentions -- current sources are chains /
  intentions / open_items); (2) agent-coined terms need point-of-use introduction (the user does not
  recognize "alias registry" on its own -- the term itself is fine, kept AS-IS for the moment per
  the user's word); (3) the OPERATIONS.md jargon standard (no obtuse jargon only the agent's context
  can piece together) applies across the docs.

### ^[01a2a0e2-e1e2-73bf-a0ec-6ae46d8db0f3] Waiting
- ^[01a2a0e2-e1f3-7c00-b761-64fa7e62f9b7] **null-collapse** (filed aaif-goose/goose#14140,
  2026-12-21): root-caused in goose source; WAIT on goose. The `"NULL"` sentinel stands as the
  Qatena-side fallback if a goose fix never lands.
- ^[01a2a0e2-e204-7c1a-bb13-5f7fe718665c] **UUID storage BLOB(16)** (ruled deferred 2026-12-02):
  stays TEXT(36) until the features get properly fixed up -- explicitly not a work item.
- ^[01a2a0e2-e214-7495-a15d-f383cc25d519] **differential logging on `historical_blade_order`**
  (2026-12-07, deferred): the shift gate already collapsed the fan-out; a diff-shaped log would be
  the further step (user: "In the future we may explore differential logging on this table
  specifically, but at least we've stamped out the combinitorial explosion."). If revisited, engage
  the 2026-12-01 per-slot-diff REJECTION first: the fixed column set cannot express slot death, and
  the sidecar alone is not self-contained (F2's departure from Alpha would leave a phantom slot
  without the main history's travel event) -- that rejection was travel/split-flavored and its
  intent was gapless ordering, so the two are not automatically in conflict, but the revisit must
  answer it. Do NOT build now.
