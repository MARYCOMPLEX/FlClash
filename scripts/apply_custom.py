#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把自定义功能注入到上游 FlClash 源码里。

设计原则：只新增文件 + 对极少数稳定锚点做精确替换，仓库里保存的仍是上游原始代码，
所以同步上游时不会产生冲突，上游改了基线也只需要调这里的一个锚点。

自定义模块：
  lib/custom/traffic_stats.dart        每日/按域名流量统计（监听内核推送的连接流量）
  lib/custom/traffic_stats_view.dart   流量统计页面
  lib/custom/core_hooks.dart           内核 Hook：每次下发配置前跑 JS 脚本
  lib/custom/core_hooks_view.dart      内核 Hook 的 GUI（列表 / 编辑 / 启停）

注入点：
  lib/main.dart                      启动流量统计服务
  lib/providers/action.dart          引入 core_hooks
  lib/providers/actions/setup.dart   配置下发前执行 hooks（setup.dart 是 part 文件）
  lib/views/tools.dart               设置里加「内核 Hook」「流量统计」两个入口
"""

import pathlib
import re
import sys

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAIN = ROOT / "lib" / "main.dart"
ACTION = ROOT / "lib" / "providers" / "action.dart"
SETUP = ROOT / "lib" / "providers" / "actions" / "setup.dart"
TOOLS = ROOT / "lib" / "views" / "tools.dart"

CUSTOM_FILES = [
    "lib/custom/traffic_stats.dart",
    "lib/custom/traffic_stats_view.dart",
    "lib/custom/core_hooks.dart",
    "lib/custom/core_hooks_view.dart",
]

# ---------- main.dart：启动统计服务 ----------
MAIN_IMPORT_LINE = "import 'custom/traffic_stats.dart';"
MAIN_IMPORT_ANCHORS = (
    "import 'common/window.dart';",
    "import 'bootstrap.dart';",
    "import 'application.dart';",
)
MAIN_CALL_MARKER = "unawaited(startTrafficStats());"
MAIN_CALL_PATTERNS = (
    # 优先放在 bootstrap.init(...) 之后，保持与所在代码块相同缩进
    (r"^([ \t]*final container = await bootstrap\.init\([^)]*\);)$", "after"),
    (r"^([ \t]*runApp\()$", "before"),
)

# ---------- action.dart：import core_hooks ----------
ACTION_IMPORT_LINE = "import 'package:fl_clash/custom/core_hooks.dart';"
# 上游不同版本 import 区不一样，给多个候选，取第一个存在的（同步上游不至于挂）
ACTION_IMPORT_ANCHORS = (
    "import 'package:fl_clash/common/mitm_module.dart';",
    "import 'package:fl_clash/core/core.dart';",
    "import 'package:fl_clash/common/common.dart';",
    "import 'package:fl_clash/state.dart';",
)

# ---------- setup.dart：配置下发前跑 hooks ----------
# 注意：上游是
#     if (hasScript) {
#       rawConfig = await handleEvaluate(scriptContent!, rawConfig);
#     }
# Dart 不看缩进，锚在 handleEvaluate 那一行会让插入的语句仍落在 if 块里，
# 于是"没给 profile 挂 JS 覆写脚本"时整块跳过，hook 永远不执行（lastRun 恒为 null）。
# 换成 if 块之后的独立语句做锚点，保证无条件执行。
SETUP_MARKER = "rawConfig = await applyCoreHooks(rawConfig);"
SETUP_PATTERNS = (
    (r"^([ \t]*final directory = await appPath\.profilesPath;)$", "after"),
    (r"^([ \t]*final res = await makeRealProfileTask\()$", "before"),
)

# ---------- tools.dart：菜单入口 ----------
TOOLS_IMPORT_LINES = (
    "import 'package:fl_clash/custom/core_hooks_view.dart';",
    "import 'package:fl_clash/custom/traffic_stats_view.dart';",
)
TOOLS_IMPORT_ANCHORS = (
    "import 'theme.dart';",
    "import 'package:fl_clash/widgets/widgets.dart';",
    "import 'config/advanced.dart';",
)
TOOLS_ITEM_MARKERS = (
    "const _CoreHooksItem(),",
    "const _TrafficStatsItem(),",
)
TOOLS_ITEM_PATTERNS = (
    r"^([ \t]*const _GeneralItem\(\),)$",
    r"^([ \t]*const _AdvancedConfigItem\(\),)$",
    r"^([ \t]*const _BackupItem\(\),)$",
)

TOOLS_CLASSES = """

class _CoreHooksItem extends StatelessWidget {
  const _CoreHooksItem();

  @override
  Widget build(BuildContext context) {
    return ListItem.open(
      leading: const GlyphIcon(AppGlyphs.wrench),
      title: const Text('内核 Hook'),
      widget: const CoreHooksView(),
    );
  }
}

class _TrafficStatsItem extends StatelessWidget {
  const _TrafficStatsItem();

  @override
  Widget build(BuildContext context) {
    return ListItem.open(
      leading: const GlyphIcon(AppGlyphs.dashboard),
      title: const Text('流量统计'),
      widget: const TrafficStatsView(),
    );
  }
}
"""


def fail(message):
    print("ERROR: " + message, file=sys.stderr)
    sys.exit(1)


def pick_anchor(text, anchors, what):
    """多个候选锚点里挑第一个存在的，上游改版也不至于直接挂。"""
    for a in anchors:
        if a in text:
            return a
    fail(what + " 找不到任何可用锚点：" + " | ".join(anchors))


def insert_by_patterns(text, patterns, line_body, what):
    """按正则候选列表定位并自动继承所在行的缩进。"""
    for pattern, position in patterns:
        match = re.search(pattern, text, re.M)
        if not match:
            continue
        matched_line = match.group(1)
        indent = matched_line[: len(matched_line) - len(matched_line.lstrip(" \t"))]
        injected = indent + line_body
        if position == "after":
            replacement = matched_line + "\n" + injected
        else:
            replacement = injected + "\n" + matched_line
        return text[: match.start()] + replacement + text[match.end() :]
    fail(what + " 找不到任何可用注入锚点")


def ensure_custom_files():
    missing = [f for f in CUSTOM_FILES if not (ROOT / f).exists()]
    if missing:
        fail("缺少自定义文件：" + ", ".join(missing))
    print("自定义文件就位：%d 个" % len(CUSTOM_FILES))


def patch_main():
    if not MAIN.exists():
        fail("找不到 lib/main.dart")
    text = MAIN.read_text(encoding="utf-8")
    changed = False
    if MAIN_IMPORT_LINE not in text:
        anchor = pick_anchor(text, MAIN_IMPORT_ANCHORS, "main.dart import")
        text = text.replace(anchor, anchor + "\n" + MAIN_IMPORT_LINE, 1)
        changed = True
    if MAIN_CALL_MARKER not in text:
        text = insert_by_patterns(
            text, MAIN_CALL_PATTERNS, MAIN_CALL_MARKER, "main.dart 初始化"
        )
        changed = True
    if changed:
        MAIN.write_text(text, encoding="utf-8")
        print("已注入 lib/main.dart")
    else:
        print("lib/main.dart 已是最新")


def patch_action():
    if not ACTION.exists():
        fail("找不到 lib/providers/action.dart")
    text = ACTION.read_text(encoding="utf-8")
    if ACTION_IMPORT_LINE in text:
        print("lib/providers/action.dart 已是最新")
        return
    anchor = pick_anchor(text, ACTION_IMPORT_ANCHORS, "action.dart")
    text = text.replace(anchor, anchor + "\n" + ACTION_IMPORT_LINE, 1)
    ACTION.write_text(text, encoding="utf-8")
    print("已注入 lib/providers/action.dart")


def patch_setup():
    if not SETUP.exists():
        fail("找不到 lib/providers/actions/setup.dart")
    text = SETUP.read_text(encoding="utf-8")
    if SETUP_MARKER in text:
        print("lib/providers/actions/setup.dart 已是最新")
        return
    text = insert_by_patterns(text, SETUP_PATTERNS, SETUP_MARKER, "setup.dart")
    SETUP.write_text(text, encoding="utf-8")
    print("已注入 lib/providers/actions/setup.dart（内核 Hook 生效点）")


def patch_tools():
    if not TOOLS.exists():
        fail("找不到 lib/views/tools.dart")
    text = TOOLS.read_text(encoding="utf-8")
    changed = False

    for line in TOOLS_IMPORT_LINES:
        if line not in text:
            anchor = pick_anchor(text, TOOLS_IMPORT_ANCHORS, "tools.dart import")
            text = text.replace(anchor, anchor + "\n" + line, 1)
            changed = True

    item_patterns = [(p, "before") for p in TOOLS_ITEM_PATTERNS]
    for marker in TOOLS_ITEM_MARKERS:
        if marker not in text:
            text = insert_by_patterns(text, item_patterns, marker, "tools.dart 菜单")
            changed = True

    if "_CoreHooksItem extends StatelessWidget" not in text:
        text = text.rstrip() + "\n" + TOOLS_CLASSES
        changed = True

    if changed:
        TOOLS.write_text(text, encoding="utf-8")
        print("已注入 lib/views/tools.dart（内核 Hook + 流量统计 入口）")
    else:
        print("lib/views/tools.dart 已是最新")


def verify_patches():
    checks = [
        (MAIN, MAIN_IMPORT_LINE),
        (MAIN, MAIN_CALL_MARKER),
        (ACTION, ACTION_IMPORT_LINE),
        (SETUP, SETUP_MARKER),
        (TOOLS, TOOLS_IMPORT_LINES[0]),
        (TOOLS, TOOLS_IMPORT_LINES[1]),
        (TOOLS, TOOLS_ITEM_MARKERS[0]),
        (TOOLS, TOOLS_ITEM_MARKERS[1]),
    ]
    for path, marker in checks:
        count = path.read_text(encoding="utf-8").count(marker)
        if count != 1:
            fail(f"自检失败：{path.relative_to(ROOT)} 中 `{marker}` 出现 {count} 次（预期 1 次）")
    print("注入自检通过：4 个目标文件全部精确命中")


def main():
    print("工作目录：%s" % ROOT)
    ensure_custom_files()
    patch_main()
    patch_action()
    patch_setup()
    patch_tools()
    verify_patches()
    print("完成：内核 Hook（工具 → 内核 Hook）+ 流量统计 + 网页版 18999")


if __name__ == "__main__":
    main()
