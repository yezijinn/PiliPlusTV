import 'dart:async';
import 'dart:math' as math;

import 'package:PiliPlus/plugin/pl_player/controller.dart';
import 'package:flutter/services.dart';
import 'package:flutter_smart_dialog/flutter_smart_dialog.dart';
import 'package:material_ui/material_ui.dart';

/// 安卓电视遥控器指令处理插件模块
///
/// 键位映射：
/// - 首页 菜单键 (ContextMenu / F5)：刷新首页推荐
/// - 播放页 OK/确认键 (Select / Enter / NumpadEnter)：播放/暂停（直播保留发弹幕）
/// - 播放页 方向键 上/下：精细调节音量（±1%/次，长按每 150ms 累加 1%）
/// - 播放页 媒体键 (MediaPlayPause / MediaPlay / MediaPause)：播放/暂停控制
/// - 播放页 菜单键 (ContextMenu)：切换全屏
abstract final class TvRemote {
  static const double _volumeStep = 0.01;
  static const Duration _volumeRepeatInterval = Duration(milliseconds: 150);

  static void _stepVolume(
    PlPlayerController plPlayerController, {
    required bool isIncrease,
  }) {
    final current = plPlayerController.volume.value;
    final next = isIncrease
        ? math.min(plPlayerController.maxVolume, current + _volumeStep)
        : math.max(0.0, current - _volumeStep);
    plPlayerController.setVolume(next);
  }

  /// 在上游 `PlayerFocus._handleKey` 之前拦截 TV 遥控器按键。
  /// 返回 `true` 表示事件已消费，不再走上游默认逻辑。
  static bool handlePlayerKey({
    required KeyEvent event,
    required PlPlayerController plPlayerController,
    required VoidCallback onSendDanmaku,
    ValueGetter<bool>? canPlay,
  }) {
    final key = event.logicalKey;
    final hasPlayer = plPlayerController.videoPlayerController != null;

    // 方向键 上/下：覆盖上游 ±10% 音量步进，改为 ±1% 精细调节
    final isArrowUp = key == LogicalKeyboardKey.arrowUp;
    if (isArrowUp || key == LogicalKeyboardKey.arrowDown) {
      if (event is KeyDownEvent) {
        if (hasPlayer) {
          _stepVolume(plPlayerController, isIncrease: isArrowUp);
          plPlayerController
            ..longPressTimer?.cancel()
            ..longPressTimer = Timer.periodic(
              _volumeRepeatInterval,
              (_) => _stepVolume(plPlayerController, isIncrease: isArrowUp),
            );
        }
      } else if (event is KeyUpEvent) {
        plPlayerController.cancelLongPressTimer();
      }
      return true;
    }

    // OK / 确认键：Android TV 的 DPAD_CENTER 在 Flutter 中映射为 select
    if (key == LogicalKeyboardKey.select ||
        key == LogicalKeyboardKey.enter ||
        key == LogicalKeyboardKey.numpadEnter) {
      if (event is KeyDownEvent) {
        if (plPlayerController.isLive) {
          onSendDanmaku();
        } else if ((canPlay?.call() ?? true) && hasPlayer) {
          plPlayerController.onDoubleTapCenter();
        }
      }
      return true;
    }

    // 媒体播放 / 暂停键
    if (key == LogicalKeyboardKey.mediaPlayPause ||
        key == LogicalKeyboardKey.mediaPlay ||
        key == LogicalKeyboardKey.mediaPause) {
      if (event is KeyDownEvent && hasPlayer) {
        if (key == LogicalKeyboardKey.mediaPlayPause) {
          if (canPlay?.call() ?? true) {
            plPlayerController.onDoubleTapCenter();
          }
        } else if (key == LogicalKeyboardKey.mediaPlay) {
          if (canPlay?.call() ?? true) {
            plPlayerController.play();
          }
        } else {
          plPlayerController.pause();
        }
      }
      return true;
    }

    // 播放页菜单键：切换全屏
    if (key == LogicalKeyboardKey.contextMenu) {
      if (event is KeyDownEvent) {
        final isFullScreen = plPlayerController.isFullScreen.value;
        if (isFullScreen && plPlayerController.controlsLock.value) {
          plPlayerController
            ..controlsLock.value = false
            ..showControls.value = false;
        }
        plPlayerController.triggerFullScreen(status: !isFullScreen);
      }
      return true;
    }

    return false;
  }

  /// 首页遥控器包装：仅监听菜单键 / F5 刷新，不拦截方向键和 OK 键进入视频
  static Widget wrapHome({
    required Widget child,
    required VoidCallback onRefresh,
  }) {
    return Focus(
      canRequestFocus: false,
      onKeyEvent: (node, event) {
        if (event is KeyDownEvent &&
            (event.logicalKey == LogicalKeyboardKey.contextMenu ||
                event.logicalKey == LogicalKeyboardKey.f5)) {
          onRefresh();
          SmartDialog.showToast('正在刷新首页推荐');
          return KeyEventResult.handled;
        }
        return KeyEventResult.ignored;
      },
      child: child,
    );
  }
}
