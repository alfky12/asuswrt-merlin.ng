#!/usr/bin/env python3
"""Static checks for the Web UI Legacy/Modern theme (issue #49).

Dependency-free (Python stdlib only).  Every check prints "PASS <name>: <detail>",
"FAIL <name>: <detail>" or "SKIP <name>: <detail>" lines so that run.sh can
aggregate the result.

Check names: nvram, asp, state, css, tokens, icons, dict-static.
"static" means all of them; "dict" is an alias for dict-static here (run.sh
combines it with the real LnxDictPrep pipeline).
"""

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WWW = ROOT / "release/src/router/www"
MODERN_DIR = WWW / "css/webui-modern"
MODERN_FILES = (
    "webui-modern.css",
    "webui-modern-icons.css",
    "webui-modern-pages.css",
    "webui-modern-light.css",
    "webui-modern-login.css",
    "webui-modern-login-light.css",
    "webui-modern-wrt6.css",
    "webui-modern-login-wrt6.css",
    "webui-modern-wrt6-dark.css",
    "webui-modern-login-wrt6-dark.css",
)
ICON_DIR = WWW / "images/webui-modern/icons"
ICON_CSS = MODERN_DIR / "webui-modern-icons.css"
PAGES_CSS = MODERN_DIR / "webui-modern-pages.css"
LOGIN_CSS = MODERN_DIR / "webui-modern-login.css"
LOGIN_LIGHT_CSS = MODERN_DIR / "webui-modern-login-light.css"
LOGIN_WRT6_CSS = MODERN_DIR / "webui-modern-login-wrt6.css"
LOGIN_WRT6_DARK_CSS = MODERN_DIR / "webui-modern-login-wrt6-dark.css"
LOGIN_ASP = WWW / "Main_Login.asp"
LOGIN_CSS_PATH = "/css/webui-modern/webui-modern-login.css"
LOGIN_LIGHT_CSS_PATH = "/css/webui-modern/webui-modern-login-light.css"
LOGIN_WRT6_CSS_PATH = "/css/webui-modern/webui-modern-login-wrt6.css"
LOGIN_WRT6_DARK_CSS_PATH = "/css/webui-modern/webui-modern-login-wrt6-dark.css"
APP_PAGE = WWW / "APP_Installation.asp"
PARENTAL_PAGES = (
    WWW / "ParentalControl.asp",
    WWW / "sysdep/FUNCTION/PC_SCHED_V3/ParentalControl.asp",
)
LEGACY_ICON_CSS = WWW / "css/icon.css"
LEGACY_INDEX_CSS = WWW / "index_style.css"
MIN_ICONS = 14
MAX_ICON_BYTES = 4096
# APP_Installation.asp emits <div id="<ID>_png" class="app_list">.  Each legacy
# sprite ID must keep a modern icon; unknown installed-app IDs use the
# .app_list fallback (usb.svg).
APP_ICON_MAP = {
    "Aidisk_png": "usb.svg",
    "server_png": "server.svg",
    "mediaserver_png": "server.svg",
    "mediaserver2_png": "server.svg",
    "PrinterServer_png": "printer.svg",
    "modem_png": "modem.svg",
    "downloadmaster_png": "download.svg",
    "DownloadAcceleration_png": "download.svg",
    "aicloud_png": "cloud.svg",
    "TimeMachine_png": "clock.svg",
    "fileflex_png": "document.svg",
}
# The apps_array fallback uses fileflex_png; show_apps() builds the div id from
# apps_array[i][0] + "_png" (fileflex_png), and APP_Installation.asp keeps a
# dedicated #fileflex_png sprite rule.  Expected ids are therefore derived from
# app names, not that icon column.  Add name-only ids here only if they
# intentionally have no sprite rule of their own.
APP_SPRITE_EXCEPTIONS = {}
MASK_PROPERTIES = ("mask", "-webkit-mask", "mask-image", "-webkit-mask-image")
IPV6_SETTINGS_CONTAINERS = (
    "basic_config",
    "ipv6_wan_setting",
    "ipv6_lan_setting",
    "ipv6_dns_setting",
    "auto_config",
    "ipv61_wan_setting",
    "ipv61_lan_setting",
    "ipv61_dns_setting",
)
TOKEN_FILES = (WWW / "css/color-table.css",)
STATE = WWW / "state.js"
DEFAULTS = ROOT / "release/src/router/shared/defaults.c"
ASP = WWW / "Advanced_System_Content.asp"
DICT_KEYS = (
    "WebUI_theme_legacy",
    "WebUI_theme_wrt6",
    "WebUI_theme_wrt6_dark",
    "WebUI_theme_mode_desc",
)
RETIRED_THEME_VALUES = ("modern", "modern-light")
THEME_OPTIONS = ("legacy", "wrt6", "wrt6-dark")
EXPECTED_DICTS = 25
SCOPE = 'html[data-webui-theme="modern"]'
LIGHT_SCOPE = 'html[data-webui-theme="modern"][data-webui-variant="light"]'
SKIN_SCOPE = (
    'html[data-webui-theme="modern"][data-webui-variant="light"]'
    '[data-webui-skin="wrt6"]'
)
SKIN_DARK_SCOPE = (
    'html[data-webui-theme="modern"][data-webui-variant="dark"]'
    '[data-webui-skin="wrt6"]'
)
NON_COLOR_TOKENS = ("--wm-radius", "--wm-radius-sm")
ALL_CHECKS = ("nvram", "asp", "state", "css", "tokens", "skin", "icons", "dict-static")
FORBIDDEN_CSS = ("@import", "http://", "https://", "javascript:", "expression(", "behavior:")
SIZE_BUDGET = 143360
CORE_TARGET = 57344
LIGHT_FILES = ("webui-modern-light.css", "webui-modern-login-light.css")
LIGHT_ADMIN_FILE = "webui-modern-light.css"
LIGHT_LOGIN_FILE = "webui-modern-login-light.css"
LIGHT_ADMIN_BUDGET = 5500
LIGHT_LOGIN_BUDGET = 1200
LIGHT_BUDGET = 6700
SKIN_FILES = ("webui-modern-wrt6.css", "webui-modern-login-wrt6.css")
SKIN_ADMIN_FILE = "webui-modern-wrt6.css"
SKIN_LOGIN_FILE = "webui-modern-login-wrt6.css"
SKIN_ADMIN_BUDGET = 65536
SKIN_LOGIN_BUDGET = 6144
SKIN_BUDGET = 69632
BLACK_SKIN_FILES = ("webui-modern-wrt6-dark.css", "webui-modern-login-wrt6-dark.css")
BLACK_SKIN_ADMIN_FILE = "webui-modern-wrt6-dark.css"
BLACK_SKIN_LOGIN_FILE = "webui-modern-login-wrt6-dark.css"
BLACK_SKIN_ADMIN_BUDGET = 12288
BLACK_SKIN_LOGIN_BUDGET = 6144
BLACK_SKIN_BUDGET = 16384
SKIN_WM_TOKENS = {
    "--wm-bg": "#F5F5F5",
    "--wm-surface": "#FFFFFF",
    "--wm-surface-alt": "#F5F7FA",
    "--wm-surface-raised": "#EEF2F7",
    "--wm-border": "#E4E8EF",
    "--wm-border-strong": "#CBD3DD",
    "--wm-text": "#1A1A1A",
    "--wm-text-muted": "#5C6670",
    "--wm-accent": "#006CE1",
    "--wm-accent-hover": "#0051A8",
    "--wm-accent-strong": "#006CE1",
    "--wm-accent-pressed": "#00448F",
    "--wm-on-accent": "#FFFFFF",
    "--wm-accent-soft": "rgba(0, 108, 225, 0.10)",
    "--wm-warning": "#8A5A00",
    "--wm-radius": "0.75rem",
    "--wm-radius-sm": "0.5rem",
    "--wm-focus-ring": "0 0 0 3px rgba(0, 108, 225, 0.20)",
}
SKIN_CONTRAST_PAIRS = (
    ("--wm-text", "--wm-surface", 4.5),
    ("--wm-text-muted", "--wm-surface", 4.5),
    ("--wm-on-accent", "--wm-accent", 4.5),
    ("--wm-warning", "--wm-surface", 4.5),
)
SKIN_CUSTOM_TOKENS = {
    "--wrt6-text-subtle": "#667085",
}
SKIN_LITERAL_CONTRAST = (
    ("#667085", "#FFFFFF", 4.5),
    ("#667085", "#F5F5F5", 4.5),
)
SKIN_DARK_WM_TOKENS = {
    "--wm-bg": "#0B0B0F",
    "--wm-surface": "#151519",
    "--wm-surface-alt": "#1C1C22",
    "--wm-surface-raised": "#26262E",
    "--wm-border": "#2B2B33",
    "--wm-border-strong": "#3A3A44",
    "--wm-text": "#F5F5F7",
    "--wm-text-muted": "#B3B3BA",
    "--wm-accent": "#006CE1",
    "--wm-accent-hover": "#4C9FFF",
    "--wm-accent-strong": "#006CE1",
    "--wm-accent-pressed": "#00448F",
    "--wm-on-accent": "#FFFFFF",
    "--wm-accent-soft": "rgba(76, 159, 255, 0.16)",
    "--wm-warning": "#F5C451",
    "--wm-radius": "0.75rem",
    "--wm-radius-sm": "0.5rem",
    "--wm-focus-ring": "0 0 0 3px rgba(76, 159, 255, 0.28)",
}
SKIN_DARK_CUSTOM_TOKENS = {
    "--wrt6-link": "#4C9FFF",
    "--wrt6-link-hover": "#69B0FF",
    "--wrt6-action": "#006CE1",
    "--wrt6-action-hover": "#1A6FD0",
    "--wrt6-text-strong": "#FFFFFF",
    "--wrt6-text-body": "#D8D8DE",
    "--wrt6-text-subtle": "#A0A0AA",
    "--wrt6-warning-text": "#F5C451",
}
SKIN_DARK_CONTRAST_PAIRS = (
    ("--wm-text", "--wm-surface", 4.5),
    ("--wm-text-muted", "--wm-surface", 4.5),
    ("--wm-on-accent", "--wm-accent", 4.5),
    ("--wm-warning", "--wm-surface", 4.5),
)
SKIN_DARK_LITERAL_CONTRAST = (
    ("#A0A0AA", "#151519", 4.5),
    ("#A0A0AA", "#0B0B0F", 4.5),
    ("#4C9FFF", "#151519", 4.5),
)
FAILURES = 0


class CheckError(Exception):
    """A CSS parse error with a human-readable message."""


def rel(path):
    return str(path.relative_to(ROOT))


def read_text(path):
    return path.read_text(encoding="utf-8", errors="replace")


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def report(name, problems, detail):
    global FAILURES
    if problems:
        FAILURES += len(problems)
        for problem in problems:
            print(f"FAIL {name}: {problem}")
    else:
        print(f"PASS {name}: {detail}")


# ---------------------------------------------------------------------------
# Small CSS scanner.  Strings are kept (selectors need their quoted values)
# but skipped while looking for structural characters.
# ---------------------------------------------------------------------------


def strip_comments(text):
    """Replace /* ... */ comments with spaces, preserving newlines."""
    out = []
    i = 0
    n = len(text)
    while i < n:
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            if end < 0:
                raise CheckError("unterminated /* comment")
            out.append("\n" * text.count("\n", i, end + 2))
            i = end + 2
        elif text[i] in "\"'":
            quote = text[i]
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == quote:
                    j += 1
                    break
                j += 1
            else:
                raise CheckError("unterminated quoted string")
            out.append(text[i:j])
            i = j
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def parse_rules(text):
    """Return style rules with their declaration bodies.

    Only @media/@supports block at-rules are accepted, and style rules may
    not be nested inside style rules (plain CSS, no preprocessor).
    """
    rules = []
    stack = []
    stmt_start = 0
    i = 0
    n = len(text)
    while i < n:
        char = text[i]
        if char in "\"'":
            quote = char
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == quote:
                    i += 1
                    break
                i += 1
            else:
                raise CheckError("unterminated quoted string")
            continue
        if char == "{":
            prelude = text[stmt_start:i].strip()
            line = line_of(text, stmt_start)
            if not prelude:
                raise CheckError(f"empty rule prelude at line {line}")
            if prelude.startswith("@"):
                match = re.match(r"@([-\w]+)", prelude)
                name = match.group(1).lower() if match else "?"
                if name not in ("media", "supports"):
                    raise CheckError(
                        f"at-rule @{name} at line {line} is not allowed (only @media/@supports)"
                    )
                if stack and stack[-1]["kind"] == "style":
                    raise CheckError(f"at-rule @{name} at line {line} is nested inside a style rule")
                stack.append({"kind": "at"})
            else:
                if stack and stack[-1]["kind"] == "style":
                    raise CheckError(f"nested style rule at line {line}")
                rule = {"selector": prelude, "line": line, "body_start": i + 1}
                rules.append(rule)
                stack.append({"kind": "style", "rule": rule})
            stmt_start = i + 1
        elif char == "}":
            if not stack:
                raise CheckError(f"unbalanced '}}' at line {line_of(text, i)}")
            block = stack.pop()
            if block["kind"] == "style":
                rule = block["rule"]
                rule["body"] = text[rule.pop("body_start") : i]
            stmt_start = i + 1
        elif char == ";":
            # Declarations live inside style blocks and are not statements.
            if not (stack and stack[-1]["kind"] == "style"):
                statement = text[stmt_start:i].strip()
                if statement:
                    if statement.startswith("@"):
                        match = re.match(r"@([-\w]+)", statement)
                        name = match.group(1) if match else "?"
                        raise CheckError(f"at-rule @{name} statement is not allowed")
                    raise CheckError(
                        f"unexpected statement outside a rule at line {line_of(text, stmt_start)}: "
                        f"{statement[:40]!r}"
                    )
                stmt_start = i + 1
        i += 1
    if stack:
        raise CheckError(f"unbalanced '{{' ({len(stack)} unclosed block(s))")
    trailing = text[stmt_start:].strip()
    if trailing:
        raise CheckError(f"trailing content after the last rule: {trailing[:40]!r}")
    return rules


def split_selector_list(selector):
    """Split on top-level commas, respecting strings, () and []."""
    parts = []
    start = 0
    depth = 0
    i = 0
    while i < len(selector):
        char = selector[i]
        if char in "\"'":
            quote = char
            i += 1
            while i < len(selector):
                if selector[i] == "\\":
                    i += 2
                    continue
                if selector[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if char in "([":
            depth += 1
        elif char in ")]":
            depth = max(0, depth - 1)
        elif char == "," and depth == 0:
            parts.append(selector[start:i])
            start = i + 1
        i += 1
    parts.append(selector[start:])
    return [part.strip() for part in parts if part.strip()]


def iter_urls(text):
    """Yield (start, end, raw_target) for every url(...) in text."""
    for match in re.finditer(r"url\s*\(", text, re.I):
        start = match.start()
        i = match.end()
        quote = None
        while i < len(text):
            char = text[i]
            if quote:
                if char == "\\":
                    i += 2
                    continue
                if char == quote:
                    quote = None
            else:
                if char in "\"'":
                    quote = char
                elif char == ")":
                    break
            i += 1
        raw = text[match.end() : i].strip()
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
            raw = raw[1:-1].strip()
        yield start, i + 1, raw


def mask_urls(text):
    """Blank url(...) payloads so protocol checks do not flag data: URIs."""
    chars = list(text)
    for start, end, _ in iter_urls(text):
        for i in range(start, end):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)


def neutralize_data_urls(text):
    """Blank the payload of data: urls before structural CSS parsing.

    Unquoted data: URIs may legally contain ';' and '}' (for example an inline
    SVG with a style block).  Replacing the payload with spaces keeps the
    scanner from treating those characters as CSS structure.  The original
    text is still used for !important and url() resolution; data: targets are
    skipped there anyway.
    """
    chars = list(text)
    for start, end, raw in iter_urls(text):
        if not raw.lower().startswith("data:"):
            continue
        payload_start = text.find("(", start) + 1
        for i in range(payload_start, end - 1):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)


def iter_var_calls(text):
    """Yield (arguments, position) for every var(...) including nested ones."""
    for match in re.finditer(r"var\s*\(", text):
        start = match.end()
        depth = 1
        i = start
        while i < len(text):
            char = text[i]
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        yield text[start:i], match.start()


# ---------------------------------------------------------------------------
# CSS layer
# ---------------------------------------------------------------------------


def load_css():
    """Parse the modern CSS layer once for the css and tokens checks."""
    result = {
        "parsed": [],
        "problems": [],
        "files": 0,
        "selectors": 0,
        "urls": 0,
        "important": 0,
        "unjustified": 0,
        "size": 0,
        "dark_size": 0,
        "light_admin": 0,
        "light_login": 0,
        "light_size": 0,
        "skin_admin": 0,
        "skin_login": 0,
        "skin_size": 0,
        "black_skin_admin": 0,
        "black_skin_login": 0,
        "black_skin_size": 0,
    }

    for name in MODERN_FILES:
        path = MODERN_DIR / name
        if not path.is_file():
            result["problems"].append(f"missing {rel(path)} (expected before T4/T5)")

    if not MODERN_DIR.is_dir():
        return result

    files = sorted(MODERN_DIR.glob("*.css"))
    if not files and result["problems"]:
        return result

    result["files"] = len(files)
    result["size"] = sum(path.stat().st_size for path in files)

    for path in files:
        raw = read_text(path)
        try:
            code = strip_comments(raw)
            structure = neutralize_data_urls(code)
            rules = parse_rules(structure)
        except CheckError as error:
            result["problems"].append(f"{rel(path)}: {error}")
            continue
        result["parsed"].append((path, raw, code, rules))

        # Every selector must be scoped to the modern attribute.
        for rule in rules:
            for selector in split_selector_list(rule["selector"]):
                result["selectors"] += 1
                if not selector.startswith(SCOPE):
                    result["problems"].append(
                        f"{rel(path)}:{rule['line']}: selector is not scoped: {selector!r} "
                        f'(must start with {SCOPE})'
                    )

        # Forbidden constructs.  url() payloads are masked so an inline SVG
        # data: URI with its xmlns="http://www.w3.org/2000/svg" is not flagged.
        masked = mask_urls(code).lower()
        for token in FORBIDDEN_CSS:
            pos = masked.find(token)
            if pos >= 0:
                result["problems"].append(
                    f"{rel(path)}:{line_of(masked, pos)}: forbidden token {token!r}"
                )

        # Every local url() target must resolve.
        for start, _end, target in iter_urls(code):
            result["urls"] += 1
            if not target:
                continue
            lowered = target.lower()
            if lowered.startswith("javascript:"):
                result["problems"].append(
                    f"{rel(path)}:{line_of(code, start)}: forbidden javascript: url() target"
                )
                continue
            if lowered.startswith(("data:", "#", "//", "http://", "https://")):
                continue
            clean = target.split("#", 1)[0].split("?", 1)[0]
            if not clean:
                continue
            if clean.startswith("/"):
                resolved = WWW / clean.lstrip("/")
            else:
                resolved = path.parent / clean
            if not resolved.is_file():
                result["problems"].append(
                    f"{rel(path)}:{line_of(code, start)}: url() target not found: {target!r}"
                )

        # !important is allowed but must carry a reason comment.  Non-gating.
        lines = raw.splitlines()
        for match in re.finditer(r"!\s*important", code, re.I):
            result["important"] += 1
            line = line_of(code, match.start())
            same_line = line - 1 < len(lines) and "/*" in lines[line - 1]
            previous_line = line >= 2 and "/*" in lines[line - 2]
            if same_line or previous_line:
                continue
            result["unjustified"] += 1
            print(
                f"INFO css: {rel(path)}:{line}: !important without a comment "
                "on the same or previous line"
            )

        # The modern layer must not reference fonts that are not shipped.
        for rule in rules:
            for match in re.finditer(r"font-family\s*:\s*([^;}]+)", rule["body"], re.I):
                value = match.group(1).strip()
                lowered = value.lower()
                if "roboto condensed" in lowered or re.search(r"\brog", lowered):
                    result["problems"].append(
                        f"{rel(path)}:{rule['line']}: forbidden font-family {value!r} "
                        "(ROG-only font, not shipped for modern mode)"
                    )

    if result["size"] >= SIZE_BUDGET:
        result["problems"].append(
            f"modern CSS layer is {result['size']} bytes; budget is < {SIZE_BUDGET} bytes"
        )

    # Phase 2b splits the layer: the dark files keep the Phase 2 core target and
    # the two light files have their own hard budgets.  The light file sizes are
    # taken by name so an unrelated CSS file can never hide in the light budget.
    light_sizes = {
        name: (
            (MODERN_DIR / name).stat().st_size
            if (MODERN_DIR / name).is_file()
            else 0
        )
        for name in LIGHT_FILES
    }
    light_admin = light_sizes[LIGHT_ADMIN_FILE]
    light_login = light_sizes[LIGHT_LOGIN_FILE]
    light_size = sum(light_sizes.values())
    result["light_admin"] = light_admin
    result["light_login"] = light_login
    result["light_size"] = light_size

    skin_sizes = {
        name: (
            (MODERN_DIR / name).stat().st_size
            if (MODERN_DIR / name).is_file()
            else 0
        )
        for name in SKIN_FILES
    }
    skin_admin = skin_sizes[SKIN_ADMIN_FILE]
    skin_login = skin_sizes[SKIN_LOGIN_FILE]
    skin_size = sum(skin_sizes.values())
    result["skin_admin"] = skin_admin
    result["skin_login"] = skin_login
    result["skin_size"] = skin_size

    black_skin_sizes = {
        name: (
            (MODERN_DIR / name).stat().st_size
            if (MODERN_DIR / name).is_file()
            else 0
        )
        for name in BLACK_SKIN_FILES
    }
    black_skin_admin = black_skin_sizes[BLACK_SKIN_ADMIN_FILE]
    black_skin_login = black_skin_sizes[BLACK_SKIN_LOGIN_FILE]
    black_skin_size = sum(black_skin_sizes.values())
    result["black_skin_admin"] = black_skin_admin
    result["black_skin_login"] = black_skin_login
    result["black_skin_size"] = black_skin_size

    result["dark_size"] = (
        result["size"] - light_size - skin_size - black_skin_size
    )
    dark_size = result["dark_size"]

    if dark_size >= CORE_TARGET:
        result["problems"].append(
            f"dark modern CSS layer is {dark_size} bytes; the Phase 2 core target "
            f"is < {CORE_TARGET} bytes (hard cap {SIZE_BUDGET}). Trim at least "
            f"{dark_size - CORE_TARGET + 1} bytes or move the addition to a "
            "deferred phase."
        )
    if light_admin > LIGHT_ADMIN_BUDGET:
        result["problems"].append(
            f"{LIGHT_ADMIN_FILE} is {light_admin} bytes; the light admin budget "
            f"is <= {LIGHT_ADMIN_BUDGET} bytes"
        )
    if light_login > LIGHT_LOGIN_BUDGET:
        result["problems"].append(
            f"{LIGHT_LOGIN_FILE} is {light_login} bytes; the light login budget "
            f"is <= {LIGHT_LOGIN_BUDGET} bytes"
        )
    if light_size > LIGHT_BUDGET:
        result["problems"].append(
            f"light modern CSS layer is {light_size} bytes "
            f"(admin {light_admin} + login {light_login}); the light budget is "
            f"<= {LIGHT_BUDGET} bytes"
        )
    if skin_admin > SKIN_ADMIN_BUDGET:
        result["problems"].append(
            f"{SKIN_ADMIN_FILE} is {skin_admin} bytes; the Asuswrt 6 skin admin "
            f"budget is <= {SKIN_ADMIN_BUDGET} bytes"
        )
    if skin_login > SKIN_LOGIN_BUDGET:
        result["problems"].append(
            f"{SKIN_LOGIN_FILE} is {skin_login} bytes; the Asuswrt 6 login skin "
            f"budget is <= {SKIN_LOGIN_BUDGET} bytes"
        )
    if skin_size > SKIN_BUDGET:
        result["problems"].append(
            f"Asuswrt 6 skin CSS layer is {skin_size} bytes "
            f"(admin {skin_admin} + login {skin_login}); the skin budget is "
            f"<= {SKIN_BUDGET} bytes"
        )
    if black_skin_admin > BLACK_SKIN_ADMIN_BUDGET:
        result["problems"].append(
            f"{BLACK_SKIN_ADMIN_FILE} is {black_skin_admin} bytes; the Asuswrt 6 "
            f"Black admin budget is <= {BLACK_SKIN_ADMIN_BUDGET} bytes"
        )
    if black_skin_login > BLACK_SKIN_LOGIN_BUDGET:
        result["problems"].append(
            f"{BLACK_SKIN_LOGIN_FILE} is {black_skin_login} bytes; the Asuswrt 6 "
            f"Black login budget is <= {BLACK_SKIN_LOGIN_BUDGET} bytes"
        )
    if black_skin_size > BLACK_SKIN_BUDGET:
        result["problems"].append(
            f"Asuswrt 6 Black CSS layer is {black_skin_size} bytes "
            f"(admin {black_skin_admin} + login {black_skin_login}); the black "
            f"skin budget is <= {BLACK_SKIN_BUDGET} bytes"
        )

    # Regression guards for the visual-QA review. These are text-level because
    # the current visual fixture does not render the status panel, VLAN page or
    # Parental Controls table yet.
    pages_path = MODERN_DIR / "webui-modern-pages.css"
    base_path = MODERN_DIR / "webui-modern.css"
    wrt6_path = MODERN_DIR / "webui-modern-wrt6.css"
    if wrt6_path.is_file():
        wrt6 = read_text(wrt6_path)
        if re.search(
            r'\[style\*="rgb\(\s*255\s*,\s*204\s*,\s*0\s*\)"',
            wrt6,
            re.I,
        ):
            result["problems"].append(
                "inline warning rgb selectors must anchor rgb(255, 204, 0) to "
                "a color: declaration (box-shadow/background-color overmatch)"
            )
    if pages_path.is_file() and base_path.is_file():
        pages = read_text(pages_path)
        base = read_text(base_path)
        if "#phy_ports .port_status_bg" not in pages:
            result["problems"].append(
                "port rules must be scoped to #phy_ports so the VLAN page keeps its grid"
            )
        if re.search(r'html\[data-webui-theme="modern"\]\s+\.hint-color\s*\{', pages):
            result["problems"].append(
                "global .hint-color must stay a warning colour; scope the muted rule"
            )
        if "#mainTable_table .hint-color" not in pages:
            result["problems"].append(
                "Parental Controls .hint-color muted rule is missing"
            )
        if ".FormTable td span:not([class])" not in base:
            result["problems"].append(
                "FormTable unclassed span reset is missing"
            )
        split = re.search(
            r'html\[data-webui-theme="modern"\] \.menu_Split\s*\{([^}]*)\}', base
        )
        if not split or "box-sizing: border-box" not in split.group(1):
            result["problems"].append(
                ".menu_Split must use box-sizing: border-box"
            )
        if ".modern_switch" not in base:
            result["problems"].append(
                "modern switch styles are missing from webui-modern.css"
            )

        # Parental Controls uses a class, not #mainTable_table: that id is also
        # generated by AiProtection, YandexDNS, QoS and ContentFilter, so a
        # layout scoped to it would change those pages too.
        parental_grid = {
            f"{SCOPE} .parental_table > thead > tr": False,
            f"{SCOPE} .parental_table > tbody > tr": False,
        }
        nested_contents = {
            f"{SCOPE} .parental_table td > table": False,
            f"{SCOPE} .parental_table td > table > tbody": False,
            f"{SCOPE} .parental_table td > table > tbody > tr": False,
        }
        layout_property = re.compile(
            r"(?:^|;)\s*(?:display|float|position|top|right|bottom|left|inset|"
            r"width|height|min-width|max-width|min-height|max-height|"
            r"margin(?:-[^:;]+)?|padding(?:-[^:;]+)?|"
            r"flex(?:-[^:;]+)?|grid(?:-[^:;]+)?|gap(?:-[^:;]+)?|"
            r"box-sizing)\s*:"
        )
        bare_main_layout = []
        for path, _raw, _code, rules in result["parsed"]:
            for rule in rules:
                body = re.sub(r"\s+", " ", rule["body"]).strip().lower()
                for selector in split_selector_list(rule["selector"]):
                    selector = re.sub(r"\s+", " ", selector).strip()
                    if selector in parental_grid and (
                        "display: grid" in body
                        and "grid-template-columns: 110px minmax(0, 1fr) 52px 52px"
                        in body
                    ):
                        parental_grid[selector] = True
                    if selector in nested_contents and "display: contents" in body:
                        nested_contents[selector] = True
                    if "#mainTable_table" in selector and ".parental_table" not in selector:
                        if layout_property.search(body):
                            bare_main_layout.append(
                                f"{rel(path)}:{rule['line']}: {selector}"
                            )

        for selector, found in parental_grid.items():
            if not found:
                result["problems"].append(
                    "Parental Controls card grid selector is missing or lacks the "
                    f"110px/1fr/52px/52px grid: {selector}"
                )
        for selector, found in nested_contents.items():
            if not found:
                result["problems"].append(
                    "Parental Controls identity selector is missing display: contents: "
                    f"{selector}"
                )
        for item in bare_main_layout:
            result["problems"].append(
                f"{item}: layout must be scoped to .parental_table, "
                "not bare #mainTable_table"
            )

        # 3004 has two ParentalControl variants: the legacy page in www/
        # (addRow_main(16), deleteRow_main(this, 'mac'),
        # genEnableArray_main(i,this), onclick gen_lantowanTable(i)) and the
        # sysdep/FUNCTION/PC_SCHED_V3 overlay used by newer builds
        # (no-argument handlers and jQuery click bindings).  Both are installed
        # on real builds depending on the model, so both must keep the hook.
        handlers = {
            "addRow_main": r'onClick="addRow_main\(\d*\)"',
            "deleteRow_main": (
                r'onclick=\\?"deleteRow_main\(this(?:,[^)]*)?\);\\?"'
            ),
            "genEnableArray_main": (
                r'onchange="genEnableArray_main\((?:[^)]*,)?this\);"'
            ),
            "gen_lantowanTable": (
                r'(?:onclick=\\?"gen_lantowanTable\([^)]*\);\\?"|'
                r"\.click\(\s*client_time_obj\s*,\s*gen_lantowanTable\s*\))"
            ),
            "applyRule": r'onClick="applyRule\(1\);"',
            "selectAll": r'onchange="selectAll\(\);"',
            "pullLANIPList": r'onclick="pullLANIPList\(this\);"',
            "hideClients_Block": r'onClick="hideClients_Block\(\);"',
            "validator.isHWAddr": (
                r'onKeyPress="return validator\.isHWAddr\(this,event\)"'
            ),
        }
        for parental_page in PARENTAL_PAGES:
            label = rel(parental_page)
            if not parental_page.is_file():
                result["problems"].append(f"missing {label}")
                continue
            parental = read_text(parental_page)
            branch = re.search(
                r'var\s+parentalClass\s*=\s*\(window\.webuiTheme\s*&&\s*'
                r'window\.webuiTheme\.mode\s*===\s*"modern"\)\s*\?\s*'
                r'" parental_table"\s*:\s*""\s*;',
                parental,
            )
            occurrences = [
                line for line in parental.splitlines() if "parental_table" in line
            ]
            if not branch:
                result["problems"].append(
                    f"{label}: parental_table must be added only by "
                    'the window.webuiTheme.mode === "modern" ternary'
                )
            elif len(occurrences) != 1:
                result["problems"].append(
                    f"{label}: parental_table must appear only in the "
                    f"modern-mode branch (found {len(occurrences)} lines)"
                )
            table_class = "class=\"FormTable_table' + parentalClass + '\""
            if table_class not in parental:
                result["problems"].append(
                    f"{label}: generated table must append "
                    'parentalClass to class="FormTable_table" so the legacy '
                    "markup stays unchanged"
                )
            if 'id="mainTable_table"' not in parental:
                result["problems"].append(
                    f"{label}: generated table lost id=mainTable_table"
                )
            for name, pattern in handlers.items():
                if not re.search(pattern, parental):
                    result["problems"].append(
                        f"{label}: generated handler {name} is missing"
                    )

        # IPv6 status/settings. Main_IPV6Status_Content.asp writes its
        # "No IPv6 clients." span with an inline #FFCC00, so the modern rule
        # must be scoped and carry !important. Advanced_IPv6_Content.asp and
        # Advanced_IPv61_Content.asp get inline grey input backgrounds from
        # inputCtrl(); the modern rule must cover every settings table and
        # override them the same way.
        ipv6_no_clients = None
        ipv6_inputs = None
        for path, _raw, _code, rules in result["parsed"]:
            if path != pages_path:
                continue
            for rule in rules:
                selector = re.sub(r"\s+", " ", rule["selector"]).strip()
                body = re.sub(r"\s+", " ", rule["body"]).strip()
                if (
                    selector.startswith(SCOPE)
                    and "#ipv6clientsblock span[style*=" in selector
                ):
                    ipv6_no_clients = (selector, body)
                if (
                    selector.startswith(SCOPE)
                    and "input[type=\"text\"]" in selector
                    and "select" in selector
                    and all(
                        f"#{container}" in selector
                        for container in IPV6_SETTINGS_CONTAINERS
                    )
                ):
                    ipv6_inputs = (selector, body)

        if ipv6_no_clients is None:
            result["problems"].append(
                "IPv6 no-clients colour rule is missing (scoped "
                '#ipv6clientsblock span[style*="color:#FFCC00"])'
            )
        else:
            selector, body = ipv6_no_clients
            if not re.search(
                r"color\s*:\s*var\(--wm-text-muted(?:\s*,\s*#b3b3b3)?\)\s*!important",
                body,
            ):
                result["problems"].append(
                    "IPv6 no-clients rule must set color: "
                    "var(--wm-text-muted[, #b3b3b3]) !important to beat the "
                    f"inline style: {selector}"
                )

        if ipv6_inputs is None:
            result["problems"].append(
                "IPv6 settings input surface rule is missing (scoped "
                f"{'/'.join('#' + name for name in IPV6_SETTINGS_CONTAINERS)} "
                'input[type="text"], select)'
            )
        else:
            selector, body = ipv6_inputs
            if not re.search(
                r"background-color\s*:\s*var\(--wm-surface-alt[^)]*\)\s*!important",
                body,
            ):
                result["problems"].append(
                    "IPv6 settings input rule must override the inputCtrl() "
                    f"inline grey with var(--wm-surface-alt) !important: {selector}"
                )

    switch_path = WWW / "switcherplugin/jquery.iphone-switch.js"
    if switch_path.is_file():
        switch = read_text(switch_path)
        if 'window.webuiTheme && window.webuiTheme.mode === "modern"' not in switch:
            result["problems"].append(
                "jquery.iphone-switch.js is missing the modern-mode branch"
            )
        if ".modern_switch" not in switch:
            result["problems"].append(
                "jquery.iphone-switch.js does not render .modern_switch"
            )

    return result


def wm_token_map(parsed_css, path, scope=SCOPE, prefix="--wm-"):
    """Return one custom-property family in a file's exact top-level scope."""
    tokens = {}
    pattern = re.compile(re.escape(prefix) + r"[-\w]+\s*:\s*([^;]+)")
    for css_path, _raw, _code, rules in parsed_css:
        if css_path != path:
            continue
        for rule in rules:
            selector = re.sub(r"\s+", " ", rule["selector"]).strip()
            if selector != scope:
                continue
            for match in re.finditer(pattern, rule["body"]):
                name_match = re.match(r"(--[-\w]+)", match.group(0))
                if not name_match:
                    continue
                value = re.sub(r"\s+", " ", match.group(1)).strip()
                tokens[name_match.group(1)] = value
    return tokens


def state_login_matrix():
    """Derive the login-relevant gate names from state.js, not a third list.

    The theme block holds the !isSupport(...) keys, parent.webWrapper and the
    !isGundam/!isKimetsu/!isEva flags.  The CoBrand values and the GD
    territory test live in those flag declarations just above the block, so
    resolve them from state.js instead of duplicating the matrix here.

    Known future-drift edge: a new key routed through a helper flag declared
    outside the WEBUI_THEME_START block, or another in_territory_code() added
    to isGundam, is not auto-detected here.  check_theme_resolution.mjs
    exercises the current gate semantics; extend this parser if the state.js
    helper structure changes.
    """
    if not STATE.is_file():
        return None, [f"missing {rel(STATE)}"]
    text = read_text(STATE)
    start = text.find("/* WEBUI_THEME_START */")
    end = text.find("/* WEBUI_THEME_END */")
    if start < 0 or end <= start:
        return None, [f"{rel(STATE)} has no WEBUI_THEME_START/END block"]
    block = text[start:end]

    problems = []
    keys = set(re.findall(r'isSupport\(\s*"([^"]+)"\s*\)', block))
    if not keys:
        problems.append(f"{rel(STATE)} theme block has no isSupport() keys")

    flags = set(re.findall(r"!(is[A-Za-z0-9_]+)", block)) - {"isSupport"}
    co_brand = set()
    territory = None
    for flag in sorted(flags):
        declaration = re.search(
            rf"\bvar\s+{re.escape(flag)}\s*=\s*([^;]+);", text
        )
        if declaration is None:
            problems.append(
                f"{rel(STATE)} theme block references unknown flag {flag!r}"
            )
            continue
        expression = declaration.group(1)
        co_brand.update(
            re.findall(r"CoBrand_flag\s*==\s*['\"]?(\d+)", expression)
        )
        if re.search(r'in_territory_code\(\s*"GD"\s*\)', expression):
            territory = "GD"

    matrix = {
        "is_support": keys,
        "co_brand": co_brand,
        "territory": territory,
        "web_wrapper": "parent.webWrapper" in block,
    }
    return matrix, problems


def login_gate_matrix(gate):
    """Return the gating names the Main_Login.asp gate actually checks."""
    return {
        "is_support": set(re.findall(r'isSupport\(\s*"([^"]+)"\s*\)', gate)),
        "co_brand": set(
            re.findall(
                r'String\(\s*<%\s*nvram_match\(\s*"CoBrand"\s*,\s*"(\d+)"'
                r'\s*,\s*"1"\s*\)\s*;?\s*%>\s*\)\s*===\s*"1"',
                gate,
            )
        ),
        "territory": (
            "GD"
            if re.search(r"search\(\s*['\"]GD['\"]\s*\)\s*!=\s*-1", gate)
            else None
        ),
        "web_wrapper": "parent.webWrapper" in gate,
    }


def check_login_gate():
    """Main_Login.asp pre-auth gate, its matrix and its stylesheet links."""
    problems = []
    if not LOGIN_ASP.is_file():
        problems.append(f"missing {rel(LOGIN_ASP)}")
        return problems, ""

    login = read_text(LOGIN_ASP)
    for path in (
        LOGIN_CSS_PATH,
        LOGIN_LIGHT_CSS_PATH,
        LOGIN_WRT6_CSS_PATH,
        LOGIN_WRT6_DARK_CSS_PATH,
    ):
        if path not in login:
            problems.append(f"{rel(LOGIN_ASP)} does not reference {path}")
        resolved = WWW / path.lstrip("/")
        if not resolved.is_file():
            problems.append(f"missing {rel(resolved)}")
    for path, label in (
        (LOGIN_CSS_PATH, "dark"),
        (LOGIN_LIGHT_CSS_PATH, "light"),
        (LOGIN_WRT6_CSS_PATH, "Asuswrt 6"),
        (LOGIN_WRT6_DARK_CSS_PATH, "Asuswrt 6 Black"),
    ):
        if not re.search(
            r"document\.write\(\s*'<link[^']*" + re.escape(path), login
        ):
            problems.append(
                f"{rel(LOGIN_ASP)} must inject the {label} login stylesheet "
                f"{path} with document.write()"
            )

    start_marker = "/* WEBUI_THEME_LOGIN_START"
    end_marker = "/* WEBUI_THEME_LOGIN_END */"
    start = login.find(start_marker)
    end = login.find(end_marker)
    head = login.find("</head>")
    is_support = login.find("function isSupport(")
    if start < 0:
        problems.append(f"missing {start_marker} in {rel(LOGIN_ASP)}")
    if end < 0:
        problems.append(f"missing {end_marker} in {rel(LOGIN_ASP)}")
    if is_support < 0:
        problems.append(f"{rel(LOGIN_ASP)} has no function isSupport() declaration")
    if start >= 0 and end > start:
        if not (is_support < start < end < head):
            problems.append(
                "login gate must be declared after function isSupport() and "
                "before </head>"
            )
        gate = login[start:end]
        if 'nvram_get("webui_theme_mode")' in login:
            problems.append(
                f'{rel(LOGIN_ASP)} embeds the raw nvram theme value; use '
                'nvram_match("webui_theme_mode", "wrt6"/"wrt6-dark"/'
                '"modern"/"modern-light", "1")'
            )
        for mode in ("modern", "modern-light", "wrt6", "wrt6-dark"):
            if not re.search(
                r'String\(\s*<%\s*nvram_match\(\s*"webui_theme_mode"\s*,\s*'
                r'"' + re.escape(mode) + r'"\s*,\s*"1"\s*\)\s*;?\s*%>\s*\)'
                r'\s*===\s*"1"',
                gate,
            ):
                problems.append(
                    'login gate must read String(<% nvram_match("webui_theme_mode", '
                    f'"{mode}", "1"); %>) === "1"'
                )
        if not re.search(
            r'"<%\s*nvram_get\(\s*"territory_code"\s*\)\s*;\s*%>"'
            r'\.search\(\s*"GD"\s*\)\s*!=\s*-1',
            gate,
        ):
            problems.append(
                "login gate must embed territory_code as the exact double-quoted "
                '"<% nvram_get("territory_code"); %>".search("GD") != -1 literal'
            )
        state_matrix, state_problems = state_login_matrix()
        problems.extend(state_problems)
        if state_matrix is not None:
            gate_matrix = login_gate_matrix(gate)
            for field, label in (
                ("is_support", "isSupport() keys"),
                ("co_brand", "CoBrand values"),
                ("territory", "GD territory test"),
                ("web_wrapper", "parent.webWrapper probe"),
            ):
                if gate_matrix[field] != state_matrix[field]:
                    problems.append(
                        f"login gate {label} do not match state.js: "
                        f"gate={gate_matrix[field]!r}, "
                        f"state.js={state_matrix[field]!r}"
                    )
        branch = re.search(
            r"if\s*\(\s*\(\s*requestedDark\s*\|\|\s*requestedLight\s*\)"
            r"\s*&&\s*supported\s*\)\s*\{(?P<modern>.*?)\}\s*else\s*"
            r"\{(?P<legacy>.*?)\}",
            gate,
            re.S,
        )
        if branch is None:
            problems.append(
                "login gate must branch on "
                "if((requestedDark || requestedLight) && supported){...}else{...}"
            )
        else:
            modern_branch = branch.group("modern")
            legacy_branch = branch.group("legacy")
            if (
                "document.write" not in modern_branch
                or LOGIN_CSS_PATH not in modern_branch
            ):
                problems.append(
                    "dark login stylesheet link must be inside "
                    "if((requestedDark || requestedLight) && supported){...}, "
                    "not the legacy branch"
                )
            if not re.search(
                r'var\s+variant\s*=\s*requestedDark\s*\?\s*"dark"\s*:\s*"light"\s*;',
                modern_branch,
            ):
                problems.append(
                    'the modern branch must derive '
                    'var variant = requestedDark ? "dark" : "light"'
                )
            if 'setAttribute("data-webui-theme", "modern")' not in modern_branch:
                problems.append(
                    'the modern branch must set data-webui-theme="modern"'
                )
            if 'setAttribute("data-webui-variant", variant)' not in modern_branch:
                problems.append(
                    "the modern branch must set data-webui-variant from the "
                    "derived variant"
                )
            if 'setAttribute("data-webui-skin", "wrt6")' not in modern_branch:
                problems.append(
                    'the modern branch must set data-webui-skin="wrt6" '
                    "(both Asuswrt 6 modes use the skin)"
                )
            wrt6_block = re.search(
                r'if\s*\(\s*requestedLight\s*\)\s*\{(?P<wrt6>.*?)\}',
                modern_branch,
                re.S,
            )
            if wrt6_block is None:
                problems.append(
                    "login gate must guard the Asuswrt 6 login stylesheet with "
                    "if(requestedLight){...}"
                )
            elif LOGIN_WRT6_CSS_PATH not in wrt6_block.group("wrt6"):
                problems.append(
                    "the Asuswrt 6 login stylesheet must be inside "
                    "if(requestedLight){...}"
                )
            dark_wrt6_block = re.search(
                r'if\s*\(\s*requestedDark\s*\)\s*\{(?P<dark>.*?)\}',
                modern_branch,
                re.S,
            )
            if dark_wrt6_block is None:
                problems.append(
                    "login gate must guard the Asuswrt 6 Black login stylesheet "
                    "with if(requestedDark){...}"
                )
            elif LOGIN_WRT6_DARK_CSS_PATH not in dark_wrt6_block.group("dark"):
                problems.append(
                    "the Asuswrt 6 Black login stylesheet must be inside "
                    "if(requestedDark){...}"
                )
            if (
                'setAttribute("data-webui-theme", "legacy")'
                not in legacy_branch
            ):
                problems.append(
                    'the else branch must set data-webui-theme="legacy"'
                )
            if "data-webui-variant" in legacy_branch:
                problems.append(
                    "the legacy branch must not set data-webui-variant"
                )
            if LOGIN_LIGHT_CSS_PATH in legacy_branch:
                problems.append(
                    "the legacy branch must not load the light login stylesheet"
                )
            dark_pos = modern_branch.find(LOGIN_CSS_PATH)
            light_pos = modern_branch.find(LOGIN_LIGHT_CSS_PATH)
            if dark_pos >= 0 and light_pos >= 0 and dark_pos > light_pos:
                problems.append(
                    "login gate must load the dark login stylesheet before "
                    "the light one"
                )
            light_block = re.search(
                r'if\s*\(\s*variant\s*===\s*"light"\s*\)\s*\{(?P<light>.*?)\}',
                modern_branch,
                re.S,
            )
            if light_block is None:
                problems.append(
                    "login gate must guard the light login stylesheet with "
                    'if(variant === "light"){...}'
                )
            else:
                light_inside = light_block.group("light")
                if LOGIN_LIGHT_CSS_PATH not in light_inside:
                    problems.append(
                        "the light login stylesheet must be inside "
                        'if(variant === "light"){...}'
                    )
                if LOGIN_CSS_PATH in light_inside:
                    problems.append(
                        "the dark login stylesheet must not be inside the "
                        "light branch"
                    )
                outside = (
                    modern_branch[: light_block.start()]
                    + modern_branch[light_block.end() :]
                )
                if LOGIN_LIGHT_CSS_PATH in outside:
                    problems.append(
                        "the light login stylesheet must not load outside the "
                        "light branch"
                    )
            if wrt6_block is not None:
                outside = (
                    modern_branch[: wrt6_block.start()]
                    + modern_branch[wrt6_block.end() :]
                )
                if LOGIN_WRT6_CSS_PATH in outside:
                    problems.append(
                        "the Asuswrt 6 login stylesheet must not load outside "
                        "the requestedLight branch"
                    )
            if dark_wrt6_block is not None:
                outside = (
                    modern_branch[: dark_wrt6_block.start()]
                    + modern_branch[dark_wrt6_block.end() :]
                )
                if LOGIN_WRT6_DARK_CSS_PATH in outside:
                    problems.append(
                        "the Asuswrt 6 Black login stylesheet must not load "
                        "outside the requestedDark branch"
                    )
        if len(re.findall(r"data-webui-skin", gate)) != 1:
            problems.append(
                "login gate must set data-webui-skin exactly once"
            )
        if len(re.findall(r"data-webui-variant", gate)) != 1:
            problems.append(
                "login gate must set data-webui-variant exactly once, in the "
                "modern branch"
            )
        for mode in ("modern", "legacy"):
            if not re.search(
                rf'setAttribute\(\s*"data-webui-theme"\s*,\s*"{mode}"\s*\)',
                gate,
            ):
                problems.append(
                    f'login gate must set data-webui-theme="{mode}" explicitly'
                )
        if not re.search(
            r"try\s*\{[^}]*parent\.webWrapper[^}]*\}\s*catch\s*\([^)]*\)"
            r"\s*\{[^}]*supported\s*=\s*false",
            gate,
            re.S,
        ):
            problems.append(
                "login gate must probe parent.webWrapper in try/catch and "
                "fail closed to legacy on an exception"
            )
        if "?v=" in gate:
            problems.append("login gate adds a ?v= cache-buster to its CSS link")

    detail = (
        "; login gate matrix matches state.js, all four modern values are read, "
        "dark then light then Asuswrt 6 / Asuswrt 6 Black login links load only "
        "in the modern branch, the variant/skin are set in the modern branch only"
    )
    return problems, detail


def check_login_tokens(css_result):
    """The login stylesheets must carry their own tokens, with fallbacks."""
    problems = []
    if not LOGIN_CSS.is_file():
        return [f"missing {rel(LOGIN_CSS)}"], ""

    login_tokens = wm_token_map(css_result["parsed"], LOGIN_CSS)
    base_tokens = wm_token_map(css_result["parsed"], MODERN_DIR / "webui-modern.css")
    if len(login_tokens) < 5:
        problems.append(
            f"{rel(LOGIN_CSS)} must define its --wm-* tokens locally"
        )
    for name, value in login_tokens.items():
        if name not in base_tokens:
            problems.append(
                f"{rel(LOGIN_CSS)} defines {name}, which is not in webui-modern.css"
            )
        elif value != base_tokens[name]:
            problems.append(
                f"{rel(LOGIN_CSS)} {name} is {value!r}; "
                f"webui-modern.css has {base_tokens[name]!r}"
            )

    login_code = ""
    for path, _raw, code, _rules in css_result["parsed"]:
        if path == LOGIN_CSS:
            login_code = code
            break
    if login_code:
        local = set(re.findall(r"(--[-\w]+)\s*:", login_code))
        for arguments, position in iter_var_calls(login_code):
            match = re.match(r"\s*(--[-\w]+)\s*(,|$)", arguments)
            if not match:
                problems.append(
                    f"{rel(LOGIN_CSS)}:{line_of(login_code, position)}: "
                    "malformed var()"
                )
                continue
            name = match.group(1)
            if match.group(2) != "," and name not in local:
                problems.append(
                    f"{rel(LOGIN_CSS)}:{line_of(login_code, position)}: "
                    f"var({name}) is not defined locally and has no fallback "
                    "(the login page does not load color-table.css)"
                )

    light_tokens = {}
    light_code = ""
    light_bytes = 0
    if not LOGIN_LIGHT_CSS.is_file():
        problems.append(f"missing {rel(LOGIN_LIGHT_CSS)}")
    else:
        light_bytes = LOGIN_LIGHT_CSS.stat().st_size
        light_tokens = wm_token_map(
            css_result["parsed"], LOGIN_LIGHT_CSS, LIGHT_SCOPE
        )
        if not light_tokens:
            problems.append(
                f"{rel(LOGIN_LIGHT_CSS)} must define its light --wm-* palette "
                f"in the {LIGHT_SCOPE} scope"
            )
        warning = re.sub(r"\s+", "", light_tokens.get("--wm-warning", ""))
        if warning.upper() != "#7A5B00":
            problems.append(
                f"{rel(LOGIN_LIGHT_CSS)} --wm-warning is "
                f"{light_tokens.get('--wm-warning')!r}; expected #7A5B00"
            )
        for path, _raw, code, rules in css_result["parsed"]:
            if path != LOGIN_LIGHT_CSS:
                continue
            light_code = code
            for rule in rules:
                for selector in split_selector_list(rule["selector"]):
                    if not selector.startswith(LIGHT_SCOPE):
                        problems.append(
                            f"{rel(path)}:{rule['line']}: selector is not "
                            f"light-scoped: {selector!r} (must start with "
                            f"{LIGHT_SCOPE})"
                        )
        if light_code:
            local = set(re.findall(r"(--[-\w]+)\s*:", light_code))
            inherited = set(login_tokens)
            for arguments, position in iter_var_calls(light_code):
                match = re.match(r"\s*(--[-\w]+)\s*(,|$)", arguments)
                if not match:
                    problems.append(
                        f"{rel(LOGIN_LIGHT_CSS)}:"
                        f"{line_of(light_code, position)}: malformed var()"
                    )
                    continue
                name = match.group(1)
                if match.group(2) == ",":
                    continue
                if name not in local and name not in inherited:
                    problems.append(
                        f"{rel(LOGIN_LIGHT_CSS)}:"
                        f"{line_of(light_code, position)}: var({name}) is not "
                        "defined locally, inherited from the dark login file, "
                        "or fallbacked"
                    )
    dark_code = ""
    dark_bytes = 0
    dark_tokens = {}
    dark_path = MODERN_DIR / BLACK_SKIN_LOGIN_FILE
    if not dark_path.is_file():
        problems.append(f"missing {rel(dark_path)}")
    else:
        dark_bytes = dark_path.stat().st_size
        dark_tokens = wm_token_map(
            css_result["parsed"], dark_path, SKIN_DARK_SCOPE, prefix="--wrt6-login-"
        )
        if not dark_tokens:
            problems.append(
                f"{rel(dark_path)} must declare its local --wrt6-login-* tokens "
                f"in the {SKIN_DARK_SCOPE} scope"
            )
        for path, _raw, code, rules in css_result["parsed"]:
            if path != dark_path:
                continue
            dark_code = code
            for rule in rules:
                for selector in split_selector_list(rule["selector"]):
                    if not selector.startswith(SKIN_DARK_SCOPE):
                        problems.append(
                            f"{rel(path)}:{rule['line']}: selector is not "
                            f"black-scoped: {selector!r} (must start with "
                            f"{SKIN_DARK_SCOPE})"
                        )
        if dark_code:
            local = set(re.findall(r"(--[-\w]+)\s*:", dark_code))
            for arguments, position in iter_var_calls(dark_code):
                match = re.match(r"\s*(--[-\w]+)\s*(,|$)", arguments)
                if not match:
                    problems.append(
                        f"{rel(dark_path)}:{line_of(dark_code, position)}: "
                        "malformed var()"
                    )
                    continue
                name = match.group(1)
                if match.group(2) == ",":
                    continue
                if name not in local and name not in login_tokens:
                    problems.append(
                        f"{rel(dark_path)}:{line_of(dark_code, position)}: "
                        f"var({name}) is not defined locally, inherited from "
                        "the dark login file, or fallbacked"
                    )

    detail = (
        f"; login CSS {LOGIN_CSS.stat().st_size} bytes, "
        f"{len(login_tokens)} local --wm-* tokens match the base; "
        f"light login CSS {light_bytes} bytes, "
        f"{len(light_tokens)} light --wm-* tokens with #7A5B00 warning; "
        f"black login CSS {dark_bytes} bytes, "
        f"{len(dark_tokens)} black --wrt6-login-* tokens"
    )
    return problems, detail


def check_light_tokens(css_result):
    """Light files must cover every colour token of their own context.

    Parity is per context: the admin light file covers webui-modern.css and the
    login light file covers webui-modern-login.css plus --wm-warning.  Values
    are deliberately not compared with the dark palette; only names/coverage
    are checked, and unknown names are rejected.
    """
    problems = []
    counts = []
    admin_dark_path = MODERN_DIR / "webui-modern.css"
    login_dark_path = LOGIN_CSS
    # Unknown-name rejection uses the union of both dark contexts: the plan
    # says neither light file rejects a token defined by the other context.
    known_tokens = set(wm_token_map(css_result["parsed"], admin_dark_path))
    known_tokens.update(wm_token_map(css_result["parsed"], login_dark_path))
    contexts = (
        ("admin", admin_dark_path, MODERN_DIR / LIGHT_ADMIN_FILE),
        ("login", login_dark_path, MODERN_DIR / LIGHT_LOGIN_FILE),
    )
    for label, dark_path, light_path in contexts:
        if not dark_path.is_file() or not light_path.is_file():
            missing = dark_path if not dark_path.is_file() else light_path
            problems.append(
                f"cannot check the {label} light token parity: missing {rel(missing)}"
            )
            continue
        dark_tokens = wm_token_map(css_result["parsed"], dark_path)
        light_tokens = wm_token_map(css_result["parsed"], light_path, LIGHT_SCOPE)
        required = {
            name for name in dark_tokens if name not in NON_COLOR_TOKENS
        }
        if label == "login":
            required.add("--wm-warning")
        if not light_tokens:
            problems.append(
                f"{rel(light_path)} must define its light --wm-* palette in "
                f"the {LIGHT_SCOPE} scope"
            )
            continue
        for name in sorted(required - set(light_tokens)):
            problems.append(
                f"{rel(light_path)} is missing the light {name} token "
                f"defined in {dark_path.name}"
            )
        for name in sorted(set(light_tokens) - known_tokens):
            problems.append(
                f"{rel(light_path)} defines unknown token {name} "
                "(not defined in either modern dark context)"
            )
        counts.append(f"{label} {len(light_tokens)}/{len(required)}")

    detail = ""
    if counts:
        detail = "; " + ", ".join(counts) + " light tokens covered"
    return problems, detail


def parse_css_color(value):
    """Return an (r, g, b) tuple for #RGB, #RRGGBB or rgb()/rgba() values."""
    text = re.sub(r"\s+", " ", (value or "").strip())
    match = re.fullmatch(r"#([0-9a-fA-F]{3})", text)
    if match:
        return tuple(int(ch * 2, 16) for ch in match.group(1))
    match = re.fullmatch(r"#([0-9a-fA-F]{6})", text)
    if match:
        raw = match.group(1)
        return tuple(int(raw[index:index + 2], 16) for index in (0, 2, 4))
    match = re.fullmatch(
        r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)"
        r"(?:\s*,\s*[0-9.]+)?\s*\)",
        text,
    )
    if match:
        return tuple(int(match.group(index)) for index in (1, 2, 3))
    raise ValueError(f"unsupported CSS colour {value!r}")


def relative_luminance(rgb):
    channels = []
    for value in rgb:
        channel = value / 255.0
        channels.append(
            channel / 12.92 if channel <= 0.03928
            else ((channel + 0.055) / 1.055) ** 2.4
        )
    return (
        0.2126 * channels[0]
        + 0.7152 * channels[1]
        + 0.0722 * channels[2]
    )


def contrast_ratio(first, second):
    light = max(relative_luminance(first), relative_luminance(second))
    dark = min(relative_luminance(first), relative_luminance(second))
    return (light + 0.05) / (dark + 0.05)


def _palette_contrast(tokens, pairs, label, problems, ratios):
    for foreground, background, minimum in pairs:
        try:
            fg = parse_css_color(tokens[foreground])
            bg = parse_css_color(tokens[background])
        except ValueError as error:
            problems.append(str(error))
            continue
        ratio = contrast_ratio(fg, bg)
        ratios.append(f"{label} {foreground}/{background} {ratio:.2f}:1")
        if ratio < minimum:
            problems.append(
                f"{label} {foreground} on {background} is {ratio:.2f}:1; "
                f"must be >= {minimum}:1"
            )


def _literal_contrast(pairs, label, problems, ratios):
    for foreground, background, minimum in pairs:
        ratio = contrast_ratio(parse_css_color(foreground), parse_css_color(background))
        ratios.append(f"{label} {foreground}/{background} {ratio:.2f}:1")
        if ratio < minimum:
            problems.append(
                f"{label} {foreground} on {background} is {ratio:.2f}:1; "
                f"must be >= {minimum}:1"
            )


def check_skin(css_result):
    """Asuswrt 6 light/black palettes, scopes and WCAG alignment."""
    problems = []
    admin_path = MODERN_DIR / SKIN_ADMIN_FILE
    login_path = MODERN_DIR / SKIN_LOGIN_FILE
    dark_admin_path = MODERN_DIR / BLACK_SKIN_ADMIN_FILE
    dark_login_path = MODERN_DIR / BLACK_SKIN_LOGIN_FILE
    for path in (admin_path, login_path, dark_admin_path, dark_login_path):
        if not path.is_file():
            problems.append(f"missing {rel(path)}")
    if problems:
        return problems, ""

    light_tokens = wm_token_map(css_result["parsed"], admin_path, SKIN_SCOPE)
    dark_tokens = wm_token_map(css_result["parsed"], dark_admin_path, SKIN_DARK_SCOPE)
    light_custom = wm_token_map(
        css_result["parsed"], admin_path, SKIN_SCOPE, prefix="--wrt6-"
    )
    dark_custom = wm_token_map(
        css_result["parsed"], dark_admin_path, SKIN_DARK_SCOPE, prefix="--wrt6-"
    )
    if not light_tokens:
        problems.append(
            f"{rel(admin_path)} must declare the Asuswrt 6 palette in the "
            f"{SKIN_SCOPE} scope"
        )
    if not dark_tokens:
        problems.append(
            f"{rel(dark_admin_path)} must declare the Asuswrt 6 Black palette "
            f"in the {SKIN_DARK_SCOPE} scope"
        )

    for name, expected in SKIN_WM_TOKENS.items():
        actual = re.sub(r"\s+", " ", light_tokens.get(name, "")).strip()
        if actual != expected:
            problems.append(
                f"{rel(admin_path)} {name} is {actual!r}; expected {expected!r}"
            )
    for name in sorted(set(light_tokens) - set(SKIN_WM_TOKENS)):
        problems.append(
            f"{rel(admin_path)} defines unexpected --wm-* token {name}; "
            "keep the skin palette aligned with SKIN_WM_TOKENS"
        )
    for name, expected in SKIN_DARK_WM_TOKENS.items():
        actual = re.sub(r"\s+", " ", dark_tokens.get(name, "")).strip()
        if actual != expected:
            problems.append(
                f"{rel(dark_admin_path)} {name} is {actual!r}; expected {expected!r}"
            )
    for name in sorted(set(dark_tokens) - set(SKIN_DARK_WM_TOKENS)):
        problems.append(
            f"{rel(dark_admin_path)} defines unexpected --wm-* token {name}; "
            "keep the black palette aligned with SKIN_DARK_WM_TOKENS"
        )

    for label, tokens, expected in (
        ("light", light_custom, SKIN_CUSTOM_TOKENS),
        ("black", dark_custom, SKIN_DARK_CUSTOM_TOKENS),
    ):
        for name, value in expected.items():
            actual = re.sub(r"\s+", " ", tokens.get(name, "")).strip()
            if actual != value:
                problems.append(
                    f"{label} {name} is {actual!r}; expected {value!r}"
                )

    ratios = []
    _palette_contrast(
        light_tokens, SKIN_CONTRAST_PAIRS, "light", problems, ratios
    )
    _literal_contrast(
        SKIN_LITERAL_CONTRAST, "light", problems, ratios
    )
    _palette_contrast(
        dark_tokens, SKIN_DARK_CONTRAST_PAIRS, "black", problems, ratios
    )
    _literal_contrast(
        SKIN_DARK_LITERAL_CONTRAST, "black", problems, ratios
    )

    light_login_text = read_text(login_path)
    dark_login_text = read_text(dark_login_path)
    for text, path, needles in (
        (
            light_login_text,
            login_path,
            (
                ("#006CE1", "Asuswrt 6 primary blue"),
                ("#101828", "strong login text"),
                ("border-radius: 20px", "login card radius"),
            ),
        ),
        (
            dark_login_text,
            dark_login_path,
            (
                ("#006CE1", "Asuswrt 6 Black primary blue"),
                ("border-radius: 20px", "login card radius"),
            ),
        ),
    ):
        for needle, label in needles:
            if needle not in text:
                problems.append(f"{rel(path)} is missing {label} ({needle})")

    state_text = read_text(STATE)
    login_text = read_text(LOGIN_ASP)
    for needle, label in (
        ("webui-modern-wrt6.css", "Asuswrt 6 admin skin"),
        ("webui-modern-wrt6-dark.css", "Asuswrt 6 Black admin skin"),
    ):
        if needle not in state_text:
            problems.append(f"{rel(STATE)} does not load the {label}")
    for needle, label in (
        ("webui-modern-login-wrt6.css", "Asuswrt 6 login skin"),
        ("webui-modern-login-wrt6-dark.css", "Asuswrt 6 Black login skin"),
    ):
        if needle not in login_text:
            problems.append(f"{rel(LOGIN_ASP)} does not load the {label}")

    detail = (
        f"{len(light_tokens)} light + {len(dark_tokens)} black --wm-* tokens; "
        + ", ".join(ratios)
        + "; both skin layers are loaded after the shared modern layer"
    )
    return problems, detail


def css_detail(result):
    return (
        f"{result['files']} files, {result['size']} bytes "
        f"({result['size'] / 1024:.1f} KiB), "
        f"dark {result['dark_size']} B "
        f"({CORE_TARGET - result['dark_size']} B target headroom, "
        f"< {CORE_TARGET / 1024:.0f} KiB), "
        f"light {result['light_size']} B = admin {result['light_admin']} B "
        f"(<= {LIGHT_ADMIN_BUDGET}) + login {result['light_login']} B "
        f"(<= {LIGHT_LOGIN_BUDGET}) (<= {LIGHT_BUDGET}), "
        f"skin {result['skin_size']} B = admin {result['skin_admin']} B "
        f"(<= {SKIN_ADMIN_BUDGET}) + login {result['skin_login']} B "
        f"(<= {SKIN_LOGIN_BUDGET}) (<= {SKIN_BUDGET}), "
        f"black skin {result['black_skin_size']} B = admin "
        f"{result['black_skin_admin']} B (<= {BLACK_SKIN_ADMIN_BUDGET}) + login "
        f"{result['black_skin_login']} B (<= {BLACK_SKIN_LOGIN_BUDGET}) "
        f"(<= {BLACK_SKIN_BUDGET}), "
        f"{SIZE_BUDGET - result['size']} B hard-cap headroom "
        f"(< {SIZE_BUDGET / 1024:.0f} KiB), "
        f"{result['selectors']} selectors scoped, "
        f"{result['urls']} url() targets, {result['important']} !important "
        f"({result['unjustified']} without adjacent comment)"
    )


# ---------------------------------------------------------------------------
# Tokens / fonts
# ---------------------------------------------------------------------------


def check_tokens(parsed_css, extra_problems=None, extra_detail=""):
    if not parsed_css:
        if extra_problems:
            report("tokens", extra_problems, "no webui-modern CSS yet")
        else:
            print("SKIP tokens: no webui-modern CSS yet")
        return

    problems = list(extra_problems or [])
    defined = set()
    for path in TOKEN_FILES:
        if path.is_file():
            defined.update(re.findall(r"(--[-\w]+)\s*:", read_text(path)))

    for _path, _raw, code, _rules in parsed_css:
        defined.update(re.findall(r"(--[-\w]+)\s*:", code))

    used = 0
    with_fallback = 0
    for path, _raw, code, _rules in parsed_css:
        for arguments, position in iter_var_calls(code):
            used += 1
            match = re.match(r"\s*(--[-\w]+)\s*(,|$)", arguments)
            if not match:
                problems.append(f"{rel(path)}:{line_of(code, position)}: malformed var()")
                continue
            name = match.group(1)
            if match.group(2) == ",":
                with_fallback += 1
            elif name not in defined:
                problems.append(
                    f"{rel(path)}:{line_of(code, position)}: var({name}) is not defined "
                    "in the modern CSS or the token files and has no fallback"
                )

    report(
        "tokens",
        problems,
        f"{used} var() uses ({with_fallback} with fallback), all others defined"
        + extra_detail,
    )


# ---------------------------------------------------------------------------
# state.js
# ---------------------------------------------------------------------------

REGEX_PRECEDING_KEYWORDS = {
    "return",
    "typeof",
    "case",
    "in",
    "of",
    "new",
    "delete",
    "void",
    "instanceof",
    "do",
    "else",
    "yield",
    "await",
}


def _skip_js_string(text, start, quote, limit):
    i = start + 1
    while i < limit:
        char = text[i]
        if char == "\\":
            i += 2
            continue
        if char == quote:
            return i + 1
        if char == "\n":
            return i
        i += 1
    return limit


def _skip_js_template(text, start, limit):
    i = start + 1
    while i < limit:
        char = text[i]
        if char == "\\":
            i += 2
            continue
        if char == "`":
            return i + 1
        i += 1
    return limit


def _skip_js_regex(text, start, limit):
    i = start + 1
    in_class = False
    while i < limit:
        char = text[i]
        if char == "\\":
            i += 2
            continue
        if char == "[":
            in_class = True
        elif char == "]":
            in_class = False
        elif char == "/" and not in_class:
            i += 1
            while i < limit and (text[i].isalpha() or text[i].isdigit()):
                i += 1
            return i
        elif char == "\n":
            return start + 1
        i += 1
    return start + 1


def js_brace_depth_at(text, offset):
    """Return the JS brace depth at offset.

    This is a small scanner for state.js, not a full JavaScript parser.  It
    skips strings, template literals, line/block comments and regex literals.
    Regex detection uses the usual previous-token heuristic; it is correct for
    state.js, but exotic nesting (for example a template literal inside
    another template's ${} expression) is not modelled.
    """
    depth = 0
    i = 0
    limit = min(len(text), offset)
    previous_type = "start"
    previous_char = ""
    previous_word = ""

    while i < limit:
        char = text[i]
        if char.isspace():
            i += 1
            continue
        if text.startswith("//", i):
            newline = text.find("\n", i)
            i = limit if newline < 0 else min(newline + 1, limit)
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = limit if end < 0 else min(end + 2, limit)
            continue
        if char in "\"'":
            i = _skip_js_string(text, i, char, limit)
            previous_type = "value"
            continue
        if char == "`":
            i = _skip_js_template(text, i, limit)
            previous_type = "value"
            continue
        if char == "/":
            regex_allowed = (
                previous_type == "start"
                or (
                    previous_type == "punct"
                    and previous_char in "(,=:[!&|?{};+-*%<>~^"
                )
                or (
                    previous_type == "keyword"
                    and previous_word in REGEX_PRECEDING_KEYWORDS
                )
            )
            if regex_allowed:
                i = _skip_js_regex(text, i, limit)
                previous_type = "value"
                continue
            previous_type = "punct"
            previous_char = "/"
            i += 1
            continue
        if char == "{":
            depth += 1
            previous_type = "punct"
            previous_char = char
            i += 1
            continue
        if char == "}":
            depth -= 1
            previous_type = "punct"
            previous_char = char
            i += 1
            continue
        if char.isalpha() or char in "_$":
            end = i + 1
            while end < limit and (text[end].isalnum() or text[end] in "_$"):
                end += 1
            word = text[i:end]
            if word in REGEX_PRECEDING_KEYWORDS:
                previous_type = "keyword"
                previous_word = word
            else:
                previous_type = "value"
            i = end
            continue
        if char.isdigit():
            end = i + 1
            while end < limit and (text[end].isalnum() or text[end] in "._"):
                end += 1
            previous_type = "value"
            i = end
            continue
        previous_type = "punct"
        previous_char = char
        i += 1

    return depth


def check_state():
    if not STATE.is_file():
        report("state", [f"missing {rel(STATE)}"], "")
        return

    text = read_text(STATE)
    problems = []
    start_marker = "/* WEBUI_THEME_START */"
    end_marker = "/* WEBUI_THEME_END */"
    start = text.find(start_marker)
    end = text.find(end_marker)
    paths = []
    start_line = 0

    if start < 0:
        problems.append(f"missing {start_marker} marker")
    if end < 0:
        problems.append(f"missing {end_marker} marker")
    if start >= 0 and end >= 0 and end < start:
        problems.append(f"{end_marker} appears before {start_marker}")

    # The prelude must not embed the raw nvram value: for normal page requests
    # ej_nvram_get() (httpd/web.c) writes a bare backslash, so a stored value
    # ending in '\' escapes the closing quote and every page loading state.js
    # fails with a syntax error.  nvram_match() emits a fixed "1" on a match
    # and "" otherwise, so no user data reaches the JS source.
    if 'nvram_get("webui_theme_mode")' in text:
        problems.append(
            'state.js embeds the raw nvram value: nvram_get("webui_theme_mode") '
            "can end in a backslash and break the JS string (use nvram_match())"
        )
    # nvram_match() expands to 1 or "", so the tag must be normalised with
    # String() before the comparison; the bare tag inside a JS string literal
    # would expand to """" and be a syntax error.
    for prelude, option in (
        ("_webuiThemeRequestedModern", "modern"),
        ("_webuiThemeRequestedLight", "modern-light"),
        ("_webuiThemeRequestedWrt6", "wrt6"),
        ("_webuiThemeRequestedWrt6Dark", "wrt6-dark"),
    ):
        prelude_pos = text.find(prelude)
        if prelude_pos < 0:
            problems.append(f"missing prelude variable {prelude}")
            continue
        if start >= 0 and prelude_pos > start:
            problems.append(f"{prelude} must be declared before {start_marker}")
        if not re.search(
            rf'nvram_match\(\s*"webui_theme_mode"\s*,\s*"{re.escape(option)}"\s*,\s*"1"\s*\)',
            text,
        ):
            problems.append(
                f'missing nvram_match("webui_theme_mode", "{option}", "1") prelude read'
            )
        if not re.search(rf"{prelude}\s*=\s*String\(\s*<%", text):
            problems.append(
                f"{prelude} must wrap nvram_match() in String(): the tag expands to "
                '1 or "" and a quoted tag would produce """" (syntax error)'
            )
        prelude_end = text.find("\n", prelude_pos)
        prelude_stmt = text[prelude_pos:prelude_end] if prelude_end > 0 else ""
        if not re.search(r'===\s*"1"', prelude_stmt):
            problems.append(f'{prelude} must compare the String() result with === "1"')

    if start >= 0:
        start_line = line_of(text, start)
        for anchor in ("var isKimetsu", "var isEva"):
            anchor_pos = text.find(anchor)
            if anchor_pos < 0:
                problems.append(f"missing placement anchor {anchor!r} in state.js")
            elif start <= anchor_pos:
                problems.append(
                    f"{start_marker} must come after {anchor!r} "
                    "(insert the block after the CoBrand flags)"
                )
        depth = js_brace_depth_at(text, start)
        if depth != 0:
            problems.append(
                f"{start_marker} is at brace depth {depth}; it must be at top level "
                "(not inside if(isGundam){...} or a function)"
            )

    if start >= 0 and end > start:
        block = text[start:end]
        if "parent.webWrapper" not in block:
            problems.append(
                "theme block lost its parent.webWrapper probe"
            )
        elif not re.search(
            r"try\s*\{[\s\S]*?parent\.webWrapper[\s\S]*?\}\s*catch\s*\([^)]*\)\s*\{",
            block,
        ):
            problems.append(
                "theme block parent.webWrapper probe must be inside try/catch "
                "(a throwing getter must fail closed to legacy)"
            )
        paths = sorted(set(re.findall(r"/css/webui-modern/[A-Za-z0-9_.-]+\.css", block)))
        if not paths:
            problems.append("theme block injects no /css/webui-modern/*.css path")
        for path in paths:
            if not (WWW / path.lstrip("/")).is_file():
                problems.append(f"injected style path does not exist: {path}")
        if "?v=" in block:
            problems.append("theme block adds a ?v= cache-buster to CSS links (not allowed)")
        if 'setAttribute("data-webui-variant"' not in block:
            problems.append(
                'theme block must set data-webui-variant ("dark"/"light") for '
                "the modern modes"
            )
        if 'setAttribute("data-webui-skin"' not in block:
            problems.append(
                'theme block must set data-webui-skin="wrt6" for the Asuswrt 6 '
                "skin"
            )
        light_pos = block.find("/css/webui-modern/webui-modern-light.css")
        skin_pos = block.find("/css/webui-modern/webui-modern-wrt6.css")
        dark_skin_pos = block.find("/css/webui-modern/webui-modern-wrt6-dark.css")
        if light_pos < 0 or skin_pos < 0:
            problems.append(
                "theme block must inject the light and Asuswrt 6 skin layers"
            )
        elif light_pos > skin_pos:
            problems.append(
                "Asuswrt 6 skin must be injected after webui-modern-light.css"
            )
        if dark_skin_pos < 0:
            problems.append(
                "theme block must inject the Asuswrt 6 Black skin layer"
            )
        elif dark_skin_pos < skin_pos:
            problems.append(
                "Asuswrt 6 Black skin must be injected after webui-modern-wrt6.css"
            )
        if 'skin && variant === "dark"' not in block:
            problems.append(
                "Asuswrt 6 Black skin must be guarded by skin && variant == dark"
            )
        if "requestedMode:" not in block:
            problems.append(
                "theme block must expose requestedMode for diagnostics"
            )
        if "skin:" not in block:
            problems.append(
                "theme block must expose skin for diagnostics"
            )

    # Menu/tab targets must live in data-url, not title: title is the browser
    # tooltip and used to expose internal ASP filenames.
    if not re.search(r'obj\.getAttribute\("data-url"\)', text):
        problems.append('goToPage must read obj.getAttribute("data-url")')
    if len(re.findall(r'data-url="', text)) < 2:
        problems.append("menu and tab markup must emit data-url targets")
    if re.search(r'this\);" title="', text):
        problems.append("menu/tab markup must not put the target URL in title")

    detail = ""
    if start >= 0 and end > start:
        detail = (
            f"markers at lines {start_line}-{line_of(text, end)}, "
            f"{len(paths)} modern CSS paths exist, "
            f'nvram_match("webui_theme_mode", "wrt6"/"wrt6-dark"/"modern"/"modern-light", "1") '
            "preludes (retired aliases resolved), data-webui-variant + "
            "data-webui-skin + requestedMode, light/WRT6/black layer order, "
            "theme block webWrapper guarded, no ?v="
        )
    report("state", problems, detail)


# ---------------------------------------------------------------------------
# defaults.c / Advanced_System_Content.asp
# ---------------------------------------------------------------------------


def theme_option_values():
    """Return the webui_theme_mode option values declared in the System select."""
    if not ASP.is_file():
        return []
    text = read_text(ASP)
    values = []
    for value in re.findall(
        r"nvram_match\(\s*[\"']webui_theme_mode[\"']\s*,\s*[\"']([^\"']+)[\"']\s*,"
        r"\s*[\"']selected[\"']",
        text,
    ):
        if value not in values:
            values.append(value)
    return values


def check_nvram():
    if not DEFAULTS.is_file():
        report("nvram", [f"missing {rel(DEFAULTS)}"], "")
        return

    text = read_text(DEFAULTS)
    match = re.search(r'^\s*\{\s*"webui_theme_mode"\s*,', text, re.M)
    if not match:
        report("nvram", ['no router_defaults[] entry starting with "webui_theme_mode"'], "")
        return

    line_end = text.find("\n", match.start())
    line = text[match.start() :] if line_end < 0 else text[match.start() : line_end]
    problems = []
    default = re.search(r'"webui_theme_mode"\s*,\s*"([^"]+)"', line)
    if not default:
        problems.append('cannot parse the webui_theme_mode initializer value')
    elif default.group(1) != "legacy":
        problems.append(
            f'webui_theme_mode default is "{default.group(1)}", expected "legacy"'
        )
    length = re.search(r"CKN_STR(\d+)", line)
    if not length:
        problems.append("webui_theme_mode has no CKN_STR<N> length class")
    else:
        size = int(length.group(1))
        if size < 16:
            problems.append(
                f'webui_theme_mode uses CKN_STR{size}; need CKN_STR16 or larger '
                'so a stored "modern-light" alias (12 bytes) still fits'
            )

    # Write-path capacity check: the longest value the write gate can see (a
    # selectable option or a retired alias already in nvram) must fit the
    # CKN_STR<N> length class that validate_apply() enforces.
    options = theme_option_values()
    longest = max(options + list(RETIRED_THEME_VALUES), key=len) if options else ""
    if not options:
        problems.append(f"cannot read webui_theme_mode options from {rel(ASP)}")
    else:
        if set(options) != set(THEME_OPTIONS):
            problems.append(
                f"{rel(ASP)} offers {options}, expected {list(THEME_OPTIONS)}"
            )
    if length and longest and len(longest) > int(length.group(1)):
        problems.append(
            f'longest theme value "{longest}" is {len(longest)} bytes and does not '
            f"fit {length.group(0)}"
        )

    if length:
        detail = (
            f"webui_theme_mode defaults to legacy, {length.group(0)}, "
            f'longest value "{longest}" ({len(longest)} bytes) fits'
        )
    else:
        detail = "webui_theme_mode defaults to legacy, no length class"
    report("nvram", problems, detail)


def extract_js_function(text, name):
    """Return the body of `function name(...) { ... }`, or None."""
    match = re.search(r"\bfunction\s+" + re.escape(name) + r"\s*\(", text)
    if not match:
        return None
    brace = text.find("{", match.end())
    if brace < 0:
        return None

    depth = 0
    i = brace
    n = len(text)
    while i < n:
        char = text[i]
        if text.startswith("//", i):
            newline = text.find("\n", i)
            i = n if newline < 0 else newline + 1
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        if char in "\"'`":
            quote = char
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[brace + 1 : i]
        i += 1
    return None


def check_asp():
    if not ASP.is_file():
        report("asp", [f"missing {rel(ASP)}"], "")
        return

    text = read_text(ASP)
    problems = []

    row = re.search(r"<tr\b[^>]*\bid\s*=\s*[\"']webui_theme_mode_tr[\"'][^>]*>", text, re.I)
    if not row:
        problems.append('missing <tr id="webui_theme_mode_tr">')
    elif not re.search(r"display\s*:\s*none", row.group(0), re.I):
        problems.append(
            'row webui_theme_mode_tr is not hidden by default (expected style="display:none")'
        )

    if not re.search(r"\bname\s*=\s*[\"']webui_theme_mode[\"']", text):
        problems.append('missing select name="webui_theme_mode"')

    options = set(
        re.findall(
            r"nvram_match\(\s*[\"']webui_theme_mode[\"']\s*,\s*[\"']([^\"']+)[\"']\s*,"
            r"\s*[\"']selected[\"']",
            text,
        )
    )
    for value in THEME_OPTIONS:
        if value not in options:
            problems.append(
                f'option {value!r} is not selected via '
                f'nvram_match("webui_theme_mode", "{value}")'
            )
    for value in RETIRED_THEME_VALUES:
        if value in options:
            problems.append(
                f"retired theme value {value!r} is still offered in the select"
            )

    init_theme = extract_js_function(text, "init_webui_theme_mode")
    if init_theme is None:
        problems.append("missing function init_webui_theme_mode()")
    elif "webuiTheme.supported" not in init_theme:
        problems.append("init_webui_theme_mode() does not consume webuiTheme.supported")

    initial = extract_js_function(text, "initial")
    if initial is None:
        problems.append("missing function initial()")
    elif "init_webui_theme_mode(" not in initial:
        problems.append("initial() does not call init_webui_theme_mode()")

    report("asp", problems, "row hidden by default, select offers legacy/wrt6/wrt6-dark via nvram_match, retired modern values absent, initial() gates on webuiTheme.supported")


# ---------------------------------------------------------------------------
# Dictionaries (static part)
# ---------------------------------------------------------------------------


def parse_dict_entries(text):
    """Return (key, value, line number) for real, non-commented dict entries."""
    entries = []
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        if not stripped or stripped.startswith((";", "#", "//")):
            continue
        match = re.match(r"^([A-Za-z0-9_]+)=(.*)$", line)
        if not match:
            continue
        entries.append((match.group(1), match.group(2), number))
    return entries


def check_dicts():
    files = sorted(path for path in WWW.glob("*.dict") if path.name != "temp.dict")
    if not files:
        report("dict-static", [f"no *.dict files under {rel(WWW)}"], "")
        return

    problems = []
    if len(files) != EXPECTED_DICTS:
        problems.append(
            f"expected {EXPECTED_DICTS} language dicts (excluding temp.dict), found {len(files)}"
        )

    for path in files:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        entries = parse_dict_entries(text)
        by_key = {}
        for key, value, number in entries:
            by_key.setdefault(key, []).append((value, number))

        for key in DICT_KEYS:
            occurrences = by_key.get(key)
            if not occurrences:
                problems.append(f"{path.name}: missing {key}=")
            elif not any(re.search(r"[^\s]", value) for value, _ in occurrences):
                problems.append(f"{path.name}: {key}= has no non-space value")

        configuration_theme = by_key.get("Configuration_theme")
        if not configuration_theme:
            problems.append(f"{path.name}: missing Configuration_theme=")
        elif not any(re.search(r"[^\s]", value) for value, _ in configuration_theme):
            problems.append(f"{path.name}: Configuration_theme= has no non-space value")

        seen = {}
        for key, _value, number in entries:
            if key in seen:
                problems.append(
                    f"{path.name}:{number}: duplicate key {key} (first at line {seen[key]})"
                )
            else:
                seen[key] = number

    report(
        "dict-static",
        problems,
        f"{len(files)} dicts define {len(DICT_KEYS)} theme keys plus Configuration_theme "
        "with non-empty values, no duplicate keys",
    )


# ---------------------------------------------------------------------------
# Icon pack
# ---------------------------------------------------------------------------


def iter_loose_style_rules(text):
    """Yield (selector, body) for style rules, including block at-rules.

    index_style.css uses @-moz-document, which the strict parse_rules() helper
    rejects.  This scanner only needs the inner style rules, so at-rule blocks
    are simply skipped.
    """
    for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", text):
        selector = match.group(1).strip()
        if not selector or selector.startswith("@"):
            continue
        yield selector, match.group(2)


def image_icon_classes(path, prefix=""):
    """Map class -> selector for rules that paint a background image."""
    text = strip_comments(read_text(path))
    classes = {}
    for selector, body in iter_loose_style_rules(text):
        lowered = body.lower()
        if "url(" not in lowered:
            continue
        if not re.search(r"background(?:-image)?\s*:", lowered):
            continue
        for name in re.findall(r"\.([A-Za-z_][\w-]*)", selector):
            if prefix and not name.startswith(prefix):
                continue
            classes.setdefault(name, selector.strip())
    return classes


def modern_icon_classes(path):
    """Return (raw text, parsed rules, selectors' class names)."""
    raw = read_text(path)
    code = strip_comments(raw)
    structure = neutralize_data_urls(code)
    rules = parse_rules(structure)
    classes = set()
    for rule in rules:
        for selector in split_selector_list(rule["selector"]):
            classes.update(re.findall(r"\.([A-Za-z_][\w-]*)", selector))
    return raw, rules, classes


def normalize_selector(selector):
    return re.sub(r"\s+", " ", selector).strip()


def css_declarations(body):
    """Parse a CSS declaration block into a lower-cased name -> value map.

    The app-icon rules are tiny and contain no strings with ';', so a plain
    declaration scan is enough here.
    """
    declarations = {}
    for match in re.finditer(r"(?:^|;)\s*([-\w]+)\s*:\s*([^;{}]+)", body):
        declarations[match.group(1).lower()] = match.group(2).strip()
    return declarations


def url_target(value):
    """Return the first url(...) target in value, or None."""
    for _start, _end, target in iter_urls(value):
        return target
    return None


def check_icons():
    if not ICON_DIR.is_dir():
        report("icons", [f"missing {rel(ICON_DIR)}/ (expected before T6)"], "")
        return

    svgs = sorted(ICON_DIR.glob("*.svg"))
    problems = []
    if len(svgs) < MIN_ICONS:
        problems.append(
            f"{rel(ICON_DIR)}/ has {len(svgs)} SVGs; at least {MIN_ICONS} are required"
        )

    for path in svgs:
        size = path.stat().st_size
        if size >= MAX_ICON_BYTES:
            problems.append(f"{rel(path)}: {size} bytes; keep each icon under {MAX_ICON_BYTES}")
        text = read_text(path)
        try:
            root = ET.fromstring(text)
        except ET.ParseError as error:
            problems.append(f"{rel(path)}: invalid XML: {error}")
            continue
        tag = root.tag.rsplit("}", 1)[-1].lower()
        if tag != "svg":
            problems.append(f"{rel(path)}: root element is <{tag}>, not <svg>")
        if root.attrib.get("viewBox") != "0 0 24 24":
            problems.append(
                f'{rel(path)}: viewBox is {root.attrib.get("viewBox")!r}; expected "0 0 24 24"'
            )
        if "currentColor" not in text:
            problems.append(f"{rel(path)}: does not use currentColor")
        lowered = text.lower()
        if "<script" in lowered or "javascript:" in lowered:
            problems.append(f"{rel(path)}: contains a script or javascript: reference")
        if re.search(r'(?:href|src)\s*=\s*["\']\s*(?:https?:)?//', text, re.I):
            problems.append(f"{rel(path)}: contains an external href/src reference")
        if "url(" in lowered:
            problems.append(f"{rel(path)}: contains a url() reference; icons must be self-contained")

    if not ICON_CSS.is_file():
        problems.append(f"missing {rel(ICON_CSS)}")
        report("icons", problems, "")
        return

    try:
        raw, rules, modern_classes = modern_icon_classes(ICON_CSS)
    except CheckError as error:
        problems.append(f"{rel(ICON_CSS)}: {error}")
        report("icons", problems, "")
        return

    exempt = set()
    for match in re.finditer(r"webui-icon-exempt\s*:\s*([^\n]*)", raw):
        exempt.update(re.findall(r"\.([A-Za-z_][\w-]*)", match.group(1)))

    # index_style.css paints the menu sprites, css/icon.css the check/cancel/
    # eye/add/remove glyphs.  Every class with a background image must either
    # be replaced here or be listed in the documented exemption comment.
    legacy = {}
    for path, prefix, label in (
        (LEGACY_INDEX_CSS, "menu_", "index_style.css"),
        (LEGACY_ICON_CSS, "", "css/icon.css"),
    ):
        try:
            for name, selector in image_icon_classes(path, prefix).items():
                legacy.setdefault(name, (label, selector))
        except CheckError as error:
            problems.append(f"{rel(path)}: {error}")

    for name in sorted(legacy):
        if name in modern_classes or name in exempt:
            continue
        label, selector = legacy[name]
        problems.append(
            f"{label}: {selector} (class .{name}) is not covered by "
            "webui-modern-icons.css and is not in the webui-icon-exempt list"
        )

    for name in sorted(exempt - set(legacy)):
        problems.append(
            f"webui-icon-exempt lists .{name}, but no legacy rule paints a background image for it"
        )

    # Every icon mask target used by the modern layer must exist.
    icon_urls = 0
    for path in sorted(MODERN_DIR.glob("*.css")):
        try:
            code = strip_comments(read_text(path))
        except CheckError as error:
            problems.append(f"{rel(path)}: {error}")
            continue
        for _start, _end, target in iter_urls(code):
            if not target.startswith("/images/webui-modern/icons/"):
                continue
            icon_urls += 1
            resolved = WWW / target.lstrip("/")
            if not resolved.is_file():
                problems.append(f"{rel(path)}: icon mask target not found: {target!r}")

    if icon_urls == 0:
        problems.append("no /images/webui-modern/icons/*.svg mask targets are referenced")

    # The modern icon layer must mask, never re-use a sprite background.
    for rule in rules:
        for match in re.finditer(
            r"(?:^|;)\s*(background(?:-image)?)\s*:\s*([^;}]*)", rule["body"], re.I
        ):
            prop = match.group(1).lower()
            value = match.group(2).strip()
            if "url(" in value.lower():
                problems.append(
                    f"{rel(ICON_CSS)}:{rule['line']}: {prop} uses a sprite/url(); "
                    "modern icons must use mask-image with background-image: none"
                )
            elif prop == "background-image" and re.sub(
                r"\s*!important\s*$", "", value, flags=re.I
            ).strip().lower() != "none":
                problems.append(
                    f"{rel(ICON_CSS)}:{rule['line']}: background-image is {value!r}; "
                    "expected none"
                )

    # APP_Installation.asp paints every app from one sprite. Modern mode must
    # keep the legacy sprite and ::before status circle intact, replace the
    # glyph on ::after (masking .app_list itself would clip the 80x80 circle)
    # and map every per-ID sprite position to a shipped icon.
    if not APP_PAGE.is_file():
        problems.append(f"missing {rel(APP_PAGE)}")
        app_page = ""
    else:
        app_page = read_text(APP_PAGE)

    app_rules = {}
    sprite_ids = set()
    if app_page:
        style_blocks = re.findall(
            r"<style\b[^>]*>(.*?)</style>", app_page, re.S | re.I
        )
        if not style_blocks:
            problems.append(
                f"{rel(APP_PAGE)}: no <style> block with the .app_list rules"
            )
        try:
            for block in style_blocks:
                for rule in parse_rules(
                    neutralize_data_urls(strip_comments(block))
                ):
                    for selector in split_selector_list(rule["selector"]):
                        app_rules.setdefault(
                            normalize_selector(selector), rule["body"]
                        )
        except CheckError as error:
            problems.append(f"{rel(APP_PAGE)} <style>: {error}")
            app_rules = {}
        else:
            for selector in app_rules:
                match = re.fullmatch(r"#([A-Za-z0-9_]+_png)", selector)
                if match:
                    sprite_ids.add(match.group(1))

    app_base = app_rules.get(".app_list")
    if app_page and app_base is None:
        problems.append(f"{rel(APP_PAGE)}: missing .app_list rule")
    elif app_base is not None:
        sprite = css_declarations(app_base).get("background-image", "")
        if "USBExt/app_list_active.svg" not in sprite:
            problems.append(f"{rel(APP_PAGE)}: legacy .app_list sprite is missing")

    app_before = app_rules.get(".app_list::before")
    if app_page and app_before is None:
        problems.append(f"{rel(APP_PAGE)}: missing .app_list::before rule")
    elif app_before is not None:
        declarations = css_declarations(app_before)
        if declarations.get("content") not in ('""', "''"):
            problems.append(
                f'{rel(APP_PAGE)}: .app_list::before must set content: ""'
            )
        if "USBExt/circle.svg" not in declarations.get("background-image", ""):
            problems.append(
                f"{rel(APP_PAGE)}: .app_list::before no longer paints the status circle"
            )

    if app_page and not sprite_ids:
        problems.append(f"{rel(APP_PAGE)}: no per-ID .app_list sprite rules found")

    # Expected IDs come from the page's own app lists, not a second hardcoded
    # list.  default_apps_array rows carry the rendered icon id in field 4.
    default_ids = set()
    default_match = re.search(
        r"default_apps_array\s*=\s*\[(.*?)\];", app_page, re.S
    )
    if not default_match:
        problems.append(f"{rel(APP_PAGE)}: default_apps_array assignment not found")
    else:
        default_ids = set(
            re.findall(r'"([A-Za-z0-9_]+_png)"', default_match.group(1))
        )
        if not default_ids:
            problems.append(
                f"{rel(APP_PAGE)}: no default app icon ids found in default_apps_array"
            )

    show_apps = extract_js_function(app_page, "show_apps")
    if show_apps is None:
        problems.append(f"{rel(APP_PAGE)}: show_apps() not found")
        installed_names = set()
    else:
        # The allowlist at the top of the loop plus the getIndexByValue2D()
        # names used while filtering.  show_apps() renders their ids as
        # apps_array[i][0] + "_png".
        installed_names = set(
            re.findall(
                r'apps_array\[i\]\[0\]\s*!=\s*"([a-z0-9_]+)"', show_apps
            )
        )
        installed_names.update(
            re.findall(
                r'getIndexByValue2D\(\s*"([a-z0-9_]+)"\s*\)', show_apps
            )
        )
        if not installed_names:
            problems.append(
                f"{rel(APP_PAGE)}: no installed-app names found in show_apps()"
            )

    expected_ids = default_ids | {f"{name}_png" for name in installed_names}
    for app_id in sorted(expected_ids):
        if app_id in sprite_ids or app_id in APP_SPRITE_EXCEPTIONS:
            continue
        problems.append(f"{rel(APP_PAGE)}: expected app ID #{app_id} has no sprite rule")

    if expected_ids:
        for app_id in sorted(sprite_ids - expected_ids):
            problems.append(
                f"{rel(APP_PAGE)}: sprite rule #{app_id} is not in the parsed app lists"
            )

    if not PAGES_CSS.is_file():
        problems.append(f"missing {rel(PAGES_CSS)}")
    else:
        try:
            pages_code = strip_comments(read_text(PAGES_CSS))
            pages_rules = parse_rules(neutralize_data_urls(pages_code))
        except CheckError as error:
            problems.append(f"{rel(PAGES_CSS)}: {error}")
        else:
            scoped = {}
            for rule in pages_rules:
                for selector in split_selector_list(rule["selector"]):
                    scoped.setdefault(normalize_selector(selector), rule["body"])

            base = scoped.get(f"{SCOPE} .app_list")
            if base is None:
                problems.append(f"{rel(PAGES_CSS)}: missing {SCOPE} .app_list rule")
            else:
                declarations = css_declarations(base)
                if declarations.get("background-image", "").lower() != "none":
                    problems.append(
                        f"{rel(PAGES_CSS)}: .app_list must remove the legacy sprite "
                        "with background-image: none in modern mode"
                    )
                masked = [
                    name for name in MASK_PROPERTIES if name in declarations
                ]
                if masked:
                    problems.append(
                        f"{rel(PAGES_CSS)}: .app_list must not use "
                        f"{', '.join(masked)} directly "
                        "(the 80x80 ::before status circle would be clipped)"
                    )
                fallback = declarations.get("--wm-app-icon", "")
                fallback_target = url_target(fallback)
                if not fallback_target or Path(fallback_target).name != "usb.svg":
                    problems.append(
                        f"{rel(PAGES_CSS)}: .app_list needs an explicit usb.svg "
                        "--wm-app-icon fallback for unknown installed-app IDs"
                    )

            after = scoped.get(f"{SCOPE} .app_list::after")
            if after is None:
                problems.append(f"{rel(PAGES_CSS)}: missing {SCOPE} .app_list::after rule")
            else:
                declarations = css_declarations(after)
                if declarations.get("content") not in ('""', "''"):
                    problems.append(
                        f'{rel(PAGES_CSS)}: .app_list::after must set content: ""'
                    )
                if declarations.get("position") != "absolute":
                    problems.append(
                        f"{rel(PAGES_CSS)}: .app_list::after must be position: absolute"
                    )
                if declarations.get("inset") != "0":
                    problems.append(
                        f"{rel(PAGES_CSS)}: .app_list::after must fill the element "
                        "with inset: 0"
                    )
                if not declarations.get("background-color", "").startswith(
                    "var(--wm-accent"
                ):
                    problems.append(
                        f"{rel(PAGES_CSS)}: .app_list::after must paint with var(--wm-accent)"
                    )
                mask = re.sub(r"\s*/\s*", "/", declarations.get("mask", ""))
                mask = re.sub(r"\s+", " ", mask).strip()
                if (
                    "var(--wm-app-icon)" not in mask
                    or "center/contain" not in mask
                    or "no-repeat" not in mask
                ):
                    problems.append(
                        f'{rel(PAGES_CSS)}: .app_list::after must use '
                        "mask: var(--wm-app-icon) center/contain no-repeat"
                    )
                if declarations.get("pointer-events") != "none":
                    problems.append(
                        f"{rel(PAGES_CSS)}: .app_list::after must be pointer-events: none"
                    )
                if declarations.get("z-index") != "0":
                    problems.append(
                        f"{rel(PAGES_CSS)}: .app_list::after must set z-index: 0"
                    )

            before = scoped.get(f"{SCOPE} .app_list::before")
            if before is None:
                problems.append(f"{rel(PAGES_CSS)}: missing {SCOPE} .app_list::before rule")
            else:
                declarations = css_declarations(before)
                if declarations.get("z-index") != "1":
                    problems.append(
                        f"{rel(PAGES_CSS)}: .app_list::before must set z-index: 1 "
                        "so the status circle paints above the icon"
                    )
                if any(
                    name.startswith("background") or name in ("content", "display")
                    for name in declarations
                ):
                    problems.append(
                        f"{rel(PAGES_CSS)}: .app_list::before must only add z-index; "
                        "the status circle comes from APP_Installation.asp"
                    )

            mapped = {}
            for selector, body in scoped.items():
                match = re.fullmatch(
                    re.escape(SCOPE) + r"\s+#([A-Za-z0-9_]+)", selector
                )
                if not match:
                    continue
                value = css_declarations(body).get("--wm-app-icon")
                if value is not None:
                    mapped[match.group(1)] = value

            for app_id in sorted(expected_ids):
                expected = APP_ICON_MAP.get(app_id)
                if expected is None:
                    problems.append(
                        f"{rel(PAGES_CSS)}: no expected modern icon for #{app_id} "
                        "(add it to APP_ICON_MAP)"
                    )
                    continue
                value = mapped.get(app_id)
                if value is None:
                    problems.append(
                        f"{rel(PAGES_CSS)}: missing --wm-app-icon mapping for #{app_id}"
                    )
                    continue
                target = url_target(value)
                if target is None:
                    problems.append(
                        f"{rel(PAGES_CSS)}: #{app_id} --wm-app-icon is not a url(): "
                        f"{value!r}"
                    )
                elif Path(target).name != expected:
                    problems.append(
                        f"{rel(PAGES_CSS)}: #{app_id} maps to {Path(target).name!r}; "
                        f"expected {expected!r}"
                    )
                elif not (WWW / target.lstrip("/")).is_file():
                    problems.append(
                        f"{rel(PAGES_CSS)}: #{app_id} icon target not found: {target!r}"
                    )

            if expected_ids:
                for app_id in sorted(set(APP_ICON_MAP) - expected_ids):
                    problems.append(
                        f"{rel(PAGES_CSS)}: APP_ICON_MAP lists #{app_id}, but the "
                        "page does not render that app id"
                    )

    report(
        "icons",
        problems,
        f"{len(svgs)} SVGs valid (24x24, currentColor, <4 KiB, no scripts/external refs), "
        f"{len(legacy)} legacy icon classes covered ({len(exempt)} exempt), "
        f"{icon_urls} mask url() targets resolve, "
        f"{len(APP_ICON_MAP)} USB app IDs mapped",
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(description="Static checks for the Web UI theme")
    parser.add_argument(
        "--only",
        default=None,
        help="comma-separated check names (static, nvram, asp, state, css, tokens, skin, icons, dict-static)",
    )
    args = parser.parse_args()

    selected = list(ALL_CHECKS)
    if args.only:
        names = [name.strip() for name in args.only.split(",") if name.strip()]
        names = ["dict-static" if name == "dict" else name for name in names]
        unknown = [name for name in names if name not in ALL_CHECKS and name != "static"]
        if unknown:
            print(f"error: unknown check(s): {', '.join(unknown)}", file=sys.stderr)
            return 2
        if "static" in names:
            selected = list(ALL_CHECKS)
        else:
            selected = [name for name in ALL_CHECKS if name in names]
    if not selected:
        print("error: no checks selected", file=sys.stderr)
        return 2

    css_result = None
    if "css" in selected or "tokens" in selected or "skin" in selected:
        css_result = load_css()
    if "css" in selected:
        login_problems, login_detail = check_login_gate()
        report(
            "css",
            css_result["problems"] + login_problems,
            css_detail(css_result) + login_detail,
        )
    if "tokens" in selected:
        token_problems, token_detail = check_login_tokens(css_result)
        light_problems, light_detail = check_light_tokens(css_result)
        check_tokens(
            css_result["parsed"],
            token_problems + light_problems,
            token_detail + light_detail,
        )
    if "skin" in selected:
        skin_problems, skin_detail = check_skin(css_result)
        report("skin", skin_problems, skin_detail)
    if "nvram" in selected:
        check_nvram()
    if "asp" in selected:
        check_asp()
    if "state" in selected:
        check_state()
    if "icons" in selected:
        check_icons()
    if "dict-static" in selected:
        check_dicts()

    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
