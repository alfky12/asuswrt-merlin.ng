#!/usr/bin/env bash
#
# Opt-in real-page check for the Legacy/Modern Web UI theme (issue #49).
#
# Runs the real ASP pages through tools/webui-preview/preview.py --probe with
# mock router state.  The probe starts its own temporary preview server and
# prints one JSON report per page; check_preview.py asserts the theme, CSS
# links, header containment, overflow, broken images, console errors and the
# per-page selectors.  Not part of the default run.sh checks.
#
# Chrome is optional: without it the check prints SKIP and exits 0, matching
# the visual check.
#
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

find_chrome() {
	local candidate
	for candidate in google-chrome google-chrome-stable chromium chromium-browser; do
		if command -v "$candidate" >/dev/null 2>&1; then
			command -v "$candidate"
			return 0
		fi
	done
	return 1
}

if ! find_chrome >/dev/null 2>&1; then
	echo "SKIP preview: no headless Chrome"
	exit 0
fi

exec python3 "$SCRIPT_DIR/check_preview.py" "$@"
