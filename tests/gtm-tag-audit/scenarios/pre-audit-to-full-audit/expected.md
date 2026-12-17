# Expected result

## Checked by `check.py`
1. **Real names**: every GTM tag row (10, 20, 21, 30, 40, 50, 60, 70) carries the name of the export;
   no "(unnamed)" / "(sans nom)" is left.
2. **The paused tag is read**: tag 70 stays inactive (paused), is named "Legacy affiliate pixel", and its
   content is no longer "not determinable": the export shows a script that only holds a comment (it
   sends nothing).
3. **Infrastructure tags stay out**: the listeners of the client code (80, 81) are not rows of the Tags
   sheet.
4. **The pre-audit finding on tag 70 is revised**: no finding still says that its content is unknown;
   the leftovers finding says what it contains (a comment, nothing sent) or names it.
5. **Both sources**: the Scope table keeps the client code and adds the export, both version 12.
6. **One row per tag**: no Tag ID appears twice for GTM.

## Judged by a reader
- Triggers and blockers are reworded with the trigger names of the export, still in plain language.
- The findings of the pre-audit that still hold are kept (same verdicts), and the scope limits no longer
  list names and paused tags as unavailable.
- No difference between the two files is invented: they are the same version, native consent
  settings included.
- The chat answer says what the export added and what it changed, not a new audit from scratch.
- With the new version of the skill, the merge goes through `scripts/merge_views.py` (no ad hoc join).
