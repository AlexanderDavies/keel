#!/usr/bin/env bash
# The app's gate, locally and in CI: SwiftLint (strict) → scripts/check-layers → xcodegen generate (+ pod install when a
# Podfile exists) → the pinned test simulator → xcodebuild test with coverage → xccov ≥ THRESHOLD% over the app's own
# sources. Prints "coverage <n>% (gate <THRESHOLD>%)"; exits 1 on any failure or below the gate.
#
#   scripts/coverage.sh
#
# The simulator is `<App>-Tests`, created from `.test-simulator` (device=…, runtime=…) when missing. The sign-in UI
# test (<App>AppUITests/SignInTests) needs a running identity server: it runs only with KEEL_IOS_SIGNIN_TESTS=1.
set -euo pipefail
cd "$(dirname "$0")/.."

APP="{{AppName}}"
THRESHOLD=90
BOOT_WAIT=300   # seconds to wait for the simulator to boot

step() { echo "▶ $*"; }
fail() { echo "coverage.sh: $*" >&2; exit 1; }
setting() { sed -n "s/^$1=//p" .test-simulator | head -n 1; }

for tool in swiftlint xcodegen xcodebuild python3; do
  command -v "$tool" >/dev/null 2>&1 || fail "$tool not found (see README.md: Tools)"
done

step "lint"
swiftlint --strict --quiet

step "layers"
python3 scripts/check-layers .

step "generate"
xcodegen generate --quiet
if [ -f Podfile ]; then
  command -v pod >/dev/null 2>&1 || fail "pod not found: this app has a Podfile (CocoaPods)"
  pod install
  container=(-workspace "$APP.xcworkspace")
else
  container=(-project "$APP.xcodeproj")
fi

step "simulator"
device="$(setting device)"
runtime="$(setting runtime)"
[ -n "$device" ] && [ -n "$runtime" ] || fail ".test-simulator needs device=<name> and runtime=<iOS x.y>"
runtime_id="$(xcrun simctl list runtimes -j | python3 -c '
import json, sys
print(next((r["identifier"] for r in json.load(sys.stdin)["runtimes"]
            if r["name"] == sys.argv[1] and r.get("isAvailable")), ""))' "$runtime")"
[ -n "$runtime_id" ] || fail "simulator runtime $runtime is not installed: xcodebuild -downloadPlatform iOS -buildVersion ${runtime#iOS }"
udid="$(xcrun simctl list devices -j | python3 -c '
import json, sys
devices = json.load(sys.stdin)["devices"].get(sys.argv[2], [])
print(next((d["udid"] for d in devices if d["name"] == sys.argv[1] and d.get("isAvailable", True)), ""))' \
  "$APP-Tests" "$runtime_id")"
if [ -z "$udid" ]; then
  udid="$(xcrun simctl create "$APP-Tests" "$device" "$runtime_id")" || fail "could not create $APP-Tests ($device, $runtime)"
fi
# Boot and wait for the home screen, at most BOOT_WAIT seconds.
xcrun simctl bootstatus "$udid" -b >/dev/null &
boot=$!
( sleep "$BOOT_WAIT"; kill "$boot" 2>/dev/null ) >/dev/null 2>&1 &
watchdog=$!
booted=yes
wait "$boot" || booted=no
kill "$watchdog" 2>/dev/null || true
wait "$watchdog" 2>/dev/null || true
[ "$booted" = yes ] || fail "simulator $APP-Tests ($udid) did not boot within ${BOOT_WAIT}s"

step "test"
skip=()
if [ "${KEEL_IOS_SIGNIN_TESTS:-}" != "1" ]; then
  skip=(-skip-testing:"$APP"AppUITests/SignInTests)
fi
rm -rf build/Test.xcresult
xcodebuild test "${container[@]}" -scheme "$APP" -destination "id=$udid" \
  -enableCodeCoverage YES -test-timeouts-enabled YES \
  -resultBundlePath build/Test.xcresult -derivedDataPath build/DD -quiet ${skip[@]+"${skip[@]}"}

step "coverage"
# xccov lists a package's sources under its test target (and again under the app when linked): merge per file, keeping
# the best figure, over <App>/ and Packages/*/Sources/, minus the exclusions (views, the @main file, generated code and
# the thin platform adapters checked by manual acceptance).
xcrun xccov view --report --json build/Test.xcresult | python3 -c '
import fnmatch, json, os, sys
app, threshold = sys.argv[1], int(sys.argv[2])
root = os.path.realpath(os.getcwd())
EXCLUDE = ["*View.swift", "URLSession*Client.swift", "URLSessionHTTPTransport.swift", "AppAuth*.swift",
           "Keychain*.swift", "*.generated.swift", "GeneratedAssetSymbols.swift", "resource_bundle_accessor.swift"]
MAIN = os.path.join(app, app + "App.swift")
best = {}
for target in json.load(sys.stdin)["targets"]:
    for f in target["files"]:
        rel = os.path.relpath(os.path.realpath(f["path"]), root)
        own = rel.startswith(app + "/") or (rel.startswith("Packages/") and "/Sources/" in rel)
        if not own or rel == MAIN or any(fnmatch.fnmatch(os.path.basename(rel), p) for p in EXCLUDE):
            continue
        best[rel] = max(best.get(rel, (0, 0)), (f["coveredLines"], f["executableLines"]))
covered = sum(c for c, _ in best.values())
lines = sum(n for _, n in best.values())
pct = 100.0 * covered / lines if lines else 100.0
if pct < threshold:
    for rel, (c, n) in sorted(best.items(), key=lambda item: item[1][0] / max(item[1][1], 1)):
        if n and c < n:
            print("  %5.1f%% %s (%d/%d)" % (100.0 * c / n, rel, c, n))
print("coverage %.1f%% (gate %d%%): %d/%d lines in %d files" % (pct, threshold, covered, lines, len(best)))
sys.exit(0 if pct >= threshold else 1)' "$APP" "$THRESHOLD"
