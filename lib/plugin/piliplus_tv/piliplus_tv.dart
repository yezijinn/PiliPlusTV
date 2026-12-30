import 'package:PiliPlus/models/common/rcmd_source.dart';
import 'package:PiliPlus/models/common/theme/theme_type.dart';
import 'package:PiliPlus/models/common/video/subtitle_pref_type.dart';
import 'package:PiliPlus/plugin/piliplus_tv/rcmd_date_filter.dart';
import 'package:PiliPlus/plugin/pl_player/models/fullscreen_mode.dart';
import 'package:PiliPlus/utils/storage.dart';
import 'package:PiliPlus/utils/storage_key.dart';
import 'package:flutter/foundation.dart' show kDebugMode, debugPrint;

export 'rcmd_date_filter.dart';
export 'tv_remote.dart';

/// PiliPlusTV 插件入口：首装时写入电视端推荐默认设置（幂等，不覆盖用户修改）
abstract final class PiliPlusTvPlugin {
  static const String _defaultsAppliedKey = 'piliplusTvDefaultsVersion';
  static const int _defaultsVersion = 1;

  static Future<void> initDefaults() async {
    try {
      final box = GStorage.setting;
      final applied = box.get(_defaultsAppliedKey, defaultValue: 0);
      if (applied is int && applied >= _defaultsVersion) return;

      Future<void> putDefault(String key, Object value) async {
        if (!box.containsKey(key)) {
          await box.put(key, value);
        }
      }

      // 首页推荐：默认 Web 端（带 pubdate），默认开启最近 3 天筛选
      await putDefault(SettingBoxKey.rcmdSource, RcmdSource.web.index);
      await putDefault(SettingBoxKey.appRcmd, false);
      await putDefault(RcmdDateFilter.keyEnabled, true);
      await putDefault(RcmdDateFilter.keyDays, RcmdDateFilter.defaultDays);

      // 播放与全屏体验（TV 遥控即点即播、自动全屏、保持当前横屏方向）
      await putDefault(SettingBoxKey.autoPlayEnable, true);
      await putDefault(SettingBoxKey.enableAutoEnter, true);
      await putDefault(SettingBoxKey.fullScreenMode, FullScreenMode.none.index);
      await putDefault(SettingBoxKey.enableHA, true);
      await putDefault(SettingBoxKey.preferCodecs, const <String>[
        'AVC',
        'AV1',
        'HEVC',
        'DVH1',
      ]);
      await putDefault(
        SettingBoxKey.hardwareDecoding,
        'mediacodec,auto-safe,auto,vulkan',
      );
      await putDefault(SettingBoxKey.enableOnlineTotal, true);
      await putDefault(
        SettingBoxKey.subtitlePreferenceV2,
        SubtitlePrefType.on.index,
      );
      await putDefault(SettingBoxKey.themeMode, ThemeType.dark.index);

      // 横屏与过滤设置
      await putDefault(SettingBoxKey.expandIntroPanelH, true);
      await putDefault(SettingBoxKey.horizontalSeasonPanel, true);
      await putDefault(SettingBoxKey.horizontalMemberPage, true);
      await putDefault(SettingBoxKey.horizontalPreview, true);
      await putDefault(SettingBoxKey.antiGoodsDyn, true);
      await putDefault(SettingBoxKey.antiGoodsReply, true);

      // 弹幕默认观感（适合电视远距离观看）
      await putDefault(SettingBoxKey.danmakuWeight, 4);
      await putDefault(SettingBoxKey.danmakuShowArea, 0.3);
      await putDefault(SettingBoxKey.danmakuFontWeight, 4);
      await putDefault(SettingBoxKey.danmakuFontScale, 1.2);

      await box.put(_defaultsAppliedKey, _defaultsVersion);
    } catch (e) {
      if (kDebugMode) {
        debugPrint('PiliPlusTvPlugin.initDefaults error: $e');
      }
    }
  }
}
