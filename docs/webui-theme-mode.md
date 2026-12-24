# Web UI Legacy/Asuswrt 6/Asuswrt 6 Black appearance

Runtime appearance switch for the router administration web UI (issue #49,
Phase 1 and Phase 2 core). This document covers how the setting works, which
builds and pages are affected, how to roll it back, and what the tests check.

Files involved:

| Area | File |
|---|---|
| nvram default | `release/src/router/shared/defaults.c` |
| Admin UI row | `release/src/router/www/Advanced_System_Content.asp` |
| Runtime and CSS injection | `release/src/router/www/state.js` |
| Login page gate | `release/src/router/www/Main_Login.asp` |
| Modern layer | `release/src/router/www/css/webui-modern/webui-modern.css` |
| Modern icons | `release/src/router/www/css/webui-modern/webui-modern-icons.css` |
| Page fixes | `release/src/router/www/css/webui-modern/webui-modern-pages.css` |
| Light admin layer | `release/src/router/www/css/webui-modern/webui-modern-light.css` |
| Login layer | `release/src/router/www/css/webui-modern/webui-modern-login.css` |
| Light login layer | `release/src/router/www/css/webui-modern/webui-modern-login-light.css` |
| Asuswrt 6 admin skin | `release/src/router/www/css/webui-modern/webui-modern-wrt6.css` |
| Asuswrt 6 login skin | `release/src/router/www/css/webui-modern/webui-modern-login-wrt6.css` |
| Asuswrt 6 Black admin palette | `release/src/router/www/css/webui-modern/webui-modern-wrt6-dark.css` |
| Asuswrt 6 Black login skin | `release/src/router/www/css/webui-modern/webui-modern-login-wrt6-dark.css` |
| Icon files | `release/src/router/www/images/webui-modern/icons/*.svg` |
| Checks | `tests/webui-theme/` |

## Overview

The admin UI has three theme settings:

- **Legacy** (default): the existing Asuswrt-Merlin look, unchanged. No modern
  CSS is requested in this mode.
- **Asuswrt 6**: a light skin that follows the Asuswrt 6 design language: white
  cards on a soft canvas, ASUS blue `#006CE1`, Roboto, 10-18px radii and
  restrained shadows. It keeps the classic DOM and top banner/menu; it does not
  ship the newer Asuswrt 6 Bootstrap dashboard or settings shell. The
  admin pages load the light `webui-modern-light.css` palette first and then
  `webui-modern-wrt6.css`; the login page loads the light login layer and then
  `webui-modern-login-wrt6.css`.
- **Asuswrt 6 Black**: the same Asuswrt 6 structure with a near-black palette:
  a `#0B0B0F` canvas, `#151519` page and card surfaces (the status band and
  central page use the surface, not the canvas), soft white text, ASUS blue
  actions and a lighter blue link colour. It uses the dark `webui-modern.css`
  base instead of the light palette, then loads the shared WRT6 skin and the
  black palette file. The login page uses the dark login layer plus a dedicated
  black WRT6 card.

The retired `modern` and `modern-light` values are still read so existing
installs keep a theme: they resolve to **Asuswrt 6 Black** and **Asuswrt 6**
respectively. The System page shows the resolved mode, and the next **Apply**
persists it as `wrt6-dark` or `wrt6`. The shared layers keep the
`webui-modern*` file names because both Asuswrt 6 skins are built on top of
them.

The modern layer is opt-in and global. The setting is read while `state.js` is
rendered, so the new appearance applies on the next page load after Apply.
There is no reboot, no service restart and no change to the router's network
behaviour.

The modern layer does not ship alternate page templates/markup; it restyles the
existing markup via scoped CSS and a few small hooks, and does not download
anything. Every rule is scoped to `html[data-webui-theme="modern"]`; the runtime
hooks are deliberately small: the System switch in
`Advanced_System_Content.asp`, the modern-only Parental Controls class and the
`data-url` menu targets. The Asuswrt 6 skin goes one step further without
changing markup: it flattens the legacy bevels, gradients, table borders and
dark language control with scoped overrides. The login page also uses one small
inline gate. On an unsupported build, or when the stored value is anything other
than `legacy`, `wrt6`, `wrt6-dark` or the two retired aliases, `state.js` sets
the attribute to `legacy` and loads no extra stylesheet. The login page applies
the same build gating in `Main_Login.asp`.

## How to switch

1. Log in to the router as an administrator.
2. Go to **Administration → System**.
3. Find the **Theme** row (the label is the `Configuration_theme` dictionary
   key) and choose **Legacy**, **Asuswrt 6** or **Asuswrt 6 Black**.
4. Click **Apply**. The form is submitted through the normal apply path and the
   page reloads with the selected appearance.

The row (`#webui_theme_mode_tr`) ships hidden (`style="display:none;"`). The
page's `initial()` calls `init_webui_theme_mode()`, which shows the row only
when `window.webuiTheme.supported` is true and disables the select otherwise.
On ROG/TUF/TS/UI4/business/proart/CoBrand builds the row stays hidden and the
select is disabled, so the setting cannot be changed from the UI there.

Because the CSS links are injected by `state.js`, admin pages get the modern
layer from that script. The login page does not load `state.js`, so
`Main_Login.asp` has a small pre-auth gate that mirrors the same matrix and
injects `webui-modern-login.css` for every modern value. Asuswrt 6 sets
`data-webui-variant="light"`; Asuswrt 6 Black sets
`data-webui-variant="dark"`. The retired `modern-light` alias resolves to the
light variant and `modern` to the dark one. Both WRT6 values set
`data-webui-skin="wrt6"`; Asuswrt 6 appends `webui-modern-login-wrt6.css` after
the light login stylesheet, while Asuswrt 6 Black appends
`webui-modern-login-wrt6-dark.css` after the dark login stylesheet. Other pages
that do not load `state.js` keep the legacy appearance.

## Local preview

`tools/webui-preview/preview.py` serves the real `release/src/router/www`
pages with mock router state, so the appearance and page CSS can be inspected
in a desktop browser without building firmware:

```sh
python3 tools/webui-preview/preview.py --theme wrt6
```

Open `http://127.0.0.1:8099/__preview/` to choose a device profile
(`rt-ax82u` as the standard default and `tuf-ax5400` as the branded/TUF
profile, plus additional 3004 builds/profiles such as `rt-ax92u` and
`rt-ax58u_v2`) and switch between Legacy, Asuswrt 6 and Asuswrt 6 Black. The
retired Modern values can still be selected there to preview the migration.
The tool evaluates the same `<% ... %>`
and `<#Dictionary#>` tags as the router, applies the same model/brand file
overlays as `release/src/router/www/Makefile`, and mocks `appGet.cgi`. It is a
development aid, not an emulator: nvram and client data are fake and forms do
not apply. The automated checks in `tests/webui-theme/` remain the gate.

`--style CSS` (repeatable) injects a `<style>` block into the page head for
`--probe` and `--shot` (it is rejected for the live server and `--audit`), and
`--probe` additionally accepts repeatable `--eval EXPR` (evaluate a global
expression and report the result; rejected for the live server and `--audit`).
This lets a computed-style assertion cover states that headless Chrome cannot
reach by hovering or clicking.

## Where the setting lives

- **nvram variable:** `webui_theme_mode`
- **Values:** `legacy` (default), `wrt6` (the Asuswrt 6 skin on top of the
  light modern palette) and `wrt6-dark` (Asuswrt 6 Black on top of the dark
  modern base). `modern` and `modern-light` are retired values; they are still
  accepted and resolve to `wrt6-dark` and `wrt6`.
- **Default:** `legacy`, declared in `router_defaults[]` in
  `release/src/router/shared/defaults.c` with the `CKN_STR16` length class.
  It stays 16 bytes so a stored `modern-light` (12 bytes) still fits the write
  gate; the longest selectable value is `wrt6-dark` (9 bytes).
- **Written by:** the normal admin form apply. The select's `name` is
  `webui_theme_mode`, and because the name is present in `router_defaults[]`,
  the usual `validate_apply()` write gate accepts and persists it. A value that
  is not defaulted would be silently dropped.
- **Write-path caveat:** `defaults.c` only declares the length class
  (`CKN_STR16`). The prebuilt nvram validator must accept the hyphen in
  `wrt6-dark` (and in a stored `modern-light` alias); applying, saving and
  reloading that value on hardware is a release gate.
- **Lifetime:** stored in nvram and committed by the apply path, so it survives
  reboots. `rc/init.c` seeds missing defaults at boot; `state.js` treats a
  missing, empty or unrecognised value as `legacy`.
- **Scope:** global. It is not a per-browser or per-user preference; every
  admin browser sees the same appearance after its next page load.

At render time, `state.js` reads the value with
`nvram_match("webui_theme_mode", "wrt6", "1")`,
`nvram_match("webui_theme_mode", "wrt6-dark", "1")` plus the two retired
aliases `nvram_match("webui_theme_mode", "modern", "1")` and
`nvram_match("webui_theme_mode", "modern-light", "1")`, so only the boolean
result (`1` or `""`) ever reaches JavaScript. The aliases are resolved to
`wrt6-dark` / `wrt6` before the variant and skin are computed.

## Supported builds / gating matrix

`state.js` computes the gate once for admin pages and exports it as
`window.webuiTheme`:

```js
window.webuiTheme = {
    mode: "legacy" | "modern",                      // effective appearance
    variant: "dark" | "light",                      // dark for Asuswrt 6 Black
    skin: "wrt6" | null,                            // Asuswrt 6 skin only
    requested: true | false,                        // any theme value requested
    requestedMode: "wrt6" | "wrt6-dark" | null,     // resolved, aliases mapped
    supported: true | false                         // is modern allowed on this build?
};
```

Asuswrt 6 and Asuswrt 6 Black are available only when **none** of these are set:

| Flag | How it is detected | Result |
|---|---|---|
| ROG UI | `isSupport("rog")` | modern unavailable |
| TUF UI | `isSupport("tuf")` | modern unavailable |
| TS UI | `isSupport("TS_UI")` | modern unavailable |
| UI4 layout | `isSupport("UI4")` | modern unavailable |
| Business UI | `isSupport("business")` | modern unavailable |
| ProArt UI | `isSupport("proart")` | modern unavailable |
| Business/embedded wrapper | `parent.webWrapper` | modern unavailable |
| Gundam CoBrand | territory `GD` or `CoBrand == 1` | modern unavailable |
| Kimetsu CoBrand | `CoBrand == 2` | modern unavailable |
| Eva CoBrand | `CoBrand == 3` | modern unavailable |
| Standard build, none of the above | all checks false | modern available |

Notes:

- `isSupport()` keys are case-sensitive. On this branch the brand keys are
  lowercase (`rog`, `tuf`, `business`, `proart`); `TS_UI` and `UI4` keep their
  shipped spelling.
- `parent.webWrapper` is a property of the enclosing frame, not an `isSupport()`
  key. On the theme path, `state.js` guards only the read inside the theme block
  with `try/catch`; legacy code later in the file also reads it unguarded. The
  login page probes it in a `try/catch`. Any exception in the guarded read fails
  closed to legacy (for example a cross-origin parent). The `node:vm` matrix
  executes only the theme block.
- `mode` becomes `modern` only when `supported` **and** `requested` are both
  true. Any unknown stored value, a failed gate, or a failed request all fall
  back to `legacy`.
- For admin pages `state.js` sets `data-webui-theme` on `<html>` for both modes
  and always sets `data-webui-variant` (`dark` or `light`) when mode is modern.
  Asuswrt 6 adds the light admin file; both Asuswrt 6 modes add
  `data-webui-skin="wrt6"` and the shared WRT6 skin, and the black value then
  adds `webui-modern-wrt6-dark.css`. The base `Main_Login.asp` sets the same theme attribute itself
  (both `modern` and `legacy` explicitly) and sets the same variant attribute in
  the modern branch; branded login overlays may set no attribute at all.
- `Advanced_System_Content.asp` consumes `webuiTheme.supported` and
  `webuiTheme.requestedMode` (to preselect the resolved `wrt6`/`wrt6-dark`
  mode so Apply persists migrated retired values). It does not duplicate the
  gating matrix, so there is a single source of truth for admin pages.
- **Login is the one deliberate second copy.** `Main_Login.asp` runs before
  authentication and does not load `state.js`, so it cannot use
  `window.webuiTheme`; it must choose its stylesheet before `<body>`. Its small
  inline gate repeats the same six `isSupport()` keys and the three
  `String(<% nvram_match("CoBrand", "N", "1"); %>) === "1"` checks, mirrors
  `in_territory_code("GD")` with `"<% nvram_get("territory_code"); %>".search("GD") != -1`
  (a substring test, so `GD/01` and a GD value containing a single quote are
  caught), and probes `parent.webWrapper` in `try/catch`. The territory value is
  a double-quoted literal; `check_static.py` pins that exact form. It reads the
  four stored values with
  `String(<% nvram_match("webui_theme_mode", "wrt6"/"wrt6-dark"/"modern"/"modern-light", "1"); %>)`
  so every expansion stays valid JavaScript, resolves the retired aliases to
  their Asuswrt 6 mode, derives the variant from the dark reads, and loads the
  light, Asuswrt 6 and Asuswrt 6 Black login stylesheets inside their own
  branches. `check_static.py` pins the login names/values from `state.js`;
  `check_theme_resolution.mjs` executes the gate across the
  light/black/branded/alias matrix and fails on drift. The page fails closed
  to legacy on any exception.

## Coverage matrix (Phase 2b)

| Surface | Result | Notes |
|---|---|---|
| Admin shell: banner, main menu, content frame, forms, tables, buttons, tabs, scrollbars | Asuswrt 6 / Asuswrt 6 Black | Base layer in `webui-modern.css`; the light palette is `webui-modern-light.css`; the Asuswrt 6 skin adds `webui-modern-wrt6.css` after both; black adds `webui-modern-wrt6-dark.css` after the skin |
| Asuswrt 6 shell detail: white navigation rail, surface-coloured content column, white cards, pill actions, borderless form grid, dark help labels, flat underline tabs, soft warning strip, Roboto | Asuswrt 6 / Asuswrt 6 Black | The skin keeps the classic DOM and left menu; black swaps the palette to a near-black canvas, a charcoal page surface and charcoal cards while keeping the same structure. The newer Asuswrt 6 Bootstrap dashboard/sidebar and settings shell are not present on this 3004 branch and are explicitly out of scope |
| Administration → System, including the new Theme row and its description | Asuswrt 6 / Asuswrt 6 Black | Base layer plus `#webui_theme_mode_tr` rules in `webui-modern-pages.css`; the select offers Legacy, Asuswrt 6 and Asuswrt 6 Black. The skin flattens the form grid, keeps dark help labels with a dotted underline, right-aligns account actions and preserves the firewall input matrix |
| Network Map, AiMesh and QoS pages that share `device-map.css` surfaces | Asuswrt 6 / Asuswrt 6 Black | Banners, status strip, table rows, band badges and borders in `webui-modern-pages.css`; light also repaints the legacy `#7B888D` panel and `td[bgcolor="#444f53"]` centre cards |
| Device-map status text (`.tbg2`/`.tbg3`) | Asuswrt 6 / Asuswrt 6 Black | Dark keeps the yellow-green/red `--green-50`/`--red-50`; light uses the darker `--green-60`/`--red-60` tokens so online/blocked text stays >=3.5:1 on the light rows |
| System Status panel | Partial (Asuswrt 6 / Asuswrt 6 Black) | Parent `.statusTitle`/`.NM_radius_bottom_container` and iframe bars, graph text, port labels, tabs and info surfaces are modern; remaining legacy blocks are unchanged artwork |
| AiProtection weakness card | Asuswrt 6 / Asuswrt 6 Black | `.weakness_status` surface and its status pills |
| AiProtection home cards | Asuswrt 6 / Asuswrt 6 Black | `.block_bg` surface, inline description text, modern switches and router/shield hero icons. Asuswrt 6 separates the row grid into 8px-spaced cards, hides the vertical rules, uses 15px row titles and muted descriptions; the hero art and Trend Micro mark remain legacy |
| Main menu icon pack | Asuswrt 6 (both) | Visible first-level entries have distinct glyphs; GS aliases are mapped; secondary entries may share a family icon |
| iphoneSwitch toggles | Asuswrt 6 / Asuswrt 6 Black | `jquery.iphone-switch.js` renders `.modern_switch` in modern mode; legacy/ROG/TUF keep the PNG sprite |
| Menu/tab navigation | Asuswrt 6 (both) | Targets moved from `title` to `data-url`; internal `.asp` filenames no longer appear as browser tooltips |
| System Log | Base layer only | No page-specific rules; the shell/form layer already applies in both palettes |
| VPN and IPv6 status | Asuswrt 6 / Asuswrt 6 Black | IPv6 status page: the "IPv6 Not enabled." row, configuration rows and the muted "No IPv6 clients." span (inline `#FFCC00` overridden). `Advanced_IPv6_Content.asp` and the dual-WAN unit-1 `Advanced_IPv61_Content.asp` tables keep the surface token, including the `inputCtrl()` inline grey inputs. Configured OpenVPN headers/rows write inline `color: cyan`, and the IPv6 pinhole rows do the same; light maps both to `--wm-text-muted` instead of cyan on white. With no VPN running, every VPN section stays hidden: the page shows only its title and Refresh button and has no empty-state copy, which is pre-existing behaviour and not added in Phase 2 |
| Parental Controls client table | Asuswrt 6 / Asuswrt 6 Black | `ParentalControl.asp` adds `.parental_table` only in modern mode. Each client row is a 110px / flexible / 52px / 52px card with a 50×50 icon, name/MAC stack, status select and edit/remove buttons; the header, column labels, add-rule toolbar and empty-state row are styled. Warning copy outside `#mainTable_table` uses the light warning token; the read-only System Time `input.devicepin` uses the light input surface and text token. The other `#mainTable_table` users keep their legacy table layout. Asuswrt 6 left-aligns the intro copy and list markers |
| Device-map client popups/views | Asuswrt 6 / Asuswrt 6 Black | `client_function.js` popups (`.clientlist_content`, `.clientlist_viewlist`, `.usericons_content`) and their `.card_table td` cells are repainted light; `.clientlist_dropdown`, its rows and links are repainted too, and `.clientlist_dropdown_expand` uses muted text. `.client_tag`, `.client_canvasUserIcon`, `.imgUserIcon_viewlist`, `.client_preview_icon` and `.ipMethodTag` chips use the raised surface. Inline white spans in `.card_table td span`, `.changeClientIcon` and `.clientState span` are forced to `--wm-text`, so the card and view-list IP-method chips stay readable. The legacy client-preview/user-icons artwork and `.clientIcon` sprites remain |
| `list_table` surfaces and empty rows | Asuswrt 6 / Asuswrt 6 Black | Surface, borders, headers, `whenClick` and inline no-data rows in `webui-modern.css`/`webui-modern-pages.css` |
| Footer | Asuswrt 6 / Asuswrt 6 Black | Links, search field, help/search icons and copyright. Asuswrt 6 draws a blue CSS search button and uses the 4.56:1 muted copyright colour |
| Network Map device icons | Asuswrt 6 / Asuswrt 6 Black | `#iconInternet`, `#iconRouter`, `#iconClient`, USB/M.2/AiMesh/printer/modem/webcam masks in `webui-modern-pages.css`. Dark rings keep the legacy `white_04.gif`; light replaces only the wrapper background with a static accent ring so the dark sprite tile does not show, and the nested mask icon is untouched. Topology canvases remain legacy |
| USB application icons | Asuswrt 6 / Asuswrt 6 Black | `APP_Installation.asp` `.app_list` glyphs are accent masks in `webui-modern-pages.css`; light also repaints the legacy `#FormTitle.app_table` `#4d595d` panel and its text. Per-ID `--wm-app-icon` mapping: AiDisk→usb, Servers/Media Server→server, Printer→printer, 3G/4G→modem, Download Master/Tencent→download, AiCloud→cloud, Time Machine→clock, FileFlex→document (`#fileflex_png`; its apps_array fallback now uses `fileflex_png`, not the Download Master ID), unknown installed-app IDs fall back to `usb.svg`. The legacy sprite is removed only in modern mode and the 80×80 status circle stays visible. Asuswrt 6 left-aligns the app list, removes the inline title underline and drops the legacy minimum height |
| FormTable text spans | Asuswrt 6 / Asuswrt 6 Black | Unclassed spans and the listed text classes lose the legacy blue-grey chip; global `.hint-color` warnings use the warning token (yellow on dark, dark amber on light); known inline warning spans keep the warning colour; client-table category descriptions are muted |
| Header branding | Asuswrt 6 / Asuswrt 6 Black | Single flex banner: ASUS and Merlin logos, model name with ellipsis, logout/reboot buttons and the language menu. Asuswrt 6 uses a 62px bar, compact pill actions and a CSS caret on the language control. Asuswrt 6 Black keeps the white ASUS wordmark and inverts the black Merlin wizard mark. The closed banner has no overflow or child overlap at 1280px and 1024px; the open language menu is anchored below the bar and paints above the status bar |
| Issue #1088 theme follow-ups | Asuswrt 6 / Asuswrt 6 Black | Language menu paints above the page shell; DSL status uses `dsl.svg`; Web & Apps Filters caret and suggestion list; client icon tiles drop the legacy grey surface; Internet Speed iframe cards, history and controls use theme tokens; Advanced Wireless selects get a caret gutter and `inputCtrl()` backgrounds are overridden; firewall grids keep inputs inside their columns; firmware and signature action rows use a flex line; light AiMesh loads the WHITE asset stylesheets with palette overrides; light warning text uses `#C2410C`; AiProtection descriptions stay neutral; the content column is one solid card surface |
| Login page | Asuswrt 6 / Asuswrt 6 Black | `Main_Login.asp` sets `data-webui-theme` before `<body>` with the mirrored build matrix, sets `data-webui-variant` in the modern branch, and injects `webui-modern-login.css` for every modern value. Asuswrt 6 adds `data-webui-skin="wrt6"` and `webui-modern-login-wrt6.css` (white card, blue gradient button, Roboto, blue top accent); Asuswrt 6 Black adds `webui-modern-login-wrt6-dark.css` (charcoal card, white type, blue action). The dark login stylesheet also repaints the inline `!important` scrollbar track/thumb with `--wm-bg`/`--wm-accent`. The light variant adds `webui-modern-login-light.css` after the dark login stylesheet, overriding the page/card/input/captcha surfaces, the title, the captcha refresh glyph and the legacy `#fff`/`#93d2d9`/`#FC0` literals; the shipped title icon and `#reCaptcha` SVG are darkened for the light card. The dark centered card covers the title/model, inputs, primary button, error/captcha areas and a brand footer; on viewports under 600px high the pseudo-footer is hidden and the card starts at the top so it cannot overlap. `#login_filed` is the stable login-card selector. Legacy, branded, CoBrand and GD profiles keep the legacy login with no variant and no modern stylesheets |
| QIS wizard | Separate mobile UI | QIS V3 (`QIS_wizard.htm`) is a jQuery Mobile wizard: it loads the shared `css/color-table.css` plus its own `mobile/css/jquery.mobile.css`, `mobile/css/qis.css` and `mobile/css/icon.css`, and sets `data-asuswrt-theme`. It gets no modern rules and is not redesigned in Phase 2 |
| Error pages, generic popups, AiDisk | Legacy / out of scope | No page-specific support; the AiProtection weakness scan card is covered. Some QIS/AiDisk/popup pages load `state.js` and inherit the base layer only. See the note below |
| Network-map and AiMesh topology canvases | Legacy (both) | Topology artwork is not redesigned; documented as a Phase 2b limitation |
| QoS band selector artwork | Legacy (both) | Image-based `usp_style.css` buttons; retained legacy artwork |
| Device-map sprite icons (`.clientIcon`, `.vendorIcon`) | Legacy (both) | Sprite artwork is retained; light repaints only the popup/view containers and chips, not the sprites |
| Add/edit/remove PNG buttons | Asuswrt 6 / Asuswrt 6 Black | Theme line icons on the control surface replace `accountadd.png`, `accountedit.png` and `accountdelete.png`; legacy mode keeps the 31×31 bitmaps |
| ROG, TUF, TS, UI4, business, proart and CoBrand builds | Unchanged | The gate keeps them on their existing UI |

The light WRT6 pass also repaints legacy components that were fixed dark:
the shared `/js/table/table.css` header/body, the Notification "Reminds"
panel, the VPNC V2 iframe chrome, the AiDisk share/permission tables and
account mask, and the Game Profile module (kept as a deliberate dark gaming
card with readable text). The dark pass uses the same tokens plus the
dark-only artwork overrides.

The login page does not load `state.js`; its own gate and
`webui-modern-login.css` cover it, and none of the login stylesheets are
requested in legacy or branded mode. The light variant adds
`webui-modern-login-light.css` only when the gate resolves to light; Asuswrt 6
adds both the light file and `webui-modern-login-wrt6.css`. QIS V3 is a separate
mobile UI and gets no modern rules.
Error pages, generic popups and AiDisk keep the legacy appearance, or inherit
the base layer only where they already load `state.js`; they are not part of the
tested matrix.
The preview probe cannot inspect QIS V3: its `check_Auth.cgi` polling redirects
the headless page to `/Main_Login.asp` before the probe reporter runs, so QIS is
verified statically (shared `color-table.css` plus the mobile `qis.css`/
`icon.css`, and no `/css/webui-modern/` link). The same redirect limitation is
documented in `tools/webui-preview/README.md`.
AiMesh `*_WHITE.css` overrides load for legacy `current_theme=WHITE` and
for the modern light WRT6 variant; the modern dark variant uses only the base
AiMesh stylesheets and the theme layer.

## Browser baseline

The modern layers target current evergreen browsers: the last two major
versions of Chrome/Edge, Firefox and Safari at the time of release. There is no
browser sniffing or runtime feature gate.

The layer relies on standard, long-supported CSS:

- CSS custom properties (`var()`) for every colour, radius and spacing token
- `:focus-visible` for keyboard focus rings
- `:is()` for the grouped FormTable span selectors
- `mask-image`, with `-webkit-mask-image` fallbacks, for the icon pack
- `rem` units and `rgba()` colours for sizing and translucent surfaces

The icon pack requires mask support. On a browser that lacks it, stay on legacy
mode; colours and layout otherwise degrade gracefully, and legacy mode is
unchanged and remains the default.

## Performance cost

An Asuswrt 6 admin page requests six stylesheets: `color-table.css`, the three
shared `webui-modern*` files, `webui-modern-light.css` and
`webui-modern-wrt6.css` (a page that already loads `color-table.css` reuses
it). An Asuswrt 6 Black admin page requests six as well: the same shared files,
`webui-modern-wrt6.css` and `webui-modern-wrt6-dark.css`, without the light
palette. The retired `modern`/`modern-light` aliases request exactly the same
files as their mapped Asuswrt 6 mode. The login page requests `webui-modern-login.css`
and, for the light variant, `webui-modern-login-light.css`; Asuswrt 6 then
adds `webui-modern-login-wrt6.css` last, while Asuswrt 6 Black adds
`webui-modern-login-wrt6-dark.css` after the dark login file. Login pages do
not load `color-table.css`. Sizes below are uncompressed files on disk:

| Asset | Size |
|---|---:|
| `/css/color-table.css` | 112,425 bytes (~109.8 KiB) |
| `webui-modern.css` | 23,426 bytes (~22.9 KiB) |
| `webui-modern-icons.css` | 6,972 bytes (~6.8 KiB) |
| `webui-modern-pages.css` | 23,402 bytes (~22.9 KiB) |
| `webui-modern-login.css` | 3,537 bytes (~3.5 KiB) |
| `webui-modern-light.css` | 5,486 bytes (~5.4 KiB) |
| `webui-modern-login-light.css` | 1,190 bytes (~1.2 KiB) |
| `webui-modern-wrt6.css` | 64,451 bytes (~62.9 KiB) |
| `webui-modern-login-wrt6.css` | 4,368 bytes (~4.3 KiB) |
| `webui-modern-wrt6-dark.css` | 4,996 bytes (~4.9 KiB) |
| `webui-modern-login-wrt6-dark.css` | 5,091 bytes (~5.0 KiB) |
| **Modern layer subtotal** (four dark + two light files) | **64,013 bytes (~62.5 KiB)** |
| **Asuswrt 6 skin subtotal** (light admin + login) | **68,819 bytes (~67.2 KiB)** |
| **Asuswrt 6 Black skin subtotal** (black admin + login) | **10,087 bytes (~9.9 KiB)** |
| Dark files | 57,337 bytes (~56.0 KiB) |
| Light files | 6,676 bytes (admin 5,486 + login 1,190) |
| **Modern CSS subtotal** (all ten files) | **142,919 bytes (~139.6 KiB)** |
| **Colour table plus all modern files** | **255,344 bytes (~249.4 KiB)** |

The CSS check enforces the split budget directly: the dark files must stay
below 57,344 bytes (the 56 KiB Phase 2 core target) and currently have 7
bytes of headroom; `webui-modern-light.css` is capped at 5,500 bytes and
`webui-modern-login-light.css` at 1,200 bytes (the current files have 14 and
10 bytes of headroom); the two light files together are capped at 6,700 bytes
(24 bytes of headroom); `webui-modern-wrt6.css` is capped at 65,536 bytes and
`webui-modern-login-wrt6.css` at 6,144 bytes (the admin file has 1,085 bytes
and the pair 813 bytes of headroom); the two light-skin files together
are capped at 69,632 bytes; the black admin file is capped at 12,288 bytes, the
black login file at 6,144 bytes and the black pair at 16,384 bytes; and the
total must stay below 143,360 bytes (the documented 140 KiB cap) with 441
bytes of headroom. The check prints the current total, dark, light, light-skin
and black-skin sizes plus every limit and its headroom.
There is no new JavaScript request: `state.js` is already loaded by admin pages
and injects the links into `<head>` while the document is still loading (with a
`head.appendChild` fallback for late loads), so there is no flash of unstyled
modern content. The login page uses a small inline gate instead of `state.js`,
so it also adds no JavaScript request.

Caching: `state.js` is served with no-cache headers (`no_cache_IE7`), so
switching modes is picked up on the next page load. `**.css` is served by the
`cache_object` route in `release/src/router/httpd/web.c` with
`Cache-Control: max-age=3600`, not `no_cache`; the modern stylesheets are
therefore reused for up to an hour. The stable URLs are intentional (no `?v=`
cache-buster).

The feature adds no `color-table.css` request in legacy mode; pages that
already import it still do. It adds none of the modern layer files (four dark,
two light, the Asuswrt 6 light pair and the Asuswrt 6 Black pair), and the login
page requests `webui-modern-login.css` only when its gate resolves to a modern
value; the light variant also requests `webui-modern-login-light.css`, Asuswrt 6
additionally requests `webui-modern-login-wrt6.css`, and Asuswrt 6 Black
requests `webui-modern-login-wrt6-dark.css`.

## Rollback

From the UI:

1. **Administration → System → Theme**
2. Select **Legacy**
3. **Apply** (the page reloads in legacy mode)

Over SSH:

```sh
nvram set webui_theme_mode=legacy && nvram commit
```

Then refresh the browser. No reboot and no service restart are required.
Clearing the variable (`nvram unset webui_theme_mode`) also resolves to legacy
in `state.js`, but setting and committing `legacy` is the supported rollback.

## Security

- **No remote themes or downloads.** The feature only links to local static
  files under `/css/` and `/images/webui-modern/`, including the login
  stylesheet. There are no `@import` rules, external URLs, uploads or
  filesystem paths taken from nvram. The CSS check rejects `@import`,
  `http(s)://`, `javascript:`, `expression(` and `behavior:`.
- **No raw theme value in JavaScript.** Each runtime read uses
  `String(<% nvram_match("webui_theme_mode", "wrt6"/"wrt6-dark"/"modern"/"modern-light", "1"); %>)`:
  four reads in `state.js` for admin pages and the same four in the inline gate
  in `Main_Login.asp`. The server compares the stored value and emits only `1`
  or `""`, so an attacker-chosen string cannot break out of the script. Neither
  file embeds the raw `webui_theme_mode` value. (`state.js` does embed other
  nvram values through `nvram_get`; this feature adds no new raw read.)
- **CoBrand and territory read-only checks.** The login gate compares
  `CoBrand` with `nvram_match` for `1`, `2` and `3` and runs a substring
  `search("GD")` on the read-only factory `territory_code` SKU; it never writes
  either value. The SKU is embedded as a double-quoted JavaScript literal. For
  browser requests `ej_nvram_get` encodes `"`, `&`, `<` and `>`; it doubles
  backslashes only for app user agents. Single quotes are harmless inside the
  literal. A browser request with a stray trailing backslash can break the
  literal, but then the gate never runs and no modern stylesheet is requested,
  leaving the page on legacy. The value is a factory SKU, not user or credential
  data. A cross-origin or otherwise inaccessible `parent.webWrapper` throws
  inside the `try/catch` probes and forces legacy.
- **Admin-only settings and write path.** The Theme row is on the admin
  **Administration → System** page, and Apply uses the normal authenticated
  form and `validate_apply()` write gate. `state.js` itself is a shared script:
  under `RTCONFIG_WIFI_SON` it is listed in `except_mime_handlers` as
  `MIME_EXCEPTION_NOAUTH_FIRST` (`web.c:26217`), so it may be served without
  the first authentication check. That exception predates this feature; the
  theme block adds only the boolean `String(nvram_match(...))` output and does
  not widen what the script exposes. The login page is pre-auth by definition
  and only chooses local stylesheets from those booleans and the read-only build
  matrix; it exposes no credentials or user data.
- **No change to authentication, sessions or CSP.** The feature reuses the
  existing form apply and write gate, adds no endpoint and no header changes.
- **Inert assets.** The icon pack is static SVG (`currentColor`, no scripts and
  no external references); the icon check enforces that. The login stylesheets
  add no image of their own; the shipped title icon and the inline `#reCaptcha`
  SVG are inherited from the legacy markup and only darkened with a CSS filter
  in light mode. The dark scrollbar override changes only the colour of the
  existing browser scrollbar.

## Testing

Run the default checks:

```sh
bash tests/webui-theme/run.sh
```

Run the real-page check (needs headless Chrome; not in the default local run,
runs on pull requests in CI):

```sh
bash tests/webui-theme/run.sh --only preview
```

Run individual checks (repeatable, or comma-separated):

```sh
bash tests/webui-theme/run.sh --only docs --only contract
bash tests/webui-theme/run.sh --only css,tokens
bash tests/webui-theme/run.sh --only visual
```

The harness is dependency-free: `bash`, `python3`, `node` 22+ and `perl`.
No npm, pip or network access is used.

| Check | What it covers |
|---|---|
| `nvram` | `defaults.c` has `webui_theme_mode=legacy` with `CKN_STR16` or larger, and the longest value (`wrt6-dark`, 9 bytes, plus the retired `modern-light` alias, 12 bytes) fits the declared class |
| `asp` | The System row is hidden by default, offers `legacy`/`wrt6`/`wrt6-dark` via `nvram_match` (the retired Modern options are absent), and `initial()` calls `init_webui_theme_mode()` which uses `webuiTheme.supported` for visibility/disable state and `webuiTheme.requestedMode` to select the resolved mode |
| `state` | `state.js` markers, the `nvram_match`/`String()` prelude, block placement, injected CSS paths exist, no `?v=` |
| `css` | Scoping, braces, allowed at-rules, forbidden constructs, local `url()` targets, `!important` audit, login gate/matrix (four modern reads, variant, dark→light link order) and stylesheet placement, and the split size budget: dark below 57,344 bytes (56 KiB), light admin ≤5,500 bytes, login light ≤1,200 bytes, light total ≤6,700 bytes, WRT6 light skin ≤69,632 bytes (admin ≤65,536), black skin ≤16,384 bytes, total below 143,360 bytes (140 KiB) |
| `tokens` | Every `var(--x)` is defined in the modern CSS or `color-table.css`, or has a fallback; login CSS local tokens/fallbacks are compared with the base; the light login block is light-scoped, covers the dark login tokens plus `--wm-warning: #7A5B00`, and only reads local/inherited tokens or fallbacks; no ROG-only fonts |
| `icons` | SVG count and XML, 24×24 `viewBox`, `currentColor`, size limit, no scripts/external refs, every legacy painted icon covered or exempted |
| `dict-static` | All 25 `*.dict` files define the four theme keys plus `Configuration_theme`, with no duplicates |
| `dict-pipeline` | Real `LnxDictPrep` run for `RT-AX82U` (all 25 dicts, keys survive in the generated `EN.dict`) and a `gendict.pl` smoke test |
| `dict` | `dict-static` + `dict-pipeline` |
| `matrix` | `node:vm` run of the extracted `state.js` theme block across 105 gating/link-order cases (legacy, Asuswrt 6, Asuswrt 6 Black, the retired `modern`/`modern-light` aliases resolved to Asuswrt 6 Black/Asuswrt 6, invalid values and branded builds), `document.write`/`appendChild` paths and the exported `webuiTheme` object (including a throwing `parent.webWrapper` getter); plus the `Main_Login.asp` pre-auth gate across 57 Asuswrt 6/Black/alias/legacy/branded/CoBrand/GD/single-quote/webWrapper cases, asserting the variant, the skin, two/three Asuswrt links and one dark link, with 5 mutation self-tests. The rest of `state.js` is not executed; the guarded `parent.webWrapper` read is the one inside the theme block |
| `contract` | Every CSS/icon path injected by `state.js` exists; the login gate references the dark, light, WRT6 and black WRT6 stylesheets, which resolve in load order; the ASP row and `EN.dict` agree on the four keys |
| `docs` | This file mentions `webui_theme_mode`, `nvram commit`, `ROG`, `TUF`, `color-table.css` and `Asuswrt 6 Black`; `README-merlin.txt` mentions `Legacy/Asuswrt 6`, `Asuswrt 6 Black` and `Administration - System` |
| `visual` | Headless-Chrome computed-style smoke test and screenshots in `tests/webui-theme/.artifacts/`. Shell fixture: legacy textures replaced, modern body/title/muted/warning/button contrast, `.FormTable` cell/header surfaces, light switch off/on backgrounds and the 24px knob travel, logo/icon masks and the 54px banner at 1280/1024. Pages fixture: dark surfaces stay dark, light surfaces turn light, the Network Map `#nmCard` is surface-alt with readable text, dark USB/M.2 rings keep `white_04.gif` while light uses the accent ring, light device-map popups repaint their surfaces, inline white text, `.ipMethodTag` chips (card and view-list paths) and `.clientlist_dropdown`/`.clientlist_dropdown_expand` text with contrast checks, light `.tbg2`/`.tbg3` keep >=3.5:1 status contrast, the System select shows the resolved `wrt6`/`wrt6-dark` mode (a stored retired `modern-light` displays as `wrt6`), and no horizontal overflow |
| `preview` | Real-page check through `tools/webui-preview/preview.py --probe`: 128 pages across 64 Asuswrt 6/Asuswrt 6 Black/legacy/branded scenarios (WRT6 40, WRT6 Black 40, legacy 10, branded 38). Every Asuswrt 6 scenario is cloned with `--theme wrt6-dark`, so the black pass covers the same admin, System, APP, Parental, login, language, 1024px, controls, firmware, firewall, AiProtection, QoS, Traffic Analyzer, AI Mesh, OpenVPN, DHCP, DDNS help, GameBoost, Guest Network and Traffic Monitor checks as the light WRT6 pass. Most run at 1280x900; a 1024x900 pass covers `/index.asp` and `/Advanced_System_Content.asp`, and a second 1024px pass forces the language menu open with `--style`. Asserts theme and variant, the `wrt6` skin, modern link counts (five admin links, three light login links, two dark login links), banner containment, the header firmware version, the no-hint Network Map layout, no horizontal overflow, no broken visible images, no uncaught errors, `--eval` results, network-map icon masks and accent fills, the light/black card surfaces, APP and Parental text, the System theme row, AiProtection home and weakness surfaces, the light and black login cards, the language menu, Guest Network cards, readable Traffic Monitor charts, and the black chart/label and YandexDNS filter checks. The retired `modern`/`modern-light` values are also checked on the branded `tuf-ax5400` profile and the TUF/TS_UI/UI4/business/proart/CoBrand/GD gates, which must keep the legacy login with no variant and zero modern links. Not in the default local run; runs on pull requests in CI; prints `SKIP preview: no headless Chrome` and exits 0 without Chrome |

`--only visual` and `--only preview` need `google-chrome`,
`google-chrome-stable`, `chromium` or `chromium-browser`. Without one they print
`SKIP visual: no headless Chrome` / `SKIP preview: no headless Chrome` and exit
0, so they never block a build on browser availability. `visual` is part of the
default run (it skips cleanly); `preview` is not in the default local run and
must be selected with `--only preview`. `static` runs every static check
(including `dict-static`), while `dict` runs both dictionary checks.

CI has two dependency-free theme jobs in
`.github/workflows/github-actions.yml`:

- `theme-checks` runs `bash tests/webui-theme/run.sh --only
  static,matrix,contract,docs` on pull requests, pushes to `master` that change
  non-ignored paths, and `workflow_dispatch`. It deliberately skips
  `dict-pipeline` (the 32-bit `LnxDictPrep` loader is not guaranteed) and never
  runs on tag pushes. The workflow's `paths-ignore` skips `updates/**` and
  `**/*.md` for branch pushes.
- `theme-preview` runs `bash tests/webui-theme/run.sh --only visual --only
  preview` on pull requests only, using GitHub's preinstalled Chrome, so the
  light contrast fixtures and the real-page pass are both CI-gated. Tag/release
  runs keep using the existing build, release and manifest jobs unchanged.

Both jobs use `ubuntu-24.04` and a plain `actions/checkout`; no container, npm,
pip or network access is involved.

## Developer notes

- **Scoping is mandatory.** Every selector in `css/webui-modern/*.css` must
  start with `html[data-webui-theme="modern"]`. The WRT6 structural skin uses
  `html[data-webui-theme="modern"][data-webui-skin="wrt6"]`; the light and
  black palette blocks add `[data-webui-variant="light"]` and
  `[data-webui-variant="dark"]` respectively. Only `@media` and `@supports`
  at-rules are allowed. No `@import`, external URL, `javascript:`,
  `expression(` or `behavior:`.
- **Use the tokens, not a second palette.** The `--wm-*` aliases at the top of
  `webui-modern.css` map to `color-table.css` tokens and carry plain
  fallbacks. Use `var(--wm-surface, #1C1C1E)` or a token with a fallback such
  as `var(--neutral-110, #1C1C1E)`. Do not hard-code a parallel colour set.
  `webui-modern-login.css` is the exception that proves the rule: because the
  login page does not load `color-table.css`, it re-declares the `--wm-*`
  subset it uses with the same values and fallbacks; the static check compares
  those values with `webui-modern.css` and rejects a `var()` that is neither
  local nor fallbacked. The two light files are deliberate light values, not
  aliases of the dark files; `webui-modern-login-light.css` inherits the dark
  login tokens at runtime and only needs to declare the palette it changes.
  `webui-modern-wrt6-dark.css` mirrors the light WRT6 token set and adds the
  action/link split (`--wrt6-action`, `--wrt6-link`) plus the dark-only artwork
  overrides. Keep both palettes in sync; `check_static.py` compares them.
- **Keep the layer inside the split budget.** The dark `webui-modern-*` files
  together must stay below the 57,344-byte Phase 2 core target (7 bytes of
  headroom); the light admin file is limited to 5,500 bytes (14 bytes left),
  the login light file to 1,200 bytes (10 bytes left) and both light files to
  6,700 bytes (24 bytes left); the WRT6 light admin file is capped at 65,536
  bytes (1,085 bytes left) and the light pair at 69,632 bytes (813 bytes
  left), the black pair at 16,384 bytes and the total at 143,360 bytes (441
  bytes of headroom). The CSS check reports every size and limit.
- **`!important` needs a reason.** Use it only when an inline style or a
  legacy ID-scoped rule cannot be outranked, and put a one-line justification
  comment next to the declaration. The check reports the total and the number
  without an adjacent comment.
- **Keep the login gate in sync.** `Main_Login.asp` mirrors the `state.js`
  matrix (`rog`, `tuf`, `TS_UI`, `UI4`, `business`, `proart`, CoBrand 1/2/3,
  `GD` territory, `parent.webWrapper`). If a new branded build is added, update
  both places; `check_static.py` derives the expected names from `state.js`.
  The gate must read all four stored values, resolve the retired aliases to
  `requestedDark`/`requestedLight`, set `data-webui-theme` to both `modern` and
  `legacy`, set `data-webui-variant` only in the modern branch, load the dark
  login stylesheet before the optional light one, load the black WRT6
  stylesheet only in the `requestedDark` branch, and fail closed on any
  exception.
- **Adding an icon.** Put a 24×24 `viewBox` SVG in
  `images/webui-modern/icons/` using `currentColor`, no scripts and no external
  references, and keep each file under 4 KiB. Add the mask rule and the
  selector mapping to the header comment of `webui-modern-icons.css`. Every
  `.menu_*` and `css/icon.css` class that paints a background image must be
  covered or listed in a `webui-icon-exempt: .selector (reason)` comment (vendor
  logos are exempt). The pack currently has 40 icons.
- **Adding dictionary keys.** Add non-empty values for every new key to all 25
  language `*.dict` files; the label reuses the existing `Configuration_theme`
  key. Do not duplicate keys. `LnxDictPrep` and `gendict.pl` must both succeed.
- **Adding a stylesheet.** Append it to the link list in `state.js` in load
  order and update the expected list in
  `tests/webui-theme/check_theme_resolution.mjs`. The login stylesheets are the
  exception: `Main_Login.asp` injects `webui-modern-login.css`, then the light
  login file for the light variant, then the WRT6 light or black WRT6 file in
  its own branch, so they are not in the `state.js` list. Do not add
  `?v=`; the tests reject it and the CSS route does not need it.
- **Run the tests while iterating.** `--only css --only tokens --only icons
  --only contract` is the fast loop; run the full harness before committing.

## Limitations and next phases

Current limitations:

- The light palette is a variant of the same modern layer, not a separate
  theme engine; there is no automatic light/dark switching. The login title
  icon is darkened with a filter. Light cannot safely recolour legacy PNG
  artwork that carries its own dark tile: the `white_04.gif` USB/M.2 ring is
  therefore replaced by a static accent ring, while topology canvases and QoS
  band images keep their shipped artwork. Legacy mode keeps the 31×31
  add/edit/remove bitmaps; Asuswrt 6 uses line icons on the control surface.
  The `.clientIcon` avatar tile in Client List/Parental rows drops its legacy
  `#596E74` surface and recolours the white `i.type*` sprite for the active
  palette. Other shipped dark controls/artwork remain: the language dropdown
  `dropdown_bt.png`, and the client-preview/user-icons artwork behind
  `.client_preview_icon` / `.usericons_content` (their surfaces are repainted
  light, but the artwork itself is unchanged).
- The shell keeps its fixed 998px width and 185/204px menu columns; this is not
  a responsive redesign.
- The setting is global, not per user or per browser.
- Asuswrt 6 Black uses the same legacy artwork limitations as the light WRT6
  skin: topology canvases, QoS band artwork and sprite-based device icons keep
  their shipped artwork. The black palette adds targeted filters for the Merlin
  wizard mark, the AiProtection scenario and the footer help glyph.
- The four theme dictionary keys currently use English text in all 25
  dictionaries; translations can be added later without code changes.
- The QIS wizard is a separate jQuery Mobile UI with no modern rules and is not
  redesigned in Phase 2. Error pages, generic popups and AiDisk are not styled;
  the AiProtection weakness scan card is covered.
- Network-map/AiMesh topology canvases, QoS band selector artwork and
  device-map sprite icons still use their legacy artwork.
- System Log gets the base layer only. VPN and IPv6 status are covered by the
  base layer plus the IPv6 no-data/input rules; inactive VPN sections stay
  hidden, so that page has no empty-state copy beyond its title and Refresh
  button (pre-existing, unchanged in Phase 2).
- The Asuswrt 6 modes use the CSS `modern_switch`; legacy/ROG/TUF builds keep
  the original iphoneSwitch PNG sprite.
- Parental Controls rows are cards in modern mode inside the fixed-width
  shell; the card grid does not reflow for narrow mobile viewports.
- Asuswrt 6 header branding is a single flex row at desktop widths; the shell
  is still fixed-width, so the banner does not reflow for narrow mobile
  viewports.
- Menu/tab targets now live in `data-url`. This removes the internal `.asp`
  tooltip in every UI mode, including legacy/ROG/TUF; the `title` fallback in
  `goToPage()` keeps older cached markup working.
- Client-table category descriptions are muted via
  `#mainTable_table .hint-color`; global `.hint-color` warnings use the warning
  token (yellow on dark, dark amber on light), and known inline warning spans
  keep the warning colour.
- The real-page preview adapts a few 3004 DOM differences: the AiMesh-enabled
  Firmware Upgrade page uses `.checkFWCurrent` instead of
  `.current_fw_release_note`, the `.hint-color` assertion runs on
  `/Advanced_OpenVPNClient_Content.asp` because the 3004 firewall page only has
  inline warnings, and `i.icon_help` is on `/Advanced_ASUSDDNS_Content.asp`.
  The preview mock supplies `dhcp_start`, `dhcp_end`, `pptpd_clients` and
  `/update.cgi` sample traffic series, and `--style` injection targets only
  full HTML documents, not text/html ASP script fragments.
- Visual verification combines the fixture-based `visual` check with the
  real-page `preview` check (mock router state), which CI runs on pull
  requests; there is no automated hardware screenshot test. The
  status/port/span fixtures are still missing.

Next phases:

- **Future artwork:** more icons and `<img>` replacements, topology and QoS
  artwork, and further accessibility work (reduced motion, focus polish).
  Phase 2b already covers the legacy PNG artwork that can be treated safely
  without inverting child icons.
- **Phase 3:** remote/downloadable themes. This needs a separate security
  review (signing, update channel, CSP implications).
- **Phase 4:** dual-theme image research and development.

## Release-note draft

For the next `updates/` note:

```text
Web interface:
- NEW: Optional Legacy/Asuswrt 6/Asuswrt 6 Black web UI appearance on standard
  non-branded builds (not ROG/TUF/TS/UI4/business/proart/CoBrand). Asuswrt 6
  has light and black palettes. Switch under Administration - System, applies
  on the next page refresh, no reboot required. The default remains Legacy.
  Existing "Modern"/"Modern Light" selections now render Asuswrt 6 Black /
  Asuswrt 6 respectively.
```
