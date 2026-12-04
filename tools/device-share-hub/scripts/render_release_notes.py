#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render structured, Emoji-rich human-friendly Markdown for GitHub Releases."""

from __future__ import annotations

import argparse
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import extract_changelog_notes  # noqa: E402


def render_release_markdown(
    version: str,
    version_code: str,
    ios_version: str,
    ios_build: str,
    commit: str,
    apk_name: str = "",
    full_apk_name: str = "",
    ios_ipa_name: str = "",
    windows_file_name: str = "",
    notes_text: str = "",
    changelog_path: str = extract_changelog_notes.DEFAULT_PATH,
) -> str:
    raw_notes = notes_text.strip()
    if not raw_notes:
        raw_notes = extract_changelog_notes.extract(changelog_path, max_items=6, max_chars=76, max_total=900)
    bullet_lines = []
    for ln in raw_notes.splitlines():
        item = ln.strip()
        if not item:
            continue
        if item.startswith("· "):
            item = item[2:].strip()
        elif item.startswith("- "):
            item = item[2:].strip()
        bullet_lines.append(f"- {item}")

    if not bullet_lines:
        bullet_lines = [
            "- ✨ 优化双端流畅度与局域网连接稳定性，带来更顺手的使用体验。",
        ]

    lite_label = f"`{apk_name}`" if apk_name else f"`album-Android-v{version}.apk`"
    full_label = f"`{full_apk_name}`" if full_apk_name else f"`album-Android-v{version}-full.apk`"
    ipa_label = f"`{ios_ipa_name}`" if ios_ipa_name else f"`album-iOS-v{ios_version}-altstore.ipa`"
    win_label = f"`{windows_file_name}`" if windows_file_name else "Windows 便携版 `.exe`"

    lines = [
        f"## ✨ 工作相册 v{version} 更新亮点",
        "",
        *bullet_lines,
        "",
        "---",
        "",
        "## 📱 安装包怎么选（一眼看懂）",
        "",
        "| 平台 | 推荐版本 | 体积与说明 | 获取方式 |",
        "|---|---|---|---|",
        f"| 🟢 **安卓（日常推荐）** | {lite_label} | 约 `1.5 MB` 极速轻量版：局域网快传、实况分享、AI 改图、图片加工全齐，不占空间 | App 内自动提示更新，或直接点下方安装包 |",
        f"| 🧩 **安卓（按需完整版）** | {full_label} | 约 `14.7 MB`：仅需跨网 WebRTC 直连或原生 C++ 高精度修图时可选 | 在 App **「设置 → 增强组件（按需下载）」** 一键切换 |",
        f"| 🍎 **苹果 iPhone** | {ipa_label} | 同步最新局域网提速、省流休眠与双端统一样式 | 打开 **SideStore** 点一下「更新」即可 |",
        f"| 💻 **电脑 Windows** | {win_label} | 电脑端桌面收发工具（配套 `45835` 相册服务使用） | 下载即用，无需复杂配置 |",
        "",
        "## 💡 省流与顺滑使用小贴士",
        "",
        "- 🏠 **在家用 0 额度消耗**：手机与电脑在同一 Wi-Fi 下会自动走局域网高速直连，云端同步自动休眠，不浪费 Cloudflare 免费额度。",
        "- 🎨 **图片加工免重装**：轻量版进入 **「设置 → 图片加工」**，点一次 **「一键加载并启用（免重装）」** 即可实时预览和开启分享加工。",
        "- 🌟 **实况图按需开关**：顶部 **「LIVE」** 按钮随时开关，长按可切换多种手持动态风格。",
        "",
        "<details>",
        "<summary>🔧 构建与校验档案（技术留档，可折叠查看）</summary>",
        "",
        f"- 源码提交：`{commit}`",
        f"- 安卓版本：`{version}` (`versionCode={version_code}`)",
        f"- 苹果版本：`{ios_version}` (`build={ios_build}`)",
        "- 校验说明：下方附件中 `SHA256SUMS.txt` 与 `.sha256` 文件提供完整完整性校验哈希。",
        "",
        "</details>",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render Emoji GitHub Release Markdown")
    parser.add_argument("--version", required=True)
    parser.add_argument("--version-code", required=True)
    parser.add_argument("--ios-version", required=True)
    parser.add_argument("--ios-build", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--apk-name", default="")
    parser.add_argument("--full-apk-name", default="")
    parser.add_argument("--ios-ipa-name", default="")
    parser.add_argument("--windows-file-name", default="")
    parser.add_argument("--notes", default="")
    parser.add_argument("--changelog", default=extract_changelog_notes.DEFAULT_PATH)
    args = parser.parse_args()

    md = render_release_markdown(
        version=args.version,
        version_code=args.version_code,
        ios_version=args.ios_version,
        ios_build=args.ios_build,
        commit=args.commit,
        apk_name=args.apk_name,
        full_apk_name=args.full_apk_name,
        ios_ipa_name=args.ios_ipa_name,
        windows_file_name=args.windows_file_name,
        notes_text=args.notes,
        changelog_path=args.changelog,
    )
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
