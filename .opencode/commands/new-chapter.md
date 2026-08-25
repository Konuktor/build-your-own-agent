---
description: Scaffold a new chapter following repository standards
---

Create a new chapter $ARGUMENTS (expected format: "NN-topic-name") using
.opencode/skills/write-chapter/SKILL.md:

1. Confirm the mechanism taught is in ROADMAP.md or justified as an issue.
2. Create chapters/$ARGUMENTS/ with README.md (all ten required sections),
   step_01.py (first runnable step), and final.py placeholder.
3. Add matching test file stub tests/test_<topic>.py.
4. Update root README chapter table (status 🚧 until complete), ROADMAP.md,
   and CHANGELOG.md under "Unreleased".
5. Stop after scaffolding + one working step; do not bulk-generate content
   that has not been executed.
