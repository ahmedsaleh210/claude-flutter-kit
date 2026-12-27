# No-tests mode — `Tests: none` plans only

Read this file only when the user starts a plan with the word `no-tests`, asks mid-plan to stop writing tests, or when the plan file's header says `Tests: none`. A plan with no `Tests:` line never uses anything here.

The user chose to ship this plan without writing tests. That choice overrides the project's CLAUDE.md "Testing" rules and `SKILL.md`'s "Don't skip … tests" **for this plan only**. Everything else still applies. It combines with fast mode: when the header also says `Mode: fast`, follow `fast.md`, with the changes below on top.

**Writing tests is off; running the existing ones is not.** The existing tests in the narrow set (`SKILL.md` Rules → "Test scope") still run before every commit: with nothing new written, that is the tests of the `lib/` files the batch changed plus the project-wide ones. They catch what the batch broke, and a pre-push hook would block the push on them anyway.

## Planning
- Write `Tests: none` in the plan file header, under `Status:` (and under `Mode:` if there is one).
- **Sensitive batches:** for every batch that touches money (payments, payouts, prices, commission), auth (sign-in, sessions, tokens, permissions), or a write the server can't undo (bookings, contracts, cancellations), tell the user and ask: no tests, or write them for this one? Record the answer as a decision; a batch that gets tests carries `Tests: yes` under its heading. The user decides — never switch on your own. In a fast plan, ask this together with fast mode's own question about the same batch.

## Batch sessions
A batch with its own `Tests: yes` line writes tests as its plan's mode says (`SKILL.md`, or `fast.md` for a fast plan), not as below.
- **Step 5 — review only.** Never launch `flutter-kit:test-writer`, and skip the tests check. Launch the three reviewers as usual (a fast plan has none here) and tell each one: "this plan ships without new tests by the user's choice — don't report missing tests". Ask the combined question with "commit once analyze is clean and the existing tests pass".
- **Step 6 — apply without regression tests.** For every chosen bug, re-read the code path and confirm the scenario really happens before changing anything; if it doesn't, say so and ask. Then fix it.
- **Existing tests:** after the fixes (in a fast plan: after implementing), run `flutter analyze` and the narrow set. A failure is a regression until shown otherwise: fix the code. Edit an existing test only when the batch changed that behaviour on purpose, and only enough to match it — no new test files or cases. List every test you edited in the summary.
- **Record the gap:** add one line to the plan's `## Follow-ups`: `- [tests] batch N — <notifiers, models, params and screens left untested>`, so `test-writer` can backfill it later.
- **Commit (step 9):** "tests are green" means analyze is clean and the narrow set passes — plus the wide run, when the repo has no test hook. The summary says plainly that no tests were written.

## Last batch, or a fast plan's final review
- No tests check and no regression tests, as above.
- **`/simplify`** has no new tests guarding it here, so after it: run `flutter analyze` and the narrow set of the files it changed, then launch one `flutter-kit:correctness-reviewer` on the `/simplify` diff only, asking what behaviour changed. Undo any cleanup that changed behaviour. Commit it separately (`refactor(<plan>): simplify`), so it can be reverted alone.
- In the final summary, list the `[tests]` follow-ups and say they can be backfilled with `test-writer`.
