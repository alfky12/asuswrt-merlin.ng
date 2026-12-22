# Web UI local preview

Serve the real `release/src/router/www` files in a desktop browser with mock
router state, without building firmware or flashing a device.

The router's `httpd` evaluates `<% ... %>` expressions and replaces
`<#Dictionary#>` keys at request time. This tool does the same on the fly, so
CSS, JavaScript and page markup changes show up on the next page load. It is
aimed at visual work (including the Legacy/Asuswrt 6 theme) and page-level smoke
tests, not at emulating router behaviour.

## Quick start

```sh
python3 tools/webui-preview/preview.py
```

Open <http://127.0.0.1:8099/__preview/>.

```sh
# Start on a specific build/appearance
# (legacy, wrt6, wrt6-dark; modern/modern-light are retired aliases)
python3 tools/webui-preview/preview.py --profile tuf-ax5400 --theme wrt6

# Listen on all interfaces so another device on the LAN can reach the preview
python3 tools/webui-preview/preview.py --expose

# List the available profiles
python3 tools/webui-preview/preview.py --list-profiles

# Render every page/script and check the served JavaScript syntax
python3 tools/webui-preview/preview.py --audit

# Capture real pages with headless Chrome
python3 tools/webui-preview/preview.py --shot /index.asp /Advanced_System_Content.asp

# Render pages and print one JSON report per page
python3 tools/webui-preview/preview.py --profile rt-ax82u --theme wrt6 \
  --probe --selector ".banner1" --selector ".app_list::after" \
  /index.asp /APP_Installation.asp

# Force a hover-only menu open and evaluate a page global
python3 tools/webui-preview/preview.py --profile rt-ax82u --theme wrt6 \
  --style 'ul.navigation li dd{display:block !important}' \
  --eval "typeof clickEvent === 'function'" \
  --probe --selector "ul.navigation li dd" /index.asp
```

Only Python 3.8+ is required. `node` is used by `--audit`, and Chrome/Chromium
by `--shot` and `--probe`; both are optional.

## Profiles

The profiles mirror the 3004 builds in `.github/workflows/github-actions.yml`
and the overlays applied by `release/src/router/www/Makefile`:

| Profile | Model | UI |
|---|---|---|
| `rt-ax82u` | RT-AX82U | default (default profile) |
| `tuf-ax5400` | TUF-AX5400 | TUF |
| `rt-ax92u` | RT-AX92U | default |
| `rt-ax58u_v2` | RT-AX58U_V2 | default |

The default UI profiles use `menuTree_bwdpi_traffic_analyzer.js` (the 3004
traffic-analyzer menu tree moved over `require/modules/menuTree.js`); the TUF
profile uses `menuTree_TUF.js` and the `sysdep/FUNCTION/TUF_UI` overlay.

The ROG/TUF/TS/UI4/business/proart builds intentionally do not offer the
Asuswrt 6 themes. Selecting Asuswrt 6 or Asuswrt 6 Black on `tuf-ax5400`
should leave the UI in its branded legacy look; that is a useful check in
itself.

Select a profile in the control page, or pass `--profile`. The selection is
stored in the `preview_profile` cookie, so normal menu and tab navigation keeps
the same simulated device.

### Adding a model or UI variant

Add an entry to `profiles.json`:

```json
"rt-ax82u_v2": {
  "label": "RT-AX82U_V2 (default UI)",
  "model": "RT-AX82U_V2",
  "ui": "default",
  "menuTree": "menuTree_bwdpi_traffic_analyzer.js",
  "bands": ["2g1", "5g1"],
  "overlays": [
    "sysdep/FUNCTION/QIS_V3",
    "sysdep/RT-AX82U_V2/www",
    {"path": "images/new", "map": "images"},
    "sysdep/FUNCTION/SITE_SURVEY",
    "sysdep/FUNCTION/WL_SCHED_V2",
    "sysdep/FUNCTION/PC_SCHED_V3",
    "sysdep/FUNCTION/VPNC_V2",
    "sysdep/FUNCTION/VPNS_V2"
  ],
  "nvram": {"productid": "RT-AX82U_V2", "odmpid": ""},
  "features": {"dualband": 1, "open_nat": 1, "gameMode": 1}
}
```

Overlay entries are applied in build order, so later entries win. An object
entry with `path` and `map` behaves like the build's `cp images/new/. images/`
a file under the overlay is served under the `map` prefix. The `bands` list
generates `wl*_nband`, `wl*_ssid`, `wl_ifnames` and `wlnband_list`; the
generated nband values are the Broadcom ones 3004 expects (`2` for 2.4 GHz,
`1` for 5 GHz, `4` for 6 GHz, `6` for 60 GHz). `features` is merged into the
`get_ui_support()` object read by `isSupport()`.

## Control page and cookies

`/__preview/` has the device/appearance selectors, common pages and a filtered
list of every page. The selections are stored in cookies:

* `preview_profile` - profile id from `profiles.json`
* `preview_theme` - `legacy`, `wrt6` (Asuswrt 6) or `wrt6-dark`
  (Asuswrt 6 Black); `modern` and `modern-light` are retired aliases kept for
  migration checks

The appearance selector offers all five values; the two Modern entries are
labelled as retired. `wrt6` stores `webui_theme_mode=wrt6`, sets
`data-webui-theme="modern"`, `data-webui-variant="light"` and
`data-webui-skin="wrt6"`, and loads the light palette and the Asuswrt 6 skin
stylesheet last. `wrt6-dark` stores `webui_theme_mode=wrt6-dark`, sets the
dark variant plus `data-webui-skin="wrt6"`, and loads the shared WRT6 skin
followed by `webui-modern-wrt6-dark.css`; its login page loads the dark login
stylesheet and `webui-modern-login-wrt6-dark.css`. The retired `modern` and
`modern-light` values resolve to `wrt6-dark` and `wrt6` at render time, exactly
as they do on the router.

They can also be set with a redirect, which is handy in scripts:

```text
/__preview/config?profile=rt-ax82u&theme=wrt6&next=/Advanced_System_Content.asp
```

Every HTML page gets a small floating badge injected before `</body>` with the
current profile and theme. Its `reload` checkbox controls automatic refresh
when a source file changes. Add `?__preview_bare=1` to a page URL to hide the
badge, or start with `--no-toolbar`.

## What is mocked

* `nvram_get`, `nvram_match`, `nvram_char_to_ascii`, `get_ui_support`,
  `wl_nband_info`, `get_parameter` and the other common ASP functions, with the
  same escaping rules as `release/src/router/httpd/web.c`.
* `EN.dict` lookups (`<#...#>`) and the `ZVMODELVZ` model substitution normally
  done by `gendict.pl`.
* A small language menu (`shown_language_css`) with English selected plus
  Deutsch/Francais `<dd>` entries, because the real list comes from `Lang_Hdr`
  at runtime. This lets the hover-only dropdown be forced open with `--style`.
* `/appGet.cgi` hooks (nvram reads, UI support, client list/wifi placeholders)
  and the apply/login endpoints.
* `/update.cgi` sample `netdev` and `bandwidth` series so the Traffic Monitor
  pages draw live, daily and monthly charts.
* Default LAN/DHCP/PPTP nvram values (`lan_ipaddr`, `dhcp_start`, `dhcp_end`,
  `pptpd_clients`) so the LAN and DHCP pages finish their initialisers instead
  of throwing while reading empty pool settings.

Everything else is intentionally shallow. Unknown ASP functions render as an
empty string and are listed by `--verbose` and `--audit`; the form apply path
does not write anything.

## Probes and scenarios

`--probe PAGE...` starts the same temporary server as `--shot` and runs headless
Chrome with `--dump-dom` for each page. The server appends
`__preview_bare=1&__preview_probe=1`, injects an error collector immediately
after `<head>` (before the first script) and a reporter before `</body>`, so
uncaught errors, unhandled rejections and `console.error` calls are captured.
One compact JSON object is printed per page. Chrome's virtual time budget lets
page `setTimeout` initialisers run before the report is collected. A page that
never finishes loading is stopped after 30 seconds and reported as a timeout so
the remaining pages still run.

If Chrome/Chromium is not installed the command prints
`SKIP probe: no Chrome/Chromium found` and exits 0, matching the visual check.

### Report shape

```json
{
  "page": "/index.asp",
  "title": "ASUS Wireless Router ...",
  "theme": "modern",
  "variant": "light",
  "skin": "wrt6",
  "modernLinks": 5,
  "scrollWidth": 1280,
  "clientWidth": 1280,
  "overflow": false,
  "banner": {
    "present": true,
    "rect": {"x": 141, "y": 10, "width": 998, "height": 54},
    "children": [{"label": "img", "tag": "img",
                  "rect": {"x": 155, "y": 18.5, "width": 145.33, "height": 36,
                           "top": 18.5, "right": 300.33, "bottom": 54.5, "left": 155}}],
    "overlaps": [],
    "contained": true,
    "outOfBounds": []
  },
  "brokenImages": [],
  "errors": [],
  "evals": [],
  "selectors": {}
}
```

- `theme` is the `data-webui-theme` attribute (`null` when the page does not
  set it, e.g. the branded TUF login overlay; the base `Main_Login.asp` sets
  `legacy` or `modern` itself).
- `variant` is the `data-webui-variant` attribute: `dark` or `light` for modern
  admin and login pages; `null` when the page sets no variant (legacy, branded
  builds and branded login overlays).
- `modernLinks` counts `link[href*="/css/webui-modern/"]`: 5 for a themed
  admin page, 2 for the dark login and 3 for the light login; 0 for legacy.
  The retired `modern`/`modern-light` aliases report the same counts as their
  mapped Asuswrt 6 mode.
- `overflow` is `scrollWidth > clientWidth` on the root element.
- `banner` reports `.banner1`, its visible direct children, pairwise child
  overlaps and child containment (`contained` / `outOfBounds`).
- `brokenImages` lists only visible `img[src]` elements with
  `naturalWidth === 0`, so a hidden or still-empty captcha image is not an
  error.
- `errors` contains `error`, `unhandledrejection` and `console.error` entries
  with `message`, `source`, `line` and `column`. A short allowlist covers
  preview-only noise (currently the `ResizeObserver` loop warning).
- `evals` is a list of `{"expression": "...", "value": "..."}` entries for each
  `--eval`; an expression that throws reports `error` instead of `value`.

`--selector CSS` (repeatable) adds an entry to `selectors` keyed by the CSS
text: `count`, `visibleCount`, `childCount`, first-element `rect`, `display`,
`visibility`, `color`, `backgroundImage`, `maskImage`, `backgroundColor`,
`innerText` (trimmed) and, for form controls, `value` (`selectedValue` for
`<select>`).
`innerText` is truncated at 2000 characters and `innerTextTruncated` is always
a boolean. A selector that matches nothing returns those keys, plus the pseudo
fields, with `null`/`0`/empty-string defaults. Pseudo-elements are supported by
appending
`::before` or `::after`; they report `content`, `backgroundColor`,
`backgroundImage`, `maskImage` and `zIndex`, while the rect and visibility come
from the originating element:

```sh
python3 tools/webui-preview/preview.py --profile rt-ax82u --theme wrt6 \
  --probe --selector ".app_list" --selector ".app_list::before" \
  --selector ".app_list::after" /APP_Installation.asp
```

### Scenario flags

All flags are repeatable and can be mixed in one run:

| Flag | Effect |
|---|---|
| `--nvram KEY=VALUE` | Overrides the mock nvram map. Applied **after** `build_nvram()` sets `webui_theme_mode`, so it also overrides `--theme`. |
| `--asp NAME=VALUE` | Replaces the result of a simple ASP hook, e.g. `get_ipv6net_array` or `ipv6_pinholes`. |
| `--sysinfo KEY=VALUE` | Sets an entry in the `sysinfo()` map (default `"0"`), e.g. `pid.vpnserver1` or `vpnstatus.server.1`. |
| `--feature KEY=VALUE` | Forces a `get_ui_support()` key, e.g. `tuf=1` or `openvpnd=0`. Numeric values become numbers. |
| `--style CSS` | Injects a `<style>` block before `</head>` in every probe/shot full HTML document. Text/html ASP fragments loaded as scripts (for example `ajax_onboarding.asp`) are left unchanged. Only valid with `--probe` or `--shot`; rejected for the server and `--audit`. Repeatable. |
| `--eval EXPR` | Evaluates a JavaScript expression in each probed page and adds it to the report's `evals` list. `--probe` only; rejected for the server and `--audit`. |

Example scenarios:

```sh
# Parental Controls with one rule
python3 tools/webui-preview/preview.py --profile rt-ax82u --theme wrt6 \
  --nvram MULTIFILTER_ALL=1 --nvram MULTIFILTER_ENABLE=1 \
  --nvram MULTIFILTER_MAC=AA:BB:CC:DD:EE:01 \
  --nvram MULTIFILTER_DEVICENAME=Test-Laptop \
  --nvram "MULTIFILTER_MACFILTER_DAYTIME_V2=<1>" \
  --probe --selector "#mainTable_table tr" /ParentalControl.asp

# IPv6 configuration rows (the hook emits JavaScript statements)
python3 tools/webui-preview/preview.py --profile rt-ax82u --theme wrt6 \
  --asp 'get_ipv6net_array=var ipv6cfgarray = [["IPv6 Connection Type","Native"],[]]; var ipv6clientarray = [[]];' \
  --probe --selector "#ipv6config tr" /Main_IPV6Status_Content.asp

# Branded login gate
python3 tools/webui-preview/preview.py --profile rt-ax82u --theme wrt6 \
  --feature tuf=1 --probe --selector "#login_filed" /Main_Login.asp
```

`--probe` is a development loop. The committed real-page check lives in
`tests/webui-theme/check_preview.py` (run it with
`bash tests/webui-theme/run.sh --only preview`); the manual probe sequence in
`tests/webui-theme/README.md` is the one used while editing the modern theme.

## Audit and screenshots

`--audit` renders every page and JavaScript file through the same ASP/dictionary
pipeline used by the server, then runs `node --check` on the scripts. It reports
the ASP functions and dictionary keys that are not mocked. The upstream
`dashboard/`, `mobile/` trees and the vendor minified libraries are excluded
from the page list; `dashboard/js/basic.js` is already syntactically incomplete
in the source tree.

`--shot /page.asp [more pages]` starts a temporary server, captures each page
with headless Chrome into `tools/webui-preview/.artifacts/`, and exits. Use
`--out DIR`, `--window-size WIDTH,HEIGHT`, `--profile` and `--theme` to control
the capture. The output files are ignored by git.

## Listening address

The preview binds to `127.0.0.1` by default, so it is only reachable from the
local machine. Use `--expose` to bind `0.0.0.0` instead, then open
`http://<this-host-ip>:8099/__preview/` from another device on the LAN.
`--host ADDRESS` selects one specific interface. `--expose` and a non-default
`--host` are mutually exclusive. The tool has no authentication and serves the
repository's web tree, so only expose it on a trusted network.

## Limitations

* Mock data only: no live clients, traffic counters, USB disks, certificates
  or VPN state.
* Pages for features that are disabled on the selected build may be absent.
  The preview applies additive overlays only and does not run the Makefile's
  removal rules, so base `www` files removed on specific 3004 models are still
  served. For example, `rt-ax92u`/`rt-ax58u_v2` remove
  `device-map/router_light_effect.asp` and `images/New_ui/light_effect`, and
  `tuf-ax5400` removes `images/New_ui/networkmap/white_04.gif`. No committed
  scenario probes those removed paths.
* Broken symlinks in a `sysdep/<MODEL>/www` overlay are skipped, matching the
  build's `cp -rfL ... || true` behaviour.
* The classic web UI is targeted; the new `dashboard/` and mobile UI trees are
  not part of the page list.
* `--probe /QIS_wizard.htm` currently fails: the preview `/check_Auth.cgi`
  returns an empty body and the page redirects to `/Main_Login.asp` without the
  probe query. QIS is verified statically; probing requires a `check_Auth.cgi`
  mock or a redirect-preserving probe.
* Do not expose the server on an untrusted network. It only listens on
  `127.0.0.1` by default; `--expose` or a non-loopback `--host` makes it
  reachable from the LAN and serves the repository's web tree without
  authentication.

## Relationship to the checks

`tests/webui-theme/run.sh` remains the automated gate (static contracts, a
`node:vm` gating matrix and a headless-Chrome smoke test with fixtures). This
tool complements it by rendering the actual pages while you edit them.
