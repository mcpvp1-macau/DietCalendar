# Issue tracker: Local Markdown

The maintainer and agent keep their working tickets and specs as local Markdown files in `.scratch/`.

## Conventions

- One feature per directory: `.scratch/<feature-slug>/`
- The spec is `.scratch/<feature-slug>/spec.md`
- Implementation issues are one file per ticket at `.scratch/<feature-slug>/issues/<NN>-<slug>.md`, numbered from `01`, never a single combined tickets file
- Triage state is recorded as a `Status:` line near the top of each issue file (see `triage-labels.md` for the role strings)
- Comments and conversation history append to the bottom of the file under a `## Comments` heading

## When a skill says "publish to the issue tracker"

Create a new file under `.scratch/<feature-slug>/` (creating the directory if needed). Report the path back to the user.

## When a skill says "fetch the relevant ticket"

Read the file at the referenced path. The user will normally pass the path or the issue number directly.

## Not a code repo convention

`.scratch/` is git-ignored (see `.gitignore`) — tickets are working notes, not deliverables. If a ticket turns into a permanent decision, the decision lands in `docs/DECISIONS.md` or an ADR, not in `.scratch/`.
