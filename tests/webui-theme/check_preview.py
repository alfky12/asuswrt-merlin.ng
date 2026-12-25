#!/usr/bin/env python3
"""Real-page assertions for the Legacy/Asuswrt 6 Web UI theme (issue #49).

Drives ``tools/webui-preview/preview.py --probe`` over the real ASP pages with
mock router state and checks the JSON report for each page.  Chrome is
optional: when it is missing the check prints SKIP and exits 0, matching the
``visual`` check.  Stdlib only; no jq, npm or pip.

The probe starts a temporary preview server per invocation, injects the error
collector and prints one JSON object per page.  Keep the scenarios here in
sync with the pages documented in ``docs/webui-theme-mode.md``.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PREVIEW = ROOT / "tools/webui-preview/preview.py"

MODERN = "modern"
MODERN_LIGHT = "modern-light"
WRT6 = "wrt6"
WRT6_DARK = "wrt6-dark"
LEGACY = "legacy"
ANY_THEME = "any"

# Light palette values from webui-modern-light.css.
LIGHT_BG = "rgb(245, 247, 250)"
LIGHT_SURFACE = "rgb(255, 255, 255)"
LIGHT_SURFACE_ALT = "rgb(240, 242, 245)"
LIGHT_TEXT = "rgb(26, 26, 26)"
LIGHT_TEXT_MUTED = "rgb(92, 92, 92)"
LIGHT_ACCENT = "rgb(0, 96, 200)"
LIGHT_ACCENT_STRONG = "rgb(0, 81, 168)"
LIGHT_WARNING = "rgb(122, 91, 0)"
DARK_MUTED = "rgb(179, 179, 179)"
# Asuswrt 6 skin palette from webui-modern-wrt6.css.
WRT6_BG = "rgb(245, 245, 245)"
WRT6_SURFACE = "rgb(255, 255, 255)"
WRT6_SURFACE_ALT = "rgb(245, 247, 250)"
WRT6_SURFACE_RAISED = "rgb(238, 242, 247)"
WRT6_TEXT = "rgb(26, 26, 26)"
WRT6_TEXT_STRONG = "rgb(16, 24, 40)"
WRT6_TEXT_MUTED = "rgb(92, 102, 112)"
WRT6_TEXT_SUBTLE = "rgb(102, 112, 133)"
WRT6_TEXT_BODY = "rgb(52, 64, 84)"
WRT6_ACCENT = "rgb(0, 108, 225)"
WRT6_BORDER = "rgb(228, 232, 239)"
WRT6_BORDER_STRONG = "rgb(216, 222, 231)"
WRT6_WARNING = "rgb(194, 65, 12)"
# Asuswrt 6 Black palette from webui-modern-wrt6-dark.css.
WRT6_DARK_BG = "rgb(11, 11, 15)"
WRT6_DARK_SURFACE = "rgb(21, 21, 25)"
WRT6_DARK_SURFACE_ALT = "rgb(28, 28, 34)"
WRT6_DARK_SURFACE_RAISED = "rgb(38, 38, 46)"
WRT6_DARK_TEXT = "rgb(245, 245, 247)"
WRT6_DARK_TEXT_STRONG = "rgb(255, 255, 255)"
WRT6_DARK_TEXT_MUTED = "rgb(179, 179, 186)"
WRT6_DARK_TEXT_SUBTLE = "rgb(160, 160, 170)"
WRT6_DARK_TEXT_BODY = "rgb(216, 216, 222)"
WRT6_DARK_ACCENT = "rgb(0, 108, 225)"
WRT6_DARK_BORDER = "rgb(43, 43, 51)"
WRT6_DARK_BORDER_STRONG = "rgb(52, 52, 61)"
WRT6_DARK_LOGIN_BORDER = "rgb(52, 52, 61)"
WRT6_DARK_WARNING = "rgb(245, 196, 81)"


def selector(**spec):
    return spec


def page(path, selectors=None, theme=None, modern_links=None, banner=None,
         allow_errors=()):
    """Describe one probed page.

    ``theme=None`` means "use the scenario theme"; ``ANY_THEME`` skips the
    theme-attribute assertion (branded login overlays), and ``theme=False``
    requires that the page sets no ``data-webui-theme`` attribute at all.
    """
    return {
        "path": path,
        "selectors": selectors or {},
        "theme": theme,
        "modern_links": modern_links,
        "banner": banner,
        "allow_errors": allow_errors,
    }


def scenario(name, kind, profile, theme, pages, args=None, banner_overlap=True,
             window_size="1280,900", styles=None, evals=None,
             navigation_baseline=None, allow_out_of_bounds=(), dom_theme=None):
    """Describe one probe scenario.

    ``theme`` is the value passed to ``preview.py --theme`` (the cookie/nvram
    value).  ``dom_theme`` is the ``data-webui-theme`` attribute it renders:
    modern-light sets the attribute to "modern" and adds the light variant.
    """
    return {
        "name": name,
        "kind": kind,
        "profile": profile,
        "theme_arg": theme,
        "dom_theme": dom_theme or (
            MODERN if theme in (MODERN_LIGHT, WRT6_DARK) else theme
        ),
        "args": args or [],
        "pages": pages,
        "banner_overlap": banner_overlap,
        "window_size": window_size,
        "styles": styles or [],
        "evals": evals or [],
        "navigation_baseline": navigation_baseline,
        "allow_out_of_bounds": allow_out_of_bounds,
    }


PARENTAL_RULES = [
    "--nvram", "MULTIFILTER_ALL=1",
    "--nvram", "MULTIFILTER_ENABLE=1",
    "--nvram", "MULTIFILTER_MAC=AA:BB:CC:DD:EE:01",
    "--nvram", "MULTIFILTER_DEVICENAME=Test-Laptop",
    "--nvram", "MULTIFILTER_MACFILTER_DAYTIME_V2=<1>",
]

PARENTAL_EMPTY = [
    "--nvram", "MULTIFILTER_ALL=1",
    "--nvram", "MULTIFILTER_ENABLE=",
    "--nvram", "MULTIFILTER_MAC=",
    "--nvram", "MULTIFILTER_DEVICENAME=",
]

IPV6_ENABLED = [
    "--asp",
    "get_ipv6net_array=var ipv6cfgarray = "
    '[["IPv6 Connection Type","Native"],["LAN IPv6 Prefix","2001:db8::/64"],[]]; '
    "var ipv6clientarray = [[]];",
    "--asp", "ipv6_pinholes=var pinholesarray = [[]];",
]

VPN_STATUS = (
    "TITLE,OpenVPN 2.6.3"
    ">HEADER,CLIENT_LIST,Common Name,Real Address,Virtual Address,"
    "Virtual IPv6 Address,Bytes Received,Bytes Sent,Connected Since,"
    "Connected Since (time_t),Username,Client ID,Peer ID,Data Channel Cipher"
    ">CLIENT_LIST,test-client,192.0.2.10:1194,10.8.0.2,,1024,2048,"
    "2026-01-01 00:00:00,1767225600,test-user,1,0,AES-256-GCM"
    ">END"
)

VPN_CONFIGURED = [
    "--feature", "openvpnd=1",
    "--sysinfo", "pid.vpnserver1=1",
    "--sysinfo", "vpnstatus.server.1=" + VPN_STATUS,
]

WAN_MASK = "webui-modern/icons/wan.svg"
ROUTER_MASK = "webui-modern/icons/router.svg"
USERS_MASK = "webui-modern/icons/users.svg"
SHIELD_MASK = "webui-modern/icons/shield.svg"
ACCENT_BG = "rgb(97, 173, 255)"
DARK_SURFACE = "rgb(24, 24, 24)"
LEGACY_INPUT_GREYS = ("rgb(204, 204, 204)", "rgb(89, 110, 116)")

# index.asp paints the network-map glyphs with an inline sprite background;
# modern mode replaces them with line-icon masks on the accent fill.
INDEX_ICON_SELECTORS = {
    "#iconInternet": selector(
        count=1,
        visible=True,
        background_image="none",
        mask_contains=WAN_MASK,
        background_color=ACCENT_BG,
    ),
    "#iconRouter": selector(
        count=1,
        visible=True,
        background_image="none",
        mask_contains=ROUTER_MASK,
        background_color=ACCENT_BG,
    ),
    "#iconClient": selector(
        count=1,
        visible=True,
        background_image="none",
        mask_contains=USERS_MASK,
        background_color=ACCENT_BG,
    ),
}

# The language menu is a hover dropdown; force it open with --style.  The
# closed pass supplies the navigation baseline so the open pass can prove the
# bar does not move.
NAVIGATION_SELECTORS = {
    "ul.navigation": selector(count=1, visible=True),
    "ul.navigation li dt": selector(count=1, visible=True),
}

LANGUAGE_OPEN_SELECTORS = {
    "ul.navigation": selector(count=1, visible=True),
    "ul.navigation li dd": selector(min_count=2, min_visible=1, below_banner=True),
}
LANGUAGE_OPEN_STYLE = "ul.navigation li dd{display:block !important}"

# AiProtection_HomeProtection.asp renders one .AiProtection_01 hero card and
# two .AiProtection_02 cards.  Their legacy PNG backgrounds are replaced by
# the router/shield masks on the accent fill.
AIPROTECTION_SELECTORS = {
    ".AiProtection_01": selector(
        count=1,
        visible=True,
        background_image="none",
        mask_contains=ROUTER_MASK,
        background_color=ACCENT_BG,
    ),
    ".AiProtection_02": selector(
        count=2,
        min_visible=2,
        background_image="none",
        mask_contains=SHIELD_MASK,
        background_color=ACCENT_BG,
    ),
}

# inputCtrl() writes an inline grey on the prefix-length inputs.  The disabled
# IPv6 (unit 0) settings scenario hides the input (#CCCCCC) and the IPv61 dhcp6
# scenario keeps its table visible (#596E74); both computed backgrounds must be
# the dark surface token.
IPV6_DISABLED_SELECTORS = {
    'input[name="ipv6_prefix_len_wan"]': selector(
        count=1,
        visible=False,
        background_image="none",
        background_color=DARK_SURFACE,
        background_color_not=LEGACY_INPUT_GREYS,
        background_dark=True,
    ),
}

IPV61_INPUT_SELECTORS = {
    'input[name="ipv61_prefix_len_wan"]': selector(
        count=1,
        visible=True,
        background_image="none",
        background_color=DARK_SURFACE,
        background_color_not=LEGACY_INPUT_GREYS,
        background_dark=True,
    ),
}

IPV61_HIDDEN_SELECTORS = {
    'input[name="ipv61_prefix_len_wan"]': selector(
        count=1,
        visible=False,
        background_image="none",
        background_color=DARK_SURFACE,
        background_color_not=LEGACY_INPUT_GREYS,
        background_dark=True,
    ),
}

PARENTAL_EVALS = [
    (
        "typeof addRow_main === 'function' && "
        "typeof deleteRow_main === 'function' && "
        "typeof gen_lantowanTable === 'function'",
        "true",
    ),
    (
        "Array.from(document.querySelectorAll('#mainMenu .menu')).every("
        "function (e, i, all) { return i === 0 || "
        "e.getBoundingClientRect().top >= "
        "all[i - 1].getBoundingClientRect().bottom; })",
        "true",
    ),
]

APP_SELECTORS = {
    ".app_list": selector(min_count=3, min_visible=3),
    ".app_list::after": selector(
        min_count=3,
        min_visible=3,
        content_present=True,
        mask_contains="webui-modern/icons/",
        background_color_not="rgba(0, 0, 0, 0)",
    ),
    ".app_list::before": selector(
        min_count=3,
        min_visible=3,
        background_contains="circle.svg",
    ),
}

PARENTAL_SELECTORS = {
    ".parental_table": selector(count=1, visible=True),
    ".parental_table > tbody > tr": selector(min_count=3, min_visible=3),
    ".parental_table .edit_btn": selector(visible=True),
    ".parental_table .remove_btn": selector(visible=True),
    ".parental_table .add_btn": selector(visible=True),
}

PARENTAL_EMPTY_SELECTORS = {
    ".parental_table": selector(count=1, visible=True),
    ".parental_table > tbody > tr > td[colspan]": selector(
        visible=True, text_contains="No data in table."
    ),
}

LOGIN_SELECTORS = {
    "#login_filed": selector(count=1, visible=True),
}

# The light login card keeps data-webui-theme="modern" and adds the light
# variant; the page/card/title/body colours come from the light login file.
# Hidden states (.nologin, captcha) still report computed colours.
LIGHT_LOGIN_SELECTORS = {
    "body.wrapper": selector(count=1, background_color=LIGHT_BG),
    "#login_filed": selector(count=1, visible=True),
    ".div_table.main_field_gap": selector(
        count=1, visible=True, background_color=LIGHT_SURFACE
    ),
    ".title_name": selector(count=1, visible=True, color=LIGHT_ACCENT),
    ".signin_hint": selector(count=1, visible=True, color=LIGHT_ACCENT),
    "#login_filed .p1": selector(min_count=1, min_visible=1, color=LIGHT_TEXT),
    ".nologin": selector(
        min_count=2, background_color=LIGHT_SURFACE_ALT, color=LIGHT_TEXT
    ),
    "#captcha_img_div": selector(count=1, background_color=LIGHT_SURFACE),
    "input.button": selector(
        count=1, visible=True, background_color=LIGHT_ACCENT, color=LIGHT_SURFACE
    ),
}

LOGIN_SHORT_SELECTORS = {
    ".div_table.main_field_gap": selector(visible=True, max_top=20),
    "#login_filed": selector(count=1, visible=True),
    "#error_status_field": selector(
        visible=True, text_contains="Invalid username or password"
    ),
    "body.wrapper::after": selector(display="none"),
}

IPV6_EMPTY_SELECTORS = {
    "#ipv6config": selector(text_contains="IPv6 Not enabled."),
    "#ipv6config tr": selector(min_count=2),
}

IPV6_ENABLED_SELECTORS = {
    "#ipv6config": selector(text_contains="Native"),
    "#ipv6config tr": selector(min_count=3),
    '#ipv6clientsblock span[style*="color:#FFCC00"]': selector(
        min_count=1,
        visible=True,
        color="rgb(179, 179, 179)",
        color_not="rgb(255, 204, 0)",
    ),
}

VPN_SECTION_TABLES = (
    "#pptpserver",
    "#ovpnserver1",
    "#ovpnserver2",
    "#ipsecsrv",
    "#wgserver",
    "#ovpnclient1",
    "#ovpnclient2",
    "#ovpnclient3",
    "#ovpnclient4",
    "#ovpnclient5",
    "#vpnc",
    "#wgclient1",
    "#wgclient2",
    "#wgclient3",
    "#wgclient4",
    "#wgclient5",
)
VPN_SECTION_SELECTOR = ", ".join(VPN_SECTION_TABLES)

VPN_INACTIVE_SELECTORS = {
    "#ovpnserver1": selector(count=1, visible=False),
    "#pptpserver": selector(count=1, visible=False),
    "#pptp_Block": selector(count=1, visible=False),
    "#ovpnserver2": selector(count=1, visible=False),
    "#ovpnclient1": selector(count=1, visible=False),
    "#ovpnclient2": selector(count=1, visible=False),
    "#ovpnclient3": selector(count=1, visible=False),
    "#ovpnclient4": selector(count=1, visible=False),
    "#ovpnclient5": selector(count=1, visible=False),
    # The whole page must have no visible VPN section when nothing is running.
    VPN_SECTION_SELECTOR: selector(count=len(VPN_SECTION_TABLES), visible=False),
}

VPN_CONFIGURED_SELECTORS = {
    "#ovpnserver1": selector(visible=True),
    "#ovpnserver1_Block .FormTable_table:first-of-type tr": selector(
        min_count=2, min_visible=2
    ),
}

# The tab bar overlaps the form's top edge; the first tab covers the form's
# top-left corner, so it must stay square to avoid a stray border sliver.
TAB_CORNER_EVAL = (
    "getComputedStyle(document.querySelector('#tabMenu + table .FormTitle'))"
    ".borderTopLeftRadius",
    "0px",
)

FIREWALL_SELECTORS = {
    "#FormTitle": selector(count=1, visible=True),
    "#tabMenu .tabClicked": selector(count=1, visible=True),
}

# Dense rule grids must not widen the 760px form and squeeze the menu column.
FIREWALL_GRID_EVAL = (
    "(function () {"
    "var f = document.querySelector('#FormTitle').getBoundingClientRect();"
    "var t = document.querySelector('#tabMenu .tabClicked').getBoundingClientRect();"
    "var n = document.querySelector('#tabMenu').getBoundingClientRect();"
    "var m = document.querySelector('#mainMenu').getBoundingClientRect();"
    "return f.width <= 760.5 && Math.abs(f.x - t.x) < 1"
    " && Math.abs(f.right - n.right) < 1 && m.width >= 201.5;"
    "})()",
    "true",
)

ADVANCED_SYSTEM_SELECTORS = {
    "#webui_theme_mode_tr": selector(visible=True),
    "#webui_theme_mode": selector(selected_value=MODERN),
}

# Light shell palette: body canvas and the white banner surface. Every light
# admin page gets these; the text/title/muted contrast is asserted in the
# visual fixture, while the real pages assert the opaque surfaces.
LIGHT_SHELL_SELECTORS = {
    "body": selector(
        count=1,
        background_color=LIGHT_BG,
        color=LIGHT_TEXT,
        min_contrast=4.5,
    ),
    ".banner1": selector(
        count=1,
        visible=True,
        background_color=LIGHT_SURFACE,
        color=LIGHT_TEXT,
        min_contrast=4.5,
    ),
}

# The Network Map centre cards are presentational td[bgcolor="#444f53"]
# fills; light repaints them on --wm-surface-alt.
LIGHT_INDEX_CARD_SELECTORS = {
    "#single_wan_status": selector(
        count=1,
        visible=True,
        background_color=LIGHT_SURFACE_ALT,
        color=LIGHT_TEXT,
        min_contrast=4.5,
    ),
    "#clients_td": selector(
        count=1,
        visible=True,
        background_color=LIGHT_SURFACE_ALT,
    ),
}

# APP_Installation.asp builds #FormTitle.app_table; light repaints the legacy
# #4d595d panel and its description text.
LIGHT_APP_SELECTORS = {
    ".app_table": selector(
        count=1,
        visible=True,
        background_color=LIGHT_SURFACE,
        color=LIGHT_TEXT,
        min_contrast=4.5,
    ),
    ".app_name a": selector(min_count=2, min_visible=2, color=LIGHT_ACCENT),
    ".app_desc": selector(min_count=2, min_visible=2, color=LIGHT_TEXT_MUTED),
}

# Parental Controls keeps the legacy warning yellow outside #mainTable_table,
# and its read-only System Time input uses the light input surface.
LIGHT_PARENTAL_SELECTORS = {
    "#desc_note": selector(count=1, visible=True, color=LIGHT_WARNING),
    "#desc_note_item a": selector(count=1, color=LIGHT_WARNING),
    "#system_time": selector(
        count=1,
        background_color=LIGHT_SURFACE_ALT,
        color=LIGHT_TEXT,
        min_contrast=4.5,
    ),
}

# The System page's FormTable is the shared light table surface.
LIGHT_SYSTEM_SELECTORS = {
    ".FormTable tbody td": selector(
        min_count=3,
        min_visible=3,
        background_color=LIGHT_SURFACE,
        color=LIGHT_TEXT,
        min_contrast=4.5,
    ),
}

# Configured VPN rows write inline color: cyan on a white table surface.
LIGHT_VPN_SELECTORS = {
    ".FormTable_table span[style*='color: cyan']": selector(
        min_count=3,
        min_visible=1,
        color=LIGHT_TEXT_MUTED,
        min_contrast=4.5,
        contrast_background=LIGHT_SURFACE,
    ),
}

LIGHT_PAGE_EXTRA_SELECTORS = {
    "/index.asp": LIGHT_INDEX_CARD_SELECTORS,
    "/APP_Installation.asp": LIGHT_APP_SELECTORS,
    "/ParentalControl.asp": LIGHT_PARENTAL_SELECTORS,
    "/Advanced_System_Content.asp": LIGHT_SYSTEM_SELECTORS,
}

# Selectors that only apply to one modern scenario's light twin.
LIGHT_SCENARIO_PAGE_SELECTORS = {
    ("modern-vpn-configured", "/Advanced_VPNStatus.asp"): LIGHT_VPN_SELECTORS,
}

LIGHT_CAPTCHA_EVAL = (
    "getComputedStyle(document.getElementById('reCaptcha')).filter",
    "brightness(0)",
)

REGRESSION_SELECTORS = {
    "#mainTable_table": selector(count=1, visible=True),
    "#mainTable_table tr": selector(min_count=1),
}

SCENARIOS = [
    scenario(
        "legacy-admin", "legacy", "rt-ax82u", LEGACY,
        [
            page("/index.asp"),
            page("/APP_Installation.asp"),
            page("/Advanced_System_Content.asp"),
            page("/Advanced_VPNStatus.asp"),
            page("/Main_IPV6Status_Content.asp"),
            page("/Advanced_IPv6_Content.asp"),
            page("/Main_Login.asp", LOGIN_SELECTORS, banner=False),
        ],
    ),
    scenario(
        "legacy-regressions", "legacy", "rt-ax82u", LEGACY,
        [
            page("/ParentalControl.asp"),
            page("/AiProtection_WebProtector.asp"),
            page("/YandexDNS.asp"),
        ],
        args=[
            "--nvram", "MULTIFILTER_ALL=1",
            "--nvram", "MULTIFILTER_ENABLE=1",
            "--nvram", "MULTIFILTER_MAC=AA:BB:CC:DD:EE:01",
            "--nvram", "MULTIFILTER_DEVICENAME=Test-Laptop",
            "--nvram", "MULTIFILTER_MACFILTER_DAYTIME_V2=<1>",
            "--nvram", "wrs_enable=1",
            "--nvram", "yadns_enable_x=1",
        ],
    ),
    # The TUF build replaces the base state.js/Main_Login.asp with the TUF_UI
    # overlay, which is branded legacy code and never sets data-webui-theme.
    # Its absolute-positioned banner/navigation overlap and the oversized TUF
    # logo are pre-existing layout, so only the standard rt-ax82u pages assert
    # banner containment/overlap.
    scenario(
        "branded-tuf", "branded", "tuf-ax5400", MODERN,
        [
            page("/index.asp", theme=False),
            page("/Advanced_System_Content.asp", theme=False),
            page(
                "/Main_Login.asp",
                LOGIN_SELECTORS,
                theme=False,
                modern_links=0,
                banner=False,
            ),
        ],
        banner_overlap=False,
        allow_out_of_bounds=("img",),
    ),
    # The same branded gate with modern-light stored must still render legacy
    # login with no variant and zero modern stylesheets.
    scenario(
        "branded-tuf-light", "branded", "tuf-ax5400", MODERN_LIGHT,
        [
            page(
                "/Main_Login.asp",
                LOGIN_SELECTORS,
                theme=False,
                modern_links=0,
                banner=False,
            ),
        ],
        banner_overlap=False,
    ),
    scenario(
        "branded-tuf-wrt6", "branded", "tuf-ax5400", WRT6,
        [
            page("/index.asp", theme=False),
            page("/Advanced_System_Content.asp", theme=False),
            page(
                "/Main_Login.asp",
                LOGIN_SELECTORS,
                theme=False,
                modern_links=0,
                banner=False,
            ),
        ],
        banner_overlap=False,
        allow_out_of_bounds=("img",),
    ),
]

for feature in ("tuf", "TS_UI", "UI4", "business", "proart"):
    for theme in (MODERN, MODERN_LIGHT, WRT6, WRT6_DARK):
        suffix = (
            "-light" if theme == MODERN_LIGHT
            else "-wrt6-black" if theme == WRT6_DARK
            else "-wrt6" if theme == WRT6
            else ""
        )
        SCENARIOS.append(
            scenario(
                "branded-feature-" + feature + suffix, "branded", "rt-ax82u",
                theme,
                [page("/Main_Login.asp", LOGIN_SELECTORS, theme=LEGACY,
                      banner=False)],
                args=["--feature", feature + "=1"],
            )
        )

for name, key, value in (
    ("branded-cobrand", "CoBrand", "1"),
    ("branded-gd", "territory_code", "GD/01"),
):
    for theme in (MODERN, MODERN_LIGHT, WRT6, WRT6_DARK):
        suffix = (
            "-light" if theme == MODERN_LIGHT
            else "-wrt6-black" if theme == WRT6_DARK
            else "-wrt6" if theme == WRT6
            else ""
        )
        SCENARIOS.append(
            scenario(
                name + suffix, "branded", "rt-ax82u", theme,
                [page("/Main_Login.asp", LOGIN_SELECTORS, theme=LEGACY,
                      banner=False)],
                args=["--nvram", key + "=" + value],
            )
        )


# Asuswrt 6 skin: the palette is checked statically by check_static.py, and
# these real-page probes prove the same colours actually reach the DOM.
WRT6_INDEX_SELECTORS = {
    ".banner1": selector(
        count=1,
        visible=True,
        background_color=WRT6_SURFACE,
        border_radius="18px 18px 0px 0px",
    ),
    ".wrt6_fw_version": selector(
        count=1,
        visible=True,
        background_color=WRT6_SURFACE_ALT,
        border_color=WRT6_BORDER,
        color=WRT6_TEXT_BODY,
        min_contrast=4.5,
        contrast_background=WRT6_SURFACE_ALT,
    ),
    "#wrt6_firmver": selector(
        count=1,
        visible=True,
        color=WRT6_ACCENT,
        min_contrast=4.5,
        contrast_background=WRT6_SURFACE_ALT,
    ),
    # The rail and page column meet the square status band, so their top
    # corners are square; only the shell's bottom corners stay rounded.
    ".content > tbody > tr > td:nth-child(1)": selector(
        count=1,
        visible=True,
        background_color=WRT6_SURFACE,
        border_radius="0px 0px 0px 18px",
    ),
    ".content > tbody > tr > td:nth-child(3)": selector(
        count=1,
        visible=True,
        background_color=WRT6_SURFACE,
        background_image="none",
        border_radius="0px 0px 18px",
    ),
    ".statusBar": selector(
        background_color=WRT6_SURFACE,
    ),
    ".menuClicked": selector(
        background_color=WRT6_ACCENT,
        color="rgb(255, 255, 255)",
        border_radius="10px",
        min_contrast=4.5,
    ),
    ".menu_Split": selector(
        color=WRT6_TEXT_SUBTLE,
        min_contrast=4.5,
        contrast_background=WRT6_SURFACE,
    ),
    ".button_gen": selector(
        background_color=WRT6_ACCENT,
        color="rgb(255, 255, 255)",
        border_radius="10px",
        min_contrast=4.5,
    ),
    ".radio_hint": selector(
        background_color="rgb(255, 246, 232)",
        color="rgb(194, 65, 12)",
    ),
    "#single_wan_icon": selector(
        count=1,
        visible=True,
        background_color=WRT6_SURFACE,
        border_radius="16px 0px 0px 16px",
    ),
    "#single_wan_status": selector(
        background_color=WRT6_SURFACE,
        border_radius="0px 16px 16px 0px",
    ),
    ".statusTitle": selector(
        background_color=WRT6_SURFACE,
        color=WRT6_TEXT_STRONG,
    ),
    ".copyright": selector(
        color=WRT6_TEXT_SUBTLE,
        min_contrast=4.5,
        contrast_background=WRT6_BG,
    ),
}

# The status header must line up with the iframe body; the map halves must
# join without an inner border and keep readable padding.  Non-index pages
# return true so the same eval can ride along with the whole admin scenario.
WRT6_INDEX_EVAL = (
    "(function () {"
    "var status = document.querySelector('#single_wan_status');"
    "if (!status) return true;"
    "var menus = document.querySelectorAll('#mainMenu .menu');"
    "var rail = document.querySelector('.content > tbody > tr > td:nth-child(2)')"
    ".getBoundingClientRect();"
    "var clicked = document.querySelector('.menuClicked');"
    "var menuFits = clicked && Array.prototype.every.call(menus, function (m) {"
    "var r = m.getBoundingClientRect();"
    "return r.width <= rail.width - 20 && r.right <= rail.right - 10;"
    "}) && Math.abs(clicked.getBoundingClientRect().width -"
    "menus[0].getBoundingClientRect().width) < 1;"
    "var title = document.querySelector('.statusTitle').getBoundingClientRect();"
    "var body = document.querySelector('.NM_radius_bottom_container')"
    ".getBoundingClientRect();"
    "var icon = document.querySelector('#single_wan_icon');"
    "var cs = getComputedStyle(status);"
    "var ics = getComputedStyle(icon);"
    "var hint = document.querySelector('.radio_hint');"
    "var hintFits = !hint || hint.getBoundingClientRect().right <= "
    "hint.parentElement.getBoundingClientRect().right + 1;"
    "var nm = document.querySelector('#NM_table').getBoundingClientRect();"
    "var banner = document.querySelector('.banner1').getBoundingClientRect();"
    "var strip = document.querySelector('.statusBar');"
    "var stripBottom = strip ? strip.getBoundingClientRect().bottom : "
    "banner.bottom;"
    "var pageClear = nm.top >= banner.bottom - 1 && "
    "nm.top >= stripBottom - 1;"
    "return menuFits && pageClear && "
    "Math.abs(title.left - body.left) < 1 && "
    "Math.abs(title.right - body.right) < 1 && "
    "parseFloat(cs.paddingLeft) >= 10 && "
    "cs.borderLeftWidth === '0px' && "
    "ics.borderRightWidth === '0px' && "
    "ics.borderTopLeftRadius === '16px' && hintFits;"
    "})()"
)

WRT6_SYSTEM_SELECTORS = {
    ".formfonttitle": selector(
        color=WRT6_TEXT_STRONG,
        font_size="20px",
        font_family_contains="Roboto",
    ),
    ".FormTable": selector(
        background_color=WRT6_SURFACE,
        border_radius="12px",
        font_family_contains="Roboto",
    ),
    "select[name=webui_theme_mode]": selector(
        selected_value=WRT6,
        background_color=WRT6_SURFACE,
        border_radius="8px",
    ),
    ".button_gen": selector(
        background_color=WRT6_ACCENT,
        color="rgb(255, 255, 255)",
        border_radius="10px",
    ),
    ".FormTable td span[style*='width: 250px']": selector(
        color=WRT6_TEXT_BODY,
        min_contrast=4.5,
        contrast_background=WRT6_SURFACE,
    ),
}

WRT6_LOGIN_SELECTORS = {
    ".div_table.main_field_gap": selector(
        background_color=WRT6_SURFACE,
        border_radius="20px",
    ),
    "input.button": selector(
        background_color=WRT6_ACCENT,
        color="rgb(255, 255, 255)",
        border_radius="10px",
    ),
    "input[name=login_passwd]": selector(
        background_color="rgb(255, 255, 255)",
        border_color="rgb(208, 213, 221)",
        border_radius="10px",
        font_family_contains="Roboto",
    ),
    ".title_name": selector(
        color=WRT6_TEXT_STRONG,
        font_family_contains="Roboto",
    ),
}

# The hover-only language menu is forced open. Its <dd> rows must read as one
# panel: trigger-width rows, no gaps between them and rounded panel ends.
WRT6_LANGUAGE_SELECTORS = {
    "ul.navigation li dt": selector(
        count=1,
        visible=True,
        background_color=WRT6_SURFACE,
        border_radius="10px",
    ),
    "ul.navigation li dd": selector(
        min_count=2,
        min_visible=2,
        background_color=WRT6_SURFACE,
        border_radius="10px 10px 0px 0px",
    ),
    "ul.navigation li dd:last-of-type": selector(
        background_color=WRT6_SURFACE,
        border_radius="0px 0px 10px 10px",
    ),
    "ul.navigation li dd a": selector(
        color=WRT6_TEXT_BODY,
        min_contrast=4.5,
        contrast_background=WRT6_SURFACE,
    ),
}

WRT6_LANGUAGE_EVAL = (
    "(function () {"
    "var dt = document.querySelector('ul.navigation li dt').getBoundingClientRect();"
    "var rows = Array.prototype.map.call("
    "document.querySelectorAll('ul.navigation li dd'),"
    "function (row) { return row.getBoundingClientRect(); });"
    "var aligned = rows.every(function (row) {"
    "return Math.abs(row.left - dt.left) < 1 && "
    "Math.abs(row.width - dt.width) < 1; });"
    "var flush = rows.every(function (row, i) {"
    "return i === 0 || Math.abs(row.top - rows[i - 1].bottom) < 1; });"
    "return aligned + ',' + flush;"
    "})()"
)
WRT6_LANGUAGE_STACK_EVAL = (
    "(function () {"
    "var row = document.querySelector('ul.navigation li dd');"
    "var rect = row.getBoundingClientRect();"
    "var el = document.elementFromPoint(rect.left + rect.width / 2,"
    "rect.top + rect.height / 2);"
    "return !!(el && el.closest('ul.navigation'));"
    "})()"
)

SCENARIOS.append(
    scenario(
        "wrt6-admin",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [
            page("/index.asp", WRT6_INDEX_SELECTORS),
            page("/Advanced_System_Content.asp", WRT6_SYSTEM_SELECTORS),
            page(
                "/APP_Installation.asp",
                {
                    ".radio_hint": selector(
                        background_color="rgb(255, 246, 232)",
                        color="rgb(194, 65, 12)",
                    ),
                    ".app_table": selector(visible=True),
                    "#app_table > table": selector(max_left=390),
                },
            ),
            page(
                "/ParentalControl.asp",
                {
                    ".radio_hint": selector(
                        background_color="rgb(255, 246, 232)",
                        color="rgb(194, 65, 12)",
                    ),
                },
            ),
            page("/Main_Login.asp", WRT6_LOGIN_SELECTORS, banner=False),
        ],
        evals=[(WRT6_INDEX_EVAL, "true")],
        dom_theme=MODERN,
    )
)
SCENARIOS.append(
    scenario(
        "wrt6-language",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [page("/index.asp", WRT6_LANGUAGE_SELECTORS)],
        styles=[LANGUAGE_OPEN_STYLE],
        evals=[
            (WRT6_LANGUAGE_EVAL, "true,true"),
            (WRT6_LANGUAGE_STACK_EVAL, "true"),
        ],
        allow_out_of_bounds=(".navigation",),
        dom_theme=MODERN,
    )
)
SCENARIOS.append(
    scenario(
        "wrt6-1024",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [
            page("/index.asp", {".content": selector(visible=True)}),
            page("/Advanced_System_Content.asp", {".FormTable": selector(visible=True)}),
        ],
        window_size="1024,900",
        dom_theme=MODERN,
    )
)
SCENARIOS.append(
    scenario(
        "wrt6-rt-ax92u",
        "wrt6",
        "rt-ax92u",
        WRT6,
        [
            page("/index.asp", {".banner1": selector(visible=True)}),
            page("/Advanced_System_Content.asp", {".FormTable": selector(visible=True)}),
        ],
        dom_theme=MODERN,
    )
)

# Asuswrt 6 control geometry and per-page surfaces. Each eval scenario owns a
# single page because scenario evals run on every page it contains.
WRT6_CONTROL_EVAL = (
    "(()=>{const s=getComputedStyle(document.querySelector("
    "'#ruleForm input.input_32_table'));return s.height+','+s.padding+','"
    "+s.boxSizing;})()"
)
WRT6_INLINE_SHADOW_EVAL = (
    "(function(){var host=document.querySelector('#FormTitle td')"
    "||document.querySelector('#FormTitle')||document.body;"
    "var probe=document.createElement('span');"
    "probe.style.color='rgb(52, 64, 84)';"
    "probe.style.boxShadow='rgb(255, 204, 0) 0px 1px 0px 0px inset';"
    "probe.style.backgroundColor='rgb(255, 204, 0)';"
    "probe.textContent='probe';"
    "host.appendChild(probe);"
    "var color=getComputedStyle(probe).color;"
    "probe.remove();"
    "return color;"
    "})()"
)
WRT6_INLINE_INPUT_EVAL = (
    "(function(){"
    "var host=document.querySelector('#FormTitle');"
    "var wrap=document.createElement('div');"
    "wrap.innerHTML='<select class=\"input_option\" id=\"__probe_sel\">"
    "<option>One</option></select>"
    "<input class=\"input_32_table\" id=\"__probe_in\" type=\"password\" "
    "style=\"background-color:#596E74\">"
    "<input class=\"input_32_table\" id=\"__probe_dis\" disabled "
    "style=\"background-color:#CCCCCC\">';"
    "host.appendChild(wrap);"
    "var sel=getComputedStyle(document.getElementById('__probe_sel'));"
    "var inp=getComputedStyle(document.getElementById('__probe_in'));"
    "var dis=getComputedStyle(document.getElementById('__probe_dis'));"
    "var ok=sel.appearance==='none' && sel.paddingRight==='28px' && "
    "sel.backgroundImage.indexOf('linear-gradient')>=0 && "
    "inp.backgroundColor!=='rgb(89, 110, 116)' && "
    "dis.backgroundColor!=='rgb(204, 204, 204)';"
    "wrap.remove();"
    "return ok;"
    "})()"
)
WRT6_SHELL_EVAL = (
    "(()=>{const cell=document.querySelector("
    "'.content > tbody > tr > td:nth-child(3)');"
    "const c=document.querySelector('.content').getBoundingClientRect();"
    "const f=document.querySelector('#FormTitle').getBoundingClientRect();"
    "const t=cell.getBoundingClientRect();"
    "const m=cell.previousElementSibling.getBoundingClientRect();"
    "return Math.round(f.width)+','+Math.round(c.width)+','"
    "+Math.round(f.left-m.right)+','+Math.round(t.right-f.right)+','"
    "+Math.round(c.right-t.right);})()"
)
WRT6_SPEED_EVAL = (
    "(()=>{const f=document.getElementById('internetSpeed_iframe');"
    "const d=f.contentDocument;"
    "return getComputedStyle(d.querySelector('.function_title_pc')).color+','"
    "+getComputedStyle(d.querySelector('#history_desc')).color+','"
    "+getComputedStyle(d.querySelector('.wan_notice')).color;})()"
)
WRT6_SPEED_THEME_EVAL = (
    "(()=>{const f=document.getElementById('internetSpeed_iframe');"
    "const d=f.contentDocument;"
    "return getComputedStyle(d.querySelector('.speedTest_div')).backgroundColor+','"
    "+getComputedStyle(d.querySelector('.level_ping_div')).backgroundColor+','"
    "+getComputedStyle(d.querySelector('.history_title')).color;})()"
)
WRT6_ICON_EVAL = (
    "(()=>getComputedStyle(document.querySelector('.AiProtection_01'))"
    ".maskSize)()"
)
WRT6_YANDEX_EVAL = (
    "(()=>getComputedStyle(document.querySelector('#yadns_desc img'))"
    ".filter)()"
)
WRT6_VPNC_EVAL = (
    "(function(){var f=document.getElementById('vpnc_iframe');"
    "if(!f||!f.contentDocument) return 'no iframe';"
    "var d=f.contentDocument;"
    "var t=d.querySelector('.function_desc_container .title');"
    "var b=d.querySelector('.get_start_container .main_info_container .add_btn');"
    "if(!t||!b) return 'missing';"
    "return getComputedStyle(t).color+','+getComputedStyle(b).backgroundColor;"
    "})()"
)

SCENARIOS.append(
    scenario(
        "wrt6-controls",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [page("/Advanced_LAN_Content.asp")],
        evals=[
            (WRT6_CONTROL_EVAL, "36px,0px 10px,border-box"),
            (WRT6_INLINE_SHADOW_EVAL, "rgb(52, 64, 84)"),
            (WRT6_INLINE_INPUT_EVAL, "true"),
        ],
        dom_theme=MODERN,
    )
)
SCENARIOS.append(
    scenario(
        "wrt6-pages",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [
            page(
                "/Advanced_FirmwareUpgrade_Content.asp",
                {
                    # 3004 renders the AiMesh router row and replaces
                    # #fw_version_tr, so the release note is .checkFWCurrent.
                    ".checkFWCurrent": selector(
                        count=1,
                        visible=True,
                        color=WRT6_ACCENT,
                        min_contrast=4.5,
                        contrast_background=WRT6_SURFACE,
                    ),
                    "#linkpage_div": selector(
                        background_color=WRT6_ACCENT,
                        color="rgb(255, 255, 255)",
                        border_radius="10px",
                    ),
                },
            ),
            page(
                "/Advanced_Firewall_Content.asp",
                {
                    "#svc_hint_div span": selector(
                        color=WRT6_WARNING,
                        min_contrast=4.5,
                        contrast_background=WRT6_SURFACE,
                    ),
                },
            ),
            # The 3004 firewall page has inline warnings only; OpenVPN Client
            # carries the real .hint-color warning spans.
            page(
                "/Advanced_OpenVPNClient_Content.asp",
                {
                    ".hint-color": selector(
                        min_count=1,
                        min_visible=1,
                        color=WRT6_WARNING,
                        min_contrast=4.5,
                        contrast_background=WRT6_SURFACE,
                    ),
                    "#ovpnfile": selector(
                        color=WRT6_TEXT_BODY,
                        min_contrast=4.5,
                        contrast_background=WRT6_SURFACE,
                    ),
                },
            ),
            # 3004 has icon_help on the DDNS form rather than Advanced_LAN.
            page(
                "/Advanced_ASUSDDNS_Content.asp",
                {
                    ".icon_help": selector(
                        count=1,
                        visible=True,
                        background_color=WRT6_SURFACE_ALT,
                        border_color=WRT6_BORDER,
                        border_radius="50%",
                    ),
                },
            ),
            page(
                "/AiProtection_IntrusionPreventionSystem.asp",
                {
                    "#vulner_table": selector(
                        background_color=WRT6_SURFACE,
                        color=WRT6_TEXT_BODY,
                        min_contrast=4.5,
                        contrast_background=WRT6_SURFACE,
                    ),
                },
            ),
            page(
                "/QoS_EZQoS.asp",
                {
                    "#content_title": selector(
                        color=WRT6_TEXT_STRONG,
                        min_contrast=4.5,
                        contrast_background=WRT6_SURFACE,
                    ),
                },
            ),
            page(
                "/TrafficAnalyzer_Statistic.asp",
                {
                    ".analysis_bg:not(#client_all_info_block)": selector(
                        background_color=WRT6_SURFACE,
                        color=WRT6_TEXT_BODY,
                    ),
                    ".block_filter_pressed": selector(
                        background_color=WRT6_ACCENT,
                        color="rgb(255, 255, 255)",
                    ),
                    ".block_filter": selector(
                        background_color=WRT6_SURFACE_ALT,
                        color=WRT6_TEXT_BODY,
                    ),
                    "#top5_info_block": selector(
                        background_color=WRT6_SURFACE_ALT,
                        color=WRT6_TEXT_BODY,
                    ),
                },
                # The preview mock serves empty traffic arrays; the page's
                # chart code then throws while rendering.
                allow_errors=(
                    r"all_client_traffic\.sort is not a function",
                    r"Unexpected token ';'",
                ),
            ),
            page(
                "/Main_Analysis_Content.asp",
                {
                    "#textarea": selector(
                        background_color=WRT6_SURFACE_ALT,
                        color=WRT6_TEXT_STRONG,
                        border_radius="10px",
                    ),
                },
            ),
            page(
                "/AiMesh.asp",
                {
                    ".aimesh_tab": selector(
                        color=WRT6_TEXT_BODY,
                        min_contrast=4.5,
                        contrast_background=WRT6_SURFACE,
                    ),
                },
                # The mock returns an empty cfg_clientlist; AiMesh expects the
                # array the real router sends.
                allow_errors=(
                    r"aimesh_data\.cfg_clientlist\.filter is not a function",
                ),
            ),
            page(
                "/Advanced_DHCP_Content.asp",
                {
                    "span.csv_action": selector(
                        color=WRT6_ACCENT,
                        min_contrast=4.5,
                        contrast_background=WRT6_SURFACE,
                    ),
                },
            ),
            page(
                "/GameBoost.asp",
                {
                    "#FormTitle.GB_background_rt .formfonttitle div": selector(
                        color=WRT6_TEXT_STRONG,
                        min_contrast=4.5,
                        contrast_background=WRT6_SURFACE,
                    ),
                    ".function_name": selector(
                        min_count=2,
                        min_visible=2,
                        color=WRT6_TEXT_STRONG,
                        min_contrast=4.5,
                        contrast_background=WRT6_SURFACE,
                    ),
                    ".function_desc": selector(
                        min_count=2,
                        min_visible=2,
                        color=WRT6_TEXT_STRONG,
                        min_contrast=4.5,
                        contrast_background=WRT6_SURFACE,
                    ),
                },
            ),
            page(
                "/Advanced_PortTrigger_Content.asp",
                {
                    ".tableApi_table th": selector(
                        background_color=WRT6_SURFACE_ALT,
                        color=WRT6_TEXT_BODY,
                    ),
                    ".tableApi_table .data_tr td": selector(
                        color=WRT6_WARNING,
                        min_contrast=4.5,
                        contrast_background=WRT6_SURFACE,
                    ),
                },
            ),
            page(
                "/Advanced_Notification_Content.asp",
                {
                    ".control_bg": selector(
                        background_color=WRT6_SURFACE_ALT,
                        color=WRT6_TEXT_BODY,
                        border_radius="10px",
                    ),
                },
                allow_errors=(r"NTDB_info is not defined",),
            ),
            page(
                "/AiProtection_MaliciousSitesBlocking.asp",
                {
                    "#vulner_table": selector(
                        background_color=WRT6_SURFACE,
                        color=WRT6_TEXT_BODY,
                    ),
                },
            ),
            page(
                "/device-map/router.asp",
                {
                    "input.input-size-25": selector(
                        background_color=WRT6_SURFACE,
                        border_color=WRT6_BORDER_STRONG,
                        color=WRT6_TEXT_STRONG,
                        border_radius="8px",
                    ),
                },
                banner=False,
                allow_errors=(
                    r"_cap\.trim is not a function",
                    r"Cannot read properties of undefined \(reading 'id'\)",
                ),
            ),
            page(
                "/GameProfile.asp",
                {
                    ".border-container": selector(
                        background_color=WRT6_DARK_SURFACE,
                    ),
                    ".description-container": selector(
                        color=WRT6_DARK_TEXT_BODY,
                    ),
                    ".title-content": selector(
                        color=WRT6_DARK_TEXT_STRONG,
                    ),
                },
            ),
            page(
                "/Advanced_AiDisk_ftp.asp",
                {
                    "#accountMask": selector(
                        background_color=WRT6_SURFACE_RAISED,
                    ),
                    ".AiDiskTable": selector(
                        background_color=WRT6_SURFACE,
                        color=WRT6_TEXT_BODY,
                    ),
                },
            ),
        ],
        dom_theme=MODERN,
    )
)
SCENARIOS.append(
    scenario(
        "wrt6-shell",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [page("/Advanced_Firewall_Content.asp")],
        evals=[(WRT6_SHELL_EVAL, "755,998,12,12,0")],
        dom_theme=MODERN,
    )
)
SCENARIOS.append(
    scenario(
        "wrt6-vpn-shell",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [page("/Advanced_VPNStatus.asp")],
        evals=[(WRT6_SHELL_EVAL, "755,998,12,12,0")],
        dom_theme=MODERN,
    )
)
SCENARIOS.append(
    scenario(
        "wrt6-speed",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [page("/AdaptiveQoS_InternetSpeed.asp")],
        evals=[
            (
                WRT6_SPEED_EVAL,
                "rgb(16, 24, 40),rgb(16, 24, 40),rgb(194, 65, 12)",
            ),
            (
                WRT6_SPEED_THEME_EVAL,
                "rgb(255, 255, 255),rgb(245, 247, 250),rgb(102, 112, 133)",
            ),
        ],
        dom_theme=MODERN,
    )
)
SCENARIOS.append(
    scenario(
        "wrt6-icons",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [
            page(
                "/AiProtection_HomeProtection.asp",
                {
                    "#FormTitle .block_bg div[style*='font-size: 14px;color:#FC0']": selector(
                        min_count=1,
                        min_visible=1,
                        color=WRT6_TEXT_SUBTLE,
                        min_contrast=4.5,
                        contrast_background=WRT6_SURFACE,
                    ),
                    "#mali_count": selector(
                        count=1,
                        color=WRT6_TEXT_STRONG,
                    ),
                },
            ),
        ],
        evals=[(WRT6_ICON_EVAL, "contain")],
        dom_theme=MODERN,
    )
)

SCENARIOS.append(
    scenario(
        "wrt6-dsl",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [
            page(
                "/index.asp",
                {
                    "#adsl_line_status": selector(
                        count=1,
                        visible=True,
                        mask_contains="webui-modern/icons/dsl.svg",
                        background_color_not=WRT6_ACCENT,
                    ),
                },
            ),
        ],
        args=["--feature", "dsl=1", "--nvram", "dsltmp_adslsyncsts=up"],
        dom_theme=MODERN,
    )
)
WRT6_WEBPROTECTOR_EVAL = (
    "(function(){"
    "var a=document.getElementById('pull_arrow');"
    "if(!a) return 'missing';"
    "a.style.display='inline-block';"
    "var s=getComputedStyle(a);"
    "var wrap=document.createElement('div');"
    "wrap.innerHTML='<input type=\"button\" class=\"remove_btn\">"
    "<input type=\"button\" class=\"edit_btn\">';"
    "document.querySelector('#FormTitle').appendChild(wrap);"
    "var r=getComputedStyle(wrap.querySelector('.remove_btn'));"
    "var e=getComputedStyle(wrap.querySelector('.edit_btn'));"
    "var ok=s.backgroundColor==='rgba(0, 0, 0, 0)' && "
    "s.borderTopWidth==='0px' && "
    "r.backgroundImage.indexOf('data:image/svg+xml')>=0 && "
    "e.backgroundImage.indexOf('data:image/svg+xml')>=0 && "
    "r.backgroundImage.indexOf('account')<0;"
    "wrap.remove();"
    "return ok;"
    "})()"
)
SCENARIOS.append(
    scenario(
        "wrt6-webprotector",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [
            page(
                "/AiProtection_WebProtector.asp",
                {
                    ".add_btn": selector(
                        count=1,
                        visible=True,
                        background_color=WRT6_SURFACE_ALT,
                        background_contains="data:image/svg+xml",
                        border_radius="8px",
                    ),
                },
            ),
        ],
        args=["--nvram", "wrs_enable=1"],
        evals=[(WRT6_WEBPROTECTOR_EVAL, "true")],
        dom_theme=MODERN,
    )
)
SCENARIOS.append(
    scenario(
        "wrt6-client-icon",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [
            page(
                "/ParentalControl.asp",
                {
                    ".parental_table .clientIcon": selector(
                        count=1,
                        visible=True,
                        background_color="rgba(0, 0, 0, 0)",
                    ),
                },
            ),
        ],
        args=list(PARENTAL_RULES),
        dom_theme=MODERN,
    )
)
WRT6_FIREWALL_EVAL = (
    "(function(){"
    "var tables=document.querySelectorAll('.FormTable_table.fw_input_grid');"
    "if(tables.length!==2) return false;"
    "var ok=true;"
    "Array.prototype.forEach.call(tables,function(t){"
    "var tb=t.getBoundingClientRect();"
    "var head=t.querySelector('thead td').getBoundingClientRect();"
    "if(head.left<tb.left-1 || head.right>tb.right+1) ok=false;"
    "var rows=t.querySelectorAll('tbody tr');"
    "if(rows.length<2){ok=false;return;}"
    "var cells=rows[1].children;"
    "var last=cells[cells.length-1].getBoundingClientRect();"
    "if(last.right<tb.right-1) ok=false;"
    "var prev=null;"
    "Array.prototype.forEach.call(cells,function(c){"
    "var cb=c.getBoundingClientRect();"
    "if(cb.left<tb.left-1 || cb.right>tb.right+1) ok=false;"
    "if(prev!==null && cb.left<prev-1) ok=false;"
    "prev=cb.right;"
    "var k=c.firstElementChild;"
    "if(k){var kb=k.getBoundingClientRect();"
    "if(kb.left<cb.left-1 || kb.right>cb.right+1) ok=false;}"
    "});"
    "});"
    "return ok;"
    "})()"
)
SCENARIOS.append(
    scenario(
        "wrt6-basic-firewall",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [page("/Advanced_BasicFirewall_Content.asp")],
        evals=[(WRT6_FIREWALL_EVAL, "true")],
        dom_theme=MODERN,
    )
)
WRT6_FIRMWARE_EVAL = (
    "(function(){"
    "var text=document.querySelector('#sig_update_date').getBoundingClientRect();"
    "var button=document.querySelector('#sig_check').getBoundingClientRect();"
    "return text.right<=button.left+1;"
    "})()"
)
SCENARIOS.append(
    scenario(
        "wrt6-firmware-sig",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [
            page(
                "/Advanced_FirmwareUpgrade_Content.asp",
                {
                    "#sig_ver_field": selector(count=1, visible=True),
                    "#sig_check": selector(count=1, visible=True),
                },
            ),
        ],
        args=[
            "--feature", "bwdpi=1",
            "--asp",
            'bwdpi_engine_status={"DpiEngine":1,"bwdpi_sig_ver":"2.538","sig_update_t":"1793840800"}',
        ],
        evals=[(WRT6_FIRMWARE_EVAL, "true")],
        dom_theme=MODERN,
    )
)
WRT6_AIMESH_EVAL = (
    "(function(){"
    "var n=document.querySelectorAll('link[href*=\"_WHITE.css\"]').length;"
    "var links=window.webuiTheme.variant==='dark' ? n===0 : n===2;"
    "gen_custom_select('Home');"
    "var pure=document.querySelector('.custom_pure_text');"
    "if(pure) pure.style.display='none';"
    "jQuery('.aimesh_bg').show();"
    "jQuery('.primary_info_bg .item_bg.signal').show();"
    "jQuery('.primary_info_bg .signal_hint_text').show();"
    "var tab=document.querySelector('.client_tab_bg div');"
    "tab.classList.add('clicked');"
    "var selected=document.querySelector('.custom_select_selected');"
    "var box=selected.getBoundingClientRect();"
    "var hintEl=document.querySelector('.signal_hint_text');"
    "var hint=hintEl.getBoundingClientRect();"
    "var tabColor=getComputedStyle(tab).color;"
    "var ok=links && tabColor==='rgb(255, 255, 255)' && "
    "box.bottom<=hint.top+1;"
    "selected.style.display='none';"
    "var input=document.querySelector('#input_location').getBoundingClientRect();"
    "var hint2=hintEl.getBoundingClientRect();"
    "return ok && input.bottom<=hint2.top+1;"
    "})()"
)
SCENARIOS.append(
    scenario(
        "wrt6-aimesh",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [
            page(
                "/AiMesh.asp",
                {
                    ".info_right": selector(
                        count=1,
                        background_color=WRT6_SURFACE,
                    ),
                    ".card_block_bg": selector(
                        min_count=1,
                        background_color=WRT6_SURFACE,
                    ),
                    ".client_tab_bg": selector(
                        count=1,
                        background_color=WRT6_SURFACE,
                    ),
                    ".category_bg": selector(
                        min_count=1,
                        color=WRT6_TEXT_SUBTLE,
                    ),
                    ".aimesh_tab": selector(
                        color=WRT6_TEXT_BODY,
                    ),
                },
                allow_errors=(
                    r"aimesh_data\.cfg_clientlist\.filter is not a function",
                ),
            ),
        ],
        evals=[(WRT6_AIMESH_EVAL, "true")],
        dom_theme=MODERN,
    )
)

# Network Map without a top warning hint keeps its content below the status
# bar instead of stacking both -140px pull-ups.
WRT6_NO_HINT_EVAL = (
    "(function(){"
    "var nm=document.querySelector('#NM_table').getBoundingClientRect();"
    "var title=document.querySelector('.statusTitle').getBoundingClientRect();"
    "return nm.top >= 110 && title.top >= 110 && Math.abs(title.top - nm.top) < 20;"
    "})()"
)
SCENARIOS.append(
    scenario(
        "wrt6-index-no-hint",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [
            page(
                "/index.asp",
                {
                    ".radio_hint": selector(count=0),
                    ".wrt6_fw_version": selector(
                        count=1,
                        visible=True,
                        color=WRT6_TEXT_BODY,
                    ),
                },
            ),
        ],
        args=[
            "--nvram", "wl0_radio=1",
            "--nvram", "wl1_radio=1",
        ],
        evals=[(WRT6_NO_HINT_EVAL, "true")],
        dom_theme=MODERN,
    )
)

GUEST_NETWORK_ARRAY = [[
    "1", "Space Link", "psk2", "aes", "Viaggi0Vers0Marte!",
    "0", "", "", "", "", "", "0", "on", "0", "disabled", "1",
    "", "", "0", "", "", "1", "0", "0", "1",
]]
GUEST_NETWORK_ARGS = [
    "--asp",
    "wl_get_guestnetwork=" + json.dumps(
        GUEST_NETWORK_ARRAY, separators=(",", ":")
    ),
]
WRT6_GUEST_SELECTORS = {
    ".gninfo_table": selector(
        min_count=2,
        min_visible=2,
        background_color=WRT6_SURFACE_ALT,
        border_color=WRT6_BORDER,
        border_radius="12px",
        color=WRT6_TEXT_BODY,
        min_contrast=4.5,
        contrast_background=WRT6_SURFACE_ALT,
    ),
    ".gninfo_th_table th": selector(
        min_count=5,
        min_visible=5,
        color=WRT6_TEXT_BODY,
        min_contrast=4.5,
        contrast_background=WRT6_SURFACE,
    ),
    ".gninfo_table td[onclick]": selector(
        min_count=2,
        min_visible=2,
        color=WRT6_TEXT_BODY,
        min_contrast=4.5,
        contrast_background=WRT6_SURFACE_ALT,
    ),
}
SCENARIOS.append(
    scenario(
        "wrt6-guest-network",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [page("/Guest_network.asp", WRT6_GUEST_SELECTORS)],
        args=GUEST_NETWORK_ARGS,
        dom_theme=MODERN,
    )
)

# Traffic Monitor pages use the preview's /update.cgi sample series.
WRT6_TRAFFIC_EVAL = (
    "(()=>{"
    "var c=document.getElementById('INTERNET_Chart')"
    "?chartObj.INTERNET.obj:chartObj;"
    "return !!(c&&c.data&&c.data.datasets&&c.data.datasets.length===2"
    "&&document.documentElement.scrollWidth<=document.documentElement.clientWidth);"
    "})()"
)
WRT6_TRAFFIC_SELECTORS = {
    "#INTERNET_Chart": selector(
        count=1,
        visible=True,
        background_color=WRT6_SURFACE_ALT,
    ),
    "#INTERNET_RX_current": selector(
        count=1,
        visible=True,
        color=WRT6_TEXT_BODY,
        min_contrast=4.5,
        contrast_background=WRT6_SURFACE,
    ),
}
WRT6_TRAFFIC_CHART_SELECTORS = {
    "#chart": selector(
        count=1,
        visible=True,
        background_color=WRT6_SURFACE_ALT,
    ),
}
SCENARIOS.append(
    scenario(
        "wrt6-traffic",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [
            page("/Main_TrafficMonitor_realtime.asp", WRT6_TRAFFIC_SELECTORS),
            page("/Main_TrafficMonitor_last24.asp", WRT6_TRAFFIC_SELECTORS),
            page("/Main_TrafficMonitor_daily.asp", WRT6_TRAFFIC_CHART_SELECTORS),
            page("/Main_TrafficMonitor_monthly.asp", WRT6_TRAFFIC_CHART_SELECTORS),
        ],
        args=["--nvram", "rstats_enable=1"],
        evals=[(WRT6_TRAFFIC_EVAL, "true")],
        dom_theme=MODERN,
    )
)
SCENARIOS.append(
    scenario(
        "wrt6-yandex",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [page("/YandexDNS.asp")],
        evals=[(WRT6_YANDEX_EVAL, "brightness(0)")],
        dom_theme=MODERN,
    )
)
SCENARIOS.append(
    scenario(
        "wrt6-vpnc",
        "wrt6",
        "rt-ax82u",
        WRT6,
        [page("/Advanced_VPNClient_Content.asp")],
        evals=[(WRT6_VPNC_EVAL, "rgb(16, 24, 40),rgb(0, 108, 225)")],
        dom_theme=MODERN,
    )
)

# Asuswrt 6 Black twins. Most expectations are the same selectors with the
# dark palette; login and the link/accent split need explicit values.
WRT6_DARK_LINK = "rgb(76, 159, 255)"
WRT6_DARK_COLOR_MAP = {
    WRT6_SURFACE: WRT6_DARK_SURFACE,
    WRT6_SURFACE_ALT: WRT6_DARK_SURFACE_ALT,
    WRT6_SURFACE_RAISED: WRT6_DARK_SURFACE_RAISED,
    WRT6_BG: WRT6_DARK_BG,
    WRT6_TEXT: WRT6_DARK_TEXT,
    WRT6_TEXT_STRONG: WRT6_DARK_TEXT_STRONG,
    WRT6_TEXT_MUTED: WRT6_DARK_TEXT_MUTED,
    WRT6_TEXT_SUBTLE: WRT6_DARK_TEXT_SUBTLE,
    WRT6_TEXT_BODY: WRT6_DARK_TEXT_BODY,
    WRT6_ACCENT: WRT6_DARK_ACCENT,
    WRT6_BORDER: WRT6_DARK_BORDER,
    WRT6_BORDER_STRONG: WRT6_DARK_BORDER_STRONG,
    WRT6_WARNING: WRT6_DARK_WARNING,
    "rgb(255, 246, 232)": "rgb(42, 33, 8)",
    "rgb(194, 65, 12)": WRT6_DARK_WARNING,
}


def dark_selector(spec, link=False):
    result = dict(spec)
    for key in ("background_color", "color", "border_color", "contrast_background"):
        value = result.get(key)
        if key == "color" and value == WRT6_SURFACE:
            continue
        if value in WRT6_DARK_COLOR_MAP:
            result[key] = WRT6_DARK_COLOR_MAP[value]
    if link and result.get("color") == WRT6_DARK_ACCENT:
        result["color"] = WRT6_DARK_LINK
    if result.get("selected_value") == WRT6:
        result["selected_value"] = WRT6_DARK
    return result


WRT6_DARK_LOGIN_SELECTORS = {
    ".div_table.main_field_gap": selector(
        background_color=WRT6_DARK_SURFACE,
        border_radius="20px",
    ),
    "input.button": selector(
        background_color=WRT6_DARK_ACCENT,
        color="rgb(255, 255, 255)",
        border_radius="10px",
    ),
    "input[name=login_passwd]": selector(
        background_color=WRT6_DARK_SURFACE_ALT,
        border_color=WRT6_DARK_LOGIN_BORDER,
        border_radius="10px",
        font_family_contains="Roboto",
    ),
    ".title_name": selector(
        color=WRT6_DARK_TEXT_STRONG,
        font_family_contains="Roboto",
    ),
}


def dark_page_spec(page_spec):
    path = page_spec["path"]
    if path == "/Main_Login.asp":
        selectors = {
            name: dict(spec) for name, spec in WRT6_DARK_LOGIN_SELECTORS.items()
        }
    else:
        link_names = {
            ".checkFWCurrent",
            "span.csv_action",
            "#wrt6_firmver",
        }
        selectors = {
            name: dark_selector(spec, link=name in link_names)
            for name, spec in page_spec["selectors"].items()
        }
    return page(
        path,
        selectors,
        theme=page_spec["theme"],
        modern_links=page_spec["modern_links"],
        banner=page_spec["banner"],
        allow_errors=page_spec["allow_errors"],
    )


def dark_scenario(spec):
    pages = [dark_page_spec(item) for item in spec["pages"]]
    evals = []
    for expression, expected in spec["evals"]:
        if expression == WRT6_SPEED_EVAL:
            expected = (
                "rgb(255, 255, 255),rgb(255, 255, 255),rgb(245, 196, 81)"
            )
        elif expression == WRT6_SPEED_THEME_EVAL:
            expected = (
                "rgb(21, 21, 25),rgb(28, 28, 34),rgb(160, 160, 170)"
            )
        elif expression == WRT6_SHELL_EVAL:
            # The black skin shares the light skin's gutter geometry: the page
            # column reaches the content-table edge, so the legacy right spacer
            # leaves a 0px gap and both variants report the same 755px card.
            expected = "755,998,12,12,0"
        elif expression == WRT6_YANDEX_EVAL:
            expected = "none"
        elif expression == WRT6_VPNC_EVAL:
            expected = "rgb(255, 255, 255),rgb(0, 108, 225)"
        evals.append((expression, expected))
    return scenario(
        spec["name"] + "-black",
        "wrt6-black",
        spec["profile"],
        WRT6_DARK,
        pages,
        args=list(spec["args"]),
        banner_overlap=spec["banner_overlap"],
        window_size=spec["window_size"],
        styles=list(spec["styles"]),
        evals=evals,
        navigation_baseline=(
            spec["navigation_baseline"] + "-black"
            if spec.get("navigation_baseline") else None
        ),
        allow_out_of_bounds=tuple(spec["allow_out_of_bounds"]),
    )


for wrt6_spec in [item for item in SCENARIOS if item["kind"] == "wrt6"]:
    SCENARIOS.append(dark_scenario(wrt6_spec))

SCENARIOS.append(
    scenario(
        "branded-tuf-wrt6-black", "branded", "tuf-ax5400", WRT6_DARK,
        [
            page("/index.asp", theme=False),
            page("/Advanced_System_Content.asp", theme=False),
            page(
                "/Main_Login.asp",
                LOGIN_SELECTORS,
                theme=False,
                modern_links=0,
                banner=False,
            ),
        ],
        banner_overlap=False,
        allow_out_of_bounds=("img",),
    )
)

def find_chrome():
    for candidate in (
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
    ):
        found = shutil.which(candidate)
        if found:
            return found
    return None


def default_modern_links(expected_theme, path, theme_arg):
    if expected_theme != MODERN:
        return 0
    # The retired modern/modern-light values resolve to the same skins as
    # wrt6-dark/wrt6, so they request the same links.
    if theme_arg in (MODERN, WRT6_DARK):
        return 2 if path == "/Main_Login.asp" else 5
    return 3 if path == "/Main_Login.asp" else 5


def add_failure(failures, where, message):
    failures.append(f"{where}: {message}")


def parse_css_rgb(value):
    match = re.fullmatch(
        r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)"
        r"(?:\s*,\s*([0-9.]+))?\s*\)",
        value or "",
    )
    if match is None:
        raise ValueError(f"not an rgb() colour: {value!r}")
    channels = [int(channel) for channel in match.groups()[:3]]
    alpha = float(match.group(4)) if match.group(4) is not None else 1.0
    return channels, alpha


def relative_luminance(channels):
    linear = []
    for channel in channels:
        value = channel / 255.0
        linear.append(
            value / 12.92
            if value <= 0.04045
            else ((value + 0.055) / 1.055) ** 2.4
        )
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(foreground, background):
    fg, fg_alpha = parse_css_rgb(foreground)
    bg, bg_alpha = parse_css_rgb(background)
    if fg_alpha != 1 or bg_alpha != 1:
        raise ValueError("contrast requires opaque colours")
    light = max(relative_luminance(fg), relative_luminance(bg))
    dark = min(relative_luminance(fg), relative_luminance(bg))
    return (light + 0.05) / (dark + 0.05)


def check_selector(failures, where, name, report, spec, banner_bottom=None):
    if not isinstance(report, dict):
        add_failure(failures, where, f"selector {name!r} has no report")
        return
    if report.get("error"):
        add_failure(failures, where, f"selector {name!r} errored: {report['error']}")
        return

    count = report.get("count")
    visible = report.get("visibleCount")
    if "count" in spec and count != spec["count"]:
        add_failure(failures, where, f"{name!r} count {count} != {spec['count']}")
    if "min_count" in spec and (count or 0) < spec["min_count"]:
        add_failure(
            failures, where,
            f"{name!r} count {count} < {spec['min_count']}",
        )
    if spec.get("visible") is True and (visible or 0) < 1:
        add_failure(failures, where, f"{name!r} is not visible")
    if spec.get("visible") is False and (visible or 0) != 0:
        add_failure(
            failures, where,
            f"{name!r} visibleCount {visible}, expected 0",
        )
    if "min_visible" in spec and (visible or 0) < spec["min_visible"]:
        add_failure(
            failures, where,
            f"{name!r} visibleCount {visible} < {spec['min_visible']}",
        )
    if "display" in spec and report.get("display") != spec["display"]:
        add_failure(
            failures, where,
            f"{name!r} display {report.get('display')!r} != {spec['display']!r}",
        )
    if "max_top" in spec:
        top = (report.get("rect") or {}).get("top")
        if not isinstance(top, (int, float)) or top > spec["max_top"]:
            add_failure(
                failures, where,
                f"{name!r} top {top!r} > {spec['max_top']!r}",
            )
    if "max_left" in spec:
        left = (report.get("rect") or {}).get("left")
        if not isinstance(left, (int, float)) or left > spec["max_left"]:
            add_failure(
                failures, where,
                f"{name!r} left {left!r} > {spec['max_left']!r}",
            )
    if spec.get("below_banner"):
        bottom = (report.get("rect") or {}).get("bottom")
        if not isinstance(banner_bottom, (int, float)):
            add_failure(
                failures, where,
                f"{name!r} cannot be checked below the banner: no banner rect",
            )
        elif not isinstance(bottom, (int, float)) or bottom <= banner_bottom + 1:
            add_failure(
                failures, where,
                f"{name!r} bottom {bottom!r} is not below the banner "
                f"bottom {banner_bottom!r}",
            )
    if "text_contains" in spec:
        text = report.get("innerText") or ""
        if spec["text_contains"] not in text:
            add_failure(
                failures, where,
                f"{name!r} text does not contain {spec['text_contains']!r}",
            )
    if "background_contains" in spec:
        value = report.get("backgroundImage") or ""
        if spec["background_contains"] not in value:
            add_failure(
                failures, where,
                f"{name!r} backgroundImage does not contain "
                f"{spec['background_contains']!r} (got {value!r})",
            )
    if "background_image" in spec:
        value = report.get("backgroundImage")
        if value != spec["background_image"]:
            add_failure(
                failures, where,
                f"{name!r} backgroundImage {value!r} != "
                f"{spec['background_image']!r}",
            )
    if "mask_contains" in spec:
        value = report.get("maskImage") or ""
        if spec["mask_contains"] not in value or value == "none":
            add_failure(
                failures, where,
                f"{name!r} maskImage does not contain {spec['mask_contains']!r} "
                f"(got {value!r})",
            )
    if "content_present" in spec:
        value = report.get("content")
        if value in (None, "none"):
            add_failure(failures, where, f"{name!r} has no generated content")
    if "background_color" in spec:
        value = report.get("backgroundColor")
        if value != spec["background_color"]:
            add_failure(
                failures, where,
                f"{name!r} backgroundColor {value!r} != "
                f"{spec['background_color']!r}",
            )
    if "background_color_not" in spec:
        excluded = spec["background_color_not"]
        if isinstance(excluded, str):
            excluded = (excluded,)
        value = report.get("backgroundColor")
        if value in excluded:
            add_failure(
                failures, where,
                f"{name!r} backgroundColor is the excluded value {value!r}",
            )
    if spec.get("background_dark"):
        value = report.get("backgroundColor") or ""
        match = re.fullmatch(
            r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)"
            r"(?:\s*,\s*([0-9.]+))?\s*\)",
            value,
        )
        if match is None:
            add_failure(
                failures, where,
                f"{name!r} backgroundColor {value!r} is not an rgb() colour",
            )
        else:
            alpha = float(match.group(4)) if match.group(4) is not None else 1.0
            red, green, blue = (int(channel) for channel in match.groups()[:3])
            if alpha <= 0:
                add_failure(
                    failures, where,
                    f"{name!r} backgroundColor {value!r} is fully transparent",
                )
            elif (red + green + blue) / 3 >= 64:
                add_failure(
                    failures, where,
                    f"{name!r} backgroundColor {value!r} is not a dark surface",
                )
    if spec.get("background_light"):
        value = report.get("backgroundColor") or ""
        try:
            channels, alpha = parse_css_rgb(value)
        except ValueError:
            add_failure(
                failures, where,
                f"{name!r} backgroundColor {value!r} is not an rgb() colour",
            )
        else:
            if alpha <= 0:
                add_failure(
                    failures, where,
                    f"{name!r} backgroundColor {value!r} is fully transparent",
                )
            elif sum(channels) / 3 < 192:
                add_failure(
                    failures, where,
                    f"{name!r} backgroundColor {value!r} is not a light surface",
                )
    if "min_contrast" in spec:
        try:
            ratio = contrast_ratio(
                report.get("color") or "",
                spec.get("contrast_background")
                or report.get("backgroundColor")
                or "",
            )
        except ValueError as error:
            add_failure(
                failures, where,
                f"{name!r} contrast cannot be computed: {error}",
            )
        else:
            if ratio < spec["min_contrast"]:
                add_failure(
                    failures, where,
                    f"{name!r} contrast {ratio:.2f}:1 < "
                    f"{spec['min_contrast']}:1",
                )
    if "color" in spec and report.get("color") != spec["color"]:
        add_failure(
            failures, where,
            f"{name!r} color {report.get('color')!r} != {spec['color']!r}",
        )
    if "color_not" in spec and report.get("color") == spec["color_not"]:
        add_failure(
            failures, where,
            f"{name!r} color {report.get('color')!r} is the excluded value",
        )
    if "border_radius" in spec and report.get("borderRadius") != spec["border_radius"]:
        add_failure(
            failures, where,
            f"{name!r} borderRadius {report.get('borderRadius')!r} != "
            f"{spec['border_radius']!r}",
        )
    if "border_color" in spec and report.get("borderColor") != spec["border_color"]:
        add_failure(
            failures, where,
            f"{name!r} borderColor {report.get('borderColor')!r} != "
            f"{spec['border_color']!r}",
        )
    if "font_size" in spec and report.get("fontSize") != spec["font_size"]:
        add_failure(
            failures, where,
            f"{name!r} fontSize {report.get('fontSize')!r} != "
            f"{spec['font_size']!r}",
        )
    if "font_family_contains" in spec:
        value = report.get("fontFamily") or ""
        if spec["font_family_contains"].lower() not in value.lower():
            add_failure(
                failures, where,
                f"{name!r} fontFamily {value!r} does not contain "
                f"{spec['font_family_contains']!r}",
            )
    if "box_shadow_not" in spec and report.get("boxShadow") == spec["box_shadow_not"]:
        add_failure(
            failures, where,
            f"{name!r} boxShadow is the excluded value",
        )
    if "selected_value" in spec:
        value = report.get("selectedValue")
        if value != spec["selected_value"]:
            add_failure(
                failures, where,
                f"{name!r} selectedValue {value!r} != "
                f"{spec['selected_value']!r}",
            )


def check_page(failures, scenario_spec, page_spec, report):
    where = f"{scenario_spec['name']} {page_spec['path']}"
    if not isinstance(report, dict):
        add_failure(failures, where, "missing probe report")
        return
    if report.get("error"):
        add_failure(failures, where, f"probe error: {report['error']}")
        return

    schema_errors = []
    if "overflow" not in report or not isinstance(report["overflow"], bool):
        schema_errors.append("overflow must be a boolean")
    if ("brokenImages" not in report
            or not isinstance(report["brokenImages"], list)
            or not all(isinstance(item, dict) for item in report["brokenImages"])):
        schema_errors.append("brokenImages must be a list of objects")
    if ("errors" not in report
            or not isinstance(report["errors"], list)
            or not all(isinstance(item, dict) for item in report["errors"])):
        schema_errors.append("errors must be a list of objects")
    if ("evals" not in report
            or not isinstance(report["evals"], list)
            or not all(isinstance(item, dict) for item in report["evals"])):
        schema_errors.append("evals must be a list of objects")
    if "variant" not in report:
        schema_errors.append("variant must be present (null for legacy)")
    if "skin" not in report:
        schema_errors.append("skin must be present (null unless Asuswrt 6)")
    if schema_errors:
        add_failure(
            failures, where,
            "malformed probe report: " + "; ".join(schema_errors),
        )
        return

    actual_theme = report.get("theme")
    actual_variant = report.get("variant")
    actual_skin = report.get("skin")
    expected_theme = None
    if page_spec["theme"] == ANY_THEME:
        expected_theme = ANY_THEME
    elif page_spec["theme"] is False:
        if actual_theme is not None:
            add_failure(
                failures, where,
                f"theme attribute {actual_theme!r}, expected none",
            )
    else:
        expected_theme = page_spec["theme"]
        if expected_theme is None:
            expected_theme = scenario_spec["dom_theme"]
        if actual_theme != expected_theme:
            add_failure(
                failures, where,
                f"theme {actual_theme!r} != {expected_theme!r}",
            )

    expected_skin = None
    if expected_theme == ANY_THEME:
        pass
    elif expected_theme == MODERN:
        expected_variant = (
            "dark"
            if scenario_spec["theme_arg"] in (MODERN, WRT6_DARK)
            else "light"
        )
        if actual_variant != expected_variant:
            add_failure(
                failures, where,
                f"variant {actual_variant!r} != {expected_variant!r}",
            )
        if scenario_spec["theme_arg"] in (
            MODERN, MODERN_LIGHT, WRT6, WRT6_DARK
        ):
            expected_skin = WRT6
        if actual_skin != expected_skin:
            add_failure(
                failures, where,
                f"skin {actual_skin!r} != {expected_skin!r}",
            )
    else:
        if actual_variant is not None:
            add_failure(
                failures, where,
                f"variant attribute {actual_variant!r}, expected none",
            )
        if actual_skin is not None:
            add_failure(
                failures, where,
                f"skin attribute {actual_skin!r}, expected none",
            )

    expected_links = page_spec["modern_links"]
    if expected_links is None:
        if page_spec["theme"] == ANY_THEME:
            add_failure(
                failures, where,
                "ANY_THEME page must set modern_links explicitly; "
                "the implicit 0 fallback is not allowed",
            )
        else:
            expected_links = default_modern_links(
                expected_theme, page_spec["path"], scenario_spec["theme_arg"]
            )
    if expected_links is not None and report.get("modernLinks") != expected_links:
        add_failure(
            failures, where,
            f"modernLinks {report.get('modernLinks')} != {expected_links}",
        )

    if report["overflow"]:
        add_failure(
            failures, where,
            "horizontal overflow "
            f"(scrollWidth {report.get('scrollWidth')} > "
            f"clientWidth {report.get('clientWidth')})",
        )

    broken = report["brokenImages"]
    if broken:
        sources = ", ".join(item.get("src", "?") for item in broken)
        add_failure(failures, where, f"broken visible images: {sources}")

    allowed = page_spec.get("allow_errors") or ()
    for error in report["errors"]:
        message = error.get("message", "")
        if any(re.search(pattern, message) for pattern in allowed):
            continue
        add_failure(
            failures, where,
            f"uncaught {error.get('type', 'error')}: {message}",
        )

    expected_evals = scenario_spec.get("evals") or []
    expected_by_expression = {
        expression: expected for expression, expected in expected_evals
    }
    actual_items = report["evals"]
    actual_expressions = [item.get("expression") for item in actual_items]
    if len(actual_expressions) != len(set(actual_expressions)):
        add_failure(
            failures, where,
            "duplicate eval result(s): " + ", ".join(
                expression
                for expression in actual_expressions
                if actual_expressions.count(expression) > 1
            ),
        )
    for expression in actual_expressions:
        if expression not in expected_by_expression:
            add_failure(
                failures, where,
                f"unexpected eval result for {expression!r}",
            )
    for expression, expected in expected_evals:
        item = next(
            (
                entry for entry in actual_items
                if entry.get("expression") == expression
            ),
            None,
        )
        if item is None:
            add_failure(
                failures, where,
                f"eval result for {expression!r} is missing",
            )
        elif item.get("error"):
            add_failure(
                failures, where,
                f"eval {expression!r} errored: {item['error']}",
            )
        elif item.get("value") != expected:
            add_failure(
                failures, where,
                f"eval {expression!r} is {item.get('value')!r}, "
                f"expected {expected!r}",
            )

    banner_expected = page_spec["banner"]
    if banner_expected is None:
        banner_expected = page_spec["path"] != "/Main_Login.asp"
    banner = report.get("banner") or {}
    if banner_expected:
        if not banner.get("present"):
            add_failure(failures, where, "banner .banner1 is missing")
        else:
            out_of_bounds = [
                label
                for label in banner.get("outOfBounds") or []
                if label not in (scenario_spec.get("allow_out_of_bounds") or ())
            ]
            if out_of_bounds:
                add_failure(
                    failures, where,
                    "banner children out of bounds: "
                    + ", ".join(out_of_bounds),
                )
            if scenario_spec["banner_overlap"] and banner.get("overlaps"):
                pairs = ", ".join(
                    "/".join(pair) for pair in banner.get("overlaps") or []
                )
                add_failure(failures, where, f"banner child overlap: {pairs}")

    selectors = report.get("selectors") or {}
    banner_rect = banner.get("rect") or {}
    for name, spec in page_spec["selectors"].items():
        check_selector(
            failures,
            where,
            name,
            selectors.get(name),
            spec,
            banner_bottom=banner_rect.get("bottom"),
        )


def run_scenario(scenario_spec):
    selectors = []
    for page_spec in scenario_spec["pages"]:
        for name in page_spec["selectors"]:
            if name not in selectors:
                selectors.append(name)

    command = [
        sys.executable,
        str(PREVIEW),
        "--profile", scenario_spec["profile"],
        "--theme", scenario_spec["theme_arg"],
        "--window-size", scenario_spec.get("window_size", "1280,900"),
    ]
    command.extend(scenario_spec["args"])
    for name in selectors:
        command.extend(["--selector", name])
    for style in scenario_spec.get("styles") or []:
        command.extend(["--style", style])
    for expression, _expected in scenario_spec.get("evals") or []:
        command.extend(["--eval", expression])
    command.append("--probe")
    command.extend(page_spec["path"] for page_spec in scenario_spec["pages"])

    try:
        proc = subprocess.run(
            command,
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=900,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return False, [], f"could not run preview.py: {error}"

    reports = {}
    skip = False
    noise = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("SKIP probe:"):
            skip = True
            continue
        if line.startswith("{"):
            try:
                payload = json.loads(line)
            except ValueError:
                noise.append(line)
                continue
            path = payload.get("page")
            if path in reports:
                noise.append("duplicate report for " + str(path))
            else:
                reports[path] = payload
            continue
        noise.append(line)

    if skip and not reports:
        return True, [], "skip"
    if noise:
        return False, reports, "unexpected preview output: " + "; ".join(noise[:3])
    if proc.returncode != 0:
        detail = (proc.stderr or "").strip().splitlines()
        return False, reports, (
            f"preview.py exited {proc.returncode}"
            + (": " + detail[-1] if detail else "")
        )
    return True, reports, None


def self_check_helpers():
    """Fast checks for the preview helper rules, independent of page probes."""
    problems = []

    def fake_report(color, text="rgb(0, 0, 0)"):
        return {
            "count": 1,
            "visibleCount": 1,
            "rect": {"top": 0, "bottom": 1},
            "backgroundColor": color,
            "color": text,
        }

    failures = []
    check_selector(
        failures, "self-check", "background_dark", fake_report("rgba(0, 0, 0, 0)"),
        selector(background_dark=True),
    )
    if not failures:
        problems.append(
            "background_dark accepted fully transparent rgba(0, 0, 0, 0)"
        )

    failures = []
    check_selector(
        failures, "self-check", "background_dark", fake_report(DARK_SURFACE),
        selector(background_dark=True),
    )
    if failures:
        problems.append(
            f"background_dark rejected {DARK_SURFACE}: {failures[0]}"
        )

    failures = []
    check_selector(
        failures, "self-check", "background_dark", fake_report("rgb(204, 204, 204)"),
        selector(background_dark=True),
    )
    if not failures:
        problems.append("background_dark accepted the legacy light grey")

    failures = []
    check_selector(
        failures, "self-check", "background_light",
        fake_report(LIGHT_SURFACE_ALT),
        selector(background_light=True),
    )
    if failures:
        problems.append(
            f"background_light rejected {LIGHT_SURFACE_ALT}: {failures[0]}"
        )

    failures = []
    check_selector(
        failures, "self-check", "background_light", fake_report(DARK_SURFACE),
        selector(background_light=True),
    )
    if not failures:
        problems.append(f"background_light accepted {DARK_SURFACE}")

    failures = []
    check_selector(
        failures, "self-check", "min_contrast",
        fake_report("rgb(255, 255, 255)", "rgb(0, 0, 0)"),
        selector(min_contrast=4.5),
    )
    if failures:
        problems.append(
            f"min_contrast rejected black on white: {failures[0]}"
        )

    failures = []
    check_selector(
        failures, "self-check", "min_contrast",
        fake_report("rgb(255, 255, 255)", "rgb(255, 255, 255)"),
        selector(min_contrast=4.5),
    )
    if not failures:
        problems.append("min_contrast accepted white on white")

    guard_cases = (
        (
            "--style without --probe/--shot",
            ["--style", "body{}", "--audit"],
            "--style requires --probe or --shot",
        ),
        (
            "--eval with --audit",
            ["--eval", "1+1", "--audit"],
            "--eval requires --probe",
        ),
        (
            "--eval with --audit --probe",
            ["--eval", "1+1", "--audit", "--probe", "/index.asp"],
            "--eval requires --probe",
        ),
    )
    for label, arguments, message in guard_cases:
        try:
            proc = subprocess.run(
                [sys.executable, str(PREVIEW)] + arguments,
                cwd=str(ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=60,
            )
        except (OSError, subprocess.SubprocessError) as error:
            problems.append(f"could not run the {label} self-check: {error}")
            continue
        output = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 2 or message not in output:
            problems.append(
                f"preview.py {label} did not exit 2 with {message!r} "
                f"(rc={proc.returncode})"
            )

    return problems


def main():
    if not PREVIEW.is_file():
        print(f"FAIL preview: missing {PREVIEW}")
        return 1

    self_check_problems = self_check_helpers()
    if self_check_problems:
        for problem in self_check_problems:
            print(f"FAIL preview: self-check: {problem}")
        return 1

    if not find_chrome():
        print("SKIP preview: no headless Chrome")
        return 0

    failures = []
    counts = {
        "wrt6": 0, "wrt6-black": 0, "legacy": 0, "branded": 0,
    }
    pages_checked = 0
    navigation_tops = {}

    for scenario_spec in SCENARIOS:
        ok, reports, error = run_scenario(scenario_spec)
        if error == "skip":
            print("SKIP preview: no headless Chrome")
            return 0
        if error:
            add_failure(failures, scenario_spec["name"], error)
        if not ok and not reports:
            continue

        for page_spec in scenario_spec["pages"]:
            pages_checked += 1
            counts[scenario_spec["kind"]] += 1
            check_page(
                failures,
                scenario_spec,
                page_spec,
                reports.get(page_spec["path"]),
            )
        extra = sorted(set(reports) - {
            page_spec["path"] for page_spec in scenario_spec["pages"]
        })
        if extra:
            add_failure(
                failures, scenario_spec["name"],
                "unexpected page report(s): " + ", ".join(extra),
            )

        for page_spec in scenario_spec["pages"]:
            report = reports.get(page_spec["path"]) or {}
            navigation = (report.get("selectors") or {}).get("ul.navigation")
            if isinstance(navigation, dict):
                top = (navigation.get("rect") or {}).get("top")
                if isinstance(top, (int, float)):
                    navigation_tops[scenario_spec["name"]] = top

        baseline = scenario_spec.get("navigation_baseline")
        if baseline:
            where = f"{scenario_spec['name']} navigation"
            baseline_top = navigation_tops.get(baseline)
            open_top = navigation_tops.get(scenario_spec["name"])
            if not isinstance(baseline_top, (int, float)):
                add_failure(
                    failures, where,
                    f"baseline scenario {baseline!r} reported no navigation top",
                )
            elif not isinstance(open_top, (int, float)):
                add_failure(
                    failures, where,
                    "open-language-menu pass reported no navigation top",
                )
            elif abs(open_top - baseline_top) > 1:
                add_failure(
                    failures, where,
                    f"top moved from {baseline_top!r} to {open_top!r} "
                    "when the language menu opened",
                )

    if failures:
        for failure in failures:
            print(f"FAIL preview: {failure}")
        print(
            f"FAIL preview: {len(failures)} failure(s) across "
            f"{pages_checked} real pages"
        )
        return 1

    print(
        f"PASS preview: {pages_checked} real pages in {len(SCENARIOS)} "
        f"scenarios (wrt6 {counts['wrt6']}, wrt6-black {counts['wrt6-black']}, "
        f"legacy {counts['legacy']}, branded {counts['branded']}); "
        "theme/variant/skin, CSS links, banner, overflow, images, selectors, "
        "eval results and console clean"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
