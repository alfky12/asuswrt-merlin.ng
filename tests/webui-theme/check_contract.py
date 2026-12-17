#!/usr/bin/env python3
"""Cross-file contract checks for the Web UI Legacy/Modern theme.

Checks that the runtime, the admin page and the dictionary agree on the same
variable names and asset paths.  The user-facing docs are a separate `docs`
check so that `contract` can go green before the documentation lands.
Stdlib only.
"""

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WWW = ROOT / "release/src/router/www"
STATE = WWW / "state.js"
ASP = WWW / "Advanced_System_Content.asp"
LOGIN = WWW / "Main_Login.asp"
LOGIN_CSS = "/css/webui-modern/webui-modern-login.css"
LOGIN_LIGHT_CSS = "/css/webui-modern/webui-modern-login-light.css"
LOGIN_WRT6_CSS = "/css/webui-modern/webui-modern-login-wrt6.css"
LOGIN_WRT6_DARK_CSS = "/css/webui-modern/webui-modern-login-wrt6-dark.css"
EN_DICT = WWW / "EN.dict"
DOCS = ROOT / "docs/webui-theme-mode.md"
README = ROOT / "README-merlin.txt"
DICT_KEYS = (
    "WebUI_theme_legacy",
    "WebUI_theme_wrt6",
    "WebUI_theme_wrt6_dark",
    "WebUI_theme_mode_desc",
)
DOC_TERMS = (
    "webui_theme_mode",
    "nvram commit",
    "ROG",
    "TUF",
    "TS_UI",
    "UI4",
    "business",
    "proart",
    "webWrapper",
    "CoBrand",
    "String(<%",
    "No remote",
    "Admin-only",
    "color-table.css",
    "Asuswrt 6",
    "Asuswrt 6 Black",
    "modern-light",
)
DOC_SECTIONS = (
    "## Security",
    "## Rollback",
    "## Supported builds / gating matrix",
    "## Coverage matrix",
)
README_TERMS = (
    "Web interface:",
    "Legacy/Asuswrt 6",
    "Asuswrt 6",
    "Asuswrt 6 Black",
    "Administration - System",
    "standard non-branded builds (not ROG/TUF/TS/UI4/business/proart/CoBrand)",
)
CHECKS = ("contract", "docs")
# Assets referenced only from UI4-gated state.js code.  The 3004 tree ships
# no UI4 overlay, so these GPL files are absent here by design.
UI4_ONLY_ASSETS = {
    "/css/bootstrap-customize.css",
    "/css/business-white.css",
    "/css/difference.css",
    "/css/svg-icon.css",
}


def rel(path):
    return str(path.relative_to(ROOT))


def read_text(path):
    return path.read_text(encoding="utf-8", errors="replace")


def resolve_web_path(web_path):
    """Resolve a URL path against www/, including sysdep/FUNCTION overlays.

    Per-model sysdep overlays are copied over www/ during the build, so e.g.
    /css/business-white.css only exists under sysdep/FUNCTION/UI4/css/.
    The modern layer has no overlay and must exist directly.
    """
    clean = web_path.split("?", 1)[0].split("#", 1)[0]
    direct = WWW / clean.lstrip("/")
    if direct.is_file():
        return direct
    if clean.startswith("/css/"):
        overlay_root = WWW / "sysdep/FUNCTION"
        if overlay_root.is_dir():
            for overlay in overlay_root.iterdir():
                candidate = overlay / clean.lstrip("/")
                if overlay.is_dir() and candidate.is_file():
                    return candidate
    return None


def check_contract():
    problems = []

    if not STATE.is_file():
        problems.append(f"missing {rel(STATE)}")
        state_text = ""
    else:
        state_text = read_text(STATE)

    # 1. Every CSS/icon path injected by state.js must resolve.
    paths = sorted(
        set(re.findall(r"/css/[A-Za-z0-9_./-]+\.css", state_text))
        | set(re.findall(r"/images/webui-modern/[A-Za-z0-9_./-]+", state_text))
    )
    for web_path in paths:
        if web_path in UI4_ONLY_ASSETS:
            continue
        if resolve_web_path(web_path) is None:
            problems.append(f"missing asset referenced by state.js: {web_path}")

    # 2. The ASP row and EN.dict must agree on the four theme keys.
    asp_text = read_text(ASP) if ASP.is_file() else ""
    if not ASP.is_file():
        problems.append(f"missing {rel(ASP)}")
    en_text = read_text(EN_DICT) if EN_DICT.is_file() else ""
    if not EN_DICT.is_file():
        problems.append(f"missing {rel(EN_DICT)}")
    for key in DICT_KEYS:
        if f"<#{key}#>" not in asp_text:
            problems.append(f"{rel(ASP)} does not reference <#{key}#>")
        match = re.search(rf"^{re.escape(key)}=(.*)$", en_text, re.M)
        if not match or not re.search(r"[^\s]", match.group(1)):
            problems.append(f"{rel(EN_DICT)} does not define {key}= with a non-empty value")

    detail = (
        f"{len(paths)} state.js asset paths resolve, "
        f"{len(DICT_KEYS)} dict keys wired in the ASP/EN.dict"
    )

    # 3. The pre-auth login gate must reference the dark and light stylesheets
    #    that exist and load dark before light.
    login_css_count = 0
    login_light_count = 0
    login_wrt6_count = 0
    login_wrt6_dark_count = 0
    if not LOGIN.is_file():
        problems.append(f"missing {rel(LOGIN)}")
    else:
        login_text = read_text(LOGIN)
        login_css_count = login_text.count(LOGIN_CSS)
        login_light_count = login_text.count(LOGIN_LIGHT_CSS)
        login_wrt6_count = login_text.count(LOGIN_WRT6_CSS)
        login_wrt6_dark_count = login_text.count(LOGIN_WRT6_DARK_CSS)
        for path in (
            LOGIN_CSS,
            LOGIN_LIGHT_CSS,
            LOGIN_WRT6_CSS,
            LOGIN_WRT6_DARK_CSS,
        ):
            if path not in login_text:
                problems.append(
                    f"{rel(LOGIN)} does not reference {path} in its pre-auth gate"
                )
            elif resolve_web_path(path) is None:
                problems.append(f"missing login stylesheet asset: {path}")
            if not re.search(
                r"document\.write\(\s*'<link[^']*" + re.escape(path),
                login_text,
            ):
                problems.append(
                    f"{rel(LOGIN)} must inject {path} with document.write()"
                )
        positions = [
            login_text.find(path)
            for path in (
                LOGIN_CSS,
                LOGIN_LIGHT_CSS,
                LOGIN_WRT6_CSS,
                LOGIN_WRT6_DARK_CSS,
            )
        ]
        if all(position >= 0 for position in positions) and positions != sorted(positions):
            problems.append(
                f"{rel(LOGIN)} must reference {LOGIN_CSS}, then "
                f"{LOGIN_LIGHT_CSS}, then {LOGIN_WRT6_CSS}, then "
                f"{LOGIN_WRT6_DARK_CSS}"
            )
        detail += (
            f", login gate references {LOGIN_CSS} ({login_css_count}x), "
            f"{LOGIN_LIGHT_CSS} ({login_light_count}x), "
            f"{LOGIN_WRT6_CSS} ({login_wrt6_count}x) and "
            f"{LOGIN_WRT6_DARK_CSS} ({login_wrt6_dark_count}x)"
        )

    return problems, detail


def check_docs():
    problems = []
    if not DOCS.is_file():
        problems.append(f"missing {rel(DOCS)} (expected before T8)")
        return problems, ""

    text = read_text(DOCS)
    for section in DOC_SECTIONS:
        if section not in text:
            problems.append(f"{rel(DOCS)} is missing required section {section!r}")
    for term in DOC_TERMS:
        if term not in text:
            problems.append(f"{rel(DOCS)} is missing required term {term!r}")

    if not README.is_file():
        problems.append(f"missing {rel(README)}")
    else:
        readme_text = read_text(README)
        for term in README_TERMS:
            if term not in readme_text:
                problems.append(f"{rel(README)} is missing required term {term!r}")

    return (
        problems,
        f"{rel(DOCS)} has {len(DOC_SECTIONS)} required sections and "
        f"{len(DOC_TERMS)} required terms; "
        f"{rel(README)} has {len(README_TERMS)} required terms",
    )


def report(name, problems, detail):
    if problems:
        for problem in problems:
            print(f"FAIL {name}: {problem}")
    else:
        print(f"PASS {name}: {detail}")


def main():
    parser = argparse.ArgumentParser(description="Cross-file theme contract checks")
    parser.add_argument(
        "--only",
        default=None,
        help="comma-separated check names (contract, docs)",
    )
    args = parser.parse_args()

    selected = list(CHECKS)
    if args.only:
        names = [name.strip() for name in args.only.split(",") if name.strip()]
        unknown = [name for name in names if name not in CHECKS]
        if unknown:
            print(f"error: unknown check(s): {', '.join(unknown)}", file=sys.stderr)
            return 2
        selected = [name for name in CHECKS if name in names]
    if not selected:
        print("error: no checks selected", file=sys.stderr)
        return 2

    failed = 0
    if "contract" in selected:
        problems, detail = check_contract()
        report("contract", problems, detail)
        failed += len(problems)
    if "docs" in selected:
        problems, detail = check_docs()
        report("docs", problems, detail)
        failed += len(problems)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
