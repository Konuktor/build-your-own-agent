# Release commands (maintainer runbook)

Run only after `docs/release/CHECKLIST.md` is fully ticked.

## 0. Pre-tag verification (local)

```bash
git status                      # clean tree
git diff --check                # no whitespace errors
ruff check . && mypy            # both clean
pytest                          # full suite green
python -m build                 # sdist + wheel build cleanly
python scripts/smoke_chapters.py
python scripts/run_capstone.py --trace-out /tmp/cap.json
```

## 1. Tag

```bash
git tag -a v1.0.0 -m "Build Your Own Agent v1.0.0"
```

## 2. Push (remote action)

```bash
git push origin main
git push origin v1.0.0
```

## 3. GitHub Release

- Target tag: `v1.0.0`
- Body: paste `docs/release/v1.0.0.md`
- Optionally attach `dist/*.whl` + `dist/*.tar.gz` built from the tagged
  commit on a trusted machine.

## 4. Post-release

- Enable Discussions per docs/launch/DISCUSSIONS.md
- Apply settings per docs/release/github-settings.md
- Upload social preview per docs/launch/SOCIAL_PREVIEW_SPEC.md
- Pin the repository on your profile
- Follow docs/launch/LAUNCH_SEQUENCE.md for announcements
