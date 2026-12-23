# To: uuid_md agent — section-append merges into a trailing list

**Problem:** `md_append(parent=<section heading uuid>, element="bullet")` appends to the END of the section. If the section's last content block is a bullet list, the new bullet lands adjacent to it and **merges into that list** instead of becoming a standalone block in the section.

**Example:** appended an Orientation-level "Branch working notes" pointer bullet to the `## Orientation` section. The section's last content is the `### Terminology` bullet list (Strata / chain_intention_map / Backbone / Armory-vambrace). The pointer bullet became the list's LAST ITEM — it reads as a terminology entry when it is section-level guidance.

**The gap:** there is no way to add a standalone block to a section without it joining an adjacent trailing list.

**What we need:** the ability to place an element into a section as a **standalone block** (a sibling of the section's content blocks), not merged into a trailing list — ideally with **positional control** (insert relative to an existing block, not just "section end").

**Candidate solutions (mechanics your discretion):**
1. **`shallow` / `standalone` flag** on md_append / md_insert — place the element as a standalone block, not joining an adjacent trailing list. Fixes the merge; position is still "section end."
2. **`insert_sibling(ref_block, position=before|after, element, content)`** — insert the element as a standalone sibling of a given block. Fixes the merge AND gives position.

**Our lean:** #2 — it solves both the merge and the positioning. The motivating case wants the pointer bullet placed after the section's intro paragraph (before `### Terminology`), not dumped at the section end after the subsection. #1 is the simpler partial fix if positional control is not a priority.

**Implementation caution:** a standalone bullet serialized adjacent to an existing bullet list may RE-MERGE on re-parse (two adjacent lists can parse as one). Ensure the inserted block stays separate per your serialization model, and verify the round-trip: insert a standalone bullet after a trailing list → re-parse → confirm it is a distinct block, not a merged item.

**Validation case:** the Orientation example above — a pointer bullet that must sit at the section level, not inside the Terminology list.