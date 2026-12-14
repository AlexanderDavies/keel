#!/usr/bin/env bash
# Validates the marketplace and every plugin. Fails on errors, and on any warning except the missing-version
# warning (Keel deliberately sets no version so projects track commits on `stable`) and the icon check (Keel is not
# listed in Anthropic's plugin directory), and the note that claude.ai refuses plugins with bin/ files (Keel is for
# Claude Code, which loads them; keel-core's CLI lives there). Informational sections ("Provides:", "Advice") are ignored.
set -uo pipefail
CLAUDE=${CLAUDE:-claude}
status=0
for target in . plugins/*/; do
  out=$("$CLAUDE" plugin validate "$target" 2>&1)
  echo "$out"
  if echo "$out" | grep -q "Validation failed"; then status=1; fi
  warnings=$(echo "$out" | awk '
    /Found [0-9]+ .*(warning|problem)/ { inside = 1; next }
    /^(Provides:|Plugin directory checks|ℹ Advice|These plugin directory|✔|✘)/ { inside = 0 }
    inside && /^[[:space:]]+❯/ { print }')
  if echo "$warnings" | grep -v -e "No version specified" -e "ICON_MISSING" -e "The repository root was taken to be" -e "but claude.ai refuses them" | grep -q .; then
    status=1
  fi
done
exit $status
