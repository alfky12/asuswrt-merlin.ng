#!/usr/bin/env python3
"""Local preview server for the AsusWrt-Merlin.ng Web UI.

The router serves the files in ``release/src/router/www`` through its own
``httpd``, which evaluates ``<% ... %>`` tags and replaces ``<#Dictionary#>``
keys at request time.  This script does the same in user space so the real
pages, CSS and JavaScript can be opened in a desktop browser without building
firmware or flashing a device.

It is a development aid, not an emulator:

* nvram values, client lists and similar data are mocked;
* unknown ASP functions render as an empty string and are reported by
  ``--verbose`` / ``--audit``;
* forms are not applied to anything;
* only the profiles in ``profiles.json`` are available.

Requires Python 3.8+ (stdlib only).  Chrome and node are optional, and are only
used by ``--shot``/``--probe`` and ``--audit`` respectively.
"""

import argparse
import http.cookies
import json
import math
import mimetypes
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Dict, List, Match, Optional, Sequence, Set, Tuple

ROOT = Path(__file__).resolve().parents[2]
WWW = ROOT / "release/src/router/www"
PROFILES_PATH = Path(__file__).with_name("profiles.json")
ARTIFACTS = Path(__file__).with_name(".artifacts")

COOKIE_PROFILE = "preview_profile"
COOKIE_THEME = "preview_theme"
THEMES = ("legacy", "modern", "modern-light", "wrt6", "wrt6-dark")
THEME_LABELS = {
    "legacy": "Legacy",
    "modern": "Modern (retired, renders Asuswrt 6 Black)",
    "modern-light": "Modern Light (retired, renders Asuswrt 6)",
    "wrt6": "Asuswrt 6",
    "wrt6-dark": "Asuswrt 6 Black",
}

# Files the build removes from the installed www tree.  Do not serve them.
DENY_FILES = {
    "Makefile",
    "gendict.pl",
    "dict.tmp",
    "encoding_check.sh",
    "en_result.txt",
    "temp.dict",
    ".gitignore",
    "device-map/compatibility.asp",
}
DENY_PREFIXES = ("sysdep/", "model_patch/", "images/new/", "require/menuTrees/")

TEXT_EXTENSIONS = {
    ".asp",
    ".htm",
    ".html",
    ".js",
    ".css",
    ".svg",
    ".xml",
    ".json",
    ".txt",
}

APPLY_PATHS = {
    "/apply.cgi",
    "/applyapp.cgi",
    "/start_apply.htm",
    "/login.cgi",
    "/login_v2.cgi",
    "/logout.asp",
    "/get_Nonce.cgi",
    "/check_Auth.cgi",
    "/get_timezone.cgi",
}

# Common mock nvram values.  Profiles override these; wl*_* values are
# generated from the profile's band list.
COMMON_NVRAM = {
    "ui_lang": "EN",
    "preferred_lang": "EN",
    "firmver": "3.0.0.4",
    "buildno": "388.13",
    "extendno": "2",
    "firmware": "3.0.0.4.388.13_2",
    "lan_ipaddr": "192.168.50.1",
    "lan_netmask": "255.255.255.0",
    "lan_gateway": "192.168.50.1",
    "dhcp_start": "192.168.50.2",
    "dhcp_end": "192.168.50.254",
    "pptpd_clients": "192.168.10.2-11",
    "httpd_port": "80",
    "http_lanport": "80",
    "https_lanport": "8443",
    "sw_mode": "1",
    "wlc_psta": "0",
    "wlc_band": "",
    "wlc_triBand": "",
    "wlc_express": "0",
    "x_Setting": "1",
    "svc_ready": "1",
    "re_mode": "0",
    "time_zone": "GMT0",
    "time_zone_orig": "GMT0",
    "time_zone_dst": "1",
    "dst_tz": "",
    "ntp_server0": "pool.ntp.org",
    "ntp_server1": "",
    "wan0_proto": "dhcp",
    "wan0_ipaddr": "203.0.113.10",
    "wan0_netmask": "255.255.255.0",
    "wan0_gateway": "203.0.113.1",
    "wan0_dns": "203.0.113.2",
    "wan0_ifname": "eth0",
    "wan_proto": "dhcp",
    "wan_unit": "0",
    "wan_ipaddr": "203.0.113.10",
    "wan_netmask": "255.255.255.0",
    "wan_gateway": "203.0.113.1",
    "wan_dns": "203.0.113.2",
    "wan_ifname": "eth0",
    "wans_mode": "fo",
    "wans_dualwan": "wan none",
    "territory_code": "GB",
    "location_code": "",
    "hardware_version": "1.0",
    "bl_version": "1.0",
    "qos_enable": "0",
    "qos_type": "0",
    "bwdpi_app_rulelist": "",
    "restrict_rulelist": "",
    "MULTIFILTER_ALL": "0",
    "ftp_wanac": "0",
    "http_enable": "1",
    "https_enable": "1",
    "webui_theme_mode": "legacy",
    "sshd_enable": "1",
    "sshd_port": "22",
    "sshd_authkeys": "",
    "webdav_https": "0",
    "TimeZone": "GMT0",
}

# Features that are reasonable for the supported 3004 HND AX models.  Profiles
# add or override entries.  The server also fills every key used by
# isSupport(...) in the tree with 0, so a page never reads undefined.
COMMON_FEATURES = {
    "2.4G": 1,
    "5G": 1,
    "11AC": 1,
    "11AX": 1,
    "wpa3": 1,
    "wpa3-e": 1,
    "usb": 1,
    "usbX": 1,
    "usbPortMax": 1,
    "usb3": 1,
    "update": 1,
    "ntpd": 1,
    "ipv6": 1,
    "dualwan": 1,
    "bwdpi": 1,
    "dpi_mals": 1,
    "dpi_vp": 1,
    "dpi_cc": 1,
    "webs_filter": 1,
    "traffic_analyzer": 1,
    "bandwidth_monitor": 1,
    "adaptive_qos": 1,
    "amas": 1,
    "amasRouter": 1,
    "smart_connect": 1,
    "smart_connect_v2": 1,
    "netool": 1,
    "nwtool": 1,
    "instant_guard": 1,
    "reboot_schedule": 1,
    "PC_SCHED_V3": 1,
    "WL_SCHED_V2": 1,
    "WL_SCHED_V3": 1,
    "openvpnd": 1,
    "vpnc": 1,
    "pptpd": 1,
    "wireguard": 1,
    "ipsec_srv": 1,
    "HTTPS": 1,
    "ssh": 1,
    "dnspriv": 1,
    "letsencrypt": 1,
    "tor": 1,
    "printer": 1,
    "modem": 1,
    "media": 1,
    "timemachine": 1,
    "nfsd": 1,
}

# The real ASP hooks emit JavaScript statements, not expressions.  These
# defaults match an idle, unmounted router so the pages render instead of
# waiting for state that never arrives.
APPS_STATE_IDLE = "\n".join(
    (
        'apps_dev = "";',
        'apps_mounted_path = "";',
        'apps_state_upgrade = "4";',
        'apps_state_update = "2";',
        'apps_state_remove = "2";',
        'apps_state_enable = "2";',
        'apps_state_switch = "5";',
        'apps_state_autorun = "4";',
        'apps_state_install = "5";',
        'apps_state_error = "0";',
        'apps_download_file = "";',
        'apps_download_percent = "0";',
        'apps_depend_do = "";',
        'apps_depend_action = "";',
        'apps_depend_action_target = "";',
    )
)
IPV6_PINHOLES = "var pinholesarray = [[]];"
IPV6_NET_ARRAYS = "var ipv6cfgarray = [[]]; var ipv6clientarray = [[]];"

# Hooks that emit function definitions rather than an expression, mirroring
# the no-disk branches in web.c and initial_web_hook.c.
DISK_FUNCTIONS = "\n".join(
    (
        "function foreign_disks() { return []; }",
        "function foreign_disk_interface_names() { return []; }",
        "function foreign_disk_model_info() { return []; }",
        "function foreign_disk_total_size() { return []; }",
        "function foreign_disk_total_mounted_number() { return []; }",
        "function foreign_disk_pool_number() { return []; }",
        "function total_disk_sizes() { return []; }",
        "function disk_interface_names() { return []; }",
        "function pool_names() { return []; }",
        "function pool_types() { return []; }",
        "function pool_devices() { return []; }",
        "function pool_mirror_counts() { return []; }",
        "function pool_status() { return []; }",
        "function pool_kilobytes() { return []; }",
        "function pool_kilobytes_in_use() { return []; }",
        "function pool_encryption_password_is_missing() { return []; }",
        "function disk_usage() { return []; }",
        "function per_pane_pool_usage_kilobytes() { return []; }",
    )
)


AIDISK_FUNCTIONS = "\n".join(
    (
        "function get_cifs_status() { return 0; }",
        "function get_ftp_status() { return 0; }",
        "function get_webdav_status() { return 0; }",
        "function get_dms_status() { return 0; }",
        "function get_share_management_status(protocol) {",
        "    if (protocol == 'cifs' || protocol == 'ftp' || protocol == 'webdav') return 0;",
        "    return -1;",
        "}",
        "function get_sharedfolder_in_pool(poolName) { return []; }",
    )
)
PERMISSIONS_FUNCTIONS = "\n".join(
    (
        "function get_account_permissions_in_pool(account, pool) { return []; }",
        "function get_group_permissions_in_pool(group, pool) { return []; }",
    )
)


def wanlink_functions(name: str, ctx: "RenderContext") -> str:
    """Emit the JavaScript functions the wanlink() hooks normally define."""
    prefix = name + "_"
    proto = ctx.nvram.get("wan_proto", "dhcp")
    values = (
        ("status", "1"),
        ("statusstr", json.dumps("Connected")),
        ("type", json.dumps(proto)),
        ("ipaddr", json.dumps(ctx.nvram.get("wan0_ipaddr", ""))),
        ("netmask", json.dumps(ctx.nvram.get("wan0_netmask", ""))),
        ("gateway", json.dumps(ctx.nvram.get("wan0_gateway", ""))),
        ("dns", json.dumps(ctx.nvram.get("wan0_dns", ""))),
        ("lease", "0"),
        ("expires", "0"),
    )
    lines = [
        "function %s%s() { return %s;}" % (prefix, key, value)
        for key, value in values
    ]
    if name == "wanlink":
        lines.append("function is_private_subnet() { return '1';}")
    return "\n".join(lines)

# Console messages that only exist because this is a mock preview.  Keep this
# list short and specific; anything else is a real page error.
PROBE_ALLOWLIST = (
    r"^ResizeObserver loop (completed|limit exceeded)",
)

ASP_RE = re.compile(r"<%(.*?)%>", re.S)
DICT_RE = re.compile(r"<#([^<>#\r\n]+)#>")
SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.S | re.I)
CALL_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)\s*$", re.S)
BAND_RE = re.compile(r"^(\d+g)(\d+)$")
IS_SUPPORT_RE = re.compile(r"isSupport\(\s*[\"']([^\"']+)[\"']")

UNHANDLED: Set[str] = set()
MISSING_DICT: Set[str] = set()


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def warn(message: str) -> None:
    print(f"warning: {message}", file=sys.stderr)


def split_statements(body: str) -> List[str]:
    """Split a <% ... %> body on top-level semicolons."""
    out: List[str] = []
    start = 0
    depth = 0
    quote: Optional[str] = None
    escaped = False
    for index, char in enumerate(body):
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in "'\"":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth = max(0, depth - 1)
        elif char == ";" and depth == 0:
            out.append(body[start:index])
            start = index + 1
    out.append(body[start:])
    return out


def split_args(text: str) -> List[str]:
    """Split a call argument list on top-level commas."""
    out: List[str] = []
    start = 0
    depth = 0
    quote: Optional[str] = None
    escaped = False
    for index, char in enumerate(text):
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in "'\"":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth = max(0, depth - 1)
        elif char == "," and depth == 0:
            out.append(text[start:index])
            start = index + 1
    tail = text[start:]
    out.append(tail)
    return [item.strip() for item in out if item.strip()]


def unquote(token: str) -> str:
    token = token.strip()
    if len(token) >= 2 and token[0] == token[-1] and token[0] in "'\"":
        quote = token[0]
        inner = token[1:-1]
        inner = inner.replace("\\\\", "\\")
        inner = inner.replace("\\" + quote, quote)
        return inner
    return token


def band_label(band: str) -> str:
    match = BAND_RE.match(band)
    if not match:
        return band.upper()
    base = {"2g": "2G", "5g": "5G", "6g": "6G", "60g": "60G"}.get(
        match.group(1), match.group(1).upper()
    )
    index = int(match.group(2))
    return base if index == 1 else f"{base}-{index}"


def band_nband(band: str) -> str:
    """Return the Broadcom nband value used by 3004 state.js/pages.

    2 is 2.4 GHz, 1 is 5 GHz, 4 is 6 GHz and 6 is 60 GHz.
    """
    match = BAND_RE.match(band)
    if not match:
        return "2"
    return {
        "2g": "2",
        "5g": "1",
        "6g": "4",
        "60g": "6",
    }.get(match.group(1), "2")


def nvram_escape(value: str) -> str:
    """Mimic ej_nvram_get(): &#N without a semicolon for special characters."""
    out: List[str] = []
    for byte in value.encode("utf-8"):
        char = chr(byte)
        if 32 <= byte < 127 and char not in '"&<>\\':
            out.append(char)
        elif char == "\\":
            out.append("\\")
        else:
            out.append("&#%d" % byte)
    return "".join(out)


def nvram_clean_escape(value: str) -> str:
    """Mimic ej_nvram_clean_get(): &#N; with a semicolon."""
    out: List[str] = []
    for byte in value.encode("utf-8"):
        char = chr(byte)
        if 32 <= byte < 127 and char not in '"&<>':
            out.append(char)
        else:
            out.append("&#%d;" % byte)
    return "".join(out)


def char_to_ascii(value: str) -> str:
    """Mimic char_to_ascii_safe_with_utf8(): percent-encode non-alnum bytes."""
    out: List[str] = []
    for byte in value.encode("utf-8"):
        char = chr(byte)
        if byte < 128 and char.isalnum():
            out.append(char)
        else:
            out.append("%%%02X" % byte)
    return "".join(out)


def safe_text(value: str) -> str:
    """Filter a query-string parameter like ej_get_parameter()."""
    return "".join(
        char for char in value if char.isalnum() or char in "-_./:"
    )


# ---------------------------------------------------------------------------
# Profiles and dictionaries
# ---------------------------------------------------------------------------


@dataclass
class Profile:
    id: str
    label: str
    model: str
    ui: str
    menu_tree: str
    bands: List[str]
    overlays: List[Tuple[str, str]]
    nvram: Dict[str, str]
    features: Dict[str, int]


@dataclass
class MockOverrides:
    """Scenario overrides supplied on the command line."""

    nvram: Dict[str, str] = field(default_factory=dict)
    asp: Dict[str, str] = field(default_factory=dict)
    sysinfo: Dict[str, str] = field(default_factory=dict)
    features: Dict[str, object] = field(default_factory=dict)


@dataclass
class RenderContext:
    profile: Profile
    theme: str
    query: Dict[str, List[str]]
    nvram: Dict[str, str]
    ui_support: Dict[str, int]
    asp: Dict[str, str] = field(default_factory=dict)
    sysinfo: Dict[str, str] = field(default_factory=dict)
    unknown: Set[str] = field(default_factory=set)
    missing_dict: Set[str] = field(default_factory=set)

    @property
    def nbands(self) -> List[str]:
        return [band_nband(band) for band in self.profile.bands]


def load_profiles() -> Tuple[str, Dict[str, Profile]]:
    raw = json.loads(PROFILES_PATH.read_text(encoding="utf-8"))
    profiles: Dict[str, Profile] = {}
    for profile_id, entry in raw.get("profiles", {}).items():
        overlays: List[Tuple[str, str]] = []
        for item in entry.get("overlays", []):
            if isinstance(item, str):
                overlays.append((item, ""))
            else:
                overlays.append((item["path"], item.get("map", "")))
        profiles[profile_id] = Profile(
            id=profile_id,
            label=entry.get("label", profile_id),
            model=entry["model"],
            ui=entry.get("ui", "default"),
            menu_tree=entry.get("menuTree", "menuTree.js"),
            bands=list(entry.get("bands", ["2g1", "5g1"])),
            overlays=overlays,
            nvram={str(key): str(value) for key, value in entry.get("nvram", {}).items()},
            features={str(key): int(value) for key, value in entry.get("features", {}).items()},
        )
    default = raw.get("default") or (next(iter(profiles)) if profiles else "")
    if default not in profiles:
        raise SystemExit(f"error: default profile {default!r} is not defined in {PROFILES_PATH}")
    return default, profiles


def load_dictionary() -> Dict[str, str]:
    path = WWW / "EN.dict"
    data: Dict[str, str] = {}
    if not path.is_file():
        warn(f"missing dictionary: {path}")
        return data
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    for line in text.splitlines():
        line = line.rstrip("\r")
        if not line or line.startswith("#") or line.startswith("["):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        data[key.strip()] = value
    return data


def discover_is_support_keys() -> Set[str]:
    keys: Set[str] = set()
    if not WWW.is_dir():
        return keys
    for path in WWW.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        keys.update(IS_SUPPORT_RE.findall(text))
    return keys


DICT: Dict[str, str] = {}
IS_SUPPORT_KEYS: Set[str] = set()


def dict_value(key: str, model: str) -> Optional[str]:
    value = DICT.get(key)
    if value is None:
        return None
    return value.replace("ZVMODELVZ", model).replace("RT-N66U", model)


# ---------------------------------------------------------------------------
# Mock router state
# ---------------------------------------------------------------------------


def build_nvram(profile: Profile, theme: str) -> Dict[str, str]:
    nvram = dict(COMMON_NVRAM)
    nvram.update(profile.nvram)

    bands = profile.bands
    nvram["wlnband_list"] = "<".join(bands)
    nvram["wl_ifnames"] = " ".join(f"wl{index}" for index in range(len(bands)))
    for index, band in enumerate(bands):
        nband = band_nband(band)
        label = band_label(band)
        nvram[f"wl{index}_nband"] = nband
        nvram[f"wl{index}_ssid"] = f"ASUS_{label}"
        nvram[f"wl{index}_bss_enabled"] = "1"
        nvram[f"wl{index}_auth_mode_x"] = "psk2"
        nvram[f"wl{index}_wpa_psk"] = "preview1234"
        nvram[f"wl{index}_crypto"] = "aes"
        nvram[f"wl{index}_channel"] = "0"
        nvram[f"wl{index}_bw"] = "0"
        nvram[f"wl{index}_acs"] = "1"
        nvram[f"wl{index}_closed"] = "0"
        nvram[f"wl{index}_vifnames"] = f"wl{index}.1 wl{index}.2"

    nvram["webui_theme_mode"] = theme
    return nvram


def build_ui_support(profile: Profile) -> Dict[str, int]:
    support = {key: 0 for key in IS_SUPPORT_KEYS}
    support.update(COMMON_FEATURES)
    support.update(profile.features)
    # Aliases used by different pages.
    if profile.features.get("rog"):
        support["rog"] = 1
        support["ROG_UI"] = 1
    if profile.features.get("tuf"):
        support["tuf"] = 1
        support["TUF_UI"] = 1
    return support


def make_context(
    profile: Profile,
    theme: str,
    query: Dict[str, List[str]],
    overrides: Optional[MockOverrides] = None,
) -> RenderContext:
    overrides = overrides or MockOverrides()
    # Apply scenario nvram after build_nvram() has set webui_theme_mode, so an
    # explicit --nvram value always wins over the --theme default.
    nvram = build_nvram(profile, theme)
    nvram.update(overrides.nvram)
    ui_support = build_ui_support(profile)
    ui_support.update(overrides.features)
    return RenderContext(
        profile=profile,
        theme=theme,
        query=query,
        nvram=nvram,
        ui_support=ui_support,
        asp=dict(overrides.asp),
        sysinfo=dict(overrides.sysinfo),
    )


def modern_supported(profile: Profile) -> bool:
    for key in ("rog", "tuf", "TS_UI", "UI4", "business", "proart"):
        if profile.features.get(key):
            return False
    return True


# ---------------------------------------------------------------------------
# ASP / dictionary renderer
# ---------------------------------------------------------------------------


def eval_call(name: str, args: List[str], ctx: RenderContext) -> str:
    def arg(index: int, default: str = "") -> str:
        if index >= len(args):
            return default
        return unquote(args[index])

    if name in ctx.asp:
        return ctx.asp[name]
    if name in ("nvram_get", "nvram_default_get", "wl_nvram_get"):
        return nvram_escape(ctx.nvram.get(arg(0), ""))
    if name == "nvram_clean_get":
        return nvram_clean_escape(ctx.nvram.get(arg(0), ""))
    if name == "nvram_char_to_ascii" or name == "wl_nvram_char_to_ascii":
        return char_to_ascii(ctx.nvram.get(arg(1), ""))
    if name == "nvram_match":
        return arg(2) if ctx.nvram.get(arg(0), "") == arg(1) and re.fullmatch(
            r"[A-Za-z0-9]+", arg(2)
        ) else ""
    if name == "nvram_match_x":
        return arg(3) if ctx.nvram.get(arg(1), "") == arg(2) and re.fullmatch(
            r"[A-Za-z0-9]+", arg(3)
        ) else ""
    if name == "nvram_dump":
        return ""
    if name == "get_ui_support":
        return json.dumps(ctx.ui_support, separators=(",", ":"))
    if name == "get_parameter":
        value = ctx.query.get(arg(0), [""])[0]
        return safe_text(value)
    if name == "get_ascii_parameter":
        value = ctx.query.get(arg(0), [""])[0]
        return char_to_ascii(value)
    if name == "get_header_info":
        return json.dumps(
            {
                "host": "router.asus.com",
                "current_page": "index.asp",
                "protocol": "http",
                "port": 80,
            },
            separators=(",", ":"),
        )
    if name == "get_machine_name":
        return ctx.profile.model
    if name == "get_wan_unit":
        return "0"
    if name == "get_operation_mode":
        return "1"
    if name == "get_default_reboot_time":
        return "0"
    if name == "get_next_lanip":
        return "{next_lanip: '192.168.50.2'}"
    if name == "get_label_mac":
        return '"00:00:00:00:00:00"'
    if name == "uptime":
        return "Thu Jan  1 00:00:00 2026 (0 secs since boot)"
    if name in ("wanlink", "first_wanlink", "secondary_wanlink"):
        if args:
            return "1"
        return wanlink_functions(name, ctx)
    if name in ("wanstate", "dual_wanstate"):
        return "1"
    if name == "ajax_wanstate":
        return "<wan>0</wan>\n<wan>0</wan>\n<wan>0</wan>"
    if name == "secondary_ajax_wanstate":
        return "<wan>0</wan>\n<wan>0</wan>\n<wan>0</wan>"
    if name == "ajax_dualwanstate":
        return (
            "<first_wan>0</first_wan>\n"
            "<first_wan>0</first_wan>\n"
            "<first_wan>0</first_wan>\n"
            "<second_wan>0</second_wan>\n"
            "<second_wan>0</second_wan>\n"
            "<second_wan>0</second_wan>"
        )
    if name in ("wan_bonding_speed", "wan_bonding_p1_status", "wan_bonding_p2_status"):
        return "0"
    if name == "sysinfo":
        return ctx.sysinfo.get(arg(0), "0")
    if name == "wl_nband_info":
        return "[" + ", ".join("'%s'" % band for band in ctx.nbands) + "]"
    if name == "wl_get_guestnetwork":
        return "[]"
    if name in ("wl_control_channel", "wl_extent_channel"):
        return "[]"
    if name == "wl_auth_list":
        return "[]"
    if name.startswith(("channel_list_", "chanspecs_")):
        return "[]"
    if name.startswith(("wl_cap_", "wl_chipnum_")):
        return ""
    if name == "get_support_region_list":
        return "[]"
    if name == "get_rwd_mapping_table":
        return "[]"
    if name in (
        "get_all_accounts",
        "get_stbPortMappings",
        "get_rbkList",
        "get_folder_tree",
        "get_cfg_clientlist",
        "get_all_basic_clientlist",
        "get_wol_clientlist",
        "dhcp_leases",
        "dhcpLeaseInfo",
        "dhcpLeaseMacList",
        "get_arp_table",
        "get_static_client",
    ):
        return "[]"
    if name in (
        "get_connlist_array",
        "get_ipv6clients_array",
        "get_vserver_array",
        "get_upnp_array",
    ):
        # These hooks emit JavaScript statements (they populate arrays that
        # the page has already declared), not an expression value.
        return ""
    if name == "apps_info":
        return "[]"
    if name == "apps_state_info":
        return APPS_STATE_IDLE
    if name == "apps_action":
        return ""
    if name == "ipv6_pinholes":
        return IPV6_PINHOLES
    if name == "get_ipv6net_array":
        return IPV6_NET_ARRAYS
    if name in (
        "UI_cloud_status",
        "httpd_cert_info",
        "login_error_info",
        "get_wan_lan_status",
        "get_clientlist",
        "get_basic_clientlist",
    ):
        if name == "get_wan_lan_status":
            return json.dumps(
                {
                    "portSpeed": {
                        "10G SFP+": 0,
                        "10G LAN": 0,
                        "2.5G WAN": 0,
                        "2.5G LAN1": 0,
                        "2.5G LAN2": 0,
                        "1G LAN1": 0,
                        "1G LAN2": 0,
                        "1G LAN3": 0,
                        "1G LAN4": 0,
                    },
                    "portLink": {},
                },
                separators=(",", ":"),
            )
        return "{}"
    if name in ("available_disk_names_and_sizes", "disk_pool_mapping_info"):
        return DISK_FUNCTIONS
    if name == "get_clientlist_from_json_database":
        return '{"maclist":[],"ClientAPILevel":"2"}'
    if name == "get_AiDisk_status":
        return AIDISK_FUNCTIONS
    if name in ("get_permissions_of_account", "get_permissions_of_group"):
        return PERMISSIONS_FUNCTIONS
    if name == "bwdpi_engine_status":
        return '{"DpiEngine":0}'
    if name == "wan_ipv6_network":
        return "{}"
    if name == "shown_language_css":
        # Match the real ej_shown_language_css() shape closely enough for the
        # open-language-menu probe: the <dt> is the selected language and the
        # <dd> entries are the alternatives (EN is selected, so it is omitted).
        return (
            '<li><dl><a href="#"><dt id="selected_lang"></dt></a>'
            '<dd><a onclick="submit_language(this)" id="DE">Deutsch</a></dd>'
            '<dd><a onclick="submit_language(this)" id="FR">Francais</a></dd>'
            "</dl></li>"
        )
    if name in ("abs_index_page", "rel_index_page"):
        return "index.asp" if name == "rel_index_page" else "/index.asp"
    if name == "show_usb_path":
        # Match the real no-device result (web.c:12586-12589).  A fake disk
        # belongs in an explicit --asp show_usb_path=... scenario, not in the
        # default mock.
        return "[]"
    if name == "radio_status":
        return "radio_2=1;\nradio_5=1;"
    if name in ("check_pw", "find_word"):
        return "0"
    if name == "networkmap_page":
        return "index.asp"
    if name == "abs_networkmap_page":
        return "/index.asp"
    if name in ("update_variables", "convert_asus_variables", "asus_nvram_commit",
                "show_file_content", "notify_services", "start_autodet",
                "login_state_hook"):
        return ""
    if name in ("is_logined_hook",):
        return "1"
    if name in ("language_support_list",):
        return '{"EN":"English"}'
    if name.startswith("get_wl_channel_list_"):
        return "[]"
    if name in (
        "wan_get_parameter",
        "lan_get_parameter",
        "dsl_get_parameter",
        "wl_get_parameter",
        "vpn_client_get_parameter",
        "vpn_server_get_parameter",
    ):
        return nvram_escape(ctx.nvram.get(arg(0), ""))
    if name == "get_lan_hwaddr":
        return "00:00:00:00:00:00"
    if name == "check_wireless_encryption":
        return "1"
    if name in (
        "get_basic_clientlist_count",
        "usb_is_exist",
        "check_passwd_strength",
        "check_acorpw",
        "nat_accel_status",
        "get_fwdl_percent",
        "memory_usage",
        "cpu_usage",
        "cpu_core_num",
        "get_cpu_temperature",
        "get_fanctrl_info",
        "wlc_psta_state",
        "act_chksta",
        "cloud_status",
        "dns_status",
        "bwdpi_status",
        "wan_action",
    ):
        return "0"
    if name in (
        "get_allclientlist",
        "get_wclientlist",
        "get_wiredclientlist",
        "get_leases_array",
        "get_route_array",
        "get_tcclass_array",
        "get_tcfilter_array",
        "get_all_groups",
        "get_onboardinglist",
        "yadns_clients",
        "yadns_servers",
        "sitesurvey",
        "get_diag_db",
        "get_isp_list",
        "get_MS_WAN_list",
        "get_MS_WAN_list_Pri",
        "get_vpnc_nondef_wan_prof_list",
    ):
        return "[]"
    if name in (
        "ddns_info",
        "dms_info",
        "get_ap_info",
        "get_modem_info",
        "get_printer_info",
        "get_realip",
        "get_vpnc_status",
        "get_wgsc_status",
        "wtfast_status",
        "bwdpi_monitor_info",
        "bwdpi_monitor_ips",
        "bwdpi_monitor_nonips",
        "bwdpi_monitor_stat",
        "bwdpi_conntrack",
        "bwdpi_appStat",
        "bwdpi_maclist_db",
        "bwdpi_redirect_info",
        "dns_appStat",
        "UI_rs_status",
        "UI_cloud_dropbox_status",
        "UI_cloud_ftpclient_status",
        "UI_cloud_sambaclient_status",
        "UI_cloud_usbclient_status",
        "pms_device_info",
        "pms_devgroup_info",
        "get_customized_attribute",
        "get_share_tree",
        "get_wl_status",
        "get_ipsec_conn",
        "get_iptvSettings",
    ):
        return "{}"

    ctx.unknown.add(name)
    return ""


def render_text(text: str, ctx: RenderContext) -> str:
    def replace_asp(match: Match[str]) -> str:
        output: List[str] = []
        for statement in split_statements(match.group(1)):
            statement = statement.strip()
            if not statement:
                continue
            call = CALL_RE.match(statement)
            if not call:
                if re.fullmatch(r"\d+", statement):
                    output.append(statement)
                continue
            output.append(
                eval_call(call.group(1), split_args(call.group(2)), ctx)
            )
        return "".join(output)

    rendered = ASP_RE.sub(replace_asp, text)

    def replace_dict(match: Match[str]) -> str:
        key = match.group(1)
        value = dict_value(key, ctx.profile.model)
        if value is None:
            ctx.missing_dict.add(key)
            return match.group(0)
        return value

    return DICT_RE.sub(replace_dict, rendered)


# ---------------------------------------------------------------------------
# Document root resolution
# ---------------------------------------------------------------------------


def clean_rel(rel: str) -> Optional[str]:
    rel = rel.replace("\\", "/").lstrip("/")
    if not rel:
        rel = "index.asp"
    parts = [part for part in rel.split("/") if part not in ("", ".")]
    if not parts or ".." in parts:
        return None
    rel = "/".join(parts)
    if rel in DENY_FILES:
        return None
    if any(rel == prefix.rstrip("/") or rel.startswith(prefix) for prefix in DENY_PREFIXES):
        return None
    return rel


def resolve_file(profile: Profile, rel: str) -> Optional[Path]:
    rel = clean_rel(rel)
    if rel is None:
        return None

    if rel == "require/modules/menuTree.js":
        tree = WWW / "require/menuTrees" / profile.menu_tree
        if tree.is_file():
            return tree

    for overlay_path, map_prefix in reversed(profile.overlays):
        overlay = WWW / overlay_path
        if not overlay.is_dir():
            continue
        if map_prefix:
            prefix = map_prefix.rstrip("/")
            if rel == prefix or rel.startswith(prefix + "/"):
                suffix = rel[len(prefix):].lstrip("/")
                candidate = overlay / suffix
            else:
                continue
        else:
            candidate = overlay / rel
        if candidate.is_file():
            return candidate

    candidate = WWW / rel
    if candidate.is_file():
        return candidate
    return None


def iter_pages(profile: Profile) -> List[str]:
    pages: Set[str] = set()
    for path in WWW.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(WWW).as_posix()
        if rel.startswith(("sysdep/", "images/new/", "dashboard/", "mobile/")):
            continue
        if path.suffix.lower() not in (".asp", ".htm", ".html"):
            continue
        if rel.split("/")[-1].startswith(("ajax_", "update_", "get", "set_", "check_", "apply")):
            continue
        if resolve_file(profile, rel) is not None:
            pages.add(rel)

    for overlay_path, map_prefix in profile.overlays:
        overlay = WWW / overlay_path
        if not overlay.is_dir():
            continue
        for path in overlay.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in (".asp", ".htm", ".html"):
                continue
            relative = path.relative_to(overlay).as_posix()
            rel = f"{map_prefix.rstrip('/')}/{relative}" if map_prefix else relative
            if rel.startswith(("sysdep/", "images/new/", "dashboard/", "mobile/")):
                continue
            pages.add(rel)
    return sorted(pages)


# ---------------------------------------------------------------------------
# HTTP application
# ---------------------------------------------------------------------------


class PreviewHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class PreviewApp:
    def __init__(
        self,
        args: argparse.Namespace,
        default_profile: str,
        profiles: Dict[str, Profile],
        overrides: Optional[MockOverrides] = None,
    ):
        self.args = args
        self.default_profile = default_profile
        self.profiles = profiles
        self.overrides = overrides or MockOverrides()
        self.dictionary = load_dictionary()
        self.is_support_keys = discover_is_support_keys()
        global DICT, IS_SUPPORT_KEYS
        DICT = self.dictionary
        IS_SUPPORT_KEYS = self.is_support_keys
        self._version_lock = threading.Lock()
        self._version_value = ""
        self._version_time = 0.0
        self._update_tick = 0
        self._net_rx = 0
        self._net_tx = 0

    def profile_for(self, cookie_value: Optional[str]) -> Profile:
        if cookie_value and cookie_value in self.profiles:
            return self.profiles[cookie_value]
        if self.args.profile and self.args.profile in self.profiles:
            return self.profiles[self.args.profile]
        return self.profiles[self.default_profile]

    def theme_for(self, cookie_value: Optional[str]) -> str:
        if cookie_value in THEMES:
            return cookie_value
        return self.args.theme

    def update_cgi(self, query: Dict[str, List[str]]) -> str:
        output = query.get("output", [""])[0]
        arg0 = query.get("arg0", [""])[0]
        with self._version_lock:
            self._update_tick += 1
            tick = self._update_tick
            if output == "netdev":
                rx_rate = 800000 + int(650000 * math.sin(tick / 3.0))
                tx_rate = 220000 + int(180000 * math.sin(tick / 2.3 + 0.7))
                self._net_rx += max(rx_rate, 1024)
                self._net_tx += max(tx_rate, 1024)
                payload = {
                    "INTERNET": {"rx": self._net_rx, "tx": self._net_tx},
                }
                return "netdev = " + json.dumps(payload) + ";"
        if output == "bandwidth":
            if arg0 == "speed":
                count = 2880
                rx = [
                    int(750000 + 550000 * math.sin(i / 120.0) + 120000 * math.sin(i / 30.0))
                    for i in range(count)
                ]
                tx = [
                    int(260000 + 180000 * math.sin(i / 90.0 + 0.7) + 60000 * math.sin(i / 25.0))
                    for i in range(count)
                ]
                payload = {"INTERNET": {"rx": rx, "tx": tx}}
                return "speed_history = " + json.dumps(payload) + ";"
            if arg0 == "daily":
                entries = []
                for day in range(1, 31):
                    stamp = ((2026 - 1900) << 16) | (11 << 8) | day
                    rx = 420 + (day * 37) % 180
                    tx = 160 + (day * 23) % 90
                    entries.append([stamp, rx * 1024 * 1024, tx * 1024 * 1024])
                return "daily_history = " + json.dumps(entries) + ";"
            if arg0 == "monthly":
                entries = []
                for month in range(0, 13):
                    year = 2025 + (11 + month) // 12
                    mon = (11 + month) % 12
                    stamp = ((year - 1900) << 16) | (mon << 8) | 1
                    rx = 5200 + (month * 613) % 2600
                    tx = 1800 + (month * 311) % 1100
                    entries.append([stamp, rx * 1024 * 1024, tx * 1024 * 1024])
                return "monthly_history = " + json.dumps(entries) + ";"
        return ""

    def version(self) -> str:
        now = time.time()
        with self._version_lock:
            if self._version_value and now - self._version_time < 1.5:
                return self._version_value
        files = 0
        latest = 0
        total = 0
        for root, dirs, names in os.walk(WWW):
            dirs[:] = [name for name in dirs if name != ".git"]
            for name in names:
                path = os.path.join(root, name)
                try:
                    stat = os.stat(path)
                except OSError:
                    continue
                files += 1
                latest = max(latest, stat.st_mtime_ns)
                total += stat.st_size
        for path in (PROFILES_PATH, Path(__file__)):
            try:
                stat = path.stat()
            except OSError:
                continue
            files += 1
            latest = max(latest, stat.st_mtime_ns)
            total += stat.st_size
        value = f"{files}-{latest}-{total & 0xffffffff}"
        with self._version_lock:
            self._version_value = value
            self._version_time = now
        return value

    def is_modern_supported(self, profile: Profile) -> bool:
        return modern_supported(profile)


class PreviewHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "WebUI-Preview/1.0"

    @property
    def app(self) -> PreviewApp:
        return self.server.app  # type: ignore[attr-defined]

    def log_message(self, fmt: str, *args: object) -> None:
        if self.app.args.verbose:
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def do_GET(self) -> None:
        self.handle_preview()

    def do_HEAD(self) -> None:
        self.handle_preview(head=True)

    def do_POST(self) -> None:
        self.handle_preview()

    def cookie(self, name: str) -> Optional[str]:
        raw = self.headers.get("Cookie")
        if not raw:
            return None
        cookie = http.cookies.SimpleCookie()
        try:
            cookie.load(raw)
        except http.cookies.CookieError:
            return None
        morsel = cookie.get(name)
        return morsel.value if morsel else None

    def handle_preview(self, head: bool = False) -> None:
        if self.command == "POST":
            length = self.headers.get("Content-Length", "")
            if length.isdigit() and int(length) > 0:
                self.rfile.read(int(length))
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        profile = self.app.profile_for(self.cookie(COOKIE_PROFILE))
        theme = self.app.theme_for(self.cookie(COOKIE_THEME))

        if path in ("/__preview", "/__preview/"):
            return self.send_control(profile, theme, head)
        if path == "/__preview/client.js":
            return self.send_bytes(200, "text/javascript; charset=utf-8", CLIENT_JS.encode("utf-8"), head)
        if path == "/__preview/state":
            return self.send_state(profile, theme, head)
        if path == "/__preview/version":
            body = json.dumps({"version": self.app.version()}).encode("utf-8")
            return self.send_bytes(200, "application/json", body, head)
        if path == "/__preview/config":
            return self.send_config(query, profile, theme)
        if path == "/appGet.cgi":
            return self.send_appget(profile, theme, query, head)
        if path == "/update.cgi":
            body = self.app.update_cgi(query).encode("utf-8")
            return self.send_bytes(200, "text/javascript; charset=utf-8", body, head)
        if path in APPLY_PATHS:
            return self.send_bytes(200, "text/html; charset=utf-8", b"", head)
        if path.endswith(".cgi"):
            return self.send_bytes(200, "application/json", b"{}", head)
        if path == "/":
            return self.redirect("/index.asp")

        resolved = resolve_file(profile, path.lstrip("/"))
        if resolved is None:
            return self.send_bytes(404, "text/plain; charset=utf-8", b"not found\n", head)

        try:
            data = resolved.read_bytes()
        except OSError:
            return self.send_bytes(404, "text/plain; charset=utf-8", b"not found\n", head)

        suffix = resolved.suffix.lower()
        render = suffix in (".asp", ".htm", ".html", ".js")
        if not render and suffix in (".xml", ".json", ".txt", ".css", ".svg"):
            render = b"<%" in data or b"<#" in data

        if render:
            ctx = make_context(profile, theme, query, self.app.overrides)
            text = render_text(data.decode("utf-8", errors="replace"), ctx)
            if self.app.args.verbose and (ctx.unknown or ctx.missing_dict):
                if ctx.unknown:
                    print(
                        "unhandled ASP functions in %s: %s"
                        % (path, ", ".join(sorted(ctx.unknown))),
                        file=sys.stderr,
                    )
                if ctx.missing_dict:
                    print(
                        "missing dictionary keys in %s: %s"
                        % (path, ", ".join(sorted(ctx.missing_dict))),
                        file=sys.stderr,
                    )
            content_type = content_type_for(suffix)
            if content_type.startswith("text/html"):
                text = inject_styles(text, self.app.args.style)
            if content_type.startswith("text/html") and "__preview_probe" in query:
                text = inject_probe(
                    text, path, self.app.args.selector, self.app.args.eval
                )
                body = text.encode("utf-8")
            else:
                body = text.encode("utf-8")
                if (
                    content_type.startswith("text/html")
                    and not self.app.args.no_toolbar
                    and "__preview_bare" not in query
                    and "<body" in text.lower()
                ):
                    body = inject_badge(text).encode("utf-8")
            return self.send_bytes(200, content_type, body, head)

        return self.send_bytes(200, content_type_for(suffix), data, head)

    def send_bytes(self, code: int, content_type: str, body: bytes, head: bool = False) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def redirect(self, location: str) -> None:
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def send_control(self, profile: Profile, theme: str, head: bool) -> None:
        pages = iter_pages(profile)
        html = control_page(profile, theme, self.app, pages)
        self.send_bytes(200, "text/html; charset=utf-8", html.encode("utf-8"), head)

    def send_state(self, profile: Profile, theme: str, head: bool) -> None:
        payload = {
            "profile": profile.id,
            "label": profile.label,
            "model": profile.model,
            "ui": profile.ui,
            "theme": theme,
            "modern_supported": self.app.is_modern_supported(profile),
            "auto_reload": not self.app.args.no_reload,
            "version": self.app.version(),
            "profiles": [
                {
                    "id": item.id,
                    "label": item.label,
                    "model": item.model,
                    "ui": item.ui,
                    "modern_supported": self.app.is_modern_supported(item),
                }
                for item in self.app.profiles.values()
            ],
        }
        self.send_bytes(
            200, "application/json", json.dumps(payload).encode("utf-8"), head
        )

    def send_config(
        self, query: Dict[str, List[str]], profile: Profile, theme: str
    ) -> None:
        requested_profile = query.get("profile", [profile.id])[0]
        requested_theme = query.get("theme", [theme])[0]
        target = query.get("next", ["/__preview/"])[0] or "/__preview/"
        if not target.startswith("/") or target.startswith("//"):
            target = "/__preview/"
        if requested_profile not in self.app.profiles:
            requested_profile = profile.id
        if requested_theme not in THEMES:
            requested_theme = theme
        self.send_response(302)
        self.send_header(
            "Set-Cookie",
            f"{COOKIE_PROFILE}={urllib.parse.quote(requested_profile)}; Path=/; SameSite=Lax",
        )
        self.send_header(
            "Set-Cookie",
            f"{COOKIE_THEME}={urllib.parse.quote(requested_theme)}; Path=/; SameSite=Lax",
        )
        self.send_header("Location", target)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def send_appget(
        self, profile: Profile, theme: str, query: Dict[str, List[str]], head: bool
    ) -> None:
        ctx = make_context(profile, theme, query, self.app.overrides)
        hook = query.get("hook", [""])[0]
        payload: Dict[str, object] = {}
        for part in hook.split(";"):
            part = part.strip()
            if not part:
                continue
            call = CALL_RE.match(part)
            if not call:
                continue
            name = call.group(1)
            args = split_args(call.group(2))
            value = appget_value(name, args, ctx)
            key = appget_key(name, args)
            payload[key] = value
        self.send_bytes(
            200, "application/json", json.dumps(payload).encode("utf-8"), head
        )


def content_type_for(suffix: str) -> str:
    if suffix in (".asp", ".htm", ".html"):
        return "text/html; charset=utf-8"
    if suffix == ".js":
        return "text/javascript; charset=utf-8"
    if suffix == ".css":
        return "text/css; charset=utf-8"
    if suffix == ".svg":
        return "image/svg+xml"
    if suffix == ".json":
        return "application/json"
    if suffix == ".xml":
        return "text/xml; charset=utf-8"
    guessed, _ = mimetypes.guess_type("file" + suffix)
    return guessed or "application/octet-stream"


def appget_key(name: str, args: List[str]) -> str:
    if name in ("nvram_get", "nvram_default_get", "wl_nvram_get"):
        return unquote(args[0]) if args else name
    if name in ("nvram_char_to_ascii", "wl_nvram_char_to_ascii"):
        return unquote(args[1]) if len(args) > 1 else name
    if args and name != "get_clientlist":
        return f"{name}-{unquote(args[0])}"
    return name


def appget_value(name: str, args: List[str], ctx: RenderContext) -> object:
    """Return a JSON-serialisable value for one /appGet.cgi hook."""
    def arg(index: int, default: str = "") -> str:
        if index >= len(args):
            return default
        return unquote(args[index])

    if name in ctx.asp:
        return ctx.asp[name]
    if name in ("nvram_get", "nvram_default_get", "wl_nvram_get"):
        return nvram_escape(ctx.nvram.get(arg(0), ""))
    if name in ("nvram_char_to_ascii", "wl_nvram_char_to_ascii"):
        return char_to_ascii(ctx.nvram.get(arg(1), ""))
    if name == "get_ui_support":
        return ctx.ui_support
    if name == "get_header_info":
        return {
            "host": "router.asus.com",
            "current_page": "index.asp",
            "protocol": "http",
            "port": 80,
        }
    if name == "get_parameter":
        return safe_text(ctx.query.get(arg(0), [""])[0])
    if name == "get_ascii_parameter":
        return char_to_ascii(ctx.query.get(arg(0), [""])[0])
    if name == "get_clientlist":
        return {}
    if name == "get_clientlist_from_json_database":
        return {"maclist": [], "ClientAPILevel": "2"}
    if name in ("get_cfg_clientlist", "get_wol_clientlist", "get_basic_clientlist"):
        return []
    if name == "language_support_list":
        return {"EN": "English"}
    if name == "wl_nband_info":
        return ctx.nbands
    if name.startswith("wl_cap_"):
        return {}
    if name.startswith("chanspecs_"):
        return []
    if name.startswith("get_wl_channel_list_"):
        return [1, 6, 11] if "2g" in name else list(range(36, 165, 4))
    if name == "wl_control_channel":
        return 0
    if name == "uptime":
        return "Thu Jan  1 00:00:00 2026 (0 secs since boot)"
    if name == "get_label_mac":
        return "00:00:00:00:00:00"
    if name == "get_next_lanip":
        return "192.168.50.2"
    if name == "check_wireless_encryption":
        return "1"
    if name == "get_wan_unit":
        return 0
    if name == "get_operation_mode":
        return 1
    if name in ("wanlink", "first_wanlink", "secondary_wanlink", "wanstate", "dual_wanstate"):
        return 1
    if name == "sysinfo":
        return ctx.sysinfo.get(arg(0), "0")
    if name == "get_default_reboot_time":
        return 0
    if name == "get_wan_lan_status":
        return {"portSpeed": {}, "portLink": {}}
    if name == "get_AiDisk_status":
        return 0
    if name in ("get_all_accounts", "get_ipv6clients_array", "get_stbPortMappings",
                "get_rbkList", "get_folder_tree"):
        return []
    if name == "apps_info":
        return []
    if name == "apps_state_info":
        return {}
    if name == "apps_action":
        return ""
    if name == "UI_cloud_status":
        return {}
    if name == "find_word":
        return 0
    if name in ("show_file_content", "nvram_dump", "update_variables"):
        return ""
    if name == "bwdpi_engine_status":
        return {"DpiEngine": 0}
    if name == "wan_ipv6_network":
        return {}
    ctx.unknown.add(name)
    return ""


def inject_styles(html: str, styles: Sequence[str]) -> str:
    """Append --style snippets to the page head (probe and shot).

    ASP fragments such as ajax_onboarding.asp and update_clients.asp are
    served as text/html but loaded as scripts, so only full documents with a
    head are eligible for style injection.
    """
    if not styles:
        return html
    lowered = html.lower()
    if "<head" not in lowered or "</head>" not in lowered:
        return html
    snippet = "".join(
        '<style data-webui-preview-style>%s</style>' % item for item in styles
    )
    index = lowered.rfind("</head>")
    return html[:index] + snippet + html[index:]


def inject_badge(html: str) -> str:
    snippet = '<script src="/__preview/client.js"></script>'
    index = html.lower().rfind("</body>")
    if index == -1:
        return html + snippet
    return html[:index] + snippet + html[index:]


PROBE_COLLECTOR_TEMPLATE = r"""<script>
(function () {
	if (window.__previewProbe && window.__previewProbe.installed) return;
	var state = window.__previewProbe = {
		installed: true,
		errors: [],
		allow: __ALLOWLIST__
	};
	function allowed(message) {
		for (var i = 0; i < state.allow.length; i++) {
			try {
				if (new RegExp(state.allow[i]).test(message)) return true;
			}
			catch (error) { /* ignore an invalid allowlist entry */ }
		}
		return false;
	}
	function record(type, message, source, line, column) {
		if (message === null || message === undefined) message = "";
		message = String(message);
		if (!message || allowed(message)) return;
		state.errors.push({
			type: type,
			message: message,
			source: source ? String(source) : "",
			line: line || 0,
			column: column || 0
		});
	}
	window.addEventListener("error", function (event) {
		if (!event) return;
		/* Resource load failures are reported separately as brokenImages. */
		if (!event.message && !event.error) return;
		var message = event.message || (event.error && event.error.message) || String(event.error || "");
		record("error", message, event.filename, event.lineno, event.colno);
	});
	window.addEventListener("unhandledrejection", function (event) {
		var reason = event ? event.reason : null;
		var message = reason && reason.message ? reason.message : String(reason === undefined ? "" : reason);
		var source = reason && reason.stack ? String(reason.stack).split("\n")[1] || "" : "";
		record("unhandledrejection", message, source, 0, 0);
	});
	var originalConsoleError = console.error;
	console.error = function () {
		var parts = [];
		for (var i = 0; i < arguments.length; i++) {
			var value = arguments[i];
			if (value && value.message) parts.push(String(value.message));
			else parts.push(String(value));
		}
		record("console.error", parts.join(" "));
		if (originalConsoleError) return originalConsoleError.apply(console, arguments);
	};
})();
</script>"""


PROBE_REPORTER_TEMPLATE = r"""<script>
(function () {
	var CONFIG = __CONFIG__;
	var reported = false;

	function round(value) {
		return Math.round(value * 100) / 100;
	}

	function rectOf(element) {
		var box = element.getBoundingClientRect();
		return {
			x: round(box.x),
			y: round(box.y),
			width: round(box.width),
			height: round(box.height),
			top: round(box.top),
			right: round(box.right),
			bottom: round(box.bottom),
			left: round(box.left)
		};
	}

	function labelOf(element) {
		if (element.id) return "#" + element.id;
		var classes = (element.getAttribute("class") || "").trim().split(/\s+/).filter(Boolean);
		if (classes.length) return "." + classes.join(".");
		return element.tagName ? element.tagName.toLowerCase() : "unknown";
	}

	function isVisible(element, style) {
		var box = element.getBoundingClientRect();
		if (box.width <= 0 || box.height <= 0) return false;
		if (!style) style = window.getComputedStyle(element);
		return style.display !== "none" && style.visibility !== "hidden" &&
			style.visibility !== "collapse";
	}

	function bannerReport() {
		var banner = document.querySelector(".banner1");
		if (!banner) return { present: false };
		var box = banner.getBoundingClientRect();
		var children = [];
		for (var i = 0; i < banner.children.length; i++) {
			var child = banner.children[i];
			var style = window.getComputedStyle(child);
			if (!isVisible(child, style)) continue;
			children.push({
				label: labelOf(child),
				tag: child.tagName ? child.tagName.toLowerCase() : "",
				rect: rectOf(child)
			});
		}
		var overlaps = [];
		for (var a = 0; a < children.length; a++) {
			for (var b = a + 1; b < children.length; b++) {
				var first = children[a].rect;
				var second = children[b].rect;
				var width = Math.min(first.right, second.right) - Math.max(first.left, second.left);
				var height = Math.min(first.bottom, second.bottom) - Math.max(first.top, second.top);
				if (width > 1 && height > 1) {
					overlaps.push([children[a].label, children[b].label]);
				}
			}
		}
		var outOfBounds = [];
		var tolerance = 1;
		for (var c = 0; c < children.length; c++) {
			var childRect = children[c].rect;
			if (childRect.left < box.left - tolerance ||
			    childRect.top < box.top - tolerance ||
			    childRect.right > box.right + tolerance ||
			    childRect.bottom > box.bottom + tolerance) {
				outOfBounds.push(children[c].label);
			}
		}
		return {
			present: true,
			rect: rectOf(banner),
			children: children,
			overlaps: overlaps,
			contained: outOfBounds.length === 0,
			outOfBounds: outOfBounds
		};
	}

	function brokenImageReport() {
		var broken = [];
		var images = document.querySelectorAll("img[src]");
		for (var i = 0; i < images.length; i++) {
			var image = images[i];
			if (!isVisible(image)) continue;
			if (image.naturalWidth !== 0) continue;
			broken.push({
				src: image.getAttribute("src") || "",
				alt: image.getAttribute("alt") || "",
				id: image.id || "",
				className: image.getAttribute("class") || ""
			});
		}
		return broken;
	}

	function evalReport() {
		var results = [];
		for (var i = 0; i < CONFIG.evals.length; i++) {
			var expression = CONFIG.evals[i];
			try {
				results.push({
					expression: expression,
					value: String(window.eval(expression))
				});
			}
			catch (error) {
				results.push({
					expression: expression,
					error: String(error && error.message || error)
				});
			}
		}
		return results;
	}

	function selectorReport(selector) {
		var pseudo = "";
		var match = /::?(before|after)\s*$/.exec(selector);
		var base = selector;
		if (match) {
			pseudo = "::" + match[1].toLowerCase();
			base = selector.slice(0, match.index).trim() || "*";
		}
		var elements;
		try {
			elements = document.querySelectorAll(base);
		}
		catch (error) {
			return { selector: selector, error: String(error && error.message || error) };
		}
		var visibleCount = 0;
		for (var i = 0; i < elements.length; i++) {
			if (isVisible(elements[i])) visibleCount++;
		}
		var result = {
			selector: selector,
			count: elements.length,
			visibleCount: visibleCount
		};
		if (pseudo) result.pseudo = pseudo;
		if (!elements.length) {
			result.childCount = 0;
			result.rect = null;
			result.display = null;
			result.visibility = null;
			result.color = null;
			result.backgroundImage = null;
			result.backgroundColor = null;
			result.innerText = "";
			result.innerTextTruncated = false;
			result.value = null;
			result.selectedValue = null;
			result.content = null;
			result.maskImage = null;
			result.zIndex = null;
			result.borderRadius = null;
			result.borderColor = null;
			result.fontSize = null;
			result.fontFamily = null;
			result.boxShadow = null;
			return result;
		}
		var element = elements[0];
		var style = window.getComputedStyle(element);
		var text = element.innerText !== undefined ? element.innerText : element.textContent;
		text = String(text === null || text === undefined ? "" : text).trim();
		result.childCount = element.children ? element.children.length : 0;
		result.rect = rectOf(element);
		result.display = style.display;
		result.visibility = style.visibility;
		result.color = style.color;
		result.backgroundImage = style.backgroundImage;
		result.maskImage = style.maskImage || style.webkitMaskImage || "none";
		result.borderRadius = style.borderRadius;
		result.borderColor = style.borderColor;
		result.fontSize = style.fontSize;
		result.fontFamily = style.fontFamily;
		result.boxShadow = style.boxShadow;
		result.innerText = text.length > 2000 ? text.slice(0, 2000) : text;
		result.innerTextTruncated = text.length > 2000;
		var tag = element.tagName ? element.tagName.toLowerCase() : "";
		if (tag === "input" || tag === "textarea" || tag === "select") {
			result.value = String(element.value === undefined || element.value === null ? "" : element.value);
			if (tag === "select") result.selectedValue = result.value;
		}
		if (pseudo) {
			var pseudoStyle = window.getComputedStyle(element, pseudo);
			result.display = pseudoStyle.display;
			result.visibility = pseudoStyle.visibility;
			result.content = pseudoStyle.content;
			result.backgroundColor = pseudoStyle.backgroundColor;
			result.backgroundImage = pseudoStyle.backgroundImage;
			result.maskImage = pseudoStyle.maskImage || pseudoStyle.webkitMaskImage || "none";
			result.zIndex = pseudoStyle.zIndex;
		}
		else {
			result.backgroundColor = style.backgroundColor;
		}
		return result;
	}

	function collect() {
		var root = document.documentElement;
		var selectors = {};
		for (var i = 0; i < CONFIG.selectors.length; i++) {
			selectors[CONFIG.selectors[i]] = selectorReport(CONFIG.selectors[i]);
		}
		var errors = [];
		if (window.__previewProbe && window.__previewProbe.errors) {
			errors = window.__previewProbe.errors.slice();
		}
		return {
			page: CONFIG.page,
			title: document.title,
			theme: root.getAttribute("data-webui-theme"),
			variant: root.getAttribute("data-webui-variant"),
			skin: root.getAttribute("data-webui-skin"),
			modernLinks: document.querySelectorAll('link[href*="/css/webui-modern/"]').length,
			scrollWidth: root.scrollWidth,
			clientWidth: root.clientWidth,
			overflow: root.scrollWidth > root.clientWidth,
			banner: bannerReport(),
			brokenImages: brokenImageReport(),
			errors: errors,
			evals: evalReport(),
			selectors: selectors
		};
	}

	function report() {
		if (reported) return;
		reported = true;
		var payload;
		try {
			payload = collect();
		}
		catch (error) {
			payload = { page: CONFIG.page, error: String(error && error.stack || error) };
		}
		var holder = document.createElement("script");
		holder.type = "application/json";
		holder.id = "__preview_probe__";
		holder.textContent = JSON.stringify(payload).replace(/</g, "\\u003c");
		(document.body || document.documentElement).appendChild(holder);
	}

	if (document.readyState === "complete") {
		window.setTimeout(report, 0);
	}
	else {
		window.addEventListener("load", function () { window.setTimeout(report, 2500); });
	}
	window.setTimeout(report, 6000);
})();
</script>"""


PROBE_REPORT_RE = re.compile(
    r'<script\b[^>]*\bid=["\']__preview_probe__["\'][^>]*>(.*?)</script>',
    re.S | re.I,
)


def inject_probe(
    html: str,
    page: str,
    selectors: Sequence[str],
    evals: Sequence[str] = (),
) -> str:
    """Inject the error collector and reporter used by --probe."""
    allowlist = json.dumps(list(PROBE_ALLOWLIST))
    collector = PROBE_COLLECTOR_TEMPLATE.replace("__ALLOWLIST__", allowlist)
    config = json.dumps(
        {"page": page, "selectors": list(selectors), "evals": list(evals)},
        separators=(",", ":"),
    ).replace("</", "<\\/")
    reporter = PROBE_REPORTER_TEMPLATE.replace("__CONFIG__", config)
    head = re.search(r"<head\b[^>]*>", html, re.I)
    if head:
        html = html[: head.end()] + collector + html[head.end() :]
    else:
        html = collector + html
    index = html.lower().rfind("</body>")
    if index == -1:
        return html + reporter
    return html[:index] + reporter + html[index:]


def extract_probe_report(dom: str) -> Optional[dict]:
    match = PROBE_REPORT_RE.search(dom)
    if not match:
        return None
    try:
        payload = json.loads(match.group(1))
    except (TypeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


# ---------------------------------------------------------------------------
# Browser-side helpers
# ---------------------------------------------------------------------------


CLIENT_JS = r"""
(function () {
	if (window.top !== window.self) return;
	if (window.location.pathname.indexOf('/__preview/') === 0) return;

	var AUTO_KEY = 'webuiPreviewAutoReload';
	var state = null;

	function storageGet(key, fallback) {
		try {
			var value = window.localStorage.getItem(key);
			return value === null ? fallback : value;
		}
		catch (error) {
			return fallback;
		}
	}

	function storageSet(key, value) {
		try {
			window.localStorage.setItem(key, value);
		}
		catch (error) {
			/* private browsing */
		}
	}

	function badgeText() {
		if (!state) return 'Preview';
		var bits = ['Preview', state.model || state.profile];
		if (state.ui && state.ui !== 'default') bits.push(state.ui.toUpperCase());
		bits.push(state.theme === 'modern' ? 'Modern \u2192 Asuswrt 6 Black' :
			state.theme === 'modern-light' ? 'Modern Light \u2192 Asuswrt 6' :
			state.theme === 'wrt6' ? 'Asuswrt 6' :
			state.theme === 'wrt6-dark' ? 'Asuswrt 6 Black' : 'Legacy');
		return bits.join(' \u00b7 ');
	}

	function build() {
		var host = document.createElement('div');
		host.id = 'webui-preview-badge';
		host.style.cssText = 'position:fixed;right:14px;bottom:14px;z-index:2147483647;' +
			'font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;';
		var root = host.attachShadow({ mode: 'open' });
		root.innerHTML = [
			'<style>',
			'.wrap{display:flex;align-items:center;gap:6px;padding:5px 8px;border-radius:999px;',
			'background:#111827;color:#e5e7eb;box-shadow:0 6px 18px rgba(0,0,0,.35);',
			'font-size:12px;line-height:1;border:1px solid rgba(255,255,255,.12)}',
			'a.main{color:#e5e7eb;text-decoration:none;font-weight:600;white-space:nowrap}',
			'a.main:hover{color:#93c5fd}',
			'label{display:flex;align-items:center;gap:3px;color:#9ca3af;cursor:pointer;white-space:nowrap}',
			'input{accent-color:#3b82f6;margin:0}',
			'button{background:none;border:0;color:#9ca3af;cursor:pointer;font-size:14px;line-height:1;padding:0 2px}',
			'button:hover{color:#fff}',
			'</style>',
			'<div class="wrap">',
			'<a class="main" id="main" href="/__preview/" title="Open the local preview control page">Preview</a>',
			'<label title="Reload when a source file changes"><input id="auto" type="checkbox"> reload</label>',
			'<button id="reload" title="Reload now">&#8635;</button>',
			'</div>'
		].join('');
		document.documentElement.appendChild(host);

		var auto = root.getElementById('auto');
		auto.checked = storageGet(AUTO_KEY, '1') !== '0';
		auto.addEventListener('change', function () {
			storageSet(AUTO_KEY, auto.checked ? '1' : '0');
		});
		root.getElementById('reload').addEventListener('click', function () {
			window.location.reload();
		});
		return { root: root, main: root.getElementById('main'), auto: auto };
	}

	var badge = build();
	var version = null;

	fetch('/__preview/state', { cache: 'no-store' })
		.then(function (response) { return response.json(); })
		.then(function (data) {
			state = data;
			version = data.version;
			badge.main.textContent = badgeText();
			if (!data.auto_reload) badge.auto.checked = false;
		})
		.catch(function () { /* preview server not available */ });

	window.setInterval(function () {
		if (!badge.auto.checked || !version) return;
		fetch('/__preview/version', { cache: 'no-store' })
			.then(function (response) { return response.json(); })
			.then(function (data) {
				if (data.version && data.version !== version) {
					window.location.reload();
				}
			})
		.catch(function () { /* ignore */ });
	}, 2000);
})();
"""


def control_page(profile: Profile, theme: str, app: PreviewApp, pages: Sequence[str]) -> str:
    options = []
    for item in app.profiles.values():
        selected = " selected" if item.id == profile.id else ""
        options.append(
            f'<option value="{html_escape(item.id)}"{selected}>{html_escape(item.label)}</option>'
        )

    theme_options = []
    for value in THEMES:
        selected = " selected" if value == theme else ""
        theme_options.append(
            f'<option value="{value}"{selected}>{html_escape(THEME_LABELS.get(value, value))}</option>'
        )

    modern_ok = app.is_modern_supported(profile)
    note = ""
    if not modern_ok:
        note = (
            '<p class="warn">This profile uses a branded UI (ROG/TUF/TS/UI4/'
            "business/proart). The theme setting is hidden there by design; "
            "selecting an Asuswrt 6 theme should have no effect.</p>"
        )

    page_items = "\n".join(
        f'<li><a href="/{html_escape(page)}">{html_escape(page)}</a></li>'
        for page in pages
    )
    common = [
        "index.asp",
        "Advanced_System_Content.asp",
        "Advanced_Wireless_Content.asp",
        "Advanced_WAN_Content.asp",
        "Advanced_LAN_Content.asp",
        "Advanced_BasicFirewall_Content.asp",
        "device-map/router.asp",
        "QIS_wizard.htm",
        "Main_Login.asp",
    ]
    common_items = "\n".join(
        f'<li><a href="/{html_escape(page)}">{html_escape(page)}</a></li>'
        for page in common
        if page in pages
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Web UI local preview</title>
<style>
:root {{ color-scheme: dark; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; padding: 32px; font: 14px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
       background: #0b1220; color: #d1d5db; }}
main {{ max-width: 980px; margin: 0 auto; }}
h1 {{ margin: 0 0 4px; font-size: 24px; color: #f9fafb; }}
p.lead {{ margin: 0 0 24px; color: #9ca3af; }}
section {{ background: #111827; border: 1px solid #1f2937; border-radius: 12px; padding: 20px; margin-bottom: 18px; }}
h2 {{ margin: 0 0 12px; font-size: 16px; color: #f3f4f6; }}
label {{ display: block; margin: 0 0 6px; color: #9ca3af; font-size: 12px; text-transform: uppercase; letter-spacing: .04em; }}
select, input[type=text] {{ width: 100%; padding: 9px 10px; border-radius: 8px; border: 1px solid #374151;
       background: #0b1220; color: #f3f4f6; font: inherit; }}
.row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 16px; }}
.actions {{ display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }}
a.button {{ display: inline-block; padding: 9px 14px; border-radius: 8px; background: #2563eb; color: #fff;
       text-decoration: none; font-weight: 600; }}
a.button.secondary {{ background: #1f2937; color: #d1d5db; }}
p.warn {{ margin: 14px 0 0; padding: 10px 12px; border-radius: 8px; background: #3f2d12; color: #fbbf24; }}
ul.pages {{ list-style: none; padding: 0; margin: 0; max-height: 420px; overflow: auto; border-top: 1px solid #1f2937; }}
ul.pages li {{ padding: 6px 4px; border-bottom: 1px solid #172033; }}
ul.pages a {{ color: #93c5fd; text-decoration: none; }}
ul.pages a:hover {{ text-decoration: underline; }}
details summary {{ cursor: pointer; color: #9ca3af; margin-top: 12px; }}
small {{ color: #6b7280; }}
</style>
</head>
<body>
<main>
<h1>Web UI local preview</h1>
<p class="lead">Real pages from <code>release/src/router/www</code> with mock router state.
Pick a device and appearance, then open the UI. Changes to CSS/JS are visible after a refresh.</p>

<section>
<h2>Session</h2>
<div class="row">
<div>
<label for="profile">Device / UI</label>
<select id="profile">{''.join(options)}</select>
</div>
<div>
<label for="theme">Appearance</label>
<select id="theme">{''.join(theme_options)}</select>
</div>
</div>
<div class="actions">
<a class="button" href="/index.asp">Open Web UI</a>
<a class="button secondary" href="/__preview/">Apply selection</a>
<a class="button secondary" href="/Advanced_System_Content.asp">System page</a>
<small>selection is stored in cookies</small>
</div>
{note}
</section>

<section>
<h2>Common pages</h2>
<ul class="pages">{common_items}</ul>
<details>
<summary>All pages ({len(pages)})</summary>
<input type="text" id="filter" placeholder="Filter pages...">
<ul class="pages" id="all-pages">{page_items}</ul>
</details>
</section>

<section>
<h2>Notes</h2>
<p>This is not a router emulator: nvram, clients and traffic data are mocked, forms do not
apply, and pages that depend on missing hardware features may show empty widgets.
Unknown ASP functions render as blank; run <code>preview.py --audit</code> to find them.</p>
</section>
</main>
<script>
(function () {{
	var profile = document.getElementById('profile');
	var theme = document.getElementById('theme');
	function apply() {{
		var next = encodeURIComponent('/__preview/');
		window.location.href = '/__preview/config?profile=' + encodeURIComponent(profile.value) +
			'&theme=' + encodeURIComponent(theme.value) + '&next=' + next;
	}}
	profile.addEventListener('change', apply);
	theme.addEventListener('change', apply);

	var filter = document.getElementById('filter');
	if (filter) {{
		filter.addEventListener('input', function () {{
			var needle = filter.value.toLowerCase();
			document.querySelectorAll('#all-pages li').forEach(function (item) {{
				item.style.display = item.textContent.toLowerCase().indexOf(needle) === -1 ? 'none' : '';
			}});
		}});
	}}
}})();
</script>
</body>
</html>
"""


def html_escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


# ---------------------------------------------------------------------------
# Audit and screenshots
# ---------------------------------------------------------------------------


def node_check(node: str, text: str) -> Tuple[bool, str]:
    """Run `node --check` on a JavaScript text, returning (ok, stderr)."""
    with tempfile.NamedTemporaryFile(
        "w", suffix=".js", delete=False, encoding="utf-8"
    ) as handle:
        handle.write(text)
        temp_path = handle.name
    try:
        proc = subprocess.run(
            [node, "--check", temp_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    finally:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
    return proc.returncode == 0, proc.stderr or ""


def node_error_summary(stderr: str) -> str:
    lines = [line.rstrip() for line in stderr.strip().splitlines() if line.strip()]
    if not lines:
        return "node --check failed"
    location = lines[0]
    line_number = location.rsplit(":", 1)[-1] if ":" in location else "?"
    source = lines[1].strip() if len(lines) > 1 else ""
    error = next((line.strip() for line in lines if "Error:" in line), lines[-1].strip())
    if source:
        return f"line {line_number}: {source} -> {error}"
    return error


def inline_scripts(text: str) -> List[str]:
    """Return the bodies of inline JavaScript <script> blocks."""
    scripts: List[str] = []
    for match in SCRIPT_RE.finditer(text):
        attrs, body = match.group(1), match.group(2)
        if re.search(r"\bsrc\s*=", attrs, re.I):
            continue
        type_match = re.search(r"\btype\s*=\s*[\"']([^\"']+)", attrs, re.I)
        if type_match:
            script_type = type_match.group(1).lower()
            if "javascript" not in script_type and script_type != "module":
                continue
        if body.strip():
            scripts.append(body)
    return scripts


def audit(app: PreviewApp, profile: Profile) -> int:
    ctx = make_context(profile, app.args.theme, {}, app.overrides)
    resolved: Dict[str, Path] = {}
    for path in WWW.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(WWW).as_posix()
        if rel.startswith(("sysdep/", "dashboard/", "mobile/")):
            continue
        if path.suffix.lower() in (".asp", ".htm", ".html", ".js"):
            resolved[rel] = path
    for overlay_path, map_prefix in profile.overlays:
        overlay = WWW / overlay_path
        if not overlay.is_dir():
            continue
        for path in overlay.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in (".asp", ".htm", ".html", ".js"):
                continue
            relative = path.relative_to(overlay).as_posix()
            rel = f"{map_prefix.rstrip('/')}/{relative}" if map_prefix else relative
            resolved[rel] = path
    resolved["require/modules/menuTree.js"] = (
        WWW / "require/menuTrees" / profile.menu_tree
    )

    failures = 0
    checked_js = 0
    checked_pages = 0
    checked_inline = 0
    node = shutil.which("node")
    for rel in sorted(resolved):
        path = resolved[rel]
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            print(f"SKIP {rel}: {error}")
            continue
        rendered = render_text(text, ctx)
        if rel.endswith(".js"):
            if not node:
                continue
            checked_js += 1
            ok, stderr = node_check(node, rendered)
            if not ok:
                failures += 1
                print(f"FAIL audit: {rel}: {node_error_summary(stderr)}")
        elif rel.endswith((".asp", ".htm", ".html")):
            checked_pages += 1
            if not node:
                continue
            for index, script in enumerate(inline_scripts(rendered), start=1):
                checked_inline += 1
                ok, stderr = node_check(node, script)
                if not ok:
                    failures += 1
                    print(
                        f"FAIL audit: {rel} inline script {index}: "
                        f"{node_error_summary(stderr)}"
                    )

    if ctx.unknown:
        print(
            "WARN audit: unhandled ASP functions: "
            + ", ".join(sorted(ctx.unknown))
        )
    if ctx.missing_dict:
        print(
            "WARN audit: missing dictionary keys: "
            + ", ".join(sorted(ctx.missing_dict))
        )
    if not node:
        print("SKIP audit: node not found, JavaScript syntax was not checked")
    if failures:
        print(f"FAIL audit: {failures} script(s) failed node --check")
        return 1
    print(
        f"PASS audit: rendered {checked_pages} page(s), checked {checked_js} "
        f"external and {checked_inline} inline script(s)"
    )
    return 0


def find_chrome() -> Optional[str]:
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


def connect_host(host: str) -> str:
    """Return a loopback address for a wildcard listen address."""
    return "127.0.0.1" if host in ("0.0.0.0", "::", "") else host


def wait_for_port(host: str, port: int, timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.05)
    return False


def shot(app: PreviewApp, server: PreviewHTTPServer, pages: Sequence[str]) -> int:
    chrome = find_chrome()
    if not chrome:
        print("error: no Chrome/Chromium found for --shot", file=sys.stderr)
        return 2
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    host, port = server.server_address[:2]
    host = connect_host(host)
    results = 0
    for index, page in enumerate(pages):
        page_path = page if page.startswith("/") else "/" + page
        url = f"http://{host}:{port}{page_path}"
        url += ("&" if "?" in url else "?") + "__preview_bare=1"
        name = re.sub(r"[^A-Za-z0-9_.-]+", "_", page_path.strip("/")) or "index"
        output = ARTIFACTS / f"{app.args.profile or 'profile'}-{app.args.theme}-{name}.png"
        profile_dir = Path(tempfile.mkdtemp(prefix="webui-preview-chrome-"))
        command = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-first-run",
            "--disable-dev-shm-usage",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            f"--user-data-dir={profile_dir}",
            f"--window-size={app.args.window_size}",
            "--virtual-time-budget=8000",
            f"--screenshot={output}",
            url,
        ]
        try:
            proc = subprocess.run(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                timeout=30,
            )
        except subprocess.TimeoutExpired:
            shutil.rmtree(profile_dir, ignore_errors=True)
            print(f"FAIL shot: {page_path}: timed out after 30s", file=sys.stderr)
            continue
        except OSError as error:
            shutil.rmtree(profile_dir, ignore_errors=True)
            print(f"FAIL shot: {page_path}: {error}", file=sys.stderr)
            continue
        finally:
            shutil.rmtree(profile_dir, ignore_errors=True)
        if proc.returncode != 0 or not output.is_file():
            print(f"FAIL shot: {page_path}", file=sys.stderr)
            if proc.stderr:
                print(proc.stderr.strip().splitlines()[-1], file=sys.stderr)
            continue
        print(f"PASS shot: {output}")
        results += 1
    return 0 if results == len(pages) else 1


def probe(app: PreviewApp, server: PreviewHTTPServer, pages: Sequence[str]) -> int:
    """Render pages with Chrome --dump-dom and print one JSON object per page."""
    chrome = find_chrome()
    if not chrome:
        print("SKIP probe: no Chrome/Chromium found")
        return 0
    host, port = server.server_address[:2]
    host = connect_host(host)
    failures = 0
    for page in pages:
        page_path = page if page.startswith("/") else "/" + page
        url = f"http://{host}:{port}{page_path}"
        url += ("&" if "?" in url else "?") + "__preview_bare=1&__preview_probe=1"
        profile_dir = Path(tempfile.mkdtemp(prefix="webui-preview-probe-"))
        command = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-first-run",
            "--disable-dev-shm-usage",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            f"--user-data-dir={profile_dir}",
            f"--window-size={app.args.window_size}",
            "--virtual-time-budget=8000",
            "--dump-dom",
            url,
        ]
        try:
            proc = subprocess.run(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=30,
            )
        except subprocess.TimeoutExpired:
            shutil.rmtree(profile_dir, ignore_errors=True)
            failures += 1
            print(
                json.dumps(
                    {
                        "page": page_path,
                        "error": "probe timed out after 30s",
                    },
                    ensure_ascii=False,
                )
            )
            continue
        except OSError as error:
            shutil.rmtree(profile_dir, ignore_errors=True)
            failures += 1
            print(
                json.dumps(
                    {"page": page_path, "error": f"could not run Chrome: {error}"},
                    ensure_ascii=False,
                )
            )
            continue
        finally:
            shutil.rmtree(profile_dir, ignore_errors=True)

        report = extract_probe_report(proc.stdout)
        if report is None:
            failures += 1
            payload: Dict[str, object] = {
                "page": page_path,
                "error": "probe reporter did not run",
                "chromeExit": proc.returncode,
            }
            stderr_lines = [line for line in proc.stderr.splitlines() if line.strip()]
            if stderr_lines:
                payload["chromeStderr"] = stderr_lines[-1]
            print(json.dumps(payload, ensure_ascii=False))
            continue
        print(json.dumps(report, ensure_ascii=False))
    return 0 if failures == 0 else 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_key_values(values: Optional[Sequence[str]], option: str) -> Dict[str, str]:
    parsed: Dict[str, str] = {}
    for item in values or []:
        if "=" not in item:
            raise ValueError(f"{option} expects KEY=VALUE, got {item!r}")
        key, value = item.split("=", 1)
        if not key:
            raise ValueError(f"{option} expects a non-empty key, got {item!r}")
        parsed[key] = value
    return parsed


def parse_features(values: Optional[Sequence[str]]) -> Dict[str, object]:
    features: Dict[str, object] = {}
    for key, value in parse_key_values(values, "--feature").items():
        features[key] = int(value) if re.fullmatch(r"-?\d+", value) else value
    return features


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Serve the real AsusWrt-Merlin.ng Web UI with mock router state.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  preview.py\n"
            "  preview.py --profile tuf-ax5400 --theme wrt6\n"
            "  preview.py --audit\n"
            "  preview.py --shot /index.asp /Advanced_System_Content.asp\n"
            "  preview.py --probe /index.asp --selector '.banner1 img'\n"
            "  preview.py --probe /ParentalControl.asp --nvram MULTIFILTER_ALL=1\n"
        ),
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="listen address (default: 127.0.0.1; use --expose for all interfaces)",
    )
    parser.add_argument(
        "--expose",
        action="store_true",
        help="listen on all IPv4 interfaces (0.0.0.0) so the preview is reachable from the LAN",
    )
    parser.add_argument("--port", type=int, default=8099, help="listen port (default: 8099)")
    parser.add_argument("--profile", help="default profile id (see --list-profiles)")
    parser.add_argument("--theme", choices=THEMES, default="legacy", help="default appearance")
    parser.add_argument("--no-reload", action="store_true", help="disable auto-reload in the browser badge")
    parser.add_argument("--no-toolbar", action="store_true", help="do not inject the preview badge")
    parser.add_argument("--verbose", action="store_true", help="log requests and unhandled ASP calls")
    parser.add_argument("--list-profiles", action="store_true", help="list profiles and exit")
    parser.add_argument("--audit", action="store_true", help="render every page/script and check JS syntax")
    parser.add_argument(
        "--shot",
        nargs="*",
        metavar="PAGE",
        help="capture screenshots instead of serving",
    )
    parser.add_argument(
        "--probe",
        nargs="*",
        metavar="PAGE",
        help="render pages with headless Chrome and print one JSON object per page",
    )
    parser.add_argument(
        "--selector",
        action="append",
        default=[],
        metavar="CSS",
        help="selector to inspect during --probe; repeat for more selectors",
    )
    parser.add_argument(
        "--style",
        action="append",
        default=[],
        metavar="CSS",
        help="inject a <style> block into every page head (--probe/--shot only); repeatable",
    )
    parser.add_argument(
        "--eval",
        action="append",
        default=[],
        metavar="EXPR",
        help="evaluate a JavaScript expression during --probe (probe only; rejected for --audit); repeatable",
    )
    parser.add_argument(
        "--nvram",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="override mock nvram after webui_theme_mode is set; repeatable",
    )
    parser.add_argument(
        "--asp",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="override the result of a simple ASP hook; repeatable",
    )
    parser.add_argument(
        "--sysinfo",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="set a sysinfo() map entry; repeatable",
    )
    parser.add_argument(
        "--feature",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="force a get_ui_support() key/value; repeatable",
    )
    parser.add_argument("--out", help="screenshot directory (default: tools/webui-preview/.artifacts)")
    parser.add_argument("--window-size", default="1280,1600", help="screenshot window size")
    parser.add_argument("--open", action="store_true", help="open the control page in a browser")
    parser.add_argument(
        "pages",
        nargs="*",
        metavar="PAGE",
        help="pages for --shot/--probe (may also follow the option directly)",
    )
    args = parser.parse_args(argv)
    if args.expose:
        if args.host not in ("127.0.0.1", "0.0.0.0", "::", ""):
            parser.error(
                "--expose cannot be combined with --host "
                f"{args.host!r}; use one or the other"
            )
        args.host = "0.0.0.0"
    return args


def run_temp_server(
    app: PreviewApp,
    args: argparse.Namespace,
    runner: Callable[[PreviewHTTPServer], int],
) -> int:
    profile = profile_for_args(args, app)
    app.args.profile = profile.id
    try:
        server = PreviewHTTPServer((args.host, 0), PreviewHandler)
    except OSError as error:
        print(f"error: could not start preview server: {error}", file=sys.stderr)
        return 2
    server.app = app  # type: ignore[attr-defined]
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        if not wait_for_port(connect_host(args.host), port):
            print("error: preview server did not start", file=sys.stderr)
            return 2
        return runner(server)
    finally:
        server.shutdown()
        server.server_close()


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    # --style only affects the probe/shot pipeline.  Reject it for the server
    # and for --audit instead of silently ignoring it.
    if args.style and (
        args.audit or (args.probe is None and args.shot is None)
    ):
        print("error: --style requires --probe or --shot", file=sys.stderr)
        return 2
    # --eval only affects --probe.  Reject it for --audit as well so a combined
    # --audit --probe invocation cannot silently ignore the expressions.
    if args.eval and (args.audit or args.probe is None):
        print("error: --eval requires --probe", file=sys.stderr)
        return 2
    if not WWW.is_dir():
        print(f"error: web root not found: {WWW}", file=sys.stderr)
        return 2

    default_profile, profiles = load_profiles()
    if args.profile and args.profile not in profiles:
        print(
            f"error: unknown profile {args.profile!r}; choose from: "
            + ", ".join(profiles),
            file=sys.stderr,
        )
        return 2

    global ARTIFACTS
    if args.out:
        ARTIFACTS = Path(args.out).expanduser().resolve()

    if args.list_profiles:
        for profile_id, profile in profiles.items():
            marker = " (default)" if profile_id == default_profile else ""
            print(f"{profile_id:14s} {profile.model:10s} {profile.ui:8s}{marker}")
        return 0

    try:
        overrides = MockOverrides(
            nvram=parse_key_values(args.nvram, "--nvram"),
            asp=parse_key_values(args.asp, "--asp"),
            sysinfo=parse_key_values(args.sysinfo, "--sysinfo"),
            features=parse_features(args.feature),
        )
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    app = PreviewApp(args, default_profile, profiles, overrides)

    if args.pages and args.shot is None and args.probe is None:
        print(
            "error: page arguments require --shot or --probe",
            file=sys.stderr,
        )
        return 2

    if args.audit:
        profile = profile_for_args(args, app)
        return audit(app, profile)

    if args.probe is not None:
        pages = list(args.probe) + list(args.pages)
        if not pages:
            print("error: --probe needs at least one page", file=sys.stderr)
            return 2
        return run_temp_server(app, args, lambda server: probe(app, server, pages))
    if args.shot is not None:
        pages = list(args.shot) + list(args.pages)
        if not pages:
            print("error: --shot needs at least one page", file=sys.stderr)
            return 2
        return run_temp_server(app, args, lambda server: shot(app, server, pages))

    try:
        server = PreviewHTTPServer((args.host, args.port), PreviewHandler)
    except OSError as error:
        print(f"error: could not listen on {args.host}:{args.port}: {error}", file=sys.stderr)
        return 2
    server.app = app  # type: ignore[attr-defined]
    display_host = connect_host(args.host)
    url = f"http://{display_host}:{args.port}/__preview/"
    print(f"Web UI preview: {url}")
    if args.host in ("0.0.0.0", "::", ""):
        print(
            "Listening on all interfaces (trusted LAN only); use this "
            "machine's LAN address with the same port."
        )
    print(f"Profiles: {', '.join(profiles)}")
    print(f"Default: {app.profile_for(None).id} ({args.theme})")
    print("Press Ctrl+C to stop.")
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
    return 0


def profile_for_args(args: argparse.Namespace, app: PreviewApp) -> Profile:
    if args.profile and args.profile in app.profiles:
        return app.profiles[args.profile]
    return app.profiles[app.default_profile]


if __name__ == "__main__":
    sys.exit(main())
