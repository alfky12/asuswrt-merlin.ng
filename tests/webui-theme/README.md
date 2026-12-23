# Web UI theme checks

Dependency-free checks for the Legacy/Asuswrt 6/Asuswrt 6 Black Web UI theme (`webui_theme_mode`,
issue #49). They verify the nvram write gate, the System page row, the
`state.js` runtime, the scoped CSS layer, the dictionary pipeline, the docs and
the cross-file contract. The `visual` check additionally needs `google-chrome`
or `chromium`; without one it prints `SKIP` and passes. The `preview` check
renders the real pages in Chrome, is not part of the default local run, and
runs on every pull request in CI. No npm, pip or network access is needed: only
`bash`, `python3`, `node` (22+), `perl` and optionally Chrome.

## Run

```sh
bash tests/webui-theme/run.sh                 # the six default checks
bash tests/webui-theme/run.sh --only matrix   # one check
bash tests/webui-theme/run.sh --only css,tokens
bash tests/webui-theme/run.sh --only asp --only dict
bash tests/webui-theme/run.sh --only preview  # real-page check (Chrome)
```

`--only` accepts a comma-separated list and may be repeated. Unknown names
exit with status 2. Every check runs even after a failure; the script prints
`PASS <name>: ...` / `FAIL <name>: ...` / `SKIP <name>: ...` and a summary, and
exits 1 if anything failed. The summary counts user-facing names, not the
individual sub-checks a group expands to.

`dict` runs both dictionary checks. `static` runs every static check,
including `dict-static` (but not the slower `dict-pipeline`).

## Checks

| Name | What it covers |
|---|---|
| `static` | All static checks below (including `dict-static`) |
| `nvram` | `defaults.c` has `webui_theme_mode=legacy` with `CKN_STR16`+, and the longest selectable value `wrt6-dark` (9 bytes) and the retired `modern-light` alias (12 bytes) fit the declared class |
| `asp` | `Advanced_System_Content.asp` row is hidden, offers `legacy`/`wrt6`/`wrt6-dark` via `nvram_match` (retired Modern values absent), and `initial()` calls `init_webui_theme_mode()` which reads `webuiTheme.supported` |
| `state` | `state.js` markers, the four `_webuiThemeRequested*` preludes (`wrt6`/`wrt6-dark` plus the retired `modern`/`modern-light` aliases) using `nvram_match(..., "1")` wrapped in `String()` (never `nvram_get`, whose raw value can contain a backslash), `data-webui-variant` and `requestedMode`, block at top level (brace depth 0) after the `var isKimetsu` / `var isEva` anchors, guarded `parent.webWrapper` read inside the theme block, injected CSS paths exist, no `?v=` |
| `css` | `css/webui-modern/*.css`: braces, `@media`/`@supports` only, every selector scoped to `html[data-webui-theme="modern"]`, forbidden constructs, local `url()` targets, `!important` audit, inline-warning `rgb(255, 204, 0)` selectors anchored to `color:` declarations, and the split size budget: dark files below 57,344 bytes (56 KiB Phase 2 core target), `webui-modern-light.css` <= 5,500 bytes, `webui-modern-login-light.css` <= 1,200 bytes, both light files <= 6,700 bytes, the WRT6 light admin file <= 65,536 bytes, the WRT6 light pair <= 69,632 bytes, the black pair <= 16,384 bytes, total below 143,360 bytes (140 KiB hard cap). Prints current total/dark/light/light-skin/black-skin bytes, the dark-target and hard-cap headroom, and every limit (current: 142,919 bytes total, 57,337 dark, 5,486 admin + 1,190 login, 64,451 light skin + 4,368 login skin, 4,996 black admin + 5,091 black login) |
| `skin` | Asuswrt 6 light and black palette alignment (`--wm-*` values match the expected maps), WCAG contrast for text/button/warning pairs in both palettes, and both skin layers are loaded after the shared modern layer |
| `tokens` | Every `var(--x)` is defined in the modern CSS or `css/color-table.css`, or has a fallback; no ROG-only fonts. Light-token parity is context-specific: the admin light file covers every colour token in `webui-modern.css`, the login light file every colour token in `webui-modern-login.css` plus `--wm-warning`; values are not compared with dark, and unknown tokens are rejected. Prints `SKIP` while no modern CSS exists |
| `icons` | `images/webui-modern/icons/*.svg`: at least 14 SVGs, valid XML, `viewBox="0 0 24 24"`, `currentColor`, each < 4 KiB, no scripts/external refs/`url()`. Every `.menu_*`/`css/icon.css` class that paints a background image must be covered by `webui-modern-icons.css` or listed in the `webui-icon-exempt:` vendor-logo comment; icon mask `url()` targets must resolve and sprite backgrounds are rejected |
| `dict` | `dict-static` + `dict-pipeline` |
| `dict-static` | All 25 `*.dict` files define the four theme keys with non-space values plus `Configuration_theme`, no duplicates or commented-out matches |
| `dict-pipeline` | Real `LnxDictPrep` run for `RT-AX82U` (25 dicts, four theme keys in `EN.dict`) plus a `gendict.pl` smoke test |
| `matrix` | `node:vm` matrix of `state.js`: supported/branded, legacy/wrt6/wrt6-dark, the retired `modern`/`modern-light` aliases resolved to Asuswrt 6 Black/Asuswrt 6, invalid requests, boolean `requested` + mapped `requestedMode`, `data-webui-variant` + `data-webui-skin`, link order (light adds the fifth, both skins add the sixth), `document.write` vs `head.appendChild`, no `?v=`, branded no variant; plus the `Main_Login.asp` gate across the Asuswrt 6/Black/alias/legacy/branded/CoBrand/GD/webWrapper cases (variant attribute, one dark link, two/three Asuswrt 6 links) with 5 mutation self-tests |
| `contract` | Assets injected by `state.js` resolve, ASP and `EN.dict` agree on the four keys, and the four login stylesheets load in order |
| `docs` | `docs/webui-theme-mode.md` exists, has the Security, Rollback, gating and coverage sections, and mentions `webui_theme_mode`, `nvram commit`, `ROG`, `TUF`, `TS_UI`, `UI4`, `business`, `proart`, `webWrapper`, `CoBrand`, `String(<%`, `No remote`, `Admin-only` and `color-table.css`; `README-merlin.txt` mentions `Web interface:`, `Legacy/Asuswrt 6`, `Administration - System` and the non-branded wording |
| `visual` | Headless-Chrome smoke test: serves a minimal docroot (`shell.html`, `www`, `images`, `fonts`) on 127.0.0.1, renders the fixture with and without modern CSS, asserts the legacy textures are replaced, modern text stays readable (>= 4.5:1), Roboto actually loads via `document.fonts.check()`, the body font includes Roboto, `.input_option` is rounded, the menu/status icons switch from sprite backgrounds to text-coloured masks and still have a rendered box, the closed `state.js` banner fits its 54px bar with no child overlap or clipping at 1280px and 1024px, the open language menu stays anchored below the bar and paints above the status bar (and legacy keeps `title_bg.png`), logo/button heights stay at 36/40/34px, and nothing overflows at either width. A `?variant=light` pass asserts the light token palette (canvas/surface/body/title/muted/warning/button contrast, `.FormTable` cell/header surfaces, switch off/on backgrounds and the 24px knob travel, white on-accent button text, dark-filtered banner title) while the dark snapshot stays unchanged. The pages fixture pins the dark Network Map card, rings and client popup, then asserts the light card is `#F0F2F5` with readable text, the light USB/M.2 rings drop `white_04.gif` for the inset accent ring, light popup surfaces, inline white text, `.ipMethodTag` chips (card and view-list paths) and `.clientlist_dropdown`/`.clientlist_dropdown_expand` text are repainted with contrast checks, light `.tbg2`/`.tbg3` status text keeps >=3.5:1 contrast, the System select shows `wrt6`, and light pages have no overflow. Prints `.artifacts/*.png` screenshots. Prints `SKIP` and exits 0 when Chrome is absent |
| `preview` | Real-page check through `tools/webui-preview/preview.py --probe` at 1280x900, plus 1024x900 passes. Asuswrt 6 `rt-ax82u` covers the header shell, Theme row, network-map icon masks, APP icons, Parental Controls, login card, control geometry, firmware/DHCP/DDNS help/OpenVPN chips, Firewall width, AiProtection panels, QoS/Traffic Analyzer surfaces and charts, AiMesh tabs, YandexDNS, GameBoost and the Internet Speed iframe. Every Asuswrt 6 scenario is cloned with `--theme wrt6-dark`, so Asuswrt 6 Black covers the same pages against the black palette. Both expect `data-webui-theme="modern"`, `data-webui-variant="light"`/`"dark"`, `data-webui-skin="wrt6"` and five themed admin links (three light / two dark login links). Legacy `rt-ax82u` covers the same key pages. Branded `tuf-ax5400` plus the TUF/TS_UI/UI4/business/proart/CoBrand/GD login gates run with `modern`, `modern-light`, `wrt6` and `wrt6-dark` stored and must all keep the legacy login with no variant/skin and zero modern links. The 64 scenarios / 128 pages include 1024px passes that assert no horizontal overflow, an open-language-menu pass that checks the navigation top is stable and that a `<dd>` paints below the 54px banner, banner containment/overlap, the header firmware version, the no-hint Network Map layout, Guest Network cards, readable Traffic Monitor charts, no broken visible images, no uncaught console errors, eval results (including the inline `box-shadow`/`background-color` warning-text probe) and per-page selectors. Not part of the default local run; runs on pull requests in CI; prints `SKIP` and exits 0 when Chrome is absent |

`dict-pipeline` uses the prebuilt 32-bit `LnxDictPrep` under
`release/src/router/tools/Lnx_AsusWrtDictPrep/`. It fails rather than skips when the
binary or its 32-bit loader is unavailable, so a static-only CI job selects
`static,matrix,contract,docs` and leaves `dict-pipeline`/`visual` to the full local
run. Both are part of the default run (`visual` skips cleanly without Chrome);
`preview` is not in the default local run and must be selected explicitly with
`bash tests/webui-theme/run.sh --only preview` (CI does this on pull requests).

## CI

`.github/workflows/github-actions.yml` has two theme jobs that run alongside the
firmware builds:

| Job | Trigger | Command |
|---|---|---|
| `theme-checks` | pull requests, branch pushes that change non-ignored paths, and `workflow_dispatch`; not tag pushes | `bash tests/webui-theme/run.sh --only static,matrix,contract,docs` |
| `theme-preview` | `pull_request` only | `bash tests/webui-theme/run.sh --only visual --only preview` |

Both use `ubuntu-24.04`, a plain `actions/checkout`, and no container or extra
setup. `theme-checks` avoids `dict-pipeline` because the 32-bit `LnxDictPrep`
loader is not guaranteed on the hosted runner; `theme-preview` uses the
preinstalled Google Chrome for both the light contrast fixtures and the real
pages. Tag pushes only run the existing build, release and manifest jobs, so a
release never waits on the browser check.

## Real-page preview check and manual probe

`bash tests/webui-theme/run.sh --only preview` is the committed real-page check.
It runs `tools/webui-preview/preview.py --probe` for each scenario; the probe
starts its own temporary preview server and prints one JSON report per page.
`check_preview.py` parses those reports and asserts the real ASP pages, not the
fixtures. The check is deliberately **not** part of the default local run, so
the default six checks never need Chrome; CI runs it on pull requests.

The Asuswrt 6 `rt-ax82u` pages cover `/index.asp` (banner plus the network-map
`#iconInternet`, `#iconRouter` and `#iconClient` masks and accent fill),
`/APP_Installation.asp`, `/ParentalControl.asp`, `/Advanced_System_Content.asp`
(including the Theme row and its selected `wrt6` option),
`/AiProtection_HomeProtection.asp` (`.AiProtection_01` router mask and
`.AiProtection_02` shield masks), `/Main_Login.asp`, the control-geometry pages
(Firmware Upgrade, Firewall, AiProtection IPS, QoS, Traffic Analyzer, Network
Map, AiMesh, OpenVPN client, DHCP, GameBoost, Port Trigger, Notification,
Malicious Sites, Game Profile, AiDisk), `/Advanced_ASUSDDNS_Content.asp`
(help button), `/Advanced_VPNStatus.asp`,
`/AdaptiveQoS_InternetSpeed.asp`, `/YandexDNS.asp` and
`/Advanced_VPNClient_Content.asp`. A 1024x900 pass opens `/index.asp` and
`/Advanced_System_Content.asp` and requires no horizontal overflow; a 1024px
pass injects `ul.navigation li dd{display:block !important}` with `--style` and
requires the navigation top to match the closed pass and a `<dd>` to paint
below the banner. Every Asuswrt 6 scenario is cloned with `--theme wrt6-dark`,
so Asuswrt 6 Black runs the same pages, args and checks against the black
palette (control geometry, chart labels, login card, Yandex logo filter and
warning surfaces). Legacy covers the same key pages, and the branded runs cover
the `tuf-ax5400` TUF profile plus the TUF/TS_UI/UI4/business/proart/CoBrand/GD login gates;
they run with all four stored values (including the retired `modern` and
`modern-light` aliases) and must keep the legacy login with no variant/skin and
zero modern links. Every page must be free of horizontal overflow, broken
visible images and uncaught console errors; `rt-ax82u` admin pages must also
keep the banner children contained without overlap. `tuf-ax5400` keeps its
branded legacy header (its absolute-positioned navigation is pre-existing and
not part of this phase), and its login overlay has no `data-webui-theme`
attribute, so that page asserts zero modern links only and allows the
preview-only `chdom.json` console error.

A few 3004 DOM differences are adapted explicitly rather than skipped: the
AiMesh-enabled Firmware Upgrade page removes `#fw_version_tr`, so its link
colour is checked on `.checkFWCurrent`; the 3004 firewall page writes inline
warnings only, so the `.hint-color` class assertion runs on
`/Advanced_OpenVPNClient_Content.asp`; and the 3004 help button (`i.icon_help`)
lives on `/Advanced_ASUSDDNS_Content.asp`. The preview mock provides
`dhcp_start`, `dhcp_end` and `pptpd_clients` so the LAN/DHCP pages complete
their initialisers, and `--style` snippets are injected only into full HTML
documents, never into text/html ASP fragments loaded as scripts. The control
scenario also evaluates an inline `box-shadow`/`background-color`
`rgb(255, 204, 0)` probe to confirm it is not repainted as warning text.

The check starts with a fast helper self-check: fully transparent
`rgba(0, 0, 0, 0)` must be rejected by the dark-surface assertion, and
`preview.py --style ... --audit`, `--eval ... --audit` and
`--eval ... --audit --probe` must exit 2 with the matching `requires --probe`
error. This runs before the Chrome probe and does not need a browser.

`tools/webui-preview/preview.py --probe` is also the manual development loop for
real-page work. Without Chrome the command prints `SKIP probe: ...` and exits 0.

```sh
# Header and APP page, with selector detail
python3 tools/webui-preview/preview.py --profile rt-ax82u --theme wrt6 \
  --probe --selector ".banner1" --selector ".app_list" \
  --selector ".app_list::after" /index.asp /APP_Installation.asp

# Parental Controls: populated and empty-state scenarios
python3 tools/webui-preview/preview.py --profile rt-ax82u --theme wrt6 \
  --nvram MULTIFILTER_ALL=1 --nvram MULTIFILTER_ENABLE=1 \
  --nvram MULTIFILTER_MAC=AA:BB:CC:DD:EE:01 \
  --nvram MULTIFILTER_DEVICENAME=Test-Laptop \
  --nvram "MULTIFILTER_MACFILTER_DAYTIME_V2=<1>" \
  --probe --selector ".parental_table" \
  --selector ".parental_table > tbody > tr" \
  --selector ".parental_table .edit_btn" \
  --selector ".parental_table .remove_btn" /ParentalControl.asp

python3 tools/webui-preview/preview.py --profile rt-ax82u --theme wrt6 \
  --nvram MULTIFILTER_ALL=1 --nvram MULTIFILTER_ENABLE= \
  --nvram MULTIFILTER_MAC= --nvram MULTIFILTER_DEVICENAME= \
  --probe --selector ".parental_table" \
  --selector ".parental_table > tbody > tr" \
  --selector ".parental_table > tbody > tr > td[colspan]" /ParentalControl.asp

# IPv6 rows, VPN status and the branded login gate
python3 tools/webui-preview/preview.py --profile rt-ax82u --theme wrt6 \
  --asp 'get_ipv6net_array=var ipv6cfgarray = [["IPv6 Connection Type","Native"],[]]; var ipv6clientarray = [[]];' \
  --sysinfo pid.vpnserver1=1 \
  --probe /Main_IPV6Status_Content.asp /Advanced_VPNStatus.asp
python3 tools/webui-preview/preview.py --profile rt-ax82u --theme wrt6 \
  --feature tuf=1 --probe --selector "#login_filed" /Main_Login.asp

# Force the hover-only language menu open at 1024px
python3 tools/webui-preview/preview.py --profile rt-ax82u --theme wrt6 \
  --window-size 1024,900 --style 'ul.navigation li dd{display:block !important}' \
  --probe --selector "ul.navigation" --selector "ul.navigation li dd" /index.asp

# Evaluate global helpers without clicking Add/Delete
python3 tools/webui-preview/preview.py --profile rt-ax82u --theme wrt6 \
  --nvram MULTIFILTER_ALL=1 --nvram MULTIFILTER_ENABLE=1 \
  --nvram MULTIFILTER_MAC=AA:BB:CC:DD:EE:01 \
  --nvram MULTIFILTER_DEVICENAME=Test-Laptop \
  --nvram "MULTIFILTER_MACFILTER_DAYTIME_V2=<1>" \
  --eval "typeof addRow_main === 'function' && typeof deleteRow_main === 'function'" \
  --probe --selector ".parental_table .add_btn" /ParentalControl.asp
```

Check each report for non-empty `errors`, `brokenImages`, `overflow: true`,
`banner.contained: false` or `banner.overlaps`, an unexpected or errored
`evals` entry, then inspect the per-selector fields. `--nvram`, `--asp`, `--sysinfo`,
`--feature`, `--style` and `--eval` are repeatable; `--nvram` is applied after
the theme default so it can override `webui_theme_mode`, `--style` injects a
`<style>` block into every page head and is accepted only with `--probe` or
`--shot`, and `--eval` only works with `--probe`.
The JSON schema is documented in `tools/webui-preview/README.md`.

The default `run.sh` does not require Chrome: the `visual` check runs when
Chrome is available and prints `SKIP` when it is not. The real-page `preview`
check is not part of the default local run (`bash tests/webui-theme/run.sh
--only preview`); CI runs `visual` and `preview` together on pull requests, so
the default six checks never depend on Chrome.

## Expected red during the implementation tasks

The harness is written before the feature. Until the corresponding task lands:

- `nvram` is red until T2.
- `asp` and both dictionary checks are red until T3.
- `state`, `matrix` and `contract` are red until T4. `contract` needs the T3
  dictionary keys and the T4 CSS paths, so it goes green at T4.
- `css` is red until the three `css/webui-modern/*.css` stubs exist (T4) and
  the selector/url checks pass (T5-T7).
- `tokens` skips while no modern CSS exists; it is red once modern CSS uses
  variables that are not defined in the modern CSS or `css/color-table.css`
  and have no fallback.
- `docs` is red until T8.
- `visual` passes on the fixture once T5 lands (T6 adds the menu/status icon
  assertions), and is skipped on machines without a headless Chrome. It never
  gates builds on Chrome availability.
- `preview` is the real-page check; it is green once the close-out scenarios
  land, runs on pull requests in CI, skips without Chrome, and is not part of
  the default local run.

## Notes

- For interactive work on the real pages (not fixtures), use
  `tools/webui-preview/`. It serves `release/src/router/www` with mock nvram,
  dictionary substitution and device/brand profiles, so CSS and JavaScript can
  be inspected in a desktop browser without building or flashing firmware.
- Each script resolves the repository root from its own location, so it can be
  run from any directory.
- Temporary files are created with `mktemp -d` and removed on exit.
- `LnxDictPrep` needs its output directory to exist; `check_dicts.sh` creates
  it. `gendict.pl` writes a scratch `dict.tmp` in `www/`; the script preserves
  a pre-existing file and removes the one it creates.
- `check_contract.py` resolves `/css/...` paths through `www/` first and then
  through `www/sysdep/FUNCTION/*/` overlays, because per-model overlays are
  copied over `www/` at build time. It implements both `contract` and `docs`.
- The CSS scanner blanks `data:` URL payloads before brace accounting, so an
  inline SVG containing `;` or `}` cannot corrupt the structural checks.
- `window.webuiTheme.requested` must be the boolean theme request for any of
  the four stored values. `requestedMode` is the resolved value (`wrt6` /
  `wrt6-dark` / `null`); the retired `modern` and `modern-light` aliases map to
  `wrt6-dark` and `wrt6`. `mode` is the effective `legacy`/`modern` mode and
  `variant` is `dark`/`light`. The matrix rejects strings and normalized modes
  for `requested`, and checks the `data-webui-variant` attribute only for
  modern output.
- The admin light stylesheet is injected fifth, after
  `webui-modern-pages.css`; the light palette is scoped to
  `html[data-webui-theme="modern"][data-webui-variant="light"]` so the dark
  output is unchanged.
- The login gate reads all four stored values, resolves the retired aliases to
  the matching Asuswrt 6 mode, sets `data-webui-variant` in the modern branch
  only, and writes the dark login stylesheet before optionally writing
  `webui-modern-login-light.css` and the WRT6 skin. Light login therefore has
  three stylesheets, dark/black login has two, and legacy/branded has none. The
  light login palette is scoped to the same `[data-webui-variant="light"]`
  attribute and covers the legacy `#fff`, `#93d2d9` and `#FC0` literals that
  bypass the tokens.
- The `state` placement guard scans JavaScript brace depth from the top of
  `state.js`, skipping strings, template literals, comments and regex literals.
  Regex detection is a previous-token heuristic; it is correct for `state.js`
  and documented in `check_static.py`.
