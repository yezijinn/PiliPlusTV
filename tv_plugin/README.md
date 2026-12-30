# PiliPlusTV 非破坏性插件改造说明

本改造采用 **完全非破坏性插件架构**：日常仓库中**不修改上游 `bggRGjQaUbCoE/PiliPlus` 的任何源码文件**，仅在编译时通过脚本注入最小挂钩点，编译结束即可一键还原。这样无论上游如何更新，自动同步都不会产生合并冲突。

## 新增文件清单

| 文件 | 作用 |
| --- | --- |
| `lib/plugin/piliplus_tv/piliplus_tv.dart` | 插件入口与首装 TV 默认设置初始化（幂等，不覆盖用户修改） |
| `lib/plugin/piliplus_tv/rcmd_date_filter.dart` | 首页推荐发布日期筛选（默认 3 天，可选 `3 / 7 / 14 / 30` 天 + 连续补拉） |
| `lib/plugin/piliplus_tv/tv_remote.dart` | 安卓电视遥控器按键指令增强 |
| `tv_plugin/inject.py` | 构建期注入 / 还原 / 状态检查脚本（支持 `apply` / `revert` / `check`） |
| `.github/workflows/tv_build.yml` | 自动同步上游并编译合并版安卓 APK（`armeabi-v7a` + `arm64-v8a`） |

## 电视遥控器指令

- **首页 菜单键 (`ContextMenu` / `F5`)**：刷新首页推荐
- **播放页 OK / 确认键 (`Select` / `Enter`)**：播放 / 暂停（直播保留发弹幕）
- **播放页 方向键 上 / 下**：音量精细调节 `±1%`（长按每 `150ms` 累加 `1%`）
- **播放页 媒体键 (`MediaPlayPause` / `MediaPlay` / `MediaPause`)**：播放 / 暂停控制
- **播放页 菜单键 (`ContextMenu`)**：切换全屏
- **播放页 返回键**：沿用上游 `popScope`，全屏时先退出全屏，再按返回首页

## 本地构建与验证

```bash
# 1. 注入插件
python3 tv_plugin/inject.py apply
python3 tv_plugin/inject.py check

# 2. 编译合并版安卓 APK（32 位 + 64 位，不拆分）
flutter build apk --release --target-platform android-arm,android-arm64

# 3. 还原上游文件（保持仓库零污染）
python3 tv_plugin/inject.py revert
```

Windows PowerShell 中将 `python3` 替换为 `python`。

## GitHub Fork (`yezijinn/PiliPlusTV`) 配置清单

1. 将上述新增文件提交并推送到 `yezijinn/PiliPlusTV` 的 `main` 分支。
2. 在仓库 **Settings → Actions → General → Workflow permissions** 中选择 **Read and write permissions**（用于自动同步上游提交并发布 Release）。
3. （可选）如需固定签名以支持覆盖安装，在 **Settings → Secrets and variables → Actions** 中添加：
   - `SIGN_KEYSTORE_BASE64`（`release.jks` 的 Base64）
   - `KEYSTORE_PASSWORD`
   - `KEY_ALIAS`
   - `KEY_PASSWORD`
   未配置时会自动使用默认 debug 签名出包，开箱即用。
4. 在 **Actions** 页面手动触发 **PiliPlusTV Auto Sync & Android APK Build** 即可立即构建；此后每天北京时间 10:00 会自动检查上游更新并仅在有新提交时重新构建发布。
