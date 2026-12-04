# Contributing to Keel

Thanks for helping. Keel is a small set of Claude Code plugins layered on Superpowers; changes are welcome as issues and
pull requests.

## Before you open a pull request

1. Open an issue first for anything bigger than a fix, so we agree on the direction.
2. Run the checks:

   ```bash
   python3 -m unittest discover -s tests     # Python 3.9 or newer; standard library only
   scripts/validate-plugins.sh               # needs the `claude` CLI
   ```

3. Skills, agents, hooks and the routing table are judged by evals as well as tests. If you change one, run
   `scripts/eval.sh` as described in `docs/guides/releasing-and-upgrading.md` and mention the result.
4. Write the failing test first. Keep changes small and say why in the pull request.

## Style

- Python stays in the standard library. No new runtime dependencies.
- Skill descriptions start with "Use when" and say when to use the skill, not what it does.
- Keel pins no vendor model names in shipped text.
- Do not commit absolute home paths, personal email addresses or private project names; `scripts/prepublish-check.sh`
  checks for them.

## Licence

By contributing you agree your contribution is licensed under the MIT licence in `LICENSE`.

## Conduct

Be kind. See `CODE_OF_CONDUCT.md`. Report security problems as described in `SECURITY.md`, not in public issues.
