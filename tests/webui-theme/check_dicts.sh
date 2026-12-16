#!/usr/bin/env bash
#
# Run the real dictionary pipeline for the Web UI theme keys.
#
# LnxDictPrep is a 32-bit prebuilt tool, but it runs in this repository's
# build environment.  The output directory must exist before it is called.
#
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
WWW="$ROOT/release/src/router/www"
TOOLS="$ROOT/release/src/router/tools/Lnx_AsusWrtDictPrep"
MODEL="RT-AX82U"
KEYS=(WebUI_theme_legacy WebUI_theme_wrt6 WebUI_theme_wrt6_dark WebUI_theme_mode_desc)

tmp="$(mktemp -d "${TMPDIR:-/tmp}/webui-theme-dict.XXXXXX")"
dict_tmp_present=0
ran_gendict=0
[ -e "$WWW/dict.tmp" ] && dict_tmp_present=1

cleanup() {
	if [ "$ran_gendict" -eq 1 ]; then
		if [ "$dict_tmp_present" -eq 1 ] && [ -f "$tmp/dict.tmp.backup" ]; then
			cp "$tmp/dict.tmp.backup" "$WWW/dict.tmp"
		else
			rm -f "$WWW/dict.tmp"
		fi
	fi
	rm -rf "$tmp"
}
trap cleanup EXIT

if [ ! -x "$TOOLS/LnxDictPrep" ]; then
	echo "FAIL dict-pipeline: missing executable $TOOLS/LnxDictPrep"
	exit 1
fi

mkdir -p "$tmp/out" "$tmp/gendict"
: > "$tmp/dictenum.txt"
: > "$tmp/dict_prep.txt"

(
	cd "$WWW" || exit 1
	"$TOOLS/LnxDictPrep" "$TOOLS" dictctrl.txt "$MODEL" HdrMapping.txt . \
		"$tmp/out" "$tmp/dictenum.txt" "$tmp/dict_prep.txt"
) > "$tmp/lnxdictprep.log" 2>&1
rc=$?
if [ "$rc" -ne 0 ]; then
	echo "FAIL dict-pipeline: LnxDictPrep exited $rc for $MODEL"
	tail -n 20 "$tmp/lnxdictprep.log" | sed 's/^/  /'
	exit 1
fi

count="$(find "$tmp/out" -maxdepth 1 -type f -name '*.dict' | wc -l | tr -d ' ')"
if [ "$count" -ne 25 ]; then
	echo "FAIL dict-pipeline: LnxDictPrep emitted $count dicts, expected 25"
	exit 1
fi

# LnxDictPrep writes positional dicts: the generated EN.dict holds one English
# string per line in dictionary order, and the enum file maps the zero-based
# index back to the key name ("4761=WebUI_theme_legacy").  So check both halves:
# the key must be present in the enum file, and its value line must be non-empty.
missing=0
for key in "${KEYS[@]}"; do
	index="$(sed -n "s/^\([0-9][0-9]*\)=${key}\$/\1/p" "$tmp/dictenum.txt" | head -n 1)"
	if [ -z "$index" ]; then
		echo "FAIL dict-pipeline: generated dictenum.txt is missing the ${key} key"
		missing=1
		continue
	fi
	value="$(sed -n "$((index + 1))p" "$tmp/out/EN.dict")"
	if [ -z "$(printf '%s' "$value" | tr -d '[:space:]')" ]; then
		echo "FAIL dict-pipeline: generated EN.dict has an empty value for ${key} (index ${index})"
		missing=1
	fi
done
if [ "$missing" -ne 0 ]; then
	exit 1
fi

# gendict.pl keeps a scratch dict.tmp in the current directory; preserve a
# pre-existing one and clean up the copy we create.
if [ "$dict_tmp_present" -eq 1 ]; then
	cp "$WWW/dict.tmp" "$tmp/dict.tmp.backup"
fi
ran_gendict=1
(
	cd "$WWW" || exit 1
	perl ./gendict.pl "$MODEL" EN.dict "$tmp/gendict/EN.dict"
) > "$tmp/gendict.log" 2>&1
rc=$?
if [ "$rc" -ne 0 ] || [ ! -s "$tmp/gendict/EN.dict" ]; then
	echo "FAIL dict-pipeline: gendict.pl exited $rc or produced no output"
	tail -n 20 "$tmp/gendict.log" | sed 's/^/  /'
	exit 1
fi

echo "PASS dict-pipeline: LnxDictPrep exit 0, 25 dicts, 4 theme keys with values in EN.dict, gendict.pl OK"
