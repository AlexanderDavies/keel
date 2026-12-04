## What and why

## Checks

- [ ] `python3 -m unittest discover -s tests` passes
- [ ] `scripts/validate-plugins.sh` passes
- [ ] Evals run if a skill, agent, hook or the routing table changed (`docs/guides/releasing-and-upgrading.md`)
- [ ] No absolute home paths, personal emails or private names (`scripts/prepublish-check.sh`)
- [ ] `CHANGELOG.md` updated for user-visible changes
