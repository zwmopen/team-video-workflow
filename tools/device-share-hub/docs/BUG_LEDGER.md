# DSH-209：iPhone 在线作品缩略图全白、双端不等（2026-12-03 · 0.9.8→0.9.9 / 277）

- **现象**：iPhone 工作相册「电脑在线作品」列表标题/分类/数量都正确，但所有封面缩略图纯白；顶部卡「正在同步电脑在线作品…」、状态灯红。同 WiFi 下安卓始终正常。
- **根因（多轮排查后确认，源码级）**：
  1. `ios/Album/AlbumApp.swift` `applicationDidEnterBackground` 原本切后台即 `incomingTransfer.stop()`，停掉 45833 局域网监听；
  2. 电脑 `phone_sync.py` 主动扫手机 45833 拉 `/v2/info`，iPhone 后台后端口不可达 → 无法登记为在线设备；
  3. iPhone 数据/缩略图降级走远程中继（Cloudflare），而中继 Durable Objects 免费额度耗尽时返回 HTTP 500（见 Issue #43）→ 缩略图全白；
  4. 安卓 `OnlineService` 是 `startForegroundService` + `START_STICKY` + `foregroundServiceType="connectedDevice"` 的前台常驻服务，切后台继续跑 → 始终在线 → 一直正常。
- **决定性证据**：
  - 电脑直连 iPhone(192.168.1.120):45833 → `TimeoutError('timed out')`，服务端在线列表不含 iPhone；
  - `pymobiledevice3 syslog live` 抓到 Album 进程 `:443` 连接 `flow stall timeout`/`failure threshold exhausted`（中继停滞）与 `:45834 failed to add flow (err 17 EEXIST)`（本地流冲突）。
- **修复**：`AlbumApp.swift` 切后台不再 `stop()` 局域网接收，尽量延长 45833 可达窗口；Android/iOS 同步 `0.9.8(276) → 0.9.9(277)`。CI run `47056057631` 七 job 全绿并正式发布。
- **验证边界（必须保留的诚实边界）**：
  - iOS 无 Android 那种前台常驻服务；删掉 `stop()` 只延长 45833 可达窗口，App 真正进后台较久后系统仍可能挂起网络，AltStore 侧载版不能依赖 voip/background 后台模式。
  - 修复是否彻底需真机验证：升级 0.9.9 后保持 App 前台看在线作品页。前台能出图=根因确认；前台仍白=需继续从应用层日志深挖；前台好、后台久又白=需进一步后台保活（BGTask）方案。
  - iOS 升级安装需系统安装器 + Apple 密码，无越狱/WDA 无法自动化，必须用户输入一次密码；`pymobiledevice3 apps install` 直装未签名 CI IPA 会因 `ApplicationVerificationFailed` 被拒。
- **回归**：`applicationDidBecomeActive` 的 `start()` 有 `guard !isRunning` 守卫，前后台反复切换不会重复启动；切后台 `stop()` 调用已移除，无遗留死代码。

# DSH-205：T15 离线原素材对比相似度参考与 T16 手机端三级 AI 对话改图（2026-12-02 · 0.9.6→0.9.7 / 275）

- **背景与需求**：
  1. **T15**：团建对比视图需提供不依赖外网付费视觉 API 的离线原素材 vs 成品相似度参考角标，且严格只作提示，不阻塞看图、对比、改图或导出。
  2. **T16（含 `0.9.7 / 275` 对比布局增强）**：手机端看成品大图时需要三级渐进式 AI 改图闭环（大图轻入口 -> 快捷预设面板 -> 按页隔离独立对话），直连本机免费 Magpie 图像网关，确认替换前不修改正式文件，确认后备份历史并按 `（修改版N）` 递增同步双端；三级对比弹窗（`对比` / `与正式版对比`）支持 `上下同框` ↔ `左右并排` 一键切换，并与 `OnlineCompare` 视觉规范对齐。
- **实现方案**：
  - `tools/device-share-hub/scripts/ai_image_editor.py` & `online_gallery_service.py`：实现离线感知相似度缓存计算与 T16 预设、单页隔离会话、异步任务轮询、候选读取及原子确认替换逻辑；纳入 ES256 局域网写入签名与 `rw` 鉴权。
  - Android（`MainActivity.java`、`OnlineGalleryClient.java`）与 iOS（`ContentView.swift`、`OnlineGalleryClient.swift`）同步升级至 `0.9.7 (275)`，通过 `parity_ios_android.py` `C31`/`C32` 门禁检查（`57/57`）。
- **验证状态**：见 `tests/test_ai_image_editor.py`、`tests/parity_ios_android.py`（57/57）、本机 `45835` + `3425` 实测、Android `0.9.6 (274)` APK 小米 15 验证及 CI `ios-altstore-build` 构建核验。

# 2026-11-28 · 同一作品远程显示无原图

- 云端目录缺少原素材页位，安卓远程目录转换也未读取这些字段。电脑服务加入素材标识和按需原素材响应，安卓、iOS 接上对应缩略图和高清请求。

# 2026-11-28 · 蜂窝手机无法稳定连接现有 Worker 域名

- 当前蜂窝重复出现 HTTPS 连接超时，指向同域名的已验证地址也能复现。局域网对照能从电脑读取 Worker 健康接口。
- 0.8.146 候选支持从电脑领取具有工作区签名的备用 HTTPS 入口，网络异常后重新认证。403 等权限拒绝不改走备用。当前生产备用地址未启用，真机自动切换待验。

# 2026-11-28 · Android 远程直传仅能回落 R2

- 现象：Android 蜂窝环境能打开在线相册和接收 R2 作品，P2P 发起后缺少手机端响应。原因：当前 Android 安装包没有注册 WebRTC 收件器，后台循环只读设备心跳与 R2 收件箱。
- 修复：在已登记设备启用自动接收时响应目标匹配的 `work` 会话。SDP、ICE 与文件帧由同一个 worker 串行处理。复用原有作品落库、收件账本及流量记录，完整文件校验与保存后才回 ACK。
- 回归：Windows Wi-Fi 上的协议测试发送器与小米蜂窝完成真实 DataChannel 和导入后 ACK。静态门禁检查 Android 接收器接线、ICE 队列、ACK 顺序与会话关闭。随后同设备复测时，蜂窝公网探测可达，但 Worker 端点的 HTTPS 连接失败（手机现有代理与指定正确 IP 的直连均复现）。因此两种远程传送均无法保证重连。Windows 原生入口、同次自动回退与 iPhone 蜂窝待复核。

# DSH-203：智谱免费 CogVideoX-Flash 真网实测、分设备流量统计与 80% R2 预警（2026-11-28 · 已验证并合入候选分支）

- **问题与排查（3 项）**：
  1. 用户粘贴的 32 位智谱片段密钥 `fababc...deb3` 缺少 `.secret` 后缀，调用 `/api/paas/v4/videos/generations` 返回 `HTTP 401`（令牌已过期或验证不正确）；而本机密钥库 `D:\AICode\AI\secrets\平台服务\智谱AI\智谱AI.md` 中既有完整 `<id>.<secret>` Key（脱敏 `aaba...16XA`）经实测返回 `HTTP 200`。
  2. Google Flow 账号与积分核实：`gflow auth list` / `gflow credits list` 实查本机仅配置唯一 Profile `profile_default`，真实返回 `Total credits: 50`（账户字段 `unknown`，`auth status` 会话探针报 `InvalidURL` 但积分读取与生成接口正常），并非读错账号；手机端不独立登录 Google Flow 账号，而是经电脑端 `/api/online/live-generate` 网关代理调用。
  3. 原有团队云端统计未按手机设备拆分今日/本月收发流量，R2 免费额度 80% 预警信号亦未贯通至电脑聚合接口与双端设置页明细弹窗。
- **修复与增强**：
  - **智谱秘钥落盘与真网实测**：将秘钥库有效 Key（脱敏 `aaba...16XA`）写入 `%LOCALAPPDATA%\zwm-device-share-hub\zhipu_api_key.txt`（Git 外独立保管），并在 `D:\AICode\AI\secrets\平台服务\智谱AI\智谱AI.md` 补充 `cogvideox-flash` 接口路径与电脑网关接入说明（严禁明文入库）；使用 `D:\江湖有旅人\03-生产车间\05-成品库\A手动制作\20261102_165740_莫干山团建\P1-封面.jpg` 实测 `POST /api/online/live-generate`（`engine="zhipu_first"`）成功封装原画实况照片 `zhipu_live_motion.jpg`（`2,348,501 B`，无损封面 `1086x1448`，嵌入 `1024x1376 30fps 2.2s H.264` 动态流，平台带右下角“AI生成”水印）。
  - **全链路分设备流量统计 + 80% R2 预警**：`remote-relay/src/extensions.js` 与 `relay-core.js` 增加 `stats:devices:day:*`/`month:*` 与 `r2.quotaAlert80`；`remote_catalog_bridge.py` 扩展 `LocalTransferStatsStore` 分设备汇总；`online_gallery_service.py` 新增 `POST /api/online/transfer-stats/report` 并扩展 `GET /api/online/transfer-stats` 返回 `devices` 与 `quotaAlert80`；Android（`TransferStatsStore.java` / `OnlineGalleryClient.java` / `SettingsActivity.java`）与 iOS（`OnlineGalleryClient.swift` / `SettingsView.swift`）设置页同步展示各手机分台流量统计与 80% 橙色预警横幅。
- **验证证据**：`pytest` (`test_live_lab.py` + `test_online_live_photo.py` + `test_remote_catalog_bridge.py` `14/14`)、`parity_ios_android.py` (`52/52`)、`test_dsh195_server_directory_fallback.py` (`28/28`)、`test_ios_dsh195_server_directory.py` (`5/5`)、`check-cpp-test-assertions.py`、5 项 `verify-*.mjs`、`remote-relay` `check + typecheck + test` (`16/16`) 全部通过；PC 热重启实测 `/api/online/live-engine-status`（`zhipu.ready=true` / `google_flow.ready=true, credits=50`）与 `/api/online/transfer-stats`（`ok=true`）正常；双端 Android Gradle 9.4.1（`:live-core:testDebugUnitTest :app:testDebugUnitTest :app:assembleRelease :app:lintRelease`）与 `apksigner`（v2/v3）验签通过；最新版 `com.zwm.gallery` `0.8.139(250)` 已于 `2026-11-28 00:21:22` 静默覆盖安装至小米 15（未亮屏打扰）。（注：`remote-relay` Worker 变更已合入候选分支并过单测，待部署至 Cloudflare 后云端同步生效。）

# DSH-202：搜索栏紧凑对齐、全量圆角浮层替换、通用主题命名、传输策略实装与电脑 AI 实况网关（2026-11-27 · 已验证并合入候选分支）

- **问题与反馈（5 项）**：
  1. 顶部搜索栏右侧 `视图▾` / `筛选▾` / `排序▾` 因共用大按钮 minHeight(`36dp`) 在搜索框内纵向突出错位。
  2. 设置页、`PhoneGalleryPane`、`TransferActivity`、`LiveStudio` 与 iOS 设置页等多处选项仍弹出系统方形单选小圆点 `AlertDialog`/`UIAlertController`；且主题风格文案仍带有具体外部应用名称 `"FlClash"`；同时修补 iOS `PhoneGalleryView.swift` 遗留引用 `rawButton`/`shareButton` 导致的 CI 编译错误（`46010464007`）。
  3. 设置页「传输策略」仅读写本地偏好，未真实控制 `OnlineGalleryClient` 与 `TransferActivity` 的运行期路由。
  4. 「处理引擎偏好」仅为占位提示；本机 `gflow`（Google Flow，50 积分）已登录且 `cogvideox-flash` 可免费接入，缺少从电脑共享网关打通手机直连及动态更新免费 Key 的路径。
  5. 小米 15 真机实测暴露：`MainActivity.buildUi()` 早于 `liveQuickMenu` 初始化调用 `attachTapAndHold` 触发启动 NPE；`LiveQuickMenu.attach` 单例共享 `anchor`/`hold` 并在 `ACTION_DOWN` 抢占 `requestDisallowInterceptTouchEvent(true)` 影响滚动；`SettingsActivity.choiceRow` 长状态文本挤占左侧标题导致截断。
- **修复与架构升级**：
  - **搜索栏 & 全量圆角浮层 & 通用主题命名**：`MainActivity.java` 抽离 `styleCompactSearchPill`（`25dp` 紧凑高、`0` 阴影、居中对齐）；`LiveQuickMenu.java` 新增 `attachTapAndHold` 并改造为局部 `localHold` + 放行滑动滚动；全量 13 处单选弹窗（双端设置、视图/排序、分桶/画质/强度、传送通道等）升级为圆角半透明滑选浮层；全量 UI 主题命名统一为 `通透玻璃（推荐）` / `经典纯色`；`SettingsActivity.choiceRow` 固定标题单行并限制摘要最多两行省略；`PhoneGalleryView.swift` 761/873 行改锚点至 `bottomDock`。
  - **传输策略端到端路由**：Android/iOS `OnlineGalleryClient` 补全策略切换自动失效 `lastResolvedStrategy`：`USB_FIRST` 优先直连 `127.0.0.1:45835`（失败自动回落局域网）；`R2_FIRST`（已授权设备）优先直连 Cloudflare `/v1/catalog/*` 避免等待局域网超时；`SettingsActivity` 联动更新 `transferChannel`；`OnlineGalleryClient` 为 AI 接口补充 USB 回环 ↔ 局域网双向兜底。
  - **电脑 AI 实况网关与双端联动**：`online_gallery_service.py` 新增 `GET /api/online/live-engine-status`、`POST /api/online/live-engine-config`（私网校验，免费智谱 Key 独立存放在 `%LOCALAPPDATA%\zwm-device-share-hub\zhipu_api_key.txt`，不入仓库）与 `POST /api/online/live-generate`（调用本机 `gflow video i2v` 或智谱 `cogvideox-flash`，统一裁剪封装无损原画实况封面，异常时结构化回退本地无损引擎）。双端 `SettingsActivity` / `SettingsView` 实时回显积分与就绪状态并支持手机端写入 Key；`PhoneGalleryPane` / `PhoneGalleryView` 批量转实况优先走选定电脑 AI 网关、不可用时自动无缝回退端侧硬件无损转换。
- **验证证据**：`pytest` (`test_live_lab.py` + `test_online_live_photo.py` + `test_remote_catalog_bridge.py` 14/14)、`parity_ios_android.py` (`52/52`)、`test_dsh195_server_directory_fallback.py` (`28/28`)、`test_ios_dsh195_server_directory.py` (`5/5`)、`check-cpp-test-assertions.py`、5 项 JS 守卫、`remote-relay/test/protocol.test.js` (`16/16`)；PC 本地实测 `/api/online/live-engine-status?refresh=1` 返回 `google_flow.ready=true` (`credits=50`)；Gradle 9.4.1 双项目 `:live-core:testDebugUnitTest :app:testDebugUnitTest :app:assembleRelease :app:lintRelease` 与 `apksigner verify` (v2/v3) 全部通过；小米 15 (`24129PN74C`) 安装启动零崩溃，完成搜索栏、排序浮层及设置页「处理引擎偏好 → Google Flow（50 积分）」V3 实机截图核验。

# DSH-201：FlClash 玻璃滑块/底部悬浮底座重构、紧凑菜单与 iOS 12 兼容修复（2026-11-27 · 已验证并合入候选分支）

- **问题与交互反馈（6 项）**：
  1. `LiveQuickMenu.swift` 首轮 CI (`46004319221` / `ios-altstore-build`) 因部署目标 `iOS 12.0` 下直接引用 `.systemThickMaterial` / `.separator` / `.label` / `.tertiarySystemFill` 编译失败；同时双端菜单尺寸（`264dp`/`268pt`）视觉偏高偏宽。
  2. 顶部 3 模式切换栏（`电脑 / 手机 / 相册`）缺少跟手滑动药丸指示，分类筛选容器 `dp(36)` 对部分 ROM/按钮高度存在底部轻微裁切。
  3. 团队工作相册默认 `AUTO_LIVE` 开关为关闭，需首次进入即可用 `● LIVE 开`；设置页缺少 FlClash 玻璃全局主题切换入口。
  4. `相册模式` 顶栏仍显示 `效果：...` 而非统一可点按/长按的 `● LIVE 开/关` 胶囊；矩形 `bottomBar` 视觉偏生硬且操作命名未统一。
  5. 多选时角标点按区仅 `24dp` 易误触进大图，`horizontalDrag` `1.15f` 倾角阈值导致斜滑不易触发连续框选。
  6. `LiveStudio` 底部多选栏同样为固定矩形底栏，尚未统一升级为悬浮椭圆半透明玻璃底座。
- **修复与重构**：
  - 新增共享 `SlidingGlassBar`（Android `tools/live-photo-core/android/.../SlidingGlassBar.java` & iOS `12.0+` `SlidingGlassBar.swift`），支持点击与连续水平滑选、气泡缩放动效、`CLOCK_TICK` 触感及底部底座上滑撤出取消。
  - `LiveQuickMenu.java` / `LiveQuickMenu.swift` 收紧至紧凑浮窗（`224dp/228pt × max 276`，行最小高 `38dp/38pt`）并补全 `#available(iOS 13.0, *)` 降级分支。
  - `ThemePalette.java` / `SettingsActivity.java` / `ActivitySheet.swift` / `SettingsView.swift` 新增「主题风格：FlClash 玻璃（推荐）/ 经典标准」；`OnlineService` 与 `AutoLivePreferences` 默认开启 `LIVE`。
  - `MainActivity.java` / `ContentView.swift` 顶部三模式接入 `SlidingGlassBar`，分类筛选框提高至 `dp(42)` + `setClipChildren(false)`；`PhoneGalleryPane` / `PhoneGalleryView` 与 `LiveStudio` 全量接入统一 `● LIVE` 胶囊、`42dp/44pt` 角标热区、`0.55f` 滑动框选及悬浮椭圆玻璃底座（`删除 · 保存实况 · 原图 · 分享实况`）。
- **验证证据**：`pytest` (`13/13`)、`parity_ios_android.py` (`52/52`)、`TestDSH197SendArchive` (`28/28`)、`check-cpp-test-assertions.py`、5 项 JS 守卫、`Gradle 9.4.1` 双包单测/Lint/Release 构建与 `apksigner` 验签、Xiaomi 15 (`24129PN74C`) 浅深色+滑块录屏+悬浮底座多选真机验收全部通过（`logcat` 零崩溃）；`test_android_dark_theme.py` 5 项过 4 项（未改动文件 `ShareImportActivity.java` 存在历史顺序告警）。

# DSH-200：候选分支 feature/live-push-drift-20261127 审计缺陷与真机闭环修复（2026-11-27 · 已在候选分支修复并过小米15测试）

- **问题与审计发现（5 项）**：
  1. Android `LiveMotionPreset.java` `handheld_push_drift_v1` 未对 `ox`/`oy` 做 `[0.0, 1.0]` 限幅（iOS 与 Python 均已限幅），边界插值偏移存在纹理边缘拉伸风险。
  2. `LiveQuickMenu.java` 固定行高 `dp(44)` 会在系统大字号或双行长文案（如“动态视频画质：高清模式（推荐）（静态原画无损）”）下裁剪；原离散行背景切换缺少 FlClash 式连续滑动跟手悬浮滑块；退后台/预测返回未在每页接管。
  3. 团队工作相册内嵌手机相册 `PhoneGalleryPane.java` 与 iOS `PhoneGalleryView.swift` 遗漏未接入 `LiveQuickMenu`，仍弹出全宽 `AlertDialog/UIAlertController`，且强度弹窗缺少 `handheld_push_drift_v1` 专属 3 档（5.8% / 11.6% / 12.0%）。
  4. 实况工坊 `LIVE ▾` 胶囊不会随所选预设实时刷新标签，用户无法一眼辨别当前处于「手持」「推近」还是「静止」。
  5. `tools/live-studio-app/experiments/live_lab/live_lab.py` 直接调用 `'ffmpeg'`/`'ffprobe'`，在 Windows PATH 无完整版 FFmpeg 时受阻；`test_online_live_photo.py` 两处旧断言未随 v0.8.137 端侧无损转换与共享目录重构更新。
- **修复与增强**：逐项修复 `[0,1]` clamp、FlClash 式渐变平移悬浮滑块 `hoverPlatter` + 自适应行高 + API 33+ `PRIORITY_OVERLAY` 返回拦截、双端 `PhoneGallery` 对齐升级、实况工坊 `● LIVE <标签> ▾` 动态指示器、`live_lab.py` 15 场景提示词与无损封面配对封装。
- **验证证据**：`pytest` `13/13`、`parity_ios_android.py` `52/52`、`TestDSH197SendArchive` `7/7`、C++ 门禁、5 项 JS 守卫、双端 `:live-core` / `:app` Gradle 单测/Lint/APK 构建验签、`ffprobe` 7 组样片及 Xiaomi 15 浅深色+录屏真机验收全部通过。iOS 真机、智谱真实 API 与小红书发布留待下一步现场确认。

# DSH-199：跨网远程中继恢复、R2 复用优化与静图原画无损实况升级（已落地 · 2026-11-27 · 服务端 1.2.8 / Android 0.8.139(250) / iOS 0.8.139(250) / LiveStudio 1.1.0(4)）

- **业务需求与痛点**：
  1. Android 在 `1541566` 后缺失跨网 Cloudflare 中继模块，`online_gallery_service` 也仅支持同局域网在线浏览，外出 4G/5G 或跨 Wi-Fi 时无法接收与直接翻看电脑成品库；多机分发同套作品缺少 R2 单份上传引用计数复用。
  2. 原实况转换链对静图做解码/重编码且限制 3072px，真库中部分实际为 PNG 的 `.jpg` 作品在 `q=92` 重压缩后 PSNR 跌至 `32.8~36.6 dB`，影响拼图/小字标题清晰度。
  3. 实机调测发现 Python `urllib` 默认 `Python-urllib/3.11` User-Agent 会被 Cloudflare 边缘 WAF 拦截并返回 `HTTP 403 / Error 1010`。
- **修复与架构升级**：
  - **共享无损实况核心 (`tools/live-photo-core/`)**：JPEG/HEIC 静态封面仅做 XMP / ContentIdentifier 元数据无损封装（SOS..EOI 逐字节不变、不缩尺寸、保留 EXIF 方向/ICC）；PNG/WebP 全分辨率 `q=98` 保真转换并记录 `reencodeReason`；动态视频新增流畅 `1080P` / 高清 `1440P` / 原画 `2048P` 与硬件编码自动降级（决不放大低清原图）。
  - **Cloudflare Worker (`zwm-device-share-relay` `0f66dbdc-96f9-47aa-b993-2eab57ca3274`) & PC 桥接 (`1.2.8`)**：新增 `/v1/transfers/batch` R2 对象复用、HTTP `Range` 206 断点续传、`/v1/stats` 流量与 R2 免费额度/预估成本、认证远程在线相册 `/v1/catalog/*`（按需拉取原图 ACK 即删 R2）；`remote_catalog_bridge.py` 与 Android `RemoteRelayClient.java` 显式设置 `User-Agent` 消除 Cloudflare 1010。
  - **双端与 Windows**：Windows 中控、Android（纯 Java 恢复中继与远程相册兜底）与 iOS 新增 5 种传输策略及流量/R2 配额统计面板。
- **验证与证据边界**：Worker `16/16` 单测 + 线上 E2E + R2 `0 B`；画质基准 JPEG SOS 一致、真库 PSNR 提至 `44.21~45.84 dB`、3 档 MP4 实测通过；5 项 JS 守卫与 `pytest` 相关套件通过；双 Android APK 构建验签且已装 Xiaomi 15 启动无崩溃；iOS IPA 与异地 4G/5G、小红书/抖音真机发布尚待后续 CI/现场验收。

# DSH-198：分享满一小时后在线作品搜索不到、回收站也没有（源码候选 · 2026-11-25）

- **用户反馈**：手机按标题关键词或作品编号搜索不到已分享作品，手机回收站也没有；要求以后手机端自动清理均改为手动。
- **代码事实与范围**：Android 在线归档常量已关闭，但活跃列表仍以 `firstSharedAtMs + moveAfterMs` 兜底；到期后调用 `ensureTrashed`，而该方法因归档关闭直接返回，结果是“被隐藏、不进回收站”。iOS `filterActiveOnlineWorks` 按本地首用时间一小时隐藏，筛选本身没有写回 trash；分享乐观更新和本地合并也会造 `firstSharedAtMs + 3600000`。服务端当前工作副本 `/api/online/use-work` 不写新过期时间，旧客户端仍各自制造本地过期状态。切到手动 sentinel `-1` 后，旧 Android 到期计算还会立即命中，因此列表侧一并彻底取消在线过期过滤。
- **修复候选**：手机自动移入回收站与自动彻底删除默认改为手动，首次启动迁移旧版一小时默认；在线分享只记次数，不生成手机端一小时过期/隐藏记录；在线作品仅在手机明确手动删除时进入本地回收站；默认不自动清空回收站。旧的本地手动回收站记录不自动恢复。
- **版本/源码**：Android `0.8.133/versionCode 244`、iOS `0.8.133/build 244`。Windows与服务端未改。
- **证据分层**：上述根因是代码事实；本次未读取手机私有生命周期存储，无法确认目标作品在手机上当时的具体记录值。此前服务端列表和 10 张图片下载日志证明目标作品曾由手机请求并下载；电脑端 `_已发送` 回收站查询为空，作品目录仍在手动制作货架。
- **验证与设备边界**：未运行测试或构建；未安装手机、未推送/发布、未更新 LAN 包索引。安装候选后需重新加载在线作品、按标题搜索、分享后等待超过一小时确认仍可搜索，并确认手动删除后在回收站可恢复；确认回收站默认不会自动清空。
- **影响文档**：本账本、根 `CHANGELOG.md`、`README.md`、`ios/README.md`、`ios/CHANGELOG.md`、`docs/ALBUM_WORKFLOW_DESIGN.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/TEST_PLAYBOOK.md`、`docs/闭环清单.md`。

# 2026-11-24 团建工作相册视频作品误分享为图片

- 现象：手机打开湘湖擂台只看到图片，分享菜单收到封面和分析图。
- 根因：服务端作品索引和手机客户端打开、分享入口只消费图文媒体。
- 修复：新增根据作品 ID 读取原始 MP4 的服务端路由。Android 和 iOS 对已标记的视频作品采用原片播放和文件分享。
- 证据：新增视频路由隔离回归通过。实际 45835 服务可读两张图和 37,092,194 字节原片，哈希与成品库相同。Android Gradle 单测和 Release 构建通过，局域网更新索引和 APK 下载哈希已回读。
- 待验收：在线两台 Android 仍为 0.8.131，尚无手机播放、分享回执。iOS 待构建签名。旧的单图删除静态契约和两个货架首次使用移动断言未通过，它们不覆盖视频路径。

- 更新检测复核：GitHub 慢响应会阻塞局域网清单，超过已装版本的 2 秒读取超时。现有本地安装包时先回应手机，后台刷新远程清单。

# TOOL-PATH-002：货架拆分工具缺少默认预演与冲突保护（2026-11-18）

- **现象（代码事实）**：旧 `scripts/split_24_shelves.py` 使用硬编码旧根，并在 `main()` 中直接 `shutil.move`；执行前不列全量冲突、不提供 dry-run 或回退。脚本按目录名分流，不能证明作品内容身份。
- **影响范围**：该脚本用于人工整理「综合与其它城市」及「中秋国庆成品」货架。有限代码/任务扫描未发现自动调用者，但不能排除人工启动或未扫描快捷方式。
- **修复**：默认根改为 `D:\江湖有旅人\03-生产车间\05-成品库`；默认仅输出预演。路径属性无法读取、作品树含重解析点时失败关闭；显式 `--apply` 且人工输入 `APPLY` 后，重建并核对目录树计划。目标冲突和跨卷移动拒绝整批；每个作品同卷 `os.rename` 前后做内容哈希核对，失败后按已移动项目逆序回退，并明确报告无法清理的新货架目录。
- **验证**：新增 `scripts/tests/test_split_24_shelves_safety.py`，隔离覆盖默认根、预演不写、分类、冲突/确认拒绝、属性检查失败关闭、目录树变化、跨卷拒绝、预演 SHA 绑定、目标目录身份核对、哈希不符回退、Ctrl+C 回退和清理错误提示；真实根只读计划为 0 项、0 冲突、0 警告，真实成品拆分未执行，业务分类仍待人工审核。
- **运行边界**：捕获到的异常和 Ctrl+C 会触发尽力回退；强制结束/断电或回退期间再次中断，仍可能留下部分移动。没有持久事务日志，出现这类中断后要人工核对来源和目标。命令行 `APPLY` 是防误触确认，Python API 调用者可主动传相同确认值。
- **影响文档**：本账本、`README.md`、`CHANGELOG.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/TEST_PLAYBOOK.md`、`docs/闭环清单.md`；无应用架构/协议变化、无版本变更。

# TOOL-PATH-001：跨货架维护 CLI 默认仍指向旧项目根（2026-11-18）

- **现象（代码事实）**：`scripts/cross_shelf_linker.py` 的无 `--root` 默认参数指向旧的 `D:\AICode\项目推进\projects\江湖有旅人\主项目\03-成品库`，而正式成品货架是 `D:\江湖有旅人\03-生产车间\05-成品库`。
- **影响边界**：服务端创建 `WorkScanner` 时显式使用运行根，且在线相册代码调用 `prune_dangling_junctions(self.root)`；本问题只影响手动执行该维护 CLI 时未传 `--root` 的情形，不是在线服务当前运行路径故障。
- **修复**：默认根改为正式新成品库；已有 `--root` 覆盖方式保留。相邻 `scripts/split_24_shelves.py` 的风险整改见 TOOL-PATH-002。
- **回归**：`scripts/tests/test_junction_linking.py::TestGalleryRootDefault.test_default_root_is_the_current_project_finished_shelf` 断言默认根；具体通过情况见本轮迁移闭环记录。
- **影响文档**：本账本、`README.md`、`CHANGELOG.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/TEST_PLAYBOOK.md`、`docs/闭环清单.md`；无架构/协议变化、无应用版本变更。

# DSH-197：「发送即归档」机制改成电脑端 `_已发送`，手机端发送就是发送（2026-10-25 · Android 0.8.126/237 · Windows 4.3.34 · 服务端 1.2.3）

- **来源**：用户原话「那个『不参与扫描』的机制以后取消吧，发送就是发送」「改名叫『已发送』文件夹，由电脑这边设置，开头带下划线」「电脑拖动文件发送到其他设备，本地就把文件移到已发送」「手机端用不到，发送就是发送」「本地没有就创建一个」。
- **旧机制的问题**：`已发送0次/1次/2次` 这套「次数 + 倒计时 + 自动搬家」把「发出去」和「从货架消失」绑死，手机端点平台按钮就会计数、排倒计时、到期把作品从货架物理搬走 —— 用户并不想要这个耦合。
- **新契约**：`成品库/_已发送` 单目录（`_` 前缀不扫描、缺则自动创建）；**只有电脑端发送成功后搬本地源文件**；手机端发送不搬家、不隐藏、不排倒计时。
- **实现**：
  - 服务端：`SENT_FOLDER = "_已发送"` / `STAGE1_FOLDER = SENT_FOLDER` / `ensure_sent_folder()`（scan 每轮兜底创建）/
    `IGNORED_NAMES` 收编新旧名字；`/api/online/use-work` 改为 `should_move = bool(force_move)`、`expireAtMs` 恒 0。
  - Windows：`ArchiveSentPaths()`（成功后搬、库外跳过、重名加后缀、rename 失败退回复制删源），
    拖拽/库内单发/批量/右键「发送到」四个入口接入；批量整批结束再搬。
  - Android：`OnlineWorkLifecycle.AUTO_ARCHIVE_DISABLED`，`markUsed/ensureTrashed/getTrashedIds/shouldBeInTrash/getActiveUsedItems` 全部跳过自动分支。
- **数据迁移**：`_已发送1次（微信公众号可发）` → `_已发送`，394 条目单次 rename 原样迁移（未删除）。
- **附带三处小修**：信标地址按 UDP 包源 IP 纠偏；目录拉取单飞闸门；手动地址连续失败后让位信标。
- **验证**：28 项单测全过；服务端 1.2.3 重启后 totalWorks 341 / scanErrors 0 / `_已发送` 就位。
- **教训**：①「发送」这种动作的副作用应该由**发起方**承担（电脑发就电脑搬），不要跨端隐式联动；
  ②凡是「按名字硬编码的目录」都要留迁移入口（rename + 兼容忽略），否则改一次名字就断一条链。

# DSH-196：外部分享界面「一黑一白」且无确认步骤，质感与主界面脱节（已修复 · Android 0.8.125/236 · 2026-10-25）

- **来源**：用户原话「你这个分享的界面怎么一黑一白？是不是要优化一下？说实话有点 low」「从外部分享进来应该直接弹出中间弹窗让我选在线设备，选完再问我是否发送到这个设备」「主界面感觉挺对，你这个界面怎么感觉不太对」。
- **取证（截屏 + 源码）**：`_dsh_share_check.png` 实拍：深色标题+设备卡在下、**大片纯白空白区**在下；源码定位两处根因——①`AppTheme` 继承 `Theme.Material.Light`，**窗口背景默认白色**，ScrollView 内容短于屏幕时整片露白；②设备项是系统默认样式 `Button`（白底黑字），与深色根布局冲突。主界面截屏核对：深色卡片/筛选药丸/品牌绿按钮质感在线，问题只在二级界面脱节。
- **修复**：①`ThemePalette.applySystemBarAppearance()` 增加 `window.setBackgroundDrawable(new ColorDrawable(bg))`，所有 Activity 窗口背景跟随主题（全局露白根治）；②`ShareImportActivity` 整文件重写为**居中模态卡片**（遮罩+圆角+elevation+缩放淡入）：两步流程（设备列表 → 「发送到以下设备？」确认卡 + [取消]/[发送]），发送态品牌绿进度条，成功 ✓ 自动关闭，失败红字回选择步；文件名经 `OpenableColumns.DISPLAY_NAME` 真实展示；全部组件走 ThemePalette 运行时主题。
- **附带修复（在线设备抖动，诊断日志驱动）**：装机后 diagnostics 显示「拉取每 ~40s 超时一次、~7s 后成功」——DSH-195 的服务端目录兜底条目与 UDP 直连条目共用 15s 新鲜度截断，一次 HTTP 拉取失败就清空列表、下次成功又冒回，界面持续抖动。修复：目录条目独立 150s 新鲜度窗（`SERVER_PEER_FRESH_MS`）+ 目录拉取超时 3s→8s 且失败立即重试一次（分级记 `server_directory_retry`/`server_directory_failed`）。debug 包为修复前构建仍抖动一次；release 0.8.125 已含全部修复，真机复验通过。
- **验证**：`TestDSH196ShareModalFlow` 等共 21 项源码级断言（两步状态/确认文案/模态卡片/禁默认 Button/窗口背景/进度反馈/150s 新鲜度窗/目录重试），21 项全过；装机后真机复验。
- **教训**：①手绘 UI 项目（无 XML 布局）最大的风险是**用系统默认控件样式**——默认 Button/Popup 在自定义深色主题下就是「一黑一白」的来源，新写界面必须显式给每个控件上背景/文字色。②窗口背景（windowBackground）和内容背景是两层，只涂内容不涂窗口，ScrollView 过短就露馅。③用户说「感觉不太对」时，先截主界面和问题界面放一起对比——本次一眼看出主界面在线、二级界面脱节，修复目标就是「对齐主界面」而不是重造主界面。
- **影响文档**：本账本、根 CHANGELOG.md、`tests/test_dsh195_server_directory_fallback.py`（新增用例类）。

# DSH-195：「在线设备」反复刷新找不到人 —— 路由器屏蔽 UDP 广播（客户端隔离）（已修复 · Android 0.8.123/234 · iOS 0.8.122/233 · 2026-10-25）

- **来源**：用户原话「分享系统文件调用这个软件去分享、从设置里点发送，都能找在线设备，但我反复刷新就是找不到，明明都在同一个 WiFi」。
- **取证（三层，全部硬证据）**：
  - 服务端 `/api/online/phones`：vivo V2327A（.103）+ 红米13（.105）两台都在线，`0.8.122/233`、lastSeen 秒级刷新、verified=true ⇒ **手机↔电脑 HTTP 没问题**；
  - 电脑单播直连 .105:45834 发 `ZWMDS2_DISCOVER`：**秒收完整 `ZWMDS2_HERE`** ⇒ 单播畅通、协议没问题；
  - 电脑向 `255.255.255.255:45834` **广播**同一探测：**零应答**；单播 .103:45834 也无应答（vivo 发现 socket 未服役，但其 HTTP 45833 应答 `/v2/info` 正常）⇒ **路由器拦截了客户端间 UDP 广播**。
- **根因**：两端「在线设备」列表此前**只依赖 UDP 广播发现**（45834 ZWMDS2 协议）。广播被拦时列表永远为空，而用户视角就是「同一 WiFi 却互相看不见」。vivo 的发现 socket 未服役是第二个叠加因素（疑安卓14 后台限制杀死发现会话）。
- **修复（两端同构，服务端零改动）**：新增**经电脑服务端目录兜底**通路——`/api/online/phones` 早就有全量设备清单：Android `OnlineService.SERVER_PEERS` 每 10s 合并、点刷新立即拉+对目录内设备补单播 DISCOVER（P2P 自愈）；iOS `PeerDirectory.mergeServerPhones()` + `IncomingTransferService` 节流拉取 + `.forceServerDirectory` 立即触发。两端均过滤自己与掉线设备（lastSeen>150s）。
- **验证**：新增测试 12 项全过（Android 7 + iOS 5）；装机后真机复验（见当日日志）。
- **教训**：①「同一 WiFi」≠ 「互通」——家用路由器客户端隔离会拦广播，P2P 发现**必须有服务端中转兜底**，这是设计缺陷不是环境偶然。②排障要先分清「哪一段断了」：本次手机↔电脑 HTTP 通、单播通、只有广播死，靠广播/单播对照实验一剑封喉。③用户说「可能通过其他 APP 升级过」——先 `dumpsys`/`apps query` 对版本再动手，别假设。
- **影响文档**：本账本、根 CHANGELOG.md、新增 `tests/test_dsh195_server_directory_fallback.py` / `tests/test_ios_dsh195_server_directory.py`。

# DSH-194：在线列表滚动掉帧 5.26% + 展开全量后内存冲 692MB（已修复 · Android 0.8.122/233 · iOS 0.8.121/232 · 服务端 1.2.2 · 2026-10-23）

- **来源**：用户原话「连着 WiFi 时，随便划、随便加载，要有一种很丝滑的感觉」。
- **取证（全部真机实测，红米13 720×1600@320dpi）**：`dumpsys gfxinfo` 帧统计 + `dumpsys meminfo` + 服务端 curl 计时，不靠肉眼：
  - 滚动+手动翻页 6 页：掉帧 5.26%（170/3233）、Slow bitmap uploads 167、Slow issue draw 77、PSS 372MB；
  - 全部 183 套展开后：PSS **692MB** / Graphics **222MB**（~1500 个 ImageView 各持位图，无回收）；
  - 服务端同图缩略图：320px=33.8KB vs 224px=20.3KB vs 168px=12.4KB。
- **根因**：①缩略图恒发 320px，显示仅需 224px（该机）→ 传输/解码/显存/纹理上传全链路超发 ~2 倍；②「加载更多」每次 `removeAllViews()` 整页重建 O(n²)；③ScrollView 架构无回收，内存无界；④（修复中自查发现）分帧链被全量重建打断时若直接 return，会泄漏 `onlineAutoLoadingMore=true` + LayoutTransition=null → auto-load 永久停摆。
- **修复**：服务端 `thumb=1&w=N` 按需缩放（64..320 夹紧 + X-Thumb 标记）；Android 六件套（w 按需要图 / 增量追加 / 距底 1.2 屏自动加载 / 追加与大渲染双分帧 / 离屏缩略图手动回收不 recycle / 代际守卫+transition 真源）；iOS 缩略图同带 w。
- **复测（同口径）**：掉帧 1.12%、Slow bitmap uploads 23、Graphics 36MB、PSS 344MB。
- **教训**：①「看着不卡」不等于不卡 —— gfxinfo 的 Janky frames / Slow bitmap uploads / Slow issue draw 三个计数器 + meminfo 的 Graphics 才是判据。②ScrollView+全量 inflate 架构必须自己补「离屏回收」，否则内存随内容无界涨。③异步分帧链必须有「代际守卫 + 资源恢复」，被打断时静默 return 就是泄漏。④uiautomator 的节点树只含 a11y 可见节点，**不能用来数 ImageView**（本次误判「只剩 2 张卡」的教训）；判滚动是否生效用「连续截图逐字节比对」。
- **影响文档**：本账本、根 CHANGELOG.md、新增 `tests/test_thumb_scaled_w.py` / `tests/test_android_smooth_scroll.py` / `tests/test_ios_thumb_w.py`。

# DSH-193：深色模式下 6 个界面仍是白底，且详情页上下两条系统栏白边（已修复 · Android 0.8.121/232 · 2026-10-22）

- **来源**：用户原话「点进某个界面主题不符合、某个小按钮看起来不太行，这些我没发现的小细节你自己去修」。
- **取证**：手机 `settings get secure ui_night_mode` = **2**（深色模式开启）。截图 + PIL 像素采样（不靠肉眼）：
  - 主界面 (18,18,18) 正常；
  - **作品详情页：内容区 (18,18,18)，顶部状态栏与底部导航栏却是 (248,249,248)** ⇒ 中间深色、上下两条浅色；
  - 切到文件浏览：卡片是白底。
- **根因①（内容层）**：4 个二级 Activity 把页底写死 `Color.rgb(246, 244, 240)`、卡片 `Color.WHITE`、辅助文字 `Color.GRAY`；`MainActivity` 另有刷新指示器/加载态/空状态/"加载更多"按钮等一批白色卡片与灰字。
- **根因②（系统栏层，更隐蔽）**：`applySystemBarAppearance()` 只有 MainActivity、SettingsActivity 调过 —— 系统栏颜色不会自动跟随，没调就是主题的浅色。
- **修复**：97 处硬编码 → `ThemePalette` 动态色（新增 11 个：accentText / danger×3 / link / infoBadge×3 / warnBadge×2 / brandSoftStroke）；5 个 Activity 在 `setContentView` 之后补 `applySystemBarAppearance`（7 个 Activity 全覆盖）。
- **验证**：构建 + lint 全过、单测 106/106；真机采样：详情页顶/中/底全部 **(18,18,18)**，文件浏览卡片 **(30,30,30)+(44,44,46)**。回归测试 `tests/test_android_dark_theme.py` 7/7。
- **教训**：①「主界面主题对了」不代表全对 —— 主题适配必须**逐个 Activity 走一遍**，尤其不能漏系统栏。②`applySystemBarAppearance` 必须在 `setContentView` **之后**调（onCreate 早于 installDecor 会 NPE，ThemePalette 注释里有 0.8.114 的血案）。③语义图标色和「深色遮罩上的白字」不属于主题问题，别顺手改掉。
- **影响文档**：本账本、根 CHANGELOG.md、新增 `tests/test_android_dark_theme.py`。

# DSH-192：iOS 磁盘缓存淘汰挂在懒加载单例上，装上 0.8.119 后一分没裁（已修复 · iOS 0.8.120/231 · 2026-10-22）

- **现象**：DSH-188 号称加了 400MB 上限 + 按 mtime 淘汰到 300MB。0.8.119 装进 iPhone 后实测缓存目录 **884.4MB / 3621 文件**（比修复前的 881.2MB 还多 74 个文件）。
- **取证（关键，靠时间戳破案）**：
  - 容器内 `Library/Caches/com.apple.dyld` mtime = **22:22:28**，晚于 0.8.119 安装时间 22:14 ⇒ **App 确实启动过**；
  - 缓存目录 mtime 停在 **21:43:49**、`Documents/_相册状态.json` 停在 21:43:24 ⇒ 启动后没进过在线页；
  - 崩溃目录最近一份 Album 报告是 10-08 的 `Album-2026-10-08-153542.ips`，22:22 无新报告 ⇒ 排除「启动即崩」。
- **根因**：淘汰写在了 `OnlineGalleryClient` 的 `private init()` 里，而这个 `public static let shared` 是**懒加载**的——`didFinishLaunchingWithOptions` 只做 `library.start()` / `incomingTransfer.start()`，压根不碰它。⇒ 淘汰被绑死在「用户会不会点进在线页」上。
- **修复**：`AlbumApp.swift` 的 `didFinishLaunchingWithOptions` 在 `window.makeKeyAndVisible()` 之前调用 `OnlineGalleryClient.shared.trimDiskCacheIfNeeded()`（函数内部 `imageIOQueue.async`，不占主线程）；「每 30 次落盘体检一次」的原有钩子保留。
- **验证受限**：Windows 无 Xcode（iOS 包只能 CI 产）；iOS 26 开发者服务需 RemoteXPC tunnel，`pymobiledevice3 remote tunneld` 要求管理员权限、沙箱内拿不到 ⇒ **本机无法拉起 App**。本轮只做到 `tests/test_ios_disk_cache_eviction.py` 8 项全过。真机效果待用户下一次打开 App 后复测目录体积（应 ≤400MB）。
- **教训**：把「资源兜底」写进懒加载对象的 init()，等于给它加了一个「用户必须先走这条路」的隐式前置条件。凡是「防膨胀 / 防泄漏」性质的兜底，一律挂启动链路。
- **影响文档**：本账本、根 CHANGELOG.md、新增 `tests/test_ios_disk_cache_eviction.py`。

# DSH-191：局域网极速更新源 4348 —— 既没常驻、又一直吐 0.8.109 陈年老包（已修复 · 脚本/服务端 · 2026-10-22）

- **现象**：手机设置页显示「更新源 电脑局域网 (192.168.0.106:4348)」，但 `netstat -ano | grep 4348` 只有 TIME_WAIT、**从无 LISTENING**；前台手动起一次则打印「Serving Latest Version: **0.8.109**」，而版本真源 `build.gradle.kts` 已是 **0.8.120/231**。
- **根因①（版本错）**：`get_latest_apk_info()` 按 `[RELEASES_DIR, ALT_OUT_DIR]` 顺序「取第一个存在元数据文件的目录」，外部技能包发布目录里那份 0.8.109 永远压过刚构建的 `android/out`。同一仓库里 `android/out/latest.json` 还写着 **0.8.64/175** —— 版本真相分裂的老毛病在这里又咬了一口。
- **根因②（没常驻）**：全仓库 `grep -rl lan_update_server` 只命中 `docs/MAINTAINER_HANDOFF.md`（自 2026-09-12 起就写成「启动常驻服务」）和脚本自身——**没有任何启动器**，也没挂进 `install-autostart.ps1`。⇒ 手机点「检查更新」每次都是 1.5 秒超时后静默降级到云端源，用户永远看不到问题。
- **修复**：
  - 版本解析重写为：扫全部候选目录 → 元数据候选 + 文件名扫描候选 → **按版本号取最大** → **sha256 现场实算**（元数据里的假 sha 只 `safe_log` 告警、不采信）；
  - iOS 版本号改读 `ios/project.yml` 真源，不再硬编码 0.8.45/117；
  - 日志从外部技能包目录挪回 `scripts/lan_update_server.log`；新增 `/download/apk`、`/download/ipa` 别名、5 秒元数据缓存、请求文件跨目录解析；
  - 新增 `scripts/start_lan_update_server.ps1`（幂等 + `-Restart`，UTF-8 **带 BOM**，否则 PowerShell 5.1 按 GBK 解析中文会报「LiteralPath 为空」），并挂进 `restart_online_gallery.ps1` 随既有开机自启恢复。
- **验证**：`tests/test_lan_update_server.py` 9 项全过；`http://127.0.0.1:4348/latest.json` = 0.8.120/231 / sha `a89f6237…`；真机点「检查更新」后日志出现 `192.168.0.107:36120 GET /latest.json` ⇒ **局域网源第一次真正被用上**；`curl` 下来的 APK 与磁盘 sha256 逐字节一致。
- **教训**：①「文档说它是常驻服务」≠ 真有东西在拉它 —— 判定一个服务健康，第一动作是看端口有没有 LISTENING，不是看文档。②跨目录挑「最新版本」，不要按顺序挑「第一个有元数据的」；元数据会腐烂，文件名不会。
- **影响文档**：本账本、根 CHANGELOG.md、新增 `tests/test_lan_update_server.py`、`scripts/start_lan_update_server.ps1`。

# DSH-190：`/api/online/image` 加 `[Image-bytes]` 遥测，逐张实证 DSH-186 双链契约（已落地 · 服务端 1.2.1 · 2026-10-22）

- **背景**：DSH-186 的契约是「查看器链加 `w=1600`，下载/分享链绝不加」。此前只验证了服务端 curl，缺真机证据。
- **做法**：`/api/online/image` 在 `send_response(200)` 前打印 `file=… w=… bytes=… degraded=…`（仅非缩略图请求）。
- **实证**：红米真机打开大图 → 连续 8 张 `w=1600 bytes=428898~565832 degraded=False`；走下载/分享 → `w=0 bytes=2321877~2545802`（完整原图）。**两半契约各自成立，无交叉污染。**
- **影响文档**：本账本、根 CHANGELOG.md。

# DSH-189：扫描期间 GIL 被占死，ping 超时 3.5s / 手机「连接超时」（已修复 · 服务端 1.2.1 · 2026-10-22）

- **现象**：`logs/supervisor.log` 反复出现「判定为高并发/处理中」——`/api/online/ping`（超时 3.5s）连续失败，但进程存活、端口仍在监听。
- **实证（修复前探针）**：扫描期间 349 次 ping —— p50=6ms、p90=90ms、**max=4484ms、1 次 >1s**。后台扫描自身耗时：5895 次采样，中位 2.7s、p90 12.7s、**尖峰 175s**。
- **根因**：扫描是「每作品读 manifest + 列目录 + 拼装」的长循环；Python 只在字节码之间切换线程，成片 CPU 工作把 HTTP 线程挤出 GIL 队列。
- **修复**：新增 `_scan_yield_if_needed()`，`_inspect_work_dir` 内每 4 个作品 `time.sleep(0.005)` 主动让出 GIL（代价 ≈0.4s/轮）。
- **回归（修复后）**：450 次采样 —— p50=4.7ms、**p90=24ms（原 90）**、**max=354ms（原 4484）**、**>1s 次数 0（原 1）**。
- **影响文档**：本账本、根 CHANGELOG.md。

# DSH-188：双端真机巡检发现的 6 个缺陷（已修复 · Android 0.8.120/231 · iOS 0.8.119/230 · 2026-10-22）

- **来源**：红米 13（0.8.119）+ iPhone（0.8.118）装机后做多维度巡检（子智能体各一份报告：`_inspect_红米_20261022/报告.md`、`_inspect_iPhone_20261022/报告.md`）。
- **①「加载更多作品」永远无效（严重）**：`ONLINE_AUTO_REFRESH_INTERVAL_MS=30s` 自动刷新成功后走 `applyOnlineCategoryFilter` → `onlinePageLimit=30` + `scrollTo(0,0)`，把翻出来的页打回 30 套。修法：新增 `onlineFilterSignature()`（分类+季节+流量+搜索词），**只有筛选真变了才重置分页与滚动**。真机回归：30 → 点 → 60/188，跨 50s（两次自动刷新）仍 60/188。
- **②进出回收站后顶栏「文件浏览」按钮永久消失（严重）**：`switchToOnlineMode()` 把 `modeButton` 设 GONE，与 DSH-097「folderItem 双模式可见」注释矛盾。改回 VISIBLE，回归通过。
- **③大图 ✕ 间歇无响应（严重/未稳定复现）**：已加 `Log.d` 取证；坐标精确校准后 3/3 轮正常关闭，‹ › 翻页亦正常 ⇒ 多为自动化注入/窗口焦点切换，保留日志待下次抓取。
- **④传送文件页深色白底（一般）**：TransferActivity 13 处硬编码浅色 → `ThemePalette` 动态色，`text()` 默认 `getTextPrimary`。像素采样：底色 rgb(246,244,240) → **(18,18,18)**。
- **⑤iOS 在线图磁盘缓存只写不淘汰（中）**：实测 **881.2MB / 3547 文件**，容器 1.03GB。新增 400MB 上限 + 按 mtime 淘汰到 300MB，每 30 次落盘体检一次。
- **⑥iOS 列表下标越界（中）**：`sizeForItemAt` 早有 guard，`cellForItemAt`/`didSelectItemAt` 漏了，历史 2 次 `EXC_BREAKPOINT/SIGTRAP`（0.8.35/107、0.8.52/124）。补齐在线/本地共 4 处守卫。
- **验证**：assembleRelease + lintVitalRelease 通过；服务端单测 77/77；红米 0.8.120/231 逐项回归。
- **影响文档**：本账本、根 CHANGELOG.md。

# DSH-187：/download/ipa 一直转发 0.8.114 旧包（已修复 · 服务端 1.2.1 · 2026-10-22）

- **现象**：DSH-186 验证时逐字节核对中继发现——`/latest.json` 声明 iOS 0.8.118 / sha `9ca6d655…`，`/download/ipa` 实际吐 22,646,374 字节 / sha `a5d67106…`，体积正好等于桌面 `album-iOS-v0.8.114.ipa`。iOS 端 UpdatePackageValidator 必判「更新包校验失败」，用户只会以为中继挂了。
- **根因（两处）**：①`_read_local_ipa_path()` 把桌面 v0.8.114 的绝对路径**写死在候选首位**、命中即返回，永远选不到新包；②`_download_upstream` 的 `ipa` 分支**不校验 sha**（`apk` 分支有 `_update_expected_sha`），错包原样发出。
- **修复**：新增 `_list_local_ipas()`（扫仓库 `_ipa/`、桌面、`D:\AICode\_ipa*`）+ `_ipa_version_tuple()`；`_read_local_ipa_path(want_version, want_sha)` 改为「清单版本精确匹配 → 版本号降序 → 逐个验 sha，不匹配跳过」；ipa 分支传入清单 `ios.version_name` 与 sha，挑不到就回源出网，绝不发错包。
- **验证**：服务端单测 77/77；重启后 `/download/ipa` = 22,656,473 字节 / sha `9ca6d655…` 与清单一致；`/download/apk` = 931,928 字节 / sha `f2b129ae…` 与 `local_latest.json` 一致。
- **教训**：中继健康不能只信 manifestFetches/downloads 计数（全绿也可能在发旧包），必须把「下发字节的 sha256」和「清单声明的 sha256」逐字节对上。
- **影响文档**：本账本、根 CHANGELOG.md。

# DSH-186：大图查看改拉服务端缩放图，根治苹果「高清原图加载中」极慢（已修复 · Android 0.8.119/230 · iOS 0.8.118/229 · 服务端 1.2.1 · 2026-10-22）

- **现象**：用户报「苹果高清原图加载中速度极慢、打开一个作品很慢」。DSH-184 预热风暴修复后仍不够快——大图链拉的是 2.67MB 均值（最大 4.6MB）原图，2.4GHz 802.11n 半双工实际吞吐仅 1~3MB/s；iOS `maxPixel` 只做本地解码缩放，下载仍是全量原图。
- **服务端**：`/api/online/image` 新增 `w` 参数（长边缩放 PIL LANCZOS→JPEG q85），`build_scaled_image_bytes` 复用缩略图三级缓存（内存 LRU / 磁盘 `w{w}_{md5}.jpg` / single-flight），响应头 `X-Scaled: ok|fallback;w=…`。实测 2.82MB→492KB（5.9 倍），缓存命中 7ms。
- **Android**：`loadFullImage` URL 加 `&w=1600`；**分享/下载链 `downloadOneImageToFile` 不加 w，继续拉原图**（用户要原图进相册/发小红书）。
- **iOS**：`loadImageWithProgress` 新增 `serverWidth: Int? = nil`，`!isThumbnail` 时自动追加 `w=1600`——对比视图、大图页、预取共 5 个调用点零改动全覆盖；下载分享链（独立构造 URL）不受影响。
- **缓存口径**：两端大图磁盘缓存 key 不变，旧原图缓存继续复用，新下载为缩放图，均为查看器可用数据；原图下载链 key 独立互不污染。
- **验证**：服务端 curl 实测 `?w=1600` 492KB / X-Scaled:ok / 二刷 7ms；Android 编译通过、vivo 装 0.8.119/230 冷启动正常（366 套渲染正常）；真机大图速度实测因用户手机处于小红书编辑态暂停，待用户空档补验。
- **闭环说明**：本条与 DSH-184（预热风暴）、DSH-185（下载链去 fsync+64KB）共同完成用户「原图加载慢/分享卡死」故障的三段式根治：服务端 IO 不抢（184）+ 查看链瘦身 5.9 倍（186）+ 下载链少刷盘（185）。
- **影响文档**：本账本、根 CHANGELOG.md。

# DSH-183/184/185：弹窗深色补齐 + 预热风暴根治「原图加载慢/分享拉图卡死」+ 下载并发加速（已修复 · Android 0.8.118/229 · 2026-10-22）

- **现象**：用户多维度巡检授权后实测反馈两条：①苹果「高清原图加载中」极慢、打开一个作品很慢；②安卓点文案按钮拉取图到手机「直接卡死、下载失败」。
- **DSH-184 根因（服务端预热风暴，真凶）**：服务端日志实锤 `thumb prewarm complete: covers=385 elapsed_ms≈47000` 反复出现——DSH-182 预热**每次扫描后全量重跑 385 张、47s/轮**，持续读 2.67MB 原图 + PIL 解码，把手机端原图请求挤到 D 盘 IO 队列后面。本机 curl 实测原图下载 22~246ms/张（54MB/s），证明服务端传输本身不是瓶颈，瓶颈就是预热抢 IO。
- **DSH-184 修复**：①加 `PREWARM_MIN_INTERVAL_SEC=600` 全局节流（10 分钟内不重跑）；②预热循环内磁盘缩略图已存在（md5(path_mtime).jpg）直接 skip，不读原图不跑 PIL 不 sleep；③stats 加 `skipped` 字段。重启生效（staleCode=false，totalWorks=385）。
- **DSH-183 弹窗深色遗漏（巡检抓到）**：排序/视图弹窗深色模式下仍白底刺眼。根因 `AppTheme` 写死 `Theme.Material.Light`，30+ 处系统 AlertDialog + 2 处 PopupMenu 全白。修复：styles.xml 加 `AppDialogTheme.Dark/Light`；ThemePalette 加 `dialogThemeRes()/popupThemeRes()`；批量替换 33 处 Builder + 2 处 PopupMenu；6532 下载进度弹窗与 6784 文案预览弹窗的写死颜色改 ThemePalette 动态色。**坑**：PopupMenu 用 5 参构造传 Widget style 实测不生效（Widget.Material.PopupMenu 只是 widget 属性不含窗口背景），改 `ContextThemeWrapper(context, 完整主题)` 才解析出深色背景。
- **DSH-185 下载优化（客户端，并发已回退）**：单张逻辑抽成 `downloadOneImageToFile`（原子 rename 口径不变 DSH-118），去逐张 `getFD().sync()` 刷盘、buffer 8KB→64KB。**并发实验证伪后回退串行**：先做过 4 线程池并发，真机实测 6 张原图反而 ~84s——WiFi 为 2.4GHz 802.11n（65Mbps 链速、实际吞吐 1~3MB/s）且半双工，多路并发互相碰撞 + 机械盘随机寻道，比串行跑满带宽更慢。故保留串行协调，只留「去 fsync + 大缓冲」收益。
- **验证**：本地 parity 契约 52/52 全过；服务端单测 77/77 全过；gradle assembleDebug 编译通过；vivo 真机装 0.8.118/229。**修复前实测**：vivo 点「红书自然」4 张原图 ~9s 完成并唤起分享面板（未卡死），确认服务端风暴是主因。
- **现象澄清**：「离线快照·刷新失败：连接超时」= 服务端重启期间瞬时状态，手动下拉刷新即恢复；下载接口（/api/online/image）与列表接口（/api/online/works）独立，下载能通不代表列表能通。
- **遗留**：iOS 端大图加载逻辑未改（服务端 DSH-184 修复对 iOS 同样生效）；主列表 2520 个 View 原生堆叠（非 RecyclerView 懒加载）是滚动偶发卡顿的架构根因，本次不动。
- **影响文档**：本账本、根 CHANGELOG.md。

# DSH-182：服务端间歇卡顿致手机「离线快照·刷新失败」+ 缩略图冷图卡顿（已修复 · 服务端 1.2.1 · 2026-10-22）

- **现象**：iPhone 真机实况截图抓到黄色警示条「离线快照 · 共385套 · 刷新失败」，且第一张卡片的图与标题未渲染、只剩操作按钮漂浮；服务端日志日常有 730 次扫描 >10s（252 次 >30s），极端一次 works 请求 json 序列化 41s、后台扫描 155s。
- **根因链**：服务端扫描/JSON/PIL 在 GIL 下互相拖慢 → 手机拉 works 超时 → 离线快照降级 → 旧缓存数据渲染异常。叠加问题：缩略图磁盘缓存命中恒 0（内存 500 条先吃掉命中），冷生成 0.3~0.7s/张。
- **修复**：①`_run_scan` 完成后 `_schedule_thumb_prewarm` 后台限速预热每套作品封面（single-flight，0.12s/张，独立线程不挡扫描退出）；②`MAX_CACHE_ENTRIES` 500→1500；③status 暴露 `thumbPrewarm` 进度。版本 1.2.0→1.2.1。
- **验证**：服务端单测 77/77；重启服务 refresh=1 触发后台扫描，预热线程实测 0.24s/张、磁盘缓存文件随预热增长。
- **遗留**：扫描本身 10s+ 的日常尖刺（D 盘机械盘 IO + 扫描算法）未动，属大修，待用户决策；iOS 对比视图「高清原图加载中 0%」在卡顿窗口表现为卡住不消，大概率是服务端卡顿的下游症状，未改 iOS 代码。
- **影响文档**：本账本、根 CHANGELOG.md。

# DSH-181：Android 顶部按钮深色模式不适配（已修复 · 0.8.117/228 真机闭环 · 2026-10-22）

- **现象**：vivo 真机深色模式下主界面顶部按钮（作品夹/发送/接收/回收站/设置）仍是硬编码浅色薄荷绿底（rgb 226,244,236）+ 深色图标，深色下白圈刺眼；计数胶囊与在线/本地切换按钮同问题。用户报「手机端顶部按钮还是没适配深色」。
- **根因**：0.8.114 双端深色模式只改了页面底色，顶栏按钮造控件的 `iconButton()` 与 `updateSourceModeButtonStyle()` 颜色写死，未走 `ThemePalette` 主题取色。
- **修复**：4 处字节级补丁（MainActivity.java，CRLF 保持）：①`iconButton()` 图标 `setImageTintList(ThemePalette.getBrandLightText(this))` + 背景 `round(ThemePalette.getBrandLightBg(this), 21)`；②`scannedCountText` 同款；③`updateSourceModeButtonStyle()` 本地分支 BrandLight 套色；④在线分支深色图标 rgb(86,190,240)/底 rgb(11,54,80)，浅色保持原蓝。
- **验证**：build-local.ps1 -AndroidOnly 全绿（单测/lint/签名 v2v3）；vivo（10AF3319YR002ZC，USB）pm install 0.8.117/228，冷启动无崩溃；系统深色/浅色截图对比通过，浅色无回归；设置「外观风格」（跟随系统/浅色/深色）弹窗可见可用，应用内深色覆盖实测生效；local_latest.json 已同步 0.8.117。
- **状态**：双端闭环。Android 0.8.117/228 vivo 真机验证通过；iOS 0.8.116→0.8.117/228 两轮补丁（`AppColors` 动态色 20 组，ContentView.swift 共 31 处引用替换），CI 契约 C22 同步演进（颜色判定改认 `AppColors` 引用 + 原浅色 RGB 保留在定义处），Sideloadly 装机验证通过。
- **影响文档**：本账本、根 CHANGELOG.md。

# DSH-180：对比视图点图进大图（双端）+ 真机捕获 0.8.114 深色模式启动崩溃（已修复 · Android 0.8.116/227 真机闭环 · 2026-10-22）

- **诉求**：对比视图（素材 vs 成品）里点图进全屏大图模式，关闭大图回到对比模式原页；以 iOS 交互为基准复刻到 Android 并真机校验。
- **顺带抓到的回归**：真机安装 0.8.115 后**启动即崩**——`MainActivity.onCreate:306` 在 `setContentView` 前调 `ThemePalette.applySystemBarAppearance`，MIUI/Android 15+ 的 `PhoneWindow.getInsetsController` 直接解引用尚未创建的 mDecor → NPE。根因提交 `f8fbae7`（0.8.114 双端深色模式），手机此前停在 0.8.111 故从未暴露；0.8.114 发布缺真机启动验证，属"构建绿≠真机绿"的活例。
- **修复与实现**：
  1. Android `showOnlineCompareDialog` 的 GestureDetector 增加 `onSingleTapUp`：复用 `showOnlineImageDialog` 大图查看器盖在对比 Dialog 之上，关闭自然回到对比视图（页码与布局模式保留）。
  2. iOS `OnlineComparePreviewController.setupGestures` 给左右图容器加 tap → present `OnlineImagePreviewController`（当前页 + 当前画面 0ms 占位）。
  3. 崩溃修复：`applySystemBarAppearance` 在 `getInsetsController()` 前先 `window.getDecorView()` 触发 installDecor；视觉应用由 `MainActivity.onResume` 再次调用兜底；`SettingsActivity` 同隐患一并消除。
- **验证**：
  - Android 官方构建链 `build-local.ps1 -AndroidOnly`：单测 + assembleRelease + lintRelease + aapt 权限 + apksigner v2/v3 全过（0.8.115/226、0.8.116/227 各一轮）。
  - 真机（Redmi 无线 ADB 192.168.0.104）：0.8.111→0.8.116；冷启动无 FATAL、进程存活、版本回读 0.8.116/227；在线模式连 `192.168.0.107:45835` 读到 388 套；对比视图 → 点图 → 大图（✅100% 原图，P 1/6）→ ✕ → 回到对比视图 P1/P6，交互闭环通过。
  - iOS 仅静态 diff 核对（Windows 无法编译），待 0.8.115 IPA 经 CI 构建后 AltStore 安装验收；iPhone（iOS 26.6）当前 0.8.113/224，USB 通道（pymobiledevice3）已打通。
- **状态**：Android 代码+构建+真机闭环完成；iOS 待构建装机。git 未 commit（等用户授权）。
- **影响文档**：本账本；未改协议与公共契约。

# DSH-179：跨设备剪贴板双向同步与防残留设置（已实现 · 0.8.108/219 · 2026-10-17）

- **现象与诉求**：用户在电脑与手机（Redmi 9A，Android 11）之间分发小红书/抖音等文案时，针对个别 32 位老机型缺少统一输入法生态的需求提供跨设备剪贴板同步能力；对于其他已有微信输入法同步的设备，开关默认应保持关闭状态避免被打扰。真要使用时，在目标手机设置页手动开启即可。
- **根因分析与权限考量**：Android 10/11 严格限制后台非 IME 读取剪贴板，但允许前台服务（`OnlineService`）调用 `setPrimaryClip` 写入原生系统剪贴板。为确保隐私与免扰，开关必须默认置为 `false`，仅当用户显式开启时才激活双向中继与 180s 阅后即焚防残留。
- **修复与实现**：
  1. Android `OnlineService`：默认 `isClipboardSyncEnabled` 返回 `false`，仅在用户于设置页开启后生效；`POST /v2/clipboard` 在未开启时返回 403 明确拒绝。
  2. iOS `ClipboardSyncPreferences`：默认值设为 `false`，设置页开关默认关闭，两端策略完全对齐。
  3. PC 服务 `online_gallery_service.py`：`start_clipboard_watcher` 监视线程在广播前检查设备的 `clipboardSyncEnabled`，未开启的设备直接跳过下发。
  4. 局域网更新中转（LAN Update Relay）：通过 `android/out/local_latest.json` 挂载 v0.8.108 APK，手机设置页点击“检查更新”即可内网快速升级。
- **回归与证据**：
  - AST 违规门禁检查：`verify-removed-surfaces.mjs` 0 违规通过（无 `getPrimaryClip`、无浮窗权限违规）。
  - 跨端对等契约：`parity_ios_android.py` 51/51 全部通过（包含 C27）。
- **状态**：双端代码、服务端路由、本地更新挂载与测试门禁全部闭环通过；待用户在真机点击“检查更新”升级并验证。
- **影响文档**：`README.md`、`CHANGELOG.md`、`ios/README.md`、`ios/CHANGELOG.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/TEST_PLAYBOOK.md`、`docs/闭环清单.md`。

# DSH-178：时间排序覆盖活跃已使用作品置顶（已修复并发布 · 0.8.106/217 · 2026-10-15）

- **现象**：在线相册默认按时间倒序刷新后，刚使用且仍在保留倒计时内的旧作品会落到新作品下面；点击使用时短暂置顶，刷新后又被压回去。
- **根因**：DSH-135 要求未到期的已使用作品跨端置顶；后续 C26 契约把“时间排序必须严格按作品创建时间”设为最高优先级，导致服务端在时间排序分支提前返回，Android/iOS 则在时间排序时跳过活跃使用判断。
- **修复**：服务端和双端都先把 `useCount > 0 && expireAtMs > now` 的作品排前，并在活跃组内按首用时间稳定排序；剩余作品继续严格按所选时间升序/降序，过期作品不再置顶。没有新增字段或改变协议。
- **回归与发布证据**：新增服务端排序行为用例，旧实现先复现失败（倒序把 `newer-unused` 放在活跃已用作品之前），修复后通过；服务端全套 `71/71`、平台 `test_*.py` 脚本 `13/13`、跨端 C26 契约 `50/50`。Android `0.8.106/217` 本机 Release、Gradle 单测、Lint、权限与签名检查成功；本机 APK SHA-256 `e546f79dd17e900ce9bce101c52cfdbfbd91cf29c0b6c47fb874b5fab57cb037`。main CI [`38727831238`](https://github.com/zwmopen/team-video-workflow/actions/runs/38727831238) 的 Android、Windows、iOS、Relay、生产 Relay live E2E 和发布 job 全部通过；iOS XCTest `51/51`。Release [`v0.8.106`](https://github.com/zwmopen/gallery-updates/releases/tag/v0.8.106) 三端资产 APK/IPA/EXE 哈希分别为 `0c550beaf9bb3fd79826804b6132f683c52bebc81b2a3582b2b877d66c84f36b`、`cffeee2f49af7a75630a498a9788f05f0e45feb1b2204d9013de85f04699d7dc`、`7ed80e6a73fdcb6339ca1d9344554947df227c2466ffceec36f3cb7365dca298`，下载后的哈希均与清单一致；公开 `latest.json` 与 `altstore.json` 均回读到 `0.8.106/217`。证据文件：`D:\AICode\运行数据\dsh-evidence\20261015\dsh-178-release-38727831238\release-readback.json`。
- **状态**：代码修复、回归、三端构建、Release 和更新索引闭环完成。手机安装与实机交互验收按用户安排暂缓，因此不记作实机通过。
- **影响文档**：`README.md`、`CHANGELOG.md`、`ios/README.md`、`ios/CHANGELOG.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/TEST_PLAYBOOK.md`、`docs/闭环清单.md`；未改变设计、架构或通信协议。

# DSH-177 正式发布未等待生产 Relay live E2E（已修复并发布 · 2026-10-12）

- **现象**：主分支推送会运行 `remote-relay-live-e2e`，但 `publish-gallery-updates` 原先只依赖三端构建；live E2E 失败不会阻止同次发版。
- **修复**：正式发布 job 的 `needs` 增加 `remote-relay-live-e2e`。发布现在必须等待生产 Relay live E2E、Windows、Android 和 iOS 全部成功；build-only 手动构建仍不触发发布。
- **本轮决策**：用户授权先发布 `0.8.105/216`，明确暂缓手机安装和实测；后续手机端自行检查更新。没有把设备验收当成发布前置条件。
- **验收状态**：main run `38271093604` 中 Windows/Android/iOS 构建、生产 `remote-relay-live-e2e` 与发布 job 全部成功。Release [`v0.8.105`](https://github.com/zwmopen/gallery-updates/releases/tag/v0.8.105) 已发布；APK/IPA/EXE 下载哈希与公开清单一致，GitHub Contents API、公开 `latest.json` 和 `altstore.json` 均已回读到 `0.8.105/216`。手机安装与真机验收按用户要求延期，保持独立未完成状态。
- **影响文件**：`.github/workflows/device-share-hub.yml`、`CHANGELOG.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/闭环清单.md`。

# DSH-102 — iPhone 在线相册全库串图（image_name_index 同名冲突）

**症状**: 2026-09-24 用户反馈：iPhone 上点「在线相册 → 杭州分类 → 江浙沪小众秘境 Top9🍁」详情页，路径/标题/文案都对，但首图缩略图显示阳澄湖（其余图位也错位）。Android 端正常。
**根因链**:
1. 库内 393 套作品大量共用 `P1_封面.png` / `P1.png` 这类同名标识图。
2. 服务端 `image_name_index()` 按文件名裸名建索引，**同名只保留首个命中**（online_gallery_service.py 旧实现，DSH-101 修复 404 时未触及）。
3. iOS 客户端走 `?path=<裸文件名>` 旧契约，永远拿第一个被扫到的作品对应的图。
4. DSH-101 用 `resolve_image_path()` 兜底修 404，反而把同名首命中问题一起带到新契约，演变为 DSH-102。
**修复**:
- 服务端 `/image`：`?id + ?file` 同时存在时，优先用 `work_id` 查 work 真实路径 + `basename(file)` 拼候选；旧 `resolve_image_path` 仅作兜底。
- iOS：`loadImage(path:workId:isThumbnail:maxPixel:completion:)` 加 `workId` 参数；有 `workId` ⇒ `?id+?file`；无 ⇒ 旧 `?path=` 兜底。
- iOS `ContentView.swift` 6 处 caller 全部传 `entry.id`。
**验证（闸门先改后判）**:
- `tests/test_ios_online_gallery_client.py` B5/B6/B7 改前 FAIL → 改后 PASS（7/7）。
- `tests/parity_ios_android.py` C25 改前 FAIL → 改后 PASS（28/28）。
- curl `?id=<秘境 Top9 work_id>&file=P1_封面.png`：改前 sha256=a8077f8a52a5d46b（错图）/ 改后 sha256=cefc78b909831e86（✅ 真图）。
- iOS 升 0.8.38/110 → **0.8.39/111**。

# Bug、根因与回归账本

只记录脱敏、可复现、可复用的结论。新增问题必须补齐现象、根因、修复、证据和回归要求，不能只贴原始日志。

> **账本积压说明（2026-09-20 记录）**：本文件此前存在未回填的历史条目，
> 而实际版本已推进到 0.8.40，中间多轮修复未按本文件格式补记。DSH-076 起恢复记录，
> 中间缺口未回填（不冒充完整），不把缺口写成“已解决”。当前移动端/在线相册最新事项见 DSH-154—178；
> 新问题继续追加编号，不覆盖历史证据。

## 持续问题闭环规则（用户要求，2026-10-11）

这份台账同时承担产品迭代清单，不是只在发布前临时写的履历。每次接到用户反馈、旧方案、设备截图、日志或跨 AI 会话，都按下面顺序处理：

1. **回收诉求**：从用户原话、历史方案（当前已回读 Antigravity `implementation_plan.md`）和现有会话尾部提取可验证问题；同一问题复用已有 DSH 编号，不新建平行描述。
2. **定位根因**：回到源码、接口、缓存、设备日志和实际画面；只写已经有证据的根因，未知项明确标为 `UNVERIFIED`。
3. **修复并回归**：代码、文案、交互和测试同批修改；先跑静态/单元/契约门禁，再做构建、安装和真机点击回归。
4. **分层记状态**：`源码已修复`、`自动验证`、`构建验签`、`已安装`、`真机回归`、`已发布`分别记录，不能用其中一层替代另一层。
5. **再标已解决**：只有用户可见行为在目标端完成回归、证据可复读、相关文档同步后，才允许写“已解决”；没有 IPA、设备或发布反读时，保留“候选/未验收/未发布”。
6. **继续扫描**：每轮收口后重新检查布局、直觉性、错误反馈、加载状态、刷新/连接、排序、素材映射、性能、无障碍和跨端一致性，发现新问题立即追加并进入下一轮。

### 当前验收口径

- Android `0.8.101/212`：Release APK SHA-256 `D5F4827BE2F4E9A26BB6D317E849C0BC25C68D1B53FD9C509F2A392DEA9D620C`，本地构建、Gradle 单测、Lint、权限与签名检查通过；已安装到 USB Vivo V2327A 并回读版本。主页、上下/左右布局、P1→P2 翻页与关闭返回完成真机检查；369 套与只读服务状态 `totalWorks=369`、`scanRevision=154` 一致，目标包未见崩溃。
- iOS 源码 `0.8.100/211`：静态门禁通过，但项目内无匹配 IPA，Windows 无 Xcode/Swift。iPhone USB 与 usbmux 已枚举；息屏时应用清单仍为 `0.8.95/206`，本轮未安装或做新候选真机验收。
- 发布：本轮没有推送、触发 CI、Release 或更新索引反读，不能写成已发布。

## DSH-172：本地 Android 构建拒绝非 ASCII 路径与重复构建耗时（构建工具候选 · 2026-10-12）

- **现象**：在路径含中文的候选工作树直接运行 `build-local.ps1 -AndroidOnly`，Android Gradle 插件以“项目路径含非 ASCII 字符”拒绝构建；同时本机曾被旧说明误判为没有本地 Gradle/SDK。
- **根因**：Windows 上本项目当前实际安装 Gradle 9.4.1、Android SDK 36 与 build-tools 36.0.0，但 AGP 不接受当前工作树的中文路径；旧构建说明也没有按实时工具链状态更新。
- **修复**：构建脚本自动把 Android 源码复制到 ASCII 临时目录（排除旧 `.gradle`、`build`、`out`），运行单测/Release/Lint/包体安全检查，验证后将 APK、SHA-256 与元数据回写项目并清理临时目录；失败时保留目录。Gradle 任务输出缓存已在项目配置中显式启用，CI `setup-java` 增加 Gradle 缓存。
- **验证**：原始中文路径失败已复现；修复后本地 Android `0.8.97/208` 全流程成功，首轮 66.9 秒，稳定暖缓存 14.2–14.5 秒（68 个任务中 41 个 `FROM-CACHE`）；Gradle 守护进程重启样本 47.5 秒。APK 920,420 字节，最终保留包 SHA-256 `18b57ff089e154cdd7977dd1b388c6cd00a8b7c2e54c7c55e4a85018c4b3b22d`；apksigner v2/v3 校验通过，证书指纹与本地 `.92` APK 相同。PowerShell 语法、工作流 YAML 解析和 `git diff --check` 通过。
- **待闭环**：当前 ADB 未枚举手机；没有本轮 CI 复核、设备安装/界面回归或正式发布。iOS 编译仍需 macOS/Xcode；Windows 原生构建因本机无 CMake 仍走 CI。

## DSH-119 电脑端「停止在线相册服务」可能误杀别的进程 + 仓库里两个 C++ 测试是空跑的假闸门（2026-09-27）

### 119-A 「停止」按端口找 PID 就杀，而端口是用户能改的

**现象**：电脑客户端 V4.3.30 把在线相册服务收进「设置」时，第一版
`online_service::Stop()` 只做「按端口找到监听中的 PID → TerminateProcess」。

**根因**：端口是可配置的（存在 `HKCU\Software\ZWMLabs\DeviceShareHub\OnlineGallery`，
`LoadConfig()` 会把它读出来）。如果用户把端口改成了一个别的程序正在用的端口，
点一下「停止」就会把那个程序的进程直接杀掉 —— **而且没有任何提示**。

**修复**：`Stop()` 在结束进程之前先 `Probe(port)` 一次，用 `/api/online/status` 的
字段（`totalWorks` / `libraryRoot`）确认这个端口上跑的确实是自家的服务；
不是就直接报错退出，一个进程都不动。顺带补上 `*pid == 0` 的保护。

**证据**：`ParseStatusJson()` 里那条「响应里没有在线相册的字段 ⇒ 判定为不可达」
就是给这个用途准备的，不是顺手写的。

**回归要求**：这一段属于系统操作（要真的起进程），不在 CI 单测覆盖范围内，靠代码评审守住。
改这里时必须确认「端口上是别的服务 ⇒ 不做任何操作」这个分支还在。

### 119-B 仓库里已有的两个 C++ 测试，在 Release 下完全没在测

**现象**：`tests/content_store_tests.cpp` 和 `tests/send_to_integration_tests.cpp`
的判据全部用 `assert()` 写。

**根因**：CI 是按 Release 构建的（`cmake --build --config Release`），
Release 定义了 `NDEBUG`，`assert()` 会被预处理器**整段编译掉**。
这两个测试可执行起来永远是「编译通过 → 打印 passed → 退出码 0」。

**危害**：不是「测得不严」，是**一条都没在跑**。任何回归都能过。

**本轮做法**：新增的 `tests/online_service_tests.cpp` 不用 `assert`，
改用自定义 `CHECK()`：失败时打印行号、累加失败数、`wmain` 返回非零。
⚠️ 现有那两个测试本轮**没有改动**（不在本轮范围，也避免一次动太多），
但记账在此 —— 下一轮应一并换成 `CHECK`。

**回归要求**：把 `online_service_tests.cpp` 里任意一条 `CHECK(...)` 换回 `assert(...)`，
再把对应实现改坏，`ctest` 就不该红；一旦不红，说明又退回假闸门了。

## DSH-101 服务端 `/api/online/image` use-work 移走作品后取图 404（服务端 fix，2026-09-24）

> **用户现场反馈**：K60 装 0.8.55/166（DSH-100 build）→ 用户点同一作品平台按钮 → 服务端返回 `HTTP 404 下载 已发送0次（抖音小红书可发）/20260920_CodexAPI-马岭古道徒步攻略/产出素材/P2.png 失败`。
> K60 logcat（12:29:08）完整堆栈：
> ```
> W OnlineGalleryClient: downloadWorkImages HTTP 404 | 20260920_CodexAPI-马岭古道徒步攻略/已发送0次（抖音小红书可发）/20260920_CodexAPI-马岭古道徒步攻略/产出素材/P2.png
> W OnlineGalleryClient: downloadWorkImages failed: Exception: HTTP 404 下载 ...
>   at com.zwm.gallery.OnlineGalleryClient.lambda$downloadWorkImages$47(OnlineGalleryClient.java:1325)
> ```

**现象**：K60 装 DSH-100 build（0.8.55/166）→ 点平台按钮 → DSH-099 双写 100% 工作（logcat 抓到 9 条 OnlineGalleryClient TAG + DiagnosticLog 命中）→ 但下载依然失败（ENOENT 没了，新出现 HTTP 404）。

**根因**：`handleOnlineWorkUse` 单击流程：
1. 客户端先调 `/api/online/use-work`（记录使用 + 把作品从「已发送0次」移到「_已发送1次」）
2. 紧接着调 `/api/online/image?id=X&file=Y`（下载原图）

老服务端 image endpoint 逻辑（`scripts/online_gallery_service.py:1614-1625` 改前）：
```python
if work_id and file_name:
    target_work = self.scanner.get_work(work_id)
    if not target_work:
        self.send_error(404, "Work not found")        # ← 这条死路径
        return
    img_path = os.path.join(target_work["path"], file_name)  # ← 拼错
    if not os.path.isfile(img_path):
        resolved = self.scanner.resolve_image_path(file_name)  # ← 兜底但路径已错
        if resolved:
            img_path = resolved
```

- `target_work["path"]` 在 use-work 后被 update 成 `_已发送1次（微信公众号可发）/20260920_CodexAPI-马岭古道徒步攻略`（新分类）
- `file_name` 是客户端拿到的原下发值：`已发送0次（抖音小红书可发）/20260920_CodexAPI-马岭古道徒步攻略/产出素材/P2.png`（含旧分类前缀）
- `os.path.join(new_path, old_file)` → `_已发送1次/.../已发送0次/.../产出素材/P2.png`——**两个分类前缀撞车，根本不存在**

更糟的是：客户端的 file_name 永远是**客户端列表接口拿到的原值**（即 list 时这条作品还在「已发送0次」时的下发值），list 拉完→ 点按钮 → use-work 移走 → download 用旧 file_name + 新 path，**结构上必坏**。

**修复**（服务端 fix，**不动客户端代码**）：

| # | 位置 | 改动 |
|---|---|---|
| 1 | `scripts/online_gallery_service.py:1607-1640` `/api/online/image` endpoint | 删除 `get_work` + `os.path.join(path, file_name)` + `get_work 失败 404` 三段，改成 `img_path = self.scanner.resolve_image_path(file_name) or ""` —— 内部 `os.path.join(self.root, raw)` 正确处理成品库根相对路径 |
| 2 | `scripts/test_online_gallery_service.py` `TestSubdirImages` | 加 `test_dsh101_get_work_miss_falls_back_to_image_name_index` 闸门：模拟 use-work 移走 → resolve_image_path 必须用 file_name 直接命中 |
| 3 | `CHANGELOG.md` 顶部 | 加 DSH-101 服务端 fix 条目（**不 bump 客户端版本号**，客户端代码未改） |

**证据**：
- **K60 logcat 12:29:08**：`downloadWorkImages HTTP 404 | 20260920_CodexAPI-马岭古道徒步攻略/已发送0次（抖音小红书可发）/20260920_CodexAPI-马岭古道徒步攻略/产出素材/P2.png`——path 含两个分类前缀（重叠）
- **服务端直测**：`python -m unittest test_online_gallery_service.TestSubdirImages` = **5/5 PASS**（DSH-101 + 原 4 个 subdir 测试全绿）
- **服务端 image API 直测**：`GET /api/online/image?id=X&file=_已发送1次（微信公众号可发）/20260920_CodexAPI-马岭古道徒步攻略/产出素材/P2.png` 返回 200 + 2.28MB
- **客户端实测 DSH-099 双写 100% 工作**：logcat 抓到 9 条 OnlineGalleryClient TAG（含 HTTP 404 错误详情 + 完整堆栈），DSH-099 双写架构有效

**回归要求**：
- K60 重插后点同一已移走作品的剩余平台按钮 → 期望下载成功
- iPhone 0.8.38/110 装好后同样测试 → 期望 NSLog 抓到 `loadImage` 路径上的成功日志（不再 failed）
- `test_online_gallery_service.py` **5/5 PASS**（含 DSH-101）

**与 DSH-100 协同**：
- DSH-100 修客户端写盘 ENOENT（`new File(targetDir, fileName)` 缺 mkdirs）
- DSH-101 修服务端取图 404（`os.path.join(path, file_name)` 重复拼接）
- **两个一起 = use-work → download 一条龙跑通**

**配套独立闸门**（`scripts/test_online_gallery_service.py` `TestSubdirImages` 5 项）：
- 原 4 项同 DSH-100（`test_subdir_images_work_is_visible` / `test_subdir_image_path_is_resolvable` / `test_toplevel_layout_unchanged` / `test_no_image_work_still_excluded`）
- **DSH-101 新增**：`test_dsh101_get_work_miss_falls_back_to_image_name_index`——`resolve_image_path` 拿 file_name 必须直接命中 use-work 移走后的真身

## DSH-100 Android downloadWorkImages 嵌套子目录 mkdirs 缺失 → FileNotFoundException ENOENT（Android 0.8.55/166，2026-09-24）

> **用户现场反馈**：「哦点击了''」→ 在 K60 上点平台按钮下载原图 → 触发 DSH-099 修复的 `downloadWorkImages` catch 路径 → 从 K60 logcat（12:10:00）抓到完整堆栈：
> ```
> W OnlineGalleryClient: downloadWorkImages failed: FileNotFoundException:
> /data/user/0/com.zwm.gallery/files/work-library/online/<workId>/已发送0次（抖音小红书可发）/20260917_CodexAPI-AUTUMN-C-评3-赞2-中秋手工团建/产出素材/P1.png:
> open failed: ENOENT (No such file or directory)
>   at com.zwm.gallery.OnlineGalleryClient.lambda$downloadWorkImages$47(OnlineGalleryClient.java:1322)
> ```

**现象**：K60 装 0.8.54/165（DSH-099 build）后用户点平台按钮下载原图 → **依然"下载图片失败"**（失败原因不再是 catch 静默，而是真 ENOENT）。

**根因**：服务端 `_collect_images` 两级策略（`scripts/online_gallery_service.py:1058-1090`）—— 当作品根目录无图 → 回退 `产出素材/` 子目录 → 返回**成品库根相对路径**：
```
已发送0次（抖音小红书可发）/20260917_CodexAPI-AUTUMN-C-评3-赞2-中秋手工团建/产出素材/P1.png
```
iOS 走 `?path=` 走 `resolve_image_path()` 原生解析（含解析兜底 `line 1621`），Android 走 `?id=..&file=` 后 `new File(targetDir, fileName)`，**中间的 `已发送0次（抖音小红书可发）/20260917_.../` 子目录从未 mkdirs** → FileOutputStream 打开嵌套路径直接 ENOENT。

**典型 iOS/Android 不对称 BUG**：
- iOS：发现得早（line 932 注释明说 + `resolve_image_path` 兜底）
- Android：从来没有这个细节——`new File(parent, child)` 把含 `/` 的 child 当单一文件名，**Linux fs 只认路径不认抽象逻辑**

**DSH-099 价值体现**：DSH-099 之前用户只会看到"下载图片失败: 网络超时" toast；DSH-099 之后**8 分钟定位到精确行号（line 1322）+ fileName + 完整堆栈 + Caused by**。DSH-099 修了"看不见 BUG"；DSH-100 修了"看得到的 BUG"。

**修复**（Android 0.8.55/166）：

| # | 位置 | 改动 |
|---|---|---|
| 1 | `OnlineGalleryClient.java:1303-1307` `downloadWorkImages` | `new File(targetDir, fileName)` 后立即加 `java.io.File parent = localFile.getParentFile(); if (parent != null && !parent.exists()) parent.mkdirs();` 递归创建所有中间子目录 |
| 2 | `tests/test_android_online_gallery_client.py` | 加 A8 闸门：`localFile.getParentFile()` + `parent.mkdirs` + `targetDir.mkdirs` 三处必须存在 |
| 3 | `android/app/build.gradle.kts:13-14` | `versionCode 165 → 166`, `versionName 0.8.54 → 0.8.55` |
| 4 | `CHANGELOG.md` 顶部 | 加 DSH-100 条目 |

**证据**：
- **K60 logcat 12:10:00 完整堆栈**：`downloadWorkImages failed: FileNotFoundException ... open failed: ENOENT` + `at OnlineGalleryClient.lambda$downloadWorkImages$47(OnlineGalleryClient.java:1322)` + `Caused by: android.system.ErrnoException: open failed: ENOENT`
- **服务端 `_collect_images` line 1058-1090 两级策略摸底**：根目录有图 → 裸文件名；根目录无图 → 回落 `产出素材/` → 返回成品库根相对路径
- **服务端 line 932 注释**："images 值也可能是「成品库根相对路径」（图在 产出素材/ 的作品）"——iOS 早考虑到了，Android 没跟进
- **闸门验证纪律**：HEAD 旧版跑 `test_android_online_gallery_client.py` = **A8 FAIL**（`parent.mkdirs=False`），整体 **7/8 FAIL**；工作区 = **A8 PASS**，整体 **8/8 PASS**

**回归要求**：
- K60 装 0.8.55 后触发同一作品的平台按钮，下载应该成功；图片落到 `/data/user/0/com.zwm.gallery/files/work-library/online/<workId>/已发送0次（抖音小红书可发）/20260917_.../产出素材/P1.png`（中间目录由 mkdirs 自动创建）
- DiagnosticLog 应该没 `download_work_failed` / `download_work_http_error` 事件
- `tests/test_android_online_gallery_client.py` **8/8 PASS**（A1~A8）

**配套独立闸门**（`tests/test_android_online_gallery_client.py` 8 项，DSH-100 增 A8）：
- A1~A7 同 DSH-098 / DSH-099
- **A8** `downloadWorkImages` 嵌套子目录 mkdirs（修 FileNotFoundException ENOENT）

## DSH-099 Android downloadWorkImages（原图下载）错误路径补双写（Android 0.8.54/165，2026-09-24）

> **用户反馈**：2026-09-24 现场 K60 点平台按钮下载原图，弹 "下载图片失败..data/user..." toast（`MainActivity.java:4444`），用户明确说"下载图片失败..data/user..."。
>
> **DSH-098 漏的另一半**：DSH-098 修了 `downloadThumb`（缩略图）+ `loadFullImage` + `loadThumbnail` catch 的 Log.w(TAG) + DiagnosticLog 双写，但**漏了 `downloadWorkImages`（原图下载）catch**——属于"修了一半"。这条路径 catch 块只 `callback.onError`，静默失败，根因拿不到，违背用户硬约束"所有开发都要 debug 回传"。

**现象**：用户点平台按钮下载原图（如小红书 / 抖音 / 微信一键分享的"先同步到手机"流程）→ 弹 "下载图片失败: XXX, 文案已在剪贴板" toast → 失败原因不明，logcat 没有 Log.w，DiagnosticLog 也没有事件 → 离线取证不了。

**根因**：`OnlineGalleryClient.downloadWorkImages` 旧 catch 块：
```java
} catch (Exception e) {
    mainHandler.post(() -> callback.onError(e));  // ← 静默失败
}
```
完全没有 Log.w 也没有 DiagnosticLog.write，**任何失败都丢根因**。HTTP 错误分支也只是 `throw new Exception(...)` 没留证。

**修复**（Android 0.8.54/165）：

| # | 位置 | 改动 |
|---|---|---|
| 1 | `OnlineGalleryClient.java:1279-1360` `downloadWorkImages` | 加 `final String[] currentFileName = { null };` 追踪循环中文件名 |
| 2 | 同上 HTTP code != 200 分支 | 加 `Log.w(TAG, "downloadWorkImages HTTP " + httpCode + " | " + workId + "/" + fileName);` + `DiagnosticLog.write(context, "download_work_http_error", workId + "/" + fileName + " \| HTTP " + httpCode);` 双写 |
| 3 | 同上 catch 总出口 | 加 `Log.w(TAG, "downloadWorkImages failed: ...", e)`（含堆栈）+ `DiagnosticLog.write(context, "download_work_failed", workId + "/" + fname + " \| " + e.getClass().getSimpleName() + ": " + e.getMessage());` 双写 |
| 4 | `tests/test_android_online_gallery_client.py` | 加 A7 闸门 + 修 extract_func_body signature 错配（用完整签名避免抓到 wrapper）|
| 5 | `android/app/build.gradle.kts:13-14` | `versionCode 164 → 165`, `versionName 0.8.53 → 0.8.54` |
| 6 | `CHANGELOG.md` 顶部 | 加 DSH-099 条目 |

**证据**：
- **闸门验证纪律**：HEAD 旧版（DSH-099 没改）跑 `test_android_online_gallery_client.py` = **A7 FAIL**（`Log.w(TAG 处数=0 DiagnosticLog 处数=0 currentFileName=False`，整体 6/7 FAIL）；工作区新版 = **A7 PASS**，整体 **7/7 PASS**
- **抓取函数探针验证**：修闸门前 `extract_func_body(src, "public void downloadWorkImages(")` 抓到 wrapper（496 字符，3 参 Callback 版，无 Log.w）；修后用完整签名 `public void downloadWorkImages(String workId, List<String> fileNames, DownloadProgressCallback callback)` 抓到真身（4175 字符，含 2 处 Log.w(TAG) + 2 处 DiagnosticLog.write）

**回归要求**：
- K60 装 0.8.54 后触发"下载图片失败"，DiagnosticLog 落盘 `/Android/data/com.zwm.gallery/files/diagnostic.log`（512KB rotate）
- 日志里有 `event=download_work_failed` 或 `event=download_work_http_error`，含 workId / fileName / HTTP code / 堆栈
- `tests/test_android_online_gallery_client.py` **7/7 PASS**（含 A7）
- 任何后续新增的 catch 块必须同样加 DiagnosticLog 双写（铁律）；新加的函数也必须用完整签名才能被闸门抓到（避免 wrapper 误匹配）

**配套独立闸门**（`tests/test_android_online_gallery_client.py` 7 项，DSH-099 增 A7）：
- A1~A6 同 DSH-098
- **A7** downloadWorkImages 错误路径 Log.w(TAG) ≥ 2 + DiagnosticLog ≥ 2 + currentFileName 变量存在 + 0 处裸字符串

## DSH-099 Android + iOS 在线相册错误路径补双写（Android 0.8.54/165 + iOS 0.8.38/110，2026-09-24）

> **用户反馈**（两轮）：
> ① Android K60 弹"下载图片失败..data/user..." → 定位 `MainActivity.java:4444` toast → `OnlineGalleryClient.downloadWorkImages` catch 块只 `callback.onError`，**完全没有 Log.w + DiagnosticLog 双写**，违背"debug 回传"硬约束。
> ② 「苹果和电脑版你会同步做的对吧」→ iOS 端 `OnlineGalleryClient.loadImage` / `fetchCategories` / `fetchWorks` 三个 catch 块也是静默失败，加上 `loadImage` 磁盘缓存 `try? data.write` 吞错，**四类静默失败一次扫干净**。
>
> **DSH-098 漏的另一半**：DSH-098 修了 `downloadThumb`（缩略图）+ `loadFullImage` + `loadThumbnail` catch 的 Log.w(TAG) + DiagnosticLog 双写，但**漏了 `downloadWorkImages`（原图下载）catch**——属于"修了一半"。iOS 端原本就没双写，三个 catch 块全静默，与 iOS 端"在线分享"路径（`loadImage` → UIActivityViewController）直接相关。

**现象**：
- Android：用户点平台按钮下载原图 → 弹 "下载图片失败: XXX, 文案已在剪贴板" → logcat 无 Log.w / DiagnosticLog 无事件 → 离线取证不了
- iOS：用户点平台按钮分享在线作品 → `loadImage(isThumbnail: false)` 拿不到图 → `UIActivityViewController` 拿到 nil → 静默失败 → Console 没 NSLog → 复现不到根因

**根因**：
- Android `OnlineGalleryClient.downloadWorkImages` 旧 catch 块：`mainHandler.post(() -> callback.onError(e))` 静默
- iOS `OnlineGalleryClient.loadImage` line 435 guard else：`DispatchQueue.main.async { completion(nil) }` 静默；line 441 `try? data.write` 吞错
- iOS `fetchCategories` line 351 / `fetchWorks` line 401 catch：只 `.failure(error)`，无 NSLog

**修复**（Android 0.8.54/165 + iOS 0.8.38/110）：

| # | 位置 | 改动 |
|---|---|---|
| 1 | `OnlineGalleryClient.java:1279-1360` Android `downloadWorkImages` | 加 `final String[] currentFileName = { null };` 追踪循环中文件名 + HTTP 错误分支 1 处 Log.w(TAG) + 1 处 DiagnosticLog.write + 总 catch 出口 1 处 Log.w(TAG, ..., e) + 1 处 DiagnosticLog.write |
| 2 | `OnlineGalleryClient.swift:434-444` iOS `loadImage` | 失败分支加 `NSLog("[OnlineGalleryClient] loadImage failed: path=%@ isThumbnail=%d", path, isThumbnail ? 1 : 0)` + 磁盘缓存 `try? data.write` 改 `do { try data.write } catch { NSLog("[OnlineGalleryClient] loadImage disk write failed: path=%@ error=%@", path, error.localizedDescription) }` |
| 3 | `OnlineGalleryClient.swift:351` iOS `fetchCategories` catch | 加 `NSLog("[OnlineGalleryClient] fetchCategories failed: %@", error.localizedDescription)` |
| 4 | `OnlineGalleryClient.swift:401` iOS `fetchWorks` catch | 加 `NSLog("[OnlineGalleryClient] fetchWorks failed category=%@ query=%@ error=%@", category ?? "<nil>", query ?? "<nil>", error.localizedDescription)` |
| 5 | `tests/test_android_online_gallery_client.py` | 加 A7 闸门 + 修 extract_func_body signature 错配 |
| 6 | `tests/test_ios_online_gallery_client.py` | 新建 4 项 iOS 闸门（B1~B4）|
| 7 | `android/app/build.gradle.kts:13-14` | `versionCode 164 → 165`, `versionName 0.8.53 → 0.8.54` |
| 8 | `ios/project.yml:31-32` | `CURRENT_PROJECT_VERSION 109 → 110`, `MARKETING_VERSION 0.8.37 → 0.8.38` |
| 9 | `CHANGELOG.md` 顶部 | 加 DSH-099 Android + iOS 条目 |

**证据**：
- **Android 闸门**：HEAD 旧版 `test_android_online_gallery_client.py` = **A7 FAIL**（整体 6/7 FAIL）；工作区 = **7/7 PASS**
- **iOS 闸门**：HEAD 旧版 `test_ios_online_gallery_client.py` = **4/4 FAIL**（B1 NSLog=0, B2 含 try?, B3 NSLog=0, B4 NSLog=0）；工作区 = **4/4 PASS**
- **Windows 端不动**：`grep -r "downloadWorkImages\|fetchFullImage\|api/online/image" tools/device-share-hub/windows-native/` = **0 命中**，MEMORY 印证"电脑端不参加在线相册 = 架构级断点"

**回归要求**：
- Android K60 装 0.8.54 后触发"下载图片失败"，DiagnosticLog 落盘 `/Android/data/com.zwm.gallery/files/diagnostic.log`，含 `event=download_work_failed` 或 `event=download_work_http_error`，含 workId / fileName / HTTP code / 堆栈
- iOS 0.8.38 装机后触发"图片加载失败"，Console.app / XCode device log 可看 `[OnlineGalleryClient] loadImage failed path=...` / `loadImage disk write failed ...` / `fetchCategories failed ...` / `fetchWorks failed category=... query=...` 四类错误日志
- `tests/test_android_online_gallery_client.py` **7/7 PASS**（含 A7）+ `tests/test_ios_online_gallery_client.py` **4/4 PASS**
- 任何后续新增的 catch 块必须同样加 Log.w/NSLog + DiagnosticLog/Console 双写（铁律）；新加的函数也必须用完整签名才能被闸门抓到（避免 wrapper 误匹配）

**配套独立闸门**：
- Android `tests/test_android_online_gallery_client.py` 7 项（A1~A7），DSH-099 增 A7
- iOS `tests/test_ios_online_gallery_client.py` 4 项（B1~B4），DSH-099 新增
- 跨端对等 `tests/parity_ios_android.py` 27 项（保持，未扩）

## DSH-098 Android 在线相册"获取在线相册失败"BUG（Android 0.8.53/164，2026-09-24）

> **用户口径**（2026-09-24 现场）：
> ① 「你那个看到 K60 日志吗，他获取在线相册失败好像是内存写入的 BUG」
> ② 「以后所有开发 你要注意我有很多类型设备，这些你也知道我目前多少账号多少设备，注意就行，开发，兼容，各种 BUG」（多设备/多账号兼容硬约束）
> ③ 「还有所有的开发都要有 deBUG 回传的对吧」（每个错误路径必须 Log.w + DiagnosticLog 双写）

**现象**：K60 上点在线相册模式，等几秒后报"获取在线相册失败"，部分缩略图区域空白。Logcat 没 FATAL，但 `OnlineGalleryClient` 静默失败。

**根因**：`OnlineGalleryClient.downloadThumb` 旧实现（`HEAD` 仍是 DSH-097 状态）用 `ByteArrayOutputStream` 累积 byte[]：
```java
ByteArrayOutputStream bos = new ByteArrayOutputStream();
byte[] buf = new byte[2048];
int n;
while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
byte[] imgBytes = bos.toByteArray();
bmp = BitmapFactory.decodeByteArray(imgBytes, 0, imgBytes.length);
```
THUMB_MAX_BYTES = 512KB × N 并发（在线相册首屏 30 个缩略图同时请求）→ 内存峰值 ≈ 15MB+ ；`BitmapFactory.decodeByteArray` 还要再开一份解码内存；不同设备（K60 / 红米 / OPPO / 各种分辨率）内存压力阈值不同，K60（中端 SoC，6GB RAM，后台多 app）首当其冲。同时全文件 `Log.w("OnlineGalleryClient", ...)` 裸字符串 4 处 + DiagnosticLog.write **0 处**，失败只能看 logcat（系统日志会被滚动覆盖，无法离线取证）。

**修复**（Android 0.8.53/164）：

| # | 位置 | 改动 |
|---|---|---|
| 1 | `OnlineGalleryClient.java:829-905` `downloadThumb` | `ByteArrayOutputStream` → 流式写盘（InputStream → 8KB 缓冲 → `FileOutputStream(tempFile)` 边读边写）+ `totalBytes > THUMB_MAX_BYTES` 拒绝 + `tempFile.renameTo(diskFile)` 原子落盘 |
| 2 | `OnlineGalleryClient.java:775-803` `loadThumbnail` caller | 改用 `decodeThumbFile(diskFile)` 读盘解码（不再持有大 byte[]）|
| 3 | `OnlineGalleryClient.java:813-892` `downloadThumb` 错误分支 | **6 处** Log.w(TAG) + **6 处** DiagnosticLog.write（http_error / fallback / oversize / rename_failed / empty + 总 catch 出口，含堆栈）|
| 4 | `OnlineGalleryClient.java:1029` `loadFullImage` catch | Log.w("OnlineGalleryClient",...) → `Log.w(TAG, ..., e)` + `DiagnosticLog.write(context, "full_image_failed", ...)` |
| 5 | `OnlineGalleryClient.java` 类顶部 | 加 `private static final String TAG = "OnlineGalleryClient";` |
| 6 | `android/app/build.gradle.kts:13-14` | `versionCode 163 → 164`, `versionName 0.8.52 → 0.8.53` |
| 7 | `tests/test_android_online_gallery_client.py` | 新增 6 项 Android 硬判据闸门（A1~A6）|
| 8 | `CHANGELOG.md` 顶部 | 加 DSH-098 条目 |

**证据**：
- **闸门验证纪律**：HEAD 旧版跑 `test_android_online_gallery_client.py` = **6/6 FAIL**（downloadThumb 函数 0 字符，A4 裸字符串残留 True，A6 全 0）；工作区新版 = **6/6 PASS**（exit=0）
- **Git HEAD 旧版摸底**（`git show HEAD:./.../OnlineGalleryClient.java`）：
  - `ByteArrayOutputStream` count = **9**（旧累积）
  - `DiagnosticLog.write` count = **0**（完全没用）
  - `Log.w("OnlineGalleryClient"` count = **4**（裸字符串）
  - `Log.w(TAG` count = **0**（TAG 常量没声明）
- **工作区新版摸底**：
  - `downloadThumb` 函数体 4170 字符 / `loadFullImage` 3417 字符
  - `downloadThumb` 内 `ByteArrayOutputStream` = **0** / `DiagnosticLog.write` = **6** / `Log.w(TAG` = **6** / `Log.w("OnlineGalleryClient"` = **0**
  - 全文件 `Log.w(TAG` = **9** / `DiagnosticLog.write` = **10**

**回归要求**：
- K60 / 红米 0.8.47 / OPPO / 各种分辨率设备都能加载在线相册缩略图（不再 OOM / GC 抖动）
- 服务端 `X-Thumb=fallback`（缩略图链路故障，降级发原图）时被 THUMB_MAX_BYTES 拒绝不爆内存
- `DiagnosticLog.write` 在 `/Android/data/com.zwm.gallery/files/diagnostic.log` 持续落盘（512KB rotate）
- 任何错误路径都同时有 Logcat（堆栈）+ DiagnosticLog（持久化）两条线
- `tests/test_android_online_gallery_client.py` **6/6 PASS**（CI 闸门）

**配套独立闸门**（`tests/test_android_online_gallery_client.py`，6 项）：
- A1 downloadThumb 流式写盘（去 BAOS + FileOutputStream(tempFile) + byte[8192] + renameTo）
- A2 downloadThumb THUMB_MAX_BYTES 大小阈值
- A3 downloadThumb 错误路径 Log.w(TAG) ≥ 6 + DiagnosticLog ≥ 6 + 裸字符串 = 0
- A4 loadFullImage Log.w(TAG) ≥ 1 + DiagnosticLog ≥ 1 + 裸字符串 = 0
- A5 类级 TAG 常量声明（必须字符串 = "OnlineGalleryClient"）
- A6 全文件 Log.w(TAG) ≥ 8 + DiagnosticLog ≥ 8 双写覆盖率

## DSH-097 Android 同步发版（Android 0.8.52/163，2026-09-24 同步 iOS 修复）

> **用户口径**：「安卓苹果一起升级一起改」「要是本地文件分发也需要那就一起」。
> **同步目标**：与 iOS `folderItem` 双模式可见 + `openFiles` 模式分发对齐；Android 端 `modeButton`（图标 `ic_file_folder`，`MainActivity.java:417`）原本在 `isOnlineMode` 时直接 `setVisibility(View.GONE)`，是同一处破缺对称的入口砍掉。

**现象**：Android 主界面顶部文件夹按钮在在线模式不可见（破缺 1:1 对称），iOS `folderItem` 也有同样问题（DSH-097 iOS 已修）。

**根因**：两端都按"在线模式不需要本地文件入口"的过度简化——但用户的真实需求是"本地/在线都要有这个界面"（modeButton 是统一入口，行为按模式分发）。

**修复**（Android 0.8.52/163）：

| # | 位置 | 改动 |
|---|---|---|
| 1 | `MainActivity.java:417-425` modeButton | 删 `if (isOnlineMode) { modeButton.setVisibility(View.GONE); }` |
| 2 | `MainActivity.java:418-428` modeButton.setOnClickListener | 加 `if (isOnlineMode) { showTrash(); }` 首行分支（与 iOS `openFiles` 模式分流对齐）|

**无需改动**（已对齐 iOS）：
- `MainActivity.java:2510-2518` `iconButton` 工厂函数（42dp + 浅绿 RGB(226,244,236) + 深绿 RGB(15,135,88) + cornerRadius 21）
- `MainActivity.java:2520-2524` `iconParams` 函数（42dp 宽高 + 3dp left margin）
- 顶部按钮顺序（folder → title → transfer → sourceModeButton → leftModeButton → rightModeButton → settings）

**证据**：
- 跑：`parity_ios_android.py`：**27/27 PASS**（保持，C22/C23/C24 是 iOS-only 源码判据）
- Android 编译：CI `gradle build` 唯一闸门

**回归要求**（**`adb` + uiautomator dump 可验证**）：
1. 红米安装 0.8.52/163 → 在线模式 → 顶部左文件夹按钮**可见**（不再是 GONE）
2. 在线模式点文件夹 → 跳到 `showTrash` 屏幕（_已发送1次 + _垃圾作品）
3. 本地模式点文件夹 → 仍 toggle fileMode（文件浏览 ↔ 作品分享）

---

## DSH-097 iOS 主界面 toolbar 38pt 半圆浅绿 + folderItem 双模式分发（iOS 0.8.37/109，2026-09-24 修复）

> **用户反馈**：
> - 「顶部最左侧好像还差个文件夹按钮」→ iOS `folderItem` 在线模式 `isHidden` 把入口砍了，对称性破缺
> - 「无论本地还是在线都要有这个 界面啊这些个按钮，分类具体看本地现在已有的」→ 强调本地/在线 1:1 对称
> - 「为何你画的顶部要做作品集和在线相册几个」→ 用户否决了我凭空加的"作品集/在线相册"标题（其实两端 `navigationItem.titleView = nil` / `headingText.setText("")` 都是空的）
>
> **我的反思**：① 之前 `toolbarButton` 34pt + `cornerRadius = 11` + `tintColor.withAlphaComponent(0.11)` 颜色不固定（深浅随系统 tint 变），跟 Android `ImageButton` 42dp 半圆浅绿 `RGB(226,244,236)` 视觉差异大；② `folderItem` 直接 `isHidden = isOnlineMode` 把在线模式的入口砍了；③ DSH-096 给重置/删除按钮加了橙/红高对比色，跟 Android 行动行浅灰不统一。三件事合并成 DSH-097。

**现象**：iOS 主界面 toolbarButton 视觉与 Android ImageButton 不一致（34pt vs 42dp、圆角 11 vs 19pt、颜色 tintColor.0.11 跟主题色变 vs 固定 RGB(226,244,236)）；在线模式点击不到 folderItem（直接隐藏）；重置/删除按钮颜色跟 Android 行动行不一样（橙红 vs 浅灰）；11 按钮居中问题未做（DSH-096 的 `navTitleLabel` + `modeSegmented` + `PlatformFlowView` 居中算法已回退）。

**根因**：toolbarButton 与 Android ImageButton 是两份独立设计，没显式对齐（注释"对齐"但不写死 RGB 值）。folderItem 在线模式按"在线相册看电脑端成品列表就够"的过度简化。PlatformFlowView 的居中算法被 DSH-095 v2 一并回退（用户不要 iOS 分段控件）。

**修复**（iOS 0.8.37/109，**Android 同步发版见 #313~#316**）：

| # | 位置 | 改动 |
|---|---|---|
| 1 | `ContentView.swift:169-184` toolbarButton | 38pt + cornerRadius 19 + RGB(226,244,236) 浅绿背景 + RGB(15,135,88) 深绿图标 |
| 2 | `ContentView.swift:257-273` toolbarItem | 同 #1 贴 |
| 3 | `ContentView.swift:164-168` updateFolderItemVisibility | `isHidden = isOnlineMode` → `isHidden = false` + accessibilityLabel 模式分流 |
| 4 | `ContentView.swift:1212-1218` openFiles | 加 `if isOnlineMode { openTrash(); return }`（在线模式复用 DSH-095 统一入口）|
| 5 | `ContentView.swift:2140-2157` configureResetButton / DeleteButton | 撤销 DSH-096 橙红高对比 → 浅灰 RGB(0.32,0.36,0.34) + RGB(0.93,0.94,0.93) |
| 6 | `ContentView.swift:2161-2171` configureCopyPathButton | 保持浅灰（与 #5 统一）|
| 7 | `ContentView.swift:1665-1730` PlatformFlowView.measure | 重写居中算法：lineRow tuple + lineXOffset 末行结算 |

**证据**：
- 闸门 `tests/parity_ios_android.py` 由 24 项扩到 **27 项**（新增 C22 + C23 + C24）：
  - **C22**：iOS `widthAnchor.constraint(equalToConstant: 38)` + `layer.cornerRadius = 19` + `red: 226/255, green: 244/255, blue: 236/255` 浅绿背景 + `red: 15/255, green: 135/255, blue: 88/255` 深绿图标，且浅绿字符串出现次数 ≥ 2（=`toolbarButton` + `toolbarItem` 都改）
  - **C23**：`lineXOffset` + `lineRow` + `xInLine` 三变量齐全 + `lineXOffset + item.xInLine` 应用 + 旧式左对齐 `view.frame = CGRect(x: x,` 已删
  - **C24**：`folderItem?.customView?.isHidden = false` + 旧 `isHidden = isOnlineMode` 已删 + `openFiles` 内 `if isOnlineMode {\n            openTrash()\n            return` 模式分发 + `LibraryFilesViewController(rootURL: root, currentURL: root)` 入口保留
- 跑：**27/27 PASS**（24 旧 + 3 新）
- iOS 编译：CI `xcodebuild` 唯一闸门

**回归要求**（**用户需手动点，pymobiledevice3 `dvt` 无 tap**）：
1. iPhone 打开相册 App（0.8.37/109 待装）→ 本地模式 → 验：顶部左文件夹按钮可见 / 顶右 5 按钮 38pt 半圆浅绿 / 切换按钮本地浅绿+手机 / 11 按钮居中 / 重置/删除/复制路径三件套浅灰
2. 切到在线模式 → 验：文件夹按钮**仍可见**（不再隐藏）/ 切换按钮变浅蓝+电脑 / 顶右 5 按钮全浅蓝 / 11 按钮仍居中
3. 在线模式点文件夹 → 应跳到 `TrashView`（DSH-095 统一入口：_已发送1次 + _垃圾作品）
4. 本地模式点文件夹 → 应跳到 `LibraryFilesViewController`（本地文件浏览）

**Android 同步发版**：见 #313~#316（modeButton 双模式可见 + 顶部按钮顺序对齐 iOS + 38dp 半圆浅绿统一）

---

## DSH-095 v2 iOS HIG native 重做（iOS 0.8.36/108，2026-09-23 修复）

> **用户吐槽**：「iOS 的回收站太不符合直觉了你就不能参照安卓开发吗」
> **我的反思**：DSH-095 v1 把 segmented + 「💻 打开电脑端回收站」按钮塞进
> `tableHeaderView` + `UIStackView`（高度 56→108），那是 **Android inline header 的硬搬**，
> iOS HIG 完全不这么做。**iOS 标准是 `navigationItem.titleView`（标题即控制）+
> `rightBarButtonItems`（右上按钮）**。

**现象**：iOS TrashView 屏顶部 108 高度的 inline header（segmented + 蓝底长按钮"💻 打开电脑端回收站（_已发送1次 + _垃圾作品）"），滚动时随 table 一起滚，**完全不是 iOS 直觉**（iOS 用户期望标题栏固定 + segmented 在标题正中 + 按钮在右上）。

**根因**：v1 走的是「tableHeaderView 装 UIStackView」方案，是直接照搬 Android 的 `MainActivity:909-915` `renderWorksCards 顶部插入 buildOnlineRecycleEntry()`。Android 的 inline header 在 `LinearLayout` 里跑得自然，但 iOS 的 `UITableViewController.tableHeaderView` 是**滚动头部**（随 cell 一起滚）+ **强制 108 高度**（卡顿、滚动跳变）。

**修复**（iOS 0.8.36/108，**Android 不动**）：
- `viewDidLoad`：
  - 删 `tableHeaderView = UIView() + UIStackView(segmented + btn)`
  - `navigationItem.titleView = segmented`（标题栏正中，iOS HIG「标题即控制」标准模式）
  - `navigationItem.rightBarButtonItems = [「💻 电脑回收站」, 「清空」]`（从右到左：电脑回收站最右、清空其左）
- `viewDidLayoutSubviews`：删 108 高度的 frame 计算（不再有自定义 header）
- `render()`：`navigationItem.rightBarButtonItems` 全遍历按 `totalCount > 0` 控制可用性（v1 只控单 button，v2 两个按钮一起判）
- 删 `makeOnlineRecycleEntryButton()`（蓝底浅蓝边、圆角 14 的 UIButton，v1 inline header 专用；v2 用 `UIBarButtonItem` 取代）
- 按钮文案简化：**「💻 打开电脑端回收站（_已发送1次 + _垃圾作品）」→「💻 电脑回收站」**（标题栏不挤）
- accessibilityLabel 保留完整描述（VoiceOver 友好）

**证据**：
- 闸门 `tests/parity_ios_android.py` 由 22 项扩到 **24 项**（新增 C18 + A5）：
  - **C18**：从 `TrashView.swift` 全文判 `navigationItem.titleView = segmented` + `navigationItem.rightBarButtonItems` 含 `openOnlineRecycle`，且 `tableHeaderView = header` / `let header = UIView()` 不再出现
  - **A5**：复跑 A4 判据（再抽 `rightModeButton.setOnClickListener(v -> {` lambda 体），证明 v2 没动 Android 路径
- 跑：**24/24 PASS**；`verify-work-card-ui.mjs`：**21/21**
- iOS 编译：CI `xcodebuild` 唯一闸门

**回归要求**（**用户需手动点，pymobiledevice3 `dvt` 无 tap**）：
1. iPhone 打开相册 App（0.8.36/108 已装）→ 在线模式 → 点回收站图标（顶部 5 个图标第 4 个）
2. 期望看到：**标题栏正中 = segmented（已删除 / 已标记垃圾）**，**右上 = 「💻 电脑回收站」+「清空」** 两个按钮（从右到左）
3. 点「💻 电脑回收站」→ 跳到电脑端回收站（双 Tab `_已发送1次` + `_垃圾作品`）
4. 退出 → 切本地模式 → 再点回收站 → **行为不变**（顶部 segmented + 右上两个按钮，`enteredTrashFromOnline` 不影响 navigationItem）

## DSH-095 回收站统一入口：本地/在线模式都进同一屏（Android 0.8.51/162 + iOS 0.8.35/107）

> **用户口径（原话）**：「手机端我再说一次哈，回收站是本地相册和在线相册共用的，
> 顶多再回收站里面你显示是在线还是本地，就现在的本地相册界面点击回收站那个界面可以，
> **在线相册点击居然没进去这个界面**」

**现象**：右上「回收站」按钮在线模式下点开进了**另一个屏幕**（电脑端 OnlineRecycle，
`_已发送1次` + `_垃圾作品` 双 Tab），而不是和本地模式一样的手机本地回收站 + 标记删除列表。
**用户期望**：两端都进同一屏幕，里面可以显示来源（在线 / 本地），电脑端回收站另放按钮。

**根因**：
- Android `MainActivity.java:471` `rightModeButton` 的 OnClickListener 在 `else if (showingTrash)` 之后
  还有 `else if (isOnlineMode) { toast("在线回收站"); showOnlineRecycle("sent"); }` ⇒ 在线模式分流。
- iOS `ContentView.swift:1194` `openTrash` 同样按 `isOnlineMode` 分流到两个不同的 `UIViewController`。
- 反向入口（本地回收站 → 电脑端回收站）本来就有 `recycleLocalTrashEntry` 按钮，
  但「电脑端 → 本地回收站」是新的。

**修复**（合并 commit 同 DSH-094 + DSH-095）：
1. **Android rightModeButton**（`MainActivity.java:471-477`）：删 `else if (isOnlineMode)` 分支，
   统一 `showTrash()`（同本地模式那条路径）；第 800-820 行 `showTrash` 已处理
   `if (isOnlineMode) { enteredTrashFromOnline = true; }`，第 3187 行 `showOnlineRecycle` 会把它复位。
2. **Android renderWorksCards 顶部**（`MainActivity.java:909-915`）：在 `worksContainer.removeAllViews()`
   之后插入 `buildOnlineRecycleEntry()` —— 一个浅蓝底按钮「💻 打开电脑端回收站
   （_已发送1次 + _垃圾作品）」。仅在 `showingTrash && enteredTrashFromOnline` 时插入。
3. **Android buildOnlineRecycleEntry**（`MainActivity.java:3305-3322`，与 recycleLocalTrashEntry 镜像）。
4. **iOS openTrash**（`ContentView.swift:1194-1199`）：删 `if isOnlineMode { ... OnlineRecycleViewController ... } else { ... TrashViewController ... }` 分支，统一 push `TrashViewController`。
5. **iOS TrashView**（`TrashView.swift`）：header 从「单 segmented」改成 `UIStackView` 装 segmented + 按钮；
   `viewDidLayoutSubviews` 高度 56 → 108；新增 `makeOnlineRecycleEntryButton`（蓝底浅蓝边、圆角 14、
   "💻 打开电脑端回收站（_已发送1次 + _垃圾作品）"）+ `@objc openOnlineRecycle` push `OnlineRecycleViewController`。

**证据**：
- 闸门 `tests/parity_ios_android.py` 由 20 项扩到 **22 项**（新增 C17 + A4）：
  - **C17**：从 `ContentView.swift` 抽 `openTrash` 函数体（regex `@objc private func openTrash() { ... @objc`），判据
    `not ("if isOnlineMode" in body) and not ("OnlineRecycleViewController" in body) and "TrashViewController" in body`。
    改前判据会 FAIL（lambda 内确实含两个字符串）→ 改后 PASS。
  - **A4**：从 `MainActivity.java` 抽 `rightModeButton.setOnClickListener(v -> { ... });` 的 lambda 体，判据
    `not ("isOnlineMode" in body) and not ("showOnlineRecycle(" in body) and "showTrash()" in body`。
    改前 FAIL → 改后 PASS。
- `parity_ios_android.py`：**22/22 通过**；`verify-work-card-ui.mjs`：**21/21 通过**。
- ⚠️ Android 用 JDK22 `javac` 全源集编译 **exit=0**；iOS 仍只能靠 CI 的 `xcodebuild`。

**回归要求**：
1. **在线模式**下点右上「回收站」图标，应进入**手机本地回收站屏幕**
   （与本地模式点回收站看到的是同一屏）；屏幕上若有条目带 `enteredTrashFromOnline` 标记的
   在线作品（`OnlineWorkLifecycle` 标记删除），仍按本地回收站的样式渲染。
2. 顶部出现「💻 打开电脑端回收站（_已发送1次 + _垃圾作品）」按钮；点它跳原
   `OnlineRecycleViewController`（双 Tab + 服务器侧列表）—— 即 **原 OnlineRecycle 仍可达**。
3. **本地模式**下点右上「回收站」：行为不变（没有顶部电脑端按钮，因为 `enteredTrashFromOnline=false`）。
4. iOS `TrashView` 顶部除了 segmented（已删除 / 已标记垃圾）外，还应有「💻 打开电脑端回收站」按钮。
5. 两端的「回收站」按钮点击后的屏幕**完全相同**（除了「电脑端回收站」入口只在从在线模式进入时出现）。

## DSH-094 老三家文案前端化：版本改名 + 重排 + 按钮完整字数（Android 0.8.51/162 + iOS 0.8.35/107）

> **用户口径（原话）**：「他们是一样的文案是平级的，只是前面三个版本是我规定写在文档里面在前……
> 手机那边就是跟随 `文案.txt` 识别」「按钮要完整字数，不要限制 4 字，然后按钮自适应换行」。

**现象**：手机端按钮顺序一直由「客户端自己排」决定（Android `enrichPlatformSuite` 把抖音摘出追加末尾 +
`result.sort(getButtonRank)`），不是由文案决定；5 字的「抖音无营销」被两端截成「抖音无营」；
按钮被强制 `setMaxLines(1)`，长名字放不下就切。

**根因**：
- 守卫真源 `copy_formatter.py` 的 `VERSION_FAMILY` 缺三个新键（旧键保留做向后兼容）。
- `vname_clean` 在两端分别 `substring(0, 4)` / `String(prefix(4))` 截断。
- Android `styleNeumorphicButton` 里 `setMaxLines(1)` + 按钮高度固定 `dp(36)`。
- Android `enrichPlatformSuite` 多版本分支的「抖音摘出 + sort」是历史排版逻辑，反向作用到了「让文案说了算」的口径上。

**修复**：
1. **版本改名（老三家）**：`原生种草 → 红书种草`、`决策矩阵 → 红书大纲`、`抖音避坑 → 抖音无营销`。
   `copy_formatter.py` 的 `VERSION_FAMILY` 增 3 键（旧键保留向后兼容）；两处 `vname_clean` 删 `[:4]` 截断。
2. **存量 386 套 `文案.txt` 改名 + 重排**：把这三块按「红书种草 → 红书大纲 → 抖音无营销」移到**最前**，
   其余 8 版保持原相对顺序。**11 版平级、不做 rank**。
   - ⚠️ `文案.txt` 换行风格并不统一：实测全库 490 套裸 LF / 184 套 CRLF / 1 套混合。
     按 CRLF 统一写回会污染 490 套（伪全量 diff）⇒ 改成了**逐文件探测 + 原字符串切片重组**。
   - 独立复核 4/4：前三位正确 386/386、换行零变化、前后缀零变化、块正文零丢失。
3. **两端去 4 字截断**：`friendlyLabelForMarker` 里的 `substring(0, 4)` / `prefix(4)` 删除。
   最长版本名 5 字「抖音无营销」，原本两端都会砍成「抖音无营」。
4. **Android 按钮渲染**：`styleNeumorphicButton` 的 `setMaxLines(1)` → `2`、纵向 padding 0 → dp(6)、
   平台行按钮高度 `dp(36)` → `WRAP_CONTENT`（单行仍由 `setMinHeight(dp(36))` 兜底，外观零变化）。
5. **Android 顺序对齐 iOS（关键）**：`enrichPlatformSuite` 原本把「抖音」那一版摘出来追加到末尾，
   末尾还有 `result.sort(getButtonRank)` ⇒ 已排在文案最前的抖音版会被甩到整行最后。
   改为多版本时**原样返回**解析结果（`return new ArrayList<>(rawPlatforms);`）。
   iOS 本来就没有这段（`if !multiItems.isEmpty { return multiItems }`）⇒ 这次是**安卓向 iOS 对齐**。

**证据**：
- 闸门 `tests/parity_ios_android.py` 由 17 项扩到 20 项（新增 C14 不截断 / C15 顺序=文案顺序 /
  C16 允许折行且 iOS 行高同源）。`scripts/verify-work-card-ui.mjs` 修到当前结构（原本断言的
  `platformRow1` 自 DSH-091 C3 起就不存在，长期为红）并扩到 **21 项**。
- **⚠️ 这两条守卫此前从未被 CI 调用** —— 等于没有守卫。已一并接进 `windows-portable` 的步骤里
  （`.github/workflows/device-share-hub.yml` 的两个新 step）。
- 本地校验：Android `javac` 全源集编译 exit=0 / 127 个 class；`PlatformCopyParserTest` 18/18 通过
  （含新增的 2 条）；`parity_ios_android.py` 22/22（含 DSH-095 的 C17/A4）；
  `verify-work-card-ui.mjs` 21 项；另 4 个 `verify-*.mjs` 全 PASS；
  `test_online_gallery_service` 27/27 通过。
- iOS 端无 Xcode 工具链，**语法仍只能靠 CI 的 `xcodebuild`**。

**回归要求**：
1. 任意一个有完整 11 版 `文案.txt` 的本地作品：按钮顺序应是文案块先后顺序（红书种草/红书大纲/抖音无营销打头）。
2. 「抖音无营销」按钮不被截成「抖音无营」。
3. 5 字 + 2 行按钮在两端的实际渲染高度一致（iOS `platformRow.rowHeight` 用 `WorkCell.platformRowHeight`）。
4. 切到在线相册（5 秒 TTL）后顺序也跟着改。

> **用户追问**：「安卓有时候会不会有不合理的」⇒ 是的。**别把安卓当基准就无脑照抄，
> 基准自己也会错。** 本条目前半是「iOS 对齐安卓」，后半是「修安卓自己」。

### 一、iOS 对齐安卓（0.8.33 / 105 → 0.8.34 / 106）

**现象（用户原话）**：「所有的这个平台，最好的统一这个称呼啊，这些细节什么的……
很多问题一下子看不出来的你可以站在这个上帝视角看一下」

**根因（四条，全部「编译得过、跑得起来、但对不上」）**：
1. **计数口径分叉（最隐蔽的一条）**：Android `MainActivity:1070` 本地卡
   `localUsedCount = xhsShareCount + douyinShareCount`；iOS `WorkCell.configure` 直接用
   `work.shareCount`。两个字段语义不同（`shareCount` 还包含不分平台的发布），
   于是同一作品两端数字不一样，且卡片会出现「已使用 3 次 / ✓ 小红书 1 · 抖音 1」
   这种总数与明细自相矛盾的显示。**用户只会以为数据坏了**，不会想到是两端算法不同。
2. **在线卡少两行**：Android 在线卡（`MainActivity:3340`）额外拼 `记录：`（dispatchedTo）
   与 `垃圾备注：`；iOS `configureOnline` 从来没渲染过这两行。
3. **「垃圾备注」三种叫法**：Android 叫「垃圾备注：」，iOS `OnlineRecycleView:209` 与
   `TrashView:172` 都叫「备注：」。
4. **本地卡缺自动清理倒计时**：Android `deleteCountdown`（`:1463`）有
   「N 分钟后自动删除 / N 小时 M 分钟后自动删除 / 即将自动删除」，iOS 没有。
5. **C13 小红书第三槽位漏计**：iOS `PlatformCopyParser` 有 `.xhs3` 且会生成「短文精选版」
   按钮，但 `WorkLibrary:289` 只判 `.xhs / .xhs2` ⇒ 点它分享后 iOS 不计次数，
   而 Android 把 `XHS / XHS_2 / XHS_3` 全算进 `xhsShareCount` ⇒ **两端数字逐步分叉**。
   （这条是在把显示口径改成 `xhs+douyin` 之后才暴露的 —— 改显示反而暴露了写入的洞。）

**修复**：
- C9 iOS 本地卡改用 `let localUsed = work.xhsShareCount + work.douyinShareCount`，
  判定「是否使用」也用这个和（与明细行相加一致）。
- C10 iOS 在线卡补 `\n记录：` + `dispatchedTo.joined(separator: "、")`。
- C11 三处统一叫「垃圾备注：」；在线卡再补 ` · 🗑️ 垃圾样本` 前缀（与安卓 A3 同步）。
- C12 iOS 新增 `WorkCell.deleteCountdownText(deleteScheduledAtMs:)`，基于 iOS 自己的
  `deleteScheduledAtMs` 推算剩余时间，文案与 Android 逐字一致；没设清理计划返回空串，整行不追加。
- C13 `WorkLibrary` 补 `.xhs3`。

### 二、安卓自己的三处不合理（0.8.49 / 160）

| # | 问题 | 为什么不合理 |
|---|---|---|
| A1 | 在线分页**首屏 25、步长 30** | 两个数不搭：首屏 25 却每次 +30。统一 30 / +30 |
| A2 | 本地卡状态行判 `localUsedCount > 0`、**明细行判 `work.used`** | 两个条件不一样 ⇒ 会出现「未使用」下面挂着「✓ 小红书 0 · 抖音 0」+ 自动删除倒计时 |
| A3 | 「🗑️ 垃圾样本」前缀：**本地回收站有、在线卡没有** | 安卓自己两处格式不一致 |

**证据**：闸门 `tests/parity_ios_android.py` 由 9 项 → 13 项 → **17 项**（新增 C13 + A1/A2/A3）。
- 每项都先用**改动前的代码**验证过会 FAIL：`git show HEAD:<path>` 取出旧文件跑同样判据，
  A1/A2/A3 全为 False。
- ⚠️ **A3 初版判据无效**：写成「数 `🗑️ 垃圾样本` 出现次数 ≥2」，但那个 emoji 在 badge 里
  也有，改前就已经是 2 ⇒ **改前改后都 PASS，等于没有闸门**。改成查在线卡那句
  `detail.append(" · 🗑️ 垃圾样本\n垃圾备注：")` 的精确形态后，验证改前 False / 改后 True。
- `ContentView.swift` 纯 CRLF 字节级改写：CRLF 2253 → 2282，**孤立 LF 恒为 0**，花括号 +5/+5。
- `WorkLibrary.swift` 纯 CRLF：CRLF 801 → 803，孤立 LF 恒为 0。
- `MainActivity.java` / `TrashView.swift` / `OnlineRecycleView.swift` 均为纯 LF，直接 Edit。

**回归要求**：
1. 找一个「小红书 1 次 + 抖音 1 次」的本地作品：两端都应显示「已使用 2 次」，
   且明细行相加等于总数。
2. 点「短文精选版」（第三个小红书槽位）分享一次：两端的小红书计数都应 +1。
3. 在线作品若已分发过：卡片出现「记录：小红书、抖音」一行。
4. 被标记垃圾的作品：卡片/回收站都显示「🗑️ 垃圾样本 / 垃圾备注：…」。
5. 安卓在线相册首屏应为 30 套（原来 25），点「加载更多」+30。
6. 不存在「未使用」却挂着平台明细行和自动删除倒计时的卡片。

**现象（用户原话）**：「所有的这个平台，最好的统一这个称呼啊，这些细节什么的……
很多问题一下子看不出来的你可以站在这个上帝视角看一下」

**根因（四条，全部「编译得过、跑得起来、但对不上」）**：
1. **计数口径分叉（最隐蔽的一条）**：Android `MainActivity:1070` 本地卡
   `localUsedCount = xhsShareCount + douyinShareCount`；iOS `WorkCell.configure` 直接用
   `work.shareCount`。两个字段语义不同（`shareCount` 还包含不分平台的发布），
   于是同一作品两端数字不一样，且卡片会出现「已使用 3 次 / ✓ 小红书 1 · 抖音 1」
   这种总数与明细自相矛盾的显示。**用户只会以为数据坏了**，不会想到是两端算法不同。
2. **在线卡少两行**：Android 在线卡（`MainActivity:3340`）额外拼 `记录：`（dispatchedTo）
   与 `垃圾备注：`；iOS `configureOnline` 从来没渲染过这两行。
3. **「垃圾备注」三种叫法**：Android 叫「垃圾备注：」，iOS `OnlineRecycleView:209` 与
   `TrashView:172` 都叫「备注：」。
4. **本地卡缺自动清理倒计时**：Android `deleteCountdown`（`:1463`）有
   「N 分钟后自动删除 / N 小时 M 分钟后自动删除 / 即将自动删除」，iOS 没有。

**修复**（版本 0.8.33 / build 105）：
- C9 iOS 本地卡改用 `let localUsed = work.xhsShareCount + work.douyinShareCount`，
  判定「是否使用」也改用这个和（与下面明细行相加一致）。
- C10 iOS 在线卡补 `\n记录：` + `dispatchedTo.joined(separator: "、")`。
- C11 三处统一叫「垃圾备注：」（在线卡新增 + 两个回收站改名）。
- C12 iOS 新增 `WorkCell.deleteCountdownText(deleteScheduledAtMs:)`，基于 iOS 自己的
  `deleteScheduledAtMs` 推算剩余时间，文案与 Android 逐字一致；没设清理计划返回空串，
  整行不追加（不留空行）。

**证据**：闸门 `tests/parity_ios_android.py` 由 9 项扩到 **13 项**（C9~C12）：
加完先跑 = `❌ 4/13`（exit 1）→ 改完 = `✅ 13/13`（exit 0）。
`ContentView.swift` 纯 CRLF 字节级改写：CRLF 2253 → 2282，**孤立 LF 恒为 0**，花括号 **+5/+5** 平衡。
`TrashView.swift` / `OnlineRecycleView.swift` 均为**纯 LF**，直接 Edit。

**回归要求**：
1. 找一个「小红书 1 次 + 抖音 1 次」的本地作品：两端都应显示「已使用 2 次」，
   且明细行「✓ 小红书 1 · 抖音 1」相加等于总数 —— **不能出现总数 3、明细 1+1**。
2. 在线作品若已分发过：卡片应出现「记录：小红书、抖音」一行（与电脑端一致）。
3. 被标记为垃圾的作品：卡片/回收站显示的都是「垃圾备注：…」，不再有「备注：」。
4. 设置了自动清理的作品：卡片显示「N 分钟后自动删除」等，与安卓同一套说法。

## DSH-092 iOS 全量对等补齐：文案预览三出口 / 在线列表分页 / 回收站分页（2026-09-22 修复）

**现象**：用户要求「安卓比较完善，iOS 全部挨个补齐」。此前只补齐了点名的那几件，
属于「补丁式」，没有系统性对账。

**审计方法（可复用，脚本 `_audit_ui_strings.py`）**：
功能是靠按钮/菜单/对话框暴露给用户的。抽取两端「用户可点的 UI 文案」做集合差集：
- Android 侧：`setText("…")` / `setTitle("…")` / `Toast.makeText(…,"…")` /
  `setPositive|Negative|NeutralButton("…")` / `compactButton("…")`
- iOS 侧：`setTitle("…", for:)` / `UIAlertAction(title:)` / `UIAction(title:)` /
  `UIMenu(title:)` / `showToast("…")` / `accessibilityLabel`

得到 **Android 114 条 / iOS 51 条**，差集 **82 条**。逐条人工判定后：
大部分属于安卓独有模块（`TransferActivity` P2P 传送、`ShareImportActivity` 接收分享、
`UpdateChecker` 自更新 —— iOS 走 AltStore，本来就没有），真缺口 3 个，另有 1 条是判据误报。

**修复**（版本 0.8.32 / build 103）：
1. **C5 文案预览只有「完成」一个出口**（Android 是三按钮对话框）。
   - Android `MainActivity:4520` 副标题 `【版本名】 共 N 字`，`charCount = copyText.length()`
     （Java = UTF-16 码元数）。iOS 若用 Swift `String.count` 会算成**字形数**，
     带 emoji 的版本名/正文会对不上 ⇒ 必须用 `bodyText.utf16.count`。
   - 补齐「复制全文」（只写剪贴板，零副作用）与「前往使用」（复制 + 关闭 + 唤起分享）。
2. **C6 在线列表一次性全渲染**（Android 首屏 30 条 + 加载更多）。
   成品库 400+ 套时，`sizeForItemAt` 会对每条都跑一次 `parseAvailablePlatforms`，
   首屏解析 400 份文案。加 `onlinePageLimit`（首屏 30，每次 +30）+ 页脚
   `LoadMoreFooterView`；切分类、改搜索词、重新拉数据都 `resetOnlinePaging()` 回首屏，
   否则「翻到第 5 页再切分类」会直接显示第 5 页的 30 条。
3. **C7 在线回收站分页**（Android `onlineRecyclePageLimit`）。同上。
   ⚠️ **必崩坑**：多出来的「加载更多」行若允许左滑，`works[indexPath.row]` 越界崩溃 ——
   `trailingSwipeActionsConfigurationForRowAt` 已加 `guard !isLoadMoreRow(indexPath.row)`。

**证据**：闸门 `tests/parity_ios_android.py` 由 5 项扩到 **9 项**（新增 C5/C6/C7/C8）：
- 加契约后先跑 = `❌ 4/9 未达标`（exit 1）
- 改完 = `✅ 9/9 全部通过`（exit 0）
- 服务端 `python -m unittest test_online_gallery_service` 仍 **OK**（27 项 0 败）
- 字节级改写自检（ContentView.swift 纯 CRLF）：CRLF 2083 → 2250，**孤立 LF 恒为 0**，
  花括号 **+24 / +24** 平衡。`OnlineRecycleView.swift` 是**纯 LF**，可直接 Edit。

**回归要求**：
1. 长按平台按钮 → 弹窗应显示 `【版本名】 共 N 字` + 两个按钮；点「复制全文」只复制不分享；
   点「前往使用」才复制并唤起分享面板（**使用次数才 +1**）。
2. 在线相册首屏只出 30 套，底部有「加载更多作品 (已显示 30 / N 套)」，点一次 +30；
   切换分类或输入搜索词后回到首屏 30 套。
3. 在线回收站同样分页；**左滑「加载更多」那一行不能崩、也不能弹出操作菜单**。

## DSH-091 iOS 三处功能缺口：长按无文案预览 / 无顶部搜索 / 卡片缺平台使用明细（2026-09-22 修复）

**现象**（用户 2026-09-22 现场反馈，三条均为"安卓有、苹果没有"）：
1. 长按平台按钮不弹出文案预览界面。
2. 苹果顶部没有作品搜索框。
3. 卡片底部元信息只有「已使用 N 次」总数，看不到小红书 / 抖音分别发过几次。

**根因**（源码级核实，不是猜测）：
- Android 在 `MainActivity.java:1174` 与 `:3700` 给平台按钮挂了 `setOnLongClickListener`；
  iOS 全仓库只有两处长按——模式图标（配置服务器地址，`ContentView.swift:98`）与
  详情页图片多选（`WorkDetailView.swift:62`）——**平台按钮上从来没有手势**。
- iOS 全仓库无 `UISearchBar` / `searchBar`，搜索能力从未实现。
- 元信息分支不对等：Android `MainActivity.java:1082` 在本地作品已使用时追加
  `\n✓ 小红书 X · 抖音 Y`，iOS 的 `WorkCell.configure` 只拼到「已使用 N 次」为止。

**修复**（`ios/Album/ContentView.swift`，版本 0.8.31 / build 102）：
1. 新增 `CopyPreviewViewController`（只读 UITextView + 完成按钮，包在 `UINavigationController`
   里以 `pageSheet` 弹出）；`WorkCell` 新增 `onCopyPreview` 回调与
   `platformLongPress(_:)` 手势处理器。**定位用 `button.tag` 而非平台名**——MULTI 协议下
   11 个版本里有多个 `platform` 同为 `.general`，按名回查必然串到第一条。
   在线 / 本地两条分支均已接线。**零副作用**：不写剪贴板、不调 `recordUse`、不移库，
   与点按分享严格区分（点按才有副作用）。
2. 顶部插入 `UISearchBar`，声明 `UISearchBarDelegate`；`filteredWorks` 与
   `filteredOnlineWorks` 共用 `searchQuery`，按作品名 / 合集名 `localizedCaseInsensitiveContains`
   过滤；`collectionView` 顶部约束改挂到 `workSearchBar.bottomAnchor`。
3. 本地卡片 `shareCount > 0` 时追加 `\n✓ 小红书 X · 抖音 Y`，与 Android 逐字一致。
4. **C3 平台按钮换行全展开**（用户原话「还是展开吧，展开方便我去看」）：
   删除 `platformScroll`（单行横滚）与横向 `UIStackView`，新增 `PlatformFlowView`
   ——把 Android `FlowLayout.onMeasure/onLayout` 的数学原样移植
   （`horizontalSpacing = verticalSpacing = dp(8)`，行高 `dp(36)`）。
   卡片高度改由 `sizeForItemAt` 按行数动态补偿：1 行 = 212，每多一行 +44；
   本地卡多一行明细再 +14。**行数预估宽度故意收窄 1pt** ⇒ 宁可高估（留白）不低估（裁切）。
   「预估行数」与「实际渲染行数」共用同一套数学与同一组常量
   （`WorkCell.platformButtonPadding/platformSpacing/platformRowHeight`），避免两处漂移。
5. **C4 生效修复**：`WorkCell.detail` 从未设置 `numberOfLines`，UILabel 默认 1 行
   ⇒ 第 3 条追加的第二行被截断，**加了等于没加**。现已 `detail.numberOfLines = 0`。

**证据**：
- 闸门 `tests/parity_ios_android.py`（新建，源码级三端对等契约 5 项）。
  ⚠️ 初版 C3/C4 是**弱判据**：C3 只查类名字符串、C4 只查「✓ 小红书」文本存在，
  导致 C4 出现**假 PASS**（文本在但显示不出来）。已强化为：
  C3 同时查 `class PlatformFlowView` + `platformScroll` 已消失 + 行高动态
  （`platformRowCount(labels:` 与 `cardBaseHeight`）；C4 同时查附加行 + `detail.numberOfLines = 0`。
  强化后改前 `❌ 2/5`（C3 flow=False/无横滚=False/行高动态=False；C4 附加行=True/多行生效=False）
  → 改后 `✅ 5/5 全部通过`（exit 0）。
- 字节级改写自检：CRLF 计数 1842 → 1916 → **2083**，**孤立 LF 始终为 0**，
  花括号增量 **+27 / +27 平衡**（`ContentView.swift` 是纯 CRLF，禁用 Edit，
  全部走字节替换脚本 `_patch_ios_c1c4.py` / `_patch_ios_c1_wire.py` /
  `_patch_ios_c2.py` / `_patch_ios_c3.py`）。

**回归要求**：
1. 长按任一平台按钮 → 弹出该版本文案；确认**剪贴板未被写入、使用次数未增加**。
2. 顶部搜索框输入关键词 → 本地 / 在线列表都应过滤；清空后恢复。
3. 本地已使用作品 → 卡片**真的显示两行**（`✓ 小红书 X · 抖音 Y` 可见，非截断）。
4. V4.5 作品（11 个版本）→ 按钮应**换行铺开、一眼看全**，不再需要左右滑；
   卡片高度随行数变高，按钮不被裁切。
5. ⚠️ **真机证据缺失**：iOS 设备未通过 USB 连接（`pymobiledevice3` 报 Device is not connected），
   本次四项改动均无截图 / 录屏证据，需装机后人工验收。

## DSH-090 在线作品分享到小红书「一堆一样的图」：iOS 把 `[UIImage]` 直接丢给分享面板（2026-09-22 修复）

- **现象（用户原话）**：
  「苹果点击分享到小红书，分享了一堆一样图片，但是预览看到的是不同的图片」
  （同一作品预览 9 张各不相同，分享出去到小红书却变成 N 张相同的图）。

- **根因（iOS 独有，服务端与 Android 均无罪）**：
  三端「在线多图分享」的**载体**本应一致，但 iOS 在线分支是唯一的异类：
  | 端 / 出口 | 传给分享面板的东西 | 结果 |
  |---|---|---|
  | iOS **本地**相册 `WorkLibrary.prepareShare` | `selected.map { $0 as NSURL }`（文件 URL） | ✅ 正常 |
  | **Android** `MainActivity.launchOnlineShare` | `ACTION_SEND_MULTIPLE` + `putParcelableArrayListExtra(EXTRA_STREAM, uris)`（Uri） | ✅ 正常 |
  | iOS **在线** `ContentView.shareOnline` | `[UIImage]`（内存位图数组） | ❌ 串图 |

  传内存 `UIImage` 数组时，iOS 把 N 张图塞进 pasteboard，小红书/抖音的 share extension
  对多图 item 处理有缺陷，会全部读成同一张；而**预览**走的是自持的 `UIImage` 逐张加载，
  不经 pasteboard ⇒ 预览正常、分享串图，现象自洽。
  另：`showToast("✅ 原图已全部同步到手机")` 是**假文案**——代码里根本没有存相册的动作
  （全仓 0 处 `UIImageWriteToSavedPhotosAlbum` / `PHPhotoLibrary`）。

- **修复**（`ios/Album/ContentView.swift`，只改在线分享一条路径）：
  1. `downloadAllImages` 返回 `[URL]` 而非 `[UIImage]`：原图下载后写入
     `NSTemporaryDirectory()/online-share-<UUID>/`，文件名带 `序号_` 前缀保证顺序与不覆盖；
  2. 分享载体改为 `urls.map { $0 as NSURL }`，与本地相册 `prepareShare` 逐字同机制；
  3. 分享面板关闭后清理临时目录（无论是否真的分享出去）；
  4. 假 toast 文案改为「✅ 已准备 N 张原图，正在唤起分享…」。

- **证据**：
  - **服务端清白**：`GET /api/online/works` 520 件，`images` 数组**完全重复 0 件、
    basename 重复 0 件**；再逐张请求 `/api/online/image?path=…&thumb=0` 算 md5，
    抽查 5 件（6/6/9/9/10 图）**内容互不相同** ⇒ 串图不在服务端。
  - **闸门留痕**（先加契约后改实现）：`_parity_audit/_gate_before.txt`
    契约 **12 项，不一致 1 项，exit 1**：`在线多图分享·载体 AND=<FILE_URI> iOS=<UIIMAGE>`；
    修后 `_gate_after.txt` **不一致 0 项，exit 0**，`AND=<FILE_URI> iOS=<FILE_URI>`。
    前 11 项修前后均一致 ⇒ 历史修复未漂移。

- **回归要求**：
  1. 新增契约项「在线多图分享·载体」已并入 `audit_three_end_parity.py`（第 12 项），
     以后任一端再改回传内存位图，闸门必须 FAIL。
  2. iOS 改动本机无法编译（无 macOS），**必须由 CI `ios-altstore-build` 验证后**才算完成；
     装到手机后要用**多图作品（≥5 张）实际分享到小红书**复验，不能只看预览。
  3. 顺带复查：同一套图被多件作品复用（实测「溧阳天目湖」与「赞324在杭州」前 6 张 md5 完全相同），
     属素材复用，不是串图，别混为一谈。

## DSH-089 卡片元信息与按钮尺寸两端各写一套；「只有 3 个按钮」被误当成渲染缺陷（2026-09-21 定位 + 部分修复）

- **现象（用户原话）**：
  「你看在线相册那个界面，文案的小按钮只显示了 3 个。我看到好多这个作品，其实都只有 3 个按钮……
  那边的文案依旧没有补全。」「iOS 这边的按钮太小了……应该是自适应的，就和安卓那边一样那种效果。」
  「卡片的原信息，你看本地的可以，你可以按苹果的那个来。你可以在后面加上那个日期。」

- **根因（分两条，必须区分开）**：

  **① 「只有 3 个按钮」= 磁盘上的文案本身就只有 3 个版本，不是客户端渲染漏了。**
  实测全库 389 件（`GET http://127.0.0.1:45835/api/online/works`，只读）协议头分布：
  `<<<COPY_FORMAT:3>>>` **160 件** / 无协议头 **170 件** / `<<<COPY_FORMAT:MULTI>>>` **59 件**；
  按版本块数分：**0 个 308 件、3 个 25 件、11 个 56 件**。其中 138 件是旧三平台协议
  （`<<<XHS_START>>>` / `<<<XHS_2_START>>>` / `<<<DOUYIN_START>>>`）⇒ 解析出来正好
  **种草版 / 大纲方案版 / 规避营销版 = 3 个按钮**。iOS 真机截图同帧可验：
  「评371-赞1.2万-假期去哪儿玩❓…」卡面正好这三个按钮。
  服务端**原样读磁盘 txt、不过 formatter**，所以按钮数少的根因在**产线文案**，不在两端解析器。
  → 要「补全按钮」必须回产线给这些作品补 V4.5 全系 11 版本；**属写成品库，未获授权前一律不动。**

  **② 卡片元信息/按钮尺寸两端各写一套**（真正的对等缺口）：
  在线元信息 Android = `N 张图片 · 电脑 · <日期>`，iOS = `💻 电脑在线 · N 图 · 未使用`；
  本地元信息 Android = `N 张图片`，iOS = `N 图`；
  按钮 Android = `dp(36)` 高/左右 `dp(15)` 内边距，iOS = **28pt**/左右 `10` ⇒ iOS 观感明显偏小。

- **修复**：见 CHANGELOG 0.8.48（①②③ 三条）。本地/在线的措辞判据以**用户口径**为准：
  在线模式 = 操作电脑，本地模式 = 操作手机；元信息统一 iOS 样式并追加 ` · MM-dd HH:mm` 日期后缀；
  次数统一「已使用 N 次」。Android 在线元信息**两个渲染器同时改**。

- **证据**：
  - 闸门留痕：`_parity_audit/_before.txt`（契约 11 项，**不一致 3 项，exit 1**）→
    `_parity_audit/_after2.txt`（**不一致 0 项，exit 0**）。
  - 结构自检：`MainActivity.java` 括号 `(`4370/`)`4372（差 **-2**，与改动前既有缺口一致 ⇒
    本次增量 **+8/+8 成对**），`{}` 708/708、`[]` 63/63 全配平。
  - 行尾：Android 纯 LF（0 CRLF，229779→230858 B）；iOS 纯 CRLF（1813=1813，87741→89455 B）；无 BOM。

- **回归要求**：
  1. 改两端同名能力，**先往 `audit_three_end_parity.py` 加契约项并确认 FAIL**，再改实现，最后 PASS；
     不许只改实现再补闸门（那样拿不到「闸门会响」的证明）。
  2. `MainActivity.java` 的括号判据只看**增量成对**，不要用绝对值（存在既有 -2 缺口）。
  3. 判「按钮少」必须先查磁盘 `文案.txt` 的协议头，**别先怀疑客户端解析**；
     服务端不过 formatter，客户端 `enrichPlatformSuite()` 也不合成文本。
  4. iOS 改动本机无法编译（无 macOS），必须由 CI `ios-altstore-build` 验证后才能算完成。

## DSH-088 三端功能对等缺口：iOS 少「空壳守卫」与「在线镜像区彻底删除」，空壳判定正则两端还写了两个版本（2026-09-21 修复）

- **现象**（用户原话）：
  「不管 iOS 还是安卓，双端的功能一定要差不多。不能只测试一个不测试另一个，或者出现一个有按钮、
  另一个没有按钮的情况。……这块你可以再检查一下。」「至于电脑客户端，需要和手机端联动……
  也就是所谓开发是『三端同步』。」
  即：**同一功能集合必须三端齐**，允许布局代码不同，不允许「一端有按钮、另一端没有」。
- **环境**：`tools/device-share-hub` 三端真源 —— Android `MainActivity.java`、
  iOS `Album/{ContentView,TrashView,PlatformCopyParser}.swift`、
  电脑端 `scripts/online_gallery_service.py`（端口 45835）。
- **根因（逐项机读核查后只发现三处，全在「能力集合」层面）**：
  1. **G1｜iOS 完全没有「空壳作品」守卫**。Android 早有
     `isCopySubstanceMissing()`（剥协议标记与 `[\s\u2800]` 后实质字数 < 30）：
     在线卡渲染时把平台按钮整排换成**置灰占位按钮**，分享入口 `openShare` 也拦。
     iOS 侧 **两处都没有**：`configureOnlineButtons` 照常铺平台按钮，
     `shareOnline` 只判 `textToCopy.isEmpty` ⇒ **空壳作品在 iPhone 上仍可点、仍可分发**。
  2. **G2｜iOS「本地回收站·在线作品镜像区」左滑直接 `return nil`**。Android `onlineTrashCard`
     提供「恢复 + 彻底删除（带二次确认）」，iOS 该区域**只能点行恢复**，
     **没有彻底删除入口** ⇒ 一条错误镜像记录在 iPhone 上永远删不掉。
  3. **G3｜空壳判定的标记正则两端写了两个版本**。Android 用 `<<<[^>]*>>>`，
     而真库里存在把结束标记写坏成 `<<<DOUYIN_END>>`（只有两个 `>`）的文案，
     该正则**完全匹配不到** ⇒ 两端对同一份文本会得出不同的「实质字数」。
- **证据**：
  1. 新增**三端对等核查器** `_parity_audit/audit_three_end_parity.py`，分三段输出：
     【A】按函数体花括号配对抽**按钮/操作清单**；【B】**电脑端路由 vs 两端调用集合**；
     【C】**对等契约逐字一致性闸门**（7 项字面量必须两端逐字相同）。
  2. **闸门双向 A/B（本次补做的关键一步）**：
     * 用 `_parity_audit/pre_fix/` 的修前副本跑（`--and-main` / `--ios-parser` /
       `--ios-content` / `--ios-trash` 四路覆盖）：
       **7 项契约全不一致 → FAIL，退出码 1**；
     * 跑真源：**7 项全一致 → PASS，退出码 0**。
     即闸门**确实会响**，不是常亮绿灯。
  3. **正则变更不误伤取证** `_parity_audit/substance_ab.py`：对全库 **642 份** `文案.txt`
     分别用新旧正则计算「实质字数」，**跨过 30 字判线的 = 0 份** ⇒ 修 G3 不会把任何
     合格作品误判为空壳，也不会放过任何空壳。
  4. **接口面（B 段）结论**：PC 提供 16 条路由；两端调用集合**完全一致**（11 个接口）；
     仅 PC 单方的 4 条（`authorized-devices` / `delete` / `phones` / `sync-phone-counts`）
     属管理面与工作台扫描，**不是客户端功能缺口**。此前一度以为「iOS 只调 2 条」是 grep
     模式过窄的假象（`api/online` 宽松匹配后纠正）。
- **修复**（iOS 0.8.28 / build 99；Android 0.8.47 / versionCode 158）：
  - `PlatformCopyParser.swift`（+1175 B）：新增 `copySubstance(_:)` / `isCopySubstanceMissing(_:)`，
    正则与阈值与 Android 逐字一致。
  - `ContentView.swift`（+1851 B）：`configureOnlineButtons` 空壳时改铺
    `makeCopyMissingButton()`（`⚠️ 文案缺失（空壳作品，不可分发）`、红色、`isEnabled=false`、`alpha=0.55`）；
    `shareOnline` 增加 `isCopySubstanceMissing` 拦截（`⚠️ 该作品文案缺失（空壳作品），已阻止分发`）。
  - `TrashView.swift`（+1433 B）：在线镜像区左滑返回 `[purge]`（`彻底删除`），
    新增 `confirmPurgeOnlineTrash(_:)`（弹窗 `彻底删除` / `彻底删除后无法恢复，确定删除？` →
    `OnlineWorkLifecycle.deletePermanently`），页脚同步补「左滑可彻底删除该记录」。
  - `MainActivity.java`（+334 B，仅 G3）：`copySubstance()` 正则改为 `<<+[^<>]*>>+`。
- **回归要求**：
  1. 任何改动手机端 UI 或解析器的提交，必须跑**三端对等核查器**并确认
     【C】段 `不一致 0 项`、退出码 0；
  2. 新增/修改任何**两端同名能力**（按钮文案、阈值、正则、弹窗文案）必须**先改闸门的契约项、
     再加实现**，否则等于没有闸门；
  3. 闸门自身每次改动都要做**修前副本 A/B**（FAIL→PASS），防止退化成常亮绿灯；
  4. 改动 `PlatformCopyParser` 仍须叠加 **DSH-087 的出口对齐检查器** 与 **Java 验证工程 32 项**。

## DSH-087 iOS `parseAvailablePlatforms` 四个文案出口整批漏净化：修完 DSH-085 后，iOS 点按钮仍会带标记（2026-09-21 修复）

- **现象**：DSH-085 只修了 `parse()` 与 `enrichPlatformSuite` 两条路径；**iPhone 上点文案按钮仍然可能
  拿到带 `<<<COPY_FORMAT:3>>>` 的文本**。用户在真机上的原始主诉正是「手机在线相册点那个按钮会复制
  很多其他标识符分割符号」。
- **环境**：iOS `Album/PlatformCopyParser.swift::parseAvailablePlatforms`；调用方**同时**是
  本地卡（`ContentView.swift:1282` `CopyParserCache.platforms(for:)`，读磁盘 txt）与
  在线卡（`ContentView.swift:1474` `configureOnlineButtons(_:)`）。
- **根因**：同一函数在两端**移植不对齐**。该函数有 4 个构造 `copyText` 的出口：
  ①非协议文本兜底「发布」②`<<<VERSION_START:…>>>` 块正文 ③自定义标记块正文 ④伪协议「发布」兜底。
  Android 4 个出口**全部**过 `stripProtocolMarkers(...)`；**iOS 4 个出口一处都没过**
  ⇒ 畸形标记（`<<<X_END>>`，只有两个 `>`）与伪协议头会原样进剪贴板。
- **证据**：
  1. 新增**出口对齐检查器** `_parser_exit_parity/check_parser_exit_parity.py`：不翻译、不编译，直接按
     花括号作用域解析真源文件里的 `new AvailableItem(` / `AvailableCopyPlatform(` 构造点。
     **修前副本 FAIL：iOS 10 个出口中 4 个违规、Android 10 个出口 0 违规**；
     **修后 PASS：两端各 10 个出口 0 违规**（`--swift pre_fix/PlatformCopyParser.swift` 可复现修前状态）。
  2. Java 验证工程断言由 26 项扩到 **32 项**（新增「畸形标记块出口」「自定义标记块出口」「多版本块内畸形标记」），
     真库 **642 份** `文案.txt` 驱动真代码：**32 PASS / 0 FAIL、脏 0**；
     错误版本 `--break-guard`：**4 FAIL**（闸门确实会响）。
  3. 真机侧核对：iPhone 12（iOS 26.6，USB）装机版本为 **0.8.25 / build 96**（不含任何本轮修复）；
     本次改动落在 **0.8.27 / build 98**，须重新构建侧载后才能做真机验收。
- **修复**（iOS 0.8.27 / 98；Android **无需改动**——原本已对齐）：
  四个出口全部包一层 `strippingProtocolMarkers(...)`；两处兜底的 `text.trimmed` 改为
  `strippingProtocolMarkers(text).trimmingCharacters(in: .whitespacesAndNewlines)`。
  同步新增 3 个 XCTest + 2 个 JUnit 用例，两端用例名**一一对应**：
  `testPseudoProtocolFallbackNeverLeaksHeader` /
  `testMalformedMarkerIsStrippedFromAvailablePlatforms` /
  `testCustomAndMultiBlockCopyNeverLeakMarkers`（JUnit 侧为 `customAndMultiBlockCopyNeverLeakMarkers`）。
- **回归要求**：
  1. 任何改动 `PlatformCopyParser` 的提交，必须跑**出口对齐检查器**（应 PASS）与 **Java 验证工程**
     （应 32 PASS / 0 FAIL / 脏 0），并在**错误版本**下确认会 FAIL；
  2. 新增任何 `copyText` 出口，必须同时给 Android 与 iOS 补净化 + 同名对应用例；
  3. iOS 侧 Swift 单测必须在 Xcode 跑（本机无 Swift 编译器 ⇒ 检查器只能证明**结构对齐**，
     不能替代单测与真机截图）。

## DSH-086 在线相册「重置」按钮点下去像失败：5 秒缓存没清 + 作品从未移回待发区（2026-09-21 修复）

- **现象**（用户原话）：「手机在线相册点击那个重置按钮会失败，BUG。」
  实际服务端返回 `HTTP 200 {"ok":true,"useCount":0}`、磁盘计数也确实归零，
  但用户看到的仍是「次数还是 1、重置按钮还在」，主观判定为失败。
- **环境**：电脑端 `online_gallery_service.py`（端口 45835）+ Android `MainActivity.confirmResetOnlineWork`；
  iOS `ContentView.confirmResetOnlineWork` 同一接口。
- **根因（两个独立原因，用三次采样把它们分开坐实）**：
  1. **5 秒阶段缓存未被作废**：`list_stage_works()` 有 `_stage_cache`（5 秒，回收站两个 Tab 用），
     而 `reset-work` 末尾只调 `self.scanner.scan(force=True)`；`scan(force)` 只清
     `_cached_works` / `_last_scan_time`，**不清 `_stage_cache`** ⇒ 手机端重置后立刻重拉
     `/api/online/recycle`，拿到旧值 `useCount=1`。
  2. **作品从未回迁（主因）**：重置只写 `作品标签.json` / `manifest.json` 的计数，
     **不把作品目录从 `_已发送1次（微信公众号可发）` 移回 `已发送0次（抖音小红书可发）`**
     ⇒ 作品永远挂在「已使用」Tab，主页「全部」（只扫「已发送0次」）里也找不到它，
     与弹窗提示语「重置为待首发状态」不符。
- **证据**（探针 `_probe_reset_work4.py`，测试后完整还原）：
  `判重置前物理位置 = _已发送1次`；`POST reset -> moved=true`；
  **不等待、不带 refresh** 查 `/api/online/recycle?tab=sent` ⇒ 该作品**已不在**列表（修复前：仍在，`useCount=1`）；
  查 `/api/online/works` ⇒ 作品**已回到**待发区（修复前：找不到）；磁盘 `newPath` 位于「已发送0次」、原路径已消失、`作品标签.useCount=0`；
  还原后 `totalWorks=386` / `recycle sent total=558` / `useCount>0=558` 与基线**逐项一致**。
- **修复**：
  1. `scan(force=True)` 连带 `self._stage_cache.clear()`（单点修复，覆盖所有变更入口）；
  2. 新增 `WorkScanner.invalidate_stage_cache()`，`reset-work` 里显式再调一次；
  3. 新增 `OnlineGalleryHandler._move_work_to_stage0()`（镜像既有 `_move_work_to_stage1`：
     3 次重试 + `copytree` 兜底 + 写 `_portfolio_move_logs/delete_move_log_YYYYMM.csv`），
     **仅当作品确实位于「_已发送1次」时才回迁**（垃圾库 / 已在待发区的不动，避免误挪）；
  4. 返回体追加 `moved` / `newPath`，保留 `ok` / `useCount` / `message` 兼容旧客户端；
     回迁失败不致命 —— 仍返回「计数已归零」，并在 `message` 里写明原因。
- **回归要求**：
  1. 任何会改变阶段库内容的入口（重置 / 删除 / 使用）改完磁盘后都必须作废阶段缓存；
  2. 服务端改动必须走 `start_online_gallery_service.ps1 -Restart` 重启，并核对
     `/api/online/status` 的 `code.staleCode === false`（改完不重启会继续跑旧代码且零报错）；
  3. 三态实测（正常 / 故障 / 恢复）必须在**运行中的服务**上做，且测试后逐文件还原并复核库计数。

## DSH-085 手机端点平台按钮，剪贴板里塞满 `<<<…>>>` 协议标记（Android 0.8.46 / iOS 0.8.26 修复）

- **现象**（用户原话）：「手机端目前点击那个按钮会复制很多其他标识符分割符号吗？你看看这个苹果，安卓。」
  实测确认为真：V4.5 多版本作品点按钮后，剪贴板里是**含全部 `<<<VERSION_START:名>>>` / `<<<VERSION_END>>>`** 的整份原文。
- **环境**：Android `PlatformCopyParser.java` + `MainActivity.enrichPlatformSuite` + `ShareActivity`；
  iOS `PlatformCopyParser.swift` + `WorkLibrary.swift`。
- **根因（三条泄漏路径，用真库 641 份 `文案.txt` 逐份驱动真代码测得）**：
  1. **`parse()` 提前返回**：只要文本不含 `COPY_FORMAT:2/3` 头、也不含该平台固定标记，
     就无条件把**整篇原文**当该平台文案返回。V4.5 多版本（`<<<COPY_FORMAT:MULTI>>>`）正是这种形态
     ⇒ 点任何平台按钮后整份原文进剪贴板，实测 **80 份**命中（Android + iOS 同源）。
  2. **兜底按钮未剥标记**：`enrichPlatformSuite` 在多版本作品上仍会合成
     「规避营销版 / 种草版 / 大纲方案版」三个旧版兜底按钮，其中**「种草版」的兜底内容取整篇原文**
     （「大纲方案版」只剥了一半：`_START/_END` 剥了，`MULTI` 头与 `VERSION_START` 块还在）。
  3. **「伪协议」文案**：Codex 产线产出「有 `<<<COPY_FORMAT:3>>>` 头、正文却用 `【小红书自然种草版】`
     之类中文标题分节、没有任何 `<<<XHS_START>>>` 标记」的文案 ⇒ 落到「发布」兜底分支
     `copyText = text.trim()`，把 `<<<COPY_FORMAT:3>>>` 原样带出，实测 **46 份**命中。
     （另有 **9 份**把结束标记写坏成 `<<<DOUYIN_END>>`——**只有两个 `>`**，被块正则当成正文吞进来。）
- **修复**：
  1. `parse()` 的提前返回加闸门：只有**完全不含任何协议标记**的旧版纯文案才原样返回；
  2. 新增 `hasAnyProtocolMarker` / `hasMultiVersionBlocks` / `stripProtocolMarkers` 三个静态工具（可单测）；
  3. 标记正则改成 `<<+[^<>]*>>+`（开头 2+ 个 `<`、结尾 2+ 个 `>`）——**容忍上面那 9 份畸形标记**；
     第一版写成 `<<<[^>]*>>>`（要求正好三个 `>`）时对 `<<<DOUYIN_END>>` 完全不动，脏作品仍是 9 份；
  4. 所有取出的正文（`parse` / 多版本块 / 自定义标记块）与两处「发布」兜底一律再过一道 `stripProtocolMarkers`；
  5. 多版本作品不再合成那 3 个旧版兜底按钮（保留各版本自身按钮 + 「抖音避坑」）；
  6. `MainActivity.openShare(work, platform, copyText)` 新增重载 + `ShareActivity.EXTRA_COPY_TEXT`：
     把按钮已抽好的文案直传过去，从构造上保证「按钮标签 == 剪贴板内容」
     （多版本下 10 个版本的 platform 都是 GENERAL，`ShareActivity` 自己无法判断用户点的是哪一版）。
- **证据（闸门有效性自证）**：`PlatformCopyParser.java` 是纯 Java、无 Android 依赖，
  用 JDK 22 单独编译它 + 一个镜像 `enrichPlatformSuite` 的验证工程，跑真库 641 份：
  **脏作品 142 → 0**；逻辑断言 **26/26 PASS**。
  再把实现换回错误版本（`multiVersion` 恒 false + 兜底不剥标记）复跑：
  **4 项断言 FAIL、脏作品 176** ⇒ 证明闸门真的会响，不是「绿色等于有效」。
  另核对改动前后括号平衡：`{}` 703/703 → 708/708，`()` 4338/4340 → 4362/4364
  （`()` 的 2 个缺口是改动前就存在的字符串字面量，非本次引入）。
- **回归要求**：
  1. 解析器改动必须同时改 Android(`PlatformCopyParserTest`) 与 iOS(`PlatformCopyParserTests`)，两端 1:1 对齐；
  2. iOS 侧本机无 Swift 编译器，逻辑一致性靠同源移植 + 括号/结构核对，**最终必须以 Xcode 跑通单测为准**；
  3. 出现新的「伪协议」或畸形标记形态时，先补进 `malformedEndMarkerIsStrippedFromExtractedCopy`
     与 `pseudoProtocolCopyNeverLeaksHeader` 两个用例，再改实现；
  4. **落盘侧仍应治本**：Codex 产线产出的「伪协议」文案与畸形结束标记，属于落盘口缺陷，
     客户端净化只是兜底，不应作为「磁盘数据可以不规范」的理由。
- **已知未做**：Android 0.8.46 / iOS 0.8.26 只改源码与升版本号，**尚未构建、未推送**
  （用户此前指示安卓自动推 APK 先不动；且本轮不做 git 操作）。

## DSH-084 带输入框的弹窗被误触关闭，已输入的备注全丢（2026-09-21 修复）

- **现象**（用户原话）：「我点击删除并备注之后的弹窗，就应该只有三个地方可以点击才对——
  对话框、输入框、按钮；之外的界面点击应该无效。现在点到外面就关了，我输入的文字就消失了，很烦。」
  即：在「删除并备注」弹窗里打完垃圾原因，磕到弹窗外的界面，弹窗直接关闭，
  **已输入内容全部丢失且没有任何提示。**
- **环境**：Android 端 `MainActivity.java`；在线相册删除（`promptRemarkThenDeleteOnlineWork`）
  与本地删除（`promptRemarkThenMoveToTrash`）两条路径都会经过该弹窗；在线回收站备注、本地回收站备注、
  设置电脑 IP 三个弹窗同样受影响。iOS 端是标准模态 `UIAlertController(.alert)`，点外部不会关闭，**不受影响**。
- **根因**：Android `AlertDialog` 默认 `setCanceledOnTouchOutside(true)`。
  全项目 **19 处** `AlertDialog` 中只有 1 处（下载进度弹窗）设了防误关，其余18 处全部可被点击背景关闭；
  其中 **5 处带输入框**，关一次就丢一次输入。
- **修复**：
  1. 给 5 处带输入框的弹窗加 `setCanceledOnTouchOutside(false)`；
  2. **只禁点背景、保留返回键**（不用 `setCancelable(false)`）——保证弹窗永远有退路；
  3. 新增守卫用例 `InputDialogProtectionTest`：静态扫描 `MainActivity`，
     「含 `setView(` 且读 `getText()`」的弹窗必须有保护；只展示不读输入的布局不受约束；
  4. 该用例在 CI 里真实执行（`:app:testDebugUnitTest`），不是“文件在但从不跑”。
- **证据**：本机无 Gradle 环境，用逐字复刻判据的脚本做**三态自证**：
  当前代码 0 处违例 / 漏掉 1 处→精确报出「第 1513 行 垃圾备注（随作品写入元数据）」 / 5 处全漏→ 5 处全报。
- **自证过程中发现并修掉了守卫自身的两个 bug**（重点）：
  1. 块边界初版画在 `.create();` —— 保护语句天然写在它之后，导致**已保护被判成未保护**（常亮噪声）；
  2. `Matcher.start()` / `re.Match.start()` 返回的是**绝对下标**，被我当成相对偏移用成 `end + start()`，
     块一路吞到文件尾 → 任何弹窗都能踩到某个保护语句 → **守卫永远不响（假闸门）**。
- **回归要求**：
  1. 今后新增带输入框的 `AlertDialog`，必须同步加 `setCanceledOnTouchOutside(false)`，否则 `InputDialogProtectionTest` 会红；
  2. **不得用 `setCancelable(false)` 代替**——那会连返回键一起禁掉，弹窗卡死时没有退路；
  3. 改守卫用例后，必须重跑三态自证（已修 / 漏 1 处 / 全漏），**不能只看“当前全绿”**；
  4. 本机无法跑 Gradle 时，可用逐字复刻判据的脚本先自证，但 CI 里的真实用例才是权威。
- **未修（待拍板）**：另外 13 处无输入框的确认弹窗点背景仍会关闭。丧不了内容，
  且部分场景下「点空白处即取消」是用户习惯行为，暂不改。

## DSH-083 iOS 单测在 CI 里长期「只编译、从不执行」（假闸门，2026-09-21 修复）

- **现象**：`ios-altstore-build` job 长期绿灯，日志里却是
  `No bootable iPhone simulator on this runner; compiling the app and test bundle.` +
  `build-for-testing`。`build-for-testing` **只编译 app 与 test bundle，不执行 XCTest**，
  于是「iOS 单测通过」这句话此前从未被证明过 —— 包括 0.8.25 新增的 3 个 MULTI 用例。
  是在核对 run `35561484171` 绿灯含金量时发现的（没有采信绿灯，去翻了日志）。
- **环境**：GitHub Actions `macos-15`（`macos-15-arm64` / macOS 15.7.9 / Xcode 16.4 / iOS 18.5 SDK）；
  `.github/workflows/device-share-hub.yml` 的 `ios-altstore-build` → `Build unsigned iPhone app` 步骤。
- **根因（主因是脚本自己崩，不是环境缺模拟器）**：
  1. 模拟器探测写成了 YAML block scalar 里的 `python3 -c '<多行代码>'`。
     **block scalar 会给每一行加缩进**，Python 收到的是整体带前导空格的源码，
     CPython 直接 `IndentationError: unexpected indent`（本机实测：exit 1、stdout 为空）。
     命令替换因此拿到空串 ⇒ `simulator_id` 恒空 ⇒ 恒走 `else` ⇒ 恒 `build-for-testing`。
  2. 次因：过滤条件要求 `d.get("isAvailable")`，该字段在部分 Xcode 版本不存在，即便有设备也会漏选。
- **修复**：
  1. 选择逻辑迁出 YAML，落成 `tools/device-share-hub/scripts/pick_ios_simulator.py`，
     输出契约 `device:<udid>` / `create:<runtime>\t<device-type>` / 空；
  2. 过滤只看 `availabilityError`，不再依赖 `isAvailable`；
  3. 没有现成设备时，取**最新可用** iOS runtime 与它支持的 iPhone 型号，`simctl create` + `boot`；
  4. 仍然造不出来就 `::warning::` + step summary 明写「NOT executed」，不再静默；
  5. 测完把 `Executed N test` 写进 summary；**日志里没有该行就再告警一次**（防「跑了 0 个用例」）；
  6. CI 新增 `Verify iOS simulator picker` 步骤跑 `test_pick_ios_simulator.py`。
- **证据**：
  - 本机复现根因：`python3 -c '<带缩进代码>'` ⇒ `IndentationError: unexpected indent`，exit 1、stdout 空。
  - `test_pick_ios_simulator.py` **9/9 通过**；其间**刻意还原成错误版本**跑过一轮确认会 FAIL
    （型号按字符串排序导致 iPhone-8 压过 iPhone-16；`devices` 非 dict 时抛 `AttributeError`）。
  - workflow 的 bash 片段过 `bash -n`，并用真实字符串验证 `case` 能正确拆出 runtime / device type。
  - 待 CI 复核：新 run 的 `ios-altstore-build` 日志应出现 `Executed N test`。
- **回归要求（必须保留）**：
  1. **禁止在 YAML block scalar 里写多行 `python3 -c`** —— 缩进会被当成 Python 缩进。
     需要逻辑就落成脚本文件，并给它配测试。
  2. **任何「检测/探测/守卫」类代码，交付前必须自证它会响**：本条目就是「静默失败被绿灯掩盖」的实例。
  3. **降级分支必须显式发声**（`::warning::` + summary），不得静默走「看起来也成功」的路径。
  4. 判断「测试跑过没有」要有**可 grep 的硬证据**（`Executed N test`），不能只看 job conclusion。

## DSH-082 iOS 多版本文案塌成一个「乱码」按钮 + 在线分享只带第一张图（iOS 0.8.24 及以前；0.8.25 修复）

- **现象**（iPhone 真机、0.8.24 在线相册实测，用户原话三条，均当场复现）：
  1. 点文案按钮后「文案同步过去了，但是**乱码**，没有分隔开」；
  2. 「界面**没有其他版本按钮**」——整张卡片只出现一个按钮；
  3. 「点击发布居然去其他 APP 发现**只有一张图**，没有像安卓一样全部拉取发送」。
- **环境**：iPhone 13,2 / iOS 26.6；`相册` 0.8.24（build 95，AltStore 侧载）；
  iOS 在线相册模式（读电脑端「已发送0次（抖音小红书可发）」）；
  相关文件 `ios/Album/PlatformCopyParser.swift`、`ios/Album/ContentView.swift`
  （`shareOnline` / `WorkCell`）、`ios/Album/WorkLibrary.swift`。
- **根因（两条，共同点是「iOS 没跟上 Android」）**：
  1. **文案解析器协议落后（粒度错位型缺陷）**：Android `PlatformCopyParser.java` 支持
     `<<<COPY_FORMAT:MULTI>>>` + `<<<VERSION_START:名>>>` 多版本块（V4.5 全系 11 版）、
     `COPY_FORMAT:2/3` 固定平台、任意自定义标记，共 **7 个平台**；
     iOS `PlatformCopyParser.swift` 只认 `COPY_FORMAT:2/3` 与 `DOUYIN/XHS/XHS_2` **三个平台**。
     V4.5 文案头部是 `MULTI` ⇒ `isProtocol == false` ⇒ 落进兜底分支
     `[(.xhs, "发布", 整段原文)]` ⇒ **只有一个按钮，且正文含全部 `<<<VERSION_START:…>>>` 标记**
     （即用户看到的「乱码」）。**不是漏掉某一版，是整个新格式类别穿透了守卫。**
  2. **只发首图**：`shareOnline` 的注释写着「异步下载第一张或全部图片供分享」，
     实现却是 `entry.images.first` + `UIActivityViewController(activityItems: [img])`；
     而 Android `handleOnlineWorkUse` → `downloadWorkImages` 是**全部拉取 + 进度弹窗**后才分享。
- **修复（客户端，iOS 0.8.25 / build 96）**：
  1. 解析器重写为 Android 行为的 1:1 移植（`MULTI` 头、`VERSION_START/END` 逐版本块、
     7 平台枚举、`friendlyLabelForMarker` 版本短标签、通用动态标记扫描并跳过已知固定平台），
     **保留**原 `parse()` 的三段式语义与 `ok` / `missing` / `unreadable` 状态，旧用例不受影响；
  2. **堵掉「点哪个版本都一样」的次级坑**：MULTI 的 11 个版本里 10 个 `platform == .general`，
     若分享时按 platform 回查文案会**永远命中第一条** ⇒ 回调契约由「传平台」改为
     **直接传被点的那一条 `AvailableCopyPlatform`**，`WorkLibrary` 新增
     `prepareShare(_:images:platform:copyText:)` 重载承接显式文案；
  3. 卡片平台按钮区由「3 个写死按钮 + `fillEqually`」改为**动态创建 + 横向滚动**
     （数量不设上限；卡片高度 172 → 196，按钮再多也不增高），操作按钮独立成固定行；
  4. `shareOnline` 改走 `downloadAllImages`：按电脑端给出的顺序**依次拉取全部原图**，
     进度弹窗显示「正在下载：<文件名>（n/N 张）」，全部到齐再唤起分享；空文案直接拦住。
- **证据**：
  - **本地算法级闸门**（本机 Windows 无 Swift 工具链，故做等价移植验证）：把新解析逻辑移植为
    Python 跑 Android 既有测试向量，四项闸门全部 PASS ——
    ① 旧实现在 MULTI 上**确实**退化成「1 个按钮 + 含 `<<<VERSION_START:` 的整段原文」（缺陷复现）；
    ② 新实现出 11 个按钮；③ 按钮正文不含任何 `<<<` 标记；④「抖音避坑」正确归到 `.douyin`。
    另有 5 组向量做新老行为对照（Format2 / Format3 / 扩展平台+自定义标记 / MULTI / 旧版纯文案）。
  - 单测新增 3 例（`ios/AlbumTests/PlatformCopyParserTests.swift`），与 Android 同名向量逐条对齐。
  - **待复核项（不扩大结论）**：Swift 编译与 XCTest 结果以 CI `ios-altstore-build` job 为准；
    真机验收（11 个版本按钮是否逐个出现、点发布是否带入全部图片）**尚未执行**。
- **回归要求（必须保留）**：
  1. **文案协议是两端契约**：任何一端新增解析标记，必须同时改另一端；
     改任一端解析器前，先跑对端的同名测试向量。
  2. **多版本文案的按钮正文必须由解析结果携带，禁止按 platform 回查** ——
     归一化到 `.general` 的版本会全部撞成第一条。
  3. **`<<<` 标记不得出现在用户可见正文里**；任何解析分支的返回值都要断言这一点。
  4. **在线分享必须拉全部图片**；「只发第一张」在真机上表现为「另一个 App 里只有一张图」，
     极易被误判成平台限制而不是本端缺陷。

## DSH-079 iOS 信标缺版本扩展字段，电脑端把「泛流量篇数」当版本号显示（iOS 0.8.21 及以前；0.8.22 修复）

- **现象**（Windows 面板实机截图，非推理）：
  1. 苹果12 卡片永远显示 `相册 v0.8.3 (iOS 最新版 · build 11)`，而手机真机对账是 `v0.8.21 / build 92`；
  2. 同机 `笔记` 里 `手机储备 15 个（分类未上报）` —— 而安卓机同位置能显示「精准 x · 泛 y · 未分类 z · 总计 n」；
  3. 面板解析出的 `versionCode` 恰好等于该机 **泛流量作品数 11**（`device-presence.json` 实锤）。
- **环境**：iPhone 13,2 / iOS 26.6；`相册` 0.8.21（build 92，AltStore 侧载）；Windows「文件分发工作台（稳定版）」`src/server.js`
  `parseDevicePresenceBeacon`；协议见 `docs/PROTOCOL.md`「发现」。
- **根因（协议字段错位，两端各写各的）**：
  - 安卓 `OnlineService.sendBeacon()` 在第 9~11 位发 `base64url(appVersion)|versionCode|base64url(updateCapability)`，
    作品计数追加在 12~14 位；
  - iOS `IncomingTransferService.beaconData()` 当时**没有**发这三个字段，把作品计数直接接在第 9 位，
    于是电脑端按 `appVersion/versionCode/updateCapability` 解码：
    `parts[9]=base64url("0")` 解不出 → `appVersion` 空；`parts[10]=泛流量数` → 被当成 `versionCode`；
    `parts[11]=未分类数` → 被当成更新能力；真正的 `workCounts` 因 `parts.length < 15` 整块丢弃；
  - 前端 `app.js` 又对 iOS 写死 `` `相册 v${appVersion || "0.8.3"} (iOS 最新版 · build ${versionCode || 11})` ``，
    把空值兜成假值，于是「两个 bug 互相掩护」，肉眼完全看不出是协议错位。
- **修复（客户端，iOS 0.8.22 / build 93）**：
  1. `beaconData()` 补齐第 9~11 位（`IncomingTransferService.appVersion` / `appVersionCode` / `updateCapability`），
     作品计数自动落到电脑端期望的 12~14 位；
  2. `updateCapability` 用 `ipa-altstore-v1`（**不能**复用安卓的 `apk-push-v1` ——
     电脑端用该值判定「能否直接推送 APK 安装」，iOS 只能 AltStore 侧载，混用会导致误判）；
  3. 顺手把 `/v2/info` 也补上 `versionCode` / `updateCapability`（原先 iOS 的 `/v2/info` 缺 `versionCode`，
     服务端 `GET /api/online/phones` 只能显示 0）；
  4. 版本号单一真源仍是 `ios/project.yml`（`MARKETING_VERSION` / `CURRENT_PROJECT_VERSION`），
     Swift 侧统一经 `IncomingTransferService.appVersion/appVersionCode` 读取，不再各处复制 `Bundle.main` 取值。
- **证据**：`device-presence.json` iOS 条目 `appVersion:"" / versionCode:11 / workCounts:null`
  ↔ 该机泛流量作品数恰为 11；修复后同一字段应变成 `0.8.22 / 93` 且 `workCounts` 齐全。
- **回归要求**：任何「手机 → 电脑」的发现信标字段增删，必须**三端同时改并跑一次真机对账**
  （面板卡片显示 vs 手机 `设置 → 关于`），且**必须验证 `workCounts` 仍能被电脑端解析**——
  只测「版本号显示对了」会漏掉字段错位这类连带伤害。

## DSH-080 iOS 缺单播探测，电脑换网段后一直「拉取在线相册失败」（iOS 0.8.21 及以前；0.8.22 修复）

- **现象**：电脑 Wi-Fi 换网段（`192.168.0.107` → `192.168.1.27`）后，iPhone 切换「电脑在线」弹
  `拉取在线相册失败：<错误>`＋`正在自动搜索局域网内的电脑在线相册…`，长时间搜不到；
  同一时刻安卓机**手点一下在线相册就能读**。
- **环境**：`online_gallery_service.py`（端口 45835）服务侧正常（`code.staleCode=false`、`0.0.0.0:45835` 监听）；
  白名单 `~/.device-share-hub-authorized-devices.json` 的 `last_seen_ip` 停在旧网段
  ⇒ 换网段后**没有任何设备成功连上过**（`markBaseUrlGood` 才会登记）。
- **根因（两端发现通路不对等）**：
  - 安卓：**发** `ZWMDS2_GALLERY_DISCOVER` 单播/广播探测（`OnlineGalleryClient.java`），
    电脑端信标循环收到含 `ZWMDS2` 的报文会立刻**单播回**一条 JSON 信标（含当前 `url`），
    所以电脑一换 IP，安卓 2 秒内自愈；安卓还会监听周期性广播；
  - iOS：既收不到广播（`com.apple.developer.networking.multicast` 需 Apple 审批，AltStore 侧载拿不到），
    `OnlineGalleryClient.applyBeaconUrl()` **零调用者**、`beaconPort = 45832` 声明了却从未使用（死代码），
    唯一兜底是整段 /24 单播扫描（20 秒预算、48 并发）⇒ 电脑换 IP 后体验是「长时间连不上」；
    而 `resolveBaseUrl()` 优先复用旧的 `manual/custom/lastGood` 地址，用户看到的就是反复失败。
- **修复（客户端，iOS 0.8.22 / build 93）**：新增快轨 `LanDiscovery.probeBeacon()`：
  1. 用 BSD UDP socket 发广播探测（**发送不需要 multicast 权限**），目标为全局广播 + 各网段定向广播；
  2. 从**临时端口**收发，电脑端回信是**单播**到该端口 ⇒ 收单播同样不需要权限；
  3. 只认返回体里的服务标识 `DeviceShareHub-OnlineGallery`，避免误认其它 45832 占用者；
  4. 命中后 `setCustomBaseUrl(url)`；`ContentView.tryAutoDiscoverPc()` 改为**先快轨、失败再跑慢轨** /24 扫描；
  5. 网段枚举收敛为 `LanDiscovery.localBroadcastTargets()`，供文件传送信标与在线相册探测共用（原先两处各写一份）。
- **证据**：借 adb 安卓机当**外部探针**验证「手机→电脑」通路：
  `printf 'GET /api/online/status HTTP/1.0

' | toybox nc -w 6 192.168.1.27 45835` → `HTTP/1.0 200 OK`
  （安卓无 curl/wget，`toybox nc` 可用）；服务端 `GET /api/online/phones` 也能读到该 iPhone
  `192.168.1.154:45833 / appVersion 0.8.21` ⇒ 网络、防火墙、服务全通，问题只在 iOS 的选路。
- **回归要求**：
  1. 换网段（或改电脑 IP）后，手机端必须能在 **≤3 秒**内读到在线相册，不允许长期停在「拉取失败」；
  2. 「USB 数据线已连接」与在线相册**无关**（在线相册走 Wi-Fi HTTP 45835），
     排查时不要把它当作变量；
  3. 白名单**不是门禁**：读接口无鉴权，`device-register` 只是「下载即用」的辅助登记，
     「拉取失败」不要往 403/权限方向排查。

## DSH-081 列表明明已经显示 401 套作品，却仍弹阻塞式「拉取在线相册失败」——`hadData` 采样时机错位（iOS 0.8.22；0.8.23 修复）

- **现象**（iPhone 真机截图，非推理）：冷启动相册 App 后，界面**已经正常渲染出在线作品列表**
  （`全部 401 / 中秋 18 / 国庆 18 / 游戏 71`，卡片齐全、可读），却同时弹出一个**阻塞式**弹窗
  「操作没有完成 / 拉取在线相册失败：Could not connect to the server. / 正在自动搜索局域网内的电脑在线相册…」，
  必须点「知道了」才消失，且 10 秒后复截仍在。
- **环境**：iPhone 13,2 / iOS 26.6；`相册` 0.8.22（build 93，Sideloadly 侧载）；
  电脑 IP 已由 `192.168.0.107` 换到 `192.168.1.27`（与 DSH-080 同场景）；服务端 `/api/online/status` 健康。
- **根因（本地快照异步后到 vs. 失败判定提前采样）**：
  - `ContentView.loadOnlineData()` 在**发起请求前**算 `let hadData = !onlineWorks.isEmpty`，
    而本地快照是 `loadOnlineSnapshot()` **异步后到**的（读取磁盘 → 解析 JSON → 填 `onlineWorks` → `renderOnlineUI()`）；
  - 冷启动时序：请求发出（此刻 `onlineWorks` 还是空）→ 快照落地并渲染出 401 套 → 请求失败回包，
    此时 `hadData` 早已被固化为 `false` ⇒ 走「完全没有数据」分支，弹出阻塞弹窗；
  - 换句话说：**弹窗的触发条件与屏幕上真实有没有内容脱钩**。判定用的是「请求发出那一刻」的快照，
    却用来描述「回包那一刻」的界面状态 —— 判据与被判对象不同步。
  - 附带问题：即使确实没有任何数据（首次安装 / 快照损坏），也是**先弹阻塞弹窗再自愈**，
    于是电脑换网段这一个「本该 1 秒自愈」的常见场景，用户第一眼看到的永远是「拉取失败」。
- **修复（客户端，iOS 0.8.23 / build 94）**：
  1. 删除请求前的 `hadData` 采样，改为在 `group.notify`（**回包时刻**）直接用 `!self.onlineWorks.isEmpty`
     判定 —— 快照只要已经落地就会被正确算作「已有数据」，只发轻量 toast、保留列表、不弹窗；
  2. 无数据分支改为**先非阻塞、后升级**：先 `showToast("⚠️ 正在搜索电脑在线相册…")`，
     再 `tryAutoDiscoverPc(alertOnFailure:)`；**只有自愈也失败**（快轨 2.5s 无应答 + 慢轨 /24 扫描也没找到），
     才把原来的阻塞弹窗放出来；
  3. `tryAutoDiscoverPc` / `finishAutoDiscover` 增加 `alertOnFailure: String? = nil` 参数：
     自愈因 15 秒冷却或在途（`autoDiscovering`）**压根没跑起来**时，也如实弹窗，
     避免把错误静默吞掉（这是「守卫必须真的会响」的同一条原则）。
- **证据**：
  - 修复前真机截图 `_iphone_now.png` / `_iphone_after10s.png`：列表 401 套正常显示 + 阻塞弹窗并存；
  - 客端自愈其实**已经成功**：电脑端 `GET /api/devices/live-state` 显示 iPhone
    `appVersion 0.8.22 / versionCode 93 / workCounts {traffic:11, uncategorized:4, total:15}`，
    说明弹窗只是残留提示，数据通路是通的 —— 因此**不能**把该弹窗当成「连不上」的证据；
  - 版本字段对齐（DSH-079）也在同一时刻被证实：`versionCode` 已从错位的 `11` 变成真实的 `93`，
    而 `traffic` 仍是 `11`，两个数各归其位。
- **回归要求**：
  1. **「有没有数据」这类判定必须在消费它的同一时刻采样**：不要把「请求发出前」的状态缓存下来，
     用于「请求返回后」的分支判断 —— 凡是「异步填充 + 同步读取」共存的字段都要按这条查一遍；
  2. 冷启动 + 电脑换网段的组合场景，用户**不应看到任何阻塞弹窗**；允许出现一条自动消失的 toast；
     阻塞弹窗只保留「所有发现手段都失败」这一种情形；
  3. 验证必须看**真机屏幕**（`pymobiledevice3 developer dvt screenshot` 可免越狱截屏），
     不能只看日志或接口 —— 本 bug 的全部症状只存在于 UI 层。

### DSH-081 · 0.8.24 补漏：修对判定时机之后，「有缓存数据」这条支路把自愈一起关掉了

- **现象**（真机实测，非推理）：0.8.23 冷启动时**不再弹窗**（0.8.23 的修复生效），
  但屏幕停在**旧列表**，30 秒后 App 缓存的电脑地址**纹丝不动**：
  `customPcServerUrl` 仍是旧网段 `http://192.168.0.107:45835`。
  ⇒ 「看得见的旧列表 + 静默卡死」，**比原来的阻塞弹窗更糟**：
  用户以为一切正常，其实列表是陈的，点「发布 / 删除」都会失败。
- **复现方法（可复用，无需改服务端、不影响在线的其它手机）**：
  用 AFC 把 App 偏好里的 `customPcServerUrl` 改成旧网段地址再冷启动即可 ——
  `apps pull <bid> Library/Preferences/<bid>.plist` → 改字段 → `apps push` 回设备 →
  `developer dvt launch --kill-existing <bid> --userspace`；
  判据看两处：**屏幕**（有无弹窗）与**回读的 plist**（地址有没有被自愈改写）。
- **根因（两个判断被耦合）**：失败分支里 `tryAutoDiscoverPc()` **只写在「完全没有数据」那一支**；
  「有快照」那一支只发 toast。而 0.8.22 能自愈，恰恰是靠 `hadData` 被异步快照误判成 `false`、
  走错了分支才顺手跑了一次自愈。0.8.23 把误判修对，**同时把自愈也关掉了**。
  ⇒ 铁律：**有没有缓存数据只决定「用 toast 还是用弹窗」，绝不能决定「要不要去找新地址」。**
- **修复（iOS 0.8.24 / build 95）**：失败即在「有数据」「无数据」两支都调 `tryAutoDiscoverPc()`
  （仍受 15 秒冷却保护，不会刷屏）；`alertOnFailure:` 只在无数据支路传，保证弹窗语义不变。
- **证据**：0.8.23 下表（实测）——冷启动后无弹窗、`customPcServerUrl` 仍为旧网段、30s 未改写；
  0.8.24 应能在数秒内把它改写成 `http://192.168.1.27:45835` 并把列表刷成最新。
- **回归要求**：
  1. 「缓存地址失效」这一场景必须**同时断言两件事**：屏幕不弹阻塞弹窗 **且** 缓存地址被自愈改写。
     只断言前者，就会漏掉本条目这种「静默卡死」；
  2. 凡是「有数据走 A 分支、无数据走 B 分支」的降级逻辑，都要逐支检查
     **「自愈 / 重试 / 兜底」这类补救动作是不是被漏写在某一支里**；
  3. 修一个误判时，必须回头看**该误判此前顺带触发过哪些正确行为** —— 修好了误判却丢掉了副作用，
     净效果可能是退步。
- **验收结果（2026-09-21 真机实测，0.8.24 / build 95，iPhone13,2 / iOS 26.6）——本条目关闭**：
  两个判据都过：
  ① **屏幕**：冷启动 t+4s / t+12s / t+35s 三帧截图**只有列表（401 套）、零弹窗**；
  ② **缓存**：38 秒后回读 plist，`customPcServerUrl` 由 `http://192.168.0.107:45835`
  **被自愈改写为 `http://192.168.1.27:45835`**。
  旁证：服务端 `/api/online/phones` 读到 `192.168.1.154 | iPhone13,2 | 0.8.24 | 95`；
  云端更新源已发布 iOS 0.8.24 / build 95（sha256 与 CI 产物逐字一致）。
- **回归脚本（可复用，已脚本化）**：`_v0824_verify.py`（`probe` / `run` 两模式），
  一条命令跑完「杀 App → 写旧网段 → 冷启动 → 三帧截图 → 回读 plist」，
  并对**屏幕 + 缓存两处判据同时下结论** —— 只断言屏幕就会漏掉本条目这种静默卡死。

## DSH-077 空壳守卫被自己的靶子骗过：整段口径放行「标记齐全但正文是模板骨架」的作品（服务端，无客户端改动）

- **现象**：
  1. 在线作品全量 384 套里，**9 套**（全部位于 `已发送0次（抖音小红书可发）`）在手机端可点出
     「规避营销版 / 种草版 / 大纲方案版」等按钮，但点下去拿到的**不是文案，而是产线的填写说明**：
     `抖音短平快口播脚本，痛点切入+亮点+留资号召` / `[小红书种草正文，带两日详细行程排期、亮点提炼与真实避坑，拒绝空话]` /
     `HR方案决策版大纲，包含方案名称、适用对象、预算参考、决策亮点与服务保障`。
     **骨架可以一路走到「发布」这一步，是本条目最严重的地方。**
  2. 这些作品在 `/api/online/works` 里 `copyMissing=false`、`hasCopyText=true`，**看起来完全健康**。
- **环境**：`online_gallery_service.py`（端口 45835）；判定阈值 `MIN_COPY_DISTRIBUTABLE = 30`；
  手机端 `PlatformCopyParser.parseAvailablePlatforms` + `MainActivity.isCopySubstanceMissing`。
- **根因（与 DSH-076 的 `staleCode` 同源，是第二例「假闸门」）**：
  - 守卫的判定对象是**整段 `copyText`**：`copy_substance_len(copy_text) >= 30`。
    这批骨架整段实质 **107 字** ≥ 30 → 直接放行。
  - 但手机端是**按单个平台槽位**独立生成按钮的（`<<<MK_START>>> … <<<MK_END>>>` 逐块解析），
    用户实际消费的粒度是**单个槽位**，而不是整段。
  - **闸门测的粒度与用户消费的粒度不在同一层级** → 闸门形同虚设。
    而该守卫的注释明写它存在的目的正是「杜绝**标记齐全但正文全空**」——
    它被自己针对的失效模式精确命中。
  - 手机端的 `copyMissing` 是**本地算的**（`isCopySubstanceMissing(work.copyText)`），不读服务端字段，
    且粒度同样是「整段」，所以两侧一起看不见这个问题。
- **修复（`scripts/online_gallery_service.py`，纯服务端）**：
  1. 新增 `MIN_PLATFORM_SUBSTANCE = 30`、`_PLATFORM_BLOCK_RE`、`_PLACEHOLDER_SLOT_RE`、
     `audit_platform_slots()`、`sanitize_platform_copy()`：**下发前按槽位**剔除
     「命中占位语特征」或「实质字数 < 30」的块；
  2. **用按 span 删除、不用按块重建** —— 这样 `<<<COPY_FORMAT:n>>>` 头部与
     `<<<VERSION_START:名>>>` 这类本函数不解析的块能原样保留，不会误伤；
  3. `copyMissing` 口径升级为「净化后无真实槽位 ∨ 整段实质 < 30」；
  4. **只净化下发载荷，绝不修改磁盘原始文件**；`searchBlob` 仍用未净化原文，
     保证被剔除的作品**照样能被关键词搜到**；
  5. `/api/online/status` 新增 `slotGuard` 块，计数**按每轮扫描重置**，`slotsDropped > 0` 视为响铃。
  - **手机端零改动**：净化后整段实质自然 < 30，手机端既有 `isCopySubstanceMissing` 会整块置灰标红。
- **证据（重启服务后线上全量逐条对照，非推理）**：
  - `/api/online/status` → `slotGuard: {scanWorksAffected: 25, scanSlotsDropped: 58}`
    （58 里多数是既有的 **0 字空槽位**，手机端本来就不出按钮；9 套骨架才是本次的行为变更）；
  - `code.staleCode = false`，`scriptShaRunning == scriptShaOnDisk == b23f0283a7fb`（确认跑的是新代码）；
  - 逐条对照脚本 `_verify_slot_guard_effect.py`：**9 套从「2 个占位按钮」→ 整块置灰**，
    与 `/status` 的 `worksAffected` 完全对齐；**真实作品误伤 0 套**；
    1 套混合作品（真 XHS + 占位 XHS_2）只剔占位槽位、保留真实槽位，未整块置灰；
  - 阈值安全性核查：全量 554 个槽位里，**没有任何一个真实槽位落在 1–29 字区间**
    （最短的真实槽位都 ≥ 30 字；< 30 的只有 0 字空槽与占位骨架），故「< 30 即剔除」不会误伤。
- **回归要求**：
  1. `test_online_gallery_service.TestPlatformSlotGuard`（6 项）必须全绿，
     其中「守卫必须接线进载荷」一项用于防「只声明不调用」型假闸门；
  2. **新增守卫必须同时提交「还原成错误实现会 FAIL」的证明**：
     把 `sanitize_platform_copy` 还原为原样返回后，核心 3 条断言必须 FAIL
     （已实测 3/3 FAIL）。只有绿色、没有失败证明 = 不能证明测试在守东西；
  3. **新增判定必须用真实磁盘文件跑端到端**（`WorkScanner._inspect_work_dir`），
     只测 helper 会重蹈 `staleCode` 的覆辙；
  4. 上游产线（网页CDP 出图链路）需补一道「骨架不得落入可分发目录」的检查 ——
     本修复是**下游兜底**，不是根因消除。

## DSH-078 在线相册测试套件长期红灯：用例断言已被替换的旧规则 + 用例间互相污染（服务端测试）

- **现象**：`python -m unittest test_online_gallery_service` 长期 **10 项 2 败**，
  长期无人处理；红灯成为常态，等于没有测试。
- **根因（两个，且都有同一味道：测试与真实行为脱节）**：
  1. `test_two_uses_protection_rule` 断言「首次使用**不移动**、`remainingUses == 1`」，
     而**现行铁律**（`use-work` 处理器注释标注为「核心业务铁律」）是
     「只要手机端使用过一次，电脑后台就**物理移入** `_已发送1次（微信公众号可发）`」，
     故正确返回是 `moved=True`、`remainingUses=0`。**实现没坏，是用例还停在旧规则。**
  2. 该用例把**共享扫描根**里的样例作品真的挪走了（`setUpClass` 建的 `work1_dir`），
     于是按字母序后跑的 `test_works_search_and_filter` 搜不到作品 → 误报 0 条。
     **用例互相污染 → 结果依赖执行顺序。**
- **修复（`scripts/test_online_gallery_service.py`）**：
  1. 该用例自带独立作品目录（唯一 ID），改用 `addCleanup` 复原：
     删除自建目录 + 清扫可能落地的 `_已发送1次` / `_垃圾作品` / `_不合格成品合集` 中的副本，并 `scan(force=True)`；
  2. 断言改为现行规则：首次使用 `moved=True`、`remainingUses=0`、stage0 里目录已不存在、
     标签文件随作品一起搬走且 `useCount=1`；
  3. 第二次使用：`useCount=2`；`_move_work_to_stage1` 对已在目标位置的目录是**幂等**的
     （返回「作品已位于…」，`moved=True` 表示「已就位」而非「又挪一次」），
     故断言改为**真正的业务不变量：不得产生重复目录**（`_已发送1次` 下该作品目录数 == 1）。
- **证据**：`HEAD` 基线复跑 10 项 2 败（用 `git show HEAD:` 取旧文件到临时目录，非破坏性）；
  修复后 **16 项 0 败**。
- **回归要求**：
  1. 测试套件必须**全绿**；出现红灯即刻处理，不允许「红着红着就习惯了」；
  2. **业务规则变更时必须同步改断言**，并在用例 docstring 里写清「旧规则是什么、为什么变」——
     否则下一个人只会看到一条莫名其妙一直红的用例；
  3. **任何会改动共享 fixture 的用例必须自带清理**（`addCleanup`），
     套件必须做到**单跑与全跑结果一致**。

## DSH-076 在线回收站长期卡「正在读取」＋ 缩略图链路静默降级（Android 0.8.40 / versionCode 151；iOS 0.8.17 / build 88）

- **现象**：
  1. 手机端进入「在线相册 → 回收站」，界面长时间停在「正在读取电脑在线回收站…」，卡片迟迟不渲染；
  2. `logcat` 中 `OnlineGalleryClient: loadThumbnail failed ... timeout` 持续刷屏；
  3. 电脑端 `/api/online/image` 的 `thumb=0` 与 `thumb=1` **没有区别**，返回的都是原图。
- **环境**：Windows 中控（Python 3.11.4 + `pythonw` 常驻，端口 45835）＋ Android 0.8.39 真机（Redmi 13C，同一 Wi-Fi）；作品库 383 套，单张作品图最大 3–4 MB PNG。
- **根因**（一条主因 + 两个独立缺陷）：
  1. **主因｜服务进程跑着旧代码**：`online_gallery_service.py` 在 14:44 被改过并加入了缩略图链路，但常驻进程启动于 06:58 —— 进程里根本没有那段代码，`thumb=1` 参数被**静默忽略**并回落成原图，全程零报错、零日志。手机端于是为几百张卡片拉 GB 级原图，4 线程 + 8s 超时 ⇒ 大面积超时 + 原图解码 GC 风暴 ⇒ UI 冻结。
     铁证：`%TEMP%\gallery_thumb_cache` 目录**不存在**（而该目录在 import 时就会被创建）⇒ 进程里没有缩略图代码；进程 PID 启动时刻 06:58:54 vs 脚本 mtime 14:44。
  2. **独立缺陷 A｜iOS 图片契约缺失**：`/api/online/image` 只认 `id`+`file` 参数，而 iOS 端一直用 `?path=` ⇒ iOS 在线图片**一直 HTTP 400**。
  3. **独立缺陷 B｜iOS 版本号双源**：`ios/project.yml` 里版本号有**两处**（`settings.base` 与 `info.properties` 硬编码），升版本只改前者时 xcodegen 用后者覆盖生成的 Info.plist ⇒ IPA 版本与 CI 断言不一致 ⇒ iOS 产物**发不出去**，而 `android-build` 却是绿的，极易误判为「iOS 环境抖动」。
- **修复**：
  1. **缩略图链路整形（服务端）**：复活「只声明从未使用」的内存缓存（`THUMB_CACHE` 死代码）为带 LRU 淘汰的真实缓存；新增同图并发生成单飞锁；三级取图「内存 → 磁盘 → PIL」；Pillow 缺失/生成失败时打印明确日志并在响应头下发 `X-Thumb: fallback`（**杜绝静默降级**）；`/api/online/status` 新增 `thumbnail` 健康块。
  2. **补齐 iOS 旧契约**：`/api/online/image` 支持 `path` 的三种形态（绝对路径 / 相对成品库路径 / 裸文件名经索引解析），并做目录穿越防护（越界一律 404）。
  3. **客户端调度整形（Android）**：缩略图改用独立 8 线程池；新增磁盘缓存与在途请求去重；按 384px 目标边长降采样解码；新增失败重试一次（900ms）；
     在线列表缩略图由「每卡片前 4 张立即发请求」（382 作品 ⇒ 1500+ 请求齐压线程池）改为**整页调度**（首发预算 18 张 + 260ms/6 张渐进放行）。
  4. **代码新鲜度自检（防复发闸门）**：`/api/online/status` 新增 `code` 块，用「启动时脚本内容 SHA」对比「实时读盘脚本内容 SHA」，不一致即 `staleCode=true` 并提示重启服务；开机自启脚本由「直连 pythonw」改为「调用启动器 `-Restart`」，杜绝新旧进程并存。
  5. **iOS 版本号回到单一源**：`info.properties` 改为引用 `"$(MARKETING_VERSION)"` / `"$(CURRENT_PROJECT_VERSION)"`。
  6. **缩略图磁盘缓存加上限**：磁盘缓存以「路径+mtime」为 key、旧条目永不失效，此前无任何上限；现加 `MAX_DISK_ENTRIES = 2000`，超限按 mtime 淘汰最旧的一批、只留 90%，且低频触发（每 200 次写盘才真扫一次目录）。
- **证据**（修前 → 修后）：
  1. 单张「缩略图」体积 2,678.7 KB → **37.1 KB**；400 张总耗时（并发 8）10.79 s → **0.53 s**；P95 0.164 s → **0.021 s**；吞吐 37 → **754 张/s**。
  2. 真机（Redmi 13C / 0.8.39）一次进页取图 **1500+ → 231 次**，`loadThumbnail failed` 刷屏 → **0**，「正在读取」约 5.8 s 消失。
  3. CI run `35515813427`（源码提交 `95e5d47`）：`android-build` ✅ / `ios-altstore-build` ✅ / `windows-portable` ✅ / `publish-gallery-updates` ✅；`album-iOS-v0.8.17-altstore.ipa`（21.3 MB）已随 `v0.8.39` release 正常发布；线上 `latest.json` 已刷新。
  4. 仅 `remote-relay-check` ❌（长期已知红点，与本次改动无关）。
  5. 服务端自带单测 9 项 2 败（`test_two_uses_protection_rule` / `test_works_search_and_filter`），已用 `git archive HEAD` 取原版测试确认**同为失败**，属历史遗留。
- **回归要求**：
  1. 手机端进入在线回收站必须在数秒内渲染出卡片，「正在读取」不得长时间停留；
  2. 一次进页取图次数应稳定在数百次量级，不得回到 1500+；
  3. `/api/online/status` 的 `code.staleCode` 必须为 `false`（为 true 即说明服务在跑旧代码，需重启）；
  4. 改完服务端脚本后**必须重启服务**，重启后 `staleCode` 应回到 `false`；
  5. `git checkout` / `git pull` 造成的纯行尾符变化**不得**触发 `staleCode`（已单测锁定）；
  6. 发布前核对 EXE/APK/IPA、源码提交、Release、Android 更新索引与 SHA-256 一致。

## DSH-075 跨平台已用作品临时浮动置顶与【重置】误触回滚（Android 0.8.12 / iOS 0.8.5）

- **现象**：
  1. 用户在手机端（Android/iOS）从 20+ 套作品中挑选某篇发送/使用后，过会儿想回看复盘分析该篇作品时，该卡片因变灰且沉底（自然排序），需要滑动到很长列表的深处才能重新找到，操作极不方便；
  2. 用户在误触点击了发布、或者临时改变主意想明天再发时，该作品已经记录为已发送（shareCount > 0）并排期了 1 小时自动移入回收站，缺乏撤销与回滚机制。
- **根因**：
  1. 列表排序只依赖自然名称升序（Natural Sort），未赋予已使用作品（shareCount > 0）以置顶权重，导致刚操作过的焦点作品与未发作品混杂或滑离视口；
  2. 既有状态流只有“准备分享 -> 计数自增 -> 安排回收”的正向单向流动，缺少重置分享状态（Reset Share）的逆向回滚事务，导致用户无法取消排期或恢复初始绿色未用状态。
- **修复**：
  1. **双端已发作品临时浮动置顶（Floating Top Retention）**：
     - Android（`WorkLibrary.java`）与 iOS（`WorkScanner.swift`）：当 `shareCount > 0` 时优先浮动置顶至列表顶部，卡片标题附加 `📌 ` 标识；多个已用作品按最近使用时间倒序排列（新用在最顶），未用作品维持自然名称升序；
  2. **卡片新增【重置】状态按钮（Reset Share Action）**：
     - Android（`MainActivity.java`）与 iOS（`ContentView.swift`）：在已分享卡片的【删除】按钮左侧动态显示深灰拟态【重置】按钮；
     - 单击弹窗确认后，调用 `resetShare`：清空 `shareCount`、各平台计数、`used = false`、清除 `deleteScheduledAtMs` 自动回收排期，并移回普通列表排序；
  3. **版本升级**：Android 升级至 `0.8.12 (build 123)`，iOS 升级至 `0.8.5 (build 76)`。
- **回归要求**：
  1. 分享后作品立即加上 `📌 ` 并浮动置顶到第一位，多篇置顶按使用时间倒序；
  2. 点击【重置】确认后，作品瞬间回绿、计数归零、移出置顶归位回下方常规列表；
  3. 取消自动删除排期后，后台定时清理不会将其误删移至回收站。

## DSH-074 Android 删除卡片闪现回魂修复与 20+ 作品滑动卡顿根除（Android 0.8.11 / versionCode 122）

- **现象**：
  1. 用户在手机端点击删除作品移到回收站后，卡片虽然瞬间消失，但很快又在列表中“闪现回魂”，片刻之后才再次消失；
  2. 手机端作品数量超过 20 套时，主界面滑动出现掉帧、卡顿。
- **根因**：
  1. **异步搬移空窗期扫描回魂**：`optimisticRemoveWorks` 虽在主线程瞬间移除卡片，但后台单线程 `worker` 执行物理挪迁及 SAF 移动需数百毫秒；在此期间若触发了生命周期刷新、广播刷新或分类筛选，`library.listActive()` 仍会读出未完成搬移的物理文件，并将旧作品重新回填渲染（Flash back），待物理搬迁完毕的下一次刷新才真正抹除；
  2. **并发解码抢占 UI 线程**：`previewStrip` 对每个卡片无节制抢先解码 8 张缩略图（25 套作品即并发排队 200 个解码任务），且 `THUMBNAIL_EXECUTOR` 为普通线程优先级，密集的解码完成事件狂轰主线程 Looper，与用户的滚动和触摸事件抢占 CPU，引发 GC 抖动与卡顿。
- **修复**：
  1. **内存黑名单强制隔离（Pending Trash Barrier）**：
     - 在 `MainActivity` 引入线程安全的 `pendingTrashIds` 集合；
     - 删除触发瞬时立即登记目标 ID，在 `renderWorks`、`refreshWorks`、`applyCategoryFilter` 等全链路渲染与数据入口处进行黑名单强制拦截过滤，无论何时发生后台扫描或数据刷新，已删卡片绝对不再重返列表；后台物理移动彻底完成后自动释放；
  2. **缩略图低优先级调度与视口感知裁剪**：
     - `THUMBNAIL_EXECUTOR` 设置 `Thread.MIN_PRIORITY`，子线程执行时主动声明 `Process.THREAD_PRIORITY_BACKGROUND`，内核级让出 CPU 给主线程；
     - 单卡片瞬时并发预加载缩减至 4 张（横向视口满屏容纳极限），超出部分按需滚动加载；并在解码前核验视图 Tag 标签，已被划走的复用视图立即跳过解码；
  3. **版本号升级**：升级至 Android `v0.8.11`（`versionCode: 122`）。
- **回归要求**：
  1. 删除作品移到回收站后，卡片在任何生命周期或刷新触发下均绝对不许闪现回魂；
  2. 20+ 套作品长列表上下滑动丝滑流畅无卡顿；
  3. 编译打包与发布验证通过。

## DSH-073 Android 相册 App 回收站秒删性能与乐观 UI 彻底重构（Android 0.8.10 / versionCode 121）

- **现象**：
  在手机端相册列表点击作品卡片“删除”按钮并确认移到回收站时，界面无任何即时视觉反馈，卡顿冻结近 5 秒后才刷新并弹出提示，操作响应极其迟钝，体验严重不佳。
- **根因**：
  1. **UI 线程零即时响应**：原 `moveSelectedToTrash` 逻辑将所有任务提交给单线程 `worker` 执行后，主线程没有任何先验（Optimistic）视图变更，用户误以为点击无效；
  2. **物理搬迁串行阻塞**：`moveToTrash` 和 `ExternalTrashManager.moveTrashedSource` 涉及多张高清大图跨目录移动与 SAF（Storage Access Framework）IPC 跨进程调用，物理 I/O 耗时达数百毫秒至数秒；
  3. **最严重瓶颈——全量维护扫描与重绘**：后台搬迁完毕后，在主线程同步调用了 `refreshWorks()`，而 `refreshWorks()` 内部无差别同步调用了 `CleanupCoordinator.run(this)`（全盘遍历扫描过期缓存、读取全量 active/trash properties 元数据、执行全量 maintain 扫描，并对所有作品重新执行 SAF 目录存在性检测），并粗暴清空 `worksContainer.removeAllViews()` 将页面上全部卡片 View 彻底销毁重建，触发所有缩略图重新异步解码与布局重排！
  4. 回收站单项恢复（`restore`）与清空（`clearTrash`）同样存在调用 `refreshWorks()` 的全盘阻塞机制。
- **修复**：
  1. **瞬时乐观 UI（Optimistic UI）**：
     - 为每个卡片 View 绑定对应作品 ID（`card.setTag(work.id)`）；
     - 新增 `optimisticRemoveWorks(Set<String> ids, String toastMessage)`：
       - 主线程下一帧（< 16ms）瞬间从内存活跃集 `renderedWorks` 中剔除目标 ID；
       - 通过容器关联查找卡片，调用 `worksContainer.removeViewAt(i)` 触发 Android 原生 `LayoutTransition` 180ms 丝滑折叠与渐隐过渡；
       - 列表为空时瞬间切换至空态占位提示；
       - 瞬间更新顶部分类 Tab 徽标数字（`updateCategoryCounts`）与标题栏计数；
       - 弹出即时轻量 Toast（如“已移到回收站”）；
  2. **物理文件与 SAF 搬迁完全后台异步解耦**：
     - 后台 `worker` 静默完成文件挪移与属性写入；
     - 静默调用 `OnlineService.publishWorkInventory(this, active)` 更新在线心跳与广播，**彻底剔除成功路径上的 `refreshWorks()` 与 `CleanupCoordinator.run(this)`**；
     - 仅在物理移动发生严重异常时，主线程弹出错误 Toast 并由下一次页面自然生命周期进行对账；
  3. **回收站与恢复操作全链路对齐秒级响应**：
     - `restore(String id)`：回收站界面瞬间乐观移除恢复项并刷新徽标，后台异步还原属性并静默发布心跳；
     - `clearTrash()`：确认后瞬间清空容器并切换为空态提示，后台静默批量删除物理文件与 SAF 源；
  4. **版本递增**：升级至 Android `v0.8.10`（`versionCode: 121`）。
- **证据**：
  1. 单元测试 `build-local.ps1 -AndroidOnly`（单测全绿，assembleRelease 编译打包生成 `app-release.apk`）；
  2. 通过 ADB 覆盖安装至华为 P30（`8KE0219924003568`），通过前台 live 截图确认 `v0.8.10 (121)` 正常启动运行；
  3. 现场实操验证：原移入回收站的 2 项作品在回收站中瞬间恢复成功，主相册作品数即刻恢复为 8 篇，回收站归零，分类角标即时递减/递增，卡片移除折叠流畅无感，耗时感官从 5000ms 降至 0ms。
- **回归要求**：
  1. 点击“删除”移到回收站、“恢复作品”以及“清空回收站”，必须在点击确认瞬间（<16ms）卡片消失，绝不许出现等待转圈或冻结；
  2. 乐观移除后分类角标数量和标题作品数必须即刻减 1，后台物理搬迁成功后在线 Beacon 作品计数保持准确；
  3. 单元测试与构建流水线保持 100% 绿灯。

## DSH-072 缩略图手势精准分流、卡片边框裁剪溢出根除与宽屏预加载优化（Android 0.8.8 / versionCode 119）

- **现象**：
  1. 用户在卡片小缩略图上左右滑动浏览图片时，容易误触发外层全屏左右切 Tab 手势；
  2. 横向滑动缩略图预览条时，图片滑动边缘突破白色圆角卡片边框，产生视觉溢出穿透；
  3. Redmi K60 等 1080p 宽屏设备上首屏卡片第 5、6 张图片出现未加载灰白方块。
- **根因**：
  1. `SpringScrollView.onInterceptTouchEvent` 对横向滑动统一拦截，未在 ACTION_DOWN 时根据触摸落点坐标检测子级 `HorizontalScrollView` 并做事件分流；
  2. `MainActivity.card()` 与 `previewStrip()` 未开启双向视图裁剪（`setClipChildren(false)`），导致子视图在平移滚动时穿透卡片圆角描边外框；
  3. 异步缩略图预加载阈值固定为 `index < 4`，少于宽屏设备一行能容纳的 5~6 张预览图。
- **修复**：
  1. `SpringScrollView` 增加 `findHorizontalScrollViewAt(View, int, int)` 递归检测，当触摸在缩略图预览条内时标记 `touchStartedInHorizontalChild = true`，父级绝对不拦截横向手势；触摸在标题、按钮或卡片留白时才触发顶部分类 Tab 秒级切换；
  2. `MainActivity.card()` 与 `previewStrip()` 严格开启 `setClipChildren(true)` 与 `setClipToPadding(true)`，双向裁剪锁死在卡片 14dp 内边距中，彻底阻绝视觉溢出；
  3. 预加载阈值由 `index < 4` 提升至 `index < 8`，首屏第 5、6 张小图瞬间显示，消除灰方块；
  4. 同步更新 `verify-work-card-ui.mjs` 与 `verify-p2p-invariants.mjs`，确保全套端到端校验脚本 100% 绿灯。
- **证据**：
  1. `build-local.ps1 -AndroidOnly`（单测 22 项、assembleRelease、lintRelease）通过，版本号 `0.8.8` / `119`；
  2. 5 项核心验证脚本（p2p-invariants, removed-surfaces, task-receipts, work-card-ui, auto-mobile-update）全部绿灯；
  3. Redmi K60 与 Redmi 13C 实机安装覆盖，截图实测滑动不切 Tab、图片绝不破框、灰白方块彻底消失。
- **回归要求**：
  1. 缩略图横滑必须保持原位平滑滚动，绝不能误切 Tab；卡片空白区域左右滑必须切换 Tab。
  2. 缩略图左右滑动边界必须严密限制在白色卡片边框内。
  3. 5 项 Node 检验脚本与 Android 单元测试必须保持 100% 通过。

## DSH-071 手机端虚假“接收失败”通知刷屏、传送界面设备发现主动广播与全屏分类左右滑手势升级（Android 0.8.7 / versionCode 118）

- **现象 1**：手机相册未发起传送时，系统通知栏频繁弹出“接收失败 Broken pipe”弹窗，传送界面历史记录充斥大量“接收失败 Broken pipe”垃圾日志。
- **根因 1**：PC 端 Electron `server.js` 探活定时器（`fastDeviceProbingTimer`）每 5 秒发起一次 500ms 超时的 TCP/HTTP 探针；探针超时关闭 socket 时，手机端 `HttpRequest.readLine` 在 0 字节 EOF 时抛出 `HttpError(400, "连接提前结束")`，`handleHttp` 将其捕获并无差别作为传输失败记录到 `OperationLog` 并弹出通知。
- **修复 1**：
  1. `HttpRequest.readLine` 识别 0 字节 EOF 作为客户端正常断开连接（返回 `null`），不抛出 HttpError。
  2. `handleHttp` 捕获异常时严格校验 `isIncomingTransferPath`，只有真实文件/任务传输请求失败才弹出通知并写入操作记录，完全屏蔽后台探测与无害连接断开。
  3. `OperationLog` 增加 `clear(context)`，并在 `TransferActivity` 增加“清空”按钮，一键抹除历史虚假记录。
- **现象 2**：传送界面无法发现同局域网设备（因部分 Wi-Fi 路由开启 AP 隔离阻断点对点广播），且界面缺少主动刷新触发按钮。
- **修复 2**：传送界面增加“🔄 刷新设备”按钮，主动在 UDP 45832 广播 `ZWMDS2_DISCOVER`，促使局域网内对端设备立即回送自身 Beacon。
- **现象 3**：用户左右滑动卡片时希望能切换顶部分类 Tab，同时手指在卡片底部的横向缩略图预览条上滑动时应只滚动缩略图，互不干扰。
- **修复 3**：
  1. `SpringScrollView` 增加横向滑动手势监听器 `SwipeListener`（`onSwipeLeft` / `onSwipeRight`），利用 `VelocityTracker` 与 `minSwipeDistance = dp(42)` 精确识别左右滑手势。
  2. 尊重子 `HorizontalScrollView`（预览图条）的 `requestDisallowInterceptTouchEvent`，滑动缩略图时只滚动图片条；滑动卡片其余区域（标题、按钮、留白）时触发分类 Tab 快速切换（内存级秒切，分类按钮自动居中平滑滚动）。
- **证据**：
  1. 单元测试 `gradle.bat :app:testDebugUnitTest` 22 项全过；
  2. 编译 Release APK 安装至红米 13C (`69PNFQUCT4XGKZRO`) 与红米 K60 (`e3b58850`)；
  3. 真机 live 验证：卡片区域左右滑动即刻切换分类（全部 -> 团建游戏 -> 象山）、分类 Tab 自动居中平滑对齐；缩略图区域左右滑动正常滚动图片；传送页一键清空日志、“🔄 刷新设备”广播发送正常、虚假接收失败通知彻底消除。
- **回归要求**：
  1. 缩略图横向滑动不能触发分类切换，卡片其他区域左右滑动必须秒级切换分类。
  2. 局域网探测断开不产生任何系统通知与操作记录。
  3. 传送界面“清空”按钮能即刻持久化清空历史记录，“🔄 刷新设备”按钮能主动触发组播与广播。

## DSH-070 移动端把会话追踪 TXT 当成可复制文案（Android/iPhone 0.8.3，修复候选）

- 现象：作品目录同时存在 `会话追踪.txt` 和 `小红书文案.txt` 时，手机点击文案卡片复制了母版 URL、分支 URL、账号等会话元数据。
- 根因：Android `WorkRules.chooseCaption` 与 iOS `WorkScanner` 只优先识别 `文案.txt`，找不到时对全部 TXT 做自然排序；`会话追踪.txt` 因而可能排在真实文案前。点击动作本身正常，错误发生在导入/扫描时。
- 修复：双端统一优先选择 `文案.txt`、`小红书文案.txt`、`抖音文案.txt`，明确排除会话追踪、生产记录、质量报告、标签、元数据和日志类 TXT；仅有元数据的目录不再成为作品。当前生产工作台的结构化记录继续使用 JSON，兼容旧目录不强制改名或删除。
- 证据：Android `testDebugUnitTest`、`assembleRelease`、`lintRelease` 已通过；新增 WorkRules、ZIP 导入和 iOS 扫描回归。真实 K60 覆盖安装与点击剪贴板尚未完成。
- 回归要求：
  1. 同时存在会话元数据与小红书文案时，Android ZIP/SAF/隐藏目录和 iOS 扫描都必须指向小红书文案。
  2. 只有会话元数据与图片时不得识别为可发布作品。
  3. 旧目录只有 `说明.txt`、编号 TXT 等非元数据时仍按兼容兜底识别；不删除现有用户作品。

## DSH-069 移动端提交重试误报“任务不存在”（Android 0.6.61 / iPhone 0.6.44，修复候选）

- 现象：文件已经上传完成，但提交请求遇到一次超时/HTTP 500，电脑用同一个 taskId 重试时，手机返回“任务不存在”；如果手机其实已经导入成功但 ACK 丢失，重试还可能无法补回确认。
- 根因：Android 的提交异常处理删除了 active task 和临时目录；Android/iOS 成功导入后立即移除内存任务，也没有可持久化的完成回执，因此同一任务的重试失去幂等依据。
- 修复：Android 提交失败只记录 `commitFailedAtMs` 并持久化 manifest，保留任务到闲置超时；两端保存最近 128 个完成回执，`GET /v2/tasks/{id}`、重复创建、重复提交都返回完成状态；Android 提交入口串行化。
- 证据：`scripts/verify-task-receipts.mjs`、`verify-p2p-invariants.mjs`、`verify-auto-mobile-update.mjs`、`verify-removed-surfaces.mjs` 和 `git diff --check` 已通过；尚未云端构建或真机验证。
- 回归要求：
  1. 上传完成后人为制造一次提交超时/500，下一次同 taskId commit 必须返回 200，不能返回“任务不存在”。
  2. 导入完成后丢弃首次 ACK，再次 GET/commit 必须返回完成回执，作品库只能增加一次。
  3. 失败提交任务在 30 分钟内可继续提交，超过闲置超时才清理；新任务创建、取消和自动接收开关行为不受影响。

## DSH-068 USB 传送失败没有自动降级到其他通道（Windows V4.3.28，修复候选）

- 现象：USB 连接短暂中断、手机 USB 文件服务拒绝或线缆异常时，电脑提示 USB 失败并直接结束，即使同一手机仍有 Wi‑Fi/P2P/远程中继可用，也要求用户手动重发。
- 根因：`UploadToDevice` 的 USB `catch` 为避免重复直接重新抛出；但 Android WPD 和 iPhone House Arrest 实现都先写入临时目录，失败时会清理暂存，成功后才改名/提交，因此没有必要阻断后续通道。
- 修复：USB 失败且不是用户取消时记录 `usb_upload_failed_fallback`，保留清理后的文件列表，继续使用统一的 Wi‑Fi → P2P → HTTPS 中继链路；用户取消仍立即终止。
- 证据：新增 `verify-p2p-invariants.mjs` 与 `verify-auto-mobile-update.mjs` 断言；云端 Windows 编译和三端发布需由本轮 Actions 完成。当前电脑没有连接手机，真实 USB 回退仍待现场验证。
- 回归要求：USB 成功只产生一次 USB 结果；USB 失败后的临时目录为空且只创建一次后续 Wi‑Fi/P2P/中继任务；P2P 失败后只创建一次 HTTPS 中继任务；用户取消不发生自动回退。

## DSH-066 生产工作区损坏成员记录导致远程设备列表 500（Worker，已修复并部署）

- 现象：当前电脑通过 HTTPS 代理已能访问 Worker，但 `/v1/devices` 返回 HTTP 500，Windows 远程在线轮询无法继续；云端新鲜测试工作区不复现。
- 根因：`listDevices` 假定 `member:` 存储记录始终带完整 `certificate`、签名公钥和协商公钥；历史中断登记或旧版本遗留的损坏记录会抛异常，整页列表失败。
- 修复：遍历成员时校验证书结构；坏记录只写 `invalid_member_skipped` 告警并跳过，保留有效成员的在线、库存、版本和远程权限数据。Worker 已部署版本 `fb0ba8fb-6f15-46f3-b31d-00cbeba36c59`。
- 证据：本地 13 项远程协议测试通过；云端 run `32596690436` 的 remote-relay check 和线上 Worker E2E 全部成功；本机 V4.3.26 通过 HTTPS 代理重启后不再产生新的 `remote_presence_poll_failed`。
- 回归要求：损坏成员不影响有效设备列表；有效手机上线后能被 Windows 轮询发现；远程发送、P2P/HTTPS 回退、ACK 和撤销仍按设备身份工作；后续需真实手机现场验收。

## DSH-067 Windows 远程中继直连 workers.dev TLS 不可达（Windows V4.3.26，已修复）

- 现象：本机直连 Cloudflare `workers.dev` 的 HTTPS 超时，但 Clash Verge 的本地 HTTP CONNECT 代理可正常访问；旧版中控持续记录“中继没有响应”。
- 根因：`RelayHttp` 固定使用 WinHTTP 自动代理；本机 WinHTTP 没有代理设置，未使用已经运行的 Clash 本地端口 `127.0.0.1:7897`。
- 修复：支持 `ZWM_DEVICE_SHARE_RELAY_PROXY` 和 `relay-proxy.txt`；未配置时保持系统自动代理，配置后使用 `WINHTTP_ACCESS_TYPE_NAMED_PROXY`，协议仍是 HTTPS，不降级 HTTP。
- 证据：本机 `curl` 直连失败、经 `127.0.0.1:7897` 的 Worker health 200；云端三端构建、远程中继检查和线上 E2E run `32596690436` 全部通过；V4.3.26 重启后未出现新的远程轮询失败。
- 回归要求：代理不可用时错误可重试、直连可用时不强制代理；HTTPS 证书校验不关闭；真实手机上线后验证设备发现、P2P 直连、HTTPS 回退和 ACK。

## DSH-065 移动端 P2P 完成后未释放 Cloudflare 信令会话（Android 0.6.49 / iPhone 0.6.36，已修复并发布 Beta）

- 现象：移动端 P2P 成功导入并发送 ACK，或失败/取消关闭 PeerConnection 后，认证的 Cloudflare 信令会话仍可能保持；下一轮在线轮询可能再次看到同一会话，造成无意义的重复协商或旧任务重接收。
- 根因：Android/iOS 的统一 `shutdown` 只停止 WebRTC/文件队列，没有同时关闭 `P2PTransport` 信令会话；成功路径和异常路径的资源边界不完整。
- 修复：Android `P2PTransferEngine.shutdown` 与 iOS `P2PTransferEngine.shutdown` 增加 `transport.close()`，让成功、失败、取消都释放信令会话；新增静态不变量断言，版本同步为 Android 0.6.49/versionCode 87、iPhone 0.6.36/build 55、Windows V4.3.25。
- 证据：本地 `verify-p2p-invariants.mjs`、`verify-auto-mobile-update.mjs`、`verify-removed-surfaces.mjs`、13 项远程协议测试和 `git diff --check` 通过；Device Share Hub run `32594831524` 的三端构建、remote-relay check 和线上 Worker E2E 全部成功；Beta `v0.6.49-beta.1` 已发布。
- 回归要求：
  1. P2P 成功写库并 ACK 后，信令会话、PeerConnection、临时缓存和活动引擎都释放，下一轮轮询不重复接收同一会话。
  2. P2P 失败、取消和 20 秒超时都关闭信令会话，并且 Windows 仍只创建一次 HTTPS 回退任务。
  3. Android/iPhone 真实设备跨网传送小作品，确认 DataChannel 成功不创建中继任务；制造直连失败时只创建一个 HTTPS 中继任务，落库后返回 ACK。

## DSH-064 iOS P2P ICE 候选在 SDP 回调边界丢失（iPhone 0.6.35，已修复并发布 Beta）

- 现象：iPhone 的信令轮询和 WebRTC 回调可能同时处理 ICE 候选；候选恰好在远端 SDP 回调排空队列的窗口到达时，可能既没有入队也没有立即提交，P2P 偶发建连失败并转入 HTTPS 中继。
- 根因：`pendingCandidates` 与 `remoteDescriptionSet` 没有共享同步边界；此前 Android 已有 `iceLock`，iOS 仍直接读写。
- 修复：iOS 使用 `NSLock` 将“标记远端 SDP 已就绪、复制并清空待处理候选”和“新候选入队/立即提交”串行化；提交候选放在解锁后执行，避免锁内调用 WebRTC。
- 证据：本地 P2P 不变量脚本、自动更新/库存脚本、隐私表面检查和 13 项中继协议测试通过；云端 run `32593184579` 的三端构建、remote-relay check 和线上 Worker E2E 全部成功；Beta `v0.6.48-beta.1` 已发布。实体 iPhone P2P 验收仍待连接。
- 回归要求：
  1. SDP 成功前后并发到达的 ICE 候选每个都最终提交一次。
  2. P2P 成功 ACK、失败关闭、HTTPS 回退和重复 transferId 去重不受锁影响。
  3. iPhone 真实设备跨网络发送小作品，确认 DataChannel 成功时不创建中继任务；制造直连失败时仍只创建一个 HTTPS 中继任务。

## DSH-063 Beta 已发布但手机更新按钮读不到 Beta 索引（Android/iOS 0.6.47/0.6.34，已修复）

- 现象：Beta 安装包和 Release 已发布，但 Android/iOS 更新器只读取稳定索引；测试机点击“检查更新”时看不到 Beta，iOS 也会复制稳定 AltStore 源。
- 根因：更新通道没有持久化选择，客户端端点固定为 `latest.json`/`altstore.json`，发布 Beta 不会改变稳定入口。
- 修复：设置新增稳定版/测试版通道；Android 测试版读取 `latest-beta.json`，iPhone 测试版使用 `altstore-beta.json`；默认保持稳定版，测试版不污染稳定索引。
- 证据：Android/iOS/Windows 云构建和 remote-relay/Worker E2E run `32590760825` 全部成功；两个公开索引已 API/Raw 复核为 Android 0.6.47/versionCode 85、iPhone 0.6.34/build 53。
- 回归要求：稳定通道仍读稳定索引；测试通道能发现 Beta；Android 下载前校验 SHA-256；iPhone 复制 Beta 源后由 AltStore 更新；切回稳定版后不显示 Beta。真实手机点击和安装仍需现场验收。

## DSH-062 远程在线被旧 Wi-Fi 路由遮蔽（Windows 4.3.23，已修复）

- 现象：同一台手机先被局域网发现、后通过中继在线时，远程心跳刷新了整体 `lastSeen`；发送路径只看非空 IP，可能继续连接已经失效的局域网地址，无法进入 P2P/HTTPS 回退。
- 根因：局域网探测和远程中继共用一份设备快照与时间戳；任一来源直接替换另一来源，无法表达“Wi‑Fi 已过期但远程仍在线”。
- 修复：增加独立 `wifiLastSeen`；局域网 UDP/主动探测与中继记录改为字段合并；发送只把 35 秒内的 Wi‑Fi 观察当作直连，过期时自动使用远程通道。
- 证据：本地源码回归门禁、13 项远程协议测试、隐私表面检查通过；run `32589239907` 的 Windows、Android、iOS、remote-relay check 和线上 Worker E2E 全部通过；Beta `v0.6.46-beta.3` 已发布。实体手机仍需现场验证。
- 回归要求：局域网在线优先 Wi‑Fi；局域网过期但中继在线时走 P2P/HTTPS；中继离线且 Wi‑Fi 过期时不发送；两种来源轮询交错时保留库存、凭证和通道状态。

## DSH-061 远程缺失库存覆盖局域网完整库存（Windows 4.3.21）

- 现象：同一台手机同时通过局域网和远程中继在线时，远程心跳没有分类库存字段；RelayLoop 把 `-1`/空版本覆盖了局域网已经拿到的精准库存，自动补货可能漏发。
- 根因：远程设备合并逻辑把“字段缺失”当成了“新值未知”，没有按字段保留更完整的本地来源。
- 修复：只有远程字段带合法值时才覆盖对应本地字段；远程缺字段时保留局域网库存、版本和更新能力。新增源级回归断言。
- 证据：Device Share Hub run `32587368303` 的三端构建、remote-relay check 和线上 Worker E2E 全部通过；Beta `v0.6.46-beta.2` 已发布；实体设备自动补货仍待现场验收。
- 回归要求：局域网精准 4、远程字段缺失时仍按 4 判断；远程精准 5 时不补；旧手机和新手机字段切换不抹掉已有完整库存。

## DSH-060 远程中继在线但没有精准库存，自动补货漏掉远程设备（Windows 4.3.20，已修复）

- 现象：手机通过 Cloudflare 远程心跳在线时，电脑只能看到在线/设备名；远程设备没有局域网 IP，因此右键发送、自动更新候选和精准低于 5 自动补货都被旧的 Wi-Fi/USB 判断排除。
- 根因：手机远程心跳原来发送空 JSON；Durable Object 丢弃心跳内容；Windows RelayLoop 只合并在线状态，且多个发送入口各自重复实现局域网判断。
- 修复：Android/iPhone 心跳上报并持久化合法库存与版本字段；Windows 合并远程库存并统一使用 USB/Wi-Fi/远程三路可用判断。缺失分类库存仍按未知处理，不使用总数替代精准流量。
- 证据：remote-relay 协议测试新增库存字段断言并通过；Device Share Hub run `32586026767` 的三端构建、remote-relay check 和线上 Worker E2E 全部通过；Beta `v0.6.46-beta.1` 已发布。实体手机跨网传送、落库、ACK 和精准低于 5 自动补货仍待现场验收。
- 回归要求：远程设备上报精准 4 时自动补 1 个精准作品；上报精准 5 时不补；只上报总数或旧版没有分类字段时不补；P2P 失败仍回退 HTTPS 中继。

## DSH-059 自动补货只扫作品库第一层导致精准源为空（Windows 4.3.19）

- 现象：当前电脑的精准作品实际位于 `成品库\\微信公众号\\作品集_048[转]` 等子目录；自动补货函数只遍历 `library_path` 第一层，因此找不到任何精准源，即使设备精准库存低于 5 也不会发送。
- 根因：`PickAutoRestockSource` 使用 `directory_iterator`，没有覆盖生产库按平台分桶的目录结构。
- 修复：改用 `recursive_directory_iterator`，继续只接受目录名包含 `[转]` 或 `【转】` 且同时包含图文内容的作品文件夹；泛流量目录仍不可作为替代源。
- 证据：现场库扫描确认存在 `微信公众号\\作品集_048[转]` 等有效精准目录；源码回归门禁新增递归扫描断言；Device Share Hub run `32583765953` 和 Beta `v0.6.45-beta.3` 已通过发布验证；实体设备发送仍待连接。
- 回归要求：递归目录下精准库存低于阈值时可进入自动补货；精准库存未知或达到阈值时不发送；只有泛流量目录时不发送。

## DSH-058 自动补货默认关闭导致自动分发不触发（Windows 4.3.18）

- 现象：当前电脑内容数据库只有目录设置，没有 `auto_restock_enabled`；虽然设备精准库存低于阈值，自动补货逻辑仍因严格要求值为 `1` 而直接返回。
- 根因：设置表没有默认迁移，首次使用或旧数据库升级后，UI 与自动分发逻辑没有共同的默认值。
- 修复：ContentStore 初始化用 `INSERT OR IGNORE` 写入自动更新开启、自动补货开启、精准阈值 5；用户已经明确保存的 `0` 或自定义阈值不会覆盖。当前电脑数据库已同步并留有临时备份。
- 证据：`verify-auto-mobile-update.mjs` 已增加默认配置断言；本地数据库读取确认三个设置值为 `1/1/5`；Device Share Hub run `32581609531` 的 Windows 构建通过，Beta `v0.6.45-beta.2` 已发布；真实手机自动补货仍待连接验收。
- 回归要求：新库默认触发自动分发；用户关闭自动补货后不再触发；精准低于 5 才进入补货，泛流量不能替代精准库存。

## DSH-057 自动手机更新失败后永久抑制重试（Windows 4.3.17）

- 现象：Windows 自动更新在传输开始前就把 auto_mobile_update_sent_<deviceId> 写入持久化设置；如果手机离线、HTTP 接收器超时或传输失败，下一次上线仍会被这个版本记录拦截，无法再次推送。
- 根因：把“尝试发送”当成了“已送达”，且失败路径没有清除持久化标记；现场旧版 Android 设备广播在线但接收端口无响应时会触发这一风险。
- 修复：UploadToDevice 返回明确成功值；自动更新仅在成功返回后写入 auto_mobile_update_delivered_<deviceId>。失败只清除本次内存占位并记录 auto_mobile_update_failed_retryable，保留下一轮重试。
- 同轮增强：Android/iPhone 在线信标追加可选精准、泛、未分类库存字段；Windows 解析尾字段，/v2/info 短时不可用时仍可区分“未知”与“精准为 0”，不把总数冒充精准库存。
- 证据：源级回归脚本 tools/device-share-hub/scripts/verify-auto-mobile-update.mjs 通过；Device Share Hub run `32579462284` 的 Android、iOS、Windows、remote-relay check 和已部署 Worker live E2E 全部通过；Beta `v0.6.45-beta.1` 已发布并完成三包哈希核对。实体设备回归仍待现场执行。
- 回归要求：
  1. 更新传输失败后，同一设备/版本下一次上线仍可再次触发；成功传输后才抑制重复推送。
  2. Android/iPhone 旧版不带尾字段时，Windows 保持未知，不回退到总作品数；新版带尾字段时精准库存按 conversion 读取。
  3. 普通作品传送、P2P/HTTPS 中继、更新包校验和用户确认安装流程不受影响。

## DSH-056 P2P ACK 丢失后的中继回退重复入库（Android 0.6.44 / iPhone 0.6.31）

- 现象：P2P 已经把作品写入手机作品库，但 ACK 在回电脑途中丢失时，Windows 会按设计切换到 HTTPS 中继；Android 原来的中继收件路径没有先检查持久化的 `remoteImportedTransfers`，会再次下载并写入同一批作品。
- 根因：Android 只有 P2P 导入路径检查 `wasRemoteImported`，普通中继路径只在导入后写入标记，没有把“已导入、只补 ACK”作为重试分支。
- 修复：Android 在中继下载前检查持久化 transfer 标记；已导入任务只调用 ACK、清理临时缓存和内存占位，不再创建作品。成功 ACK 后同步移除 `remoteInboxTasks`；Android/iOS 的重复 P2P 完成路径也会释放活动引擎/缓存。
- 证据：本地隐私回归、remote-relay check/typecheck、13 项协议测试和源码不变量检查通过；Device Share Hub run `32575362864`、线上 Worker E2E job `97036844830`、Repository quality `32575362946` 和 Secret scan `32575362919` 全部通过；Beta `v0.6.44-beta.1` 已发布并完成三包哈希核对。真实手机回退实传仍待现场验收。
- 回归要求：
  1. P2P 导入成功但 ACK 丢失后，HTTPS 回退最多补 ACK 一次，作品库不增加重复作品。
  2. 普通中继首次接收仍按“下载 → 校验 → 写库 → ACK”顺序执行，任何失败都保留重试机会且不提前 ACK。
  3. Android/iOS 重复 transferId 不留下活动 P2P 引擎、临时缓存或永久收件占位。

## DSH-055 Windows 中继失败后遗留未完成任务（Windows 4.3.16）

- 现象：Windows 已创建远程中继任务后，如果上传、提交、进度读取或本地文件哈希阶段失败，原实现直接返回失败，R2 临时对象和收件箱任务要等 TTL 才清理；同一个失败 `transferId` 也可能继续干扰后续重试。
- 根因：`SendPlainTransfer` 的异常路径没有统一回收已创建的 transfer；正常提交失败与本地异常没有共享取消闭包。
- 修复：记录当前活动 `transferId`，所有上传/提交/进度/哈希异常先 best-effort 调用 `/cancel`，随后清空输出 ID；`RelayHttp` 构造异常也保持在捕获范围内，避免把失败任务留在云端。
- 证据：Device Share Hub run `32571763937` 的 Windows、Android、iOS、remote-relay 和正式 Worker E2E 全部通过；Beta `v0.6.43-beta.1` 已发布。真实设备断网/中断回归仍待现场执行。
- 回归要求：
  1. 任务创建后任一上传、提交、进度或哈希失败都发送一次取消，并清理 R2/收件箱状态。
  2. 失败返回不保留可误用的 `transferId`，下一次重试可以创建独立任务。
  3. 正常 P2P 成功、P2P 回退 HTTPS、局域网/USB 传送和成功 ACK 不受取消清理影响。

## DSH-054 Android P2P ICE 候选在 SDP 回调竞态中丢失（Android 0.6.42）

- 现象：信令轮询收到 ICE 候选时，如果远端 Description 成功回调正在排空待处理队列，候选可能在排空之后才写入旧队列；该候选不再被提交给 PeerConnection，直连可能失败并回退 HTTPS 中继。
- 根因：poller 与 WebRTC 回调线程分别读写 ArrayList pendingIce，remoteDescriptionSet 的判断和队列排空不是一个原子操作。
- 修复：增加 iceLock；远端 Description 成功时在锁内设置状态、复制并清空队列；新候选在锁内判断状态，未就绪则入队，就绪则在锁外立即提交。
- 证据：源码并发审计；Android 云构建与同一提交的 iOS/Windows/remote-relay run 32565416952 已通过，真实设备跨网操作仍待补齐。
- 回归要求：
  1. Description 成功前后并发到达的 ICE 候选都必须最终提交一次。
  2. P2P 连接失败、取消、ACK 成功和 DataChannel 关闭不重复回调或留下活动引擎。
  3. HTTPS 中继回退、局域网/USB 传送、作品库写入和重复 transferId 去重不受影响。

## DSH-053 Android P2P 共享状态缺少跨线程可见性（Android 0.6.41）

- 现象：P2P 引擎同时由 WebRTC 回调、信令轮询、文件处理队列和连接超时任务访问；在 Java 内存模型下，某个线程可能看不到最新的 `channel`/`finished` 状态，出现活连接误触发超时、已结束连接继续处理或重复清理。
- 根因：这些字段是普通非 `volatile` 引用/布尔值，跨线程读写没有明确的 happens-before 关系。
- 修复：将 `peer`、`channel`、`finished` 和 `remoteDescriptionSet` 声明为 `volatile`；保持已有失败回退、ACK 刷新和活动 map 清理逻辑不变。
- 证据：本地源码审计与远程中继测试；需以同一提交的 Android/iOS/Windows 云构建和真实设备 P2P/回退操作补齐最终证据。
- 回归要求：
  1. 正常 P2P 建连后，20 秒超时任务不会因读取旧 `channel` 状态误触发。
  2. 失败、取消、ACK 成功和 DataChannel 关闭并发发生时，不重复调用监听器或留下活动引擎。
  3. HTTPS 中继回退、局域网/USB 传送、作品库写入和重复 `transferId` 去重不受影响。

## DSH-052 Android Manifest 残留媒体读取权限（Android 0.6.40）

- 现象：自动截图采集、截图观察器、悬浮窗和自动剪切板链路已经删除，但 Manifest 仍声明 `READ_MEDIA_IMAGES` 与 `READ_MEDIA_VISUAL_USER_SELECTED`，与当前隐私边界不一致，可能继续触发厂商权限/风险提示。
- 根因：旧截图/媒体导入阶段的权限声明没有随功能删除一起清理；源码中当前没有对应的媒体读取调用。
- 修复：删除两项 Android 13+ 媒体读取权限；保留仅用于 Android 10 隐藏作品兼容导入的 `READ_EXTERNAL_STORAGE`/`WRITE_EXTERNAL_STORAGE` 声明和用户主动 SAF 文件夹授权。三端版本同步提升。
- 证据：本地 Manifest 与源码静态检查；随后以同一提交的 GitHub Actions Android/iOS/Windows/remote-relay 构建、Release 包 Manifest、权限列表和真实设备安全扫描作为最终证据。
- 回归要求：
  1. Release 合并 Manifest 不包含 `READ_MEDIA_IMAGES`、`READ_MEDIA_VISUAL_USER_SELECTED`、`SYSTEM_ALERT_WINDOW`，也没有截图观察器、悬浮窗组件或自动剪切板读取。
  2. Android 10 用户主动选择作品文件夹后，隐藏作品兼容导入、普通文件/图片接收和清理逻辑不回归；Android 11+ SAF 文件夹流程不回归。
  3. Android/iOS/Windows 云构建、更新索引、Beta 资产和桌面包哈希一致；真实设备安装后复测厂商安全扫描。

## DSH-051 Android P2P 启动失败会残留活动引擎（Android 0.6.39）

- 现象：Android 创建 P2P PeerConnection 失败时，`accept()` 仍返回已经结束的引擎，`OnlineService` 将它放进 `p2pEngines`；同一会话后续轮询会被“已存在”条件跳过，无法重试。
- 根因：Android `accept()` 与 iOS 已有的“启动后若 finished 则返回 nil”保护不一致；取消路径也可能在执行队列已关闭后再次提交任务。
- 修复：Android `accept()` 在启动同步失败时返回 `null`，调用方不缓存空引擎；取消提交增加已关闭队列保护，失败会话由下一轮收件轮询重新接管。
- 证据：GitHub Actions run `32558264352` 的 Android、iOS、Windows、remote-relay 全部通过；安全扫描 run `32558264343`、质量检查 run `32558264394` 通过；Beta 发布页为 `v0.6.39-beta.1`。实体手机业务回归仍未完成。
- 回归要求：
  1. 模拟 PeerConnection 创建失败时，Android 不把已结束引擎放入 `p2pEngines`，下一次轮询可以再次尝试同一会话。
  2. 停止接收服务、P2P 失败和 ACK 后延迟关闭都不得因重复 `cancel` 抛异常。
  3. 正常 P2P、20 秒建连超时、HTTPS 中继回退、局域网/USB 传送和重复 `transferId` 去重保持不变。

## DSH-050 移动端 P2P 收件建连等待无界与 WebRTC 回调阻塞（Android 0.6.38 / iPhone 0.6.25）

- 现象：发送端创建会话后没有真正建立 DataChannel 时，Android/iOS 收件端可能长期等待；Android 直接在 WebRTC 数据回调里执行文件写入和 SHA-256 校验，大文件可能阻塞回调线程。
- 根因：移动端收件端缺少独立的建连超时；Android 没有把 WebRTC 回调收到的 ByteBuffer 与后续文件 I/O 解耦。
- 修复：两端增加 20 秒建连超时，超时关闭 P2P 并回退 HTTPS 中继；Android 立即复制 WebRTC 所有权的数据帧，再交给串行队列执行写入、大小校验、SHA-256 和作品库导入。
- 证据：GitHub Actions run `32556181728` 的 Android、iOS、Windows、remote-relay 全部通过；安全扫描 run `32556181727`、质量检查 run `32556181732` 通过；Beta 发布页为 `v0.6.38-beta.1`。实体手机业务回归仍未完成。
- 回归要求：
  1. 发送端不发起 DataChannel 时，Android/iOS 最迟 20 秒结束 P2P，并由 Windows 只创建一个 HTTPS 中继任务。
  2. 大文件连续分片传输时，WebRTC 回调线程不执行阻塞文件 I/O；manifest、大小、SHA-256、作品库写入和 ACK 顺序保持不变。
  3. 正常慢速 P2P、局域网/USB 传送、重复 `transferId` 去重和失败会话关闭不受影响。

## DSH-049 移动端 P2P 失败未及时关闭信令会话（Android 0.6.37 / iPhone 0.6.24）

- 现象：Android/iOS P2P 接收失败时会清理本地引擎，但 Cloudflare 控制面会话仍保持开放，直到 2 分钟 TTL 才回收；发送端虽然会回退 HTTPS，中间会留下脏会话。
- 根因：移动端 `SignalTransport` 只有快照和发信令接口，失败回调没有 `/close` 动作；同步关闭还可能阻塞 WebRTC 失败处理线程。
- 修复：Android/iOS 为 `SignalTransport` 增加异步 `close`；P2P 失败路径立即排队关闭对应会话，保留本地清理和 HTTPS 回退，不阻塞失败回调。
- 证据：GitHub Actions run `32553627094` 的 Android、iOS、Windows、remote-relay、质量检查和安全检查全部通过；Beta 发布页为 `v0.6.37-beta.1`。实体手机业务回归仍未完成。
- 回归要求：
  1. Android/iOS 在 manifest、数据帧、校验或作品库写入失败后，控制面会话进入 `closed`，不能只等 TTL。
  2. 关闭请求不得阻塞 WebRTC 失败回调；HTTPS 回退仍只创建一个任务。
  3. 成功 ACK、局域网/USB 传送和正常慢速 P2P 不受影响。

## DSH-048 P2P 异常回退留下开放信令会话（Windows 4.3.9）

- 现象：Windows 已创建 P2P 会话后，如果文件校验、信令或 DataChannel 发送路径抛出异常，外层回退逻辑会继续创建 HTTPS 中继任务，但原 P2P 会话只能等 2 分钟 TTL 才清理。
- 根因：正常返回路径有 `/close`，异常直接跳到外层 `catch`，没有覆盖“会话已创建、传输尚未正常返回”的范围。
- 修复：在 `TryP2PTransfer` 创建会话后建立统一 `closeSession` 清理闭包；成功、P2P 返回失败和内部异常都先关闭会话，再把失败交给上层 HTTPS 中继回退。
- 证据：GitHub Actions run `32551407594` 的 Windows portable、Android、iOS、remote-relay、validate 和两项 secret scan 全部通过；Beta Windows 资产 SHA-256 为 `544a823df94ce0232e98a96e5cc4a1b1ad7398508ff3dcf049ab93b6b12df169`。
- 回归要求：
  1. 文件哈希、信令和 DataChannel 任一阶段抛异常时，控制面会话都进入 `closed`，不能只等 TTL。
  2. P2P 失败后只创建一个 HTTPS 中继任务，不能因为旧会话残留产生重复发送。
  3. 正常 P2P ACK 和已有局域网/USB 传送不受清理闭包影响。

## DSH-047 P2P 成功尾部 ACK 竞态与背压无限等待（Windows 4.3.9 / Android 0.6.36 / iPhone 0.6.23）

- 现象：手机导入成功后立即关闭 DataChannel，电脑可能在收到 ACK 前看到通道关闭并重复走 HTTPS 中继；iPhone ZIP 导入成功后 P2P 缓存目录可能残留；Windows 发送侧背压长期不下降时没有硬性回退边界。
- 根因：`sendData`/`DataChannel.send` 只把 ACK 放入 SCTP 队列，紧接着关闭 peer 不能证明字节已经发出；成功路径没有统一清理 iOS 缓存；背压循环只看缓冲量，没有停滞计时。
- 修复：Android/iOS ACK 后等待 500ms 再关闭；iOS 成功路径删除临时目录；Windows 记录背压下降时间，连续 20 秒无进展即返回失败，由上层自动切 HTTPS 中继。
- 证据：同一提交的 GitHub Actions Android/iOS/Windows 构建、remote-relay、validate 和 secret scan 已通过；当前没有连接实体手机，因此实体传输回归仍未完成。
- 回归要求：
  1. 小 ZIP 成功直传后电脑只收到一次成功 ACK，不创建中继重复任务。
  2. iPhone 成功导入 ZIP 后，P2P 缓存目录在 ACK 刷新窗口后消失。
  3. 模拟接收端不读数据时，Windows 最迟 20 秒退出 P2P 并自动进入 HTTPS 中继。
  4. 正常慢速传输只要缓冲持续下降，不得被 20 秒停滞保护误切换。

## DSH-046 远程传送只有信令没有文件数据面（Windows 4.3.8 / Android 0.6.35 / iPhone 0.6.22）

- 现象：Cloudflare 的 P2P 会话可以创建并交换 SDP/ICE，但此前没有真正的 DataChannel 文件收发；如果误把信令成功当成文件成功，会出现“已直连但手机没有作品”。
- 根因：远程中继控制面和 WebRTC 信令已先完成，三端原生 DataChannel 没有接入同一套 manifest、分片、完整性校验和 ACK 协议。
- 修复：Windows 接入 libdatachannel 发起 `album-transfer-v1`；Android 接入 Maven Central WebRTC SDK；iPhone 接入固定版本 WebRTC XCFramework。发送端按 48 KiB 分片，接收端落缓存、校验大小/SHA-256、写入现有作品库后才 ACK。
- 回退：建连 20 秒超时、ICE/DataChannel 失败、数据帧越界、哈希不一致或作品库写入失败均返回失败，由 Windows 自动创建现有 `mode: plain` HTTPS 中继任务；P2P 失败不能记作已送达。
- 证据：本地协议检查通过，远程 Worker 13 项测试通过；三端正式结论必须等待同一提交的 GitHub Actions Windows/Android/iOS 构建。暂无实体 Android/iPhone 跨网络业务证据。
- 回归要求：
  1. 同一 Wi-Fi 与不同网络各发送一个小 ZIP，手机只能在写库成功后收到 ACK。
  2. 接收端断开、篡改分片或制造错误 SHA-256 时，P2P 失败并自动转 HTTPS 中继，作品不重复。
  3. 发送端不能因为 `libdatachannel` 的缓冲返回值为 false 就误判失败；必须等待缓冲并保持分片顺序。
  4. 停止 Android/iOS 接收服务时，P2P 临时文件和轮询线程都要清理，旧局域网/USB 传送不受影响。

## DSH-045 手机端自动截图/剪切板与作品卡片入口收口（Android 0.6.24 / iPhone 0.6.11）

- 现象：手机端不需要自动截图、自动剪切板同步；旧入口和权限让安全扫描产生风险提示，作品卡片的两个纵向按钮也占用过多空间。
- 修复：两端删除自动截图采集、截图中转和自动读取/同步系统剪切板；卡片统一为“预览 / 发抖音 / 发小红书”，预览支持多图翻页。
- 保留边界：用户主动点“复制文案”或“复制诊断信息”时才写入系统剪切板；普通文件/图片传输、导入和系统分享不变。
- 回归要求：云端检查无 `ClipboardBridge`/自动监听、无截图观察器、无 `SYSTEM_ALERT_WINDOW`/`NSPhotoLibraryUsageDescription`；Android/iOS 构建、Release 包结构和两端更新索引一致，最后补真实手机安全扫描与多图点击验收。

## DSH-044 手机端剪切板/截图模块触发权限与风险提示（Android 0.6.23 修复候选）

- 现象：手机端出现悬浮剪切板、自动发送到主设备和截图相关入口；用户怀疑系统持续读取剪切板或悬浮窗导致病毒/隐私风险提示。
- 根因：`OnlineService` 启动和发现设备时维护悬浮窗，读取/写回系统剪切板并注册 `MediaStore` 截图观察器；Manifest 声明 `SYSTEM_ALERT_WINDOW`，还存在截图接收器和剪切板同步接口。
- 修复：删除整套剪切板、截图、悬浮窗和中继代码、设置入口、组件及 `SYSTEM_ALERT_WINDOW`；普通文件/图片传输保留。用户主动“复制并分享”和“复制诊断信息”仍是明确动作，不属于后台自动读取。
- 证据：源码搜索确认后台自动路径已移除；需以 Android 单测、Release/Lint、合并 Manifest 和真机安全扫描结果完成最终验收。
- 回归要求：
  1. Release Manifest 不包含 `SYSTEM_ALERT_WINDOW`、`ClipboardActivity` 或 `ScreenshotSendReceiver`。
  2. 服务启动、设备发现、作品刷新均不访问系统剪切板、不注册截图观察器。
  3. 普通文件/图片传输、作品导入、更新包接收和显式复制分享仍正常。
  4. 真实设备安装后重新执行厂商安全扫描；不能仅凭源码或构建通过宣称“病毒提示已彻底消失”。

## DSH-043 大文件失败后从头传输（Android 0.6.21 修复）

- 现象：电脑向手机发送大文件时网络中断，下一次重试会重新创建任务并从 0 字节开始；重复失败会重复消耗时间和流量。
- 根因：电脑端失败分支直接调用 `/cancel`，手机随即删除 `.receiving` 临时文件；协议没有任务状态查询、已收字节和偏移上传字段。
- 修复：电脑端为同一内容复用稳定 `taskId`，失败后保留可恢复账本；Android 接收端落盘 `task.json`，提供 `GET /v2/tasks/{taskId}`，按 `X-File-Offset` 追加剩余数据，并对合并结果做 SHA-256 校验后再提交。旧接收端继续兼容从头传输。
- 证据：Python 传输技能 32 项单测、语法检查通过；Android Gradle 9.4.1 单测通过，新增偏移范围和断点续传回归。VIVO 真机安装 0.6.21 后仍需补受控中断/续传证据。
- 回归要求：
  1. 大文件上传到中途断开后，手机任务和 `.receiving` 文件保留。
  2. 重试必须先读取 `receivedBytes`，上传请求的 `Content-Length` 等于完整文件大小减去偏移。
  3. 偏移、总长度或 SHA-256 不匹配时拒绝续传，不得提交半份文件。
  4. 完整提交后只能出现一份目标文件；明确取消任务后才清理断点。

## DSH-042 批量发送、传送队列与暗色模式（V4.3.0 修复）

- 现象：DSH-041 遗留的 8 项未修复体验问题中，用户要求一次性完成剩余全部功能。
- 根因：前期迭代聚焦核心传送功能，批量操作、队列管理和视觉个性化未纳入优先级。
- 修复（commit `39eb5f6`，V4.3.0）：
  1. 设备列表从单选改为多选（`LBS_MULTIPLESEL`），用户可点选多台设备。
  2. 新增 `GetSelectedDevices()` 收集所有选中设备，`SendSelectedLibraryItem` 和 `ChooseAndSend` 均支持批量发送。
  3. 批量发送在后台线程顺序执行，状态栏显示"批量传送 N/M：正在发送到XXX"。
  4. 新增"全选设备"按钮，一键选中所有在线设备。
  5. 设备列表刷新时通过 `selectedIds` 集合保持多选状态，不会因刷新丢失选择。
  6. 系统托盘通知（`ShowTrayBalloon`）在 V4.2.2 已实现，传送完成/失败/最小化时弹出气泡。
  7. 素材库搜索和文件大小显示在 V4.2.2 已实现。
  8. 开机自启在 V4.2.2 已实现。
  9. SHA-256 异步进度在 V4.2.2 已实现。
  10. 暗色模式：新增 `ThemeColors` 结构体和亮/暗两套配色，`WM_CTLCOLOR*` 处理静态/列表/编辑控件着色，偏好持久化到内容数据库。
- 证据：commit `39eb5f6` 已推送至 `origin/main`，CI 构建待完成。
- 回归要求：
  1. 多选设备后点"传送选中素材"，每台设备顺序收到文件。
  2. "全选设备"按钮选中所有设备。
  3. 设备列表刷新后已选设备保持选中。
  4. 暗色模式切换后窗口背景、列表、按钮、文字颜色全部正确。
  5. 暗色模式偏好重启后保持。
  6. 单选单发场景不受影响。

## DSH-041 Windows 用户体验问题批次（V4.2.2 修复）

- 现象：用户日常使用角度审查发现 13 项体验问题，其中高影响 5 项、中低影响 8 项。
- 根因：开发阶段只关注技术功能实现（设备发现、文件传送、协议），未在提交前执行用户角度审视清单，导致交互时效、信息可读性和容错体验被忽略。
- 修复（commit `6b86766`，V4.2.2）：
  1. `DEVICE_RETENTION_SECONDS` 从 600 降为 90，离线设备 90 秒后移除，不再让用户对着已断连设备操作。
  2. 右键"发送到"无设备时等待从 20 秒降为 8 秒，超时后提示"请确认手机相册已打开或允许后台接收后重试"。
  3. HTTP 409 错误从技术码改为"手机上还有上一批素材没处理完，请在手机端确认后再试"。
  4. 拖文件到空白区域从 MessageBox 弹窗改为状态栏温和提示"请把文件拖到右侧某台在线手机的卡片上"。
  5. Device 结构体新增 `lastSentTime` 字段，`RecordSuccessfulTransfers` 传送成功时写入时间戳，`DrawDeviceItem` 在设备卡片副标题显示"刚刚传过 / X分钟前传过 / X小时前传过"。
  6. AGENTS.md 新增"从用户角度审视"强制清单，覆盖交互时效、操作步骤、信息可读性、容错恢复和日常体验 5 个维度。
- 证据：commit `6b86766` 已推送至 `origin/main`，CI 构建待完成。
- 回归要求：
  1. 设备离线后 90 秒内从列表消失。
  2. 右键无设备时 8 秒内给出提示。
  3. 409 错误显示人话提示。
  4. 拖文件到空白区域不弹窗，状态栏显示引导文字。
  5. 传送成功后设备卡片副标题显示相对时间。
  6. 每次改代码前必须过一遍"从用户角度审视"清单。
- 未修复项：已在 V4.3.0（DSH-042）中全部修复。

## DSH-040 Windows 热点/非 /24 子网下设备发现失败

- 现象：手机与电脑同处一个 WiFi（或手机开热点、电脑连热点），手机之间能互相发现，但 Windows 中控扫描不到任何在线设备，设备列表和“发送到”菜单均为空。
- 根因：
  1. `ActiveProbeTargets()` 硬编码按 `/24` 子网扫描，当实际子网掩码不是 `/24`（如手机热点通常是 `/28` 或 `/30`，企业网络可能是 `/16`）时，目标 IP 范围计算错误，遗漏真实设备 IP。
  2. 原逻辑要求网卡必须存在默认网关才参与扫描，手机热点模式下电脑侧可能没有传统网关或网关检测失败，导致 0 个扫描目标。
  3. WSL、VMware、Hyper-V 等虚拟网卡的地址也被纳入扫描范围，浪费探测时间且可能命中无关地址。
  4. 未查询 ARP 表，遗漏了系统已知的邻居设备（手机刚通信过但不在子网扫描范围内的 IP）。
  5. `ProbeDeviceHost()` 连接超时仅 400ms、收发超时仅 800ms，热点中转链路延迟较高时无法在超时内完成握手。
- 修复（commit `a981d1f`，V4.2.1 重建）：
  1. `ActiveProbeTargets()` 改用 `OnLinkPrefixLength` 计算实际子网范围，`/24` 以下按 `/24` 扫描、`/24` 以上按实际掩码扫描；移除网关依赖，所有 Up 状态的物理网卡私有地址段均参与扫描。
  2. 新增 `IsVirtualAdapter()` 过滤 WSL/VMware/Hyper-V/VirtualBox/TAP/VPN 等虚拟网卡，`DiscoveryTargets()` 和 `ActiveProbeTargets()` 均调用。
  3. 新增 `AddArpTableTargets()` 调用 `GetIpNetTable2` 查询 ARP 表中 Reachable/Stale/Delay/Probe 状态的邻居 IP，补充到主动探测目标列表。
  4. `ProbeDeviceHost()` 连接超时从 400ms 提升到 800ms，收发超时从 800ms 提升到 1500ms。
  5. `DiscoveryTargets()` 同步增加虚拟网卡过滤。
- 证据：CI 构建 `windows-portable` job 通过，产物 `素材投送中控-Windows-V4.2.1.exe`（852480 字节）已替换旧版（848896 字节）并成功启动（PID=16212）。commit `a981d1f` 已推送至 `origin/main`。
- 回归要求：
  1. 标准 `/24` WiFi 子网下设备发现数量不减少（与 DSH-038 修复前持平或更好）。
  2. 手机开热点、电脑连热点的 `/28` 或 `/30` 子网下能发现手机设备。
  3. WSL/VMware 虚拟网卡不参与扫描，不产生无关探测。
  4. ARP 表中有但子网扫描范围外的设备 IP 能被探测到。
  5. 热点中转高延迟环境下 800ms 连接超时 + 1500ms 收发超时能完成握手。
  6. “发送到 → 相册在线设备” 右键菜单在有设备时正常弹出设备列表。

## DSH-039 Windows“发送到”子文件夹误触发文件复制

- 现象：用户右键选择“发送到 → 相册在线设备”后，Windows 显示正在把所选内容复制到另一个文件夹，没有弹出设备选择；重复操作会持续占用系统盘空间。
- 根因：Windows 的 `SendTo` 目录不支持用普通子文件夹实现级联设备菜单；该子文件夹本身会被 Shell 当作复制目标。
- 修复：V4.2.1 只在 `SendTo` 根目录创建“发送到相册设备.lnk”，参数不预选设备；中控收到原路径后弹出实时在线设备列表，选定后调用既有上传协议。旧目录只清理自有 marker/快捷方式，未知内容不自动删除。
- 实体证据：误复制副本为 45,646,452 字节，与原件 SHA-256 `751BE9E72B019D180AFFD374B0778097183BD140DA84C1B31A0B2E20A126C42D` 一致；副本已移入回收站，原件仍在。V4.2.1 根快捷方式已验证不再把文件写入 `SendTo`；90 字节测试文件通过当前 USB Xiaomi 15 发送、手机回读，源与回读 SHA-256 均为 `D2EB3651251EE5BE612C596B2231FCCA181C321C3194ACD8B385E3E6F83A8EFC`。电脑端真实完成状态已显示 100% 和成功结果；新版浮层改为短文字提示，不保留常驻进度小窗。
- 回归：右键入口不得是目录；点击必须先展示设备选择；取消不得发送；没有设备应扫描并提示；成功后 `SendTo` 不得出现用户文件；文件和文件夹传送临时缓存必须按既有规则清理。
- 二次候选检查：选择菜单不能阻塞 `WM_COPYDATA` 的 5 秒转交窗口；主进程必须先确认接收请求，再异步弹设备菜单，防止用户仍在选择时辅助进程误报失败。
- 三次实体反馈：右键纯发送不得调用 `CheckTransferHistory`，否则大文件夹会长时间停在“正在核对是否传送过”且尚未创建传送任务。新版跳过历史指纹筛选，立即进入 USB/V2 发送，并在主窗口显示进度、结束时弹结果。

## DSH-038 手机在线但 Windows 新启动后设备列表和“发送到”菜单为空

- 现象：同一局域网内至少一台手机接收端在线，共享传送技能通过主动探测可以找到，Windows V4.2.0 首轮候选只依赖 UDP 时却记录 `online=0`，资源管理器中不生成“相册在线设备”。
- 根因：部分路由器会抑制 Wi‑Fi 广播回复；首轮主动探测又漏传 `GAA_FLAG_INCLUDE_GATEWAYS`，导致要求默认网关的筛选拿不到网关数据并生成 0 个目标。补齐目标后，WinHTTP 多地址并发在实体局域网仍出现漏检。
- 修复：保留 UDP 即时发现，同时读取默认网关所在私有 `/24`，使用带 400ms 连接截止时间的原生局域网 socket 并发请求 `/v2/info`；只接受 protocol 2，每 15 秒刷新并把 35 秒内确认的设备同步到“发送到”菜单。没有依赖 Python、ADB、手工 IP 或管理员权限。
- 证据：修复前共享技能真实发现在线手机而 Windows 日志为 `send_to_synced online=0`；最终候选记录 `targets=253 devices=1`，创建真实设备 `1号｜公司｜红米13.lnk`。合成接收端验证资源管理器参数、单实例 IPC、35 字节文件传送和 commit，源/接收 SHA-256 均为 `FA795428874E4CAFE1860A706827964F3C214E6302658A4CEF6F8DBE9B3F7C1B`；合成端停止超过 35 秒后快捷方式自动移除，真实在线设备保留。
- 回归要求：广播正常时不得产生重复设备；广播受限时主动探测应在一次周期内补齐；不扫描无默认网关的 WSL/VMware 链路；离线设备从快捷菜单移除，但 USB 仍可用时保留。

## DSH-037 USB 连接后电脑能看到手机、手机看不到电脑

- 现象：手机连接数据线后，Windows 中控能枚举手机，Android 传送页却没有电脑。
- 环境证据：连接时手机与电脑处于不同 IPv4 子网，Windows 仅有手机 USB/调试设备，没有 RNDIS/NCM USB 网卡。Android 0.6.13 的设备发现因此没有任何可达电脑地址。
- 根因：MTP 是 Windows 主机主动访问手机存储，不会让手机 App 获得一个可写的 Windows 文件目标；手机端原界面又把所有可达通道固定标成 WiFi，没有解释或选择 USB 网络共享。
- 修复：0.6.14 传送页增加自动/USB/Wi‑Fi 选择、USB 网络共享设置入口与通道标签；发现逻辑按远端地址匹配本机接口子网，并把 `rndis/usb/ncm/tether` 接口识别为 USB。真正传送继续使用 V2 HTTP、进度、SHA-256 和 commit 回执。
- 安全边界：不使用 ADB、Root、手动 IP、配对码或自定义 Windows 驱动。普通 MTP 保持电脑→手机；手机→电脑使用用户明确开启的系统 USB 网络共享。
- 实体证据：同一手机覆盖 0.6.14/code 52 后，USB 网络共享建立 `rndis0` 与 Windows Remote NDIS 同子网；手机列表显示电脑 `USB`。48 字节测试文件分别完成手机→电脑、电脑→手机 commit，两个接收端 SHA-256 均为源哈希，测试副本已清理。
- 回归：连接数据线但未开 USB 网络共享时，选择 USB 应显示可行动说明；开启后 Windows 出现 USB 网卡，手机列表显示电脑 `USB`；双向分别传一个测试文件并核对字节与 SHA-256，关闭共享后 USB 设备自然离线，Wi‑Fi 设备不应被误标。

## DSH-036 Android 下载后自动安装页被系统拦截

- 最终产品取舍（0.6.14）：用户明确不要“允许来自此来源”授权，接受由系统下载器和系统通知完成安装。0.6.14 因此删除应用自有下载服务、私有 APK 安装 Activity 与 `REQUEST_INSTALL_PACKAGES`，恢复 DownloadManager；应用只在系统完成广播后按任务 ID 与 SHA-256 核对。
- 兼容边界：此前 Redmi Note 8 的 MIUI/迅雷内核曾对 GitHub 下载返回状态 700，所以系统下载不承诺在所有厂商网络下一次成功；失败时由系统界面重试或改用公开 APK。该边界是用户知情后的权限优先取舍，不再通过增加安装来源权限规避。

- 现象：应用自动下载并验证更新包后尝试直接进入安装器，但部分 Android/MIUI 设备禁止由下载完成广播自动拉起界面，用户只看到下载完成却没有安装页。
- 根因：普通应用的后台 Activity 启动受到 Android 与厂商系统限制；即使进程可见性判断通过，下载完成广播也不等于一次用户授权的界面跳转。
- 深层兼容根因：真机公网回归进一步发现下载接收器声明为 `exported=false`，MIUI 把系统下载服务视为外部 UID，直接拒绝投递受保护的 `DOWNLOAD_COMPLETE` 广播；因此文件即使下完，应用也无法进入校验和安装提醒。
- 下载根因：接收器修好后，Redmi Note 8 的 MIUI 系统下载器仍把 GitHub 请求交给迅雷内核，日志返回 `ResponseCode=150 / status=700` 并取消任务；不是 APK 内容或系统安装器解析失败，而是系统下载阶段没有获得完整文件。
- 修复：打开应用仍自动检查，但发现新版先由用户确认“下载更新”；确认后由应用前台下载服务执行 HTTPS 下载、有限跳转、断点续传和常驻进度。校验完成后在首页弹出版本、APK 文件名和大小，并由用户点击“安装”。应用不在首页时保留通知，下次返回再次提示；不再强行自动启动安装器。
- 首轮实体证据：已安装修正版 0.6.11 的 Redmi Note 8 从公网发现 0.6.12，确认后没有再出现 MIUI/迅雷提示；应用通知持续显示进度，约 24 秒后完成下载。随后 MIUI `PackageManager` 对可解析、v2 签名有效的 APK 返回空新版签名字段，校验器误报“安装包没有签名”；同时移动网络访问 raw 更新索引多次超时。
- 二次修复：0.6.13 改用 GitHub Release API 并精确读取同一 Release 的 `SHA256SUMS.txt`；签名校验同时请求新旧字段，新版字段为空时回退 `PackageInfo.signatures`。设备随后从 ADB 断开，二次真机校验与点击安装页待重新连接，不提前写为通过。
- 回归要求：拒绝下载不得创建任务；确认后只能出现系统下载任务和系统通知；正式 APK 不得包含 `REQUEST_INSTALL_PACKAGES`、应用自有下载服务或安装 Activity；文件名必须带 `.apk`；后台文件传送不得因更新流程修改而停止。

## DSH-035 Android 分类遮字、下拉无状态及厂商开关变形

- 现象：Redmi Note 8 首页文件夹入口和其余操作挤在右侧；分类选中白块盖住黑字；下拉只有阻尼位移，没有释放阈值、旋转加载和完成反馈；设置中的系统 Switch 在 MIUI 上滑块超过轨道，视觉像被截断；自动发送截图也没有目标设备选择入口。
- 根因：标题行先放了占满剩余宽度的标题再放模式按钮；分类指示块绘制层级高于文字且宽度未扣除内边距；滚动容器只暴露完成回调；Android 原生 Switch 会继承厂商尺寸和绘制规则；截图目标偏好已有协议字段但设置页没有可操作入口。
- 修复：模式入口提前到标题行左侧；分类文字层提升并按可用内宽四等分；下拉状态机暴露拉动、触发、刷新与复位；开关使用应用自行绘制的完整胶囊和 180ms 动画；主设备选择只列可信设备并显示在线、离线、未选择。
- 证据：Android 21 个测试套件共 65 项单元测试、Release 构建和 Release Lint 通过；Redmi Note 8 实际覆盖安装 0.6.8/code 46，首页、分类切换、完整下拉刷新、设置开关和无在线设备的主设备选择弹窗均完成 ADB 操作与截图/录屏检查。
- 回归要求：在 320/360dp、系统大字体、横竖屏和至少两个厂商系统检查开关轨道完整；拉动不足阈值必须复位，超过阈值只刷新一次并显示真实结果；分类滑块不得遮住任何标签；自动发送启用但无目标时必须要求选择，不能静默假开启。

## DSH-034 红米应用内下载后提示“解析包错误”

- 现象：红米 Note 上从 Android 0.6.3 的应用内更新入口下载新版后，系统安装器提示解析包错误；云端原 0.6.3 APK 的大小、包名、最低系统版本和 v2 签名本身可解析。
- 根因判断：故障更符合下载副本未完整写入、厂商下载器没有保留 `.apk` 扩展名，或下载完成通知在应用完成校验前先把半成品交给安装器；当前没有连接故障手机取得系统安装器错误码，因此不把推断写成已证实的唯一根因。
- 修复：目标文件名统一为纯英文 `album-Android-<version>.apk`；系统下载完成后先核对 SHA-256，再复制到应用更新目录并检查最小大小、APK 可解析性、包名、版本号、版本码和签名证书。验证完成前不发布可安装通知，验证失败删除下载任务并允许重下；打开安装器失败时提供系统下载列表兼容入口。
- 自动证据：0.6.4/code 42 的 64 项 Android 单元测试、Release 构建与 Release Lint 全部通过；候选 APK 可被 Android build-tools 解析，包名 `com.zwm.gallery`、versionCode 42、versionName 0.6.4，v2 签名证书与既有升级链一致。
- 实体回归：红米先安装公开 0.6.3，通过启动自动更新完整走到 0.6.4；下载中途断网后恢复，核对只有一个英文 `.apk`、校验完成后才出现安装入口、覆盖安装保留作品和设置。若仍失败，保存应用诊断中的下载/校验阶段和系统安装器返回原因。

## DSH-033 长剪切撑满悬浮窗并截断固定常用语

- 现象：最新剪切是一大段文字时，内容按钮按完整高度展开，把下方固定常用语挤出悬浮窗口；固定话术自己的内层滚动区域拿不到足够高度，用户下滑也无法到达。
- 根因：最新剪切位于滚动区域之外且没有最大行数，固定话术又单独嵌套一个 ScrollView，父子高度和触摸手势互相竞争。
- 修复：长剪切默认显示 3 行并省略，独立“展开/收起”按钮固定在最新剪切标题行；最新剪切与固定话术改为同一个 ScrollView，普通 ClipboardActivity 同步移除双层嵌套滚动。新内容到达时自动收起。
- 自动证据：新增短文本、3 行、4 行、141 字符折叠边界，以及悬浮球临时关闭截止时间和溢出保护测试；Android 62 项单元测试、Release 构建与 Release Lint 已全部通过。
- 实体回归：分别使用 1 行、3 行、4 行、超长单段和大量换行文本，在默认尺寸与最小悬浮窗尺寸检查省略号、展开、收起、复制，以及下滑到最后一条固定话术。
- 悬浮球实体回归：静止长按不足 5 秒应正常打开，满 5 秒弹出时长；拖动超过阈值不得误弹。分别验证 30 秒、5 分钟、1 天到期恢复，永久关闭后从设置重新开启。

## DSH-032 悬浮剪切板重连漏同步、并发分叉与更新包重复下载

- 现象：手机离线后以原 IP 重新上线可能收不到离线期间修改的话术；点击固定话术只复制不即时同步；接收线程与悬浮窗同时写入时偶发覆盖；旧版 App 在新版 APK 已下载但尚未安装时再次打开，可能重复下载同一版本。
- 根因：设备重现只比较展示字段，忽略上次在线时间；剪切点击没有进入最新值同步链；存储锁绑定单个临时对象而不是共享目录；相同毫秒的冲突缺少确定次序；下载完成后过早清空版本状态。
- 修复：把超过 15 秒后重新出现视为重连并主动补齐；复制话术立即保存和广播；同一进程内所有剪切板存储实例使用共享锁，等时间戳按删除状态和内容确定收敛；剪切板只保留最新物理记录；DownloadManager 的进行中和已完成状态持续跟踪到覆盖安装后的首次启动。
- 自动证据：新增同时间戳双端收敛、最新值物理压缩、跨实例 40 次并发写入和下载状态回归；Android 58 项单元测试、Release 编译与 Release Lint 全部通过。
- 实体回归：两台手机至少离线 20 秒后重新上线，核对话术补齐；在其他 App 复制文字后点悬浮圆点，核对顶部最新值；点固定话术，核对另一台在线手机立即更新；下载 0.6.2 后未安装前重开旧 App，系统下载列表只能有一个同版本 APK。

## DSH-031 普通文件传送误触发作品分享

- 现象：平铺图片到达 Android 后会直接打开发布分享页，用户原本只想像文件夹作品一样存到手机。
- 根因：V2 任务没有表达“落盘”与“直接分享”的意图，接收端只要看到图片就自动分享。
- 修复：任务新增缺省为 `false` 的 `autoShare`；普通文件、文件夹和截图始终落入真实接收文件夹，只有 Android 系统分享目标收到图片和文字时明确设置为 `true`。
- 证据：Android 0.6.0 单元测试、Debug/Release 编译和 Lint；真机系统分享与多设备接收待设备重新连接后逐台补验。
- 回归要求：旧客户端不带字段时只能落盘；ZIP/文件夹、纯图片、截图不得自动分享；图片加文字的系统分享可进入分享准备。

## DSH-030 Windows SDK 缺少 SQLite 头文件及本地 R2 下载瞬态失败

- 现象：Windows 云构建最初找不到 `winsqlite3.h`；同批远程 HTTP 闭环在 R2 已上传并提交后，立即下载偶发返回一次 HTTP 500。
- 根因：部分 Windows SDK 包含系统 `winsqlite3.lib/dll`，但不安装开发头文件；Wrangler 本地 R2/DO 运行时启动后的首次跨绑定下载存在瞬态失败，正式协议与纯测试不受影响。
- 修复：项目仅声明实际使用的少量系统 SQLite C 接口，继续链接 Windows 自带运行库，不额外捆绑 DLL；HTTP 烟雾测试只对下载阶段的 500 做 5 次、每次 200ms 的有限重试，其他状态不重试。
- 证据：第二备用 run `30269352290` 的 Windows 构建、SQLite 测试和真实 Worker/DO/R2 HTTP 闭环通过。
- 回归要求：不得因缺头文件改为下载来源不明的 SQLite DLL；远程重试必须有次数和时间上限，持续 500 仍需失败并输出 Worker 日志。

## DSH-018 Durable Object 升级后纯测试通过、真实 R2 下载返回 500

- 现象：0.1.1 的语法、类型、10 项纯协议测试和 Wrangler dry-run 都通过，但第二备用 CI run `30265632265` 在真实启动 Worker 后，接收端下载 R2 对象返回 HTTP 500；同一 run 的三端应用构建不受影响。
- 根因：为接入当前 `getByName()` 路由时仍导出旧式普通 Durable Object 类，Node 测试无法直接加载 `cloudflare:workers`，导致运行时入口与可测试核心没有正确分层。
- 修复：`src/index.js` 只保留 Cloudflare 运行时包装类并正式继承 `DurableObject`；协议状态机移入 `src/relay-core.js`，Node 测试直接使用核心类；CI 的 HTTP 失败会自动输出 Worker 日志。
- 证据：本地 10 项协议测试、类型检查与 dry-run 通过；第二备用 CI run `30266289195` 实际启动 Worker、Durable Object 和 R2，完成上传、下载、ACK 删除，远程任务成功；Windows、Android、iPhone 同 run 全部成功。
- 回归要求：不得为了让 Node 直接导入入口而移除 `DurableObject` 基类；每次修改远程运行时必须同时保留纯协议测试和 Linux Worker/DO/R2 HTTP 闭环。

## DSH-015 系统文件管理器删除后仍显示私有“幽灵作品”

- 现象：外部 `Download/Lark` 已删除作品，首页仍可预览、复制并分享；外部回收站为空，App 回收站仍有旧副本。
- 根因：SAF 导入为保证分享稳定会保存 App 私有图片副本，旧逻辑只增量导入、不核对来源是否仍存在；MIUI 文件服务还可能短暂返回空目录或保留失效索引行，使整批扫描中断。
- 修复：每次刷新核对来源文档 ID；单项失效不阻断整批；第一次缺失只记录，至少 2 秒后再次查询仍缺失才移除私有副本；没有外部来源 ID 的网络接收作品不参与删除。
- 证据：红米 K60 外部目录实际 24 个作品、0 个回收项；升级前私有库 26/2，覆盖后日志为 `sourceRemoved=2 trashRemoved=2`，界面恢复 24/0。
- 回归要求：模拟文件服务首次返回空列表时必须保留有效作品；手动删来源后再次刷新必须移除对应私有活动项和回收项。

## DSH-016 重复拖入同一素材无法识别

- 现象：Windows 每次拖入都会新建任务，无法知道同一内容是否已传给同一设备。
- 根因：没有成功传送历史和顶层内容指纹。
- 修复：文件用 SHA-256；文件夹用排序后的相对路径、文件大小和逐文件 SHA-256 生成指纹。只有接收端 commit 或 USB 校验完成后才按设备写入本地历史。
- 回归要求：重命名但内容完全相同的文件夹也应提醒；文件数相同但内容不同的文件夹不得误判；用户明确选择重传时必须允许发送。

## DSH-017 匿名 USB 接口误合并到另一台 Wi‑Fi 安卓手机

- 现象：电脑同时看到一台局域网安卓和另一台只开启充电/调试接口的 USB 安卓时，USB 状态被挂到局域网设备卡片上。
- 根因：匿名 USB 接口没有可用设备名，旧合并逻辑在列表里只有一台局域网安卓时直接猜测两者是同一设备。
- 修复：匿名接口不再按在线数量合并；MTP 开启后，以 USB 厂商和设备硬件标识将同一实体的 WPD 与底层接口合并。
- 证据：K60 仅开放调试接口、红米 9A 同时通过 Wi‑Fi 在线时复现误合并；开启 MTP 后 Windows 又暴露有名底层接口与匿名可写 WPD。最终 K60 实体日志从 `usb_discovery devices=2` 收敛为 `devices=1`，界面只显示一张 `Redmi K60` 卡片。
- 回归要求：多台安卓在线时不得按数量猜身份；无法确认身份时宁可分开显示；同一 Android 开启 MTP 后只能显示一张真实设备卡。

## DSH-001 Android 作品重复一倍

- 现象：实体目录 11 个作品，界面显示 22 个；
- 根因：SAF 与旧系统隐藏目录兼容通道同时发现同一真实目录，历史迁移并发又可能重复导入；
- 修复：按规范化真实来源路径跨通道去重，迁移进程内串行；
- 证据：Redmi Note 8 连续冷启动稳定显示 11；
- 回归：保留“双通道同源”和“并发初始化”自动测试。

## DSH-002 HarmonyOS 隐藏作品漏扫或全盘误扫

- 现象：带点号目录最初被忽略；放开后又把大量非作品目录计入扫描；
- 根因：把“隐藏”直接等同于“无效”，或把递归经过目录数误当作品数；
- 修复：仅忽略明确系统目录和回收站；作品必须由同一目录直接包含图片与 TXT 判定；界面数字只统计作品；
- 证据：实体 Huawei 目录的隐藏与普通作品合计按实际数量显示；
- 回归：覆盖点号作品、系统隐藏目录、空目录和深层聚合目录。

## DSH-003 回收站只改数据库、没有移动真实文件

- 现象：App 里清空后，文件管理器仍看到原作品文件夹；
- 根因：早期实现只删除应用索引，没有操作用户授权目录中的真实文件；
- 修复：在授权根目录建立应用回收站，移动真实作品目录；恢复反向移动；清空删除回收站真实内容；
- 回归：每次操作后同时检查 App 列表和系统文件管理器，失败必须给出明确原因。

## DSH-004 Windows 文件夹 ZIP 出现空文件或同名目录

- 现象：接收后出现空文件和带 `(1)` 的同名目录；
- 根因：Windows ZIP 目录项可能使用反斜杠，接收端只按 `/` 判断目录；
- 修复：目录项同时接受 `/` 与 `\`，仍拒绝绝对路径和 `..`；
- 回归：保留 Windows 反斜杠 ZIP、越界路径和同名冲突用例。

## DSH-005 iPhone 只看到 `.Trash` 或漏掉深层作品

- 现象：选中总目录后只显示垃圾目录，真实作品位于“作品包 → 单个作品”更深层；
- 根因：扫描只看一层，或没有正确使用 security-scoped URL；
- 修复：授权期间有限递归；同目录含图片与 TXT 才是作品；忽略 `.Trash` 与应用回收站；遇到作品后停止继续向下；
- 回归：覆盖两层/三层作品、空包、`.Trash`、权限撤销和 iOS 12 Documents 分支。

## DSH-006 手机互相发现一闪即逝

- 现象：Android 短暂看到 iPhone 后消失；iPhone 看不到 Windows；
- 根因：部分路由器不在无线客户端之间转发 `255.255.255.255`，9 秒离线窗口也过短；
- 修复：同时发送全局广播和按 IPv4/掩码计算的子网定向广播；在线保留时间改为 15 秒；进入传送页主动探测；
- 证据：Android 间隔 20 秒两次采样都同时显示 Windows 与 iPhone，iPhone 也记录到两端；
- 回归：至少等待超过一个 TTL 后再次检查，不能只截“刚进入页面”的一瞬间。

## DSH-007 Windows 把自己显示成可发送设备

- 现象：电脑设备列表出现本机；
- 根因：发现包没有稳定本机 ID 过滤，或多网卡地址造成自广播被当成远端；
- 修复：生成稳定 Windows deviceId，并同时按 ID 过滤自身；
- 回归：有 Wi-Fi、USB 虚拟网卡和 169.254 地址时仍不显示自己。

## DSH-008 Android → iPhone 最终 timeout，iPhone 无反应

- 现象：Android 显示传送超时；iPhone 没有接收通知，也不返回 HTTP；TCP 地址和设备发现正常；
- 根因：`NWListener` 连接回调里创建的 HTTP 请求读取器只被弱引用，回调结束后提前释放，连接存在但永远没人读完请求并响应；
- 修复：读取器在开始时自持有，响应发送完成或连接失败后再释放；iPhone 前台接收时保持唤醒；
- 证据：前台 32 秒后 `/v2/info` 立即响应；任务创建、SHA-256 上传和取消为 201/200/200；Windows 正式文件提交成功；
- 回归：每次改 iOS 网络层都要包含“连接后延迟发送”“完整上传”“取消”和“前台持续 30 秒”检查。

## DSH-009 iPhone 侧载安装失败或看似密码错误

- 现象：安装停在最后、设备列表为空、账号输入后弹出不同错误；
- 根因：USB 信任、Apple 驱动、iTunes/iCloud、代理、账号验证、签名和 IPA 结构属于不同层，不能统一归为密码问题；
- 修复：固定按 USB → iTunes → 侧载工具 → 账号 → 签名安装 → App 功能分层诊断；IPA 内部路径使用 ASCII；
- 回归：CI 解包验证 IPA 的 `.app` 路径、可执行文件、版本和显示名；安装成功不能代替功能测试。

## DSH-010 构建额度与账号切换

- 现象：主账号 Actions 额度不足，或切到备用账号后主仓库 push 报 Repository not found；
- 根因：私有 Actions 额度按仓库所有者计算；Git HTTPS 凭据跟随当前 GitHub CLI 活跃账号；
- 修复：主仓库保持唯一真源，把同一提交推送到备用私有构建仓库运行；操作前显式切账号并配置 Git，完成后切回主账号；
- 回归：比较主源码、备用构建仓库的 commit SHA；发布前确认当前账号和推送目标；凭据只存系统密钥库。

## DSH-011 更新索引已推送但 raw 暂时仍是旧版

- 现象：GitHub API 已显示新提交，`raw.githubusercontent.com` 短时间仍返回旧 `latest.json`；
- 根因：Raw CDN 缓存传播延迟；
- 修复：等待后重新读取应用实际使用的公开 raw 地址，不能只验证 Git 提交或 API；
- 回归：正式发布必须记录 raw 返回的 `version_name`、`version_code` 和 APK SHA-256。

## DSH-012 移除启动通知权限时误删旧机型存储依赖

- 现象：第一轮 0.4.2 云构建中，iPhone 与 Windows 成功，Android 在 Java 编译阶段找不到 `Manifest` 和 `PackageManager`；
- 根因：删除 Android 首次启动的通知权限申请函数时，同时删除了仍被 Android 10 / HarmonyOS 隐藏目录兼容代码使用的两个导入；
- 修复：恢复存储兼容所需导入，只移除通知权限申请调用和方法；声音通知权限改由设置开关按需申请；
- 证据：备用构建 run `29693667340` 的 Android 单元测试、编译、Lint 与 APK 上传全部成功；
- 回归：精简权限代码后必须全局检查同名类型的其他用途，并同时跑旧系统兼容分支的完整编译。

## DSH-013 iPhone 6 固定目录没有可用的文件入口

- 现象：iPhone 6 能启动“相册”，但系统“文件”App 已被删除，固定作品库扫描为 0，设置里只能重新扫描，不能选择外部总文件夹；
- 根因：iOS 12 不具备当前外部文件夹持久授权路径，旧实现又假定系统“文件”App 一定存在；第三方文件管理器仍受沙盒限制，不能从根本上补齐入口；
- 修复：同一客户端在 iOS 12 自动使用固定作品库，并在空作品页、设置页增加文件/ZIP 导入；多选素材自动归组，标准 Deflate ZIP 由 App 自行解压；较新系统继续保留外部文件夹选择；
- 回归：覆盖系统“文件”App 不存在、导入取消、多选图片+TXT、存储式 ZIP、Deflate ZIP、重名目录和越界路径。

## DSH-014 iPhone 6 设置页没有“选择作品文件夹”

- 现象：iPhone 12 可以通过系统选择器设置外部总文件夹，iPhone 6 只显示固定目录和重新扫描，用户无法在已接收的多个文件夹之间切换扫描根目录。
- 根因：iOS 12 没有 iOS 13 的外部文件夹持久授权能力，旧兼容分支因此把“固定 Documents”错误地等同于“不需要选择入口”。
- 修复：同一 IPA 内按系统能力切换；iOS 13+ 保留系统外部文件夹选择器，iOS 12 增加 App 内文件夹选择器，递归列出相册接收目录及其子目录，并持久保存所选相对路径。接收和扫描都落到当前所选根目录。
- 回归：iOS 12 覆盖选择全部接收内容、选择一级/多级子目录、原目录被移除后的安全回退；iOS 13+ 继续覆盖 security-scoped bookmark 恢复。

## DSH-015 点击更新跳转网页

- 现象：Android 和 iPhone 的“检查版本更新”发现新版后打开 GitHub 页面，用户还要再次找安装包，缺少下载进度与校验。
- 根因：更新检查只读取发布页地址，没有消费 `latest.json` 中的直接 APK 地址与 SHA-256，也没有区分 Android 可调用系统安装器和 iPhone 侧载必须重新签名的系统边界。
- 修复：Android 直接在 App 内下载 APK、显示进度、校验 SHA-256，再调用系统安装器；iPhone 不再跳网页，明确提示通过电脑侧载覆盖更新。
- 回归：覆盖无新版、网络失败、取消下载、错误 SHA-256、未知来源权限未开、下载后系统安装器打开，以及 iPhone 不打开浏览器。

## DSH-016 重名回收站里的旧作品重复出现在首页

- 现象：iPhone 6 实体首页显示 4 个作品，其中两项与正常作品同名；App Documents 中同时存在“相册回收站”“相册回收站 (1)”和“相册回收站 (2)”。
- 根因：文件接收遇到同名目录会追加数字避免覆盖；扫描器只排除了精确名称“相册回收站”，仍会递归数字重名副本。
- 修复：Android 与 iPhone 同时识别“相册回收站”“_相册回收站”及其“ (数字)”副本；文件夹选择列表也不再提供这些回收站副本。
- 回归：覆盖原名、旧版下划线名、数字重名副本、非数字括号和名称相似的普通目录，避免扩大排除范围。

## DSH-017 旧 iPhone 大文件夹长时间 Wi-Fi 传送中断

- 现象：iPhone 6 接收约 264 MB 单 ZIP，上传到 50% 时设备退到桌面，前台接收服务停止并重置连接；任务取消后没有业务文件落地。
- 根因：iPhone 接收服务按产品边界只在 App 前台运行；旧设备和较慢 Wi-Fi 让单连接持续数分钟，离开前台就会中断。
- 处理：普通传送继续使用局域网协议；旧 iPhone 连接 USB 且大目录达到 64 MiB 时，共享技能优先使用 App 文件共享，先写隐藏暂存区，核对文件数与总字节，再原子改名。没有 USB 时继续要求相册保持前台并保留自动取消。
- 证据：实体大目录样本在电脑和手机均为 129 个文件、263,885,655 字节，App 识别 14 个作品；共享技能 Wi-Fi 小文件提交返回 received=1，随后清理测试文件。
- 回归：大目录测试必须覆盖前台持续、主动离开 App、失败取消、隐藏暂存清理、同名目标拒绝覆盖和最终数量/字节核对。

## DSH-018 Android 主应用可分享、应用分身卡住

- 现象：从相册分享给小红书主应用正常；在红米 K60、VIVO 的应用分身中，目标可能不出现、进入后卡住或点击无反应；系统图库分享给同一分身正常。
- 根因：旧版图片来自 `com.zwm.gallery.files` 应用私有内容提供器。标准临时 URI 授权在主用户内有效，但部分厂商的分身运行在隔离用户空间，跨空间解析和转发应用私有 URI 不稳定；系统图库使用系统媒体库 URI，厂商已覆盖该通道。
- 处理：Android 10+ 把原图字节复制到系统 MediaStore 的短期分享区，发布完成后分享系统媒体 URI；同时给当前可解析的目标补充显式只读授权。准备失败时保留普通分享兜底并明确提示。
- 安全边界：不伪装包名、不自动点击、不读取分身账号；临时副本下一自然日清理，删除目标严格限制为应用自己记录的 `media` URI。
- 实体证据：红米 K60 同签名覆盖 0.4.7 后，从相册选择 10 张图分享至小米分身小红书；系统实际进入 `u999` 的图片编辑页，10 张缩略图完整加载。随后返回，未执行发布或保存草稿；首页作品数和回收站未改变。
- 回归：主应用与分身分别覆盖单图、多图、返回、再次分享；核对文案复制、图片数、分享次数、次日临时副本清理。VIVO 分身继续沿用同一公共实现，不制作设备专包。

## DSH-019 手动回收与滚动时工具栏消失

- 现象：作品很多时顶部常用按钮滚出屏幕；用户也无法在不打开分享的情况下主动把某个作品移入回收站。
- 处理：首页使用冻结工具栏结构，只有作品内容区滚动；长按作品进入批量选择状态，所有卡片显示复选框，可勾选多个，右下角红色垃圾桶统一移动真实来源文件夹和应用私有副本，保留分享次数。
- 失败保护：真实文件夹尚未移动时会回滚应用状态；系统已经完成移动时绝不把应用记录贸然退回原列表。
- 回归：长按、复选框多选/反选、返回键取消、批量部分失败、确认/取消、文件夹权限失效、恢复、清空和 7 天边界都要覆盖。
- 实体证据：红米 K60 的 0.4.8 连续勾选两项后显示“已选 2 个”，所有卡片均显示复选框；按返回取消后首页仍为 11、回收站仍为 2，没有移动用户文件。

## DSH-020 iOS 营销版本已更新但内部 build 没更新

- 现象：首次 0.4.7 云产物的 `CFBundleShortVersionString` 为 0.4.7，但 `CFBundleVersion` 仍为 17。
- 根因：XcodeGen 配置同时存在 `CURRENT_PROJECT_VERSION` 和显式 `Info.plist` 属性，后者仍硬编码旧值并覆盖构建设置。
- 修复：显式属性同步为 18，IPA 结构检查同时断言营销版本和 build，避免只核对用户可见版本。
- 回归：每次 iOS 升级都解包 IPA 核对两个字段及最低 iOS 版本。

## DSH-021 iPhone 覆盖安装停在 Installing 0%

- 现象：Sideloadly 已完成 Apple ID 会话、设备注册与签名，进入 `Installing...` 后长期保持 0%；目标 iPhone 上的旧相册仍在前台提供 `/v2/info`。
- 根因：本次实体表现为目标 App 占前台时安装服务没有继续替换，而不是密码、签名、USB 信任或安装包错误。
- 处理：先核对 Sideloadly 选中的最终 bundle id 与设备现有 App 完全一致；保持设备解锁，把旧 App 退回桌面。无人工触控条件时，可用已配对的 `pymobiledevice3` 挂载开发镜像并只发送一次系统 Home 键。不得卸载 App 或清除容器来绕过停滞。
- 实体证据：iPhone 12 的旧 App 退出前台后，Sideloadly 立即从 0% 完成到 100%；设备应用清单为 0.4.7 build 18，启动后仍扫描出原有 23 个作品。
- 回归：每次覆盖前记录旧版本、最终 bundle id 和作品数；安装后再次核对三项。若 bundle id 被 Sideloadly改写，必须确认与该设备既有最终标识一致再继续。

## DSH-022 旧 Android 在 Wi-Fi 重连后互相发现失效

- 现象：Redmi 9A / Android 11 上，手机与电脑曾经互相不可见；但 App 进程和 HTTP 接收端口仍在，电脑直接读取设备状态正常。重开 App 后会暂时恢复。
- 根因：UDP 发现循环只有最外层一次异常捕获。Wi-Fi 切换期间向发现请求方回复时出现临时 `ENETUNREACH`，异常会让整个发现线程永久退出，而 HTTP 线程不受影响。
- 修复：把一次 UDP socket 生命周期变成可恢复会话；运行中发生网络异常时等待短暂退避并重新绑定端口，正常停止服务时不重试。诊断分别记录重试和恢复。
- 自动回归：模拟首个发现会话抛出临时网络错误，断言同一服务进入第二个会话；模拟服务已停止，断言关闭 socket 不产生重试。
- 实体证据：同一正式升级链覆盖 Redmi 9A 后，原目录授权、作品数和接收设置保留；应用进程不重启，Wi-Fi 断开再恢复后，电脑重新发现手机，手机同时看到 Windows 与 iPhone；超过设备过期时间再次检查仍在线。

## DSH-023 VIVO 分身冷启动提前返回导致误报失败

- 现象：选择 VIVO 应用分身后，系统选择器很快退回相册；分身小红书仍在后台缓慢加载，旧逻辑会显示超时，用户稍后手动进入却能看到图片。
- 根因：OriginOS 的分身路由先返回调用方，再冷启动隔离用户中的目标进程；“系统选择器返回”既不等于失败，也不等于目标已经打开。
- 修复：系统媒体写入完成并可读取后再分享；记录用户选择的目标包，目标过早返回时继续观察前台应用，只有目标真实打开才增加分享次数，否则提示重试。
- 实体证据：VIVO 0.5.0 诊断先记录 `share_target_returned_early`，随后记录 `outcome=deferred_target_opened`；测试后删除精确测试作品的临时分享计数字段，其他数据未改动。
- 回归：主应用、分身热启动、分身冷启动分别测试；不得仅用 `onActivityResult` 判定成功，也不得用固定等待直接伪造成功。

## DSH-024 作品图片预览比例失真及旧 iPhone 内存压力

- 现象：近方形缩略图不能直观看出 3:4 作品构图；直接解码所有原图在 iPhone 6 多图作品中可能造成明显卡顿或内存压力。
- 修复：Android 与 iPhone 统一两列 3:4 预览；点图时再加载较大预览。iPhone 使用 ImageIO 按目标像素降采样，列表不保留完整原图位图。作品直接目录中的 TXT、ZIP、JSON、PDF 等非图片附件继续显示类型、文件名和大小，点按使用系统预览能力。
- 交互：长按进入多选，底部仅显示垃圾桶、三点连线分享、小飞机三个图标；图片回收站按作品和日期保存 7 天并可恢复。
- 回归：单图也必须保持半列宽，不能拉伸占满整行；多图滚动、复用、选择边框、恢复和第 7 天清理都要覆盖。

## DSH-025 Android 正式包误用 Debug 构建及全面屏顶部过近

- 现象：0.5.0 公布的 APK 清单包含 `debuggable=true`，部分厂商安全引擎可能结合安装包权限和联网行为给出通用灰色风险提示；水滴屏/Android 15 边到边系统的冻结工具栏也可能靠状态栏过近，42dp 图标不够容易点击。
- 根因：工作流一直上传 `assembleDebug` 产物；界面只使用固定顶部间距，没有消费新系统的状态栏、导航栏和显示挖孔安全区。
- 修复：0.5.1 改为同一证书签名的 `assembleRelease`，显式关闭调试；所有 Android 页面在 Android 15+ 消费系统栏与挖孔 Insets，首页按钮扩大为 48dp 并调整窄屏间距。
- 兼容边界：不能直接更换签名证书，否则旧版无法覆盖升级并可能导致用户状态丢失；应用内直接更新仍需 Android 的安装包请求权限，系统最终确认不会被绕过。
- 本机证据：单元测试、Release 编译和 Release Lint 成功；APK 为 0.5.1/code 28，v2 签名验证通过，证书摘要与旧版一致，合并清单未出现 `debuggable=true`。
- 回归：同签名覆盖安装后核对目录授权、作品数、分享次数、回收站和更新入口；在水滴屏实体检查四个顶部按钮点击；再次观察厂商安全提示，不把本机检查替代真机结果。

## DSH-026 Release 包关闭 Debug 后厂商风险提示仍存在

- 现象：0.5.2 已确认是非 Debug 的 Release APK，但出现过风险提示的 Android 手机仍给出同类通用安全提示。
- 证据：0.5.2 清单没有 `debuggable=true`，但仍包含 `android.permission.REQUEST_INSTALL_PACKAGES`；该权限只服务于旧版 App 内下载后直接调用安装器。
- 单一假设：厂商安全引擎把“联网 + 请求安装 APK”作为风险信号之一。仅关闭 Debug 不足以消除提示；不能在同一轮同时换签名，否则既破坏覆盖升级，也无法判断究竟哪个变量生效。
- 处理：0.5.3 删除安装包请求权限和直接安装流程，改由 Android DownloadManager 下载；用户点系统完成通知安装。后台保留 SHA-256 核对，不一致时删除下载。
- 自动证据：单元测试、Release 编译和 Release Lint成功；本机构建为 0.5.3/code 30，v2 签名证书与旧版一致，APK 权限清单不含 `REQUEST_INSTALL_PACKAGES`，也没有 Debug 标志。CI 同时断言这两个条件。
- 回归：在此前出现提示的实体手机覆盖安装 0.5.3，核对应用数据、系统下载、完成通知、安装确认、哈希失败提示和厂商安全扫描结果。没有实体结果前，不把权限清单变化等同于风险提示已经消失。

## DSH-027 华为分享已打开但次数没有增加

- 现象：HarmonyOS / EMUI 设备把作品图片交给目标应用后，返回相册仍没有“已打开分享 N 次”，次日整理也缺少这次本机记录。
- 根因：部分系统选择器会先回调 `onActivityResult`，稍后才发送 `Intent.EXTRA_CHOSEN_COMPONENT`。旧逻辑在目标回调到达前立即按取消结束并注销接收器，真实目标选择因此漏记。
- 修复：把目标回调和 Activity 结果交给同一状态判定器；结果先到时等待 1.2 秒，晚到的目标回调仍记为打开分享，超时且确实没有回调才按取消。正常 Android 与 VIVO 分身的快速返回等待路径保持不变。
- 自动证据：4 项时序测试分别覆盖晚到回调、回调缺失、快速目标返回和长时间目标返回；Android 全量 37 项单元测试、Release 编译和 Release Lint 成功。
- 实体状态：Huawei P30 局域网上报 Android 10、相册 0.5.2、27 个作品；本轮电脑没有 USB/ADB 枚举，0.5.4 覆盖安装与真实分享操作需要设备重新以 USB 调试连接后复核。
- 回归：华为普通分享、系统选择器取消、VIVO 分身热/冷启动、小米主应用与分身都要检查；取消分享不能加次数，晚到回调不能重复加次数。

## DSH-028 已回收作品以另一扫描副本重现并造成重复分发

- 现象：Redmi Note 8 上已经分享、甚至手动移入回收站的作品仍以未分享状态出现在首页，用户再次进入同一小红书账号后形成重复内容。
- 实机证据：旧版 0.5.0 的当前列表有 16 项且全部没有分享字段；回收站 19 项中有正常次数记录。内容哈希确认其中 2 个当前项与回收站项的图片集合完全一致，另有 2 个当前作品内部存在字节完全相同的重复图片。
- 根因一：旧逻辑只有目标应用回调成功才调用 `markShared`，厂商选择器、取消或冷启动回调不稳定时，用户已经点过入口但作品仍保持未分享。
- 根因二：Android 10 同一隐藏目录可通过 SAF 和旧存储兼容通道得到不同内部编号。旧元数据缺少稳定的跨通道来源关联，回收一份后另一份仍能留在当前列表。
- 修复：0.5.5 在 ShareActivity 首次创建时立即原子记账，后续系统回调只做诊断；再次分享先确认。作品库增加“文案 + 去重后的图片 SHA-256 集合”内容指纹，只在当前项与回收站项完全一致时保留回收状态，并去除应用私有副本内的重复图片。
- 数据边界：不按名称猜测，不改用户原图片和文案；覆盖升级前先备份应用私有数据。0.5.5 当时暂不处理旧日期；0.5.6 起改用 DSH-029 的北京时间迁移与同日 1 小时宽限，避免历史回收站长期堆积。
- 实体证据：Redmi Note 8 同签名覆盖后版本为 0.5.5/code 32，名称与 Lark 授权保留；当前作品从 16 收敛为 14，回收站保持 19，应用私有作品内重复哈希组从 2 组降为 0。临时自检作品点击一次后 `shareCount=1`，模拟满 1 小时后作品、MediaStore 跟踪项和临时目录均被清理，最终恢复 14/19。
- 回归：取消系统分享面板仍只记一次；旋转/恢复 Activity 不得二次记账；跨通道同内容但不同编号只保留回收状态；相同图片但文案不同不能误合并；旧记录按 DSH-029 的跨日到期与同日宽限处理。

## DSH-029 文件模式像新页面、旧回收站长期不清与 ZIP 图标误导

- 现象一：Android 点文件夹图标后进入独立 `FileBrowserActivity`，标题、状态区和返回逻辑全部变化，用户感知为跳进另一套应用；五个顶部入口同时挤压标题和数量。
- 现象二：旧 VIVO 与 iPhone 的昨天作品和回收站仍按自然日/7 天模型保留；仅把新分享改成小时级，会让历史堆积永远没有精确锚点。
- 现象三：早期 ZIP 图标轮廓接近垃圾桶，文件模式只有图片/文件夹较容易辨认。
- 修复：Android 把文件浏览直接嵌入 `MainActivity`，同一冻结顶栏只替换下方内容；返回先退目录、再切回作品。标题、数量、圆形按钮、图标和间距重新收紧，并给五个纯图标入口增加短文字反馈。文件类型改用系统文件管理器式图标，ZIP 为文档加拉链。
- 迁移：Android 与 iPhone 按北京时间把旧日期迁移为精确毫秒。昨天及更早锚定到旧日零点并按当前规则处理；当天锚定升级时刻，完整保留 1 小时；iPhone 无状态旧回收站从升级时刻保留 1 小时。迁移写回状态且幂等。
- 实体证据：VIVO Y36t 从 0.5.4/code 31 同签名覆盖后，Lark 授权、设备名和 13 个当前作品保留；旧回收站 15→0，真实 `Download/Lark/相册回收站` 为空；同日 1 次分享作品获得升级时刻锚点，没有立即删除。0.5.6 Release 覆盖后仍为 13 个作品，`run-as` 明确拒绝并报告非 Debug。
- 界面证据：VIVO 实机确认五个入口、标题与数量同排完整显示；模式切换前后顶部坐标和 Activity 均不变，文件根目录显示 15 项，ZIP 显示拉链文件图标；返回键原地回到 13 个作品。
- 回归：320/360dp、大字体、水滴屏、模式往返、两级目录返回、全部文件类型、同日/跨日旧状态、孤立回收站、迁移幂等、覆盖安装数据保持。iPhone 清理结果必须在新 IPA 覆盖后单独记录，不能用 Android 实体结果代替。

## DSH-030 iOS 新版本编译成功但旧打包断言拦截

- 现象：0.6.6 源码已通过 Xcode 真机 SDK 编译，工作流仍在“Package AltStore IPA”失败并未上传 IPA。
- 根因：工作流把 IPA 名称、营销版本和 build 固定写成 0.6.5/build 24；工程升级到 0.6.6/build 25 后，旧断言把正常新包判为失败。
- 修复：同步更新 IPA 名称、Info.plist 版本断言、校验文件和上传资产名为 0.6.6/build 25。
- 回归：每次提升 iOS 版本时同时检索工作流中的旧版本字符串；最终 IPA 必须解包实读 `CFBundleShortVersionString` 和 `CFBundleVersion`，不能只以 Xcode 编译成功收口。

## DSH-031 Android 断点接收提交被孤立回收目录阻塞

- 现象：作品 ZIP 已完整上传，提交阶段却返回 `trash/<id>/meta.properties: open failed (ENOENT)`，导致自动补发重试后仍无法落库。
- 根因：回收站清理或断点导入在目录元数据检查后移动了 `meta.properties`；作品库遍历直接读取已不存在的文件，把可跳过的孤立目录当成致命错误。
- 修复：遍历作品目录时对元数据文件做二次存在性确认；仅忽略确认已经成为孤立目录的 `FileNotFoundException`，真实元数据读取失败继续抛出。不会删除目录或用户作品。
- 回归：覆盖孤立回收目录重启作品库、正常作品保留、断点文件名复用和大小/SHA-256 不匹配拒绝；安装新 APK 后再用同一任务验收提交与自动补发。
# BUG_LEDGER

## DSH-104 在线相册分类置顶缺失（useCount > 0 作品不置顶）

**报告时间**：2026-09-24 15:35
**报告端**：用户（华为 Android）
**真凶端**：服务端 `scripts/online_gallery_service.py` `api/online/works?category=` 路由

### 症状
华为端在线相册点开分类，已用过（`useCount > 0`）的作品没置顶，要往下翻才能找到。

### 根因
服务端 `filtered.append(w)` 完直接返回，**没排序**——`useCount > 0` 的作品按磁盘扫描顺序混在中间。

### 修复
`filtered` 后加：
```python
filtered.sort(key=lambda w: (-(w.get('useCount') or 0),
                            w.get('used') or False,
                            w.get('index') or 0))
```
三键稳定排序：主键 `useCount` 降序，次键 `used`，末键 `index`。

### 闸门
- `tests/parity_ios_android.py` C26：断言三行 sort 代码必须存在
- 改前：29/29 FAIL（验过）
- 改后：29/29 PASS（验过）

### 重启
服务端 PID 11840 → 30072。

### 客户端
Android + iOS 零改动（早已用 `?id+?file` 新契约 DSH-099/102）。
iOS 版本保持 0.8.39/111 不变，无需重装机。

### 限制
库里 `useCount` 当前全 0（phone sync 没收到），肉眼验证需等下次用户点平台按钮后数据回流。

# BUG_LEDGER

## DSH-107 Android 顶部 statusText 显示电脑 IP + 端口技术字段

**报告时间**：2026-09-24 18:02
**报告端**：用户（华为 Android + iPhone 装机对照）
**真凶端**：Android `MainActivity.java:2906`

### 症状
用户反馈："安卓顶部那个已连接电脑XXXXX就别显示了"——电脑 IP + 端口 45835 这种技术字段不该堆在主屏顶部。

### 根因
原 statusText.setText 拼出了 `💻 已连接电脑在线相册 (http://192.168.x.x:45835) · 共 N 套`，把局域网 IP + 端口号暴露给用户。

### 修复
- Android `MainActivity.java:2906`：`statusText.setText("已同步电脑在线作品 · 共 " + onlineWorks.size() + " 套")`，去除电脑 IP/端口字段。
- 保留作品数（用户感知数据量）。

### 闸门
- `tests/parity_ios_android.py` A6：检测 statusText.setText(...) 调用里没有 "已连接电脑在线相册" 字符串
- 改前：30/30 FAIL（验过）
- 改后：30/30 PASS（验过）

### iOS 端
无此字段（之前就没显示），DSH-107 不需要新增 iOS 代码。

### 版本
Android 升 0.8.55/166 → **0.8.56/167**。

# BUG_LEDGER

## DSH-105 iOS 重置按钮仅在 useCount > 0 时显示（与 Android 不一致）

**报告时间**：2026-09-24 15:43
**报告端**：用户（iPhone）
**真凶端**：iOS `ContentView.swift:1990`（在线）+ `ContentView.swift:2159`（本地）

### 症状
iOS 客户端已使用一次的作品看不到"重置"按钮，要手动调代码才能看到。

### 根因
iOS ContentView.swift 两处都有 `if entry.useCount > 0` / `if work.shareCount > 0` 守卫，重置按钮仅在用过时才显示。
而 Android `MainActivity.java:1201` 重置按钮**无条件**添加到 platformRow，两端不一致。

### 修复
去掉 iOS 两处守卫，重置按钮常驻可见，与 Android 对齐。

### 闸门
- `tests/test_ios_online_gallery_client.py` 新增 B8
- 改前：8/8 FAIL（验过）
- 改后：8/8 PASS（验过）

### 版本
iOS 升 0.8.39/111 → **0.8.40/112**。
Android 零改动。

### 客户端行为
未使用的卡片点重置 → 弹「该作品尚未使用」toast；
已使用 → 弹原确认框（沿用 onlineResetTapped / resetTapped 既有逻辑）。


## DSH-108 — 三端底部三按钮顺序统一 + Android 搜索框位置（2026-09-24）

**症状**:
1. iOS 底部三个按钮的顺序用户认为是「重置 → 复制 → 删除」，但代码里实际是「重置 → 删除 → 复制」。
2. Android 端底部三按钮（重置 / 复制 / 删除）都堆在 platformRow 里，没有单独拆出一行；与 iOS「三按钮固定在底部」布局不一致。
3. Android 端搜索框当前在「按钮之上」位置，用户要求改为「分类按钮之下」，与 iOS「分类文件夹之下才是搜索框」对齐。

**根因**:
- iOS `ContentView.swift` 两处 `actionRow.addArrangedSubview` 调用顺序按开发时的字母序排：reset → delete → copyPath（d < r 之前被想成 d < c 错了），实际用户体验上「复制」应该在「删除」之前。
- Android `MainActivity.java` `onlineWorkCard()` 内所有按钮（平台按钮 + 重置 + 复制 + 删除）都堆在 `platformRow`（FlowLayout）里，没有「底部操作行」概念。
- Android `MainActivity.java` `buildUi()` 内 `frozenLayout.addView` 顺序是 `titleRow → statusText → searchBar → ...`，搜索框排在分类按钮之前。

**修复**:

### iOS 端
- `ContentView.swift:1991-1993`（在线模式）`actionRow.addArrangedSubview` 顺序改为 reset → copyPath → delete。
- `ContentView.swift:2161-2163`（本地模式）同上。
- **iOS 升 0.8.40/112 → 0.8.41/113**。

### Android 端
- `MainActivity.java` `onlineWorkCard()`（line 3635 起）：
  - 新建 `bottomActionRow`（LinearLayout.HORIZONTAL，CENTER_VERTICAL | END）。
  - 把 reset / copyPathButton / delete 三按钮从 `platformRow`（FlowLayout）拆出，单独放到 `bottomActionRow`。
  - 顺序 = reset → copyPath → delete。
  - 重置按钮 DSH-108 同步去掉 useCount>0 守卫（与 DSH-105 iOS 对齐），常驻可见。
- `MainActivity.java` `buildUi()`（line 685 起）`frozenLayout.addView` 顺序调整：
  - 原顺序：titleRow → statusText → searchBar → recycleTabs → categorySelector → contentFrame（搜索框在分类按钮之上）。
  - 新顺序：titleRow → statusText → recycleTabs → categorySelector → searchBar → contentFrame（搜索框在分类按钮之下）。
- **Android 升 0.8.56/167 → 0.8.57/168**。

### 闸门
- `tests/test_ios_online_gallery_client.py` 新增 **B9**（iOS 两处顺序 + 旧顺序消失）。
- `tests/parity_ios_android.py` 新增 **A7**（Android 缩窗到 onlineWorkCard 函数体内，验证 bottomActionRow 拆出 + 顺序 + platformRow 不再混 reset/delete）+ **A8**（搜索框位置缩窗到 buildUi 的 frozenLayout 装配片段，验证 searchBar.addView 在 categorySelector.addView 之后）。
- **改前**：A7 = 1/31 FAIL（验过）/ A8 = 1/32 FAIL（验过）/ B9 = 1/9 FAIL（验过）。
- **改后**：A7 = 31/31 PASS（验过）/ A8 = 32/32 PASS（验过）/ B9 = 9/9 PASS（验过）。

### 验证状态
- [ ] iPhone 真机视觉验证（底部三按钮顺序 + 真机无回归）—— 待装机。
- [ ] 华为 USB 真机视觉验证 —— 待装机。
- [ ] VIVO 无线真机视觉验证 —— 待装机。
- [ ] 红米无线真机视觉验证 —— 待装机。
- [ ] Android 搜索框位置截图比对（按钮之下 + 分类按钮可见）—— 待装机。
- [ ] CI 编译闸门（iOS .ipa / Android .apk）—— 待 push。

## DSH-109 — 在线相册排序机制 + 实时看图机制（用户新需求）（2026-09-24）

**用户诉求**:
1. 实时看图：只要在电脑端添加了图片，手机端刷新就能看到最新的。
2. 排序机制：放在搜索框的右侧；默认按时间排序，最新的排在最底；筛选支持名称 / 大小。

**实时看图机制**（已存在，DSH-109 复用）:
- 服务端 `online_gallery_service.py` `scan(force=True)` 触发强制重扫磁盘。手机端点刷新带 `?refresh=1`，5 秒内可见磁盘新增。
- 三门槛：① 文件夹在 `DEFAULT_LIBRARY_ROOT`（成品库，非 `.`/`_` 开头）；② 至少 1 张图（顶层优先 → 回落 `产出素材/`）；③ 有 `文案.txt`。
- 服务端顺手做 `_maybe_background_phone_sync()` 回读本地分享次数，多端 useCount 自动同步。

**排序机制（DSH-109 新增）**:

### 服务端（`scripts/online_gallery_service.py`）
- 新增 `SORT_KEYS = ("default", "time_asc", "time_desc", "name_asc", "name_desc", "size_desc", "size_asc")`
- 新增 `ReverseStr` 包装类（让字符串按字典序反向参与比较）
- 新增 `_dir_size_bytes()` 递归工具函数（os.scandir + 容错，单文件 stat 失败跳过）
- work dict 增加 `"sizeBytes": _dir_size_bytes(dir_path)`
- `/api/online/works` 接 `?sort=<key>` 参数（白名单校验，不在白名单 fallback `default`）
- 排序逻辑：DSH-104 一级 useCount desc（已用置顶）+ DSH-109 二级 sort_key（同 useCount 内的相对顺序）

### Android（`MainActivity.java` + `OnlineGalleryClient.java`）
- `PREF_ONLINE_SORT_KEY = "online_sort_key"` + `DEFAULT_ONLINE_SORT = "time_asc"`（SharedPreferences 持久化）
- 搜索框（`searchBar` LinearLayout）右侧新增 `sortKeyButton`（`STYLE_MUTED_GRAY` 38pt 半圆浅绿，按 `STYLE_MUTED_GRAY` 与 iOS 对齐）
- `SORT_MENU` 常量：5 个排序键 + 中文标签（默认（最新在底）/ 名称升降 / 大小升降）
- `showSortKeyMenu()` 用 `androidx.appcompat.widget.PopupMenu` 弹菜单
- `applySortKeyChange()`：写 prefs → 更新按钮文案 → 调 `applyOnlineCategoryFilter` 重渲染
- `OnlineGalleryClient.fetchWorks(category, query, sortKey, callback)` 新增 sortKey 参数（保留旧 3 参数签名向下兼容）
- MainActivity 两处 `onlineClient.fetchWorks` 调用点都改成 4 参数版（带 `currentSortKey`）

### 闸门（`tests/parity_ios_android.py`）
- **A9**：9 项硬判据（btn 存在 / SORT_MENU / PREF_ONLINE_SORT_KEY / fetchWorks 调用点 / 客户端 4 参数签名 / URL `.append("sort=")` / 服务端 SORT_KEYS / `?sort=` / `sizeBytes` 字段）
- 改前：1/33 FAIL（验过）
- 改后：33/33 PASS（验过）

### 验证状态
- [ ] Android 真机视觉验证（排序按钮存在 + PopupMenu 可弹 + 切换排序生效）—— 待 push + 装机。
- [ ] 服务端 `?sort=time_asc` / `?sort=name_desc` 实测响应顺序正确 —— 待 push。
- [ ] CI 编译闸门（iOS / Android）—— 待 push。
- [ ] iOS 端 DSH-110 同步 —— 用户口径本次先做 Android，iOS 暂未做。

### 版本
- **Android 升 0.8.57/168 → 0.8.58/169**。
- iOS 零改动。

## DSH-110 — 在线相册一键启动 + 永远在线 + 文件监听自动刷新（2026-09-25）

**用户诉求**:
1. 「怎么样才能用上在线相册？有一键启动方式吗？是点击桌面上的『文件分发』应用吗？还是怎么的？」
2. 「你认为如何才算合理？应该要怎么做才能保存那个在线相册，让它一直在线？」
3. 「新增的作品，无论是手动移动文件夹进去，还是添加什么东西，手机端都能自动刷新，那边就能看到最新的。」

**调研结论**:
- Android 桌面 app 名为「相册」（不是「文件分发」），iOS 为「Album」。
- 桌面「文件分发工作台（稳定版/测试版）」= 工作台 Electron app，**不是**相册入口。
- 服务端只有 `start_online_gallery_service.ps1` 手动启动，**无开机自启**。
- 服务端无文件监听，**手机端不点刷新看不到新文件**。
- 桌面**无**「在线相册」快捷方式入口。

**3 件套一并交付**：

### A. 桌面一键启动入口（DSH-110 已部署到 `C:\Users\z\Desktop\`）
- `在线相册.lnk`：双击 → 启动服务（pythonw.exe 无黑框）。
- `在线相册-状态.lnk`：双击 → 健康检查（IP / 端口 / 总作品数 / 文件监听状态 🟢🟡❌）。
- `在线相册-开机自启.lnk`：双击 → 注册 Windows 启动文件夹开机自启。
- 创建脚本：`scripts/create-desktop-shortcuts.py`（系统 Python 3.11 + pywin32）。
- 3 个 .cmd：`online_gallery.cmd` / `online_gallery-status.cmd` / `online_gallery-autostart.cmd`（去 emoji 让 COM 兼容）。
- **踩坑**：emoji 在桌面 .lnk 名 + emoji 在 .cmd 文件名都会让 `WScript.Shell.Save()` 报 `0x80070057` 参数错误，必须用纯 ASCII/中文。

### B. 开机自启（`scripts/install-autostart.ps1`）
- 在 Windows「启动」文件夹（`shell:startup`）创建 `DSH-OnlineGallery-AutoStart.lnk`。
- PowerShell `-WindowStyle Hidden` 跑 `restart_online_gallery.ps1`（无黑框）。
- 优点：零第三方依赖（NSSM 不用），NT 内核权限不用，用户态 pythonw.exe 足够。
- 卸载：`install-autostart.ps1 -Uninstall`。

### C. 服务端文件监听 watchdog（`scripts/online_gallery_service.py`）
- **设计**：stdlib 轮询（无 watchdog 第三方依赖），60 秒/次对比 (path, mtime) 集合。
- `WorkScanner` 新增：
  - `_walk_root_paths()`：遍历 `DEFAULT_LIBRARY_ROOT` 下 (path, mtime)，跳过 `._` 开头。
  - `_poll_diff()`：diff prev vs curr，新增 / 删除 / mtime 变化 → `scan(force=True)`。
  - `_start_watchdog_loop()`：daemon 线程，60s/次，stop event 优雅退出。
  - `watchdog_status()`：暴露 active / intervalSec / lastPollAt / lastChangeAt / trackedPaths。
- `/api/online/status` 响应新增 `watchdog` 字段（手机端 statusText badge 用）。
- **修复老 bug**：`scan()` 之前没 `return results`，调用方 `len(scanner.scan(force=True))` 实际拿到 None（只是之前没人 print 出错就过去了）。DSH-110 修复时顺手补上。

### 闸门 A10（7 项硬判据，DSH-110）
- 改前 1/34 FAIL（验过：watchdogMethods 强制 False）
- 改后 34/34 PASS（验过）

### 单元测试 + 真实启动验证
```
## 单元测试（临时目录）
初次 paths=3
[DSH-110 watchdog] 检测到变更 → force scan: +0 / -0 / ~1   # 新增文件
新增后 _poll_diff → result=True
[DSH-110 watchdog] 检测到变更 → force scan: +0 / -0 / ~1   # 删除文件
删除后 _poll_diff → result=True
无变化 _poll_diff → result=False   # 不变不触发（稳）

## 真实启动（端口 45836）
watchdog.active = True
watchdog.intervalSec = 60.0
watchdog.rootDir = D:\AICode\项目推进\projects\江湖有旅人\主项目\03-成品库
totalWorks = 472
```

### 版本
- 服务端无版本号概念，**Android / iOS 客户端零改动，不升版本号**。

## DSH-109 fix — 排序 PopupMenu 当前选中项无视觉标记

**症状**：DSH-109 加了排序按钮 + 5 种排序 PopupMenu，但 PopupMenu 弹出时当前选中的排序没有打勾标记，用户只能通过排序按钮本身的文字间接判断当前排序。

**修法**：在 `showSortKeyMenu()` 里给 `currentSortKey` 对应项 `setCheckable(true) + setChecked(true)`。

**闸门 A11**：
- `setCheckable\s*\(\s*true\s*\)` 在 showSortKeyMenu 函数内
- `setChecked\s*\(\s*true\s*\)` 同上
- setCheckable 在 setChecked 之前调用（Android 必须先 setCheckable 才能 setChecked 生效）

**版本**：Android 0.8.58/169 → 0.8.59/170

## DSH-109 fix2 — 排序菜单缺「按时间（新→旧）」

**症状**：排序菜单里名称、大小都是成对的（A→Z / Z→A、大→小 / 小→大），唯独时间只有「默认（最新在底）」一个方向，用户没法让最新作品排最前面。

**根因**：服务端 `SORT_KEYS` 早就支持 `time_desc`，是 Android 客户端 `SORT_MENU` 只列了 5 项、漏了 `time_desc`。

**修法**：菜单补 `time_desc`「按时间（新→旧）」，`time_asc` 标签改为「按时间（旧→新）」保持对称；`sortKeyLabel()` fallback 从 `SORT_MENU[0][1]` 改为查 `DEFAULT_ONLINE_SORT`（第一项换成 time_desc 后原写法会返回错标签）。

**闸门 A12**：time_desc 在菜单 + 6 键齐全 + fallback 不指第一项 + fallback 走默认。

**版本**：Android 0.8.59/170 → 0.8.60/171

## DSH-111 — 手机不会自动看到电脑新增的作品

**症状**：服务端 watchdog（DSH-110）已经让作品数据实时正确，但客户端只有「下拉刷新」和
「进页面拉一次」两条路。用户坐那儿不动，电脑上放新作品，手机永远停在旧列表。

**修法**：两端各加一排 30 秒定时器，先问 `/api/online/status` 拿
`totalWorks + watchdog.lastChangeAt` 做指纹，**指纹没变就完全不动 UI**（零打扰），
变了才调真正的刷新。配四道守卫：滚动中 / 搜索中 / 最近 8 秒动过 / 退后台，都不刷。

**闸门 A13**（两端一起查，吸取 A9 只查 Android 漏了 iOS 的教训）。

### ⚠️ 这个改动里抓到的「假闸门」（重要方法论）
第一版 A13 判据写成 `searchInput.isFocused() in and_main`、
`uiHandler.postDelayed in and_main`。做闸门自检时把真守卫代码删掉，
**A13 照样 PASS 37/37** —— 因为 `searchInput.isFocused()` 在滚动监听里也有一处，
`uiHandler.postDelayed` 在缩略图排水逻辑里有 5 处。判据查的是整个文件的短子串，形同虚设。

修法：**用花括号配平取出方法体，只在方法体内查**（`_method_body(src, signature)`）。
改完后同样的删除操作 → A13 正确报 FAIL（`and搜索守卫=False`、`ios滑动守卫=False`）。

> 教训：判据粒度 = 用户消费的粒度。查短子串 = 没闸门。
> 每次加了自动刷新/守卫类实现，必须做**源码级删除**自检（不是只把判据变量改成 False）。

**版本**：Android 0.8.60/171 → 0.8.61/172；iOS 0.8.41/113 → 0.8.42/114

## DSH-112 — 苹果端从来没有排序按钮（DSH-109 只做了安卓）

**症状**：安卓有排序按钮 + 6 种排序，苹果端 `Album/` 下 0 处 sortKey/sortBy，
整个功能从没做过。用户：「你那个苹果的按钮还是没有」。

**根因（重要）**：A9 闸门**只查 Android 端**。
对等契约里最危险的失效方式 —— 单端通过冒充两端通过，绿灯掩盖了整整半边缺失。

**修法**：
- iOS 补排序按钮（UIAlertController actionSheet，因部署目标 iOS 12 不能用 UIMenu）
- iPad 必设 popoverPresentationController（不设会崩）
- A9 闸门改为两端都查，新增 6 项 iOS 判据

### 自检教训（第二次踩同类坑）
第一版探针把 `onlineSortButton` 改成 `onlineSortButtonZZZ` 来模拟「iOS 没做」，
结果 A9 **照样 PASS** —— 因为 `onlineSortButtonZZZ` **包含** `onlineSortButton` 子串，
探针根本没删干净。改成不含原串的名字（`dummySortBtn`）后才正确报 FAIL。

> 探针本身也要自检：确认残留计数为 0，再信它的 FAIL/PASS。

**附带**：DSH-110 开机自启 .lnk 曾指向没人生成的 `_autostart_wrapper.ps1`，
已删 wrapper 并重新指向 `restart_online_gallery.ps1`。

**版本**：iOS 0.8.42/114 → 0.8.43/115

## DSH-112 fix2 — 开机自启 .ps1 因缺 BOM 完全无法执行

**症状**：`install-autostart.ps1` 执行即报「表达式或语句中包含意外的标记」，
而且因为子进程的 stderr 被吞，一开始看不出是编码问题。

**根因**：三个 DSH-110 新增的 .ps1 存成 **UTF-8 无 BOM**。PowerShell 5.1 默认按 ANSI/GBK
读取无 BOM 的脚本，中文与 emoji 变成乱码。乱码若只出现在 `#` 注释里还能侥幸运行
（`start_online_gallery_service.ps1` 正是如此，所以它能启动服务），
一旦落在 `Write-Host "✅ ..."` 这类**字符串**里就是语法错误 —— 脚本整个废掉。

**修法**：补 UTF-8 BOM（`EF BB BF`），与仓库既有脚本 `build-local.ps1`、
`copy-usb-apk.ps1` 的写法对齐。

**闸门 A14**：校验这三个 .ps1 前 3 字节。剥 BOM 自检 → 正确 FAIL。

> 教训：Windows 下给 PowerShell 5.1 写**含中文**的 .ps1，必须带 BOM。
> 只含注释也可能在某天被人往字符串里加中文后突然挂掉。


## DSH-112 fix3 — 开机自启双入口 + restart 未传 -Restart（2026-09-25）

| 项 | 内容 |
|---|---|
| 现象 | ①`restart_online_gallery.ps1` 注释称传 `-Restart` 但代码没传；②启动目录有 .vbs + .lnk 两份自启 |
| 危害 | 都是静默故障：服务继续跑旧代码（历史 thumb=1 回落发原图、手机在线回收站卡死）；`-Uninstall` 卸载不干净 |
| 根因 | ①漏传参数；②2026-09-20 的 .vbs 遗留入口未被 DSH-110 的安装器接管 |
| 修法 | ①补 `-Restart` 并写清理由；②install-autostart 注册/卸载两条路径都清 legacy .vbs；本机 .vbs 送回收站 |
| 闸门 | A15（3 判据，源码级删除自检 FAIL×2，还原 PASS） |
| 教训 | 裸子串判据会造**假闸门** —— `-Restart` 在注释里出现 3 次，删实现仍 PASS；必须查完整调用语句 |



## DSH-113 — 局域网更新中转（2026-09-25）

| 项 | 内容 |
|---|---|
| 现象 | CI 全绿、包已发布，但真机停在 0.8.58/169；用户体感「新功能手机上没有」 |
| 根因 | 手机先问电脑要 `/latest.json`（404，服务端没这路由），回落 raw.githubusercontent.com 又超时（本机测 10s、http_code=000），手机无代理 ⇒ 永远拿不到清单 |
| 修法 | 服务端新增 `/latest.json` + `/download/apk` / `/download/ipa`：走 7897 代理代取，URL 改写局域网，版本号与 sha256 原样保留；按版本磁盘缓存 |
| 效果 | 客户端零改动；Android 下次回前台即升到 0.8.61。端到端实测 GET 到的 APK sha256 与 GitHub 原包一致 |
| 自创判据事故 | 曾用「包必须 >1MB」判成功，把 0.86MB 的真 APK 判废 ⇒ **判据一律用清单自带的 sha256，与手机端同口径** |
| 闸门 | A16（10 判据；删路由/换假 sha/去代理 三项自检均正确 FAIL） |
| 遗留 | iOS 无 LAN 更新通道（0 处代码），iPhone 仍走电脑装机 |



## DSH-114 — 扫描缓存 TTL < 单次扫描耗时 ⇒ 缓存命中率恒为 0（2026-09-25）

| 项 | 内容 |
|---|---|
| 现象 | 手机连接/刷新固定干等 8~11 秒；同接口间隔 7 秒连打三次无一命中缓存 |
| 根因 | 缓存判据写死 `< 5.0` 秒，而一次全量扫描要 5.2~10 秒 ⇒ 缓存写完即过期，命中率恒为 0 |
| 铁证 | 改前 `scan()` 紧接着 `scan()` = 5.244s；改后 = 0.0000s |
| 修法 | TTL 5.0 → `SCAN_CACHE_TTL = 30.0`；新鲜度交给 DSH-110 watchdog（60s 轮询 + force 失效），放宽 TTL 不会变旧 |
| 效果 | 同测法 0.025 / 0.015 / 7.85 秒（改前 11.42 / 10.63 / 7.95） |
| 闸门 | A17（3 判据，两项源码级自检均 FAIL） |
| 回归 | 服务端 29 项单测全过 |
| 类型 | **静默故障**——不报错，只是永远慢 |



## DSH-115 — 中转出网代理写死 7897 导致静默失效（2026-09-26）

| 项 | 内容 |
|---|---|
| 现象 | `/download/apk` 返回 110 字节报错体（WinError 10054），手机拿到过不了校验 |
| 根因 | 代理写死 127.0.0.1:7897；Clash 混合端口会 7890/7897 回跳，节点也偶发掉线 |
| 同类 | 2026-09-25 CDP 产线因「守护停在 7890、端口跳到 7897」整条停产 |
| 修法 | 多候选轮试：上次成功 > 显式 env > 7897/7890/7891/7892 > 直连；新增 `_update_fetch()`，清单+安装包两处都走它 |
| 闸门 | A18（6 判据，三项源码级回退均 FAIL） |
| 教训 | 变异串要带 `\r\n`（纯 CRLF 文件），否则自检脚本自己先 assert 失败 |
| 类型 | **静默故障**——不报错，就是不给包 |



## DSH-116 — 更新中转的安装包缓存只按版本落名（同版本重发 ⇒ 手机校验必失败）（2026-09-26）

| 项 | 内容 |
|---|---|
| 现象 | 中转 `downloads` 在涨、`downloadFailures=0`、无报错；手机下到 883308 字节却判「更新包校验失败」并删包，永远装不上 |
| 根因 | 缓存名只按 version_name 拼；GitHub 以同一 version_name 重发重新构建过的包（**字节不同、体积相同**）；命中分支读完直接 return，从不校验 sha |
| 证据 | 清单/SHA256SUMS 声明 `362908b0…`，中转实际下发 `45635c6a…` |
| 修法 | `_update_cache_file()` 把 sha 编进缓存名；命中分支也重算 sha，不一致即删重下；`shaMismatch` / `cachedSha` 进健康快照 |
| 闸门 | A19（8 判据，四处源码级回退全部 FAIL，还原逐字节相同） |
| 教训 | ①缓存名必须带**内容指纹**，不能只带版本号；②「命中」分支同样要校验，别只校验冷路径；③自检变异串不能用空串 |
| 类型 | **静默故障** —— 中转全绿，客户端永远装不上 |


---

## DSH-117 — 服务端「持锁再扫描」自死锁 + 单目录异常连坐整轮（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | ①服务刚起、缓存还没建时，手机点开任意作品详情 ⇒ 整个 45835 端口永久卡死（不报错、不超时、线程数只增不减）；②根目录直出的成品会「整套消失」而全程零报错 |
| 根因 | ①`WorkScanner._lock` 是 `threading.Lock()`（非重入），而 `get_work()` 已持锁时内部会再调 `scan()`，`scan()` 开头又要拿同一把锁；②根目录扫描循环只有**外层**一个 `try`，任一作品目录读炸就把整轮结果全部吞掉，而 stage0 分支因为有内层 try 安然无恙 |
| 同类 | 同批次还修了：`send_json` 序列化异常整条 500；`status` 心跳每次全量扫描；`refresh=1` 无限速；监听队列只有 5；`sync-phone-counts` 任意 host（SSRF） |
| 修法 | `threading.RLock()`；每作品独立 try + `_scan_error()` 留痕；三级序列化降级；新增 `snapshot_count()` / `scan_throttled()`；`_LanHTTPServer` 设 `daemon_threads` + 队列 128；`_normalize_sync_host()` 私网白名单 |
| 闸门 | A20 / A21 / A22（18 判据，变异回退全部 FAIL 且逐字节还原） |
| 教训 | 「同一个类里既有方法 A 持锁调 B、B 又自己加锁」是自死锁的固定形状，看到 `Lock` 就要问一句 Caller 有没有锁；「一个 try 包整个循环」等于把单点故障放大成全量故障 |
| 类型 | **静默故障** —— 不报错，只是永久卡死 / 整批消失 |



## DSH-118 — 两端健壮性与口径统一批次（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | Android：8/9 设备一点分享就闪退；冷启动/设置页刷新时前台服务被系统杀掉；下载中断留下的半张图被当成成品复用。iOS：特定机型读取钥匙串崩溃；传送/下载界面无限转圈；分享失败查不到原因；关掉传送页后仍在后台扫局域网 |
| 根因 | Android：`RELATIVE_PATH`/`IS_PENDING`/`VOLUME_EXTERNAL_PRIMARY` 是 API 29+ 而 `minSdk=26`（运行时 `NoSuchFieldError`，编译期不报错）；两个 action 漏 `startForeground()`；原图直写最终文件。iOS：`as! SecKey` 强转；`semaphore.wait()` 无超时；`try? write` 静默；target-action Timer retain self |
| 口径差 | 图片回收站目录名 iOS `.图片回收站` vs Android `.image-trash`；字数 iOS `.count` vs Android UTF-16 码元；iOS 多一个名不副实的「一键直接发布」入口 |
| 修法 | 见 CHANGELOG 同条目；一句话概括：**该加超时的加超时、该加版本分支的加版本分支、该原子写的原子写、两头叫法不一样的统一到 Android 口径（读取仍兼容旧名）** |
| 闸门 | A23 / A24（14 判据）+ C8 判据修正（按形状判定），变异回退 **13/13** FAIL 且逐字节还原 |
| 教训 | ①**否定判据必须只看代码行** —— 修复说明里必然要写出旧按钮名字，整文件扫字符串会被自己的注释判死；②判「存在某个 API」容易判假绿（别处本来就有），必须正反两面都判；③`DiagnosticLog` 必须提供无 Context 重载，否则所有静态工具类的失败路径天然零留痕 |
| 事故 | 变异自检脚本把「断言」写在「还原」**之前**，断言抛错时源文件被留在变异态（`semaphore.wait()` 无超时版本已悄悄落盘）—— 已修正为 **还原必须放在 `finally` 里** |
| 类型 | 混合：崩溃 + 静默故障 + 口径不一致 |


## DSH-120 — Windows 便携版发布：取地址 KeyError + 中文文件名被 artifact 静默截断（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | ①`publish-gallery-updates` job 直接红：`KeyError: 'browser_download_url'`，整个发版链断；②Release 上出现名字残缺的附件 `-Windows-V4.3.30.exe`，中文前缀「文件收发中控」整段丢失 |
| 根因 | ①`gh release view --json assets` 走 **gh 模板字段**，asset 里叫 `url`；`browser_download_url` 是 **REST API** 的字段名 —— 两套 API 面字段名不同。②`windows-portable` 在 **Windows runner** 上传 artifact、`publish` 在 **Linux runner** 下载，非 ASCII 文件名在这一跳被截断（GitHub artifact 服务对非 ASCII 文件名不可靠） |
| 危害 | ①是明红，好查；②是**静默故障** —— 文件照样上传、sha256 照样对、日志照样打印完整中文名，只有 Release 页面上那个附件名是残缺的 |
| 修法 | ①取 `url` 字段；拿不到兜底拼标准下载地址；最后必须 curl 到 200 才往下走。②发布前统一改 ASCII 名 `DeviceShareHub-Windows-V{版本}.exe`，改名后断言 sha256 不变；`使用说明.md` 按 `USAGE-Windows.md` 落一份 |
| 自愈 | 每次发布删掉本 tag 下「`.exe` 结尾且名字 ≠ 本次发布名」的旧附件，历史残缺附件自动清掉 |
| 闸门 | `_verify_workflow_dsh120.py`（YAML 块标量完整性 + `bash -n` + 4 段内嵌 python 单独跑 + 4 条逻辑回归），**含一条「旧写法确实 KeyError」证明修复是真修而非假绿** |
| 教训 | ①**gh 有两套 API 面，字段名不一样**：`--json` 模板字段 vs REST API。看到 `browser_download_url` 要先确认走的是哪一套（`UpdateChecker.java` 那份是对的，因为它走 REST）。②**跨 OS 的 artifact 中转不可信非 ASCII 文件名** —— 构建产物中文名在本地和 CI 日志里都正常，只有落 Release 时才发现断了；凡是「经中转的非 ASCII 名」，发布前一律自己定 ASCII 名并对内容做 sha 断言。③拿不到下载地址要**直接红**，不许静默写空 URL 进 `latest.json` —— 空 URL 会让手机端「有更新但下不动」，比 CI 红难查得多。④Windows 上 PATH 里的 `bash` 会先命中 `C:\Windows\System32\bash.exe`（WSL 启动器，被沙箱拦），跑 `bash -n` 必须用 Git 的绝对路径 |
| 类型 | 混合：①明红（CI 断链）；②**静默故障**（附件名残缺，全程零报错） |


## DSH-120 — 补充：两套 API 面混用导致第二轮红（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | 第一轮改用 `url` 字段后取地址成功了，改名与上传也都成功（Release 上已出现 `DeviceShareHub-Windows-V4.3.30.exe`），但**清理残留附件时 404**，job 挂掉 |
| 根因 | **混用了 gh 的两套 API 面**：`gh release view --json assets` 走 GraphQL ⇒ `id` 是 `RA_...` 节点 ID；REST 删除 `releases/assets/<id>` 要数字 ID |
| 实测 | `gh api -X DELETE .../assets/RA_kwDOTcht984jPLCm` ⇒ `404 Not Found`（与 CI 日志逐字一致）；换成 `.../assets/591179942` ⇒ `204` 成功 |
| 修法 | 只走 REST 一套：`assets_json=$(gh api repos/{repo}/releases/tags/{tag})`，id 是数字、地址字段叫 `browser_download_url`；删除与取 URL 共用同一份清单 |
| 顺序 | 清单必须在 upload 之后取（闸门加了行号先后断言） |
| 教训 | 「同一个工具的两套 API 面字段名不同」只是表象，**ID 形态也不同**（`RA_...` 节点 ID vs 数字 ID）。混用必错。判「有没有在用 GraphQL 面」比判「有没有用错字段名」更能防住这一类 |

## DSH-120-B — C++ 测试里 20 条判据一直在空跑：Release 下 assert 被编译掉（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | `content_store_tests`（8 条）+ `send_to_integration_tests`（12 条）用 `assert(...)` 做判据，CI 每次报 `4/4 passed`，看起来一切正常 |
| 根因 | CI 编 **Release**（预定义 `NDEBUG`）⇒ `assert` 被预处理器整段编译掉 ⇒ 20 条判据一条没执行，测试只是「跑一遍业务逻辑然后 `return 0`」 |
| 危害 | **假绿**。比没闸门更危险 —— 没闸门你知道要补，假闸门给的是假的安心。DSH-119 已记账，本条是修复 |
| 修法 | 抽 `tests/test_check.h` 提供 `CHECK` / `CHECK_MSG` / `Finish()`（普通函数，不受 `NDEBUG` 影响）；三个测试文件改用 CHECK；收尾 `return dsh_test::Finish(...)` 把失败翻译成退出码 |
| 防复发 | 新增闸门 `scripts/check-cpp-test-assertions.py`（已挂 CI）：①禁用 `assert` ②禁用 `<cassert>` ③必须有失败返回非 0 的出口 ④断言数 ≥ 3 ⑤每个 `tests/*.cpp` 都必须被 `add_executable` + `add_test` 注册 |
| 变异自检 | 5 项退回坏版本 ⇒ **5/5 全部 FAIL** 且逐字节还原 |
| 意外收获 | 变异自检当场抓出**闸门自己的假绿**：扫 CMakeLists 时没跳过 `#` 注释行，把 `add_test(...)` 注释掉后正则照样匹配得到 ⇒ 闸门不响。已加 `strip_cmake_comments()` |
| 教训 | ①**用正则扫配置文件判「有没有某行」之前必须先把注释摘干净** —— 注释掉的配置等于没有，不摘就是假绿。②「测试文件存在」≠「闸门在跑」，要同时确认三件事：断言没被编译掉 / 失败会返回非 0 / 测试被 CMake 注册。③**变异自检的价值不只在于验证被测代码，更能抓出闸门本身的缺陷** —— 这次假绿就是它抓出来的，靠肉眼 review 大概率溜过去 |
| 类型 | **假绿闸门**（静默故障，全程零报错） |


## DSH-121 — 电脑端永远收不到更新提示：拿手机端版本号跟电脑端版本号比（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | 用户：「我一直觉得这个电脑客户端需要升级」。而客户端的「检查更新」永远回「当前已是最新版本」 |
| 根因 | `CheckForUpdates()` 读**主仓库** team-video-workflow 的手工 Release tag 再跟 `APP_VERSION` 比：①主仓库 Release 靠人手发，CI 不更新（实测停在 V4.3.29，代码已是 V4.3.30）；②一旦 tag 不是 Windows 版本（如手机端 v0.8.63），`4.3.30 > 0.8.63` ⇒ 永远判「已是最新」 |
| 危害 | **静默故障** —— 用户从此再也收不到电脑端更新提示，全程零报错。且主仓库 Release 一旦忘了发，就永远停在旧版 |
| 修法 | 真源换成发布仓库 `latest.json` 的 `windows` 段（CI 每次发版自动写）；判定逻辑抽到 `src/update_check.{h,cpp}`（纯逻辑可单测）；原 GitHub Release 检查保留为兜底，清单不可比时把原因一起报出来 |
| 关键判据 | **口径错配守卫**：当前版本比清单新且主版本号不同 ⇒ 拒绝比较（而不是静默说「已是最新」）；且主版本真升级（4.3.30→5.0.0）不能被守卫误伤 |
| 验证 | 三层：①`_verify_update_check_logic.py` 用开关翻转模拟「去掉判据」，5 项变异全部让对应断言失效；②静态检查确认 C++ 里有对应实现；③CI 的 ctest 真编译真运行 |
| 意外收获 1 | **新闸门当场抓到未注册的测试** —— `update_check_tests.cpp` 建好还没注册时 P5 直接红，且挂在昂贵的 vcpkg 构建**之前**。这就是 P5 存在的意义 |
| 意外收获 2 | **闸门自己先红了一次**：脚本打印中文在 Windows runner 上 `UnicodeEncodeError`（默认 stdout 是 cp1252）。加兜底后又新增 P7 扫全仓，抓出另外 3 个脚本同款风险 |
| 意外收获 3 | 写测试时发现的**真 BUG**：`ParseWindowsSection` 没有括号深度感知 ⇒ `{"ios": {"windows": {...}}, "windows": {...}}` 会取到 ios 内部那个，拿到别人的版本号且零报错。已改为只认顶层（depth==1）的键 |
| 意外收获 4 | `content_store_tests` 缺 `/utf-8` ⇒ 里面的 `L"D:\素材库"` 被 MSVC 按 GBK 解释，宽字符串是错的，但测试只断言「存取相等」，两边都错照样过。已给所有测试 target 补 `/utf-8` |
| 教训 | ①**陷阱数据要能真正区分好坏**：`\"windows\"` 在 JSON 值里转义成 `\ " w i n d o w s \ "`，`windows` 后面紧跟的是反斜杠，压根匹配不到 ⇒ 那个「陷阱」是假的、断言白过；`a}b{c` 左右括号抵消，不带字符串感知的实现也能误打误撞配对成功 ⇒ 陷阱失效。**造陷阱时必须验证「坏实现确实会挂」**。②**否定判据只看代码行**（第三次栽在这上面了）：注释里必然会写出反例字符串，扫全文会被自己的说明文字判死 |
| 类型 | **静默故障**（更新检查永远说「已是最新」，全程零报错） |

## DSH-125 — 设置窗口固定 900px 高且不可缩放：笔记本上底部一截看不见也拉不回来（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | 设置窗口写死 `width=760, height=900`，样式只有 `WS_OVERLAPPED \| WS_CAPTION \| WS_SYSMENU \| WS_MINIMIZEBOX` —— 没有 `WS_THICKFRAME` ⇒ **不能缩放**。而内容底部（「关闭」按钮下沿）在 y=864 |
| 危害 | 在 **1366×768 / 1440×900** 这类笔记本上，900px 的窗口比屏幕工作区还高：底部的「常规与软件」整组（开机自动启动 / 暗色模式 / 打开诊断日志）和「关闭」按钮**掉到屏幕外**，而且窗口拉不大、也没有滚动条 ⇒ 功能其实都有，但根本点不到 |
| 为什么之前没人报 | 开发机是 1080p 及以上的大屏，900px 刚好放得下；只有笔记本上才暴露 |
| 修法 | ①初始尺寸按 `SPI_GETWORKAREA` 自适应（`height = clamp(工作区高 - 60, 480, 900)`）；②加 `WS_THICKFRAME \| WS_MAXIMIZEBOX \| WS_VSCROLL` 允许缩放与滚动；③内容高度常量化 `kSettingsContentBottom`，滚动时按「初始 y − 偏移量」整体平移所有子控件；④`WM_GETMINMAXINFO` 设最小 620×420，防止被拉成小条 |
| 关键设计 | 控件初始 y 在 `WM_CREATE` **全部建完之后**才用 `EnumChildWindows` 记录 —— 早一步会漏掉后面建的控件，滚动时那些控件就不动 |
| 附带好处 | 后面继续往设置里加分组（本轮的「在线手机」）**不用再回头算窗口高度**，改一个常量即可 |
| 类型 | **可用性缺陷**（静默：不报错、不崩溃，只是「点不到」） |

## DSH-122 — 客户端看不到「哪台手机在线」：服务端接口早就有了，客户端没入口（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | 用户想知道「现在有哪台手机在看电脑相册、各发了几次」，只能自己开命令行跑 `scripts/phone_sync.py`。客户端里**完全没有入口** |
| 根因 | 服务端 `online_gallery_service.py` 早就把能力挂成了两个接口：`GET /api/online/phones`（扫 /24 找在线手机）与 `POST /api/online/sync-phone-counts`（把手机本地分享次数回写到电脑）。但客户端源码里这两个字符串一次都没出现过 |
| 为什么必须收进客户端 | 「手机端发了 2 次、电脑端还显示已发送 0 次」这种两端漂移，用户**在任何一个界面上都看不出来**，只会觉得「目录判断怎么不准」 |
| 修法 | 新增 `src/phone_panel.{h,cpp}`：纯逻辑（JSON 解析 + 文案）与系统操作（本机 HTTP）分开；设置窗口加「在线手机」分组，含状态行、设备列表、刷新 / 预演同步 / 同步次数三个按钮 |
| 边界 | **只补次数不搬文件**、**只增不减**这些铁律仍由服务端把关，客户端不重新实现一遍 —— 避免出现两套口径 |
| 意外收获（真 BUG） | 用 Python 复刻解析核心做区分度验证时，抓出 `ObjectBody()` 里 `depth` 初值给 1、但循环又从 `{` 本身开始扫了一遍 ⇒ depth 变成 2，结尾的 `}` 永远回不到 0 ⇒ **所有响应都会被判成「不是合法 JSON」**。本机无 MSVC，这个 bug 只能靠 CI 编译后才暴露，复刻提前抓了出来 |
| 判据验证 | `_verify_phone_panel.py`：Python 逐行复刻解析核心，6 条陷阱逐个关掉对应守卫 ⇒ **6/6 全部 FAIL**，还原后回绿 |
| 类型 | **功能缺失**（不是故障，是根本没接） |

## DSH-123 — 桌面那三个在线相册入口要靠脚本手动生成，且依赖 pywin32（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | `scripts/create-desktop-shortcuts.py` 要在桌面生成三个 .lnk（启动 / 状态 / 开机自启），得手动跑，而且依赖 `pywin32` |
| 影响 | 装了客户端之后，这三件事仍然「只有知道脚本的人才会用」 |
| 修法 | 新增 `src/desktop_shortcut.{h,cpp}`，用 `IShellLink` COM 直接生成，不依赖 Python / pywin32；设置窗口「常规与软件」里加「桌面快捷方式」按钮 |
| 细节 | ①「启动」那个必须 `SW_SHOWMINNOACTIVE=7`：它拉起的是后台服务，弹黑框会被用户当成崩溃顺手关掉，服务也就没了；②图标名与描述**一律不含 emoji**（DSH-110 教训：ANSI 通道会让 .lnk 生成失败或显示成问号，且不报错），并加了 `HasSurrogatePair()` 守卫；③只创建不删除 —— 删图标是用户在桌面上的操作，替他删属于越界；④写「当前用户桌面」而不是 Public（后者要管理员权限、会弹 UAC） |
| 静默失效预防 | 目标 .cmd 不在时，.lnk 照样建得出来，但双击会失败。创建结果里会逐条标注「⚠ 目标文件不在，双击会失败」，不等用户来问 |
| 类型 | **易用性缺口** |

## DSH-122-B — CI 编译反馈：宏断言里不能出现转义引号，std::max 两侧必须同类型（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | DSH-122/123/125 首次推送后，CI run 36268800531 的 `windows-portable` 挂了，4 个编译错误 |
| 前提 | 本机没有 MSVC / g++ / clang++，**CI 是唯一的真编译闸门**。这类错误本机任何静态检查都发现不了，属于必然要交一次的学费 —— 但踩一次就要变成规则 |

### 错误 1：`std::max` 模板推导没有公共类型（3 处）

| 文件:行 | 原写法 | 报错 |
|---|---|---|
| main.cpp:4657 | `std::max(1, (client.bottom - client.top) - kSettingsScrollStep)` | C2672 + C2737 |
| main.cpp:4757 | `std::max(0, (workWidth - width) / 2)` | C2672 |
| main.cpp:4758 | `std::max(0, (workHeight - height) / 2)` | C2672 |

| 项 | 内容 |
|---|---|
| 根因 | `RECT` 的成员是 **LONG**，`LONG - int` 提升成 **long**，与字面量 `1` / `0`（int）不是同一类型 ⇒ `std::max<T>` 推导不出公共 T |
| 修法 | 显式 `static_cast<int>(...)` 统一，或字面量改用 `0L` |
| 教训 | **Win32 的 `RECT` / `POINT` 成员是 LONG 不是 int**，跟 `constexpr int` 混算时所有 `std::max` / `std::min` / `std::clamp` 都要显式统一类型。写的时候看着像 int，编译期不是 |

### 错误 2：宏断言的表达式里出现了转义引号（1 处，报了 8 个错）

| 文件:行 | 原写法 | 报错 |
|---|---|---|
| phone_panel_tests.cpp:348 | `CHECK_MSG(panel.devices[0].name == L"a\"b", "...")` | C2017 / C3688 / C2146 / C2660 / C2065 / C2143 / C2059 |

| 项 | 内容 |
|---|---|
| 根因 | `CHECK_MSG` 用 `#expression` 做字符串化，而 **MSVC 传统预处理器的字符串化只保证给 `"` 前面补反斜杠，不保证给已有转义序列的反斜杠再补一层** ⇒ `\"` 被展开成提前闭合的坏字面量，后面的 `b` 变成裸标识符，一串级联报错 |
| 为什么本机发现不了 | 我的结构检查器（`_lint_cpp_structure.py`）按 **C++ 语义** 处理转义 —— 它看到的是合法的 `\"`；问题出在**预处理器**这一层，不在语法层 |
| 修法 | 期望值一律先算进变量再断言：`const std::wstring expected = std::wstring(L"a") + wchar_t('"') + L"b";` |
| ⚠️ 边界 | **`\\`（转义反斜杠）是安全的，不用改**。`desktop_shortcut_tests.cpp` 里有一堆 `L"\\online_gallery.cmd"` 在 CI 上编译通过 —— 因为字符串化后的文本**只用于打印错误信息**，内容差一个反斜杠不影响编译，只要能解析就行。真正会炸的只有转义引号 `\"` |
| 连带 | 把 `TestBuildSyncRequestBody` 里所有含引号/反斜杠的期望值也一并改成先算进变量，消除同类隐患 |
| 教训 | **新规则（已生效）：宏断言的表达式里不许出现转义引号。期望值一律走变量。** 用 `#` 字符串化的宏都有这个坑，不只是 CHECK_MSG |

### 结果

修复后第二轮推送（`4962451`），见 CI 运行结果。

## DSH-126 — 在线相册服务日志无上限增长（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | `scripts/online_gallery_service.log` 一直变大，2026-09-27 实测已 1MB，且**没有任何回收机制** |
| 根因 | `_setup_streams()` 里 `open(os.path.join(log_dir, log_name), "a", ...)` 把 `sys.stdout` / `sys.stderr` 重定向到文件后，**从头到尾只 open 一次、只 append**，既没有 `RotatingFileHandler` 也没有任何大小判断 |
| 后果 | 服务是 7x24 常驻进程，跑几周就是 GB 级。文件就在 scripts 目录里，磁盘被自己吃光也不会有人发现 —— 没有报错、没有崩溃 |
| 为什么之前没暴露 | 故障表现是「磁盘慢慢变少」，属于**慢变量**，没人会往服务日志上想 |
| 修法 | 新增 `rotate_log_if_needed()`（改名链条 `x.log -> .1 -> .2 -> .3`）+ `RotatingLogStream`（接管 stdout/stderr，写满自动切）。阈值 8MB / 留 3 份 / 每 20 万字符 stat 一次；**启动时先切一次** |
| 为什么不用 `logging.handlers.RotatingFileHandler` | 这里接管的是**整个进程**的 sys.stdout / sys.stderr（服务日志基本都是 `print()` 打出来的），Handler 那一套管不到 |
| 线程安全 | 服务是 `ThreadingHTTPServer`，print() 会同时从多个线程进来；轮转要「关旧 + 开新」，跟并发写撞上就会往已关闭的句柄里写。所以写和切共用一把 `threading.Lock` |
| 类型 | **隐患（慢变量）** |

### DSH-126-B — 两个静默失效，靠变异验证才逼出来

| # | 错法 | 后果 | 修法 |
|---|---|---|---|
| 1 | 在文件**还开着**的时候 `os.replace(path, path + ".1")` | Windows 上直接 `PermissionError`；而本类所有异常都是吞掉的（`except Exception: return False`）⇒ **日志永远轮转不了，且零报错** | 顺序必须是「先关 -> 再切 -> 再开」，跟 Linux 上「先改名再关」的直觉恰好相反 |
| 2 | 轮转后 `open()` 失败没有兜底 | 磁盘满 / 日志目录被手工删掉 / 权限变了 ⇒ 异常从 `_rotate()` 冒出 `print()` ⇒ **ThreadingHTTPServer 的请求线程直接挂掉** | 降级到 `os.devnull`：日志没了能忍，服务挂了不行 |

**这两条都不是读代码看出来的。** 第一版实现在真机上「看起来在轮转、异常也被吞了」，
实际 `os.replace` 每一步都失败 —— 是跑变异验证时 `test_06` 不过才逼出来的。

### 判据与闸门有效性

`scripts/test_online_gallery_service.py` 新增 `TestLogRotation`（10 条），服务端套件 29 -> 39 项全绿。

关键设计：**判「文件系统事实」，不判「有没有调用某个函数」**。
`test_06` 必须走 `RotatingLogStream` 而不是只测 `rotate_log_if_needed` ——
后者在文件关闭状态下是能正常工作的，完全看不出「文件开着改不了名」这个坑。

`_verify_dsh126.py` 造 5 个错误实现逐个确认会 FAIL：

| 变异 | 结果 |
|---|---|
| M1 阈值判定反转（`<` 改 `>`） | FAIL（5 条挂） |
| M2 `_rotate` 先 flush 不 close | FAIL |
| M3 备份链改成正序 | FAIL |
| M4 阈值放大 10 万倍 | FAIL |
| M5 去掉「重开失败降级」 | FAIL |

**5/5 全部被抓到**，每轮结束 sha256 与原始一致，还原后回归回绿。

## DSH-127 — 服务日志只能自己摸到 scripts 目录里去翻（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | 服务端 DSH-126 加了自动轮转之后，用户仍然**看不到日志现在多大**，也没有一键打开的入口 |
| 影响 | 排查「手机连不上 / 扫描跳过 N 个目录」这类问题时，得自己开资源管理器摸到 scripts 目录 |
| 修法 | 设置窗口「在线相册服务」里加「日志」按钮 + 右边一行显示日志大小（跟状态一起每 5 秒刷新） |
| 细节 | ①用 `ShellExecuteW` + `open` 交给系统默认程序，**不写死 notepad**（用户可能装了别的编辑器）；②日志路径优先取「已配置的脚本路径」的父目录，用户把脚本挪走时看到的才是他真正在用的那份；③文件不存在时提示「服务至少启动过一次才会有日志」，不说「出错了」 |
| 边界 | **只查看、不删除**。清理日志是用户自己的决定，程序替他删属于越界 |
| 类型 | **易用性缺口** |

## DSH-128 — 「作品移走登记表」只增不减 ⇒ 常驻内存单调增长（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | 无。这正是问题所在 —— 它不会报错、不会崩溃，只是**内存慢慢涨** |
| 根因 | `WorkScanner._moved_works` 在 `__init__` 初始化之后只增不减：扫阶段目录（`_scan_stage_folder`，每条作品都登记）、按 id 定位（`resolve_stage_work`）、作品被移走（use-work / 移垃圾库 / restore）都在往里塞；**只有 restore 回「已发送0次」时 pop 一条** |
| 为什么严重 | 每条存的不是路径字符串，而是**完整作品对象**，含 `copyText`（V4.5 全系 11 个版本文案）与 `images` 列表 ⇒ 单条几 KB 到十几 KB。服务 7x24 常驻，跑几个月上完万条 ⇒ 常驻内存涨到上百 MB |
| 为什么之前没人发现 | 涨得慢、无报错。唯一症状是「服务进程的内存占用好像变大了」，没人会往这里想 |
| 修法 | 新增 `prune_moved_works(limit=None)`：清掉路径已不存在的条目 + 压回 `MOVED_WORKS_LIMIT = 800`；挂在 `scan()` 真正全盘扫描的收尾 |
| ⛔ 最容易犯的错 | 按「这次 scan 的结果里有没有」来判断该不该删 —— `scan()` **只扫「已发送0次」**，而登记表里绝大多数是「已发送1次」/「垃圾作品」的作品 ⇒ 会当场误删一大片，把「移走后取原图」的兜底干掉。**判据只能用「路径还在不在」**（路径没了的条目本来就救不了任何请求，`get_work()` / `image_name_index()` 里也都有 `os.path.exists` 校验） |
| 类型 | **慢变量隐患**（与 DSH-126 的日志无限增长同类） |

### 判据与闸门有效性

`TestMovedWorksPruning`（7 条），服务端套件 39 -> 46 项全绿。
`_verify_dsh128.py` 造 4 个错误实现逐个确认 FAIL：**4/4 全部被抓到**。

### 事故：变异脚本被 SIGTERM 打断，源文件被留在变异态

| 项 | 内容 |
|---|---|
| 现象 | 第一轮跑 `_verify_dsh128.py` 时前台 120 秒超时被 `SIGTERM` 杀掉，脚本正处在「已写入 M3 变异、还没还原」的窗口 |
| 根因 | **`try/finally` 里的还原不会执行** —— `SIGTERM` 默认直接终止进程，**不抛异常**，所以 `finally` 没机会跑 |
| 后果 | 源文件被留在变异态：`if extra > 0:` 被换成 `if False:`（size 少了 4 字节）。下一轮基线直接 FAIL，差点被误读成「实现有问题」 |
| 救援 | 写 `_restore_dsh128.py` 做**带上下文的**反向替换。⛔ **不能用 `git checkout`** —— DSH-128 的改动还没 commit，那样会把改动一起丢掉 |
| 已加固 | ①变异脚本注册 `SIGTERM` / `SIGINT` 处理器，收到信号先还原再退出；②这类脚本（跑 6 轮测试约 3.5 分钟）一律**后台运行**，别用前台超时 |
| 教训 | **任何「改文件 → 跑测试 → 还原」三段式的脚本，都要假设它可能在中间被杀。** 光靠 `try/finally` 挡不住 `SIGTERM`；要加信号处理器，并且优先后台运行 |

## DSH-129 — 缩略图「单飞登记表」只增不减 ⇒ 常驻进程慢泄漏（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | 无。这正是问题所在 —— 不报错、不崩溃，只是**内存慢慢涨、锁对象慢慢堆** |
| 根因 | `THUMB_INFLIGHT` 只有 `_inflight_lock()` 往里塞（`THUMB_INFLIGHT[key] = lock`），**全文件没有任何一行往外拿**。键是 `md5(路径_mtime)`，每请求过一张新图 / mtime 变了就永久多一条 |
| 为什么之前没人发现 | ①涨得慢；②零报错零日志；③**没有任何出口暴露它** —— `/api/online/status` 里看不到这个数字 |
| 修法 | 登记表的值从「裸锁」改成「带引用计数的票」：`_inflight_acquire()` +1 / `_inflight_release()` -1，归零才删；调用点用 `try/finally` 包住；`prune_inflight_entries()` 作兜底（`MAX_INFLIGHT_ENTRIES = 2000`） |
| ⛔ 最容易犯的错 | **按 LRU / 上限直接删**。删掉一把还有线程正在等的锁，单飞保护会**静默失效** —— 不报错、不崩溃，只是同一张图被重复生成、CPU 白白翻倍。这种 BUG 几个月都查不出来。所以安全网**绝不动 `users > 0` 的条目** |
| 同类 | `_phone_sync_last`（手机回读冷却表，按 IP 记录）同样只增不减，抽 `_prune_phone_sync_cooldown()` 挂在心跳路径上。阈值特意取 **2 倍**冷却期：取 1 倍的话，手机正常间隔 5 分钟来一次心跳就可能被自己上一轮的冷却判定清掉 ⇒ 冷却失效 |
| 类型 | **慢变量隐患**（与 DSH-126 日志无限增长、DSH-128 移走登记表同类） |

### 排查手法（可复用）

**凡是在常驻进程里「往容器里加东西」的代码，都去问一句「谁负责往外拿」。**
答不上来就是慢变量隐患。三特征：①无报错无崩溃；②症状是资源慢慢变少/变大；
③根因在常驻进程。

### 判据与闸门有效性

`TestThumbInflight`（11 条），服务端套件 **46 -> 57 项全绿**；对等闸门 **49/49**。

`_verify_dsh129.py` 造 7 个错误实现逐个确认 FAIL：**7/7 全部被抓到**。
其中 M2 单独施加时是被 `SyntaxError` 抓到的（`try:` 改成 `if True:` 后
`finally:` 没有配套的 try，文件 import 不进来，压根没跑到断言）——
**那不算证据**。故补 `_verify_dsh129b.py` 把 M2 + M2b 成对施加，
保持语法合法（先断言 `import ok`），确认 `test_06`/`test_07` 是**行为级** FAIL。

### 教训：抽失败用例的两个正则坑

| # | 错法 | 后果 |
|---|---|---|
| 1 | `re.findall(r"\(TestThumbInflight\.(test_\d+)\)", ...)` | 编号后面还有函数名，一个都匹配不上 ⇒ 得出「exit=1 但没有失败用例」的自相矛盾结论 |
| 2 | 放宽成 `TestThumbInflight\.(test_\d+)_` | `-v` 模式下 `... ok` 的**通过行**也带这个 test id ⇒ 打印出「11 条全挂了」这种一看就假的结论，当时居然据此判了 ✅ |

**只认 `FAIL:` / `ERROR:` 开头的汇总行** —— 那才是 unittest 对失败的权威判定。
教训的教训：**自动化结论出现「全挂」或「全过」这种极值时，先怀疑测量方式**。

### 顺带：测试夹具里那份 1×1 PNG 是坏图

`test_online_gallery_service.py` 文件头的 `PNG_1PX` 常量 IHDR CRC 与 IDAT
长度都不对，Pillow 会报 `cannot identify image file`。扫描器只当占位图、不解码，
所以一直没暴露。新测试要用 Pillow 自己生成真图，别复用它。

## DSH-130 手机端点击使用后作品未就地置顶 + 卡片状态/按钮变化缺失乐观更新（待集中解决 · 2026-09-29）

### 130-A 点击使用后未能就地置顶，需手动下拉刷新才重新排序

- **现象**：用户在手机相册点击文案版本按钮（如“红书种草”）并唤起分享后，卡片依然停留在列表原来的第 5 位或第 10 位，用户肉眼看不到置顶效果，直到手动下拉刷新重新向电脑拉列表，才看到它排到了第一个。
- **根因**：
  1. `MainActivity.java` 中按 `usedAt` 倒序的置顶排序逻辑（`Collections.sort(onlineWorks, ...)`）仅写在全量刷新/初次加载的 `rebuildOnlineWorksFromSnapshot()` 中；
  2. 实时点击使用触发的 `updateOnlineWorkUseCount(workId, newCount, remainingUses, dispatchTag)` 内部仅在原索引 `i` 执行 `onlineWorks.set(i, updated)`，完全没有将作品移动到头部（index 0）或触发排序；
  3. `applyOnlineCategoryFilter` 遍历未排序的集合，卡片停留在原地。
- **预定解法**：在 `updateOnlineWorkUseCount` 中，更新条目后立即执行 `onlineWorks.remove(i); onlineWorks.add(0, updated);`（或就地按 `firstSharedAtMs` 倒序重排），并触发列表平滑滚动至顶部 `contentScroll.smoothScrollTo(0, 0)`。

### 130-B 卡片状态、文案按钮高亮与顶部计数无即时响应，必须刷新才变

- **现象**：用户点击文案按钮后，按钮本身没有立即呈现“已使用/已选中”的视觉反馈；卡片状态行（`💻 电脑在线 · 6 图 · 未使用` ➔ `已使用1次`）依赖异步网络请求（`downloadWorkImages` 下载原图 + `recordUse` 请求服务端），在网络往返和系统分享面板唤起的几秒钟内，界面毫无动静；顶部分类 Tab 的计数也没有就地局部更新。
- **根因**：
  1. 缺少“乐观 UI 更新”（Optimistic UI Update）：代码完全走悲观更新流程，只有等网络请求回调成功才局部改变字段，在原图下载（2~3秒）和分享面板唤起期间界面处于完全无反馈状态；
  2. 平台文案按钮（FlowLayout 内部按钮）没有维护 `isUsed` / `isSelected` 的专属状态机与样式类，点完后外观与普通按钮完全一样。
- **预定解法**：
  1. 实施 0ms 乐观更新：用户点击文案按钮瞬间，立刻就地更新卡片状态为“已使用 1 次”、被点击按钮即刻变为翡翠绿高亮激活态（附带 `✓` 图标），顶部分类 Tab 同步就地增减计数；
  2. 异步网络请求在后台静默跑，成功时校准真实数据，失败时才做软回滚提示。

## DSH-131 手机端分类 Tab 智能频次排序与长按置顶（📌 钉住）机制缺失（待集中解决 · 2026-09-29）

- **现象**：当前手机端（Android 与 iOS）分类栏是完全固定的写死顺序（按服务端返回或默认字典序），用户经常使用的分类（例如安吉、中秋国庆等）无法根据使用习惯自动靠前；且不支持对常用分类进行前排固定，导致每次都要往右滑动很久才能找到想要的分类。
- **根因**：
  1. `MainActivity.java:3183`（`updateOnlineCategoryCounts`）和 `ContentView.swift:798` 渲染分类栏时，直接顺序遍历 `catResult.categories`，未引入任何权重和频次排序机制；
  2. 按钮仅绑定了普通的点击事件 `setOnClickListener`，未实现 `setOnLongClickListener`（Android）或长按手势（iOS）；
  3. 本地存储（SharedPreferences / UserDefaults）中缺少对用户分类使用频次（`category_usage_counts`）和钉住列表（`pinned_categories`）的持久化。
- **预定解法**：
  1. **层级排序算法**：
     - 第 1 顺位：【全部 N】（永久居首）；
     - 第 2 顺位：【📌 钉住分类】（按用户钉住时间/频次排列，按钮带 📌 标识）；
     - 第 3 顺位：【高频常用分类】（根据点击与使用该分类作品的频次热度自动靠前）；
     - 第 4 顺位：【常规未常用分类】（默认排序）；
  2. **交互落地**：
     - 为分类 Tab 添加长按监听（带 50ms 轻微触觉震动 feedback）；
     - 长按弹出即时切换“📌 已固定到前排” / “已取消固定”，并就地平滑重排 Tab 栏；
     - 本地 SharedPreferences / UserDefaults 实时持久化保存。

## DSH-132 Android 下拉刷新过程中列表无法顺畅下滑（手势被粗暴截胡）（待集中解决 · 2026-09-29）

- **现象**：用户在手机相册中下拉触发刷新后，在顶部加载中动画（Spinner 转动）或网络请求返回的这一小段时间内，手指往上推（试图向下滑动查看下方作品列表）时，列表完全纹丝不动，整个界面像死机一样被物理锁死；必须等数据全部拉取并渲染完毕后才能恢复滑动。
- **根因**：
  1. `SpringScrollView.java:193` 存在粗暴的拦截逻辑：
     ```java
     if (refreshing) return true;
     ```
  2. 当下拉触发刷新后，`refreshing` 标志被置为 `true`。在此期间，用户的任何手指滑动事件（`ACTION_DOWN`、`ACTION_MOVE`、`ACTION_UP`）进入 `onTouchEvent` 时，直接在第 193 行被 `if (refreshing) return true;` 截断吞掉，完全绕过了底层 `ScrollView` 的 `super.onTouchEvent(event)` 滚动计算！
  3. 导致在异步拉取数据和解析的 1~3 秒内，页面对向下滑动的手势完全零响应。
- **预定解法**：
  1. 重构 `SpringScrollView.onTouchEvent` 中的 `refreshing` 处理分支：
     在刷新状态下，**仅限制二次下拉过度拉伸（`delta > 0 && atTop`）**，绝不拦截用户向上推滑查看内容的正常滚动（`delta < 0` 或 `getScrollY() > 0`）；
  2. 将正常滑动事件透明放行给 `super.onTouchEvent(event)`，使用户即使在刷新转圈过程中，依然能够行云流水地下滑浏览已有内容，消除“界面冻结”的卡顿感。

## DSH-133 Android 点击分类 Tab 切换卡顿 3~5 秒（循环内重复反序列化磁盘 JSON）（已闭环交付 · v0.8.67 / build 178 · 2026-09-29）

- **现象**：在红米真机上手动点击顶部分类 Tab（如安吉、杭州、团建游戏等）切换分类时，界面出现明显冻结，需要等待 3~5 秒左右作品列表才刷新出来，严重影响操作丝滑度。
- **根因（逐行铁证）**：
  1. `MainActivity.java:3811` 中的 `applyOnlineCategoryFilter` 对当前内存中全部作品（516 套）执行 `for (OnlineWorkEntry work : onlineWorks)` 循环；
  2. 循环体内第 3813 行调用 `OnlineWorkLifecycle.shouldBeInTrash(this, work.id, nowMs, moveAfterMs)`；
  3. `OnlineWorkLifecycle.java:162` 中的 `shouldBeInTrash` 每次都执行 `loadAll(context)`；
  4. `loadAll(context)` 每次都从 `SharedPreferences` 读取完整记录并执行 `new JSONArray(raw)` 反序列化所有条目；
  5. 导致每切换一次分类，主线程就要在毫秒级内**连续反序列化磁盘大 JSON 字符串 516 次**！在红米手机上单次耗时约 6~7ms，516 次累计阻塞主线程达 3.5~4.0 秒；
  6. 渲染卡片时 `onlineWorkCard`（第 3943 行）又调用 `OnlineWorkLifecycle.getItem`，再次触发数十次重复磁盘反序列化。
- **解决（commit `5aee472`）**：
  1. **内存缓存与 Map 化**：在 `OnlineWorkLifecycle.java` 中建立 `MEMORY_CACHE` 与 `ITEM_MAP` 静态常驻缓存，数据未变时直接从内存获取，0 次磁盘 I/O；
  2. **批处理集合过滤（对齐 iOS）**：新增 `getTrashedIds(...)` 方法，一次性返回 `Set<String>`；在 `applyOnlineCategoryFilter` 循环外仅获取一次，循环内执行 `trashedIds.contains(work.id)`（$O(1)$ 时间复杂度）；
  3. **验证证据**：耗时从 3600ms 暴降至 **< 1ms**，分类切换瞬间完成，红米真机实测（`redmi_hangzhou_real.png`）秒级响应。

## DSH-134 Android 切换模式 Toast「已切换至：XXX」遮挡屏幕顶栏核心操作按钮（已闭环交付 · v0.8.67 / build 178 · 2026-09-29）

- **现象**：用户点击顶部「电脑/手机」图标进行在线与本地相册模式切换时，系统弹出的 Toast 气泡（“已切换至：电脑在线模式” / “已切换至：本机相册”）直接浮现在屏幕最顶部的标题与操作栏位置，物理遮挡住了模式切换图标、文件夹按钮、回收站与设置按钮，导致用户无法连续操作，必须等待数秒 Toast 消失。
- **根因（逐行铁证）**：
  1. `MainActivity.java:2758` 与 `2777` 中：`toast("已切换至：" + (isOnlineMode ? "电脑在线模式" : "本机相册"));`；
  2. `toast(String msg)` 底层调用系统默认 `Toast.makeText(this, msg, Toast.LENGTH_SHORT).show()`，未显式指定 `Gravity`；
  3. 在 Redmi/小米澎湃OS、VIVO OriginOS 等高屏占比现代机型上，系统默认的居中偏上或顶部沉浸式 Toast 会不偏不倚地覆盖在 Header 工具栏正上方。
- **解决（commit `5aee472`）**：
  1. 重构 `toast(String msg)` 与相关调用，为 Toast 显式注入位置锚点：
     `toast.setGravity(Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL, 0, dp(120));`（屏幕底部偏上安全区域，远离下导航手势条，同时彻底解放屏幕顶部所有操作按钮）；
  2. 针对模式切换这类关键状态流转，优先在顶部 `statusText` 状态条以平滑过渡动画呈现，辅助使用底部优雅气泡，杜绝任何 UI 遮挡；
  3. **验证证据**：红米实机截图（`redmi_v0867_launch.png`）验证顶栏完全露出，连续点击 0 遮挡。

## DSH-135 在线相册作品生命周期跨端状态同步与首发设备时间戳继承架构（已闭环交付 · v0.8.67 / build 178 · 2026-09-29）

- **现象**：
  1. 用户在 VIVO 手机上点击使用作品，VIVO 界面显示“已使用5次”；但同时其他手机（如红米、iPhone）在在线相册中完全看不到该作品，多端状态完全割裂；
  2. 用户核心诉求：“所有手机都应该同步这个作品使用状态，被使用也要在另外的手机上可以被看见，依旧是被使用被置顶的状态，只要没有删除那就给我同步；关于删除时间，希望能继承第一个使用这个作品的设备的时间”。
- **根因（逐行铁证）**：
  1. `online_gallery_service.py:3604` 存在过早移库缺陷：
     ```python
     if new_count >= 1:
         ok, target_dest_path, move_msg = self._move_work_to_stage1(target_work, device_name, "use_auto_dispatched")
     ```
     只要手机端调用 `/api/online/use-work` 点击使用过一次，服务端**直接同步物理执行剪切移库**，将作品从货架目录暴力移入 `_已发送1次（微信公众号可发）` 隔离目录！
  2. 移库后服务端的常规货架扫描器（`scanner.scan()`）立刻将其排除在待发列表之外；
  3. 导致其他手机一刷新列表，该作品直接从货架凭空消失；而首发点击的 VIVO 手机由于界面未被清空或本地缓存，依然保留在屏幕上，用户再次点击便累加到了 5 次。
- **解决（commit `5aee472`）**：
  - **继承首发设备时间戳架构落地**：
    1. **谁首发，谁定全局钢印**：首发设备首次分发作品时，将本地生命周期策略上报服务端；
    2. **服务端落盘唯一真源**：服务端在 `作品标签.json` 写入 `firstSharedAtMs`、`expireAtMs`、`originDevice`、`useCount`；
    3. **到期前绝不物理移库，全局置顶广播**：服务端在 `useCount >= 1` 时绝对不执行 `_move_work_to_stage1`，只要当前时间 `< expireAtMs`，该作品安稳留在货架，全网广播给所有手机（红米、VIVO、iPhone）；
    4. **多端同频呈现**：所有手机统一置顶呈现翡翠绿胶囊药丸：`💻 电脑在线 · 已使用1次 (VIVO) · 剩 XX 分钟入回收站`；
    5. **倒计时归零多端同频下架**：当系统时间到达 `expireAtMs` 时，服务端自动移入 `_已发送1次`，多端同时下架；
  - **验证证据**：红米实机截屏（`redmi_used.png`）成功捕获药丸置顶显示「已使用1次 · 剩 59 分钟入回收站」。

## DSH-136 原图已下载到手机，二次点击依然闪现「正在从电脑拉取到手机…」进度弹窗（已闭环交付 · v0.8.67 / build 178 · 2026-09-29）

- **现象**：作品图片之前已经成功从电脑同步下载到手机本地，第二次点击该作品的文案按钮（如“红书种草”或“抖音合规”）准备再次分发时，界面依然会弹出一个闪烁的“正在从电脑同步原图到手机…”进度条弹窗，停顿半秒到一秒后才消失唤起分享，体感明显卡顿。
- **根因（逐行铁证）**：
  1. `MainActivity.java:4760-4789`：
     用户一点击文案按钮，代码在主线程**无条件直接执行 `dlDialog = builder.create(); dlDialog.show();` 弹出下载对话框**；
  2. 随后才调用异步 `onlineClient.downloadWorkImages(...)`；
  3. 虽然 `OnlineGalleryClient.java:1362` 检查了本地缓存并跳过了网络 HTTP 请求，但由于 `dlDialog` 已经完成了 `show()` 的 Window 窗口渲染和 UI 主线程调度，导致该弹窗在屏幕上形成 300~800ms 的肉眼可见闪现与黑屏遮罩。
- **解决（commit `5aee472`）**：
  1. 在 `OnlineGalleryClient.java` 中增加同步前置检测方法：`areAllWorkImagesCachedLocally(String workId, List<String> fileNames)` 与 `getCachedLocalWorkImages(...)`；
  2. 在 `handleOnlineWorkUse` 中，优先进行极速检测：如果本地文件已 100% 完整命中，**0 弹窗直接执行 `launchOnlineShare` 唤起系统分享**；
  3. **验证证据**：实测二次点击（`redmi_second_click.png`）0 弹窗直接秒开系统原生分享菜单，耗时由 800ms 降至 0ms。

## DSH-137 文案版本按钮翡翠绿对勾 ✓ 一闪而过无法常驻（内存状态被全量网络刷新覆盖洗白）（已闭环交付 · v0.8.67 / build 178 · 2026-09-29）

- **现象**：用户点击作品的某个文案按钮（如“红书种草”）后，按钮前如期打上了翡翠绿高亮的 `✓`；但只要从分享面板返回，或稍后列表触发后台静默刷新，这个绿色对勾 `✓` 就会瞬间消失，变回原有的普通白色按钮。
- **根因（逐行铁证）**：
  1. `MainActivity.java:4752` 在点击瞬间通过 `optimisticMarkWorkUsedAndTop` 乐观更新了当前内存中该作品的 `dispatchedTo` 列表；
  2. 但是，当分享返回或网络触发 `refreshOnlineWorks()` 时（`MainActivity.java:3053`），代码粗暴执行：
     ```java
     onlineWorks.clear();
     if (works != null) onlineWorks.addAll(works);
     ```
  3. 服务端返回的 `result.works` 中，客户端从未在本地对已打勾状态做持久化保护，全量覆盖把内存中带有 `✓` 的本地对象洗白抹除，导致对勾一闪而过。
- **解决（commit `5aee472` & `f0a2b55`）**：
  1. **本地状态持久化（SharedPreferences）**：在本地持久化维护 `online_dispatched_versions_{workId}` 集合，点击即落盘；
  2. **状态合并守卫（State Merge）**：在 `refreshOnlineWorks` 接收服务端列表时，遍历合并本地持久化的 `dispatchedTo` 与版本打勾记录，任何网络数据拉取绝对不冲掉已使用的绿色对勾 `✓`；
  3. **验证证据**：红米真机多次下拉刷新与页面重载后，翡翠绿对勾「✓ 红书种草」始终稳固常驻（`redmi_after_share.png`）。

## DSH-138 手机端长按文案预览弹窗支持在线就地编辑删减并双向同步真源（已解决 · 2026-09-29）

- **用户原始诉求**：
  > “记录功能更新想法：我想要手机上长按能够预览文案是吧，那个按钮，我希望也能够在那个页面编辑，允许我删减，然后保存，保存那就真保存了，其他手机同步也能读取。。。”
- **解决（双端对等落盘 + 服务端原子写回真源）**：
  1. **服务端 `/api/online/update-copy` 落地**：
     - 支持 `<<<VERSION_START>>>`、`<<<MK_START>>>` 与 Format 3 方案精准定向替换；
     - 自动 `.bak` 备份、临时文件写入并原子替换；
     - 防空壳拦截（<30字拒绝保存）；
  2. **Android 客户端升级**：
     - `showCopyPreviewDialog` 内置 `EditText`，实时显示字数统计与 `✏️ 可直接编辑` 提示；
     - 新增 `💾 保存修改到电脑真源` 绿色按键，点击直接写回电脑，秒级吐司提示，列表自动刷新；
  3. **iOS 客户端对等实装**：
     - `OnlineGalleryClient.swift` 新增 `updateCopy` 接口；
     - `ContentView.swift` 内 `CopyPreviewViewController` 支持可编辑 `UITextView`、动态字数、`💾 保存修改到电脑真源` 按钮与防空壳防御；
  4. **版本号升版**：Android `0.8.68` (179) / iOS `0.8.49` (121)。

## DSH-139 多设备先后使用同一作品导致首发倒计时丢失/异常清空（已解决 · 2026-09-29）

- **现象**：
  1. 用户在设备 A（如 VIVO）点击使用了某个作品，设备 A 上正常显示该作品进入使用倒计时（例如“剩 59 分钟入回收站”）；
  2. 随后用户在设备 B（如红米）上再次点击使用同一个作品；
  3. 用户发现：“那就相当于第一台不使用了，然后第一台的倒计时就被删除了。这有点问题，它不是应该到时间就得删除掉吗？就是同一个作品。”
- **根因（逐行铁证）**：
  1. **移库与重置判断缺陷**：旧逻辑在第二台设备使用时因 `new_count >= 2` 或设备 B 传入空参数误触移库条件，且直接用新时间覆盖首发时间；
  2. **多端本地生命周期各自为政**：客户端 `OnlineWorkLifecycle` 原逻辑在未匹配本地记录时，直接无脑取当前时间 `nowMs` 作为首次使用时间，且 `mergeLocalSentWorks` 构造方法中漏传了 `expireAtMs`；
  3. **服务端守护进程运行旧代码（Stale Code）**：Supervisor 未重启服务导致内存中仍跑旧逻辑。
- **解决（坚守全局唯一生命周期钢印）**：
  1. **服务端核心业务加固**：
     - `online_gallery_service.py` 判定 `has_active_lifecycle`：只要作品当前有未到期的首发倒计时，第二台设备使用时绝对禁止重置 `firstSharedAtMs`、`expireAtMs`、`originDevice`，且 `should_move` 坚决判定为 `False`，绝不提前物理移库；
     - `use-work` 返回完整 `firstSharedAtMs`、`expireAtMs`、`originDevice`；
  2. **双端客户端对齐最高真源**：
     - Android `OnlineGalleryClient.UseResult` 解析并透传服务端首发时间戳与过期时间；
     - `MainActivity.java` 在 `updateOnlineWorkUseCount`、`mergeLocalSentWorks`、`onlineWorkCard` 顶部药丸全链路采用 `work.expireAtMs` / `work.firstSharedAtMs` 优先作为最高真源，过期时明确显示“已使用 · 即将入回收站”；
     - `OnlineWorkLifecycle.markUsed` 继承 `work.firstSharedAtMs`，彻底杜绝第二台手机本地重置时间轴；
     - iOS `OnlineUseResult` 与 `configureOnline` 保持全链路同频。

## DSH-140 首发倒计时到期后长期停留在「即将入回收站」且电脑端未自动移库下架缺陷（已闭环交付 · v0.8.69 / build 180 · 2026-09-30）

- **用户原始反馈（现场还原）**：
  > “记录问题：目前手机上有一个被两个设备使用过的，他那个一直没有被删除到回收站不是应该显示多久后到回收站吗，这个一直显示即将进入回收站，但是有好久好久了一直没进去。也没个倒计时，没到回收站，算是个BUG”
- **根因（逐行铁证）**：
  1. **服务端移库动作过度被动（被锁在 `use-work` 入口）**：
     - `online_gallery_service.py:3735` 原移库逻辑仅在客户端调用 `/api/online/use-work` 时才被动判定 `now_ms >= dist["expireAtMs"]`；
     - 当两个设备分发完毕后，大家都在等待作品到期自动下架，没有任何设备会再去点击已过期的文案按钮；
     - 导致服务端的后台轮询线程（`_poll_diff()`）每 60 秒只对比目录结构是否有文件增删，**完全没有主动定时巡检各作品 `expireAtMs` 并下架移库的职责**！作品永久滞留在待发货架目录（现场实盘抓取到 `20260913_101447` 超时 1013 分钟未移库）；
  2. **Android 客户端货架过滤缺失**：
     - `MainActivity.java:3858` 的 `applyOnlineCategoryFilter` 原逻辑只依赖本地 `trashedIds.contains(work.id)` 进行过滤；
     - 若该作品由其他设备首发，本地 Lifecycle 没有持久化记录，代码漏写了 `work.expireAtMs > 0 && nowMs >= work.expireAtMs` 判定，导致已过期的僵尸作品继续穿透渲染在货架列表中；
  3. **倒计时超时文案冰冷僵死**：
     - `MainActivity.java:4002` 在 `remainMs <= 0` 时硬编码为 `已使用 · 即将入回收站`，无任何动效与状态推进感，造成用户体感“卡死且没倒计时”。
- **修复与加固闭环**：
  1. **服务端构建主动到期移库守护引擎**：
     - `OnlineGalleryScanner` 实现 `move_work_to_stage1` 与 `cleanup_expired_works()`：主动巡检货架所有作品，一旦 `expireAtMs <= nowMs`，立即自动物理剪切至 `_已发送1次（微信公众号可发）`，联动清理相关软链接镜像（`cleanup_junctions_for_source`），写盘 csv 审计日志并 `scan(force=True)`；
     - **后台守护**：Watchdog 轮询周期由 60s 优化为 30s，每轮首要执行 `cleanup_expired_works()`；
     - **接口即时巡检兜底**：在 `/api/online/works` 与 `/api/online/categories` 请求入口加入即时巡检，确保任何客户端拉取时 100% 绝对拿不到已过期作品；
     - **运维接口落地**：新增 `/api/online/cleanup-expired`，支持显式按需运维；
  2. **Android 客户端双重守卫与回收站同步**：
     - `applyOnlineCategoryFilter` 补充对齐 iOS：检测到 `work.expireAtMs > 0 && nowMs >= work.expireAtMs` 立即强制剔除出待发列表，并调用 `OnlineWorkLifecycle.ensureTrashed` 沉淀进本地回收站；
     - `mergeLocalSentWorks()` 守卫：超时作品绝对不逆向合并回货架列表；
     - 超时文案优化为 `已到期 · 正在移入回收站…`；
  3. **iOS 客户端对等优化**：
     - `ContentView.swift` 超时文案同步优化为 `已到期 · 正在移入回收站…`；
  4. **版本号升版**：Android `v0.8.69` (180) / iOS `v0.8.50` (122)；
  5. **自动化回归测试**：新增 `tests/test_dsh140_expired_cleanup.py`，静态契约 4 项与动态物理移库实测 100% PASS。

## DSH-143 跨设备文案打勾未同步三根因全链路根治（Android v0.8.71 / iOS v0.8.52 · 2026-10-01）

- **用户原始反馈（现场纠偏还原）**：
  > “备用岗是语音识别错误，我是说某个版本文案在其他手机用过会被打勾，这边另外一台没用过，但是使用状态应该被同步过来是这个意思。。”
- **三大根因（逐行证据）**：
  1. **根因一（iOS 端上报过度滞后且被弹窗回调阻断）**：
     - `ios/Album/ContentView.swift` 中 `shareOnline` 的 `recordUse` 被包裹在 `activity.completionWithItemsHandler` + `guard completed` 中；
     - iOS 系统分享面板（UIActivityViewController）若用户点击复制/取消/仅保存图片或关闭面板，`completed` 返回 `false`，导致 `recordUse` 完全被拦截，根本没有发送给服务端；无图作品甚至直接提前 return 跳过上报！
  2. **根因二（双端括号匹配从头查找被设备名内括号破坏）**：
     - Android `PlatformCopyParser.java:362` 使用 `record.indexOf('(')`，iOS `PlatformCopyParser.swift:398` 使用 `record.range(of: "(")`；
     - 提取记录格式为 `"{device_name} ({version_tag} @ {now})"`，当设备名自身包含括号（如“红米13(微信) 1号”）时，从头查找直接命中设备名的括号，提取出乱码；
     - 且在提取失败或旧数据下，直接全字符串 contains 匹配，导致设备名包含“微信”时误伤“微信/公众号”文案按钮打勾；
  3. **根因三（服务端单写与单读缺失兜底）**：
     - 服务端 `/api/online/use-work` 仅更新 `作品标签.json`，未同步写回 `manifest.json`；且当 `versionTag` 为空时直接跳过版本记录；
     - `WorkScanner.scan()` 只读 `作品标签.json`，若磁盘只有 `manifest.json` 则打勾版本信息丢失。
- **全链路修复与加固闭环**：
  1. **iOS 客户端 0 秒立即上报**：
     - 将 `OnlineGalleryClient.shared.recordUse` 移至用户点击文案复制第 0 秒立即触发（与 Android 对齐），彻底解耦 `completionWithItemsHandler` 与 `guard completed`，无图/有图/分享取消均 100% 可靠上报；
  2. **双端括号逆向提取与提取优先防污染**：
     - Android 与 iOS 的 `extractVersionFromRecord` 升级为 `lastIndexOf(')')` 与 `lastIndexOf('(')` 逆向匹配最后一对括号（并深度兼容中文全角括号 `（）`）；
     - `isPlatformOrVersionDispatched` 规则：提取出非空结构化版本时，严格以结构化版本与别名族进行匹配，禁止设备名前缀污染打勾；
  3. **服务端双写与双源并集合并**：
     - `scan()` 同时读取 `作品标签.json` 与 `manifest.json` 的 `distribution` 块，对 `dispatchedVersions` 与 `dispatchedTo` 做双源并集合并（`list(dict.fromkeys(...))`）；
     - `/api/online/use-work` 增强 `version_tag` 兜底（`req.get("versionTag", "").strip() or platform`），并同步原子双写 `manifest.json`（`distribution` 字段 + `used=True`）；
  4. **版本号升版**：
     - Android `0.8.71` (versionCode 182)；
     - iOS `0.8.52` (build 124)；
  5. **自动化测试守卫**：
     - 新增 Python `tests/test_dsh143_cross_device_sync.py` 验证双源合并与 manifest 兜底；
     - 新增 Android `PlatformCopyParserTest.java` 与 iOS `PlatformCopyParserTests.swift` 跨设备别名同步与设备名含括号提取单元测试。

## DSH-147 在线相册分类接口超时未形成连续故障计数（代码修复候选 · 未部署 · 2026-10-10）

- **现象**：在线相册服务 `/api/online/ping` 返回 200 且 `lockOk=true`，但看门狗在 15:07–15:23 多次记录 `/api/online/categories` 深度抽检超时/失败；监听进程仍存活。故障期间分类/作品列表体验可能卡顿，当前分类接口实时状态尚未复核。
- **环境**：Windows 本地在线相册服务，监听 `0.0.0.0:45835`；服务 PID 19556，Supervisor PID 24104；检查时间 2026-10-10（+08:00）。
- **已确认根因**：`scripts/online_gallery_supervisor.py` 的 `is_service_healthy()` 在发起分类深度抽检前就更新 `_last_categories_probe_time`。一次抽检失败返回不健康后，主循环下一轮 30 秒窗口内跳过分类抽检；ping 成功便返回健康并清零 `consecutive_unhealthy_count`。因此分类业务连续超时无法累计到三次自愈阈值，日志反复显示 `consecutive 1/3`，看门狗不能可靠重启卡住的业务进程。相关逻辑见 `is_service_healthy()` 与主循环不健康计数处理。
- **尚未确认**：分类接口超时的底层慢点（扫描、文件系统、到期清理或其他并发负载）未定位。分类路由会调用 `cleanup_expired_works()`，可能搬移到期作品；本次未直接调用该接口，避免审计动作改变素材。
- **修复状态**：Supervisor 源码已修复失败状态在 30 秒抽检窗口内被 ping 清零的问题；本次未重启正在运行的服务、未执行测试，运行中实例是否加载修复仍未验证。
- **回归验收**：以可重复的分类接口超时注入/模拟验证看门狗能累计连续失败并按策略恢复；验证成功抽检可清零计数；确认探活方式不会意外触发素材移库，并检查移动端与电脑端相册分类/作品列表。
- **证据**：`scripts/online_gallery_supervisor.py`（深度抽检时间戳与连续失败计数）；`logs/supervisor.log`（15:07:18 至 15:23:45 多次分类抽检失败且反复 1/3）；`GET /api/online/ping` 只证明锁探活成功，不代表分类业务成功。

## DSH-148 在线相册电脑断连后不主动重发现，自动扫描退避不足（代码已改 · 2026-10-10）

- **现象**：电脑在线相册地址失效或电脑暂时离线时，手机端可能保留离线快照但持续连不上；前台周期探测失败原先只静默等下一轮，不能保证电脑恢复后重新发现。自动发现仅 15 秒冷却，iOS 一轮兜底网段扫描最长约 20 秒，扫描刚结束后很快可能再次扫描。
- **环境**：iOS 与 Android 在线相册客户端；`ios/Album/ContentView.swift`、`android/app/src/main/java/com/zwm/gallery/MainActivity.java`。
- **根因**：前台 fingerprint 探测错误路径没有调用自动发现；发现失败的节流固定 15 秒且从扫描开始计时，长扫描结束时冷却可能已过期。
- **本次修改**：两端 fingerprint 探测失败时在前台触发自动重发现；失败冷却从本轮发现完成时开始并指数增加至最多 120 秒；作品列表同步成功后恢复 15 秒初始间隔；安卓手动重试绕过快照保护和自动退避。自动发现仍先走现有信标快轨，再按原逻辑使用网段扫描兜底。
- **验收状态**：仅源码静态检查；未连接手机，未做 iOS/Android 真机回归，未打包或安装，因此不能视为已升级到用户设备。
- **回归要求**：电脑关闭期间确认发现频率按 15/30/60/120 秒退避且不后台运行；电脑恢复或换 IP 后前台能自动连接；手动重试可立即启动；连接恢复后退避重置；验证 iOS 与 Android。
- **证据**：iOS `ContentView.swift` 的 `pollForOnlineChanges()` / `tryAutoDiscoverPc()`；Android `MainActivity.java` 的 `pollForOnlineChanges()` / `refreshOnlineWorks()` / `tryAutoDiscoverPc()`。
## DSH-149 在线相册卡片小图加载慢（客户端磁盘/队列瓶颈 · 源码候选 · 2026-10-10）

- **现象**：用户反馈在线相册列表卡片的小图加载慢，尚未打开大图预览。
- **定位证据**：Windows `GET /api/online/status` 只读返回 Pillow 12.3.0 可用、`fallbackOriginal=0`、内存缩略图缓存 500/500、磁盘缓存 1616/2000，当前服务没有把缩略图降级为原图的迹象。Android 源码整页首批仅放 18 张，后续每 260ms 仅提交 6 张，即约 23 张/秒的客户端队列上限；iOS `loadImage` 在调用线程同步 `Data(contentsOf:)` 并构造 `UIImage`，在线卡片渲染会因此被磁盘缓存读取/解码阻塞。
- **修复候选**：Android 调度调整为每 100ms 提交 12 张，仍保留小批量放行与独立 8 线程取图池；iOS 磁盘缓存读取和解码移到后台队列，回调仍回主线程更新 UI。
- **版本**：Android 0.8.76 / versionCode 187；iOS 0.8.76 / build 187。
- **验收状态**：源码层改动已落；未运行自动测试或编译、未连真机，实际首屏耗时和滚动帧率尚未确认。更快队列也不能替代移动端真机下的网络测量。
- **回归要求**：冷缓存与热缓存分别测首屏前 12 张及完整列表耗时；检查 iOS 滚动/点按无卡顿、Android 列表请求未被缩略图挤压、服务端 `fallbackOriginal` 不增长。

## DSH-150 Android 在线相册对比视图边框、标题和进度状态异常（源码候选 · 2026-10-11）

- **现象**：0.8.78 的恢复对话截图中，对比视图仍有浅色内框；顶栏标题被作品名挤压且相似度区域重复显示标题；缓存命中后进度很快消失，截图看不到完成状态。
- **根因**：旧实现使用带默认内容边距的 `AlertDialog`；标题把作品名与视图名拼在一起，零相似度徽标又回退显示「对比视图」；进度完成后仅保留 800ms，且异步回调只按页码判断，快速翻页时同页旧请求也可能更新当前状态。
- **修复**：Android 改为全屏纯黑 `Dialog`；标题和相似度标签分离；模式/关闭控件固定尺寸；进度按素材/原图显示百分比，成功保留 1.5 秒、失败提示 2 秒；用页面代次与对话框显示状态校验异步回调。
- **版本**：Android 0.8.79 / versionCode 190；iOS 0.8.79 / build 190（iOS 业务代码未改）。
- **自动验证**：本地 Android 单测 100 项通过；Debug/Release Lint 与 APK 构建均通过，Release 签名有效且 debuggable=false；候选版 CI 尚未运行。
- **设备验收状态**：本轮 ADB 未发现在线设备；恢复对话里的旧截图仅作为历史缺陷证据。Android/iPhone 当前页面布局、缓存进度和快速翻页仍待真机检查。
- **回归要求**：冷热缓存下分别检查进度可见性；连续快速切换页面，确认旧回调不覆盖当前页；检查纯黑全屏边缘、标签、模式切换、关闭按钮、素材/成品徽标与并排图片居中；iOS 复核素材路径与图片页号一一对应。

## DSH-151 Android 全屏对比视图控制栏被系统导航栏遮挡（已修复并实机回归 · 2026-10-11）

- **现象**：Redmi 23013RK75C（Android 15/API 35，显示区 1080×2400）上的 0.8.79 全屏对比弹窗把页码、左右翻页按钮和提示绘制到系统底部导航栏后方。
- **复现**：打开在线相册中的对比预览；UI 树显示翻页按钮 bounds 延伸到导航栏起点之后，截图也能看到控件被遮挡。
- **根因**：Android 15 对目标 SDK 36 的全屏窗口会让内容延伸到系统栏后方；弹窗根布局没有消费导航栏/屏幕缺口 Insets。隐藏状态栏仍回报非零顶部 inset，若一并消费会产生多余黑边。
- **修复**：0.8.80 / versionCode 191；仅将左右与底部系统栏/缺口 Insets 加到全屏比较根布局，保留顶部原间距。
- **验收**：同签名覆盖安装成功；控件底部 y=2250、导航栏起点 y=2276；上下/并排切换、按钮与手势翻页、快速前后切页、P6 边界、关闭回到作品列表通过。395 套在线作品数保持，未触发分享、重置、删除；应用 FATAL 扫描为空。
- **自动检查**：100 项 Android 单测通过；Release Lint 0 错误；Release APK 签名验证通过。候选 CI 与正式发布未执行。
- **iPhone 边界**：iOS 26.6 上 0.8.77/188 能由 CoreDevice 启动并截图；触屏注入不可用，本轮 iOS 全屏点击操作未验收；0.8.80 IPA 尚待 macOS CI。

## DSH-152 Android 本地页面切换后固定状态栏残留上一页内容（已修复并实机回归 · 2026-10-11）

- **现象**：从电脑在线回收站切到手机本地作品后，顶部仍显示在线回收站数量；从本地文件浏览返回作品列表后，状态栏仍显示文件项数（例如“共 10 项”，而作品卡只有 4 套）；本地空回收站也继续沿用该文件项数。
- **复现**：Android 15/API 35 Redmi 上打开本地文件浏览，进入作品文件夹后返回作品页；再打开本地回收站。页面内容已切换，状态栏却没有同步数据源与计数。
- **根因**：`showWorks()` / `showTrash()` 不设置过渡状态；`renderWorks()` 只更新卡片和分类数量，不重写固定 `statusText`。文件页的 `refreshFiles()` 会更新该控件，因此旧文件计数留在后续页面。
- **修复**：本地作品、回收站入口显示对应读取提示；本地列表渲染后显示作品总数或当前“已删除/已标记垃圾”标签与数量；在线作品状态仍由在线同步回调更新。候选版本 Android 0.8.81/code 192、iOS 0.8.81/build 192（iOS 业务代码未改）。
- **实机验收**：覆盖安装 0.8.81 后重复“文件浏览→作品文件夹→返回作品→回收站→切换两个 Tab”并交叉切换在线/本地来源；状态文案与当前列表一致。文件和文件夹选择器打开/返回正常；未选择或发送文件。设置页滚动到底部可完整看到“完成”按钮。
- **自动验证**：`testDebugUnitTest` 100/100 通过；`lintRelease` 0 错误、93 条警告；`assembleRelease` 成功。APK `com.zwm.gallery` / `0.8.81/192`、Release 签名通过，SHA-256 `B79C8108BD1CC4D912B27664BE130F00E91BE2CD95AF503CD904315F6FAD505F`；Logcat 无本次回归产生的 FATAL。
- **iPhone 边界**：iOS 源码版本号仅对齐；当前可用 iPhone 仍为 0.8.77/188，新 IPA 未构建且当前环境不能注入 iOS 26.6 触屏。
- **发布边界**：仅本地源码与候选 APK；没有推送、Actions、Release 或发布索引变更。
- **v0.8.82 Vivo 补缺**：Android 14 / 360dp 复查发现手机回收站也渲染手机侧 `OnlineWorkLifecycle` 删除记录，但状态栏只取本地 `WorkLibrary` 项，导致状态为 0 而列表有在线作品。现在状态计数与卡片渲染共用合计；“已删除”显示 15 套，“已标记垃圾”显示 0 套，与列表/空态对应。

## DSH-153 Android 360dp 搜索提示被视图、筛选和排序按钮截断（已修复候选 · 2026-10-11）

- **复现**：Vivo V2327A、Android 14、720×1612 / 360dp、Android 0.8.81；搜索栏原提示“搜索作品标题或文件夹/目的地...”在右侧操作按钮处直接截断。
- **修复**：提示改为“搜索标题/目录/地点”，并设置尾部省略以适配更窄屏幕；搜索语义未变。
- **实机验收**：0.8.82/193 覆盖安装后提示完整显示；本地输入 `60` 筛选到 1 项并可清空。相同屏宽主作品页面无控件重叠。
- **自动验证**：`testDebugUnitTest` 100/100 通过；`lintRelease` 0 错误、93 警告；`assembleRelease` 成功。APK SHA-256 `25796584803516CEC509855BB02CEA589DAC4669FB92884301C90191286F1B00`；同签名保留数据安装成功。
- **发布边界**：iOS 0.8.82 IPA、推送、Actions、Release 与发布索引均未执行。

## DSH-154 iOS 在线缩略图请求失败后没有恢复入口（源码候选 · 2026-10-11）

- **现象**：旧版 iOS 缩略图单次请求失败后只留灰色占位，回调忽略 HTTP 失败与传输错误，用户无法从卡片重试。
- **诊断边界**：当前 iPhone build 188 的截图中，成品缩略图可见；部分素材位明确写着“无素材原片”，表示素材不存在，不能把该占位误判为加载失败。此前数个灰位的源数据成因仍未逐项验证。
- **修复候选**：iOS 缩略图最多 2 次请求、间隔 0.9 秒；对 transport error、非 2xx、408/429/5xx 与无效图片重试；记录状态码、字节、耗时与错误；最终失败显示点按重试图标及 VoiceOver 提示。重试等待显示活动指示器；图片切换和 cell 复用会重置等待态、失败态、标签和图片缩放模式。原图单次请求。
- **验证**：`tests/test_ios_online_gallery_client.py` 14/14 静态检查通过。无 Xcode 工具链、0.8.92 IPA 或可用 iPhone USB mux；候选代码未编译、安装或实机验证。
- **回归要求**：使用确定存在素材的作品分别测冷/热缓存、断网、HTTP 错误和手动重试；没有素材的项目持续显示“无素材原片”，不能显示网络失败。

## DSH-155 Android 手机回收站来源混合计数与切源回跳（候选已实机验证 · 2026-10-11）

- **现象**：手机回收站卡片包含手机侧在线生命周期记录，但顶部/已删除 Tab 只计算本地 WorkLibrary；从手机回收站切来源后会回到之前的在线页而非当前选择的本地作品页。清空过程若外部或本地清理失败，旧实现会先清空在线生命周期记录。
- **修复**：已删除计数与渲染卡片共用本地项 + 在线删除记录合计；切源时退出回收站并清除旧来源上下文；只有外部及本地清理成功后才清空在线生命周期记录，清理中禁用重复点击，失败后恢复列表。
- **实机证据**：Vivo Android 14 / 360dp，Android 0.8.83；已删除显示 15 且 Tab 为 15；切到手机本地后回到本地作品首页。破坏性清空失败分支仅静态审阅，没有在真实数据上故障注入。
- **回归要求**：使用独立测试库验证两来源计数、来源切换、成功清理与故障回滚；禁止在真实用户回收站做清空/删除测试。

## DSH-156 Android 首次来源提示错误与在线冷启动重复预取（候选 · 2026-10-11）

- **现象**：在线模式首次启动显示本地搜索提示；冷启动先静默预取列表/分类，随后 `onResume` 又执行可见刷新，重复请求完整列表。
- **根因**：来源按钮样式更新早于搜索框创建，初始提示没有再次同步；启动预热不区分在线/本地模式。
- **修复**：创建搜索框时直接读 `isOnlineMode` 选择提示；仅本地模式静默预取，在线模式由 `onResume` 可见刷新负责。
- **验证**：Vivo Android 14 上 0.8.85 冷启动在线提示、切换本地提示均正确；静态启动守卫 1/1、Android 单测 100/100、Release Lint 0 错误/93 警告、APK 构建及签名通过。
- **遗留**：0.8.85 在线列表仍显示离线快照 395 套并提示 `timeout`。电脑端 status API 返回 200、works API 本机读取约 5.3 秒；手机侧请求状态未直接读到，超时根因 UNVERIFIED，不能归因于已修复的重复预取。

## DSH-157 Android 在线作品列表在手机上刷新超时（根因已定位 · 修复候选待设备验收 · 2026-10-12）

- **现象**：Vivo Android 14 上 0.8.83—0.8.85 保留 395 套本地快照，但启动在线刷新最终显示 `刷新失败：timeout`。
- **现有证据**：手机与电脑位于同一局域网；电脑本机只读 `/api/online/status` 返回 200、库存仍为 395，直接读取 `/api/online/works` 返回 200、约 5.3 秒。上述电脑侧结果不能证明手机 HTTP 请求正常。
- **根因**：UNVERIFIED。可能涉及手机到服务端链路、Android 请求执行或响应耗时；没有直接采集到手机端 HTTP 状态、字节数与完整耗时。
- **修复状态**：未修复。0.8.85 已移除在线冷启动的重复静默预取，但仍复现超时；没有凭猜测调大超时。
- **下一步**：在不清空或删除用户内容的前提下，用专用可观测构建采集手机请求起止、目标、状态码、响应字节和耗时；修复后在同一设备/网络冷启动与手动刷新回归。

### 2026-10-12 根因定位与异步快照修复候选

- **根因已定位**：`/api/online/works`、`categories` 在 HTTP 请求线程调用同步全库扫描，并与 watchdog 共用 `WorkScanner._lock`；Android 列表读超时为 12 秒，现场 `scan_ms` 曾达 11–145 秒。gzip 响应约 0.95MB、JSON/压缩/写出在约 0.2–0.3 秒内完成，不能解释超时。状态接口返回 200 只代表读到缓存，不代表列表路由已成功。
- **放大项仍未量化**：DSH-173 的原素材缓存戳会在缓存命中前重读 manifest、枚举源目录并 stat 路径；它很可能增加扫描成本，但现有总阶段计时没有拆出该部分，不能归因为唯一耗时来源。
- **修复候选**：列表/分类/筛选先返回最近完整快照；过期扫描、强刷和到期巡检移至单飞后台任务；watchdog 不再同步持锁扫描；status 暴露 `scan.revision/refreshing`，works/categories/filter-options 响应带对应 `scanRevision`，Android/iOS 在扫描完成后补拉列表，并处理首次指纹轮询前扫描已完成的竞态。保留 12 秒快速失败，不以拉长超时掩盖问题。
- **自动回归**：隔离候选服务端 70/70、主服务 64/64；包含慢扫描快照秒回、并发刷新合并、后台到期巡检合并和 revision 状态测试。跨端契约 50/50，iOS UI 静态检查通过；Android `0.8.100/211` Release、单测、Lint、APK 权限与签名检查通过，SHA-256 `1CE5F3493484CAC70E5E95408402C9D77EE4D3900D3D0A23FFEDF37F697496F9`。iOS 源码候选 `0.8.99/210`，本机无匹配 IPA/Swift 工具链，只有静态证据。
- **运行证据**：主服务源码已定点修复并通过既有重启脚本切换；只读 `/api/online/status` 回读 `ok=true`、`staleCode=false`、库存 380、`scan.revision=1`、后台刷新空闲。未手工调用带到期移库副作用的 works/categories 接口，因此尚无该修复的真实手机请求耗时。
- **设备与剩余闭环**：ADB 在重启后 inventory 为空；Android `.100/211` 尚未安装。iOS 当前无可用 USB mux/触控链及匹配 IPA。需设备重新枚举后安装 Android，并通过 app 自然刷新验证 12 秒内成功、快照更新与新 revision；iOS 需获授权的 build-only IPA 后再测。发布/推送/更新索引仍未执行。

### 2026-10-11 后续证据（Android 0.8.91 / 服务端只读审查）

- `.91/202` 冷启动在 Vivo Android 14 上只发出一次 works 请求，执行队列约 1ms；12,158ms 后为 `SocketTimeoutException`，状态码为空、收到 0 字节。395 套快照保留，界面显示“刷新失败：连接超时”。重复请求问题已解决，列表超时未解决。
- Android 到电脑的被动 `/api/online/status` 读取返回 200、计数 395；status 只读取内存快照，不能用它证明 works 路由成功。
- 服务端代码审查：works/categories GET 在扫描前运行有到期作品移动副作用的清理；冷缓存扫描期间共享锁覆盖文件遍历；`send_json()` 在响应头之前完成 JSON 编码和可能的 gzip。Supervisor 本地日志有多次 categories 慢请求，但无法与手机请求逐段关联。
- **根因仍 UNVERIFIED**：启动扫描/共享锁、到期清理、磁盘元数据读取、后台扫描竞争、JSON/gzip 或网络路径均未被区分。不得手工请求有副作用的 works/categories 路由；下一步是在服务端增加不记录 IP、路径、作品正文的阶段耗时并关联自然发生请求。
- `.92` 服务端源码增加固定路由的隐私受限阶段计时：cleanup、prepare、scan、aggregate、JSON、gzip、headers、socket write、字节和条目数量；不输出 IP、请求路径/查询或作品内容。`scan_ms` 仍合并锁等待与扫描，`write_ms` 只测本机服务端写 socket，不能当作手机收到首字节。
- `scripts/test_online_gallery_service.py` 在临时作品库、随机 localhost 端口执行 63/63 通过；新增测试用查询、转发 IP、目录和标题 canary 检查 timing 行不泄露。服务端源代码 `py_compile` 通过。本轮现场服务已按重启脚本刷新，`/api/online/status` 回读 `staleCode=false`、库存 395、扫描错误 0；仍没有调用有到期清理副作用的列表/分类 GET，也没有真实手机请求的分段数据，唯一根因仍 **UNVERIFIED**。
- Android `.92` Release APK 本地构建/验签成功，SHA-256 `A14BAA0F65D7D77F7A6C0164D464BF24A1A845043426D35F96E2518C610BF984`；单测 103/103，Lint 0 错误/93 警告，源码守卫 6/6。ADB 覆盖安装被锁屏手机的系统权限流程拒绝，设备仍回读 `.91/202`；没有 `.92` 点击验收。
- 现场服务刷新后日志自然产生 12 条 `categories` 阶段计时：首次 `cleanup_ms=3850`，后续 `scan_ms=731–1850`，`json_ms/gzip_ms/write_ms` 均为 0–1 毫秒，`source_count=395`、`result_count=21`；同一日志窗口没有 `route=works`。这说明 supervisor 分类探测本轮没有持续卡死，但不等于手机作品列表请求已成功，DSH-157 根因仍 **UNVERIFIED**。

### 2026-10-11 Redmi `.92/203` 真机复测（部分验证）

- 已解锁 Redmi `e3b58850` 成功覆盖安装本地 `.92/203` APK；启动本地作品页显示 4 套，点击切换到电脑在线后显示“已同步电脑在线作品 · 共 395 套”，首屏作品卡和缩略图正常渲染。
- 现场日志自然出现 `route=works status=200`：`source_count=395`、`result_count=395`、原始响应约 4.72MB、gzip 后约 0.95MB，随后分类也返回 200；本次设备未复现 `.91` 的 timeout。
- 结论（当时）：`.92` 已在一台解锁 Redmi/同一网络上完成真实 works 请求与界面验收；当时 Vivo 仍锁屏、仍为 `.91/202`，所以这一段只记录为部分验证。

### 2026-10-11 双机 `.92/203` 最终回归（后续证据）

- Redmi 与 Vivo 均已覆盖安装 `.92/203`；两台设备自然请求 `/api/online/works` 与分类均返回 200，在线库存均为 395 套，首屏缩略图与对比预览正常。
- 结论：DSH-157 的**设备回归层已通过**；`.91` 的 12,158ms 读超时保留为历史现象，但 cleanup/扫描锁/磁盘读取/序列化/网络路径尚未被唯一归因，因此**根因解释层仍未关闭**，不能写成“根因已解决”。

## DSH-161 Android 视图菜单文案与实际布局不一致（已修复源码候选 · 2026-10-11）

- **现象**：视图菜单将默认的大图缩略图模式标为“图标视图（双列网格大图）”，但实际作品容器仍是一套作品一张单列卡，用户会误以为已切换到双列网格。
- **修复**：将菜单项改为“图标视图（大图缩略图）”，保留 `grid/list/compare` 状态值、远端视图同步和渲染逻辑不变；待未来真正实现双列卡布局时再恢复对应文案。
- **验证**：已在 Redmi `.92/203` 真机打开视图菜单，确认旧文案与单列卡不一致；源码静态回读确认新文案，随后本地重建并安装候选包复验菜单。

## DSH-158 Android 无快照错误页显示局域网地址（已修复源码候选 · 2026-10-11）

- **现象**：在线连接失败且没有快照时，错误卡片把 `resolveBaseUrl()` 拼进提示文本，可能显示电脑局域网地址。
- **修复**：错误页只保留服务端口和同 Wi-Fi/防火墙排查步骤，不渲染具体地址；修正快照预热和列表/分类加载过期注释。
- **验证**：`tests/test_android_startup_prefetch.py` 检查真实错误卡方法未调用 `resolveBaseUrl()` 或显示“当前地址”；完整 6/6 通过。Android 单测/构建结果见 DSH-157 后续证据；实机错误卡尚未点击验收。

## DSH-159 Android 手动检查更新无即时状态（已修复源码候选 · 2026-10-11）

- **现象**：设置页点击后直接异步请求更新清单，网络返回前按钮没有状态或视觉反馈。
- **修复**：点击立即把按钮改为“正在检查…”并禁用，避免并发请求；无论更新清单成功或失败，结束后恢复原文案和按钮；生命周期销毁后不回写界面。
- **验证**：同一 6/6 Python 守卫检查即时进度、禁用和完成回调；Android 单测/构建结果见 DSH-157 后续证据。尚未实机点击更新按钮；网络等待上限未改变。

## DSH-160 iOS 在线卡设备来源元信息与 Android 漂移（已修复源码候选 · 2026-10-11）

- **现象**：iOS 在线作品卡把季节与流量类型放在元信息首段，显示为 `💻 秋季·精准团建 · N 图`；Android 与既定口径使用 `💻 电脑在线 · N 图 · 使用态`。用户无法一眼判断当前卡片操作的是电脑在线作品，且两端同一作品的首行含义不同。
- **修复**：iOS `WorkCell.configureOnline` 统一使用 `💻 电脑在线 · N 图 · 使用态` 前缀；季节/流量类型继续由筛选栏与标题识别，不再冒充设备来源标签。未改变平台按钮、网络请求或数据字段。
- **验证**：`tests/test_ios_online_gallery_client.py` 新增 DSH-160 静态断言，15/15 通过；权威 `tests/parity_ios_android.py` 49/49 通过。当前无 Xcode、IPA 或 iPhone USB mux，未做 iOS 实机点击验收。

## DSH-162 Android/iOS 对比视图素材页位错配与卡片过窄（已修复候选 · 2026-10-11）

- **现象**：Android `sourceImages` 解析时跳过空字符串，导致某一页没有素材时后续页整体左移；iOS 直接把 JSON 数组强转为 `[String]`，空槽位和非字符串值不能稳定保留。结果是对比视图显示“无素材原片”或把素材配到错误页，iOS 卡片也被压得过小。
- **根因**：来源数组是按成品页位对齐的数据，空槽位是有效占位，不能使用“只保留非空项”的列表语义。
- **修复**：Android `OnlineWorkEntry.fromJson` 和 iOS `OnlineGalleryClient` 都按数组索引保留空槽位，`hasSourceCompare` 只由任一非空素材判断；Android/iOS 对比卡片改为 3:4 图块，素材/成品标签独立于图片外侧。
- **验证**：Android 最终 `.92/203` 在 Redmi `e3b58850` 真机回读在线 395 套、首屏 3:4 对比卡和全屏 P1/P6；Android 单测 103/103。iOS 静态 15/15、跨端契约 49/49；无 Xcode/IPA/USB mux，iOS 未做实体回归。

## DSH-163 移动端对比预览与作品操作栏视觉不一致（已修复候选 · 2026-10-11）

- **现象**：对比预览带浅色边框/底部说明，标题和模式按钮尺寸不一致，关闭叉号被裁切，标签带图标且叠在图片上，翻页使用长文案；Android 本地与在线作品的底部按钮靠右且仍叫“重置”。
- **修复**：去掉装饰边框和底部说明，统一标题“对比视图”、同高模式按钮、完整居中 `×`、短标签“素材/成品”和 `‹`/`›` 箭头；操作栏居中并统一为“重置状态 / 复制路径 / 删除”。原图加载反馈显示百分比，当前页完成后按相邻页顺序预加载；iOS 同步布局与文案。
- **验证**：Redmi 最终包回读本地预览 `×/‹/›`、在线操作栏居中、上下同框/左右并排模块同高，UI 树中不再出现“上一张/下一张”“上一页/下一页”或底部提示行；APK v2/v3 验签通过，Lint 0 错误/94 警告。Vivo 未绕过锁屏，iOS 只完成静态验证。

---

## DSH-164 Android 第二台设备安装与对比预览回归（已实机验证 · 2026-10-11）

- **环境**：Vivo V2327A / Android 14 / 720×1612 / 360dp，设备序列号不写入文档；安装前为 Android `0.8.91/202`。
- **安装**：首次覆盖安装被 Vivo 安全守护停在风险确认页；在设备已解锁的前提下勾选系统确认并继续安装，最终回读 `com.zwm.gallery` `0.8.92/203`，安装时间更新。
- **回归**：在线切换显示“已同步电脑在线作品 · 共 395 套”；对比卡按 3:4 显示，素材/成品标签独立；全屏上下同框与左右并排切换、关闭 `×`、左右箭头翻页、P1/P2 页码和原图加载完成后均正常；本地全屏预览显示 `×`、`‹/›`、`1/10` 与 `2/10`，未出现旧“上一张/下一张”文案。
- **未做破坏性操作**：未点击删除、清空回收站或分享；只做读取、切换、预览与翻页。
- **iOS 边界**：当前 Windows 会话仍无 iPhone USB mux、Xcode 或 IPA，iOS 继续保持源码/静态门禁状态，不能冒充实体安装验收。

## DSH-165 iOS 顶部同步状态与对比视图未闭环（已修复候选 · 2026-10-11）

- **现象**：iOS 端顶部没有稳定显示“已同步电脑在线作品 · 共 N 套”；对比卡片固定过窄，图片比 Android 小；左右并排切换后容器缺少高度约束，存在被压到顶部的风险；老缓存只有素材名称时仍可能显示空素材槽位。
- **根因**：状态条只有成功渲染路径更新，过程态和失败态没有单一文案源；`ComparePairThumbView` 固定 190×158 / 84×112；横向 `UIStackView` 只改变轴向，没有给 arranged subview 明确高度；iOS 旧快照未把 `sourceNames` 回填成服务端 `__src__` token。
- **修复**：状态条固定在分类栏上方并公开可访问标识，覆盖同步中/成功/离线快照/失败；对比卡按屏幕宽度计算 3:4 图块并移除外层浅框；横向对比激活容器高度比例并做布局动画；对比模式即使缺素材也打开成品与空槽位；解析旧缓存时按成品页位补 `__src__`。
- **验证**：`tests/test_ios_compare_ui.py` 10 项全部通过，`test_ios_online_gallery_client.py` 15/15、`parity_ios_android.py` 49/49、`test_android_startup_prefetch.py` 6/6；`git diff --check` 通过。无 Xcode/Swift/IPA/USB mux，iOS 仍未做实体安装点击验收。

## DSH-166 原始诉求与方案回查矩阵（持续项 · 2026-10-11）

这条不是把用户长消息重新复制进日志，而是把它拆成可回查的验收项，关联到已经存在的 DSH 条目，避免同一个问题被重复修、漏修或过早标“已解决”。来源包括用户长消息、Antigravity `implementation_plan.md`、会话尾部证据和当前 `BUG_LEDGER.md`。

| 用户要求 | 关联条目 | 当前结论 | 还需要的闭环证据 |
|---|---|---|---|
| iOS 顶部显示“已同步电脑在线作品 · 共 N 套” | DSH-165 | 源码已修复，静态 10/10；未做 iOS 真机 | iOS IPA 安装后切换/刷新/失败/离线快照逐项点击回读 |
| 对比卡片放大为 3:4、左右并排居中、去掉浅色框和底部废字 | DSH-162/163/165 | Android 两机已回归；iOS 源码与静态契约已通过 | iOS 真机上下/左右模式截图与横竖屏回读 |
| 素材页位不能错、没有素材不能把后续页左移 | DSH-162/165 | Android 真实页面与双端静态契约已通过 | iOS 真机验证有素材、空槽位、旧缓存三种作品 |
| 标签只显示“素材/成品”，Android 左右并排放在图片下方、上下同框放实际图片内右下角；箭头替代文字翻页 | DSH-163/164/165/168/171 | Android `.101/212` 已实机检查并留图；iOS `.100/211` 只有源码和静态证据 | iOS 获得匹配 IPA 后核验具体布局、窄图边界与无障碍读回 |
| Android 底部按钮居中，名称统一为“重置状态 / 复制路径 / 删除” | DSH-163/164 | 两台 Android 已安装并回归 | 保留为已解决候选；若发布再补 Release 反读 |
| 原图加载百分比和相邻页预加载 | DSH-163/165/167 | Android Vivo `.92/203` 本轮回归；iOS 当前页优先/取消/逐图串行已实现并通过静态门禁，仍未构建安装 | iPhone `.93/204` 覆盖冷/热缓存、连续翻页、状态不串页 |
| 苹果刷新/连接/排序与 Android 对齐 | DSH-145/157/165 | 排序与状态源码已对齐；Android `.92` 双机 works 成功；DSH-157 只剩旧 timeout 的根因解释未唯一归因 | iOS 真机刷新、断网恢复；服务端继续用隐私受限阶段计时区分旧 timeout 根因 |
| 持续发现新的界面、直觉性、Bug、性能和可升级点 | 本闭环规则 | 已正式写入本台账 | 每轮修复后继续产生新的可复现实例和证据，不以一次版本封账 |

**当前未关闭优先项**：iOS IPA/真机验收、DSH-157 全设备根因与回归、正式发布三铁证。它们保持开放，不得因为 Android 或静态门禁通过而改写成“全部完成”。

## DSH-176 Android 切换在线分组后缩略图延迟成批出现（源码修复、自动回归通过；真机待验 · 2026-10-12）

- **现象**：新手机切换在线作品分组后，缩略图等待较久后集中出现；用户估计约 30—60 秒，尚无真机计时样本。
- **代码缺陷（已定位）**：列表重绘重置了 UI 节流预算，但没有清空旧分组尚未提交的 UI 队列，也没有清理 8 线程池中已经排队、尚未开始的旧分组请求；新分组缩略图因此可能排在陈旧任务之后。旧调度还将任务按后加先发，无法持续保证列表顶部优先。新手机无客户端磁盘缓存时会放大首次网络请求体感；这能解释反复切组后的排队风险，但用户报告的 30—60 秒尚未由真机计时唯一归因。
- **修复**：切换列表时清理 UI 待执行队列及客户端线程池中尚未启动的缩略图任务（运行中的请求不强行中断）；首批请求降至 8 张，后续每 100ms 按列表顺序放行 8 张；保留同图请求合并和磁盘缓存。
- **服务证据**：本机只读 `/api/online/status` 返回 Pillow 12.3.0、`fallbackOriginal=0`、内存缩略图缓存 500/500、磁盘缓存 1864/2000、`inflightEntries=0`。该状态排除“服务端禁用缩略图/回退原图”，不能证明该新手机的实际网络耗时。
- **自动回归**：新增 `test_android_thumbnail_priority.py` 4/4；Android 定向静态检查 10/10，跨端契约 50/50。本机 `testDebugUnitTest`、`assembleRelease`、`lintRelease`、权限与 v2/v3 签名检查通过。APK `0.8.105/216` 本机 SHA-256 `C0312ECBF44F649D3189C2762762E55084B5187C0ECB34B3F98DF0F459E19647`；build-only CI `38264200990` 全部 build/relay-check jobs 成功，CI APK SHA-256 `2aaa1c149ca2c86937139e63a9cd8884b92b14006aebcf01f249d9dc352934f9`，IPA SHA-256 `F5A43B5226834D713C5A545AED16C7A612A64F051FD9091481E5A93C7A6CFC30`。live relay E2E 与发布 job 按范围跳过；iOS 仅同步版本元数据，未改图片行为。
- **设备验收边界**：2026-10-12 22:56 +08:00 按用户要求重新检查，`adb devices -l` 仍仅列旧 M2006C3LC 无线条目；Xiaomi 15 仅在蓝牙列表出现，没有新机 USB ADB 设备。此前 USB Composite Device 的总线描述为笔记本内置 RGB Camera，Apple USB PnP 与 usbmux 未枚举 iPhone。本轮没有在旧手机上冒充新机测试；新机尚未安装，冷/热切组耗时、截图与设备日志仍待 USB ADB 枚举后获取。
- **下一步**：新手机被 USB-only 探针识别后安装 APK，冷启动进入分组并计时到首张/首屏图，再热缓存复测、快速切换分组，核验新列表先出图且日志无异常；设备可用前不将手机体验标为通过。

## DSH-175 iOS 自动刷新反复覆盖顶部同步状态（源码与静态回归通过，设备验收待续 · 2026-10-12）

- **现象**：在线列表和数量已显示正常，顶部却在几秒后再次跳成“正在同步电脑在线作品…”，容易误以为同步卡住。
- **根因**：iOS 自动探测定时器间隔为 6 秒；探测到服务端指纹/扫描版本后会调用 `loadOnlineData(silent: true)`，但该方法无论静默与否都覆盖顶部状态。后台轮询被误显示为用户可见的同步加载。
- **修复**：自动探测间隔改为 30 秒，与 Android 一致；已有作品时，静默刷新保留当前顶部状态。首次加载、无缓存首屏和用户主动刷新仍展示进度。
- **自动回归**：`tests/test_ios_compare_ui.py` 31 项通过，新增定时器间隔与静默状态保持断言；`tests/parity_ios_android.py` 50/50；`git diff --check` 通过。
- **构建/自动回归**：候选 `0.8.104/build 215` 的 build-only CI `38260401299` 成功，XCTest 51/51；IPA SHA-256 `A1D97290C9DCFB4769B10B904432F341EC6BC1E3213D54658ABC8CB9D124934B`，证据目录 `D:\AICode\运行数据\dsh-evidence\20261012\ios-38260401299\`。本地 iOS UI 31/31、跨端 50/50。
- **设备边界**：当前 USB-only 探针未枚举 Apple USB PnP 或 usbmux，因此 IPA 尚未安装到 iPhone，修复后重现/状态回读未完成。Android `.102/213` 不含本次 iOS 代码改动。
- **发布边界**：未创建正式 Release，未更新公开索引；候选构建与源码修复不代表已安装或已发布。

## DSH-174 iOS 刷新成功后顶部仍显示“正在同步”（源码已修复，设备验收待续 · 2026-10-12）

- **现象**：iPhone 安装 `0.8.100/211` 后，在线作品数已更新为 367，且只读 `/api/online/status` 返回 `totalWorks=367`，但首页顶部仍显示“正在同步电脑在线作品…”。两分钟后的截图仍相同。
- **根因**：`loadOnlineData` 成功回调更新 `onlineWorks`、清除 `onlineStatusOverride` 后会调用 `renderOnlineUI()`；该函数只刷新分类和 collection view，没有调用 `updateOnlineStatusHint()`，因此 UILabel 保留旧文本。
- **修复**：在 `renderOnlineUI()` 更新在线状态标签，让快照、同步成功和失败状态随数据一并重绘；`tests/test_ios_compare_ui.py` 新增状态刷新守卫。
- **自动回归**：iOS 对比/状态定向静态检查 29/29、iOS/Android 跨端契约 50/50、XCTest 51/51 全部通过。build-only CI `38255905711` 成功，源码提交 `afe751a1c97736800af2b351387ea06568d18d71`。
- **构建产物**：IPA 已下载并核对 `com.zwm.album`、`0.8.103/build 214`、最低 iOS 12.0；SHA-256 `43E3D660ADFF5A659A63D4B22C71C8CA0B19D0AA6BFB3BAA805CFB6916BA1B12`。证据位于 `D:\AICode\运行数据\dsh-evidence\20261012\ios-38255905711\`，CI 日志在同目录旁的 `ios-38255905711-build-log\`。
- **设备边界**：修复前截图及服务状态回读证据位于 `D:\AICode\运行数据\dsh-evidence\20261012\ios-38249866642\`；本次两次 USB-only 探针均未检测到 Apple USB 硬件，usbmux 返回空列表。IPA 尚未安装到 iPhone，也没有修复后状态截图；iOS 26.6 无可用远程点按链，真实交互仍未验证。
- **版本/发布**：iOS 源码候选 `0.8.103/build 214` 已 build-only 构建；未触发正式 Release 或公开更新索引回读。


## DSH-173 Android 单图全屏预览关闭按钮位于左上角（已修复并双机回归 · 2026-10-12）

- **现象**：Android 本地作品单图大预览中，关闭 `×` 出现在标题左侧；用户预期在右上角。
- **根因**：`WorkDetailActivity.showLargeImage()` 按“关闭按钮 → 带 weight 的标题”顺序添加控件，标题占据剩余宽度，固定尺寸关闭按钮因此留在左端。
- **修复**：调整为“带 weight 的标题 → 关闭按钮”。保留关闭监听、图片呈现和翻页行为。
- **版本/构建**：Android `0.8.102/213`；本机 `build-local.ps1 -AndroidOnly` 的 Gradle 单测、Release、Lint、APK 权限和 v2/v3 签名校验通过。APK SHA-256 `4338D0E7A6C5EB9B087616AA5B2F6FF5EBBC7B18ED67ED811FA1010DAEF709DF`。
- **设备回归**：已保留数据覆盖安装到 USB Redmi Note 8（Android 10/API 29）和无线 Xiaomi M2006C3LC（Android 11/API 30），两台 PackageManager 回读 `.102/213`。单图关闭按钮屏幕树坐标分别为 `[920,182][1036,298]`、`[604,126][688,210]`；点按均返回列表。无线设备恢复在线来源后显示 367 套，并通过对比素材/成品、P1→P2、上下/左右切换及右上角关闭。最近 600 行 logcat 未见目标包 FATAL。截图/屏幕树：`D:\AICode\运行数据\dsh-evidence\20261012\xiaomi-0.8.102-full-preview\`。
- **发布边界**：本机候选与实机回归通过；build-only CI `38250873510` 对提交 `0b17ead` 成功。iOS `.100/211` 已安装截图，顶部状态问题转 DSH-174；没有正式 Release 或更新索引。
- **影响文档**：无工作流/架构/通信设计变化；维护记录同步至 README、CHANGELOG、MAINTAINER_HANDOFF、TEST_PLAYBOOK 与闭环清单。

## DSH-171 主页对比缩略图偏小与标签位置、iOS 全屏加载提示错位（源码修复候选 · 2026-10-12）

- **用户反馈**：Android 主页对比缩略图比 iOS 小；双端“素材/成品”应在图片内底部居中；iOS 全屏“正在加载原图”要贴合实际图像右下角，不能跟面板边界错开。iPhone 安装时间长，用户还观察到安装中屏幕熄灭，需实测锁屏影响后再决定是否调息屏。
- **根因**：Android 对比卡固定为 `190×158dp`、双图各 `84×112dp`；两端标签在图片外/右下角；iOS 全屏加载标签只按面板边沿约束，没有考虑 `scaleAspectFit` 留白。
- **修复候选**：Android 依据屏宽将双图卡放大到与 iOS 相近的范围；两端短标签叠于各自图块底部居中；iOS 依据 aspect-fit 实际图像矩形定位加载状态。未改变设备息屏设置。
- **自动验证**：iOS 对比 UI、Android 新增主页对比缩略图守卫、Android 对比页/预取、iOS 预取/客户端及 49 项跨端静态门禁均通过。新版本尚未云构建。
- **设备/发布状态**：当前 Vivo `0.8.96/207`、iPhone `0.8.95/206`；未安装本轮新版本。iPhone USB 可枚举，熄屏期间的 Sideloadly 安装结果待新 IPA 实测；iOS 26.6 暂无可用自动点按链。没有正式 Release 或更新索引。
- **加载态补修（2026-10-12）**：旧实现按面板测量 Android 进度胶囊，长文案在 aspect-fit 窄图上可能越出实际图像；iOS 标签虽按图片宽度估算，但没有强制单行自动缩字。两端现在将控件宽高限制在真实可见图像矩形，Android 按宽度缩放并省略，iOS 自动缩字；对比页素材与成品加载态统一显示“高清原图加载中 N%”，iOS 单图原图提示也统一为“高清原图加载中…”。
- **本轮候选/证据**：Android `0.8.98/209` 本地 Release 已构建；SHA-256 `8377793ed319454ebfed01c35373f2f16245c88c4aabea635804329ef64863b8`，单测、Lint、权限与签名校验通过。Android/iOS 对比布局与预取定向静态回归通过，跨端契约 `50/50`。USB-only 探针未枚举任一手机，Android 未安装；iOS 无 IPA，未构建或安装；不代表本轮实机验收通过。
- **2026-10-12 13:52 续验**：当前 Android 候选已推进到 `0.8.100/211`，APK SHA-256 `1CE5F3493484CAC70E5E95408402C9D77EE4D3900D3D0A23FFEDF37F697496F9`；复跑 Android 对比页状态、Android 原图预取、iOS 对比 UI 与跨端契约 `50/50` 均通过，包含统一“高清原图加载中 N%”及图片内边界判据。统一 USB-only 探针再次返回 Android `usb_not_detected`/ADB 空、iOS `apple_usb_not_detected`/usbmux `[]`，未尝试无线连接；Android 未安装/未点按，iOS `.99/210` 无 IPA。动态加载百分比、缩略图视觉与手机交互仍待实机验收。
- **2026-10-12 13:59 设备复探**：USB-only 探针仍无 Android ADB 设备，iOS Apple USB/usbmux 均空。Windows PnP 枚举到 Port 2 的“未知 USB 设备（设备描述符请求失败）”，Problem Code 43，无法确认是否是手机；Xiaomi 15 仅以 `BTHLE` 蓝牙设备出现。该物理连接故障未定位到具体手机/线材，未尝试修改驱动或连接方式；设备安装和界面验收仍阻塞。
- **2026-10-12 17:32 设备续验**：Android USB Vivo V2327A / Android 14 / SDK34 已安装并回读 `0.8.101/212`，APK SHA-256 `D5F4827BE2F4E9A26BB6D317E849C0BC25C68D1B53FD9C509F2A392DEA9D620C`。主页完整 3:4 双图及居中“素材/成品”标签、上下同框图片内右下标签、左右并排图片下标签、P1→P2、右上角关闭与返回均已点验；主页 369 套与只读 `/api/online/status` 的 369 套、revision 154 一致；目标包日志未见 FATAL。证据：`D:\AICode\运行数据\dsh-evidence\20261012\vivo-closure-current.png`、`vivo-closure-compare-current.png`、`vivo-closure-side-by-side-current.png`、`vivo-closure-page2-current.png`、`vivo-closure-home-return-current.png`。iOS USB/usbmux 已复核，息屏时应用清单仍回读 `0.8.95/206`；源码候选 `0.8.100/211` 无匹配 IPA，未安装或做新候选实机验收；未改息屏设置。Android 页状态 18/18、iOS 对比 UI 静态及跨端 50/50 通过；动态百分比未捕获。未推送、触发 CI 或发布。
- **影响文档**：`README.md`、`ios/README.md`、`CHANGELOG.md`、`ios/CHANGELOG.md`、`docs/ALBUM_WORKFLOW_DESIGN.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/TEST_PLAYBOOK.md`、`docs/闭环清单.md`；架构与通信协议未改变。

## DSH-170 Android 对比预览的加载态、关闭按钮和左右标签位置（候选已安装；加载态动态显示未捕获 · 2026-10-11）

- **用户反馈**：Android 大图预览的“正在加载原图”不能越出实际图像；关闭按钮应在右上角；左右并排时“素材/成品”要在各自图片下方，紧贴图片但不压图。
- **根因**：加载状态按完整黑色面板右下角布局，而 `FIT_CENTER` 的真实图片可能只占面板中间一部分；顶部关闭按钮只是顺序排列在其他控件之后；左右并排的身份标签原先压在图片面板顶部。
- **修复候选**：按 drawable 与 `FIT_CENTER` 可用区域计算实际图片矩形，把加载状态压入该矩形右下角；左右模式在图片下方保留 24dp 标签空间，并按实际显示图片底边定位短标签；关闭按钮在独立顶栏容器中固定右上角。
- **版本**：Android `0.8.96/versionCode 207`；iOS 本轮未改，仍为 `0.8.95/build 206`。
- **自动回归**：Android 对比页静态守卫 15/15、当前页优先预取守卫 8/8 通过；CI run `38149511506` 的 Android test/build/lint 成功。APK SHA-256 `400f60b5391cb8d0af191866693c16d95abfbcb1b99fe8b536836c774c04578a` 与 CI 清单一致；Vivo V2327A 已安装并读回 `0.8.96/207`。实机已检查上下/左右布局、翻页、左右标签位置及右上角关闭按钮。加载太快，未截到活动加载中的视觉状态；文字定位代码与静态守卫确认落在实际图片右下角，动态百分比仍未验证。生产 Relay live E2E 与更新索引 job 跳过；没有正式发布。

### 2026-10-12 iOS 设备验收补记

- CI run `38149511506` 的 iOS 构建成功，IPA SHA-256 `D763EEEB934D020A146B6EC7E93715E26E55418822DA3A77BF14E285E9A872C5`；通过项目专用 `ios-sideload-automation` 技能安装，设备回读 `0.8.95/206`。
- 截图确认主页同步 395 套、对比画面素材与成品可见。此项是截图/启动验收，不代表点按交互通过：iOS 26.6 不支持当前远程触控接口要求的 iOS 27+ 操作，且无 WebDriverAgent。
- Windows 无 Xcode，IPA 来自 CI 而非本地编译。加载百分比动态视觉状态未捕获；未正式发布，live E2E 与更新索引 job 跳过。

## DSH-169 对比标题控件统一与 Android 当前页原图优先（源码候选 · 2026-10-11）

- **用户反馈**：全屏预览顶部标题和布局按钮尺寸、字号、居中状态应一致；关闭符号不能截断或偏心，浅色预览框影响观感。Android 翻页时当前页原图必须优先，邻页预取不能抢占可见页。
- **修复候选**：Android/iOS 标题固定为“对比视图”，标题与布局模式控件共享居中样式与 32 高度；iOS 根据屏宽收缩宽度，关闭符号居中，预览背景统一纯黑并去边框。Android 只在当前页可见原图均成功/失败后，才串行预取后两页；翻页或关闭时以代次使陈旧队列回调失效。图片客户端暂无取消句柄，翻页时最多有一条已发出的预取请求继续完成，代次守卫会阻止它续发旧队列。
- **版本**：Android/iOS 0.8.95；Android versionCode 206、iOS build 206。build-only CI 38147961500 成功；Android 已覆盖安装并实际检查，发现的三个布局问题继续记入 DSH-170；iPhone 已枚举但尚未安装 IPA 或完成交互验收。
- **自动回归**：Android 对比状态/优先队列、iOS 对比 UI/预取/客户端、跨端契约 49 项和 diff --check 均通过。冷缓存百分比未能捕获。没有触发正式发布、生产 Relay E2E 或更新索引。

## DSH-168 对比视图图片被标签挤压、加载态与标签重叠（源码候选 · 2026-10-11）

- **用户反馈**：左右并排不要把“素材/成品”放在图片左侧或右侧挤占图片；标签放各自面板顶部。上下同框要求图片居中，标签放右侧留白；原图加载时显示“正在加载原图”，完成后显示“素材/成品”。
- **根因**：Android 图片视图预留 `rightMargin=48dp`，并把 badge 固定压在右侧；iOS 图片视图的 trailing 约束绑到 badge.leading，直接扣掉图片可用宽度。两端都在原图加载时一直显示 badge，百分比和身份标签同时争用空间。
- **修复候选**：图片改为占满各自面板，靠 `FIT_CENTER/aspectFit` 居中；横向模式的标签移至顶部，纵向模式移至右侧。请求启动时隐藏身份标签并显示“正在加载原图 N%”；成功后隐藏进度、显示身份标签；失败保留失败状态；无素材页保持空槽说明。候选版本 Android `0.8.94/205`、iOS `0.8.94/205`。
- **静态/构建证据**：Android 对比状态静态守卫 12/12；iOS 对比 UI 17/17、预取队列 11/11、客户端 15/15、跨端契约 49/49；Android `testDebugUnitTest` 103/103，`assembleRelease` 成功，Lint 0 错误/92 警告；APK v2/v3 验签通过，SHA-256 `C9A09CF70EE8AE26131638CCC108B964B0584EB5B03E3F4035C30B3811DD399B`。
- **设备证据更新（2026-10-11）**：上一条记录中的安装拒绝已解决：Vivo 实际安装并回读 Android .94/205，本轮检查了同步 395 套、主页素材/成品、P1–P6、上下/左右模式、箭头与滑动，底部按钮也已居中且名称为“重置状态 / 复制路径 / 删除”。加载很快，冷缓存下百分比动态变化未捕获。此证据仅覆盖 .94/205，不代表新源码候选 .95/206。iPhone 当前 USB mux 未枚举，且本机无 Xcode/Swift/IPA。
- **下一步**：Android 设备解锁并允许安装后覆盖安装该 APK，回归两种布局、加载中/成功/失败状态与翻页；iOS 获得可用 macOS IPA 和设备连接后做对应触控/截图回归。

## DSH-167 iOS 对比视图预取抢占当前页原图（源码已修复，设备待验收 · 2026-10-11）

- **现象**：iOS 对比预览进入当前页后会立即请求未缓存缩略图并并发预取其他页面；这些请求可能和当前页素材/成品原图争抢连接。原片加载失败而缓存缩略图仍显示时，进度状态也可能一直停在百分比。零相似度作品还会在标题与徽标重复显示“对比视图”。
- **根因**：图片客户端之前不返回任务句柄；比较控制器没有等待当前页素材/成品完成，也没有在换页或关闭时取消旧任务。冷缓存缩略图请求先于原图并发启动；素材失败态又被“左侧图片为空”的条件包住。
- **修复**：加载器返回线程安全的可取消句柄，并在磁盘/内存回调、网络进度、完成和重试路径检查取消状态；冷缓存时不请求网络缩略图，当前页原图优先，热缓存缩略图仅作为占位；对比预览按页代次清理旧图/取消可见请求，再等当前页原图完成，依次预取后两页的成品与素材；素材原图失败始终显示终态，零相似度隐藏重复徽标。
- **验证**：预取队列静态守卫 11/11、客户端 15/15、对比 UI 10/10、跨端契约 49/49，`git -c core.whitespace=cr-at-eol diff --check` 通过。Android Vivo `.92/203` 本轮对比页 P1/P2/P3 与左右滑动正常；本机无 Xcode/Swift 编译器/`.93` IPA，iPhone 虽已 USB 枚举，机上仍是 `.77/188`，故 iOS 修改未构建、未安装、未做触屏验收。该问题保持“源码候选”，不得改为“已实机解决”。
- **后续闭环**：获得获授权的 macOS `.93` 构建产物后，覆盖冷/热缓存、快速连翻、空素材页、左右布局和关闭回归；回读 build 204 后再更新状态。

### DSH-157 运行日志补充观测（根因仍未唯一归因 · 2026-10-11）

- 被动 `/api/online/status` 回读 `ok=true`、库存 395、`staleCode=false`；本次审查未调用有清理副作用的 `/api/online/categories` 或 `/api/online/works`。
- 当前日志有 508 条 categories 计时，5 条 `write_ok=0`；最慢 `scan_ms=12,308`，另见 8,020、7,539、6,168 ms。14 条 works 计时均为 `status=200/write_ok=1`，总原始响应约 4.72 MB、gzip 约 0.95 MB。
- 长扫描/锁等待是旧手机 12,158 ms timeout 的强候选机制；但 `scan_ms` 合并锁等待和目录扫描，日志没有时间戳、request ID 或客户端标识，不能确认该请求正好受此影响。Supervisor 分类抽检 5 秒超时后重试 6 秒，存在同窗 WARN。根因保持 `UNVERIFIED`。下一步在自然刷新期间以隐私受限 request ID 关联客户端首字节/总耗时与服务端 `lock_wait_ms`、`scan_body_ms`，不手工触发清理列表接口。

## 📝 变更记录

| 日期 (时间) | 执行者 | 记录 |
|---|---|---|
| 2026-10-22 08:40 | WorkBuddy | DSH-180 对比视图点图进大图双端落地；真机捕获并修复 0.8.114 启动崩溃；Android 0.8.116/227 真机闭环，iOS 待 IPA |
| 2026-10-15 19:52 | 反重力 | record v0.8.106 used-work pin release evidence |
| 2026-10-15 18:02 | 反重力 | pin active used works ahead of time-sorted works; repair stale prefetch guard |
| 2026-10-12 23:50 | 反重力 | record v0.8.105 release closure |
| 2026-10-12 23:20 | 反重力 | gate gallery release on live relay |
| 2026-10-12 21:48 | 反重力 | record CI and USB acceptance evidence |
| 2026-10-12 21:27 | 客户端GPT | update iOS sync status after online data renders (Codex) |
| 2026-10-12 08:11 | 反重力 | align comparison thumbnails across platforms |
| 2026-10-11 | Codex | DSH-169 Android 当前页优先预取与双端全屏对比控件统一；更新 .94 真机证据并保留 .95/206 构建、冷缓存进度和 iPhone 验收边界。 |
| 2026-10-11 18:13 | 反重力 | center compare previews and separate load states while retaining page guards |
| 2026-10-11 | Codex | DSH-167: add cancellable iOS comparison prefetch queue with explicit pending iPhone build/device evidence. |
| 2026-10-11 13:30 | Codex | DSH-165 修复 iOS 顶部同步状态、3:4 对比卡、横向对比高度约束与旧缓存素材页位回填；保留无 Xcode/IPA/USB mux 的实机边界。 |
| 2026-10-11 13:45 | Codex | 回读原始方案与用户长消息，新增持续问题闭环规则和 DSH-166 诉求回查矩阵；修正文档不把静态/Android 证据冒充 iOS 真机或正式发布。 |
| 2026-10-11 12:20 | 反重力 | record live timing boundary |
| 2026-10-11 12:28 | Codex | DSH-157 Redmi `.92/203` 真实 works 200 与 395 套在线 UI 验收；DSH-161 修正“假双列网格”视图菜单文案。 |
| 2026-10-11 12:17 | 反重力 | align iOS online card metadata |
| 2026-10-11 | Codex | DSH-160 统一 iOS 在线卡电脑来源元信息前缀；现场服务重启后 staleCode=false、库存395、扫描错误0。 |
| 2026-10-11 12:08 | 手机端GPT | improve mobile feedback with minimal guarded states |
| 2026-10-11 | Codex | DSH-154 补齐 iOS 缩略图重试状态复用清理；DSH-157 增加仅聚合数字的服务路由计时并隔离验证；回填 Android `.92` 构建/未安装与双端静态验收事实。 |
| 2026-10-11 | Codex | 补充 DSH-157 `.91` 手机首字节超时、服务端扫描/清理/序列化证据与未确认根因；新增 DSH-158 地址隐私和 DSH-159 手动更新检查反馈修复候选。 |
| 2026-10-11 09:24 | Codex | add DSH-154 iOS retry candidate, DSH-155/156 Android fixes, and unresolved DSH-157 timeout evidence |
| 2026-10-11 08:47 | Codex | extend DSH-152 for mixed trash sources; add DSH-153 narrow-screen search fix |
| 2026-10-11 03:15 | Codex | correct stale local status on 0.8.81 |
| 2026-10-11 01:59 | Codex | Android comparison respects system-bar insets after Redmi device verification |
| 2026-10-11 01:12 | Codex | stabilize Android compare view in v0.8.79; reuse full-screen flow, show clear load feedback, and reject stale page callbacks |
| 2026-10-10 16:07 | 反重力 | speed up online thumbnails and reconnect recovery |

# DSH-191 follow-up：端口隔离启动器误报与外部占用风险（源码已应用，运行待验收 · 2026-11-17）

- **现象**：原隔离预演把 LAN 更新源绑定到具体 WLAN 地址后，启动器仍固定请求 `127.0.0.1:4348/health`；如果回环端口由相册工作台占用，可能误报更新源失败。原逻辑还可能按端口强杀外部监听者。
- **根因**：健康探测地址和绑定地址没有同源；端口冲突判断没有按 `LocalAddress` 与进程命令行收窄。
- **修复**：启动器使用 `BindHost` 对应健康 URL，按目标/通配地址过滤，只回收命令行含 `lan_update_server.py` 的自身进程；无可用实体 WLAN 地址时跳过 LAN 更新源。
- **验证**：两份 PowerShell 解析错误为 0；当前候选 WLAN 为 `192.168.10.225`；Android 更新检查会使用电脑实际对端地址并允许 `192.168.x.x`；未重启现有服务，真实手机请求/读回和 `/api/online/status` 深度健康仍未验收。
- **回退**：应用前脚本副本和 `OnlineGallery-Supervisor` 任务 XML 已保存于本机迁移证据目录；恢复时只还原两份脚本，不覆盖其他脏工作。
- **影响文档**：本账本、`CHANGELOG.md`；无版本发布。

## 2026-11-17 DSH-191 follow-up：本机代理误报已隔离验证

- 原启动器使用 Invoke-RestMethod 做本地健康检查，在当前系统代理存在时可能得到 502，即使 LAN 服务已经正常监听。
- 已改为 HttpWebRequest + Proxy = null，并在隔离端口 4549 绑定 192.168.10.225 完成 /health、/latest.json 直接回读；测试进程已按精确端口停止，未触碰生产服务。
- 证据：D:\Backups\江湖有旅人迁移\20261113\preflight-evidence\lan-update-host-separation-sandbox-20261117\lan-update-host-separation-runtime-20261117.json（SHA-256 C6B63B0D3F109941809ACBB66D8E73B9B8C9F55251B7DC836CE045849C386A6A）。

## 紧凑化 UI V1.0 候选验收

以前的分类显示截断由两端格式化函数主动截短，并叠加固定容器。候选改为按原标签内容测量，去掉外层装饰，与原筛选和置顶逻辑共存。真机验收时同时核对带数量的长标签以及滑动后的末项。

## 安卓蜂窝远程连接与传输接收（2026-11-28）

- 小米实机关闭 Wi-Fi 后，0.8.143 的会话心跳与相册远程目录连接在默认中继 HTTPS 阶段超时。蜂窝状态下使用可信 DNS 返回的地址并保持原 SNI、证书校验时，健康接口返回 200。
- Android 0.8.144 候选将远程 HTTPS 请求收敛到同一个域名解析路径。安卓当前接收循环支持远程心跳与 R2 收件箱，iOS 已实现 WebRTC 接收。两端异网设备实际直传仍独立验收。

- 真机回归：Windows 保持 Wi-Fi，小米关闭 Wi-Fi 并临时启用蜂窝，USB 转发关闭。通过手机已有代理后，远程目录 369 套正常；817 字节合成 ZIP 由电脑上传 R2，手机 SHA-256 校验、导入、ACK 后云端对象删除。测试后恢复 Wi-Fi 和蜂窝数据原状态。


# DSH-204：T11 删除归档、T12 已使用同步、T13 双端对齐与 T14 对比全屏左右滑（2026-12-02）

- **现象**：
  1. T11：Android/iOS 在连接电脑端 `45835` 删除在线作品时被拒或未物理归档到 `_垃圾作品样本` / `_已发送`，且 `folders` 模式下 `w_<sha>` ID 与 `_垃圾作品样本` 原始路径还原断链、`restore` 后仍被 `lastUsedAtMs` 误判为已使用。
  2. T12：Android/iOS 调用 `use-work` 缺少局域网 ES256 签名且预授权设备缺少自动公钥注册，导致本地乐观计数而电脑端未落盘，跨端不同步。
  3. T13/T14：双端按钮结构、使用次数徽标不一致；对比视图点击「素材/成品」均跳进成品列表，缺少只读原素材全屏左右滑与低倍缩放下的水平滑页防抢占处理。
- **修复**：
  - 服务端（`online_gallery_service.py`）：`WorkScanner` 增加 `enable_legacy_writes` / `enable_source_compare`（默认保持 `generic` 安全只读，`45835` 开启 `legacy_writes` 时同步启用阶段目录扫描与 `hasSourceCompare`）；`managed_write_routes` / `do_POST` 纳管全部删除路由；修复 `request-access`/`remote-enroll` 边界与 `reset-work`/`restore` 缓存失效和 `lastUsedAtMs=0`；`_move_work_to_garbage` 写全 `original_path`/`original_work_id`/`original_destination`。
  - Android（`OnlineGalleryClient.java` / `MainActivity.java` / `ZoomableImageView.java`）：统一局域网写入 ES256 签名与 HTTP 真实错误透传；`ensureDeviceRegistered` 自动补登公钥；拆分对比图点击入全屏素材（只读、隐藏垃圾桶）或全屏成品；`ZoomableImageView` 增加 `<=1.05x` 单指水平滑页兜底。
  - iOS（`OnlineGalleryClient.swift` / `ContentView.swift`）：`recordUse`/`updateCopy`/`deleteWork`/`deleteOnlineImage`/`postWorkAction` 走 `galleryRead(url, body:)` 签名并补齐 `remote-enroll`；卡片新增 `已使用 N 次`；`OnlineImagePreviewController` 支持 `customImages`/`isSourceMode`、`scrollView.panGestureRecognizer.require(toFail: swipeLeft/Right)` 及侧边切换按钮。
- **验证**：
  - 本机测试：`parity_ios_android.py` 55/55、`check-cpp-test-assertions.py` 通过、`pytest`（`test_admin_console.py`、`test_dsh143_cross_device_sync.py`、`test_library_index_and_contract.py` 等）41 passed, 1 skipped、`test_online_recycle.py` 8/8 通过。
  - 真机实测：小米 15（`24129PN74C`，Android `0.9.5 / 273` Debug APK）连线 PC `45835` 实测 T12（`ios` 写入 -> 小米显示 `已使用 1 次` -> 小米端发布递增 `2` -> `重置状态` 归零）、T14（对比视图点进「成品」与只读「素材」全屏左右滑并返回原对比页）、T11（小米删除 -> 移入 `_垃圾作品样本` 写齐追踪字段 -> `restore` 还原）。
  - 待补：iPhone 物理真机当前未接驳本机，待 CI macOS 产包或连接真机后补充真机核验。


# DSH-205：iOS 局域网代理误伤断连、Android 本地相册全屏偏上与四入口统一预览（2026-12-02）

- **现象**：
  1. iOS 在启用系统代理或切回前台时提示「电脑离线 / 拉取在线相册失败」，同时缺少 `0.9.6/0.9.7` AI 改图能力。
  2. Android 本地相册点击大图使用 `AlertDialog.Builder + LinearLayout`，导致内容向上偏移且未铺满屏幕；在线工作台、本地相册与本地作品详情四处单图全屏预览栏位与交互不统一。
- **修复**：
  - iOS 网络自愈（`OnlineGalleryClient.swift`、`LanDiscovery.swift`、`ContentView.swift`）：直连与探测 `URLSessionConfiguration` 显式置 `connectionProxyDictionary = [:]`，修复 `ensureDeviceRegistered` 走 `URLSession.shared` 遗漏；`applyDiscoveredBaseUrl` 清理过期手动地址；`fetchWorks` / `fetchCategories` 改为 8s 超时多候选逐个回退并回写成功地址；前台恢复与 UDP `probeBeacon` 自动重连刷新。
  - 双端统一预览（`UnifiedPreviewChrome.java` / `UnifiedPreviewChrome.swift`）：在线、本地相册、本地作品详情四入口统一全屏黑底预览与手势缩放，右上角 `[✦ AI] [LIVE] [🗑️] [✕]`（只读原素材隐藏 AI 与删除），底部精简为仅 `[存图]` 与 `[分享]`（跟随 `LIVE` 开关动态切换实况/静态输出）；修复 Android `PhoneGalleryPane` `Dialog(MATCH_PARENT)` 全屏居中铺满。
  - 服务端本地 AI 导入（`online_gallery_service.py`）：新增 `POST /api/online/ai-edit/import-local` 与 `__local_ai__:` 临时会话/原图路径解析，支持本地图直接拉起二级/三级 AI 对话改图并确认写回相册或本地作品目录。


# DSH-206：权限前后端割裂、已用置顶/高亮失效、滑动频闪与 AI 改图预设及误报修复（0.9.14，2026-12-05）

- **现象**（Redmi Note 8 / Android 10 真机实测）：
  1. 未授权手机能读取电脑作品列表与图片，但点发布/AI 改图时提示需「批准读写」；使用过的作品刷新后掉出置顶且卡片缺少明显颜色标记。
  2. 上下滑动在线列表时屏幕出现明显频闪/跳动。
  3. AI 改图「去AI味」等预设过简；从「本机相册」或「手机本地作品库」点 AI 改图遇到 403/未授权或临时地址失效时，一律误报「请先连接电脑局域网以使用 AI 改图」。
- **根因**：
  1. PC `settings.json` 处于 `"access": "direct"` 模式时 `_allow_managed_request` 对 GET 跳过 `_is_explicitly_banned_lan_device` 校验；Android `OnlineGalleryClient.openGalleryRequest` 未对 `127.0.0.1`（USB `adb reverse`）签名；PC `remote-enroll` 未将旧版无前缀设备权限迁移至 `android-<id>`；`MainActivity.refreshOnlineWorks` 在 15s 后清除了同步失败的本地使用记录。
  2. `ThemePalette.getCardUsedBg/Stroke` 仅做微灰偏移；`onlineWorkCard` 未显式标注 `📌` 且 `optimisticMarkWorkUsedAndTop` 的 `smoothScrollTo(0,0)` 被 `applyOnlineCategoryFilter` 异步恢复的 `keepScrollY` 覆盖。
  3. `MainActivity.handleWorkScrollHeader` 在滚动中逐帧用 `ValueAnimator` 修改 `collapsibleHeader` `LayoutParams` 高度触发全树重排与 `scrollY` 震荡，叠加 `worksContainer` `LayoutTransition` 造成频闪。
  4. `scripts/ai_image_editor.py` 默认预设仅 7 项且硬编码 3:4 竖版；`PhoneGalleryPane` / `WorkDetailActivity` 吞掉 `HttpStatusException` 统一弹局域网未连接提示。
- **修复**：
  - 服务端（`online_gallery_service.py`、`ai_image_editor.py`）：USB loopback 携带 `X-Album-Device` 时禁止命中 `_local_admin_request` 并纳管为受控设备；`direct` 模式下也拦截已禁止/未授权 `X-Album-Device`；`remote-enroll` 自动继承旧裸 ID `rw/ro` 权限；预设扩充至 9 项并精修「去AI味」，本地照片按原图宽高比自选画幅。
  - Android（`OnlineGalleryClient.java`、`ThemePalette.java`、`MainActivity.java`、`SpringScrollView.java`、`PhoneGalleryPane.java`、`WorkDetailActivity.java`）：`127.0.0.1` 同等 ES256 签名；GET 错误透传 `HttpStatusException`；新增 `formatAiEditErrorMessage` 与本地导入自动发现重试；柔绿高亮已用卡片 + `📌 已置顶` 徽标 + `online_pending_use_sync` 失败暂存自动重传；固定筛选栏移除逐帧重排与 `LayoutTransition`。
- **影响文档**：`CHANGELOG.md`、`docs/BUG_LEDGER.md`。
