#!/usr/bin/env bash
#
# Headless visual smoke test for the Legacy/Modern Web UI theme.
#
# Renders shell.html and pages.html in legacy, modern dark (?theme=modern),
# modern light (?theme=modern&variant=light) and 1024px passes, reads the
# computed-style JSON written by each fixture, and asserts that:
#   - shell.html: the modern layer replaces the legacy shell textures without
#     breaking readability or the 998px layout; the light banner logo is
#     filtered dark and the dark palette is unchanged.
#   - pages.html: the device-map light cascade (Network Map/AiMesh/QoS) and the
#     System theme row stay readable in dark and light mode on top of the
#     existing shell.
#
# Chrome is optional: without it the check prints SKIP and exits 0 so the
# rest of run.sh still works on build machines.
#
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
FIXTURES=(shell pages)
ARTIFACTS="$SCRIPT_DIR/.artifacts"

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

CHROME="$(find_chrome || true)"
if [ -z "$CHROME" ]; then
	echo "SKIP visual: no headless Chrome"
	exit 0
fi

for fixture in "${FIXTURES[@]}"; do
	if [ ! -f "$SCRIPT_DIR/fixtures/$fixture.html" ]; then
		echo "FAIL visual: missing fixture $SCRIPT_DIR/fixtures/$fixture.html"
		exit 1
	fi
done

mkdir -p "$ARTIFACTS"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/webui-theme-visual.XXXXXX")"
server_pid=""
cleanup() {
	if [ -n "$server_pid" ]; then
		kill "$server_pid" 2>/dev/null || true
		wait "$server_pid" 2>/dev/null || true
	fi
	rm -rf "$tmp"
}
trap cleanup EXIT

# The fixture and its CSS use root-relative /www/, /images/ and /fonts/ URLs
# (as served by the router), so serve a minimal document root over HTTP.
# file:// would resolve them to the filesystem root, and the rest of the repo
# must not be exposed to the browser.
docroot="$tmp/docroot"
mkdir -p "$docroot"
for fixture in "${FIXTURES[@]}"; do
	cp "$SCRIPT_DIR/fixtures/$fixture.html" "$docroot/$fixture.html"
done
ln -s "$ROOT/release/src/router/www" "$docroot/www"
ln -s "$ROOT/release/src/router/www/images" "$docroot/images"
ln -s "$ROOT/release/src/router/www/fonts" "$docroot/fonts"

port_file="$tmp/port"
python3 - "$docroot" "$port_file" > "$tmp/http.log" 2>&1 <<'PY' &
import functools
import http.server
import socketserver
import sys


class Server(socketserver.TCPServer):
    allow_reuse_address = True


handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=sys.argv[1])
with Server(("127.0.0.1", 0), handler) as httpd:
    with open(sys.argv[2], "w", encoding="utf-8") as handle:
        handle.write(str(httpd.server_address[1]))
    httpd.serve_forever()
PY
server_pid=$!

tries=0
while [ ! -s "$port_file" ] && [ "$tries" -lt 50 ]; do
	sleep 0.1
	tries=$((tries + 1))
done
if [ ! -s "$port_file" ]; then
	echo "FAIL visual: local fixture server did not start"
	exit 1
fi
port="$(cat "$port_file")"
URL_BASE="http://127.0.0.1:$port"

chrome_common() {
	"$CHROME" \
		--headless=new \
		--disable-gpu \
		--no-sandbox \
		--no-first-run \
		--disable-dev-shm-usage \
		--force-device-scale-factor=1 \
		--user-data-dir="$tmp/profile" \
		--virtual-time-budget=4000 \
		"$@"
}

dump_theme() {
	local fixture="$1"
	local theme="$2"
	local size="$3"
	local output="$4"
	local extra="${5:-}"
	chrome_common --window-size="$size" --dump-dom "$URL_BASE/$fixture.html?theme=$theme$extra" \
		> "$output" 2> "$tmp/$fixture-$theme-dom.log"
}

shoot_theme() {
	local fixture="$1"
	local theme="$2"
	local size="$3"
	local name="$4"
	local extra="${5:-}"
	chrome_common --window-size="$size" --screenshot="$ARTIFACTS/$name.png" \
		"$URL_BASE/$fixture.html?theme=$theme$extra" > /dev/null 2> "$tmp/$name-shot.log"
	[ -s "$ARTIFACTS/$name.png" ]
}

if ! dump_theme shell legacy 1280,1200 "$tmp/shell-legacy.html"; then
	echo "FAIL visual: headless Chrome could not render the legacy shell fixture"
	exit 1
fi
if ! dump_theme shell modern 1280,1200 "$tmp/shell-modern.html"; then
	echo "FAIL visual: headless Chrome could not render the modern shell fixture"
	exit 1
fi
if ! dump_theme shell modern 1024,1200 "$tmp/shell-modern-1024.html"; then
	echo "FAIL visual: headless Chrome could not render the modern shell fixture at 1024px"
	exit 1
fi
if ! dump_theme shell modern 1280,1200 "$tmp/shell-modern-dropdown.html" "&dropdown=1"; then
	echo "FAIL visual: headless Chrome could not render the open language menu at 1280px"
	exit 1
fi
if ! dump_theme shell modern 1024,1200 "$tmp/shell-modern-1024-dropdown.html" "&dropdown=1"; then
	echo "FAIL visual: headless Chrome could not render the open language menu at 1024px"
	exit 1
fi
if ! dump_theme pages legacy 1280,1200 "$tmp/pages-legacy.html"; then
	echo "FAIL visual: headless Chrome could not render the legacy pages fixture"
	exit 1
fi
if ! dump_theme pages modern 1280,1200 "$tmp/pages-modern.html"; then
	echo "FAIL visual: headless Chrome could not render the modern pages fixture"
	exit 1
fi
if ! dump_theme shell modern 1280,1200 "$tmp/shell-light.html" "&variant=light"; then
	echo "FAIL visual: headless Chrome could not render the light shell fixture"
	exit 1
fi
if ! dump_theme shell modern 1024,1200 "$tmp/shell-light-1024.html" "&variant=light"; then
	echo "FAIL visual: headless Chrome could not render the light shell fixture at 1024px"
	exit 1
fi
if ! dump_theme pages modern 1280,1200 "$tmp/pages-light.html" "&variant=light"; then
	echo "FAIL visual: headless Chrome could not render the light pages fixture"
	exit 1
fi

# Screenshots are captured before the assertions so a failing check still
# leaves a legacy/modern pair to inspect.
if ! shoot_theme shell legacy 1280,1200 legacy-1280; then
	echo "FAIL visual: could not write the legacy screenshot"
	exit 1
fi
if ! shoot_theme shell modern 1280,1200 modern-1280; then
	echo "FAIL visual: could not write the modern screenshot"
	exit 1
fi
if ! shoot_theme shell modern 1024,1200 modern-1024; then
	echo "FAIL visual: could not write the modern 1024px screenshot"
	exit 1
fi
if ! shoot_theme shell modern 1280,1200 modern-dropdown-1280 "&dropdown=1"; then
	echo "FAIL visual: could not write the open language menu 1280px screenshot"
	exit 1
fi
if ! shoot_theme shell modern 1024,1200 modern-dropdown-1024 "&dropdown=1"; then
	echo "FAIL visual: could not write the open language menu 1024px screenshot"
	exit 1
fi
if ! shoot_theme pages legacy 1280,1200 pages-legacy-1280; then
	echo "FAIL visual: could not write the legacy pages screenshot"
	exit 1
fi
if ! shoot_theme pages modern 1280,1200 pages-modern-1280; then
	echo "FAIL visual: could not write the modern pages screenshot"
	exit 1
fi
if ! shoot_theme shell modern 1280,1200 light-1280 "&variant=light"; then
	echo "FAIL visual: could not write the light screenshot"
	exit 1
fi
if ! shoot_theme shell modern 1024,1200 light-1024 "&variant=light"; then
	echo "FAIL visual: could not write the light 1024px screenshot"
	exit 1
fi
if ! shoot_theme pages modern 1280,1200 pages-light-1280 "&variant=light"; then
	echo "FAIL visual: could not write the light pages screenshot"
	exit 1
fi

echo "INFO visual: screenshots:"
echo "INFO visual:   $ARTIFACTS/legacy-1280.png"
echo "INFO visual:   $ARTIFACTS/modern-1280.png"
echo "INFO visual:   $ARTIFACTS/modern-1024.png"
echo "INFO visual:   $ARTIFACTS/light-1280.png"
echo "INFO visual:   $ARTIFACTS/light-1024.png"
echo "INFO visual:   $ARTIFACTS/modern-dropdown-1280.png"
echo "INFO visual:   $ARTIFACTS/modern-dropdown-1024.png"
echo "INFO visual:   $ARTIFACTS/pages-legacy-1280.png"
echo "INFO visual:   $ARTIFACTS/pages-modern-1280.png"
echo "INFO visual:   $ARTIFACTS/pages-light-1280.png"

python3 - "$tmp/shell-legacy.html" "$tmp/shell-modern.html" \
	"$tmp/pages-legacy.html" "$tmp/pages-modern.html" "$tmp/shell-modern-1024.html" \
	"$tmp/shell-modern-dropdown.html" "$tmp/shell-modern-1024-dropdown.html" \
	"$tmp/shell-light.html" "$tmp/shell-light-1024.html" "$tmp/pages-light.html" <<'PY'
import html
import json
import re
import sys
from pathlib import Path

problems = []


def load(path):
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    match = re.search(r'<pre id="result"[^>]*>(.*?)</pre>', text, re.S)
    if not match:
        print(f"FAIL visual: no #result payload in {path}")
        sys.exit(1)
    payload = html.unescape(match.group(1))
    try:
        return json.loads(payload)
    except json.JSONDecodeError as error:
        print(f"FAIL visual: invalid #result JSON in {path}: {error}")
        sys.exit(1)


def expect(condition, message):
    if not condition:
        problems.append(message)


def parse_rgb(value):
    match = re.match(r"rgba?\(([^)]+)\)", value or "")
    if not match:
        raise ValueError(f"not an rgb() colour: {value!r}")
    parts = [part.strip() for part in match.group(1).split(",")]
    return [float(part) for part in parts[:3]], (float(parts[3]) if len(parts) > 3 else 1.0)


def luminance(channels):
    linear = []
    for channel in channels:
        channel = channel / 255.0
        linear.append(channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4)
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(foreground, background):
    fg, _ = parse_rgb(foreground)
    bg, _ = parse_rgb(background)
    light = max(luminance(fg), luminance(bg))
    dark = min(luminance(fg), luminance(bg))
    return (light + 0.05) / (dark + 0.05)


def background_of(entry):
    return (entry or {}).get("backgroundImage", "")


def mask_of(entry):
    entry = entry or {}
    return f"{entry.get('maskImage', '')} {entry.get('webkitMaskImage', '')}"


def rect_is_visible(entry):
    entry = entry or {}
    width = entry.get("width") or 0
    height = entry.get("height") or 0
    return width > 0 and height > 0


def is_transparent(value):
    try:
        _channels, alpha = parse_rgb(value)
    except ValueError:
        return True
    return alpha == 0


def differs(left, right):
    keys = ("backgroundColor", "backgroundImage", "borderRadius", "color")
    return any((left or {}).get(key) != (right or {}).get(key) for key in keys)


def brightness(value):
    """0-1 perceived brightness (mean sRGB channel).

    WCAG relative luminance under-reports saturated pastels: the legacy
    device-map #759bae reads as a light surface (brightness 0.58) but has a
    relative luminance of 0.30.  Surface light/dark checks use brightness;
    text readability still uses the WCAG contrast ratio below.
    """
    channels, _alpha = parse_rgb(value)
    return sum(channels) / 3.0 / 255.0


def entry_contrast(entry):
    entry = entry or {}
    background = entry.get("bg") or entry.get("backgroundColor") or ""
    try:
        return contrast_ratio(entry.get("color", ""), background)
    except ValueError:
        return None


def entry_brightness(entry):
    entry = entry or {}
    try:
        return brightness(entry.get("bg") or entry.get("backgroundColor") or "")
    except ValueError:
        return None


def colour_channels(entry):
    try:
        channels, _alpha = parse_rgb((entry or {}).get("color", ""))
    except ValueError:
        return None
    return channels


legacy = load(sys.argv[1])
modern = load(sys.argv[2])
pages_legacy = load(sys.argv[3])
pages_modern = load(sys.argv[4])
modern_1024 = load(sys.argv[5])
modern_dropdown = load(sys.argv[6])
modern_1024_dropdown = load(sys.argv[7])
light = load(sys.argv[8])
light_1024 = load(sys.argv[9])
pages_light = load(sys.argv[10])

# Legacy baseline must still be the shipped texture-based shell.
expect(legacy.get("theme") is None, "legacy fixture unexpectedly has data-webui-theme")
expect(
    "middown_bg.png" in background_of(legacy.get("content")),
    f"legacy .content background-image lost middown_bg.png: {background_of(legacy.get('content'))!r}",
)
expect(
    "title_bg.png" in background_of(legacy.get("banner")),
    f"legacy .banner1 background-image lost title_bg.png: {background_of(legacy.get('banner'))!r}",
)
expect(
    "icon_menues.png" in background_of(legacy.get("menuSetting")),
    f"legacy .menu_Setting background-image lost icon_menues.png: "
    f"{background_of(legacy.get('menuSetting'))!r}",
)
expect(
    background_of(legacy.get("iconCheck")) not in ("", "none"),
    f"legacy .icon_check has no background-image: {background_of(legacy.get('iconCheck'))!r}",
)

# Modern shell replaces the textures and repaints the surfaces.
expect(modern.get("theme") == "modern", "modern fixture is missing data-webui-theme=modern")
expect(
    background_of(modern.get("content")) == "none",
    f"modern .content still has a background-image: {background_of(modern.get('content'))!r}",
)
expect(
    background_of(modern.get("banner")) == "none",
    f"modern .banner1 still has a background-image: {background_of(modern.get('banner'))!r}",
)
expect(
    (modern.get("body") or {}).get("backgroundColor")
    != (legacy.get("body") or {}).get("backgroundColor"),
    "modern body background does not differ from legacy",
)
expect(
    (modern.get("formTableTd") or {}).get("backgroundColor")
    != (legacy.get("formTableTd") or {}).get("backgroundColor"),
    "modern .FormTable td background does not differ from legacy",
)
expect(
    (modern.get("inputOption") or {}).get("borderRadius") not in (None, "", "0px"),
    f"modern .input_option has no border radius: {(modern.get('inputOption') or {}).get('borderRadius')!r}",
)
expect(
    differs(modern.get("buttonGen"), legacy.get("buttonGen")),
    "modern .button_gen looks identical to legacy",
)
expect(
    "roboto" in ((modern.get("body") or {}).get("fontFamily") or "").lower(),
    f"modern body font-family does not include Roboto: {(modern.get('body') or {}).get('fontFamily')!r}",
)
expect(
    modern.get("fontsCheck") is True,
    f"modern fixture did not load Roboto via /fonts/: fontsCheck={modern.get('fontsCheck')!r}",
)

# Modern icons must be mask-based, inherit the text colour and stay visible.
modern_menu = modern.get("menuSetting") or {}
modern_menu_mask = mask_of(modern_menu)
expect(
    background_of(modern_menu) == "none",
    f"modern .menu_Setting still paints a sprite background: {background_of(modern_menu)!r}",
)
expect(
    "gear.svg" in modern_menu_mask,
    f"modern .menu_Setting mask does not reference gear.svg: {modern_menu_mask!r}",
)
expect(
    not is_transparent(modern_menu.get("backgroundColor", "")),
    f"modern .menu_Setting background-color is transparent: {modern_menu.get('backgroundColor')!r}",
)
expect(
    rect_is_visible(modern.get("menuSettingRect")),
    f"modern .menu_Setting has no rendered box: {modern.get('menuSettingRect')!r}",
)
expect(
    modern_menu_mask.strip() not in ("", "none"),
    "modern .menu_Setting has an empty mask-image",
)

modern_check = modern.get("iconCheck") or {}
modern_check_mask = mask_of(modern_check)
expect(
    background_of(modern_check) == "none",
    f"modern .icon_check still paints a sprite background: {background_of(modern_check)!r}",
)
expect(
    "check.svg" in modern_check_mask,
    f"modern .icon_check mask does not reference check.svg: {modern_check_mask!r}",
)
expect(
    not is_transparent(modern_check.get("backgroundColor", "")),
    f"modern .icon_check background-color is transparent: {modern_check.get('backgroundColor')!r}",
)
expect(
    rect_is_visible(modern.get("iconCheckRect")),
    f"modern .icon_check has no rendered box: {modern.get('iconCheckRect')!r}",
)

try:
    ratio = contrast_ratio(
        (modern.get("body") or {}).get("color", ""),
        (modern.get("body") or {}).get("backgroundColor", ""),
    )
except ValueError as error:
    problems.append(f"could not compute body contrast: {error}")
else:
    expect(ratio >= 4.5, f"modern body text contrast is {ratio:.2f}:1 (need >= 4.5:1)")

# ---------------------------------------------------------------- light
# Modern dark and light share data-webui-theme="modern"; data-webui-variant
# separates the palettes. The dark snapshot above must stay the shipped dark
# output, so the light pass is additive and only asserts the light tokens.
LIGHT_BG = "rgb(245, 247, 250)"
LIGHT_SURFACE = "rgb(255, 255, 255)"
LIGHT_SURFACE_ALT = "rgb(240, 242, 245)"
LIGHT_SURFACE_RAISED = "rgb(232, 235, 239)"
LIGHT_TEXT = "rgb(26, 26, 26)"
LIGHT_ACCENT_STRONG = "rgb(0, 81, 168)"
LIGHT_WARNING = "rgb(122, 91, 0)"

expect(
    modern.get("variant") == "dark",
    f"modern fixture variant is {modern.get('variant')!r}; expected 'dark'",
)
# Pin the shipped dark palette: the light token block must not leak into it.
expect(
    (modern.get("body") or {}).get("backgroundColor") == "rgb(11, 11, 11)"
    and (modern.get("body") or {}).get("color") == "rgb(255, 255, 255)",
    "modern dark body palette changed: "
    f"background={(modern.get('body') or {}).get('backgroundColor')!r} "
    f"colour={(modern.get('body') or {}).get('color')!r}",
)
expect(
    (modern.get("buttonGen") or {}).get("backgroundColor") == "rgb(0, 108, 225)"
    and (modern.get("buttonGen") or {}).get("color") == "rgb(255, 255, 255)",
    "modern dark .button_gen palette changed: "
    f"background={(modern.get('buttonGen') or {}).get('backgroundColor')!r} "
    f"colour={(modern.get('buttonGen') or {}).get('color')!r}",
)
expect(
    (modern.get("switchOff") or {}).get("backgroundColor") == "rgb(38, 38, 38)"
    and (modern.get("switchOn") or {}).get("backgroundColor") == "rgb(0, 108, 225)",
    "modern dark switch palette changed: "
    f"off={(modern.get('switchOff') or {}).get('backgroundColor')!r} "
    f"on={(modern.get('switchOn') or {}).get('backgroundColor')!r}",
)
expect(
    light.get("theme") == "modern" and light.get("variant") == "light",
    f"light fixture attributes are theme={light.get('theme')!r} "
    f"variant={light.get('variant')!r}; expected 'modern'/'light'",
)
expect(
    light_1024.get("variant") == "light",
    f"light@1024 variant is {light_1024.get('variant')!r}; expected 'light'",
)
expect(
    pages_light.get("theme") == "modern" and pages_light.get("variant") == "light",
    f"light pages attributes are theme={pages_light.get('theme')!r} "
    f"variant={pages_light.get('variant')!r}; expected 'modern'/'light'",
)

expect(
    (light.get("body") or {}).get("backgroundColor") == LIGHT_BG,
    f"light body background is {(light.get('body') or {}).get('backgroundColor')!r}; "
    f"expected {LIGHT_BG}",
)
expect(
    (light.get("body") or {}).get("color") == LIGHT_TEXT,
    f"light body colour is {(light.get('body') or {}).get('color')!r}; expected {LIGHT_TEXT}",
)
expect(
    (light.get("body") or {}).get("backgroundColor")
    != (modern.get("body") or {}).get("backgroundColor"),
    "light body background did not change from the dark palette",
)
expect(
    (light.get("banner") or {}).get("backgroundColor") == LIGHT_SURFACE,
    f"light .banner1 background is {(light.get('banner') or {}).get('backgroundColor')!r}; "
    f"expected {LIGHT_SURFACE}",
)
# asustitle.png is white-on-transparent; the light rule must invert it to black
# while dark mode keeps the shipped white logo.
_light_logo = light.get("bannerLogo") or {}
_light_logo_rect = light.get("asusLogoRect") or {}
expect(
    _light_logo.get("filter") == "brightness(0)",
    "light banner logo filter is "
    f"{_light_logo.get('filter')!r}; expected brightness(0) so the white ASUS "
    "title stays visible on the white surface",
)
expect(
    (_light_logo_rect.get("width") or 0) > 0
    and abs((_light_logo_rect.get("height") or 0) - 36) <= 1,
    f"light banner logo is not a rendered 36px title: {_light_logo_rect!r}",
)
expect(
    (modern.get("bannerLogo") or {}).get("filter") == "none",
    "dark banner logo filter changed: "
    f"{(modern.get('bannerLogo') or {}).get('filter')!r}",
)
try:
    light_ratio = contrast_ratio(
        (light.get("body") or {}).get("color", ""),
        (light.get("body") or {}).get("backgroundColor", ""),
    )
except ValueError as error:
    problems.append(f"could not compute light body contrast: {error}")
else:
    expect(light_ratio >= 4.5, f"light body text contrast is {light_ratio:.2f}:1 (need >= 4.5:1)")

_form_ratio = entry_contrast(light.get("formTableTd"))
expect(
    (light.get("formTableTd") or {}).get("backgroundColor") == LIGHT_SURFACE,
    "light .FormTable td background is not the white surface: "
    f"{(light.get('formTableTd') or {}).get('backgroundColor')!r}",
)
expect(
    _form_ratio is not None and _form_ratio >= 4.5,
    f"light .FormTable td text contrast is {_form_ratio!r} (need >= 4.5:1)",
)
expect(
    (light.get("formTableTh") or {}).get("backgroundColor") == LIGHT_SURFACE_ALT,
    "light .FormTable th background is not the surface-alt token: "
    f"{(light.get('formTableTh') or {}).get('backgroundColor')!r}",
)

# Light switch, title, muted, warning and button text.
expect(
    (light.get("switchOff") or {}).get("backgroundColor") == LIGHT_SURFACE_RAISED
    and (light.get("switchOn") or {}).get("backgroundColor") == LIGHT_ACCENT_STRONG,
    "light switch palette is not surface-raised/accent-strong: "
    f"off={(light.get('switchOff') or {}).get('backgroundColor')!r} "
    f"on={(light.get('switchOn') or {}).get('backgroundColor')!r}",
)
_off_transform = (light.get("switchOffKnob") or {}).get("transform") or ""
_on_transform = (light.get("switchOnKnob") or {}).get("transform") or ""
expect(
    "24" not in _off_transform and "24" in _on_transform,
    f"light switch knob transform is off={_off_transform!r} "
    f"on={_on_transform!r}; expected the on knob to translate 24px",
)
expect(
    (light.get("warning") or {}).get("color") == LIGHT_WARNING,
    f"light warning text colour is {(light.get('warning') or {}).get('color')!r}; "
    f"expected {LIGHT_WARNING}",
)
for _key, _label in (
    ("body", "body"),
    ("formTitle", "title"),
    ("formfontdesc", "muted"),
    ("warning", "warning"),
    ("buttonGen", "button"),
):
    _ratio = entry_contrast(light.get(_key))
    expect(
        _ratio is not None and _ratio >= 4.5,
        f"light {_label} text contrast is {_ratio!r} (need >= 4.5:1)",
    )

_button = light.get("buttonGen") or {}
expect(
    _button.get("backgroundColor") == LIGHT_ACCENT_STRONG,
    f"light .button_gen background is {_button.get('backgroundColor')!r}; "
    f"expected {LIGHT_ACCENT_STRONG}",
)
expect(
    _button.get("color") == LIGHT_SURFACE,
    f"light .button_gen text is {_button.get('color')!r}; expected the on-accent white",
)
_light_button_ratio = entry_contrast(_button)
expect(
    _light_button_ratio is not None and _light_button_ratio >= 4.5,
    f"light .button_gen text contrast is {_light_button_ratio!r} (need >= 4.5:1)",
)
expect(
    (light.get("menuSetting") or {}).get("backgroundColor") == LIGHT_SURFACE,
    "light active-menu icon is not the on-accent white: "
    f"{(light.get('menuSetting') or {}).get('backgroundColor')!r}",
)

scroll_width = modern.get("scrollWidth")
inner_width = modern.get("innerWidth")
expect(
    isinstance(scroll_width, int) and isinstance(inner_width, int),
    "modern fixture did not report scrollWidth/innerWidth",
)
if isinstance(scroll_width, int) and isinstance(inner_width, int):
    expect(
        scroll_width <= inner_width + 1,
        f"modern shell overflows at 1280px: scrollWidth={scroll_width} innerWidth={inner_width}",
    )

# ---------------------------------------------------------------- banner
# state.js show_menu() builds the banner from an ASUS title image, a centered
# model-name wrapper, the Merlin logo, two .titlebtn links and the language
# list.  Legacy positions it with floats/negative offsets and an absolutely
# positioned language menu; modern must fit all of it in one 54px flex row
# without clipping or overlapping, at both supported desktop widths.


def visible_banner_children(data):
    banner = (data or {}).get("bannerData") or {}
    result = []
    for child in banner.get("children") or []:
        rect = child.get("rect") or {}
        if (rect.get("width") or 0) <= 0 or (rect.get("height") or 0) <= 0:
            continue
        if child.get("display") == "none" or child.get("visibility") == "hidden":
            continue
        result.append(child)
    return banner, result


def check_banner_layout(data, label):
    banner, children = visible_banner_children(data)
    rect = (banner or {}).get("rect")
    if not banner or not rect:
        problems.append(f"{label} banner metrics are missing from the fixture report")
        return
    height = rect.get("height") or 0
    expect(
        abs(height - 54) <= 1,
        f"{label} banner height is {height}px (expected 54px +/- 1px)",
    )
    expect(
        banner.get("overflow") == "visible",
        f"{label} banner overflow is {banner.get('overflow')!r}; expected 'visible' so the "
        "open language menu can escape the 54px bar",
    )
    asus_logo = data.get("asusLogoRect") or {}
    merlin_logo = data.get("merlinLogoRect") or {}
    title_buttons = data.get("titleBtnRects") or []
    expect(
        abs((asus_logo.get("height") or 0) - 36) <= 1,
        f"{label} ASUS logo height is {asus_logo.get('height')!r}; expected 36px +/- 1px",
    )
    expect(
        abs((merlin_logo.get("height") or 0) - 40) <= 1,
        f"{label} Merlin logo height is {merlin_logo.get('height')!r}; expected 40px +/- 1px",
    )
    expect(
        len(title_buttons) >= 2,
        f"{label} banner has {len(title_buttons)} .titlebtn elements; expected 2",
    )
    for index, button in enumerate(title_buttons):
        expect(
            abs((button.get("height") or 0) - 34) <= 1,
            f"{label} .titlebtn[{index}] height is {button.get('height')!r}; "
            "expected 34px +/- 1px",
        )
    model_name = data.get("modelName") or {}
    expect(
        model_name.get("float") == "none",
        f"{label} #modelName_top still floats: float={model_name.get('float')!r}",
    )
    expect(
        model_name.get("textOverflow") == "ellipsis"
        and model_name.get("whiteSpace") == "nowrap"
        and model_name.get("overflow") == "hidden",
        f"{label} #modelName_top does not ellipsis long names: "
        f"text-overflow={model_name.get('textOverflow')!r} "
        f"white-space={model_name.get('whiteSpace')!r} "
        f"overflow={model_name.get('overflow')!r}",
    )
    navigation = data.get("navigation") or {}
    expect(
        navigation.get("position") == "relative",
        f"{label} language .navigation is not a relative flex item: "
        f"position={navigation.get('position')!r}",
    )
    expect(
        navigation.get("zIndex") == "80",
        f"{label} language .navigation lost its z-index:80 stacking context: "
        f"z-index={navigation.get('zIndex')!r}",
    )
    expect(
        len(children) >= 6,
        f"{label} banner has {len(children)} visible direct children; expected the ASUS "
        "image, model wrapper, Merlin logo, two buttons and the language list",
    )
    for child in children:
        crect = child["rect"]
        if (
            crect["left"] < rect["left"] - 1
            or crect["right"] > rect["right"] + 1
            or crect["top"] < rect["top"] - 1
            or crect["bottom"] > rect["bottom"] + 1
        ):
            problems.append(
                f"{label} banner child <{child['tag']}> ({child['className']!r}) escapes the "
                f"banner bounds: child={crect} banner={rect}"
            )
    for index, left in enumerate(children):
        for right in children[index + 1 :]:
            a = left["rect"]
            b = right["rect"]
            overlap_x = min(a["right"], b["right"]) - max(a["left"], b["left"])
            overlap_y = min(a["bottom"], b["bottom"]) - max(a["top"], b["top"])
            if overlap_x > 1 and overlap_y > 1:
                problems.append(
                    f"{label} banner children overlap: <{left['tag']}> ({left['className']!r}) "
                    f"and <{right['tag']}> ({right['className']!r}) share "
                    f"{overlap_x:.1f}x{overlap_y:.1f}px"
                )


def check_dropdown(closed_data, open_data, label):
    closed_nav = (closed_data or {}).get("navigationRect") or {}
    open_nav = (open_data or {}).get("navigationRect") or {}
    closed_top = closed_nav.get("top")
    open_top = open_nav.get("top")
    expect(
        isinstance(closed_top, (int, float))
        and isinstance(open_top, (int, float))
        and abs(open_top - closed_top) <= 1,
        f"{label} language navigation moved when the dropdown opened: "
        f"closed top={closed_top!r} open top={open_top!r} (allowed 1px)",
    )

    banner_rect = ((open_data or {}).get("bannerData") or {}).get("rect") or {}
    banner_bottom = banner_rect.get("bottom")
    visible = []
    for dd in (open_data or {}).get("languageMenu") or []:
        rect = dd.get("rect") or {}
        if dd.get("display") in (None, "none") or dd.get("visibility") == "hidden":
            continue
        if (rect.get("width") or 0) <= 0 or (rect.get("height") or 0) <= 0:
            continue
        visible.append(dd)
    expect(
        len(visible) >= 1,
        f"{label} open language menu has no visible <dd> entries",
    )
    if isinstance(banner_bottom, (int, float)):
        below = [
            dd
            for dd in visible
            if (dd.get("rect") or {}).get("bottom", 0) > banner_bottom + 1
        ]
        expect(
            len(below) >= 1,
            f"{label} open language menu stays inside the 54px banner: "
            f"banner bottom={banner_bottom!r} menu={[dd.get('rect') for dd in visible]!r}",
        )

    hit = (open_data or {}).get("hitTest") or {}
    expect(
        hit.get("hitInsideDd") is True,
        f"{label} elementFromPoint did not hit the open <dd>: {hit!r}",
    )
    expect(
        hit.get("hitInsideStatusBar") is not True,
        f"{label} status bar paints above the open language menu: {hit!r}",
    )
    if isinstance(banner_bottom, (int, float)):
        point = hit.get("point") or {}
        expect(
            (point.get("y") or 0) > banner_bottom,
            f"{label} dropdown hit-test point is not below the banner: {hit!r}",
        )


check_banner_layout(modern, "modern")
check_banner_layout(modern_1024, "modern@1024")
check_dropdown(modern, modern_dropdown, "modern@1280")
check_dropdown(modern_1024, modern_1024_dropdown, "modern@1024")
expect(
    "title_bg.png" in background_of(legacy.get("banner")),
    "legacy banner lost the title_bg.png branding image",
)
expect(
    "title_bg.png" not in background_of(modern.get("banner")),
    f"modern banner still paints title_bg.png: {background_of(modern.get('banner'))!r}",
)
scroll_1024 = modern_1024.get("scrollWidth")
inner_1024 = modern_1024.get("innerWidth")
expect(
    isinstance(scroll_1024, int) and isinstance(inner_1024, int),
    "modern@1024 fixture did not report scrollWidth/innerWidth",
)
if isinstance(scroll_1024, int) and isinstance(inner_1024, int):
    expect(
        scroll_1024 <= inner_1024 + 1,
        f"modern@1024 overflows: scrollWidth={scroll_1024} innerWidth={inner_1024}",
    )

# --------------------------------------------------------------- pages.html
# The legacy device-map.css cascade is still the light pastel table styling.
expect(pages_legacy.get("theme") is None, "legacy pages fixture unexpectedly has data-webui-theme")
for _key, _label in (
    ("tbg", ".tbg"),
    ("topMessage", ".top-messgae"),
    ("title1", ".title1"),
):
    _value = entry_brightness(pages_legacy.get(_key))
    expect(
        _value is not None and _value > 0.4,
        f"legacy {_label} background is not light: brightness={_value!r}",
    )
expect(
    "title-bg.gif" in background_of(pages_legacy.get("title1")),
    f"legacy .title1 lost title-bg.gif: {background_of(pages_legacy.get('title1'))!r}",
)

# Modern repaints every light device-map surface on a dark background.
expect(pages_modern.get("theme") == "modern", "modern pages fixture is missing data-webui-theme=modern")
for _key, _label in (
    ("tbg", ".tbg"),
    ("tbg1", ".tbg1"),
    ("tbg2", ".tbg2"),
    ("tbg3", ".tbg3"),
    ("topMessage", ".top-messgae"),
    ("title1", ".title1"),
    ("status", ".status"),
):
    _value = entry_brightness(pages_modern.get(_key))
    expect(
        _value is not None and _value < 0.35,
        f"modern {_label} background is not dark: brightness={_value!r}",
    )
expect(
    background_of(pages_modern.get("title1")) == "none",
    f"modern .title1 still paints title-bg.gif: {background_of(pages_modern.get('title1'))!r}",
)
expect(
    pages_legacy.get("themeSelectValue") == "legacy"
    and pages_modern.get("themeSelectValue") == "wrt6-dark",
    "pages theme select is not legacy/wrt6-dark: "
    f"legacy={pages_legacy.get('themeSelectValue')!r} "
    f"modern={pages_modern.get('themeSelectValue')!r}",
)
expect(
    (pages_modern.get("nmCard") or {}).get("backgroundColor") == "rgb(68, 79, 83)",
    "modern Network Map card is no longer the legacy #444f53 fill: "
    f"{(pages_modern.get('nmCard') or {}).get('backgroundColor')!r}",
)
expect(
    (pages_modern.get("popup") or {}).get("backgroundColor") == "rgb(43, 55, 59)"
    and (pages_modern.get("popupCardText") or {}).get("color") == "rgb(255, 255, 255)",
    "modern device-map popup palette changed: "
    f"background={(pages_modern.get('popup') or {}).get('backgroundColor')!r} "
    f"text={(pages_modern.get('popupCardText') or {}).get('color')!r}",
)

# Normal text must reach WCAG AA on its real (effective) background.
for _key, _label in (
    ("tbg", ".tbg"),
    ("tbg1", ".tbg1"),
    ("topMessage", ".top-messgae"),
    ("title1", ".title1"),
    ("status", ".status"),
    ("text", ".text"),
    ("blockBg", ".block_bg"),
    ("formTable", ".FormTable"),
):
    _ratio = entry_contrast(pages_modern.get(_key))
    expect(
        _ratio is not None and _ratio >= 4.5,
        f"modern {_label} text contrast is {_ratio!r} (need >= 4.5:1)",
    )

# Green/red status text stays semantic and legible (AA large threshold).
for _key, _label in (("tbg2", ".tbg2"), ("tbg3", ".tbg3")):
    _ratio = entry_contrast(pages_modern.get(_key))
    expect(
        _ratio is not None and _ratio >= 3.5,
        f"modern {_label} status contrast is {_ratio!r} (need >= 3.5:1)",
    )
_green = colour_channels(pages_modern.get("tbg2"))
expect(
    _green is not None and _green[1] == max(_green) and max(_green) - min(_green) >= 40,
    f"modern .tbg2 is no longer green: {_green!r}",
)
_red = colour_channels(pages_modern.get("tbg3"))
expect(
    _red is not None and _red[0] == max(_red) and max(_red) - min(_red) >= 40,
    f"modern .tbg3 is no longer red: {_red!r}",
)

# The legacy light .input/.button controls are replaced and readable.
for _key, _label in (("input", ".input"), ("button", ".button")):
    expect(
        differs(pages_modern.get(_key), pages_legacy.get(_key)),
        f"modern {_label} looks identical to legacy",
    )
    _ratio = entry_contrast(pages_modern.get(_key))
    expect(
        _ratio is not None and _ratio >= 4.5,
        f"modern {_label} text contrast is {_ratio!r} (need >= 4.5:1)",
    )

# Network Map / AiMesh band chip: legacy is the bright cyan block.
_band_legacy = entry_brightness(pages_legacy.get("bandBlock"))
expect(
    _band_legacy is not None and _band_legacy > 0.5,
    f"legacy .band_block is not the bright cyan chip: brightness={_band_legacy!r}",
)
# Modern turns it into a dark chip with an accent ring, readable inner label
# even though the page JS writes style="color:#000" on the span.
_band_modern = entry_brightness(pages_modern.get("bandBlock"))
expect(
    _band_modern is not None and _band_modern < 0.35,
    f"modern .band_block is not dark: brightness={_band_modern!r}",
)
expect(
    differs(pages_modern.get("bandBlock"), pages_legacy.get("bandBlock")),
    "modern .band_block looks identical to legacy",
)
_band_ratio = entry_contrast(pages_modern.get("bandBlockText"))
expect(
    _band_ratio is not None and _band_ratio >= 4.5,
    f"modern .band_block text contrast is {_band_ratio!r} (need >= 4.5:1)",
)

# Network Map disk icons: index.asp writes inline sprite backgrounds, so only
# !important can win. The ring_USBdisk_* wrappers must keep their legacy
# white_04.gif and must never be masked. M.2 disks use .iconM2.
for _key, _sprite in (
    ("networkInternet", "map-iconInternet.png"),
    ("networkUsb", "USB_2.png"),
    ("networkM2", "M2.png"),
):
    expect(
        _sprite in background_of(pages_legacy.get(_key)),
        f"legacy {_key} lost its sprite background {_sprite!r}: "
        f"{background_of(pages_legacy.get(_key))!r}",
    )
for _key, _label in (
    ("networkUsbRing", "USB ring"),
    ("networkM2Ring", "M2 ring"),
):
    expect(
        "white_04.gif" in background_of(pages_legacy.get(_key)),
        f"legacy {_label} lost white_04.gif: "
        f"{background_of(pages_legacy.get(_key))!r}",
    )
    expect(
        "url(" not in mask_of(pages_legacy.get(_key)),
        f"legacy {_label} is unexpectedly masked: {mask_of(pages_legacy.get(_key))!r}",
    )

for _key, _label, _mask in (
    ("networkInternet", "Network Map internet", "wan.svg"),
    ("networkUsb", "USB disk", "usb.svg"),
    ("networkM2", "M.2 disk", "usb.svg"),
):
    _entry = pages_modern.get(_key) or {}
    expect(
        background_of(_entry) == "none",
        f"modern {_label} still paints an inline sprite background: "
        f"{background_of(_entry)!r}",
    )
    expect(
        _mask in mask_of(_entry),
        f"modern {_label} mask does not reference {_mask}: {mask_of(_entry)!r}",
    )
    try:
        _channels, _alpha = parse_rgb(_entry.get("backgroundColor", ""))
    except ValueError:
        _channels = None
    expect(
        _channels == [97.0, 173.0, 255.0],
        f"modern {_label} background is not the accent: "
        f"{_entry.get('backgroundColor')!r}",
    )

for _key, _label in (
    ("networkUsbRing", "USB ring"),
    ("networkM2Ring", "M2 ring"),
):
    _entry = pages_modern.get(_key) or {}
    expect(
        "white_04.gif" in background_of(_entry),
        f"modern {_label} lost its legacy white_04.gif: "
        f"{background_of(_entry)!r}",
    )
    expect(
        "url(" not in mask_of(_entry),
        f"modern {_label} must not be masked: {mask_of(_entry)!r}",
    )

# Disabled AiMesh keeps its grey mask, not the accent of the shared group.
_legacy_amesh = pages_legacy.get("networkAmeshDis") or {}
expect(
    "Amesh_button_dark.png" in background_of(_legacy_amesh),
    "legacy .iconAMesh_dis lost its Amesh_button_dark.png sprite: "
    f"{background_of(_legacy_amesh)!r}",
)
expect(
    "url(" not in mask_of(_legacy_amesh),
    f"legacy .iconAMesh_dis is unexpectedly masked: {mask_of(_legacy_amesh)!r}",
)
_modern_amesh = pages_modern.get("networkAmeshDis") or {}
expect(
    background_of(_modern_amesh) == "none",
    "modern .iconAMesh_dis still paints the legacy sprite: "
    f"{background_of(_modern_amesh)!r}",
)
expect(
    "aimesh.svg" in mask_of(_modern_amesh),
    "modern .iconAMesh_dis mask does not reference aimesh.svg: "
    f"{mask_of(_modern_amesh)!r}",
)
try:
    _channels, _alpha = parse_rgb(_modern_amesh.get("backgroundColor", ""))
except ValueError:
    _channels = None
expect(
    _channels == [179.0, 179.0, 179.0],
    "modern .iconAMesh_dis background is not the muted grey: "
    f"{_modern_amesh.get('backgroundColor')!r}",
)

# AiProtection weakness card: legacy light-grey table, modern dark card.
_weak_legacy = entry_brightness(pages_legacy.get("weakness"))
expect(
    _weak_legacy is not None and _weak_legacy > 0.6,
    f"legacy .weakness_status lost its light-grey card: brightness={_weak_legacy!r}",
)
_weak_modern = entry_brightness(pages_modern.get("weakness"))
expect(
    _weak_modern is not None and _weak_modern < 0.35,
    f"modern .weakness_status is not dark: brightness={_weak_modern!r}",
)
expect(
    differs(pages_modern.get("weakness"), pages_legacy.get("weakness")),
    "modern .weakness_status looks identical to legacy",
)
for _key, _label in (
    ("weaknessTh", ".weakness_status th"),
    ("weaknessTd", ".weakness_status td"),
):
    _ratio = entry_contrast(pages_modern.get(_key))
    expect(
        _ratio is not None and _ratio >= 4.5,
        f"modern {_label} text contrast is {_ratio!r} (need >= 4.5:1)",
    )
for _key, _label in (
    ("statusNo", ".status_no"),
    ("statusNoRisk", ".status_no_risk"),
    ("statusYes", ".status_yes"),
):
    _ratio = entry_contrast(pages_modern.get(_key))
    expect(
        _ratio is not None and _ratio >= 4.5,
        f"modern {_label} pill text contrast is {_ratio!r} (need >= 4.5:1)",
    )

# The System theme row and its description are rendered and readable.
expect(
    rect_is_visible(pages_modern.get("themeRow")),
    f"modern #webui_theme_mode_tr is not visible: {(pages_modern.get('themeRow') or {}).get('width')!r}"
    f"x{(pages_modern.get('themeRow') or {}).get('height')!r}",
)
expect(
    rect_is_visible(pages_modern.get("themeSelect")),
    f"modern #webui_theme_mode has no rendered box: {(pages_modern.get('themeSelect') or {}).get('width')!r}"
    f"x{(pages_modern.get('themeSelect') or {}).get('height')!r}",
)
_formfont_ratio = entry_contrast(pages_modern.get("formfontdesc"))
expect(
    _formfont_ratio is not None and _formfont_ratio >= 4.5,
    f"modern .formfontdesc contrast is {_formfont_ratio!r} (need >= 4.5:1)",
)
expect(
    differs(pages_modern.get("buttonGen"), pages_legacy.get("buttonGen")),
    "modern pages .button_gen looks identical to legacy",
)
_button_ratio = entry_contrast(pages_modern.get("buttonGen"))
expect(
    _button_ratio is not None and _button_ratio >= 4.5,
    f"modern pages .button_gen text contrast is {_button_ratio!r} (need >= 4.5:1)",
)

# Light pages reuse the same modern rules with the light token block. The
# surfaces must turn light again and keep WCAG AA text contrast.
for _key, _label in (
    ("tbg", ".tbg"),
    ("tbg1", ".tbg1"),
    ("topMessage", ".top-messgae"),
    ("title1", ".title1"),
    ("status", ".status"),
):
    _value = entry_brightness(pages_light.get(_key))
    expect(
        _value is not None and _value > 0.6,
        f"light {_label} background is not light: brightness={_value!r}",
    )
expect(
    background_of(pages_light.get("title1")) == "none",
    f"light .title1 still paints title-bg.gif: "
    f"{background_of(pages_light.get('title1'))!r}",
)
expect(
    pages_light.get("themeSelectValue") == "wrt6",
    f"light theme select is {pages_light.get('themeSelectValue')!r}; "
    "expected the Asuswrt 6 (wrt6) option",
)
# Network Map centre card: the presentational #444f53 cell must repaint light.
expect(
    (pages_light.get("nmCard") or {}).get("backgroundColor") == LIGHT_SURFACE_ALT,
    "light Network Map card background is not surface-alt: "
    f"{(pages_light.get('nmCard') or {}).get('backgroundColor')!r}",
)
expect(
    (pages_light.get("nmCardText") or {}).get("color") == LIGHT_TEXT,
    "light Network Map card text is not the body colour: "
    f"{(pages_light.get('nmCardText') or {}).get('color')!r}",
)
_nm_ratio = entry_contrast(pages_light.get("nmCardText"))
expect(
    _nm_ratio is not None and _nm_ratio >= 4.5,
    f"light Network Map card text contrast is {_nm_ratio!r} (need >= 4.5:1)",
)
# The legacy white_04.gif tile is replaced by a CSS accent ring; the nested
# icon stays a separate mask and is not inverted.
for _key, _label in (
    ("networkUsbRing", "USB ring"),
    ("networkM2Ring", "M2 ring"),
):
    _entry = pages_light.get(_key) or {}
    expect(
        background_of(_entry) == "none",
        f"light {_label} still paints the legacy white_04.gif tile: "
        f"{background_of(_entry)!r}",
    )
    expect(
        "inset" in (_entry.get("boxShadow") or ""),
        f"light {_label} has no inset accent ring: {_entry.get('boxShadow')!r}",
    )
    expect(
        "url(" not in mask_of(_entry),
        f"light {_label} must not be masked: {mask_of(_entry)!r}",
    )

# Device-map client popups: surfaces, chips and inline white text.
for _key, _label, _expected in (
    ("popup", "client popup", LIGHT_SURFACE),
    ("popupCardTd", "client card cell", LIGHT_SURFACE),
    ("usericonsPopup", "upload-icons popup", LIGHT_SURFACE),
    ("popupPreviewIcon", "client preview icon", LIGHT_SURFACE_RAISED),
):
    expect(
        (pages_light.get(_key) or {}).get("backgroundColor") == _expected,
        f"light {_label} background is not {_expected}: "
        f"{(pages_light.get(_key) or {}).get('backgroundColor')!r}",
    )
for _key, _label in (
    ("popupCardText", "popup card"),
    ("popupStateText", "popup state"),
    ("popupChangeIcon", "popup change-icon"),
):
    _entry = pages_light.get(_key) or {}
    expect(
        _entry.get("color") == LIGHT_TEXT,
        f"light {_label} text is not the body colour: {_entry.get('color')!r}",
    )
    _ratio = entry_contrast(_entry)
    expect(
        _ratio is not None and _ratio >= 4.5,
        f"light {_label} text contrast is {_ratio!r} (need >= 4.5:1)",
    )
for _key, _label in (
    ("popupMethodTag", "popup method chip"),
    ("viewListMethodTag", "view-list method chip"),
):
    _entry = pages_light.get(_key) or {}
    expect(
        _entry.get("backgroundColor") == LIGHT_SURFACE_RAISED,
        f"light {_label} background is not the raised surface: "
        f"{_entry.get('backgroundColor')!r}",
    )
    expect(
        _entry.get("color") == LIGHT_TEXT,
        f"light {_label} text is not the body colour: {_entry.get('color')!r}",
    )
    _ratio = entry_contrast(_entry)
    expect(
        _ratio is not None and _ratio >= 4.5,
        f"light {_label} text contrast is {_ratio!r} (need >= 4.5:1)",
    )
for _key, _label in (
    ("clientDropdown", "client dropdown"),
    ("clientDropdownRow", "client dropdown row"),
    ("clientDropdownLink", "client dropdown link"),
):
    _entry = pages_light.get(_key) or {}
    expect(
        _entry.get("backgroundColor") == LIGHT_SURFACE,
        f"light {_label} background is not the white surface: "
        f"{_entry.get('backgroundColor')!r}",
    )
    expect(
        _entry.get("color") == LIGHT_TEXT,
        f"light {_label} text is not the body colour: {_entry.get('color')!r}",
    )
    _ratio = entry_contrast(_entry)
    expect(
        _ratio is not None and _ratio >= 4.5,
        f"light {_label} text contrast is {_ratio!r} (need >= 4.5:1)",
    )
_dropdown_expand = pages_light.get("clientDropdownExpand") or {}
expect(
    _dropdown_expand.get("color") == "rgb(92, 92, 92)",
    "light client dropdown expand text is not the muted token: "
    f"{_dropdown_expand.get('color')!r}",
)
_dropdown_ratio = entry_contrast(_dropdown_expand)
expect(
    _dropdown_ratio is not None and _dropdown_ratio >= 4.5,
    f"light client dropdown expand contrast is {_dropdown_ratio!r} "
    "(need >= 4.5:1)",
)
for _key, _label in (
    ("tbg1", ".tbg1"),
    ("topMessage", ".top-messgae"),
    ("title1", ".title1"),
    ("status", ".status"),
    ("text", ".text"),
    ("blockBg", ".block_bg"),
    ("formTable", ".FormTable"),
):
    _ratio = entry_contrast(pages_light.get(_key))
    expect(
        _ratio is not None and _ratio >= 4.5,
        f"light {_label} text contrast is {_ratio!r} (need >= 4.5:1)",
    )
_button_light_ratio = entry_contrast(pages_light.get("buttonGen"))
expect(
    _button_light_ratio is not None and _button_light_ratio >= 4.5,
    f"light pages .button_gen text contrast is {_button_light_ratio!r} (need >= 4.5:1)",
)

# Status colours need >= 3.5:1 on the light row surfaces and stay semantic.
for _key, _label in (("tbg2", ".tbg2"), ("tbg3", ".tbg3")):
    _ratio = entry_contrast(pages_light.get(_key))
    expect(
        _ratio is not None and _ratio >= 3.5,
        f"light {_label} status contrast is {_ratio!r} (need >= 3.5:1)",
    )
_green_light = colour_channels(pages_light.get("tbg2"))
expect(
    _green_light is not None
    and _green_light[1] == max(_green_light)
    and max(_green_light) - min(_green_light) >= 40,
    f"light .tbg2 is no longer green: {_green_light!r}",
)
_red_light = colour_channels(pages_light.get("tbg3"))
expect(
    _red_light is not None
    and _red_light[0] == max(_red_light)
    and max(_red_light) - min(_red_light) >= 40,
    f"light .tbg3 is no longer red: {_red_light!r}",
)

pages_scroll = pages_modern.get("scrollWidth")
pages_inner = pages_modern.get("innerWidth")
expect(
    isinstance(pages_scroll, int) and isinstance(pages_inner, int),
    "modern pages fixture did not report scrollWidth/innerWidth",
)
if isinstance(pages_scroll, int) and isinstance(pages_inner, int):
    expect(
        pages_scroll <= pages_inner + 1,
        f"modern pages overflow at 1280px: scrollWidth={pages_scroll} innerWidth={pages_inner}",
    )

for _label, _data in (("light", light), ("light@1024", light_1024), ("light pages", pages_light)):
    _scroll = _data.get("scrollWidth")
    _inner = _data.get("innerWidth")
    expect(
        isinstance(_scroll, int) and isinstance(_inner, int),
        f"{_label} fixture did not report scrollWidth/innerWidth",
    )
    if isinstance(_scroll, int) and isinstance(_inner, int):
        expect(
            _scroll <= _inner + 1,
            f"{_label} fixture overflows: scrollWidth={_scroll} innerWidth={_inner}",
        )

if problems:
    for problem in problems:
        print(f"FAIL visual: {problem}")
    sys.exit(1)

pages_ratio = entry_contrast(pages_modern.get("tbg1")) or 0.0
print(
    "PASS visual: legacy textures intact; modern shell flat, dark, readable "
    f"({ratio:.1f}:1 body contrast), light variant uses the light token palette "
    f"({light_ratio:.1f}:1 body contrast, white on-accent button text), "
    "Roboto loaded from /fonts/, "
    "text-coloured mask icons render (menu gear, status check), "
    "banner fits its 54px bar with no child overlap at 1280px and 1024px "
    "(legacy keeps title_bg.png), open language menu stays anchored below the "
    "bar and paints above the status bar, "
    "device-map pages dark/readable "
    f"(green/red status kept, .tbg1 {pages_ratio:.1f}:1), light pages "
    "light/readable, theme row and Asuswrt 6 (wrt6) option visible, "
    "Network Map USB/M.2 icons masked over inline sprites, dark rings keep "
    "white_04.gif and light rings use the accent ring, the light Network Map "
    "card, popup surfaces/text, IP-method chips, dropdown text and "
    ".tbg2/.tbg3 status contrast pass, warning/switch/text contrast pass, "
    "disabled AiMesh stays grey, no horizontal overflow at 1280px or 1024px"
)
PY
status=$?

if [ "$status" -ne 0 ]; then
	exit "$status"
fi
