#!/usr/bin/env bash
# Pre-publish check: no private names or personal paths in the tracked tree or anywhere in git history, and every
# author and committer email in history is a GitHub noreply address.
#
# Patterns live outside the repository, in ${KEEL_PATTERNS:-$HOME/.config/keel/private-patterns.txt}: one extended regular
# expression per line (grep -iE; escape a literal dot as \.), blank lines and lines starting with # ignored. Every pattern
# is validated first; an invalid one fails the run.
#
# History hits are reported as the commit sha and the pattern's line number only, never the matched text.
# Works with bash 3.2 and BSD grep. Exit 0 = clean, 1 = findings, 2 = cannot run.
set -u
cd "$(dirname "$0")/.." || exit 2
patterns="${KEEL_PATTERNS:-$HOME/.config/keel/private-patterns.txt}"
if [ ! -f "$patterns" ]; then
  echo "prepublish-check: patterns file not found: $patterns" >&2
  echo "Create it with one regex per line (grep -iE), outside the repository, then rerun." >&2
  exit 2
fi
if [ ! -r "$patterns" ]; then
  echo "prepublish-check: patterns file is not readable: $patterns" >&2
  exit 2
fi
failed=0

# 0. Validate every pattern up front, so a bad one cannot silently match nothing.
n=0
invalid=0
while IFS= read -r pattern || [ -n "$pattern" ]; do
  n=$((n + 1))
  case "$pattern" in ''|'#'*) continue ;; esac
  printf '' | grep -qE -i -e "$pattern" 2>/dev/null
  if [ "$?" -eq 2 ]; then
    echo "prepublish-check: invalid regular expression at line $n of $patterns" >&2
    invalid=1
  fi
done < "$patterns"
[ "$invalid" -eq 0 ] || exit 2

# 1. Working tree (tracked files): report file and pattern line number.
n=0
while IFS= read -r pattern || [ -n "$pattern" ]; do
  n=$((n + 1))
  case "$pattern" in ''|'#'*) continue ;; esac
  files="$(git ls-files -z | xargs -0 grep -IlE -i -e "$pattern")"
  if [ -n "$files" ]; then
    printf '%s\n' "$files" | while IFS= read -r f; do echo "TREE   $f  (pattern line $n)"; done
    failed=1
  fi
done < "$patterns"

# 2. History: every commit's patch and message; report sha and pattern line number only.
n=0
while IFS= read -r pattern || [ -n "$pattern" ]; do
  n=$((n + 1))
  case "$pattern" in ''|'#'*) continue ;; esac
  for sha in $(git log --all --format=%H); do
    if git show --format=fuller --no-color "$sha" | grep -qE -i -e "$pattern"; then
      echo "HISTORY $sha  (pattern line $n)"
      failed=1
    fi
  done
done < "$patterns"

# 2b. Annotated tag messages (history can hide there too).
n=0
tags="$(git for-each-ref --format='%(refname)' refs/tags)"
while IFS= read -r pattern || [ -n "$pattern" ]; do
  n=$((n + 1))
  case "$pattern" in ''|'#'*) continue ;; esac
  for tag in $tags; do
    if git for-each-ref --format='%(taggername) %(taggeremail) %(contents)' "$tag" | grep -qE -i -e "$pattern"; then
      echo "TAG     $tag  (pattern line $n)"
      failed=1
    fi
  done
done < "$patterns"

# 3. Author and committer emails must be GitHub noreply addresses.
bad="$(git log --all --format='%H %ae %ce' | awk '
  { for (i = 2; i <= 3; i++) if ($i !~ /users\.noreply\.github\.com$/) { print $1; break } }')"
if [ -n "$bad" ]; then
  printf '%s\n' "$bad" | while IFS= read -r sha; do echo "EMAIL  $sha  (author or committer is not a users.noreply.github.com address)"; done
  failed=1
fi

if [ "$failed" -eq 0 ]; then
  echo "prepublish-check: clean"
else
  echo "prepublish-check: FAILED" >&2
fi
exit "$failed"
