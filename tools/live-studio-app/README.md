# 实况工坊（LiveStudio）独立手机应用

纯本地离线、零 FFmpeg 体积膨胀的独立实况照片制作与分享应用（Android `com.zwm.livestudio` / iOS `com.zwm.livestudio`，v1.1.1），与「团队工作相册」共用 `tools/live-photo-core/` 原画无损静态实况核心：
- 静态封面采用纯元数据封装（JPEG/HEIC 零解码重压缩、零尺寸缩水、完整保留 EXIF 方向与 ICC），PNG/WebP 全分辨率高质量保真转换；
- 动态视频支持 3 档画质（流畅 `1080P` / 高清 `1440P` 默认 / 原画 `2048P`）与硬件编码器自动降级，支持单张失败重试与无损状态报告。

## 核心能力
- **处理引擎偏好（源码候选）**：智谱优先 / 仅本地 / Google Flow，当前实际处理仍为本地；在线模型待接入及授权验收。
- **LIVE 快捷效果胶囊（源码候选）**：点击或长按滑选独立效果，不改变显式转换与分享语义，等待真机验收。
- **本地相册式选图**：直接读取手机本地相册网格浏览、按目录筛选、多选或通过系统分享把图片送入「实况工坊」。
- **纯硬件离线生成**：
  - Android：OpenGL ES 2.0 亚像素双线性插值 + `MediaCodec` (`video/avc`) + `MediaMuxer` 硬件编码 MP4，纯 Java 封装 Google Motion Photo V1/V2 XMP 写入系统相册 `Pictures/实况工坊`。
  - iOS：`CoreGraphics` + `AVAssetWriter` (H.264 `.mov`) + `ImageIO` (`ContentIdentifier`) + `PHAssetCreationRequest` 保存原生 Live Photo。
- **10 种自然微动预设（第10种为待验收源码候选）**：默认「自然手持微动（推荐）」(`1.018x` / `1.6s`) 与「几乎静止（极微呼吸）」，第二位新增「自然推近·轻晃侧移」（1.116× / 2秒），外加轻柔推近/拉远、四向微移与温和手持轻晃，可在顶部效果栏直接切换。
- **即转即分享**：一键「转实况并分享」，直接拉起系统分享给小红书、抖音或微信，对方收到即识别为动态实况照片。

## 本地构建 Android Release

本地 Gradle 包使用 debug 签名，仅用于候选检查。正式 APK 由 GitHub Actions 使用 Actions Secrets 中的旧、新签名材料签名，并附带 APK v3 lineage；Android 9+ 可从旧版原位升级，Android 8.0/8.1 保留历史签名兼容路径。不要分发本地 Gradle 输出。

```powershell
Set-Location tools/live-studio-app/android
gradle :app:testDebugUnitTest :app:assembleRelease :app:lintRelease
```
