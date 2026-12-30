import 'package:PiliPlus/http/loading_state.dart';
import 'package:PiliPlus/models/common/rcmd_source.dart';
import 'package:PiliPlus/pages/rcmd/controller.dart';
import 'package:PiliPlus/pages/setting/models/model.dart';
import 'package:PiliPlus/pages/setting/widgets/select_dialog.dart';
import 'package:PiliPlus/utils/storage.dart';
import 'package:PiliPlus/utils/storage_pref.dart';
import 'package:flutter/foundation.dart' show kDebugMode;
import 'package:flutter/services.dart' show FilteringTextInputFormatter;
import 'package:flutter_smart_dialog/flutter_smart_dialog.dart';
import 'package:get/get.dart';
import 'package:material_ui/material_ui.dart';

/// 首页推荐发布日期筛选插件模块
///
/// 按今天 00:00 往前推 N 天作为发布时间下限，自动排除超过设定天数的旧视频。
/// 默认启用且默认 3 天，可选 3 / 7 / 14 / 30 天。
abstract final class RcmdDateFilter {
  static const String keyEnabled = 'rcmdDateFilterEnabled';
  static const String keyDays = 'rcmdDateFilterDays';
  static const String keyMinCount = 'rcmdDateFilterMinCount';
  static const String keyMaxPages = 'rcmdDateFilterMaxPages';

  static const int defaultDays = 3;
  static const int defaultMinCount = 20;
  static const int defaultMaxPages = 10;

  static const List<int> daysOptions = [3, 7, 14, 30];

  static int? _cursor;

  static bool get enabled =>
      GStorage.setting.get(keyEnabled, defaultValue: true) as bool;

  static int get days {
    final val = GStorage.setting.get(keyDays, defaultValue: defaultDays);
    if (val is int && val > 0) return val;
    return defaultDays;
  }

  static int get minCount {
    final val = GStorage.setting.get(keyMinCount, defaultValue: defaultMinCount);
    if (val is int && val >= 5 && val <= 100) return val;
    return defaultMinCount;
  }

  static int get maxPages {
    final val = GStorage.setting.get(keyMaxPages, defaultValue: defaultMaxPages);
    if (val is int && val >= 1 && val <= 30) return val;
    return defaultMaxPages;
  }

  static int get _todayMidnightSec {
    final now = DateTime.now();
    return DateTime(now.year, now.month, now.day).millisecondsSinceEpoch ~/ 1000;
  }

  static int get startSec => _todayMidnightSec - days * 86400;

  static String _fmt(int sec) {
    final dt = DateTime.fromMillisecondsSinceEpoch(sec * 1000);
    final m = dt.month.toString().padLeft(2, '0');
    final d = dt.day.toString().padLeft(2, '0');
    return '${dt.year}-$m-$d';
  }

  /// 返回 `true` 表示排除该视频，`false` 表示保留
  static bool filter(int? pubdate) {
    if (!enabled) return false;
    // App 端推荐源不返回 pubdate，直接放行避免整屏被过滤空
    if (pubdate == null || pubdate <= 0) return false;
    return pubdate < startSec;
  }

  /// 连续补拉包装：当过滤后单页条数不足时自动继续拉取下一页，直到达标或达页数上限
  static Future<LoadingState> fetchRcmd({
    required int page,
    required bool isAppSource,
    required Future<LoadingState> Function(int idx) fetch,
  }) async {
    if (!enabled || isAppSource) {
      return fetch(page);
    }
    if (page <= 0) {
      _cursor = null;
    }
    int idx = _cursor ?? page;
    final target = minCount;
    final maxP = maxPages;
    final list = <dynamic>[];

    for (var i = 0; i < maxP; i++) {
      final res = await fetch(idx);
      if (res is! Success) {
        if (list.isEmpty) return res;
        break;
      }
      final data = res.dataOrNull as List<dynamic>?;
      if (data == null || data.isEmpty) break;
      list.addAll(data);
      if (list.length >= target) break;
      idx++;
    }

    _cursor = idx + 1;
    return Success(list);
  }

  static void _reloadRcmd() {
    _cursor = null;
    try {
      Get.find<RcmdController>()
        ..lastRefreshAt = null
        ..onReload();
    } catch (e) {
      if (kDebugMode) debugPrint('RcmdDateFilter reload skipped: $e');
    }
  }

  /// 注入到「设置 -> 推荐流设置」的配置项列表
  static List<SettingsModel> get settingsModels => [
    SwitchModel(
      title: '首页推荐发布日期筛选',
      subtitle: '自动排除超过设定天数的旧视频（需使用 Web/桌面端 推荐源）',
      leading: const Icon(Icons.filter_alt_outlined),
      setKey: keyEnabled,
      defaultVal: true,
      onChanged: (_) => _reloadRcmd(),
    ),
    NormalModel(
      title: '推荐视频时间范围',
      leading: const Icon(Icons.date_range_outlined),
      getSubtitle: () {
        if (Pref.rcmdSource == RcmdSource.app) {
          return '当前为 App 端推荐源（无发布日期），请先切换为 Web 端';
        }
        return '最近 $days 天（${_fmt(startSec)} 起）';
      },
      onTap: _pickDays,
    ),
    NormalModel(
      title: '日期筛选单次目标条数',
      leading: const Icon(Icons.format_list_numbered_outlined),
      getSubtitle: () => '每次刷新至少补足 $minCount 条（当前最多连续拉取 $maxPages 页）',
      onTap: (context, setState) => _inputInt(
        context: context,
        setState: setState,
        title: '单次刷新目标条数',
        hint: '建议 10~40，范围 5~100',
        key: keyMinCount,
        current: minCount,
        min: 5,
        max: 100,
      ),
    ),
    NormalModel(
      title: '日期筛选最大补拉页数',
      leading: const Icon(Icons.layers_outlined),
      getSubtitle: () => '最多连续拉取 $maxPages 页以补足条数',
      onTap: (context, setState) => _inputInt(
        context: context,
        setState: setState,
        title: '单次刷新最大补拉页数',
        hint: '防止无限请求，范围 1~30',
        key: keyMaxPages,
        current: maxPages,
        min: 1,
        max: 30,
      ),
    ),
  ];

  static Future<void> _pickDays(
    BuildContext context,
    VoidCallback setState,
  ) async {
    // 使用 showGeneralDialog 规避项目路由栈中 showDialog 的 MaterialLocalizations 空断言
    final res = await showGeneralDialog<int>(
      context: context,
      barrierDismissible: true,
      barrierLabel: '关闭',
      barrierColor: Colors.black54,
      transitionDuration: const Duration(milliseconds: 180),
      pageBuilder: (dialogContext, _, _) => Center(
        child: SelectDialog<int>(
          title: '推荐视频时间范围',
          value: days,
          values: daysOptions.map((d) => (d, '最近 $d 天')).toList(),
        ),
      ),
    );
    if (res != null) {
      await GStorage.setting.put(keyDays, res);
      setState();
      SmartDialog.showToast('已设为最近 $res 天');
      _reloadRcmd();
    }
  }

  static Future<void> _inputInt({
    required BuildContext context,
    required VoidCallback setState,
    required String title,
    required String hint,
    required String key,
    required int current,
    required int min,
    required int max,
  }) async {
    final controller = TextEditingController(text: '$current');
    final res = await showGeneralDialog<int>(
      context: context,
      barrierDismissible: true,
      barrierLabel: '关闭',
      barrierColor: Colors.black54,
      transitionDuration: const Duration(milliseconds: 180),
      pageBuilder: (dialogContext, _, _) => Center(
        child: AlertDialog(
          title: Text(title),
          content: TextField(
            controller: controller,
            autofocus: true,
            keyboardType: TextInputType.number,
            inputFormatters: [FilteringTextInputFormatter.digitsOnly],
            decoration: InputDecoration(
              hintText: hint,
            ),
            onSubmitted: (value) {
              final parsed = int.tryParse(value);
              if (parsed != null) {
                Navigator.of(dialogContext).pop(parsed.clamp(min, max));
              } else {
                Navigator.of(dialogContext).pop();
              }
            },
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(dialogContext).pop(),
              child: const Text('取消'),
            ),
            TextButton(
              onPressed: () {
                final parsed = int.tryParse(controller.text);
                if (parsed != null) {
                  Navigator.of(dialogContext).pop(parsed.clamp(min, max));
                } else {
                  Navigator.of(dialogContext).pop();
                }
              },
              child: const Text('确定'),
            ),
          ],
        ),
      ),
    );
    controller.dispose();
    if (res != null) {
      await GStorage.setting.put(key, res);
      setState();
      SmartDialog.showToast('已保存为 $res');
      _reloadRcmd();
    }
  }
}
