#!/usr/bin/env bash
#
# Web UI Legacy/Asuswrt 6 theme checks (issue #49).
#
# Dependency-free: bash, python3, node and perl only (headless Chrome optional
# for the visual and opt-in preview checks).  Runs every selected check even
# after a failure and exits 1 if any check failed.  The summary counts the
# user-facing check names, not the individual sub-checks they expand to.
#
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

VALID_CHECKS=(static nvram asp dict dict-static dict-pipeline state matrix css tokens skin icons contract docs visual preview)
DEFAULT_CHECKS=(static dict matrix contract docs visual)
STATIC_CHECKS=(nvram asp state css tokens skin icons dict-static)

usage() {
	cat <<EOF
Usage: $0 [--only name[,name...]]...

Runs the Web UI Legacy/Asuswrt 6 theme checks for this repository.

Check names:
  static         all static checks (nvram asp state css tokens icons dict-static)
  nvram          release/src/router/shared/defaults.c write gate
  asp            Advanced_System_Content.asp theme row
  state          state.js markers, prelude and injected CSS paths
  css            css/webui-modern/*.css layer (scoping, urls, size)
  tokens         CSS custom properties and font families
  skin           Asuswrt 6 palette alignment and WCAG contrast
  icons          images/webui-modern/icons/*.svg pack
  dict           dict-static + dict-pipeline
  dict-static    static *.dict scan (25 files, 4 keys, no duplicates)
  dict-pipeline  real LnxDictPrep + gendict.pl pipeline
  matrix         node:vm gating and CSS-link matrix from state.js and Main_Login.asp
  contract       state.js asset paths + ASP/EN.dict key agreement
  docs           docs/webui-theme-mode.md and README-merlin.txt required terms
  visual         headless-Chrome computed-style smoke test (SKIP without Chrome)
  preview        real-page render of the admin/login pages in headless Chrome
                 (opt-in, not part of the default run; SKIP without Chrome)

--only may be repeated and accepts comma-separated lists, e.g.:
  $0 --only matrix
  $0 --only asp,dict
  $0 --only css --only tokens --only skin
  $0 --only visual
  $0 --only preview

Exit codes: 0 all checks passed, 1 one or more checks failed, 2 usage error.
EOF
}

die_usage() {
	echo "error: $*" >&2
	usage >&2
	exit 2
}

declare -a requested=()
while [ $# -gt 0 ]; do
	case "$1" in
		--only)
			[ $# -ge 2 ] || die_usage "--only needs a value"
			requested+=("$2")
			shift 2
			;;
		--only=*)
			requested+=("${1#--only=}")
			shift
			;;
		-h|--help)
			usage
			exit 0
			;;
		*)
			die_usage "unknown argument: $1"
			;;
	esac
done

if [ ${#requested[@]} -eq 0 ]; then
	requested=("${DEFAULT_CHECKS[@]}")
fi

declare -a names=()
for entry in "${requested[@]}"; do
	IFS=',' read -r -a parts <<< "$entry"
	for part in "${parts[@]}"; do
		part="${part//[[:space:]]/}"
		[ -z "$part" ] && continue
		valid=0
		for candidate in "${VALID_CHECKS[@]}"; do
			if [ "$part" = "$candidate" ]; then
				valid=1
				break
			fi
		done
		[ "$valid" -eq 1 ] || die_usage "unknown check '$part'"
		names+=("$part")
	done
done
[ ${#names[@]} -gt 0 ] || die_usage "no checks selected"

# A set of requested names; dict covers both of its internal checks.
declare -A want=()
for name in "${names[@]}"; do
	want["$name"]=1
done
if [ -n "${want[dict]:-}" ]; then
	unset "want[dict-static]"
	unset "want[dict-pipeline]"
fi
# The static group already contains every static sub-check.
if [ -n "${want[static]:-}" ]; then
	for static_name in "${STATIC_CHECKS[@]}"; do
		unset "want[$static_name]"
	done
fi

static_list=""
for static_name in "${STATIC_CHECKS[@]}"; do
	# When dict is requested, its group already runs dict-static; avoid
	# reporting the same scan twice in the full run.
	if [ "$static_name" = "dict-static" ] && [ -n "${want[dict]:-}" ]; then
		continue
	fi
	static_list="${static_list:+$static_list,}$static_name"
done

tmp="$(mktemp -d "${TMPDIR:-/tmp}/webui-theme.XXXXXX")"
cleanup() {
	rm -rf "$tmp"
}
trap cleanup EXIT

declare -A checked=()
declare -A failed=()
run_sequence=0

run_group() {
	local group="$1"
	shift
	local log
	local rc
	local saw_status=0

	run_sequence=$((run_sequence + 1))
	log="$tmp/${group}-${run_sequence}.log"

	"$@" > "$log" 2>&1
	rc=$?
	cat "$log"

	checked["$group"]=1

	if grep -qE '^(PASS|FAIL|SKIP) ' "$log"; then
		saw_status=1
	fi
	if grep -qE '^FAIL ' "$log"; then
		failed["$group"]=1
	fi

	if [ "$rc" -ne 0 ]; then
		if [ "$saw_status" -eq 0 ]; then
			echo "FAIL $group: checker exited $rc without a PASS/FAIL/SKIP line"
		fi
		failed["$group"]=1
	elif [ "$saw_status" -eq 0 ]; then
		echo "FAIL $group: checker produced no PASS/FAIL/SKIP line"
		failed["$group"]=1
	fi
}

echo "Web UI theme checks (root: $ROOT)"

if [ -n "${want[static]:-}" ]; then
	run_group static python3 "$SCRIPT_DIR/check_static.py" --only "$static_list"
else
	for name in "${STATIC_CHECKS[@]}"; do
		if [ -n "${want[$name]:-}" ]; then
			run_group "$name" python3 "$SCRIPT_DIR/check_static.py" --only "$name"
		fi
	done
fi

if [ -n "${want[dict]:-}" ]; then
	run_group dict python3 "$SCRIPT_DIR/check_static.py" --only dict-static
	run_group dict bash "$SCRIPT_DIR/check_dicts.sh"
fi
if [ -n "${want[dict-pipeline]:-}" ]; then
	run_group dict-pipeline bash "$SCRIPT_DIR/check_dicts.sh"
fi

if [ -n "${want[matrix]:-}" ]; then
	run_group matrix node "$SCRIPT_DIR/check_theme_resolution.mjs"
fi
if [ -n "${want[contract]:-}" ]; then
	run_group contract python3 "$SCRIPT_DIR/check_contract.py" --only contract
fi
if [ -n "${want[docs]:-}" ]; then
	run_group docs python3 "$SCRIPT_DIR/check_contract.py" --only docs
fi
if [ -n "${want[visual]:-}" ]; then
	run_group visual bash "$SCRIPT_DIR/check_visual.sh"
fi
if [ -n "${want[preview]:-}" ]; then
	run_group preview bash "$SCRIPT_DIR/check_preview.sh"
fi

# Safety net: a requested group must have produced output.
for name in "${!want[@]}"; do
	if [ -z "${checked[$name]:-}" ]; then
		echo "FAIL $name: check was not run (harness bug)"
		checked["$name"]=1
		failed["$name"]=1
	fi
done

total="${#checked[@]}"
failed_count="${#failed[@]}"
passed_count=$((total - failed_count))
check_word="checks"
[ "$total" -eq 1 ] && check_word="check"

echo
echo "Summary: $passed_count passed, $failed_count failed, $total $check_word"
if [ "$failed_count" -ne 0 ]; then
	echo "Failed: $(printf '%s\n' "${!failed[@]}" | sort | tr '\n' ' ' | sed 's/ $//')"
	exit 1
fi
if [ "$total" -eq 0 ]; then
	echo "error: no checks ran" >&2
	exit 2
fi
exit 0
