// 自定义功能：内核 Hook 的 GUI（工具 → 内核 Hook）
//
// Hook 就是一段 JS：内核每次启动/重启、切换订阅、改配置时，
// FlClash 会用它自己的 QuickJS 引擎依次执行，脚本拿到即将下发的配置对象。

import 'dart:async';

import 'package:fl_clash/common/common.dart';
import 'package:fl_clash/enum/enum.dart';
import 'package:fl_clash/pages/editor.dart';
import 'package:fl_clash/widgets/widgets.dart';
import 'package:flutter/widgets.dart';

import 'core_hooks.dart';

const _accent = Color(0xFF58A6FF);
const _upColor = Color(0xFFF0883E);
const _okColor = Color(0xFF3FB950);
const _errColor = Color(0xFFF85149);

class CoreHooksView extends StatefulWidget {
  const CoreHooksView({super.key});

  @override
  State<CoreHooksView> createState() => _CoreHooksViewState();
}

class _CoreHooksViewState extends State<CoreHooksView> {
  @override
  void initState() {
    super.initState();
    coreHooks.load().then((_) {
      if (mounted) {
        setState(() {});
      }
    });
  }

  Future<void> _handleEditorSave(
    BuildContext editorContext,
    String title,
    EditorContent content, {
    CoreHook? hook,
  }) async {
    final script = await content.readText();
    await coreHooks.saveHook(existing: hook, label: title, script: script);
    if (editorContext.mounted) {
      Navigator.of(editorContext).pop();
    }
  }

  Future<bool> _handleEditorPop(
    BuildContext editorContext,
    String title,
    EditorContent content, {
    CoreHook? hook,
  }) async {
    final res = await dialogs.showSaveChanges();
    if (res == null) {
      return false;
    }
    if (res && editorContext.mounted) {
      unawaited(_handleEditorSave(editorContext, title, content, hook: hook));
      return false;
    }
    return true;
  }

  void _openEditor([CoreHook? hook]) {
    unawaited(
      BaseNavigator.push(
        context,
        EditorPage(
          titleEditable: true,
          title: hook?.label ?? '',
          content: hook?.script ?? CoreHooks.defaultScript,
          language: Language.javaScript,
          onSave: (editorContext, title, content) =>
              _handleEditorSave(editorContext, title, content, hook: hook),
          onPop: (editorContext, title, content) =>
              _handleEditorPop(editorContext, title, content, hook: hook),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final cardColor = isDark
        ? const Color(0xFF1C232C)
        : const Color(0xFFFFFFFF);
    final textColor = isDark
        ? const Color(0xFFE6EDF3)
        : const Color(0xFF1F2328);
    final subColor = isDark ? const Color(0xFF8B949E) : const Color(0xFF6E7781);

    return Scaffold(
      title: '内核 Hook',
      body: ValueListenableBuilder<int>(
        valueListenable: coreHooks.revision,
        builder: (_, _, _) {
          final hooks = coreHooks.hooks;
          final enabledCount = coreHooks.enabledHooks.length;
          return Padding(
            padding: EdgeInsets.only(
              left: 16,
              right: 16,
              top: context.sectionsTopPadding,
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: cardColor,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '每次启动 / 重启内核、切换订阅、改配置时执行（保存后重启内核生效）',
                        style: TextStyle(fontSize: 12, color: textColor),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        '已启用 $enabledCount / 共 ${hooks.length} 个 · '
                        '点击编辑可修改顶栏名称与 JS 脚本（支持选中、复制粘贴、自动缩进、Ctrl+S 保存、Ctrl+F 查找替换）',
                        style: TextStyle(fontSize: 11, color: subColor),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 10),
                Expanded(
                  child: hooks.isEmpty
                      ? Center(
                          child: Text(
                            '还没有 Hook，点下面新建一个',
                            style: TextStyle(color: subColor, fontSize: 13),
                          ),
                        )
                      : ListView.builder(
                          padding: const EdgeInsets.only(bottom: 12),
                          itemCount: hooks.length,
                          itemBuilder: (_, index) {
                            final hook = hooks[index];
                            final statusColor = hook.lastStatus == 'ok'
                                ? _okColor
                                : (hook.lastStatus == 'error'
                                      ? _errColor
                                      : subColor);
                            final statusText = hook.lastStatus == 'ok'
                                ? '上次 OK ${hook.lastMessage}'
                                : (hook.lastStatus == 'error'
                                      ? '上次失败：${hook.lastMessage}'
                                      : '还没执行过');
                            return Container(
                              margin: const EdgeInsets.only(bottom: 8),
                              padding: const EdgeInsets.symmetric(
                                horizontal: 12,
                                vertical: 10,
                              ),
                              decoration: BoxDecoration(
                                color: cardColor,
                                borderRadius: BorderRadius.circular(10),
                                border: Border.all(
                                  color: hook.enabled
                                      ? _accent.withValues(alpha: 0.35)
                                      : const Color(0x00000000),
                                ),
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      GestureDetector(
                                        onTap: () {
                                          hook.enabled = !hook.enabled;
                                          coreHooks.revision.value++;
                                          coreHooks.save();
                                        },
                                        child: Container(
                                          width: 18,
                                          height: 18,
                                          alignment: Alignment.center,
                                          decoration: BoxDecoration(
                                            color: hook.enabled
                                                ? _accent
                                                : const Color(0x00000000),
                                            borderRadius: BorderRadius.circular(
                                              5,
                                            ),
                                            border: Border.all(
                                              color: hook.enabled
                                                  ? _accent
                                                  : subColor,
                                            ),
                                          ),
                                          child: hook.enabled
                                              ? const Text(
                                                  '✓',
                                                  style: TextStyle(
                                                    fontSize: 12,
                                                    color: Color(0xFF06101C),
                                                  ),
                                                )
                                              : const SizedBox.shrink(),
                                        ),
                                      ),
                                      const SizedBox(width: 10),
                                      Expanded(
                                        child: GestureDetector(
                                          behavior: HitTestBehavior.opaque,
                                          onTap: () => _openEditor(hook),
                                          child: Text(
                                            hook.label,
                                            maxLines: 1,
                                            overflow: TextOverflow.ellipsis,
                                            style: TextStyle(
                                              fontSize: 13,
                                              fontWeight: FontWeight.w600,
                                              color: textColor,
                                            ),
                                          ),
                                        ),
                                      ),
                                      _MiniButton(
                                        text: '上移',
                                        color: subColor,
                                        onTap: () =>
                                            coreHooks.moveHook(hook.id, -1),
                                      ),
                                      const SizedBox(width: 6),
                                      _MiniButton(
                                        text: '下移',
                                        color: subColor,
                                        onTap: () =>
                                            coreHooks.moveHook(hook.id, 1),
                                      ),
                                      const SizedBox(width: 6),
                                      _MiniButton(
                                        text: '编辑',
                                        color: _accent,
                                        onTap: () => _openEditor(hook),
                                      ),
                                      const SizedBox(width: 6),
                                      _MiniButton(
                                        text: '删除',
                                        color: _upColor,
                                        onTap: () =>
                                            coreHooks.removeHook(hook.id),
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: 6),
                                  Text(
                                    statusText,
                                    maxLines: 2,
                                    overflow: TextOverflow.ellipsis,
                                    style: TextStyle(
                                      fontSize: 11,
                                      color: statusColor,
                                    ),
                                  ),
                                ],
                              ),
                            );
                          },
                        ),
                ),
                Padding(
                  padding: const EdgeInsets.only(bottom: 16),
                  child: GestureDetector(
                    onTap: () => _openEditor(),
                    child: Container(
                      width: double.infinity,
                      padding: const EdgeInsets.symmetric(vertical: 11),
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: _accent.withValues(alpha: 0.15),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(
                          color: _accent.withValues(alpha: 0.5),
                        ),
                      ),
                      child: const Text(
                        '+ 新建 Hook',
                        style: TextStyle(
                          fontSize: 13,
                          color: _accent,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                  ),
                ),
              ],
            ),
          );
        },
      ),
    );
  }
}

class _MiniButton extends StatelessWidget {
  const _MiniButton({
    required this.text,
    required this.color,
    required this.onTap,
  });

  final String text;
  final Color color;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(6),
          border: Border.all(color: color.withValues(alpha: 0.4)),
        ),
        child: Text(text, style: TextStyle(fontSize: 11, color: color)),
      ),
    );
  }
}
