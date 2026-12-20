# End-to-end scenarios

Each scenario folder holds an anonymised container (`input/`), the message to give (`prompt.md`), what the
audit must and must not say (`expected.md`) and a `check.py` that reads the workbook spec produced. They are
run by a model in a fresh conversation, or by agents with no context, never by the one that wrote the change.

## Before publishing a change to the skill

1. **Compare with the previous version.** Copy the skill as it is on `main` (the old version) next to the
   changed one, and run every scenario with both, in the same batch. A change is judged against the old
   version on the same cases, not on the new outputs alone.
2. **Two runs per version at least.** The model's output varies: one passing run proves little, and a check
   that fails once out of two is either an unstable part of the skill or an unstable check.
3. **Compare.** Put each run's output under `RUNS/<scenario>/<old|new>/run-<n>/out/`, then run
   `python3 compare_runs.py RUNS`. Read three things: what the new version passes and the old one fails (the
   change works), what passes everywhere (a safeguard: it does not tell the versions apart), and what passes
   in one run only. A failure is matched on text: read the finding before blaming the skill. A check can be
   wrong too (a finding saying "this is not a duplicate" once failed the duplicate check).
4. Then read `expected.md`, "Judged by a reader", on at least one output per scenario.

## Inputs
A scenario's input never reuses the container that `references/example_spec.json` describes: the skill points every
run to that spec, so a run could copy its names and findings instead of reading the input (issue #26). A unit test
checks it.

## Writing checks and reading what the runs say

Rules from 2026-12-17, after a day where the checks themselves produced most of the failures:

- **A check looks for a positive fact**: a host, a tag ID, a verdict, a name present in the output. It never
  checks that a claim is absent: a wrong claim can be worded in too many ways, negations included ("n'a pas
  d'ambiguïté", "rien d'ambigu" are not claims of ambiguity). A claim that must not appear goes in
  `expected.md`, "Judged by a reader", and in `../regression-cases.md`.
- **Test a check before trusting it**: on the outputs already produced (it must pass the right ones) and on an
  output with a planted defect (it must fail it). A check that fails a run whose findings are right is fixed
  before the comparison is read.
- **Remarks from the runs**: ask the agents for remarks on the skill in exploration runs only, not in
  regression runs. Keep a remark only when it comes back in at least two runs or when the output it explains
  was wrong; the rest is dropped, since an agent always finds something to say.

For gtm-tag-audit, one run of one scenario costs about 130k to 160k tokens and 4 to 6 minutes; 17 scenarios ×
2 versions × 2 runs is 68 audits (the old version's runs can be reused when `main` has not changed since). The live check on a real site is not in these scenarios.

Prompt given to each agent (adapt the paths):

> You are testing a skill cold. Do not call the Skill tool and do not use any installed gtm-tag-audit
> skill: the only skill you use is the folder `<skill copy>`. Read its SKILL.md first and follow it. Your
> working folder is `<RUNS>/<scenario>/<version>/run-<n>`; the container is `input/gtm.js` there. Write every
> output in its `out/` subfolder. The user's message: « (the message in prompt.md) ». Answers if the skill
> makes you ask something: model and effort confirmed, no live check, any other question: take the most
> reasonable option and say which. Do not stop to ask.
