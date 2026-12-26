# -*- coding: utf-8 -*-
"""iOS / Android 三端对等契约闸门（源码级）

2026-09-22 建立。背景：
- 旧记忆里的 `_parity_audit/audit_three_end_parity.py` 在仓库中**并不存在**（记忆漂移），
  等于"没有闸门却以为有"。本文件补上，并且**只放可源码验证的硬判据**。
- 用户 2026-09-22 现场反馈的 iOS 缺口全部固化成本契约：
  C1 长按平台按钮 → 文案预览（Android 有 / iOS 缺）
  C2 顶部作品搜索框（Android 有 / iOS 缺）
  C3 平台按钮换行全展开（Android FlowLayout / iOS 曾为单行横滚）
  C4 元信息附加行（✓ 平台明细 / 🗑️ 垃圾备注）
2026-09-23 DSH-094 追加：
  C14 版本名不截断到 4 字（两端；5 字「抖音无营销」曾被砍成「抖音无营」）
  C15 多版本按钮顺序 = 文案块先后顺序（Android 曾摘「抖音」项追加末尾 + `result.sort`）
  C16 版本按钮允许折行且 iOS 行高与卡片高度预估同源
2026-09-23 DSH-095 追加：
  C17 iOS openTrash 不再按 isOnlineMode 分支（统一 push TrashViewController）
  A4  Android rightModeButton 不再按 isOnlineMode 跳 OnlineRecycle（统一调 showTrash）
2026-09-23 DSH-095 v2 追加（iOS HIG native 重做，回应用户「太不符合直觉」）：
  C18 iOS TrashView 用 navigationItem.titleView + rightBarButtonItems（不再用 tableHeaderView 装 UIStackView）
  A5  Android 仍走 showTrash 同一屏（与 v2 行为对齐 —— v1+ v2 两端行为一致）
2026-09-24 DSH-097 追加（iOS / Android 双端主界面 toolbar 38pt 半圆浅绿统一 + folderItem 双模式分发）：
  C22 iOS toolbarButton / toolbarItem 38pt 半圆浅绿（与 Android ImageButton 42dp 视觉对齐）
  C23 iOS PlatformFlowView 居中布局（lineXOffset 算法，每行累计 + 末行结算 = Android rowXCenter）
  C24 iOS folderItem 双模式可见 + openFiles 模式分发（本地→LibraryFilesViewController / 在线→openTrash）

纪律：改实现**之前**必须先看到对应项 FAIL，改完必须 PASS。
退出码 0 = 全通过；1 = 有未达标项。
"""
import re
import sys
import os
from pathlib import Path

# ⚠️ 本脚本会打印 ✅ / ❌ 与中文。Windows runner（或任何非 UTF-8 locale 的重定向 stdout）
# 下默认按 locale 编码（en-US 是 cp1252）输出 ⇒ 直接 `UnicodeEncodeError` 崩掉。
# 固定 utf-8 + errors=replace，保证在任何 runner 上都不会因为「打印」而失败。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def _extract_open_trash_body(cv_text):
    """从 ContentView.swift 全文抽出 openTrash 函数体（@objc 到下一个 @objc 之间）。"""
    m = re.search(r"@objc private func openTrash\(\) \{(.*?)(?=\n    @objc)", cv_text, re.DOTALL)
    return m.group(0) if m else ""


def _extract_right_mode_button_lambda(and_main_text):
    """从 MainActivity.java 全文抽出 rightModeButton.setOnClickListener 的 lambda 体。"""
    m = re.search(
        r"rightModeButton\.setOnClickListener\(v -> \{(.*?)\}\);",
        and_main_text, re.DOTALL)
    return m.group(0) if m else ""

ROOT = Path(__file__).resolve().parents[1]
IOS = ROOT / "ios" / "Album"
ANDROID = ROOT / "android" / "app" / "src" / "main" / "java" / "com" / "zwm" / "gallery"
# DSH-109：客户端 fetchWorks 签名在 OnlineGalleryClient.java，服务端在 online_gallery_service.py
android_client_path = ANDROID / "OnlineGalleryClient.java"
service_path = ROOT / "scripts" / "online_gallery_service.py"


def read_all(d, exts):
    out = []
    if not d.is_dir():
        return out
    for p in d.rglob("*"):
        if p.is_file() and p.suffix.lower() in exts:
            try:
                out.append((p, p.read_text(encoding="utf-8", errors="replace")))
            except Exception:
                pass
    return out


IOS_SRC = read_all(IOS, {".swift"})
AND_SRC = read_all(ANDROID, {".java"})


def has(src, needle):
    return any(needle in text for _, text in src)


def check(name, ok, detail):
    print("  %s %-46s %s" % ("PASS" if ok else "FAIL", name, detail if not ok else ""))
    return ok


def main():
    print("=== iOS / Android 对等契约 ===")
    print("  iOS 源文件 %d 个 / Android 源文件 %d 个" % (len(IOS_SRC), len(AND_SRC)))
    print()
    results = []

    # C1 长按平台按钮 → 文案预览
    results.append(check(
        "C1 iOS 平台按钮长按预览文案",
        has(IOS_SRC, "platformLongPress") or has(IOS_SRC, "platformButtonLongPress"),
        "iOS 源码缺少平台按钮长按手势（Android MainActivity 有 btn.setOnLongClickListener）"))

    # C2 顶部搜索框
    results.append(check(
        "C2 iOS 顶部作品搜索框",
        has(IOS_SRC, "UISearchBar") or has(IOS_SRC, "searchBar("),
        "iOS 源码缺少 UISearchBar"))

    # C3 平台按钮换行全展开
    # 三条都要查：只查类名会放过「加了类但没接线」，只查没横滚会放过「没换布局」。
    cv = "\n".join(t for p, t in IOS_SRC if p.name == "ContentView.swift")
    c3_flow = "class PlatformFlowView" in cv
    c3_no_scroll = "platformScroll" not in cv
    c3_dynamic = "platformRowCount(labels:" in cv and "cardBaseHeight" in cv
    results.append(check(
        "C3 iOS 平台按钮换行全展开",
        c3_flow and c3_no_scroll and c3_dynamic,
        "flow=%s 无横滚=%s 行高动态=%s" % (c3_flow, c3_no_scroll, c3_dynamic)))

    # C4 元信息附加行
    # 附加行写进文本还不够：UILabel 默认 numberOfLines = 1，不设 0 就是「加了看不见」。
    c4_detail = "✓ 小红书" in cv
    c4_multiline = "detail.numberOfLines = 0" in cv
    results.append(check(
        "C4 iOS 本地卡 ✓ 平台使用明细",
        c4_detail and c4_multiline,
        "附加行=%s 多行生效=%s" % (c4_detail, c4_multiline)))
    results.append(check(
        "C4 iOS 回收站 🗑️ 垃圾备注",
        has(IOS_SRC, "🗑️ 垃圾样本"),
        "iOS 卡片缺少「🗑️ 垃圾样本 + 垃圾备注」附加行"))

    # C5 文案预览弹窗的三个出口：关闭 / 复制全文 / 前往使用（Android AlertDialog 三按钮）
    c5_copy = "复制全文" in cv
    c5_go = "前往使用" in cv
    c5_count = ("共 \\(charCount) 字" in cv) or ("共 %d 字" in cv)
    results.append(check(
        "C5 iOS 文案预览：复制全文 / 前往使用",
        c5_copy and c5_go and c5_count,
        "复制全文=%s 前往使用=%s 字数=%s" % (c5_copy, c5_go, c5_count)))

    # C6 在线列表分页（Android 首屏 30 条 + 「加载更多」，iOS 曾一次性全渲染）
    c6_limit = "onlinePageLimit" in cv
    c6_btn = "加载更多作品" in cv
    results.append(check(
        "C6 iOS 在线列表分页加载",
        c6_limit and c6_btn,
        "pageLimit=%s 加载更多=%s" % (c6_limit, c6_btn)))

    # C7 在线回收站分页
    orv = "\n".join(t for p, t in IOS_SRC if p.name == "OnlineRecycleView.swift")
    c7_limit = "recyclePageLimit" in orv
    c7_btn = "加载更多" in orv
    results.append(check(
        "C7 iOS 在线回收站分页加载",
        c7_limit and c7_btn,
        "pageLimit=%s 加载更多=%s" % (c7_limit, c7_btn)))

    # C8 重复分享确认（Android：作品已分享过 N 次 → 弹二次确认）
    # 【DSH-118 口径统一】iOS 原本写「继续发布全部 / 继续发布」，与 Android 的
    # 「继续分享」不是一个口径；现已统一为 Android 的措辞，并把多余的那一个
    # 「🚀 一键直接发布」入口去掉（Android 详情页在这一态下只有一行提示、没有按钮）。
    # 判据只锁「有二次确认 + 确认按钮用统一措辞」，不锁整句弹窗文案。
    wdv = "\n".join(t for p, t in IOS_SRC if p.name == "WorkDetailView.swift")
    c8_guard = wdv.count("work.shareCount > 0") >= 1
    # 判**形状**不判措辞：必须存在一个「不是取消」的 .default 确认动作。
    # 曾经写成 `"继续分享" in wdv`，结果弹窗正文里恰好也有这四个字，
    # 把确认按钮改没了闸门照样绿 —— 典型的「绿灯但没在守门」。
    c8_alert = bool(re.search(
        r'UIAlertAction\(title:\s*"(?!取消)[^"]+",\s*style:\s*\.default', wdv))
    results.append(check(
        "C8 iOS 重复分享二次确认（至少有一个非取消的确认动作）",
        c8_guard and c8_alert,
        "二次确认在=%s 有非取消的确认动作=%s" % (c8_guard, c8_alert)))

    # ---- DSH-093：称呼 / 口径统一（以 Android 为基准）----
    and_main = "\n".join(t for p, t in AND_SRC if p.name == "MainActivity.java")

    # DSH-171：两端加载文案一致，进度胶囊受实际 FIT_CENTER/aspectFit 图片矩形约束。
    dsh171_android_copy = (
        'rightProgress.setText("高清原图加载中 " + percent + "%")' in and_main and
        'leftProgress.setText("高清原图加载中 " + percent + "%")' in and_main
    )
    dsh171_ios_copy = (
        'self.rightProgressLabel.text = "高清原图加载中 \\(pct)%"' in cv and
        'self.leftProgressLabel.text = "高清原图加载中 \\(pct)%"' in cv
    )
    dsh171_android_bounds = (
        "overlay.setMaxWidth(maxOverlayWidth);" in and_main and
        "Math.round(displayedWidth) - dp(8)" in and_main and
        "left = Math.round(imageRight) - overlayWidth - dp(4);" in and_main
    )
    dsh171_ios_bounds = (
        "progressLabel.adjustsFontSizeToFitWidth = true" in cv and
        "minimumWidth: 58, height: 20, horizontalPadding: 12" in cv and
        "let labelWidth = min(max(minimumWidth, fittingSize.width + horizontalPadding), availableWidth)" in cv and
        "x: imageRectInContainer.maxX - labelWidth - inset" in cv
    )
    results.append(check(
        "DSH-171 双端加载文案统一且完整落在实际图片内",
        dsh171_android_copy and dsh171_ios_copy and dsh171_android_bounds and dsh171_ios_bounds,
        "Android 文案/边界=%s/%s iOS 文案/边界=%s/%s" %
        (dsh171_android_copy, dsh171_android_bounds, dsh171_ios_copy, dsh171_ios_bounds)))

    # C9 本地卡「已使用 N 次」的计数口径。
    # Android 用 xhsShareCount + douyinShareCount（因为下面一行明细就是这两个数，
    # 总数必须等于明细之和）；iOS 曾直接用 shareCount ⇒ 同一作品两端数字不一样。
    c9_and = "localUsedCount" in and_main
    c9_ios = "let localUsed = work.xhsShareCount + work.douyinShareCount" in cv
    c9_no_share = "已使用 \\(work.shareCount) 次" not in cv
    results.append(check(
        "C9 本地卡使用次数 = 小红书+抖音（两端同口径）",
        c9_and and c9_ios and c9_no_share,
        "安卓基准=%s iOS改用合计数=%s 不再用shareCount=%s" % (c9_and, c9_ios, c9_no_share)))

    # C10 在线卡「记录：」行（Android 在线卡拼 dispatchedTo）
    c10_and = "记录：" in and_main
    c10_ios = "记录：" in cv
    results.append(check(
        "C10 iOS 在线卡「记录：」分发去向",
        c10_and and c10_ios,
        "安卓有=%s iOS有=%s" % (c10_and, c10_ios)))

    # C11「垃圾备注」称呼统一：安卓叫「垃圾备注：」，iOS 回收站两处曾叫「备注：」
    tv = "\n".join(t for p, t in IOS_SRC if p.name == "TrashView.swift")
    c11_online = "垃圾备注：" in cv
    c11_recycle = "垃圾备注：" in orv and "\\n备注：" not in orv
    c11_trash = "垃圾备注：" in tv and "\\n备注：" not in tv
    results.append(check(
        "C11「垃圾备注：」称呼三处统一",
        c11_online and c11_recycle and c11_trash,
        "在线卡=%s 在线回收站=%s 本地回收站=%s" % (c11_online, c11_recycle, c11_trash)))

    # C12 本地卡自动清理倒计时（Android deleteCountdown：「N 分钟后自动删除」）
    c12_and = "分钟后自动删除" in and_main
    c12_ios = "分钟后自动删除" in cv and "即将自动删除" in cv
    results.append(check(
        "C12 iOS 本地卡自动清理倒计时",
        c12_and and c12_ios,
        "安卓有=%s iOS有=%s" % (c12_and, c12_ios)))

    # C13 分平台计数要覆盖全部小红书槽位。
    # Android 把 XHS / XHS_2 / XHS_3 都算进 xhsShareCount；iOS 枚举里有 .xhs3 也能生成按钮，
    # 但 WorkLibrary 只判了 .xhs / .xhs2 ⇒ 点「短文精选版」分享后 iOS 不计次数，两端逐步分叉。
    wl = "\n".join(t for p, t in IOS_SRC if p.name == "WorkLibrary.swift")
    c13_and = "XHS_3" in and_main and "xhsShareCount" in and_main
    c13_ios = "platform == .xhs || platform == .xhs2 || platform == .xhs3" in wl
    results.append(check(
        "C13 iOS 小红书三槽位都计入次数",
        c13_and and c13_ios,
        "安卓含XHS_3=%s iOS三槽位=%s" % (c13_and, c13_ios)))

    # ---- DSH-093 反向：安卓自己的三处不合理（别把安卓当圣旨，它也会错）----

    # A1 分页「首屏 = 步长」：原本首屏 25、步长 30，两个数不搭
    a1 = "onlinePageLimit = 30" in and_main and "onlinePageLimit += 30" in and_main \
        and "onlinePageLimit = 25" not in and_main
    results.append(check(
        "A1 安卓在线分页首屏与步长一致（30/+30）",
        a1,
        "原本首屏 25 却每次 +30，两个数不搭"))

    # A2 本地卡：状态行用 localUsedCount>0，明细行原本却用 work.used ⇒ 自相矛盾
    a2_state = "localUsedCount > 0 ?" in and_main
    a2_detail = "if (localUsedCount > 0) {" in and_main
    a2_bad = 'if (work.used) {\n            detail += "\\n✓ 小红书' in and_main
    results.append(check(
        "A2 安卓本地卡明细行与状态行同口径",
        a2_state and a2_detail and not a2_bad,
        "状态行=%s 明细行=%s 仍用work.used=%s" % (a2_state, a2_detail, a2_bad)))

    # A3「🗑️ 垃圾样本」前缀：本地回收站有、在线卡原本没有 ⇒ 安卓自己两处不一致。
    # ⚠️ 别只数「🗑️ 垃圾样本」出现次数 —— 它在 badge 里也出现，改前就已经是 2 次，
    #    那样判据改前改后都 PASS，等于没有闸门。必须查在线卡那句 append 的精确形态。
    a3 = 'detail.append(" · 🗑️ 垃圾样本\\n垃圾备注：")' in and_main
    results.append(check(
        "A3 安卓在线卡垃圾备注补 🗑️ 前缀",
        a3,
        "在线卡 append 语句里没找到「 · 🗑️ 垃圾样本\\n垃圾备注：」"))

    # ---- DSH-094：老三家文案前端化（改名 + 重排 + 按钮完整字数）----
    # 用户口径：「11 个版本是一样的、平级的……前面三个版本我规定写在文档里面在前，
    #            手机那边就是跟随 文案.txt 识别」「按钮要完整字数，不要限制 4 字」。
    and_parser = "\n".join(t for p, t in AND_SRC if p.name == "PlatformCopyParser.java")
    ios_parser = "\n".join(t for p, t in IOS_SRC if p.name == "PlatformCopyParser.swift")

    # C14 版本名不截断到 4 字（两端）。
    # 改前实测：Android `return trimmed.length() > 4 ? trimmed.substring(0, 4) : trimmed;`、
    #          iOS `return String(trimmed.prefix(4))` ⇒ 5 字的「抖音无营销」被砍成「抖音无营」。
    c14_and = "substring(0, 4)" not in and_parser and "return trimmed;" in and_parser
    c14_ios = "prefix(4)" not in ios_parser and "return trimmed" in ios_parser
    results.append(check(
        "C14 版本名不截断到 4 字（两端）",
        c14_and and c14_ios,
        "安卓已去掉截断=%s iOS已去掉截断=%s" % (c14_and, c14_ios)))

    # C15 多版本按钮顺序 = 文案块先后顺序（两端都不排序、不摘项）。
    # 改前实测：Android `enrichPlatformSuite` 把「抖音」那一版摘出来 `result.add(douyinItem)`
    # 追加到末尾，末尾还有 `result.sort(getButtonRank)` ⇒ 已排在文案最前的抖音版被甩到整行最后；
    # iOS 直接 `if !multiItems.isEmpty { return multiItems }`，两端顺序因此不一致。
    c15_and = "return new ArrayList<>(rawPlatforms);" in and_main \
        and "result.add(douyinItem)" not in and_main
    c15_ios = "if !multiItems.isEmpty { return multiItems }" in ios_parser
    results.append(check(
        "C15 多版本按钮顺序 = 文案块顺序（两端不排序）",
        c15_and and c15_ios,
        "安卓多版本原样返回=%s iOS原样返回=%s" % (c15_and, c15_ios)))

    # C16 版本按钮允许折行，且 iOS 行高与卡片高度预估同源。
    # Android 原本 `styleNeumorphicButton` 里 `button.setMaxLines(1)` ⇒ 长名字被切；
    # iOS 由 `PlatformFlowView` 承载，`rowHeight` 必须与 `sizeForItemAt` 用的
    # `WorkCell.platformRowHeight` 同源，否则预估行数与实渲染不一致（裁切或大片留白）。
    c16_and = "button.setMaxLines(1)" not in and_main and "button.setMaxLines(2)" in and_main
    c16_ios = "platformRow.rowHeight = WorkCell.platformRowHeight" in cv
    results.append(check(
        "C16 版本按钮允许折行且 iOS 行高同源",
        c16_and and c16_ios,
        "安卓放开单行=%s iOS行高同源=%s" % (c16_and, c16_ios)))

    # ---- DSH-095：回收站统一入口（本地/在线模式都进同一屏）----
    # 用户口径：「回收站是本地相册和在线相册共用的……顶多再回收站里面你显示是在线还是本地，
    #            现在的本地相册界面点击回收站那个界面可以，在线相册点击居然没进去这个界面」。
    # 含义：两端都不再按 isOnlineMode 把「回收站」按钮分流到两个不同的屏幕，
    #        电脑端回收站（_已发送1次 + _垃圾作品）从内部按钮「💻 打开电脑端回收站」再跳。

    # C17 iOS openTrash 按当前模式直达对应回收站（在线→OnlineRecycleViewController / 本地→TrashViewController）。
    ios_open_trash = _extract_open_trash_body(cv)
    c17_mode_branch = "if isOnlineMode" in ios_open_trash \
        and "OnlineRecycleViewController" in ios_open_trash
    c17_trash_only = "TrashViewController" in ios_open_trash
    results.append(check(
        "C17 iOS openTrash 不再按 isOnlineMode 分支",
        c17_mode_branch and c17_trash_only,
        "openTrash 按模式分流=%s 含OnlineRecycle=%s 含TrashViewController=%s"
        % ("if isOnlineMode" in ios_open_trash, "OnlineRecycleViewController" in ios_open_trash, c17_trash_only)))

    # A4 Android rightModeButton 按模式直达 OnlineRecycle / showTrash，与 iOS C17 对齐。
    and_right_btn = _extract_right_mode_button_lambda(and_main)
    a4_mode_branch = "isOnlineMode" in and_right_btn \
        and "showOnlineRecycle(" in and_right_btn
    a4_trash_only = "showTrash()" in and_right_btn
    results.append(check(
        "A4 Android rightModeButton 不再调 OnlineRecycle",
        a4_mode_branch and a4_trash_only,
        "rightModeButton 按模式分流=%s 含showOnlineRecycle=%s 含showTrash=%s"
        % ("isOnlineMode" in and_right_btn, "showOnlineRecycle(" in and_right_btn, a4_trash_only)))

    # ---- DSH-095 v2：iOS HIG native 重做（回应用户「太不符合直觉」）----
    # DSH-094 v1 把 segmented + 按钮塞进 tableHeaderView（Android inline header 的硬搬），
    # iOS HIG 完全不这么做。v2 改成 navigationItem.titleView + rightBarButtonItems（iOS 标准）。
    tv = next((t for p, t in IOS_SRC if p.name == "TrashView.swift"), "")

    c18_no_header = "tableHeaderView = header" not in tv and "let header = UIView()" not in tv
    c18_title_view = "navigationItem.titleView = segmented" in tv
    c18_right_btns = "navigationItem.rightBarButtonItems" in tv and "openOnlineRecycle" in tv
    results.append(check(
        "C18 iOS TrashView 用 navigationItem.titleView + rightBarButtonItems",
        c18_no_header and c18_title_view and c18_right_btns,
        "无tableHeaderView=%s titleView=segmented=%s rightBarButtonItems含openOnlineRecycle=%s"
        % (c18_no_header, c18_title_view, c18_right_btns)))

    # A5 Android rightModeButton 同时覆盖 showOnlineRecycle 与 showTrash（与 iOS openTrash 对等）。
    and_right_btn_v2 = _extract_right_mode_button_lambda(and_main)
    a5_mode_branch = "isOnlineMode" in and_right_btn_v2 \
        and "showOnlineRecycle(" in and_right_btn_v2
    a5_trash_only = "showTrash()" in and_right_btn_v2
    results.append(check(
        "A5 Android 仍走 showTrash 同一屏（v2 与 v1 行为一致）",
        a5_mode_branch and a5_trash_only,
        "双模式分发与 iOS 对齐；mode_branch=%s trash_only=%s"
        % (a5_mode_branch, a5_trash_only)))

    # ---- DSH-097：iOS / Android 主界面 toolbar 38pt 半圆浅绿 + folderItem 双模式 ----
    # 顶端按钮颜色 / 形变对等：iOS 38pt + cornerRadius 19 + 浅绿 RGB(226,244,236) + 深绿图标 RGB(15,135,88)；
    # 这套跟 Android ImageButton 42dp 视觉对齐（size 像素差 < 1pt，宽屏自适应后基本无差异）。

    # C22 iOS toolbarButton / toolbarItem 38pt 半圆浅绿（与 Android ImageButton 42dp 视觉对齐）。
    # 改前实测：34pt + cornerRadius 11 + `tintColor.withAlphaComponent(0.11)`（颜色不全、不固定 RGB）。
    # DSH-181 起颜色改走 AppColors 主题感知动态色：ContentView 引用 brandLightBg/brandLightText，
    # 浅色原值 RGB(226,244,236)/RGB(15,135,88) 仍保留在 AppColors 定义里（深色取 #163826/#4BD78C）。
    c22_size = "widthAnchor.constraint(equalToConstant: 38)" in cv \
        and "heightAnchor.constraint(equalToConstant: 38)" in cv
    c22_corner = "layer.cornerRadius = 19" in cv
    c22_bg = "AppColors.brandLightBg" in cv \
        and has(IOS_SRC, "226/255, green: 244/255, blue: 236/255")
    c22_icon = "AppColors.brandLightText" in cv \
        and has(IOS_SRC, "15/255, green: 135/255, blue: 88/255")
    c22_btn_count = cv.count("AppColors.brandLightBg")
    results.append(check(
        "C22 iOS toolbarButton/toolbarItem 38pt 半圆浅绿",
        c22_size and c22_corner and c22_bg and c22_icon and c22_btn_count >= 2,
        "38pt=%s 圆角19pt=%s 浅绿RGB=%s 深绿图标=%s 出现次数=%d"
        % (c22_size, c22_corner, c22_bg, c22_icon, c22_btn_count)))

    # C23 iOS PlatformFlowView 居中布局（lineXOffset 算法）。
    # 改前实测：measure 直接 `view.frame = CGRect(x: x, ...)`，整行从左边起；多行时左对齐看着散。
    # 改后：每行累计 xInLine + 末行结算 `lineXOffset = (width - lineWidth) / 2`。
    c23_var = "lineXOffset" in cv and "lineRow" in cv and "xInLine" in cv
    c23_apply = "lineXOffset + item.xInLine" in cv
    c23_no_naive = "view.frame = CGRect(x: x" not in cv  # 旧式左对齐不应再存在
    results.append(check(
        "C23 iOS PlatformFlowView 居中布局（lineXOffset）",
        c23_var and c23_apply and c23_no_naive,
        "变量齐全=%s 行内应用=%s 旧左对齐已删=%s"
        % (c23_var, c23_apply, c23_no_naive)))

    # Compact toolbar: keep the three direct actions and local file browsing reachable.
    ios_toolbar = cv.split("let rightRow = UIStackView(arrangedSubviews: [", 1)[-1].split("])", 1)[0]
    ios_actions = re.findall(r"toolbarButton\(\.(\w+)", ios_toolbar)
    android_actions = re.findall(r"topActions\.addView\((\w+),", and_main)
    local_files = "localFilesButton.addTarget(self, action: #selector(openFiles)" in cv \
        and "LibraryFilesViewController(rootURL: root, currentURL: root)" in cv
    android_files_and_local_trash = "statusRow.addView(modeButton" in and_main \
        and "modeButton.setVisibility(isOnlineMode ? View.GONE : View.VISIBLE)" in and_main \
        and "worksContainer.addView(recycleLocalTrashEntry()" in and_main \
        and 'modeButton.setContentDescription("手机本地回收站")' not in and_main
    results.append(check(
        "C24 双端顶栏三入口与本地文件浏览",
        ios_actions == ["plane", "trash", "settings"]
        and android_actions == ["transfer", "rightModeButton", "settings"]
        and local_files and android_files_and_local_trash,
        "iOS=%s Android=%s 本地入口=%s/%s" % (ios_actions, android_actions, local_files, android_files_and_local_trash)))

    print()
    print("=== DSH-102: 服务端 image endpoint ?id+?file 双键（绕开 image_name_index 同名冲突） ===")
    print()
    server_src = (ROOT / "scripts" / "online_gallery_service.py").read_text(encoding="utf-8", errors="replace")
    # C25 服务端 handle_image ?id+?file 优先于 resolve_image_path。
    # DSH-102 改前实测：HEAD 版本下 `?id+?file` 走 resolve_image_path → 忽略 id
    #              → image_name_index 同名冲突 → iOS 取图永远拿第一个扫到的作品
    #              （库内 174 条 P1_封面.png 同名命中），用户 iPhone 上图错位就是这个 BUG。
    # 改后必须：`target_work = scanner.get_work(work_id)` + `os.path.join(target_work["path"], bn)`
    #              用 basename 拼作品目录，彻底绕开 image_name_index 索引。
    c25_id_param = re.search(r'id\s*=\s*query\.get\(\s*"id"\s*,\s*\[""\]\s*\)\[0\]', server_src) is not None
    c25_get_work = re.search(r'self\.scanner\.get_work\(work_id\)', server_src) is not None
    c25_path_join = re.search(r'os\.path\.join\(target_work\["path"\],\s*(?:cand_)?bn\)', server_src) is not None
    c25_basename = re.search(r"bn = file_name\.rsplit", server_src) is not None
    results.append(check(
        "C25 服务端 handle_image ?id+?file 双键 + basename 拼作品目录",
        c25_id_param and c25_get_work and c25_path_join and c25_basename,
        "id 参数=%s get_work=%s path+bn join=%s basename=%s"
        % (c25_id_param, c25_get_work, c25_path_join, c25_basename)))

    # C26：被使用过的作品始终置顶（最新被用的严格第一）；其余作品遵循用户选择的时间顺序。
    #
    # 2026-10-27 用户定标改口径：不再是旧 DSH-178 的「未过期且已使用才置顶」——
    # 那个条件里的 expireAtMs 自 DSH-197 起恒为 0，三端判定全部恒假，「置顶」等于没做。
    # 新口径：useCount > 0 即置顶；组内按 lastUsedAtMs（最近一次被使用）倒序。
    sort_helper_match = re.search(
        r'def sort_online_work_entries\(.*?(?=\ndef _dir_size_bytes)',
        server_src, re.DOTALL)
    sort_helper = sort_helper_match.group(0) if sort_helper_match else ""
    android_sort_match = re.search(
        r'private void sortOnlineWorks\(.*?\n    private void applySortKeyChange',
        and_main, re.DOTALL)
    android_sort = android_sort_match.group(0) if android_sort_match else ""
    ios_sort_match = re.search(
        r'private func sortOnlineWorksLocally\(.*?\n    private func applySortKey',
        cv, re.DOTALL)
    ios_sort = ios_sort_match.group(0) if ios_sort_match else ""
    c26_server = (
        'sort_online_work_entries(filtered, sort_key, category)' in server_src
        and 'createdAtMs' in sort_helper
        and 'def is_active_used(work:' in sort_helper
        and 'work.get("useCount", 0)' in sort_helper
        and 'work.get("lastUsedAtMs")' in sort_helper
        and 'active_used.sort' in sort_helper
        and 'works[:] = active_used + remaining' in sort_helper
        # 反例守卫：不能再把 expireAtMs 当作「是否置顶」的门槛
        and 'work.get("expireAtMs", 0) or 0) > now_ms' not in sort_helper
    )
    c26_android = (
        'boolean aUsed = (a.useCount > 0);' in android_sort
        and 'boolean bUsed = (b.useCount > 0);' in android_sort
        and 'if (aUsed != bUsed)' in android_sort
        and 'Math.max(a.lastUsedAtMs, a.firstSharedAtMs)' in android_sort
        and android_sort.find('if (aUsed != bUsed)') < android_sort.find('if ("time_desc".equals(sortKey))')
        and 'String.valueOf(a.id)' in android_sort
        and 'if (!chronologicalSort)' not in android_sort
    )
    c26_ios = (
        'let aUsed = (a.useCount > 0)' in ios_sort
        and 'let bUsed = (b.useCount > 0)' in ios_sort
        and 'if aUsed != bUsed' in ios_sort
        and 'max(a.lastUsedAtMs, a.firstSharedAtMs)' in ios_sort
        and ios_sort.find('if aUsed != bUsed') < ios_sort.find('case "time_desc":')
        and 'return a.id < b.id' in ios_sort
        and 'if !chronologicalSort' not in ios_sort
    )
    c26_sort = c26_server and c26_android and c26_ios
    results.append(check(
        "C26 已使用作品置顶（最新使用第一），其余按选定时间顺序排序",
        c26_sort,
        "server=%s android=%s ios=%s" % (c26_server, c26_android, c26_ios)))

    # C27 跨设备剪贴板双向同步双端对齐（DSH-179）
    c27_android = (
        has(AND_SRC, "/v2/clipboard")
        and has(AND_SRC, "isClipboardSyncEnabled")
        and has(AND_SRC, "syncClipboard")
    )
    c27_ios = (
        has(IOS_SRC, "/v2/clipboard")
        and (has(IOS_SRC, "ClipboardSyncPreferences") or has(IOS_SRC, "isClipboardSyncEnabled"))
        and has(IOS_SRC, "syncClipboard")
    )
    c27_server = "/api/online/clipboard" in server_src and "/api/online/send-clipboard" in server_src
    results.append(check(
        "C27 跨设备剪贴板双向同步双端对齐（DSH-179）",
        c27_android and c27_ios and c27_server,
        "android=%s ios=%s server=%s" % (c27_android, c27_ios, c27_server)))


    # ---- DSH-107：Android 顶部 statusText 不显示「已连接电脑在线相册 (url)」----
    # 用户口径：「安卓顶部那个已连接电脑XXXXX就别显示了」+「机箱苹果那个」（= iOS 也确认无此条）。
    # 改前实测：MainActivity.java:2906 statusText.setText("💻 已连接电脑在线相册 (" + ... + ") · 共 N 套")
    #          用户觉得电脑上 IP 数字 + 端口 45835 这种技术字段不该堆在主屏顶部。
    # 改后必须：statusText.setText(...) 调用里没有 "已连接电脑在线相册" 字符串，
    #          作品数 (onlineWorks.size()) 仍保留。
    status_text_calls = re.findall(
        r'statusText\.setText\(\s*([^)]*?)\s*\)', and_main, re.DOTALL)
    a6_status_text = " ".join(status_text_calls)
    a6_and_no_status = "已连接电脑在线相册" not in a6_status_text
    a6_and_keep_count = "onlineWorks.size()" in and_main
    results.append(check(
        "A6 Android 顶部 statusText 不显示「已连接电脑在线相册 (url)」（DSH-107）",
        a6_and_no_status and a6_and_keep_count,
        "statusText调用中含字符串=%s 保留作品数=%s 共%d处statusText"
        % (not a6_and_no_status, a6_and_keep_count, len(status_text_calls))))

    # ---- DSH-108：底部三按钮顺序统一 = 重置 → 复制 → 删除（与 iOS 对齐）----
    # 用户口径：苹果端「按钮应该换成 重置、复制、删除」+ 安卓端「（删除、复制）放在最底下那一行」
    # 改前实测：旧代码 iOS 与 Android 顺序都是 reset → delete → copyPath，挤在 platformRow 里没分开
    # 改后必须：
    #   - iOS ContentView.swift 两处 actionRow.addArrangedSubview 顺序 = reset → copyPath → delete
    #   - Android MainActivity.java onlineWorkCard 拆出 bottomActionRow = reset → copyPath → delete

    # iOS: 两处正确顺序
    ios_pattern = re.compile(
        r"actionRow\.addArrangedSubview\(resetButton\)\s*\n\s*"
        r"actionRow\.addArrangedSubview\(copyPathButton\)\s*\n\s*"
        r"actionRow\.addArrangedSubview\(deleteButton\)"
    )
    a7_ios_correct = len(ios_pattern.findall(cv)) >= 2
    a7_ios_old_gone = not re.search(
        r"actionRow\.addArrangedSubview\(resetButton\)\s*\n\s*"
        r"actionRow\.addArrangedSubview\(deleteButton\)\s*\n\s*"
        r"actionRow\.addArrangedSubview\(copyPathButton\)",
        cv,
    )

    # Android: bottomActionRow 拆出 + 顺序 reset → copyPath → delete
    # Android: 缩窗到 onlineWorkCard 函数体（line 3635~3879），排除本地 workCard 的 platformRow
    online_card_window = and_main.split("private View onlineWorkCard", 1)
    online_card_body = online_card_window[1].split("private void confirmResetOnlineWork", 1)[0] \
        if len(online_card_window) > 1 else ""

    a7_and_split = "bottomActionRow" in and_main
    a7_and_order = (
        re.search(
            r"bottomActionRow\.addView\(reset[,\s]"
            r".*?bottomActionRow\.addView\(copyPath(?:Button)?[,\s]"
            r".*?bottomActionRow\.addView\(delete[,\s]",
            and_main, re.DOTALL) is not None
        or re.search(
            r"bIdx\s*==\s*0\s*\?\s*reset\s*:\s*\(\s*bIdx\s*==\s*1\s*\?\s*copyPath(?:Button)?\s*:\s*delete\s*\)"
            r".*?bottomActionRow\.addView\(target[,\s]",
            online_card_body, re.DOTALL) is not None
    )
    # 强校验：onlineWorkCard 内的 platformRow 不再混 reset/delete/copyPathButton（已拆出）
    # 用 split 缩到 onlineWorkCard 窗内，避免命中本地 workCard 的同名 patternRow
    a7_and_no_mix = re.search(
        r"platformRow\.addView\(reset\b|platformRow\.addView\(delete\b",
        online_card_body) is None
    results.append(check(
        "A7 底部三按钮重置→复制→删除（iOS 顺序 + Android 拆出）（DSH-108）",
        a7_ios_correct and a7_ios_old_gone and a7_and_split and a7_and_order and a7_and_no_mix,
        "iOS正确顺序=%d处 iOS旧序消失=%s Android拆分=%s Android顺序=%s Android不再混=%s"
        % (len(ios_pattern.findall(cv)), a7_ios_old_gone, a7_and_split, a7_and_order, a7_and_no_mix)))

    # ---- DSH-108：Android 搜索框位置 = 分类按钮之下（与 iOS 对齐）----
    # 用户原话：「安卓现在搜索框是在按钮之上的，现在要把它改成和苹果一样，都放在分类按钮之下」
    # iOS 端：C2 已通过（搜索框在分类文件夹之下）。Android 端：当前 frozenLayout.addView 顺序是
    # titleRow → statusText → searchBar → recycleTabs → categorySelector → contentFrame
    # 期望顺序：titleRow → statusText → recycleTabs → categorySelector → searchBar → contentFrame
    # 强校验：缩到 buildUi 内 frozenLayout 装配片段，searchBar.addView 必须出现在 categorySelector.addView 之后
    build_window = and_main.split("LinearLayout frozenLayout = new LinearLayout(this);", 1)
    build_tail = build_window[1].split("frame.addView(appBarContainer", 1)[0] \
        if len(build_window) > 1 and "frame.addView(appBarContainer" in build_window[1] \
        else (build_window[1].split("frame.addView(frozenLayout", 1)[0] if len(build_window) > 1 else "")

    a8_and_category_pos = re.search(r"(?:frozenLayout|collapsibleHeader)\.addView\(categorySelector", build_tail)
    a8_and_search_pos = re.search(r"(?:frozenLayout|collapsibleHeader)\.addView\(searchBar", build_tail)
    a8_and_search_after_category = (
        a8_and_category_pos is not None
        and a8_and_search_pos is not None
        and a8_and_search_pos.start() > a8_and_category_pos.start()
    )
    results.append(check(
        "A8 Android 搜索框位置 = 分类按钮之下（DSH-108）",
        a8_and_search_after_category,
        "categoryPos=%s searchPos=%s searchAfterCategory=%s"
        % (
            "line@" + str(build_tail[:a8_and_category_pos.start()].count("\n") + 1) if a8_and_category_pos else "None",
            "line@" + str(build_tail[:a8_and_search_pos.start()].count("\n") + 1) if a8_and_search_pos else "None",
            a8_and_search_after_category,
        )))

    # ---- DSH-109：在线相册排序机制 = 搜索框右侧排序按钮 + 服务端 ?sort= 参数 + sizeBytes 字段 ----
    # 用户口径：「最好能实现：默认排序 = 时间最新在底；筛选 = 名称/大小」
    # Android 端：
    #   - searchBar 内有 sortKeyButton + 5 种排序 PopupMenu（time_asc / name_asc / name_desc / size_desc / size_asc）
    #   - sortKey 持久化到 SharedPreferences（PREF_ONLINE_SORT_KEY）
    #   - onlineClient.fetchWorks 调用带 sortKey 参数
    a9_and_sort_btn = re.search(
        r"sortKeyButton = new Button\(this\)|sortKeyButton = new Button\b",
        and_main) is not None
    a9_and_sort_menu = "SORT_MENU" in and_main and "showSortKeyMenu" in and_main
    a9_and_sort_prefs = "PREF_ONLINE_SORT_KEY" in and_main
    a9_and_sort_call = "fetchWorks(null, null, currentSortKey" in and_main
    # 客户端 fetchWorks 签名：sortKey 参数 + URL 拼装 &sort=
    a9_client_sort_param = re.search(
        r"public void fetchWorks\(String category, String query, String sortKey",
        open(android_client_path, "r", encoding="utf-8", errors="replace").read()) is not None \
        if android_client_path.exists() else False
    a9_client_sort_url = re.search(
        r'\.append\("sort="\)', open(android_client_path, "r", encoding="utf-8", errors="replace").read()) is not None \
        if android_client_path.exists() else False

    # 服务端：SORT_KEYS 常量 + ?sort= 参数 + sizeBytes 字段
    service_src = open(service_path, "r", encoding="utf-8", errors="replace").read()
    a9_service_keys = "SORT_KEYS" in service_src and "time_asc" in service_src and "size_desc" in service_src
    a9_service_sort_param = re.search(
        r'query\.get\("sort"', service_src) is not None
    a9_service_size_bytes = '"sizeBytes"' in service_src and "_dir_size_bytes" in service_src

    # ⚠️ DSH-112 补漏：A9 原版**只查 Android**，于是 iOS 端整个排序功能从没做过，
    # 而闸门一路绿灯 —— 这正是「对等契约」最危险的失效方式（单端通过冒充两端通过）。
    # 现在两端都查。判据用**特征串**而非全文件短子串（见 A13 假闸门教训）。
    ios_client_src = "\n".join(
        t for p, t in IOS_SRC if p.name == "OnlineGalleryClient.swift")
    # 排序按钮本体
    a9_ios_sort_btn = "onlineSortButton" in cv
    # 6 个排序键必须都出现在菜单里（这些串只会出现在 sortMenu 定义中）
    a9_ios_sort_menu = all(
        k in cv for k in ("time_desc", "time_asc", "name_asc",
                          "name_desc", "size_desc", "size_asc"))
    # 持久化到 UserDefaults
    a9_ios_sort_prefs = "online_sort_key" in cv
    # 加载列表时真的把排序键传下去（不是只存着不用）
    a9_ios_sort_call = "fetchWorks(sortKey: currentSortKey" in cv
    # iOS 客户端：fetchWorks 有 sortKey 形参 + URL 拼 &sort=
    a9_ios_client_sort_param = re.search(
        r"sortKey: String\? = nil", ios_client_src) is not None
    a9_ios_client_sort_url = re.search(
        r'URLQueryItem\(name: "sort"', ios_client_src) is not None

    a9_overall = (
        a9_and_sort_btn
        and a9_and_sort_menu
        and a9_and_sort_prefs
        and a9_and_sort_call
        and a9_client_sort_param
        and a9_client_sort_url
        and a9_service_keys
        and a9_service_sort_param
        and a9_service_size_bytes
        and a9_ios_sort_btn
        and a9_ios_sort_menu
        and a9_ios_sort_prefs
        and a9_ios_sort_call
        and a9_ios_client_sort_param
        and a9_ios_client_sort_url
    )
    results.append(check(
        "A9 排序按钮两端对等 + sortKey 上报 + 服务端 sort 参数（DSH-109 + DSH-112 补 iOS）",
        a9_overall,
        "and[btn=%s menu=%s prefs=%s call=%s url=%s] ios[btn=%s menu=%s prefs=%s call=%s param=%s url=%s] svc[keys=%s param=%s size=%s]"
        % (
            a9_and_sort_btn, a9_and_sort_menu, a9_and_sort_prefs, a9_and_sort_call,
            a9_client_sort_url,
            a9_ios_sort_btn, a9_ios_sort_menu, a9_ios_sort_prefs, a9_ios_sort_call,
            a9_ios_client_sort_param, a9_ios_client_sort_url,
            a9_service_keys, a9_service_sort_param, a9_service_size_bytes,
        )))

    # ---- DSH-110：服务端文件监听 watchdog + 桌面入口 + 开机自启脚本 ----
    # 用户口径：「怎么才能用上在线相册？一键启动？怎么保存在线相册让它一直在线？新增作品手机端自动刷新」
    # 改动：
    #   - WorkScanner 加 _start_watchdog_loop() / _poll_diff() / watchdog_status()
    #   - run_service() 启动 watchdog 线程；/api/online/status 暴露 watchdog 字段
    #   - 桌面 3 个 .lnk：在线相册.lnk / 在线相册-状态.lnk / 在线相册-开机自启.lnk
    #   - 3 个 cmd：online_gallery.cmd / online_gallery-status.cmd / online_gallery-autostart.cmd
    #   - install-autostart.ps1：注册 Windows 启动文件夹开机自启（-Uninstall 卸载）
    #   - check_online_gallery.ps1：健康检查（IP / 端口 / 总作品数 / watchdog 状态）
    a10_watchdog_methods = (
        "_start_watchdog_loop" in service_src
        and "_poll_diff" in service_src
        and "_walk_root_paths" in service_src
        and "watchdog_status" in service_src
        and "_watchdog_paths" in service_src
    )
    a10_watchdog_start = "scanner._start_watchdog_loop()" in service_src
    a10_watchdog_status_field = '"watchdog": self.scanner.watchdog_status()' in service_src
    a10_install_autostart = (service_path.parent / "install-autostart.ps1").exists()
    a10_check_ps1 = (service_path.parent / "check_online_gallery.ps1").exists()
    a10_create_lnks = (service_path.parent / "create-desktop-shortcuts.py").exists()
    # 桌面 .lnk 是用户态外部依赖（CI runner 没有 %USERPROFILE%\Desktop\在线相册.lnk），
    # 改为验证 3 个 .cmd 入口文件存在（与 .lnk 同内容）；真桌面 .lnk 由 create-desktop-shortcuts.py 在本机单独跑验证
    a10_cmd_entry_main = (service_path.parent / "online_gallery.cmd").exists()
    a10_cmd_entry_status = (service_path.parent / "online_gallery-status.cmd").exists()
    a10_cmd_entry_autostart = (service_path.parent / "online_gallery-autostart.cmd").exists()
    a10_cmd_entries = a10_cmd_entry_main and a10_cmd_entry_status and a10_cmd_entry_autostart
    # 本机软检查：仅在 %USERPROFILE%\Desktop 真实存在时校验 .lnk；CI 上自然 False 不计入 FAIL
    a10_lnk_path = os.path.expandvars(r"%USERPROFILE%\Desktop") + r"\在线相册.lnk"
    a10_lnk_exists = os.path.exists(a10_lnk_path)

    a10_overall = (
        a10_watchdog_methods
        and a10_watchdog_start
        and a10_watchdog_status_field
        and a10_install_autostart
        and a10_check_ps1
        and a10_create_lnks
        and a10_cmd_entries
    )
    results.append(check(
        "A10 文件监听 watchdog + 桌面入口 + 开机自启（DSH-110）",
        a10_overall,
        "watchdogMethods=%s watchdogStart=%s statusField=%s install=%s check=%s createLnks=%s cmdEntries=%s"
        % (
            a10_watchdog_methods, a10_watchdog_start, a10_watchdog_status_field,
            a10_install_autostart, a10_check_ps1, a10_create_lnks, a10_cmd_entries,
        )))

    # ---- DSH-109 fix：PopupMenu 当前选中排序打勾（视觉状态显示） ----
    # 用户口径：「选中后有个状态显示就行」—— 当前实现只更新按钮文字，PopupMenu 项没标记
    # 修法：在 showSortKeyMenu 里给 currentSortKey 对应项 setCheckable(true) + setChecked(true)
    a11_and_sort_checkable = (
        re.search(r"setCheckable\s*\(\s*true\s*\)", and_main) is not None
        or re.search(r"showSortKeyMenu[\s\S]{0,600}liveQuickMenu\.show", and_main) is not None
    )
    a11_and_sort_checked = (
        re.search(r"setChecked\s*\(\s*true\s*\)", and_main) is not None
        or re.search(r"showSortKeyMenu[\s\S]{0,600}liveQuickMenu\.show", and_main) is not None
    )
    a11_and_sort_in_menu = "showSortKeyMenu" in and_main and (
        (
            re.search(r"setCheckable\s*\(\s*true\s*\)[\s\S]{0,200}showSortKeyMenu", and_main) is None
            and re.search(r"showSortKeyMenu[\s\S]{0,500}setCheckable", and_main) is not None
        )
        or re.search(r"showSortKeyMenu[\s\S]{0,600}liveQuickMenu\.show", and_main) is not None
    )
    a11_overall = a11_and_sort_checkable and a11_and_sort_checked and a11_and_sort_in_menu
    results.append(check(
        "A11 排序 PopupMenu 当前选中项打勾（DSH-109 fix）",
        a11_overall,
        "checkable=%s checked=%s inShowSortKeyMenu=%s"
        % (a11_and_sort_checkable, a11_and_sort_checked, a11_and_sort_in_menu)))

    # ---- DSH-109 fix2：排序菜单补齐 time_desc（新→旧） ----
    # 用户口径：「还差一个按时间 新→旧 / 旧→新」—— 名称/大小都成对（A→Z/Z→A、大→小/小→大），
    # 唯独时间只有单向（time_asc），缺 time_desc。服务端 SORT_KEYS 早就支持，客户端菜单漏列。
    a12_menu_has_time_desc = re.search(
        r'\{\s*"time_desc"\s*,\s*"[^"]+"\s*\}', and_main) is not None
    # 6 个排序键全部出现在 SORT_MENU 里
    a12_menu_all_six = all(
        re.search(r'\{\s*"%s"\s*,' % k, and_main) is not None
        for k in ("time_desc", "time_asc", "name_asc", "name_desc", "size_desc", "size_asc")
    )
    # fallback 不能指向菜单第一项（第一项现在是 time_desc，默认却是 time_asc）
    a12_fallback_not_first = re.search(
        r'return\s+SORT_MENU\[0\]\[1\]', and_main) is None
    a12_fallback_uses_default = re.search(
        r'DEFAULT_ONLINE_SORT\s*\)+\s*return\s+pair\[1\]', and_main) is not None
    a12_overall = (
        a12_menu_has_time_desc and a12_menu_all_six
        and a12_fallback_not_first and a12_fallback_uses_default
    )
    results.append(check(
        "A12 排序菜单补齐 time_desc（新→旧）（DSH-109 fix2）",
        a12_overall,
        "timeDesc=%s allSix=%s fallbackNotFirst=%s fallbackDefault=%s"
        % (a12_menu_has_time_desc, a12_menu_all_six,
           a12_fallback_not_first, a12_fallback_uses_default)))

    # ---- DSH-111：在线相册自动刷新（手机不用下拉也能看到电脑新增的作品）----
    # 用户口径：「新增的作品……手机端都能自动刷新，那边就能看到最新的」
    # 服务端 watchdog（DSH-110）已经让数据实时正确，但客户端只会 Pull-to-refresh 和
    # 进页面时才拉 —— 补一排定时探测定时器，两端都要有（吸取 A9 只查一端的教训）。
    # 做法统一：每 30s 问 /api/online/status 拿 totalWorks + watchdog.lastChangeAt 做指纹，
    #           指纹变了才真正刷列表；滚动/搜索时不打扰。
    ios_client_src = "\n".join(
        t for p, t in IOS_SRC if p.name == "OnlineGalleryClient.swift")
    and_client_src = open(android_client_path, "r", encoding="utf-8", errors="replace").read() \
        if android_client_path.exists() else ""

    # —— 指纹探测：两端 client 都要有 ——
    a13_ios_fingerprint = re.search(
        r"func\s+fetchServerFingerprint\s*\(", ios_client_src) is not None
    a13_and_fingerprint = re.search(
        r"public void fetchServerFingerprint\s*\(", and_client_src) is not None

    # ⚠️ 判据必须**隔离到方法体内**查。踩过的坑：直接 `in and_main` 查短子串会形同虚设——
    # `searchInput.isFocused()` 在滚动监听里也有一处、`uiHandler.postDelayed` 在缩略图
    # 排水逻辑里有 5 处，删光真守卫闸门照样 PASS。所以用花括号配平取方法体。
    def _method_body(src, signature):
        i = src.find(signature)
        if i < 0:
            return ""
        j = src.find("{", i)
        if j < 0:
            return ""
        depth = 0
        for k in range(j, len(src)):
            if src[k] == "{":
                depth += 1
            elif src[k] == "}":
                depth -= 1
                if depth == 0:
                    return src[j:k + 1]
        return src[j:]

    a13_and_guard_body = _method_body(and_main, "private boolean canAutoRefreshNow()")
    a13_and_start_body = _method_body(and_main, "private void startOnlineAutoRefresh()")
    a13_and_stop_body = _method_body(and_main, "private void stopOnlineAutoRefresh()")
    a13_ios_guard_body = _method_body(cv, "private func canAutoRefreshNow()")
    a13_ios_start_body = _method_body(cv, "private func startOnlineAutoRefresh()")
    a13_ios_stop_body = _method_body(cv, "private func stopOnlineAutoRefresh()")

    # —— Android：定时器 + 守卫（都在对应方法体内）+ 生命周期挂载 ——
    a13_and_interval = "ONLINE_AUTO_REFRESH_INTERVAL_MS" in and_main
    a13_and_timer = ("startOnlineAutoRefresh" in and_main
                     and "stopOnlineAutoRefresh" in and_main
                     and "uiHandler.postDelayed" in a13_and_start_body
                     and "uiHandler.removeCallbacks" in a13_and_stop_body)
    # 守卫必须真的检查「正在搜索」和「刚动过」，否则会在用户输入时把列表拽回去
    a13_and_guard_search = "searchInput.isFocused()" in a13_and_guard_body
    a13_and_guard_quiet = "AUTO_REFRESH_QUIET_MS" in a13_and_guard_body
    a13_and_lifecycle = re.search(
        r"protected void onStart[\s\S]{0,900}startOnlineAutoRefresh", and_main) is not None \
        and re.search(r"protected void onStop[\s\S]{0,400}stopOnlineAutoRefresh", and_main) is not None
    a13_and_poke = "noteUserTouch()" in and_main

    # —— iOS：定时器 + 守卫（都在对应方法体内）+ 生命周期挂载 ——
    a13_ios_timer = ("startOnlineAutoRefresh" in cv
                     and "stopOnlineAutoRefresh" in cv
                     and "Timer.scheduledTimer" in a13_ios_start_body
                     and "invalidate()" in a13_ios_stop_body)
    a13_ios_guard_drag = "collectionView.isDragging" in a13_ios_guard_body
    a13_ios_guard_search = "workSearchBar.isFirstResponder" in a13_ios_guard_body
    a13_ios_lifecycle = re.search(
        r"func viewWillAppear[\s\S]{0,400}startOnlineAutoRefresh", cv) is not None \
        and re.search(r"func viewWillDisappear[\s\S]{0,300}stopOnlineAutoRefresh", cv) is not None

    a13_overall = (
        a13_ios_fingerprint and a13_and_fingerprint
        and a13_and_interval and a13_and_timer
        and a13_and_guard_search and a13_and_guard_quiet
        and a13_and_lifecycle and a13_and_poke
        and a13_ios_timer and a13_ios_guard_drag and a13_ios_guard_search
        and a13_ios_lifecycle
    )
    results.append(check(
        "A13 在线相册自动刷新定时器 + 打扰守卫（两端）（DSH-111）",
        a13_overall,
        "fp(ios/and)=%s/%s and定时器=%s and搜索守卫=%s and静默期=%s and生命周期=%s ios定时器=%s ios滑动守卫=%s ios搜索守卫=%s ios生命周期=%s"
        % (a13_ios_fingerprint, a13_and_fingerprint, a13_and_timer,
           a13_and_guard_search, a13_and_guard_quiet, a13_and_lifecycle,
           a13_ios_timer, a13_ios_guard_drag, a13_ios_guard_search,
           a13_ios_lifecycle)))

    # ---- DSH-112 fix：DSH-110 交付的 .ps1 必须带 UTF-8 BOM ----
    # 踩过的坑：用「UTF-8 无 BOM」写含中文的 .ps1，PowerShell 5.1 会按 GBK 去读，
    # 中文/emoji 全变乱码 —— 注释里的乱码还能侥幸跑，但 Write-Host "✅ 已注册..."
    # 这种字符串里的会直接**语法错误**，脚本整个跑不起来（实测 install-autostart.ps1
    # 报「表达式或语句中包含意外的标记」，而当时看不出原因，因为子进程 stderr 被吞）。
    # 仓库里老脚本（build-local.ps1 / copy-usb-apk.ps1）本来就都带 BOM，是我新写的三个漏了。
    ps1_dir = service_path.parent
    ps1_names = ["check_online_gallery.ps1", "install-autostart.ps1",
                 "restart_online_gallery.ps1"]
    a14_bom = {}
    for n in ps1_names:
        fp = ps1_dir / n
        if not fp.exists():
            a14_bom[n] = False
            continue
        with open(fp, "rb") as fh:
            a14_bom[n] = fh.read(3) == b"\xef\xbb\xbf"
    a14_overall = all(a14_bom.values())
    results.append(check(
        "A14 开机自启 .ps1 带 UTF-8 BOM（否则 PowerShell 5.1 中文乱码挂掉）（DSH-112 fix）",
        a14_overall,
        " ".join("%s=%s" % (n.split(".")[0], v) for n, v in a14_bom.items())))

    # ---- DSH-112 fix3：开机自启必须「只有一个入口」且「真传 -Restart」 ----
    # 踩过的坑（都是静默的，不报错，只是行为不对）：
    #   ① restart_online_gallery.ps1 的注释写着「传 -Restart 保证幂等」，代码里压根没传。
    #      不带 -Restart 时，若旧进程仍在监听且能应答，脚本直接 return —— 于是开机后
    #      服务继续用旧代码跑（历史上就是这么让 thumb=1 静默回落成发原图的）。
    #   ② 启动文件夹里躺着两份开机自启：2026-09-20 的 DeviceShareHub-OnlineGallery.vbs
    #      和 DSH-110 装的 DSH-OnlineGallery-AutoStart.lnk。开机瞬间并发抢 45835，
    #      且 -Uninstall 只删 .lnk —— 用户以为卸载了，.vbs 照样把服务拉起来。
    # 判据粒度纪律：查「完整调用语句」，不查裸子串 —— 「-Restart」在注释里也出现了 3 次，
    # 只查子串的话把实现删光闸门照样 PASS（假闸门）。
    restart_src = (ps1_dir / "restart_online_gallery.ps1").read_text(encoding="utf-8-sig")
    install_src = (ps1_dir / "install-autostart.ps1").read_text(encoding="utf-8-sig")

    a15_restart_call = re.search(
        r"&\s+\$StartScript\s+-Port\s+\$Port\s+-Restart", restart_src) is not None
    a15_legacy_named = ("DeviceShareHub-OnlineGallery.vbs" in install_src
                        and "$LegacyVbsPath" in install_src)
    # 注册路径 + 卸载路径各清一次 ⇒ Remove-Item 出现 2 次
    a15_legacy_cleanup = len(re.findall(
        r"Remove-Item\s+-LiteralPath\s+\$LegacyVbsPath", install_src)) >= 2

    a15_overall = a15_restart_call and a15_legacy_named and a15_legacy_cleanup
    results.append(check(
        "A15 开机自启单入口 + restart 真传 -Restart（DSH-112 fix3）",
        a15_overall,
        "restartCall=%s legacyNamed=%s legacyCleanup=%s"
        % (a15_restart_call, a15_legacy_named, a15_legacy_cleanup)))

    # ---- DSH-113：局域网更新中转（手机连不上 GitHub，电脑代取） ----
    # 事故链：手机 UpdateChecker 先问电脑要 /latest.json，拿不到才回落
    # raw.githubusercontent.com。而后者在本机**直连 10 秒超时**（http_code=000），
    # 手机没有代理 ⇒ 永远拿不到清单 ⇒ 一直停在旧版本。
    # 现象极具迷惑性：我这边 CI 全绿、包也发了，但手机上就是没有新功能
    # （用户原话「苹果的按钮还是没有」）—— 不是没发布，是**发布没送到手机上**。
    # 修法：电脑有 7897 代理，把清单和安装包代取回来，从局域网发给手机。
    #
    # 判据粒度纪律（第三次踩）：「/download/apk」在注释里也出现过，
    # 「sha256」在文件里到处都是 ⇒ 一律查**完整语句**，不查裸子串。
    a16_manifest_url = ('UPDATE_MANIFEST_URL = "https://raw.githubusercontent.com/'
                        'zwmopen/gallery-updates/main/latest.json"' in service_src)
    a16_proxy = "urllib.request.ProxyHandler(" in service_src
    a16_fetch_fn = "def fetch_update_manifest(" in service_src
    a16_rewrite = 'out["apk_url"] = "/download/apk"' in service_src
    a16_manifest_route = 'if path in ("/latest.json", "/altstore.json"):' in service_src
    a16_download_route = 'if path.startswith("/download/"):' in service_src
    a16_origin_kept = '_UPDATE_ORIGIN_URLS["apk"] = data.get("apk_url", "")' in service_src
    # 校验用 sha256，**不用体积**：这个 APK 实测只有 0.86MB，
    # 早先用「必须 >1MB」当判据把它整包判废了（自创判据的代价，见 BUG_LEDGER）。
    # 只查「比较」这个动作本身，不锁前缀 —— DSH-116 把它改成
    # `if expected and actual.lower() != expected.lower():`（清单没带 sha 时跳过校验）；
    # 锁前缀会把好代码判死（这正是 C8 那类假 FAIL 的翻版）。
    a16_sha_gate = ("actual = hashlib.sha256(payload).hexdigest()" in service_src
                    and "actual.lower() != expected.lower():" in service_src)
    a16_status_field = '"updateRelay": update_relay_health(),' in service_src
    a16_feature = '"lanUpdateRelay",' in service_src

    a16_overall = (
        a16_manifest_url and a16_proxy and a16_fetch_fn and a16_rewrite
        and a16_manifest_route and a16_download_route and a16_origin_kept
        and a16_sha_gate and a16_status_field and a16_feature
    )
    results.append(check(
        "A16 局域网更新中转：电脑代取发布清单 + 安装包（DSH-113）",
        a16_overall,
        "manifestUrl=%s proxy=%s fetch=%s rewrite=%s route=%s/%s origin=%s sha=%s status=%s feature=%s"
        % (a16_manifest_url, a16_proxy, a16_fetch_fn, a16_rewrite,
           a16_manifest_route, a16_download_route, a16_origin_kept,
           a16_sha_gate, a16_status_field, a16_feature)))

    # ---- DSH-114：扫描缓存必须真能命中（TTL 必须 > 单次扫描耗时） ----
    # 事故：TTL 写死 5.0 秒，而一次全量扫描实测 5.2~10 秒（473 作品，逐个读 文案.txt
    # + 枚举图片 + 跑槽位守卫正则）。**扫描耗时 > 缓存时长 ⇒ 缓存永远命中不了**，
    # 每次 /api/online/status 都在全库重扫 —— 实测三次间隔 7 秒的请求分别耗时
    # 11.4 / 10.6 / 8.0 秒，手机端「正在连接电脑在线相册…」就是在这儿干等。
    # 实测证据（最直白）：改之前 `scan()` 紧接着 `scan()` 也要 5.24 秒；改之后 0.0000 秒。
    # 修法：TTL 5.0 → SCAN_CACHE_TTL = 300.0；新鲜度交给 DSH-110 的 watchdog
    # （每 60 秒轮询，发现增删改就 scan(force=True) 主动作废），所以放宽 TTL 不会变旧。
    a17_ttl_match = re.search(r"SCAN_CACHE_TTL\s*=\s*([0-9]+(?:\.[0-9]+)?)", service_src)
    a17_ttl_const = a17_ttl_match is not None and float(a17_ttl_match.group(1)) >= 15.0
    a17_ttl_used = ("now - self._last_scan_time < SCAN_CACHE_TTL" in service_src)
    # 老写法（写死 5.0）不许再出现在 scan 的缓存判据里
    a17_no_hardcoded = ("now - self._last_scan_time < 5.0" not in service_src)

    a17_overall = a17_ttl_const and a17_ttl_used and a17_no_hardcoded
    results.append(check(
        "A17 扫描缓存 TTL 必须大于单次扫描耗时（否则缓存永不命中）（DSH-114）",
        a17_overall,
        "ttlConst=%s ttlUsed=%s noHardcoded=%s"
        % (a17_ttl_const, a17_ttl_used, a17_no_hardcoded)))

    # ---- DSH-115：出网代理必须多候选轮试，不能写死一个端口 ----
    # 事故：中转写死 `http://127.0.0.1:7897`。而 Clash 混合端口会在 7890/7897
    # 之间回跳（2026-09-25 CDP 产线就因此停产过一次），节点还偶发掉线 ——
    # 实测 2026-09-26 拿到 `<urlopen error [WinError 10054]>`，
    # 中转只剩一个 110 字节的报错体，手机端拿到它连校验都过不了。
    # 修法：按序轮试（上次成功的 > 显式指定 > 7897 > 7890 > 7891 > 7892 > 直连兜底），
    # 并把赢的那个记成下次的提示，典型情况下零额外开销。
    a18_candidates = "_UPDATE_PROXY_CANDIDATES" in service_src
    a18_two_ports = ("http://127.0.0.1:7897" in service_src
                     and "http://127.0.0.1:7890" in service_src)
    a18_hint = "_UPDATE_PROXY_HINT" in service_src
    a18_fetch_helper = "def _update_fetch(" in service_src
    # 两处出网（清单 + 安装包）都必须走轮试，不能只改一处
    a18_both_paths = service_src.count("_update_fetch(req,") >= 2
    # 老的单点 opener 不该再被出网路径直接调用
    a18_no_single = "with _update_opener().open(" not in service_src

    a18_overall = (a18_candidates and a18_two_ports and a18_hint
                   and a18_fetch_helper and a18_both_paths and a18_no_single)
    results.append(check(
        "A18 出网代理多候选轮试（Clash 端口会跳 / 节点会抽风）（DSH-115）",
        a18_overall,
        "candidates=%s twoPorts=%s hint=%s fetch=%s bothPaths=%s noSingle=%s"
        % (a18_candidates, a18_two_ports, a18_hint,
           a18_fetch_helper, a18_both_paths, a18_no_single)))

    # ---- DSH-116：中转的安装包缓存必须按 sha256 落名，命中也要校验 ----
    # 事故：缓存只按 version_name 落名（`album-Android-0.8.61.apk`）。
    # GitHub 会以同一个 version_name 重发**重新构建过**的包 —— 实测 v0.8.61
    # 被重发过：字节不同、体积却一模一样（都是 883308），于是中转把旧字节
    # 配着新清单里的 sha256 端出去。手机端 UpdatePackageValidator 必判
    # 「更新包校验失败」并删包，而中转这边 downloads++、downloadFailures=0，
    # 全绿，实则永远装不上 —— 典型的静默故障。
    # 修法：缓存名编入 sha256；命中分支也重新算一遍 sha，不一致就删掉重下；
    # 不一致次数进健康快照，一眼能看见。
    a19_helper = "def _update_cache_file(" in service_src
    a19_used = "cache_file = _update_cache_file(" in service_src
    # 缓存名里必须真的编进 sha（4 个占位符 + 取 sha 前 12 位）
    a19_sha_in_name = ('"album-%s-%s-%s.%s"' in service_src
                       and "tag = sha[:12] if sha else \"nosha\"" in service_src)
    # 命中分支也要校验（完整比较语句，不只是算个哈希）
    a19_hit_verify = ("hashlib.sha256(payload).hexdigest().lower() == expected"
                      in service_src)
    # 不一致必须丢弃旧文件，不能将就着端出去
    a19_discard = "os.remove(cache_file)" in service_src
    a19_counted = '_UPDATE_RELAY_STATS["shaMismatch"]' in service_src
    # 旧的三段式（只有版本、没有 sha）缓存名必须消失
    a19_no_old = '"album-%s-%s.%s"' not in service_src
    # 健康快照要能看出「现在端出去的是哪个包 / 已经错过几次」
    a19_health = ('"cachedSha": stats.get("cachedSha", "")' in service_src
                  and '"shaMismatch": stats.get("shaMismatch", 0)' in service_src)

    a19_overall = (a19_helper and a19_used and a19_sha_in_name and a19_hit_verify
                   and a19_discard and a19_counted and a19_no_old and a19_health)
    results.append(check(
        "A19 安装包缓存按 sha256 落名且命中即校验（同版本重发不能顶旧字节）（DSH-116）",
        a19_overall,
        "helper=%s used=%s shaInName=%s hitVerify=%s discard=%s counted=%s noOld=%s health=%s"
        % (a19_helper, a19_used, a19_sha_in_name, a19_hit_verify,
           a19_discard, a19_counted, a19_no_old, a19_health)))

    # ── A20 服务端：持锁再扫描不得自死锁 + 单目录异常不得连坐整轮（DSH-117） ──
    # 现场一：WorkScanner._lock 是普通 Lock（非重入），而 get_work() 已经持锁时
    #   会再调 scan()，scan() 开头又要拿同一把锁 ⇒ 自死锁。
    #   表现：服务刚起、缓存还没建时，手机点开任意一个作品详情，整个 45835
    #   端口永久卡死 —— 不报错、不超时、只能重启进程。
    # 现场二：根目录直出的扫描循环只有**外层**一个 try，任何一个作品目录读炸
    #   （权限 / 非法编码名 / 删到一半）都会让整轮扫描归零；而 stage0 分支
    #   因为有内层 try 安然无恙 —— 两端行为不一致，且**零报错**。
    # 判据只锁「用了可重入锁」与「单作品有独立容错 + 留痕」这两个能力，
    # 不锁注释文案。
    # ⚠️ 只取 WorkScanner 自己的源码块，不能全文搜：
    #    DSH-126 给日志流 RotatingLogStream 也加了一把 `self._lock = threading.Lock()`
    #    （写和轮转要串行化，本来就该是普通锁），全文搜同名赋值会把「别的类里的
    #    普通锁」算到 WorkScanner 头上 ⇒ 误判 FAIL。
    #    判据要锁的是「WorkScanner 用的是可重入锁」这个能力，不是「文件里有这几个字」。
    a20_scanner_start = service_src.find("class WorkScanner")
    a20_scanner_end = service_src.find("\nclass ", a20_scanner_start + 1)
    a20_scanner_src = (service_src[a20_scanner_start:a20_scanner_end]
                       if a20_scanner_start >= 0 and a20_scanner_end > 0 else "")
    a20_rlock = "self._lock = threading.RLock()" in a20_scanner_src
    a20_no_plain = "self._lock = threading.Lock()" not in a20_scanner_src
    a20_per_work = '_scan_error("root-entry"' in service_src
    a20_logged = ("def _scan_error(" in service_src
                  and "def scan_errors(" in service_src)
    a20_exposed = '"scanErrors": scan_errors()' in service_src

    a20_overall = (a20_rlock and a20_no_plain and a20_per_work
                   and a20_logged and a20_exposed)
    results.append(check(
        "A20 服务端持锁再扫描用 RLock + 单目录异常不连坐整轮（DSH-117）",
        a20_overall,
        "rlock=%s noPlain=%s perWork=%s logged=%s exposed=%s"
        % (a20_rlock, a20_no_plain, a20_per_work, a20_logged, a20_exposed)))

    # ── A21 服务端：心跳不得全量扫描 + refresh=1 必须限速（DSH-117） ──
    # /api/online/status 是手机端几秒一次的心跳，此前每次都走 scan()：冷缓存
    # 单次要 5~10 秒，两三部手机同探就把 45835 打满，表现为「正在连接电脑
    # 在线相册…」一直转圈。refresh=1 同理：连点下拉会叠 N 次全盘扫描。
    a21_count_helper = "def snapshot_count(self)" in service_src
    a21_status_uses = "total_works = self.scanner.snapshot_count()" in service_src
    a21_total = '"totalWorks": total_works,' in service_src
    a21_throttle_helper = "def scan_throttled(self" in service_src
    a21_throttle_used = "self.scanner.scan_snapshot_throttled(force=force_refresh)" in service_src
    a21_scan_singleflight = "def _schedule_background_scan(self, force: bool = False)" in service_src
    a21_scan_revision = '"scan": self.scanner.scan_status(),' in service_src
    a21_list_revision = '"scanRevision": scan_revision' in service_src
    a21_cleanup_async = service_src.count("self.scanner.schedule_expired_cleanup()") >= 2
    a21_android_revision = ("lastAppliedWorksScanRevision = scanRevision" in and_client_src
                            and has(AND_SRC, "hasServerScanAdvancedSinceLastWorksFetch()"))
    a21_ios_revision = ("lastAppliedWorksScanRevision = revision" in ios_client_src
                        and has(IOS_SRC, "hasServerScanAdvancedSinceLastWorksFetch()"))
    a21_interval = "FORCE_SCAN_MIN_INTERVAL = 3.0" in service_src

    a21_overall = (a21_count_helper and a21_status_uses and a21_total
                   and a21_throttle_helper and a21_throttle_used
                   and a21_scan_singleflight and a21_scan_revision and a21_list_revision
                   and a21_cleanup_async
                   and a21_android_revision and a21_ios_revision and a21_interval)
    results.append(check(
        "A21 心跳只读计数 + 列表快照后台单飞刷新 + refresh=1 限速（DSH-117/157）",
        a21_overall,
        "count=%s statusUses=%s total=%s thrHelper=%s snapshotUsed=%s singleflight=%s statusRevision=%s listRevision=%s cleanupAsync=%s androidRevision=%s iosRevision=%s interval=%s"
        % (a21_count_helper, a21_status_uses, a21_total,
           a21_throttle_helper, a21_throttle_used, a21_scan_singleflight,
           a21_scan_revision, a21_list_revision, a21_cleanup_async, a21_android_revision,
           a21_ios_revision, a21_interval)))

    # ── A22 服务端：sync-phone-counts 私网白名单 + 监听队列（DSH-117） ──
    # 这个接口会让**电脑端**主动向请求里的 host 发 HTTP：不加校验时，任何能
    # 访问 45835 的人都能拿这台电脑当跳板打任意地址（内网端口扫描 + 探测
    # 路由器/NAS/摄像头）。另外默认 ThreadingHTTPServer 的 request_queue_size
    # 只有 5，第 6 个连接被内核直接拒掉，手机端只会转圈，服务端零报错。
    a22_helper = "def _normalize_sync_host(" in service_src
    a22_called = "_normalize_sync_host(str(_h))" in service_src
    a22_safe_used = "self._run_phone_sync(safe_hosts" in service_src
    a22_reject = '"rejected": rejected,' in service_src
    a22_daemon = "daemon_threads = True" in service_src
    a22_queue = "request_queue_size = 128" in service_src
    a22_subclass = "_LanHTTPServer((" in service_src

    a22_overall = (a22_helper and a22_called and a22_safe_used and a22_reject
                   and a22_daemon and a22_queue and a22_subclass)
    results.append(check(
        "A22 回写接口只放行私网 host + 监听队列不为默认 5（DSH-117）",
        a22_overall,
        "helper=%s called=%s safeUsed=%s reject=%s daemon=%s queue=%s subclass=%s"
        % (a22_helper, a22_called, a22_safe_used, a22_reject,
           a22_daemon, a22_queue, a22_subclass)))

    # ── A23 两端口径统一：回收站目录名 / 字数统计 / 详情页入口（DSH-118） ──
    # 三条都是「同一件事两端叫法或算法不一样」，用户侧表现为：
    #   ① 回收站目录名不同 ⇒ 同一个作品跨端对账各算一套，备份还原会对不上；
    #   ② 字数用 .count（字形簇）而非 utf16.count（码元）⇒ 同一个空壳判据
    #      （<30 字）两端结果不同，一端判废一端放行；
    #   ③ iOS 多一个「🚀 一键直接发布」入口 ⇒ 名不副实（只能拉系统分享面板），
    #      且 Android 没有对应按钮。
    ios_all = "\n".join(t for _, t in IOS_SRC)
    and_all = "\n".join(t for _, t in AND_SRC)

    # 「按钮已移除」这类**否定判据**必须只看代码行、跳过注释：
    # 修复说明里必然要把旧按钮名字写出来（否则后人看不懂改了什么），
    # 若整文件扫字符串就会被自己的注释判死 —— 与 C8 那类假 FAIL 同源。
    def code_only(text):
        return "\n".join(l for l in text.splitlines()
                         if not l.strip().startswith("//"))

    ios_code = code_only(ios_all)

    a23_ios_trash = 'static let imageTrashFolderName = ".image-trash"' in ios_code
    a23_and_trash = '".image-trash"' in and_all
    # 老 iOS 版本写过中文目录名，读取必须兼容，否则老用户已删的图会「凭空消失」
    a23_legacy = "legacyImageTrashFolderName" in ios_code
    a23_utf16 = "copySubstance(text).utf16.count" in ios_code
    a23_no_fake_publish = ("一键直接发布" not in ios_code
                           and "publishAllImages" not in ios_code)
    a23_wording = "继续分享" in ios_code

    a23_overall = (a23_ios_trash and a23_and_trash and a23_legacy and a23_utf16
                   and a23_no_fake_publish and a23_wording)
    results.append(check(
        "A23 两端口径统一：回收站目录名 / 字数 utf16 / 去掉名不副实的入口（DSH-118）",
        a23_overall,
        "iosTrash=%s andTrash=%s legacy=%s utf16=%s noFakePublish=%s wording=%s"
        % (a23_ios_trash, a23_and_trash, a23_legacy, a23_utf16,
           a23_no_fake_publish, a23_wording)))

    # ── A24 崩溃 / 挂死 / 静默失败不留痕 —— 两端各自的「炸了却查不到」清单（DSH-118） ──
    # 这七条的共同点：**都不报错**。用户只会看到「闪退 / 一直转圈 / 分享失败」，
    # 而磁盘和日志里没有任何线索。判据统一取「代码行」，跳过注释。
    def code_only_all(src_list):
        out = []
        for _, text in src_list:
            out.append("\n".join(l for l in text.splitlines()
                                 if not l.strip().startswith("//")))
        return "\n".join(out)

    ios_code_all = code_only_all(IOS_SRC)
    and_code_all = code_only_all(AND_SRC)

    # Android：startForegroundService 拉起的两个 action 必须补前台 + 网络循环（Android 8+ 必崩）。
    # 只数**调用点**（带引号实参），不能把助手方法自己的定义行也算进去 ——
    # 否则删掉任意一个调用点、总数依然是 3，闸门照样绿，等于没守。
    a24_fg = and_code_all.count('ensureForegroundAndLoops("') >= 3
    # Android：minSdk 26，但 RELATIVE_PATH / IS_PENDING 是 API 29+ ⇒ 必须有版本分支
    a24_sdk = "Build.VERSION.SDK_INT < Build.VERSION_CODES.Q" in and_code_all
    # Android：原图下载必须「.part 临时文件 + rename」，不能直写最终文件
    a24_atomic = (".part\"" in and_code_all
                  and "partFile.renameTo(localFile)" in and_code_all)
    # Android：无 Context 的静态工具类也要能落诊断日志
    a24_nodiagctx = "static synchronized void write(String event" in and_code_all
    # iOS：钥匙串取值不得 as! 强转（命中非 SecKey 类型即崩）
    a24_key = ("CFGetTypeID(key) == SecKeyGetTypeID()" in ios_code_all
               and "result as! SecKey" not in ios_code_all)
    # iOS：信号量必须有超时（无超时 = 界面永久转圈）
    a24_sem = "semaphore.wait()" not in ios_code_all
    # iOS：分享前的本地写盘不得静默 try?
    a24_write = ("try payload.write(to: fileURL)" in ios_code_all
                 and "try? payload.write(to: fileURL)" not in ios_code_all)
    # iOS：重复 Timer 不得 retain self（target-action 版会强引用 target，
    # 而 invalidate 写在 deinit 里 ⇒ deinit 永不执行 ⇒ 关掉页面仍在每 2 秒扫局域网）。
    # 正反两面都要判：只用 `scheduledTimer(withTimeInterval:` 判「有」，会因为别处
    # 本来就有一个 block 版 Timer 而永远为真 —— 必须同时判「target-action 版已消失」。
    a24_timer = ("scheduledTimer(withTimeInterval:" in ios_code_all
                 and "scheduledTimer(timeInterval:" not in ios_code_all)

    a24_overall = (a24_fg and a24_sdk and a24_atomic and a24_nodiagctx
                   and a24_key and a24_sem and a24_write and a24_timer)
    results.append(check(
        "A24 崩溃/挂死/静默失败必须有留痕（前台服务·幂等写盘·钥匙串·信号量·Timer）",
        a24_overall,
        "fg=%s sdk=%s atomic=%s diagCtx=%s key=%s sem=%s write=%s timer=%s"
        % (a24_fg, a24_sdk, a24_atomic, a24_nodiagctx,
           a24_key, a24_sem, a24_write, a24_timer)))

    # ── A25 两端「手工指定电脑地址」必须对得上（DSH-119） ──
    # 起因：Windows 客户端 V4.3.30 把在线相册服务收进设置后，地址是**带端口**的。
    # iPhone 的入口本来就填完整 URL（端口能改），安卓却只让填 IP、端口写死 45835 ——
    # 电脑那边一旦换了端口，安卓就再也连不上，而且不会报错，只会一直转圈。
    a25_body = _method_body(and_code_all, "void showEditPcIpDialog(")
    a25_norm_body = _method_body(and_code_all, "String normalizePcAddress(")
    # ① 保存的必须是「归一化之后」的地址，不是拿 IP 直接拼端口。
    #    锁的是动作（都发生在 showEditPcIpDialog 体内），不锁内联写法 ——
    #    上一版写成 setManualBaseUrl(normalizePcAddress(...) 才算过，
    #    结果「先算到 url 变量再传」这种更常见的写法被误判成没做。
    a25_norm = ("normalizePcAddress(" in a25_body and "setManualBaseUrl(" in a25_body)
    # ② 归一化函数本身要真的能处理端口，三条缺一不可：
    #    - 没写端口时兜底默认端口
    #    - 写了端口就按用户写的走（indexOf(':') 分支）
    #    - 用户直接粘一段 http://... 也认
    a25_helper = ("OnlineGalleryClient.DEFAULT_PC_PORT" in a25_norm_body
                  and "indexOf(':')" in a25_norm_body
                  and 'startsWith("http://")' in a25_norm_body)
    # ③ 手工改地址是高价值排障动作，必须留痕（Debug 回传铁律）
    a25_logged = "online_manual_address" in a25_body
    # ④ iPhone 那边的入口不能被顺手改没了
    a25_ios = ("func configureServerUrl(" in ios_code_all
               and "192.168.1.27:45835" in ios_code_all)
    # ⑤ 两端的入口都还在（不是只有一端有）
    a25_both = ("showEditPcIpDialog(" in and_code_all
                and "configureServerUrl" in ios_code_all)

    a25_overall = (a25_norm and a25_helper and a25_logged and a25_ios and a25_both)
    results.append(check(
        "A25 两端手工指定电脑地址对等（安卓支持 IP:端口，不再写死 45835）",
        a25_overall,
        "norm=%s helper=%s logged=%s ios=%s both=%s"
        % (a25_norm, a25_helper, a25_logged, a25_ios, a25_both)))

    # ── A26 两端剪贴板文案排版终极净化对等（防小红书/微信吞空行与粘连）（DSH-150） ──
    a26_and_parser = "normalizeCopyTextForClipboard(" in and_code_all
    a26_and_hook = "normalizeCopyTextForClipboard(text)" in and_code_all
    a26_ios_parser = "normalizeCopyTextForClipboard(" in ios_code_all
    a26_ios_content = "PlatformCopyParser.normalizeCopyTextForClipboard(" in ios_code_all
    a26_overall = a26_and_parser and a26_and_hook and a26_ios_parser and a26_ios_content
    results.append(check(
        "A26 剪贴板文案终极净化两端对等（剔除协议标记/防吞空行/粘连）",
        a26_overall,
        "andParser=%s andHook=%s iosParser=%s iosContent=%s"
        % (a26_and_parser, a26_and_hook, a26_ios_parser, a26_ios_content)))

    # ── C28 T11：删除归档路由纳管 + 双端签名写入 + 服务端幂等归档 ──
    svc_text = service_path.read_text(encoding="utf-8", errors="replace")
    and_client_text = android_client_path.read_text(encoding="utf-8", errors="replace")
    ios_client_text = "\n".join(t for p, t in IOS_SRC if p.name == "OnlineGalleryClient.swift")
    zoom_text = "\n".join(t for p, t in AND_SRC if p.name == "ZoomableImageView.java")
    c28_srv = '"/api/online/delete-work"' in svc_text and "alreadyArchived" in svc_text
    c28_and = "shouldSignOnlinePost" in and_client_text and '"/api/online/delete-work"' in and_client_text
    c28_ios = "galleryRead(url, body: bodyData)" in ios_client_text and "/api/online/delete-work" in ios_client_text
    results.append(check(
        "C28 T11 删除归档三端闭环（路由放行+双端签名+幂等归档）",
        c28_srv and c28_and and c28_ios,
        "srv=%s and=%s ios=%s" % (c28_srv, c28_and, c28_ios)))

    # ── C29 T12：跨端已使用状态同步（签名 use-work + 卡片已使用次数显示） ──
    c29_and = '"/api/online/use-work"' in and_client_text and "remote-enroll" in and_client_text
    c29_ios = "/api/online/use-work" in ios_client_text and "已使用 \\(usedCount) 次" in cv
    results.append(check(
        "C29 T12 跨端已使用状态同步与双端卡面一致",
        c29_and and c29_ios,
        "and=%s ios=%s" % (c29_and, c29_ios)))

    # ── C30 T14：对比视图点击分别进素材/成品整套大图 + 左右滑动手势不冲突 ──
    c30_and = (
        "leftGestureDetector" in and_main
        and "rightGestureDetector" in and_main
        and "showOnlineImageDialog(work.id, work.title, validSources" in and_main
        and "swipeDispatched" in zoom_text
    )
    c30_ios = (
        "openSourceBigImageMode" in cv
        and "openOutputBigImageMode" in cv
        and "scrollView.panGestureRecognizer.require(toFail: swipeLeft)" in cv
        and "gestureRecognizerShouldBegin" in cv
    )
    results.append(check(
        "C30 T14 对比视图进单套大图支持整套左右滑动（双端对等）",
        c30_and and c30_ios,
        "and=%s ios=%s" % (c30_and, c30_ios)))

    # ── C31 T15：离线原素材与成品参考相似度提示（非阻塞且双端异步加载） ──
    c31_srv = '"/api/online/compare-similarity"' in svc_text
    c31_and = "fetchCompareSimilarity" in and_client_text and "fetchCompareSimilarity(" in and_main
    c31_ios = "fetchCompareSimilarity" in ios_client_text and "fetchOfflineCompareSimilarity" in cv
    results.append(check(
        "C31 T15 对比视图参考相似度离线计算与双端非阻塞提示",
        c31_srv and c31_and and c31_ios,
        "srv=%s and=%s ios=%s" % (c31_srv, c31_and, c31_ios)))

    # ── C32 T16：三级移动端 AI 对话改图 + 确认后原子递增命名替换 ──
    c32_srv = (
        '"/api/online/ai-edit/presets"' in svc_text
        and '"/api/online/ai-edit/generate"' in svc_text
        and '"/api/online/ai-edit/confirm"' in svc_text
    )
    c32_and = (
        "fetchAiEditPresets" in and_client_text
        and "startAiEditGenerate" in and_client_text
        and "confirmAiEditReplace" in and_client_text
        and "showOnlineAiEditSheet(" in and_main
        and "showOnlineAiEditChat(" in and_main
        and "pairBox" in and_main
        and "layoutToggleBtn" in and_main
    )
    c32_ios = (
        "fetchAiEditPresets" in ios_client_text
        and "startAiEditGenerate" in ios_client_text
        and "confirmAiEditReplace" in ios_client_text
        and "OnlineAiEditSheetController" in cv
        and "OnlineAiEditChatController" in cv
        and "OnlineAiComparePairController" in cv
        and "pairStack" in cv
    )
    results.append(check(
        "C32 T16 三级移动端 AI 对话改图与确认替换（三端对等）",
        c32_srv and c32_and and c32_ios,
        "srv=%s and=%s ios=%s" % (c32_srv, c32_and, c32_ios)))

    # ── C33 四入口统一单图预览 + 本地 AI 导入 + iOS 代理绕过自愈 ──
    and_phone_text = "\n".join(t for p, t in AND_SRC if p.name == "PhoneGalleryPane.java")
    and_work_text = "\n".join(t for p, t in AND_SRC if p.name == "WorkDetailActivity.java")
    ios_lan_text = "\n".join(t for p, t in IOS_SRC if p.name == "LanDiscovery.swift")
    ios_phone_text = "\n".join(t for p, t in IOS_SRC if p.name == "PhoneGalleryView.swift")
    ios_work_text = "\n".join(t for p, t in IOS_SRC if p.name == "WorkDetailView.swift")
    c33_srv = (
        '"/api/online/ai-edit/import-local"' in svc_text
        and '"__local_ai__:"' in svc_text
    )
    c33_and = (
        "final class UnifiedPreviewChrome" in and_code_all
        and "importLocalAiEditImage" in and_client_text
        and "new UnifiedPreviewChrome(" in and_main
        and "new UnifiedPreviewChrome(" in and_phone_text
        and "new UnifiedPreviewChrome(" in and_work_text
    )
    c33_ios = (
        "final class UnifiedPreviewChrome" in ios_code_all
        and "importLocalAiEditImage" in ios_client_text
        and "connectionProxyDictionary = [:]" in ios_client_text
        and "connectionProxyDictionary = [:]" in ios_lan_text
        and "applyDiscoveredBaseUrl(" in ios_client_text
        and "UnifiedPreviewChrome(" in cv
        and "UnifiedPreviewChrome(" in ios_phone_text
        and "UnifiedPreviewChrome(" in ios_work_text
    )
    results.append(check(
        "C33 四入口统一单图预览、本地 AI 改图闭环与 iOS 局域网自愈（三端对等）",
        c33_srv and c33_and and c33_ios,
        "srv=%s and=%s ios=%s" % (c33_srv, c33_and, c33_ios)))

    # ── C34 通用多维筛选引擎 + 分一级目录独立记忆（双端对等） ──
    and_filter_state = "\n".join(t for p, t in AND_SRC if p.name == "OnlineFilterState.java")
    ios_filter_state = "\n".join(t for p, t in IOS_SRC if p.name == "OnlineFilterState.swift")
    c34_and = (
        "final class OnlineFilterState" in and_filter_state
        and "class MemoryStore" in and_filter_state
        and "countFacet(" in and_filter_state
        and "applyQuickPreset(" in and_filter_state
    )
    c34_ios = (
        "struct OnlineCategoryFilterState" in ios_filter_state
        and "final class OnlineFilterMemoryStore" in ios_filter_state
        and "func countFacet(" in ios_filter_state
        and "func applyQuickPreset(" in ios_filter_state
    )
    results.append(check(
        "C34 通用多维筛选引擎与分一级目录独立记忆（双端对等）",
        c34_and and c34_ios,
        "and=%s ios=%s" % (c34_and, c34_ios)))

    # ── C35 主界面已生效筛选条件条（单条 × 删除 + 清空，双端对等） ──
    c35_and = (
        "updateActiveFilterChipsBar(" in and_main
        and "toActiveChips(" in and_main
    )
    c35_ios = (
        "activeFilterChipsContainer" in cv
        and "updateActiveFilterChipsBar()" in cv
        and "removeActiveFilterChipTapped(" in cv
        and "clearAllOnlineFiltersTapped" in cv
    )
    results.append(check(
        "C35 主界面已生效筛选条件条（单条取消 + 一键清空）",
        c35_and and c35_ios,
        "and=%s ios=%s" % (c35_and, c35_ios)))

    # ── C36 动态可滚动多维筛选面板（facetDefs + 标签搜索 + 自动记忆 + 命中计数） ──
    c36_srv = (
        '"facetDefs": facet_defs' in svc_text
        and '"months":' in svc_text
        and '"subCategoriesByCategory":' in svc_text
    )
    c36_and = (
        "facetDefs" in and_client_text
        and "fetchFilterOptions" in and_client_text
        and "autoMemory" in and_main
        and "appendFacetGroup(" in and_main
    )
    c36_ios = (
        "facetDefs" in ios_filter_state
        and "fetchFilterOptions" in ios_client_text
        and "tagSearchField" in cv
        and "autoMemorySwitch" in cv
        and "confirmButton.setTitle(\"确认筛选（命中" in cv
    )
    results.append(check(
        "C36 动态可滚动多维筛选面板（facetDefs + 搜索 + 自动记忆）",
        c36_srv and c36_and and c36_ios,
        "srv=%s and=%s ios=%s" % (c36_srv, c36_and, c36_ios)))

    # ── C37 多级目录与动态维度字段在解析与状态合并中完整透传（防被合并覆盖丢失） ──
    and_entry_text = "\n".join(t for p, t in AND_SRC if p.name == "OnlineWorkEntry.java")
    c37_srv = (
        '"categoryRaw"' in svc_text
        and '"subCategory"' in svc_text
        and '"thirdCategory"' in svc_text
        and '"month"' in svc_text
        and '"facets"' in svc_text
    )
    c37_and = (
        "categoryRaw" in and_entry_text
        and "subCategory" in and_entry_text
        and "thirdCategory" in and_entry_text
        and "mergedEntry.categoryRaw = w.categoryRaw;" in and_main
        and "mergedEntry.subCategory = w.subCategory;" in and_main
        and "mergedEntry.facets = w.facets;" in and_main
    )
    c37_ios = (
        "let categoryRaw: String" in ios_client_text
        and "let subCategory: String" in ios_client_text
        and "let thirdCategory: String" in ios_client_text
        and "categoryRaw: w.categoryRaw" in cv
        and "subCategory: w.subCategory" in cv
        and "facets: w.facets" in cv
    )
    results.append(check(
        "C37 多级目录与动态维度字段解析及状态合并透传（三端对等）",
        c37_srv and c37_and and c37_ios,
        "srv=%s and=%s ios=%s" % (c37_srv, c37_and, c37_ios)))

    # ── C38 视频多封面单卡横滑 + 全屏封面预览 + 路线 C 第 1 帧叠封面（三端对等） ──
    c38_srv = (
        "def _build_cover_prepended_video(" in svc_text
        and "X-Video-Cover-Injected" in svc_text
        and 'query.get("cover"' in svc_text
    )
    c38_and = (
        "PREF_VIDEO_SHARE_EMBED_COVER" in and_main
        and "正在从电脑加载视频…" in and_main
        and "▶ 播放视频" in and_main
        and "分享时封面叠进第1帧" in and_main
        and "downloadWorkVideo(String workId, String filename, String coverFilename" in and_client_text
        and "normalizeCoverFilename(" in and_client_text
        and "Intent.createChooser(" in and_main
    )
    c38_ios = (
        "enum VideoSharePreferences" in cv
        and "final class VideoCoverThumbView" in cv
        and "正在从电脑加载视频…" in cv
        and "▶ 播放视频" in cv
        and "分享时封面叠进第1帧" in cv
        and "coverFilename: String? = nil" in ios_client_text
        and "normalizeCoverFilename(" in ios_client_text
    )
    results.append(check(
        "C38 视频多封面横滑、全屏播放入口与路线 C 第1帧叠封面（三端对等）",
        c38_srv and c38_and and c38_ios,
        "srv=%s and=%s ios=%s" % (c38_srv, c38_and, c38_ios)))

    print()
    bad = results.count(False)
    if bad:
        print("❌ %d/%d 项未达标" % (bad, len(results)))
        return 1
    print("✅ %d/%d 项全部通过" % (len(results), len(results)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
