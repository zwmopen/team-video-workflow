# 源码、构建与恢复说明

## 源码唯一真源

- 公开源码仓库：`zwmopen/team-video-workflow`
- 默认分支：`main`
- 项目目录：`tools/device-share-hub`
- 三端源码：`windows-native/`、`android/`、`ios/`
- 自动构建：`.github/workflows/device-share-hub.yml`
- Android 公开更新仓库 `zwmopen/gallery-updates` 只是 APK 更新通道，不是源码仓库。
- V3.4 手机安装包发布：`zwmopen/gallery-updates` Releases；当前版本和对应源码提交见 `MAINTAINER_HANDOFF.md`。

## Android 签名与密钥轮换

- 私钥文件和口令不得进入 Git、源码 ZIP 或普通构建产物；仓库只保留公开的 APK signing lineage 文件 `android/app/signing/signing-lineage`。
- 旧签名材料曾在公开仓库和源码快照中出现，按已泄露密钥处理；移入 Actions Secrets 不能撤销被复制的历史副本。
- GitHub Actions 从 `zwmopen/team-video-workflow` 的 Actions Secrets 读取旧、新签名材料。Release APK 先由 Gradle 生成，再由 `apksigner` 按 lineage 重签并分 API 区间验签；不要发布未经该步骤处理的 Gradle 中间 APK。
- Android API 28 及以上使用新的签名证书，沿 lineage 接受已安装旧版并原位升级；API 26–27 保留旧签名兼容 minSdk 26。升级完成后，旧签名的回滚能力在 lineage 中关闭。
- 本地 `build-local.ps1` 产物只供候选检查，使用本机 debug 签名，不可当作正式升级包；正式安装包以 GitHub Actions Release 为准。

每个正式版本都必须能从 Git 标签定位到源码，并在 Release 同时提供安装包、显式源码 ZIP、校验值和说明。不能只上传 EXE、APK 或 IPA。

## 云端构建

构建账号按 `zwmopen` 主账号 → `rpgzwm` 第一备用 → `idmzwm-sys` 第二备用切换。三套账号都只是构建额度和发布授权的备用，不形成三份源码真源；主仓库仍是 `zwmopen/team-video-workflow`。

推送涉及 `tools/device-share-hub/**` 的提交后，GitHub Actions 自动执行。main 推送只有在 Windows、Android、iPhone 三个构建任务都成功后，才会进入 Android 公共发布任务：

- Windows 11/10 x64：Visual Studio 2022 + CMake，生成原生便携 EXE；
- Android：JDK 17 + Gradle 9.4.1 + Android SDK 36，运行单元测试、Lint 并生成 APK；
- iPhone：macOS 15 + Xcode + XcodeGen，编译测试目标、真机 SDK 包并生成未预签名 IPA；
- Android 额外生成版本化 APK、`SHA256SUMS.txt` 和 `android-release-metadata.json`；
- 使用 Actions Secrets 中的签名材料完成 APK 签名轮换，并使用 `GALLERY_UPDATES_TOKEN` 更新 `zwmopen/gallery-updates` Release 和 `latest.json`；
- 仓库质量与密钥扫描。

因此“源码推送”和“安装包发布”是同一条流水线：源码提交进入 main，云端构建验证，验证成功后发布同一份 APK。没有版本号/版本码变化的源码提交不会凭空产生可升级版本；正式升级必须递增 Android `versionCode`。

CI 生成的 IPA 不含 Apple ID、证书、设备 UDID 或密码，安装时由 Sideloadly/AltStore 使用用户自己的免费 Apple ID 重新签名。

## 本地职责边界

当前 Windows 主机已具备 Java、Gradle 9.4.1、Android SDK 36 和 build-tools 36.0.0，可通过 `build-local.ps1 -AndroidOnly` 本地生成 Android **候选包**。脚本会运行 Android 单测、Release 构建、Release Lint、权限/`debuggable` 检查、APK 签名验证并生成版本、哈希元数据。本地 APK 使用 debug 签名，不包含正式签名 lineage，不能覆盖升级或分发；正式可分发构建以 GitHub Actions 同一提交的构建与发布记录为准。

Android Gradle 插件不接受包含非 ASCII 字符的 Windows 项目路径。`build-local.ps1` 遇到这类路径时，会把 Android 源码（不复制旧的 `.gradle`、`build`、`out`）暂存到 ASCII 临时目录，在那里完成构建和检查，再把已核验 APK、SHA-256 和元数据写回项目的 `android/out/`。成功后脚本会校验路径范围并清理临时目录；构建失败则保留临时目录供诊断。项目配置启用 Gradle 任务输出缓存，GitHub Actions 的 Android job 通过 `setup-java` 缓存 Gradle 依赖和用户级缓存。

**当前 Windows 主机边界**：没有 Xcode/Swift，因此 iOS 编译必须使用 macOS/Xcode 云端 job；IPA 下载后仍可在本机通过 Sideloadly/AltStore 签名并安装。主机没有 CMake，因此 Windows 原生包也走 `windows-2022` 云端 job。当前本地完整构建入口是 `-AndroidOnly`，不要用默认入口误判 Android 工具链不可用。

构建空间分为共享工具和应用产物，不能把全局缓存都算成本项目：本次机器审计的 Android SDK 约 0.54 GB、Gradle 缓存约 0.75 GB、Gradle 9.4.1 发行版约 0.14 GB，合计约 1.43 GB，均可供其他项目复用。当前候选项目已有的 Gradle/构建目录约 3.8 MB，版本 APK 约 0.88 MiB；成功构建的 ASCII 暂存目录会自动删除。构建缓存可能随之后编译增长，不要为节省单个项目空间误删共享 Gradle 缓存。

```powershell
cd D:\AICode\AI\repos\team-video-workflow
powershell -ExecutionPolicy Bypass -File .\tools\device-share-hub\scripts\build-local.ps1
```

只检查单个平台：

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\device-share-hub\scripts\build-local.ps1 -AndroidOnly
powershell -ExecutionPolicy Bypass -File .\tools\device-share-hub\scripts\build-local.ps1 -WindowsOnly
```

### Windows

```powershell
cmake -S tools/device-share-hub/windows-native -B tools/device-share-hub/windows-native/build -G "Visual Studio 17 2022" -A x64
cmake --build tools/device-share-hub/windows-native/build --config Release
```

### Android（本地候选构建）

在仓库根目录执行下面的命令。当前脚本会自动找到本机 JDK、Gradle 9.4.1 和 Android SDK 36，并完成单测、Release 构建、Lint、安全检查、哈希与元数据生成：

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\device-share-hub\scripts\build-local.ps1 -AndroidOnly
```

正式 APK 还必须用 Android build-tools 核对：包含
`android.permission.REQUEST_INSTALL_PACKAGES` 和 `android.permission.FOREGROUND_SERVICE_DATA_SYNC`，但不含特权 `INSTALL_PACKAGES` 或 `application-debuggable`；`apksigner verify` 的 v2/v3 检查也必须通过。更新由应用自有 HTTPS 服务断点下载并校验，用户从应用通知进入系统安装器，最终安装确认仍由 Android 完成。

### iPhone

iPhone 本地编译需要 macOS、Xcode 和 XcodeGen；Windows 电脑直接使用云端 IPA：

```bash
cd tools/device-share-hub/ios
xcodegen generate
xcodebuild -project Album.xcodeproj -scheme Album -sdk iphoneos build
```

## 恢复顺序

1. 从私有主仓库克隆 `main`，或检出 Release 对应标签。
2. 先读项目 `README.md`、本文件、兼容矩阵和交接文档。
3. 使用 GitHub Actions 重建三端安装包；不要依赖本机遗留的旧 build 目录。
4. Android 必须保持 `com.zwm.gallery` 与原签名升级链；iPhone 保持 `com.zwm.album`；不能按手机型号另开分叉包。
5. 发布前核对源码提交、版本号、安装包、校验值、更新清单和 Release 一致。

本机仅保留工作源码和当前 Windows 便携版即可。旧 APK、旧 IPA、旧 EXE、CI 下载目录与本地 build 目录都属于可重建产物，可在确认云端发布完整后清理。

## 安全边界

源码和文档可以入库；Apple ID、密码、验证码、Token、Cookie、设备 UDID、配对记录、用户作品、诊断原始日志和个人绝对路径不得进入 Git 或 Release。诊断与案例只保存脱敏结论。
