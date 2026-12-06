# 2026-12-06 多电脑防串台绑定、长按切换电脑与电脑端弹窗审批（0.9.18）

## 手机上看得到的变化

- 🔒 **多电脑防串台绑定与自定义电脑名称**：手机连接电脑后自动锁定目标主机，未授权设备保持空白不泄露内容；电脑端可随时修改本机名称，轻松区分多台工作电脑。
- 🔄 **左上角长按切换电脑**：长按标题栏或点击离线卡片上的切换按钮，即可查看并切换多台局域网电脑，支持一键刷新与重新自动发现，无需手动输入地址。
- 💬 **电脑端右下角弹窗一键审批**：未授权手机点击申请权限后，电脑右下角会立即弹出交互通知，支持直接点击允许、拒绝或跳转到设备权限管理页。
- 📡 **局域网自动发现增强**：自动过滤虚拟网卡干扰并清理旧连接缓存，同一无线网下打开应用即可自动搜到并连回目标电脑。

影响文档：CHANGELOG.md

# 2026-12-05 修复苹果端应用内检测更新与 SideStore 局域网更新源跳转（0.9.17）

## 手机上看得到的变化

- 📲 **修复苹果端「设置 → 检查更新」无法跳转更新的问题**：优先通过电脑局域网中转读取 `/latest.json` 与 `/altstore.json`（无需手机翻墙），正确识别并一键拉起 **SideStore**（支持一键添加局域网更新源或打开 SideStore 更新，保留 AltStore 兼容）。
- 🏠 **电脑端局域网更新源直连重写**：`/altstore.json` 现在自动将 IPA `downloadURL` 改写为电脑局域网地址 `/download/ipa`，让 iPhone SideStore 在同一 Wi-Fi 下无需代理也能拉取新版 IPA。

影响文档：CHANGELOG.md

# 2026-12-05 全端深浅色主题细节打磨、季节筛选修复与全功能交互体检（0.9.16）

## 手机上看得到的变化

- ☀️ **彻底修复浅色模式适配与 MIUI 强制暗色反色**：安卓手动选「浅色模式」时禁用系统 Force Dark，顶部返回箭头、设置页「分享时自动转实况」副标题、浮动菜单（视图/排序/主题选择）与所有弹窗文字均可清晰辨认。
- 🌙 **深色模式与玻璃风格全面校准**：修复双端卡片已用柔绿底色/描边、状态栏浅色内容样式、对比预览与详情页文字对比度、弹窗输入框文本可读性，以及苹果切换深浅色后动态边框即时刷新。
- 🏷️ **修复作品季节标签筛选显示为 0 的问题**：电脑端归一化中英文季节标签并补齐标签投影，双端筛选面板现在能准确显示「冬季 / 秋季 / 夏季 / 春季 / 四季通用」真实数量并正确匹配。
- 🧭 **补全交互细节与防卡死保护**：为传输助手补上左上角返回按钮；本机相册补齐排序/筛选组合持久化；多选分享后自动退出多选；AI 改图详情替换后同步刷新原图缓存，聊天生图轮询遇短暂波动自动重试并在失败后解锁发送/确认按钮。

影响文档：CHANGELOG.md

# 2026-12-05 修复未授权设备误报电脑离线与权限状态精确展示（0.9.15）

## 手机上看得到的变化

- 🔒 修复未批准或被禁用手机在读取电脑相册返回 HTTP 403 时，顶部误显示「电脑离线」且继续尝试远端目录的问题，现在清晰提示「设备未授权 · 查看」。
- 💡 修复手机端局域网异常参数顺序，使「只读权限 / 待批准 / 网络未连通」三种错误准确分流展示，点击「AI 改图」不再把权限拦截误报成未连局域网。

影响文档：无（仅修复 Android 端 HTTP 403 权限异常参数顺序与远端目录回退判断）

# 2026-12-05 权限一致性加固、已用置顶高亮、丝滑滚动去频闪与 AI 改图预设升级（0.9.14）

## 手机上看得到的变化

- 📌 修复已使用作品在权限待批准或刷新后置顶与高亮消失的问题：已用卡片显式标注 `📌` 与柔绿背景/描边，点击置顶稳定滚动回顶部；未获读写权限时暂存本机置顶并在授权后自动补齐同步。
- ✨ 彻底消除在线作品列表上下滑动时的频闪与抖动：固定顶部筛选栏避免逐帧重排，关闭列表容器闪烁过渡动画并平滑回弹手势。
- 🔒 统一数据线与局域网的电脑相册读写权限校验：未授权或被禁止设备无法再读取电脑图片；历史已授权老设备升级后自动无缝继承原权限。
- 🎨 升级「AI 改图」9 项精细预设（大幅强化「去AI味」，新增「去杂物路人」「自然光线」），自动匹配横竖方画幅，保留手写补充词，并准确提示权限或网络连接状态（不再一律误报未连局域网）。

影响文档：CHANGELOG.md、docs/BUG_LEDGER.md

# 2026-12-05 AI 改图高清居中预览、对比翻页防误触与报错清晰化（0.9.13）

## 手机上看得到的变化

- ✨ 修复点击「AI 改图」时预览图模糊与重影问题，现在自动加载高清原图并缩小居中停留在面板上方，圆角更干净。
- 👆 修复对比视图底部「上一页 / 下一页」贴近手势条导致点不灵的问题，放大点击热区并预留底部安全边距。
- 💡 优化 AI 改图提交失败时的文字提示，设备重装待批准或电脑号池异常时一眼看懂具体原因。
- ⚡ 优化电脑相册后台服务启动优先级，彻底消除高负载下扫描卡顿与重启。

# 2026-12-04 局域网零云端消耗、苹果秒开提速与免重装图片加工（0.9.12）

## 手机上看得到的变化

- 🏠 在家连 Wi-Fi 看图传图全程局域网直连，云端请求自动休眠归零，不再白耗 Cloudflare 免费额度。
- 🚀 修复苹果端默认选路与钥匙串重复读取卡顿，作品列表与缩略图加载速度大幅提升。
- 🎨 轻量版「图片加工」支持设置页一键激活预览，不用重新安装 App 即可实时调整与分享。
- ✨ 优化作品卡片标题两行展示与云端 Emoji 发布说明排版，名称清晰、三端更新说明一眼看懂。

# 2026-12-04 云端省流百倍优化、苹果端修复与极简增强组件统一（0.9.11）

## 手机上看得到的变化

- 彻底解决后台空闲轮询消耗云端读取额度的问题，在家连局域网时自动零消耗休眠，远端同步和连接更稳更省额度。
- 安卓与苹果设置页统一加入增强组件说明与按需加载管理，手机日常保持 1.47 MB 级极简清爽，需要时直接在应用内按需加载。
- 修复苹果端筛选清空异常并升级苹果与安卓到同一最新版，双端界面排版和按钮位置更顺手。

# 2026-12-04 工作相册极致轻量化与顺滑体验升级（0.9.10）

## 手机上看得到的变化

- 安卓安装包默认采用极速轻量版，安装包体积大幅缩小，安装和更新更快更省空间；需要跨网直连或本地图片加工时，可在「设置 → 增强组件（按需下载）」一键下载切换完整增强版，原有相册与设置全部保留。
- 优化作品卡片底部按钮排版与大图预览流畅度，按钮居中对齐不偏位，缩略图与列表滑动更丝滑跟手。
- 修复作品使用状态同步、重置权限拦截保护、单图删除回退以及 AI 改图输入法遮挡与连续修改体验。
- 优化电脑端右键直发手机与旧版残留清理体验，局域网与跨端协作更稳定。

## 2026-12-02 · Android / iOS 0.9.8 (276) · iOS 局域网断连自动恢复、本地相册全屏对齐与四入口统一单图预览

- **iOS 局域网自动恢复与代理绕过**：`OnlineGalleryClient.swift` 与 `LanDiscovery.swift` 为直连会话与 `/24` 探测会话显式禁用系统代理（`connectionProxyDictionary = [:]`），清理失效手动地址并支持 `fetchWorks` / `fetchCategories` 8s 超时多候选自动回退自愈；`ContentView` 返回前台或收到 UDP 45832 `probeBeacon` 时自动重连并刷新在线列表。
- **Android 本地相册全屏预览偏上与遮挡修复**：`PhoneGalleryPane.showPhotoPreviewDialog` 从 `AlertDialog.Builder + LinearLayout` 改为全屏沉浸式 `Dialog + FrameLayout + ZoomablePhotoView`，彻底消除图片上移与未铺满问题。
- **双端四入口统一单图预览与本地 AI 改图闭环**：抽离共享 `UnifiedPreviewChrome`（Android / iOS），统一在线工作台与本地相册/本地作品详情的単图全屏浏览界面：右上角 `[✦ AI] [LIVE] [🗑️] [✕]`（只读原素材自动隐藏 AI 与删除），底部精简为仅 `[存图]` 与 `[分享]`（紧跟当前 `LIVE` 开关动态输出实况/静态原图）；`online_gallery_service.py` 新增 `POST /api/online/ai-edit/import-local` 与 `__local_ai__:` 临时单页会话支持，打通本地图片上传、AI 改图与确认写回相册/本地目录。

## 2026-12-02 · Android / iOS 0.9.7 (275) · AI 改图候选对比新增「上下同框 / 左右并排」切换

- **AI 改图候选对比双向布局**：Android（`MainActivity.java` `showComparePair`）与 iOS（`ContentView.swift` `OnlineAiComparePairController`）的 `对比` / `与正式版对比` 视图对齐原生 `对比视图` 体验，顶部新增 `上下同框` ↔ `左右并排` 切换按钮、安全区适配与底部 `正式原图` / `候选图` 角标，`parity_ios_android.py` `C32` 同步加固双端对等门禁。

## 2026-12-02 · Android / iOS 0.9.6 (274) · T15 离线相似度参考与 T16 手机端三级 AI 对话改图

- **T15 离线原素材与成品参考相似度提示**：新增 `ai_image_editor.compute_work_similarity`（dHash + 4x4 局部块感知相似度 + RGB 直方图分布）及只读接口 `GET /api/online/compare-similarity`（结果落盘缓存、不阻塞对比看图）；Android `showOnlineCompareDialog` 与 iOS `OnlineComparePreviewController` 异步展示页级 `参考 XX%` 非阻塞参考角标与说明弹窗。
- **T16 手机端三级 AI 对话改图与确认替换（不直接覆盖原图）**：
  - 电脑端新增 `ai_image_editor.py` 与 `/api/online/ai-edit/{presets,session,generate,task,candidate,confirm}` 接口，复用本机免费 Magpie 图片引擎（`gptfree-pool/gpt-image-2.6`，`$0` 费用），按 `(workId, pageIndex)` 持久化独立单页会话与候选缓存，未点击 `确认替换` 前绝不改动正式文件；确认替换时执行图片完整性校验、期望基线冲突检查、`_ai_edit_history/` 历史备份及递增命名 `<baseStem>（修改版N）.<ext>` 并刷新索引与缓存。
  - Android（`MainActivity.java` / `OnlineGalleryClient.java`）与 iOS（`ContentView.swift` / `OnlineGalleryClient.swift`）同步上线一级预览入口（右上角 `✦ AI` + 底部 `✦ 这张图哪里需要修改？`，只读原素材模式隐藏）、二级快捷输入与 7 项质检预设/+自定义/单键直发面板、三级单页独立对话/候选预览/正式对比/确认替换流程。

## 2026-12-02 · Android / iOS 0.9.5 (273) · 双端删除归档、已使用同步与对比全屏手势收尾

- **V19 / T01 / T02 / T04 / T10 合流收尾**：同步版本至 `0.9.5 (273)`，保持签名密钥隔离、原图就绪退避与传输可靠性改进。
- **T11 双端删除与电脑端归档闭环**：将 `/api/online/delete-work`、`/api/online/delete`、`/api/online/delete-image` 与 `/api/online/delete-single-image` 纳入 ES256 局域网写入签名路由与 `legacy_writes` 分发开关；Android 与 iOS 补齐局域网 POST 签名、真实 HTTP 错误解析（禁止 403 只读被降级/吞错）及幂等删除；电脑端 `folders` 模式下补齐 `w_<sha>` 与原目录名映射、`quality_tag.json` 原路径留痕及 `restore` / `reset-work` 的 `lastUsedAtMs` 清零。
- **T12 跨端已使用状态同步**：Android 与 iOS 补齐 `use-work` / `update-copy` 局域网签名及 `/api/online/remote-enroll` 静默公钥注册；iOS 卡片顶部对齐展示 `已使用 N 次`；电脑端写入后即时失效线缆缓存并返回最新计数。
- **T13 双端界面与交互对齐**：补齐 Android `reset/copyPath/delete` 平铺结构、`55/55` 双端一致性门禁（含 `C28/C29/C30`）。
- **T14 对比视图点击进单套全屏左右滑**：拆分对比预览「素材」与「成品」点击行为，点击「成品」可左右滑切换本套成品（保留删除入口），点击「素材」进入只读原素材全屏左右滑（隐藏删除按钮并显示 `素材 P x / N`），退出后回到原对比视图分页。
- **验证边界**：小米 15（`0.9.5/273` Debug APK）经 ADB 真机实测通过 T11/T12/T14 全链路；iOS 已通过静态语法、双端门禁与服务端签名契约测试，待连接 iPhone 真机或安装 CI 构建 `.ipa` 复核。

# 2026-12-01 团队工作相册连接与传输体验升级（Android 0.9.4）

## 手机上看得到的变化

- 新增连接方式设置，可清晰查看和切换局域网直连、远程直连与云端中转状态。
- 新增云端存储与传输用量明细，云端中转默认关闭，避免超出免费额度产生额外费用。
- 优化作品卡片底部按钮排版与页面流畅度，浏览大图与操作更顺手。
- 提升局域网与跨网络拉取电脑相册的稳定性，减少等待和断连重试。

## 变更说明

- 影响文档：无（沿用 V19 正式实施合同与既有维护文档）。

## 安全发布 · Android / iOS 0.9.3 (270) · 签名密钥轮换

- 移除公开源码中的 Android 签名库和硬编码口令；发布签名材料由 GitHub Actions Secrets 注入，源码快照不再携带私钥。
- Android 通过 APK v3 签名 lineage 将 Android 9 及以上设备迁到新证书；Android 8.0/8.1 保留旧签名兼容路径。CI 对 API 26–36 分段验签。
- 旧签名材料曾公开，按已泄露密钥处理；API 26–27 在停用兼容支持前仍使用旧证书。
- 同步发布 LiveStudio 1.1.1 (5)，使用独立签名 lineage；保留各应用原包名和升级路径。
- 影响文档：LiveStudio README、MAINTAINER_HANDOFF、SOURCE_BUILD_AND_RECOVERY、SECURITY。

## 开发候选 · Android / iOS 0.9.2 (269) · iPhone 本机接收记录

- 从该版本起，iPhone 用量页显示本机成功接收的在线相册原图、作品视频、实况素材与云端文件用量；以前尚无记录的项目显示未知。
- 图片加工与传输用量使用可滚动弹窗，按钮固定在操作区。分享参数保留原有拍摄信息，原图带坐标时可保留，也可单独关闭地点。
- 加工管线 1.1.0 调整低强度细节计算的舍入，保留旧版本预设兼容，并逐项验证 11 个手机算子有输出效果。
- 影响文档包括维护交接和验收记录。此版本继续留在候选阶段。

## 开发候选 · Android / iOS 0.9.1 (268) / 电脑服务 1.2.18 · 设置与传输用量整改

- 图片加工改为可滚动的独立页面，保存、取消与预览各有明确入口；预览与分享使用相同加工器。
- 传输用量区分历史、授权配置、电脑统计和手机云端可达性。刷新有独立超时和重试，缺字段显示未知。
- 电脑统计读口复用已配对设备的局域网签名校验，iOS 统计请求复用同一签名入口。源服务 1.2.17 的这一读口仅能从电脑本机读取。
- Android 工具弹窗使用集中选择的经典或玻璃配色，深浅模式分别匹配。影响文档包括维护交接和整改验收记录。

## 开发候选 · Android / iOS 0.9.0 (267) · 独立图片加工核心

- 相册设置新增分享加工开关、强度与算子配置。共享核心和 Windows 离线 CLI 支持派生文件导出及 SHA-256 加工清单。
- 影响文档包括维护交接及共享核心使用说明。正式测试结果以候选构建和真机记录为准。

## 2026-11-28 · Android / iOS 0.8.155 (266) · 手机访问申请

- 已配对手机沿用现有授权。新手机从未授权提示主动申请，收到电脑确认后提示待审批；电脑批准后从同一位置完成连接。

## 2026-11-28 · Android / iOS 0.8.154 (265) / 电脑服务 1.2.17 · 局域网重置

- 已授权手机可在同一局域网重置状态。电脑校验本次操作与请求正文，继续沿用原有作品确认和重置逻辑。

## 2026-11-28 · Android / iOS 0.8.153 (264) / 电脑服务 1.2.16 · 授权后的局域网读取

- 已授权设备在 Wi‑Fi 下优先尝试局域网，读取失败后再尝试远程。切换网络后前台在线相册重新读取。
- 用设备原有配对密钥核验局域网作品读取请求。旧设备未授权时不能读取，电脑仍可从权限页批准。
- Android 首次申请从设备当前身份存储读取标识，兼容原有配对。已有凭证且读取成功时无需重复申请。

## 2026-11-28 · Android / iOS 0.8.151 (262) · 未授权状态操作

- 点击未授权状态可查看电脑审批位置。批准或恢复访问后，可在同一提示里重新检查授权。

## 2026-11-28 · Android / iOS 0.8.150 (261) · 相册访问状态

- 将相册服务拒绝和云端设备停权显示为「设备未授权」。保留已有本地快照，明确提示其来源。
- 局域网发现完成后继续读取，只有成功读取作品目录才显示已连接。

## 2026-11-28 · Android / iOS 0.8.149 (260) / 电脑服务 1.2.15 · 设备授权候选

- 电脑本机可在 `http://127.0.0.1:45835/device-permissions` 审批配对申请，并暂停或恢复已配对手机的远程访问。
- 局域网在线相册暂时仅公开发现信息和配对申请。作品读取和操作要求受控通道，已配对手机可使用已认证的远程相册。目录图像直连要求明确批准。
- Android 区分未授权与电脑掉线。升级保留已存在的手机缓存、作品和本机操作。

## 2026-11-28 · Android 0.8.148 (259) / 电脑服务 1.2.14 · 高清对比优先直连

- 安卓读取远程目录后协商可复用的 WebRTC 通道。高清查看优先用已就绪通道，未就绪或未在短时限完成则走现有 R2。保持文件大小及 SHA-256 校验。
- 影响文档：README、ALBUM_WORKFLOW_DESIGN、REMOTE_PROTOCOL_V1、P2P_DATA_PROTOCOL、MAINTAINER_HANDOFF。

## 2026-11-28 · 电脑服务 1.2.13 · 远程对比首屏加速

- 后台成对预热作品首张素材和成品缩略图。打开高清图时，电脑可经现有 WebSocket 接到拉取任务并即时开始处理，HTTPS 待办轮询兜底。高清文件按原字节读取与校验。
- 影响文档：README、ALBUM_WORKFLOW_DESIGN、REMOTE_PROTOCOL_V1、MAINTAINER_HANDOFF。

## 2026-11-28 · Android / iOS 0.8.147 (258) · 远程原素材对比

- 电脑服务 1.2.12 将现有逐页素材标识同步到远程目录，保留缺页。手机按需读取素材缩略图和高清原文件，沿用现有 R2 校验与回执清理。优先处理用户点开的按需请求。
- 影响文档：ALBUM_WORKFLOW_DESIGN、REMOTE_PROTOCOL_V1、BUG_LEDGER、MAINTAINER_HANDOFF、README。

## 2026-11-28 · Android / iOS 0.8.146 (257) · 远程入口故障切换候选

- 电脑服务可下发由工作区根身份签名的备用 HTTPS 入口。手机主入口网络故障后在备用入口重新建立会话。权限拒绝仍按服务端结果处理。
- 影响文档：REMOTE_PROTOCOL_V1、MAINTAINER_HANDOFF、BUG_LEDGER、README。

## 2026-11-28 · Android 0.8.145 (256) · 蜂窝 P2P 接收候选

- 恢复安装包内的 WebRTC 作品接收，使用已有认证信令、文件帧及作品库导入。验证身份、大小、偏移与 SHA-256，落盘后回 ACK，结束时关闭信令会话。关闭自动接收后停止 P2P 收件。
- 影响文档：P2P_DATA_PROTOCOL、REMOTE_PROTOCOL_V1、MAINTAINER_HANDOFF、BUG_LEDGER、README。

## 2026-11-28 · Android 0.8.144 (255) · 蜂窝远程相册与中继

- 安卓默认 Cloudflare 中继域名通过 HTTPS DNS 获取 IPv4 地址，查不到时回退系统 DNS。HTTPS 主机名、证书校验和远程身份认证保持原口径。默认中继直连探活失败时，可使用经同域 HTTPS 探活确认的现有本机 HTTP CONNECT 代理。
- 云端会话、目录、缩略图和分片下载共用解析路径，保留 Range 续传和 SHA-256 校验。
- 影响文档：REMOTE_PROTOCOL_V1、BUG_LEDGER。

## 2026-11-28 · Android 0.8.143 (254) · 相册卡片排版

- 在线与本地作品卡的重置状态、复制路径、删除均分三列，文案胶囊减轻可见高度并整行居中。窄屏按实测宽度折行，点击与长按沿用现有行为。
- 影响文档：ALBUM_WORKFLOW_DESIGN。

## 2026-11-28 · 团队工作相册紧凑化 UI 精修 V1.0 · 候选

- Android / iOS 候选版本 0.8.142 (253)。三模式选择沿用原组件，右侧独立点击的发送、回收站与设置共用一个胶囊。文件浏览保留在本地状态行。在线模式的顶栏回收站直达电脑，进入后可切换到手机回收站。
- 分类改为内容宽度及横向滑动，保留数量、筛选与置顶。连接短状态来自作品请求结果，离线仍可读已有快照。保留 LIVE、图片对比、底部三项原有操作，以及文案长按预览和原有分享回调。
- 五个精确匹配的历史文案标识使用短按钮名。历史机标仍进入原复制、分享和记录链路。本地精确点击状态加入现有作品状态，线上按原标签区分。
- 作品标签从现有元数据按维度只读投影，经 LAN 和 R2 目录传输。缺失字段显示未分类。影响文档：ALBUM_WORKFLOW_DESIGN、REMOTE_PROTOCOL_V1、MAINTAINER_HANDOFF、闭环清单及 README。

# 2026-11-27 LIVE 快捷设置与处理引擎偏好（源码候选）

- 两个 App 的主要效果选择入口改为共享轻量原生菜单；团队相册第三位几乎静止保持原顺序，关闭项单列末尾，设置页同步轻量选择器。独立工坊设置主菜单也复用，次级幅度/画质等系统弹层待后续统一。
- 设置增加三种引擎偏好（智谱优先、仅本地、Google Flow）；默认未来 AI 策略为智谱优先，当前手机实际只运行本地，不发送照片。真实 provider 适配、鉴权/授权/费用、失败降级与时延验收尚未接入。
- 不强制手机识别拼图，人工选择几乎静止。延续高清原图、已有实况直通与现有封装。
- 纯 Java 路由策略 48 种组合 + 2 个默认值隔离测试通过；原生构建和手势验收未执行，非发布版本。
- 影响文档：本日志、README、MAINTAINER_HANDOFF、TEST_PLAYBOOK、LIVE_QUICK_MENU_ENGINE_DESIGN.md、独立工坊 README。

# 2026-11-27 LIVE 胶囊轻量交互（云端源码候选）

- Android/iOS 共用 LiveQuickMenu 原生组件；团队工作相册保留轻点开关，长按展开、滑选、高亮、触觉反馈、松手提交，停留长按可再点击，空白取消。独立工坊新增 LIVE 效果入口，仍保留明确的“存实况/分享实况”操作，本轮不修改其原图分享语义。
- 参考 FlClash 的浮动表面、紧凑菜单和中性色选中层；独立原生实现，不复制 Flutter 源码。iOS 使用系统材质模糊与弹簧；Android 使用半透明圆角表面、细边与缓动（不声称是真实背景模糊）。不引入第三方 UI 库，不重写全 App。
- 仍保留 10 种运镜、第一位自然手持微动推荐、第二位自然推近轻晃侧移、第三位几乎静止。手机不自动猜测拼图，手动选择几乎静止即可保持构图。生成/封装与网络协议不变。
- 验收边界：云端源码候选，尚未构建 Android/iOS 或实际验证拖动、旋转、系统返回、VoiceOver/TalkBack、深浅色、窄屏/大字。新增控件应在实机验证后才合并发布；不得描述成已上线。
- 影响文档：README、CHANGELOG、MAINTAINER_HANDOFF、TEST_PLAYBOOK、独立工坊 README。下一步：处理引擎能力门控与复用设计规范。

# 2026-11-27 实况第10预设源码候选（尚未发布）

- 第二位新增 `handheld_push_drift_v1`「自然推近·轻晃侧移」；原第一位、原九种模式和推荐默认 1.018 / 1.6s 保留。
- 来源：两个2秒、30fps参考视频的全局相似变换估计平均值；60帧关键点取6位小数，时长变化按归一化时间线性插值。默认峰值倍率1.116（近似参考1.1155），默认2秒，允许调至1.12。画面中心输出位移转换为裁切偏移，限于有效裁切区，避免露黑边。旧渲染模式仍沿用原上限。切入/退出新模式时设置对应默认幅度与时长；保留其他模式原有设置逻辑。
- 简化：复用共享 Android/iOS 核心、电脑 FFmpeg 与现有选择器，不增加服务、网络请求或新依赖。防呆：裁切限制、归一化时长、现有封面与编码逻辑不动；不自动覆盖原文件。选择有原即时反馈；新模式仍为纯本地模拟，不宣称为实拍或保证平台识别。
- 新模式独立三档：柔和5.8%/2秒、参考原版11.6%/2秒、明显12%/2.2秒；旧模式三档不变。独立云沙盒以相同60点表达式运行 FFmpeg 7.1.5 实际生成480×640、30fps、2秒、60帧的测试视频（非仓库整套测试）。全部60个关键点满足无黑边裁切边界，未对手机端预览/渲染做实机验收。
- 边界：本次云端源码候选，完整 Android/iOS/PC 构建、各入口预览一致性、真机、发布/版本索引均未验收；正式版本号暂不变，不发包。原软件其它预设存在共同余弦/正弦基础，但保持兼容，不删除。
- 拼图独立微动为另一个实验方向：固定格子与文字层，分格渲染独立运动后合成视频；已有原图分层优先，扁平拼图需手动确认分格/文字遮罩及修复效果；先验收样片再集成，不加入本次正式预设。
- 影响文档：README、CHANGELOG、MAINTAINER_HANDOFF、TEST_PLAYBOOK、独立工坊 README；不修改网络协议、发布索引或生产环境。

# 2026-11-27 跨网络作品传输、Cloudflare R2 复用与原画质无损实况升级（服务端 1.2.8 / Android 0.8.139(250) / iOS 0.8.139(250) / 独立实况工坊 1.1.0(4)）

## 手机与电脑看得到的变化

- **跨网传输策略、R2 复用与受控远程在线相册**：
  - Cloudflare Worker + DO + R2（`zwm-device-share-relay`）升级多目标 R2 对象单次上传引用计数复用、HTTP `Range` 206 断点续传、`/v1/stats` 流量与 R2 免费额度/预估成本监控，以及严格仅限已授权设备证书访问的远程在线相册 `/v1/catalog/*`（目录、缩略图 LRU 上限 1200、按需无损原图拉取且 `ACK` 后立即删 R2 临时文件）。
  - 电脑端 `online_gallery_service.py`（`1.2.8`）集成 `RemoteCatalogBridge`，同一 Wi-Fi 下自动为手机签发 ES256 成员凭证（`/api/online/remote-enroll`）并暴露 `/api/online/transfer-stats`。
  - Windows 中控与 Android / iOS 设置页新增 **5 种传输策略**（自动选择 / USB 优先 / 局域网优先 / P2P 优先 / R2 云端优先），并向手机端提供 **流量与 R2 统计面板**（含 R2 出站下载免费提示与估算免责声明）；Android 纯 Java 恢复并升级跨网 Cloudflare 中继接收与断点续传，同时在离线脱离局域网时自动切换远程在线相册浏览与按需拉取原图。
- **双端统一无损静态封面实况核心 + 3 档动态画质**：
  - 抽取统一共享实况核心模块 `tools/live-photo-core/`（Android `:live-core` / iOS 共享 Swift 源码），同时服务于「团队工作相册（`0.8.139`）」与「独立实况工坊（`1.1.0`）」。
  - JPEG（Android/iOS）与 HEIC（iOS）静态封面改为元数据无损封装（不解码重压缩、不缩放裁剪、完整保留原分辨率与 EXIF 方向/ICC）；非 JPEG/HEIC（如 PNG/WebP）回退全分辨率 `q=98` 高质量编码并标注 `reencodeReason`。
  - 动态视频新增 3 档画质（流畅 `1080P` / 高清 `1440P` [默认] / 原画 `2048P`）及编码器自动降级（`ORIGINAL -> HD -> SMOOTH`），保持 9 种微动预设（默认 `natural_hold` / `1.018` / `1.6s` / `30fps`），决不强行放大低清原图；批量转换支持单张失败重试与无损结果提示。

# 2026-11-27 团队工作相册体验深度打磨：大图原生手势/实况预览、无限删选与顶部自动折叠（Android 0.8.138(249) / iOS 0.8.138(249)）

## 手机上看得到的变化

- **手机相册大图浏览器原生级升级**：支持左右滑动直接切图、双指捏合缩放、双击放大/还原、放大后拖拽看细节、未放大时下滑手势关闭；顶部新增 `LIVE` 动图开关，点开静图或实况照片可直接实时预览微动效果。
- **工作区顶部状态栏新增 `LIVE` 轻巧胶囊**：电脑在线与手机本地作品区状态栏右侧随时可见当前实况开关（`● LIVE 开` / `LIVE 关`），轻点一键开关分享自动转实况，长按直接切换 9 种动态效果。
- **多选与删图解除 18 张限制 + 日期标签 + iOS 分册**：长按连选与批量「删除」不再受 18 张限制（仅在「原图 / 存实况 / 分享实况」超过 18 张时弹窗提示）；网格滑动时顶部浮现当前照片日期（今天/昨天/月日），iOS 新增「全部照片 ▾」相册分册选择。
- **收紧顶部空白并支持下滚折叠**：继续保留顶部 `[💻 | 📱 | 🖼️]` 三模式直切胶囊；空白副标题自动隐藏不占位，双筛选栏与搜索行随作品列表向下滑动自动收起、上滑瞬间回弹。
- 影响文档：无。

# 2026-11-27 团队工作相册合入「手机相册」3 模式直切与本地 1440P 硬件实况主力引擎（Android 0.8.137(248) / iOS 0.8.137(248)）

## 手机上看得到的变化

- 顶部导航栏升级为 **3 模式直切胶囊**：`💻 电脑在线` · `📱 手机本地库` · `🖼️ 手机相册`，点任意图标一键直达；同时把悬浮提示（Toast）统一下沉到底部，彻底避免遮挡顶部功能按钮。
- 正式合入原「实况工坊」成为「**手机相册**」模式（已同步放开 Android 仅读图权限 `READ_MEDIA_IMAGES` / `READ_MEDIA_VISUAL_USER_SELECTED` 与 iOS `NSPhotoLibraryUsageDescription`）：支持相册分组筛选、点击看大图、系统修图（Android `ACTION_EDIT`）、删除、原图分享，以及长按拖动 + 多选状态横划批量连选与边缘自动滚屏。
- 手机端硬件实况渲染升级至 **1440P 浮点亚像素采样**（Android OpenGL ES 2.0 + MediaCodec / iOS CoreGraphics sub-pixel + AVAssetWriter，最高 8 Mbps），并作为全模式主力引擎：电脑在线静图作品、手机本地作品库与手机相册三端分享时均在手机本地直出，不再依赖电脑 FFmpeg 现烤。
- 影响文档：无（沿用现行三端发版流程与隐私说明，手机本地实况升级为主力引擎，不改变服务端与接口契约）。

# 2026-11-26 实况动态自然度精调与手机端效果直选（服务端 1.2.7 / Android 0.8.136(247) / iOS 0.8.136(247)）

## 手机上看得到的变化

- 手机设置页「**分享时静图自动转实况**」改为“点开关控制开启/关闭，点文字直接选择 9 种实况动态效果”（默认推荐更克制的「自然手持微动」或「几乎静止」，并同步到电脑引擎，去掉生硬用词）。
- 实况微动引擎大幅降低默认晃动幅度与时长：默认由 1.06 倍 / 2.5 秒下调至 **1.018 倍 / 1.6 秒**，并升级 3 倍超采样缓入缓出插值，消除过大推拉与像素抖动，更接近真实持机实拍。
- 影响文档：`docs/ALBUM_WORKFLOW_DESIGN.md`、`README.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/闭环清单.md`。
- 本轮验证：服务端 `1.2.7` 已常驻 `45835`（`staleCode=False`、`/api/online/live-config` 返回 9 种预设及 `natural_hold` / `1.018` / `1.6`）；4348 局域网更新源已提供 Android `0.8.136/247`（SHA-256 `dba1b59daddfc9b702489ebdbbd1454478e2826f72a9c8a065ecbff58ab27d9f`）；`pytest` 23/23 与 5 项 JS 守卫通过；Android Gradle 单测/Lint/Release/验签通过；iOS `0.8.136/247` 源码已推送待 macOS CI 构建；iPhone 真机此前已通过 USB 侧载升级至 `0.8.135/246`（同步将 Windows 定时续签任务升级为每日 4 次巡检并清除桌面旧版 `0.8.127` IPA）。

# 2026-11-26 全本地实况微动工坊与「分享自动转实况」开关（服务端 1.2.6 / Android 0.8.135(246) / iOS 0.8.135(246)）

## 手机上看得到的变化

- 手机设置页新增「**分享时静图自动转实况**」开关（默认关闭）。开启后，分享普通静图作品时会自动由电脑后台本地现烤微动实况图并缓存（二次秒出）：安卓生成标准 Motion Photo 单文件 `.jpg` 拉起分享，iPhone 写入原生实况相册。作品目录已有精做实况源时继续优先使用精做版。
- 电脑端同步上线「**实况图加工工坊**」（`http://127.0.0.1:45835/live-studio` 及桌面快捷方式），支持多图拖入、7 种纯本地离线微动预设（呼吸微推[默认] / 呼吸微拉 / 微幅上移 / 微幅下移 / 左移轻摇 / 右移轻摇 / 手持微晃）、幅度与时长调节、一键导出双端实况（含安卓 Motion JPG 与苹果 JPG+MOV 及 ZIP 打包）以及设为手机默认风格。
- 影响文档：`docs/ALBUM_WORKFLOW_DESIGN.md`、`README.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/闭环清单.md`。
- 本轮验证：服务端 `1.2.6` 已常驻 `45835`（`live-studio` HTTP 200）；`pytest` 23/23 通过（含真实 FFmpeg 渲染、工坊加工与 `?auto_live=1` 路由）；5 项 JS 守卫全部通过；Android `0.8.135/246` 单测/Lint/Release/v2+v3 验签通过（SHA-256 `e6345ddb26b78c4915d1d2e69d3ad256b3e3f62a416a18cb750814a3d03ea940`）并挂载局域网 `/latest.json`；iOS `0.8.135/246` 为源码候选（待 macOS CI 构建）；双端实机现场验收待进行。

# 2026-11-26 跨端实况照片支持（服务端 1.2.5 / Android 0.8.134(245) / iOS 0.8.134(245) 候选）

## 手机上看得到的变化

- 电脑作品库中含同名 `.mov`/`.mp4` 伴生视频或已封包 Motion Photo 的图片，作品卡片图数展示会标记实况数量（如 `8图(8实况)`）。
- 安卓相册点平台按钮「复制并分享」时，电脑自动将对应图片与配套动态视频合流为标准 Google Camera Motion Photo 单文件 `.jpg`，写入系统媒体库并调起小红书/抖音，无需手动 USB 或扫码。
- iPhone 相册点平台按钮「复制并分享」时，自动拉取无损原图（完整保留 Apple MakerNote）及配套动态视频，通过系统只写相册授权自动合体为 Apple 原生实况照片写入相册（拒绝权限时自动回退系统分享面板）。
- 影响文档：`docs/ALBUM_WORKFLOW_DESIGN.md`、`README.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/闭环清单.md`。
- 本轮交付与验证边界：服务端 `1.2.5` 已重启常驻 45835；Android `0.8.134/245` 本地 Gradle 单测、Lint、Release 构建及 v2/v3 验签通过（SHA-256 `2c6f81b9e8faa3bf1ef4e8f6604fe8ac4a481bac3583644913c5465bea0188fa`）并写入局域网更新索引；iOS `0.8.134/245` 为源码候选（待 macOS 构建签名）；全链路实机尚未连接双端真机现场验收，未提交推送远端或发布 GitHub Release。

# 2026-11-25 手机清理改为默认手动（Android/iPhone 0.8.133 / 244 源码候选）

- 手机「自动移入回收站」「自动彻底删除」默认改为手动；新版首次启动把旧版默认的一小时设置迁移为手动，用户之后仍可在设置里选计时规则。
- 在线作品分享仅记录使用次数，不再由手机按一小时倒计时隐藏或移入回收站。iPhone 本地乐观状态、分享请求参数和本地列表合并不再生成一小时过期时间；Android 在线列表也忽略历史过期时间。手动放入回收站的作品默认不会自动清除。
- 修复“作品不在在线搜索结果，也没出现在回收站”的空档：Android/iOS 在线列表都存在本地到期过滤，但过滤路径没有可靠地写入手机回收站；Android 归档机制关闭后尤其会出现“隐藏但不入回收站”。更新后未手动删除的在线作品重新保留在列表。
- 版本提升 Android `0.8.133 / versionCode 244`、iOS `0.8.133 / build 244`；Windows 和服务端版本不变。
- 影响文档：`docs/ALBUM_WORKFLOW_DESIGN.md`、`README.md`、`ios/README.md`、`docs/BUG_LEDGER.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/TEST_PLAYBOOK.md`、`docs/闭环清单.md`、`ios/CHANGELOG.md`。
- 当前仅源码候选：未构建、未运行测试、未安装手机、未提交/推送、未发布或改动更新索引；需后续完成构建签名与设备验收后才会改变手机行为。

# 2026-11-24 团建工作相册视频作品（Android 0.8.132 / iOS 0.8.132 候选）

## 手机上看得到的变化

- 在线视频作品点封面播放原片，点「复制并分享」把原始 MP4 交给手机分享菜单。
- 封面、分析图和文案仍可在相册读取。普通图文沿用原图预览和分享。
- 影响文档：ALBUM_WORKFLOW_DESIGN.md、README.md、BUG_LEDGER.md、MAINTAINER_HANDOFF.md、闭环清单。

- 相册检查更新时优先读取本地 APK，GitHub 清单在后台刷新。

# 2026-11-18 本地货架维护工具默认根路径修正

- `scripts/cross_shelf_linker.py` 的手动 CLI 默认成品库根从旧项目目录改为 `D:\江湖有旅人\03-生产车间\05-成品库`；在线相册服务继续使用显式传入的根路径，不受此变更影响。
- `scripts/split_24_shelves.py` 默认根也改为新成品库；默认只读预演，显式 `--apply` 加人工输入 `APPLY` 才执行。失败关闭检查重解析点、整批冲突、目录树变化和跨卷移动；apply 对每个作品执行前后内容哈希校验，普通异常及 Ctrl+C 会尽力逆序回退。隔离测试覆盖预演绑定、目标身份、内容变化、失败回退和 Ctrl+C 回退。脚本没有持久事务日志，强制结束/断电仍可能留下部分移动；直接 Python 调用者可主动提供确认参数。正式成品库只读计划为 0 项、0 冲突、0 警告，真实拆分未执行。
- 影响设计文档：无（未改变在线相册工作流、架构或通信协议）；影响用户/维护文档：`README.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/TEST_PLAYBOOK.md`、`docs/BUG_LEDGER.md`、`docs/闭环清单.md`。
- 应用版本不变；自动回归见 `scripts/tests/test_junction_linking.py` 与 `scripts/tests/test_split_24_shelves_safety.py`，未发布、未重启服务。

# 2026-11-14 Windows V4.3.35：中控内增加 iPhone 签名技能入口（候选，未构建/发布）

- 设置 → 常规与软件新增“iPhone 签名技能说明”；本地便携包优先打开随包正文，只有 EXE 时打开项目在线技能页。
- Windows 便携构建产物附带 `SKILL.md` 和无线续签历史参考。按钮只打开说明；Codex 技能及其签名工具不在 iPhone 相册 App 内运行，签名安装仍走电脑侧签名工具。
- 影响设计文档：无（增加说明入口，不改变签名、安装、更新协议）；影响用户文档：`README.md`、`docs/MAINTAINER_HANDOFF.md`。
- 验证状态：本轮未构建、未运行测试、未发布。

# 2026-11-12：在线作品删除提示等待电脑端结果

- 手机端立即提示“已移到手机回收站（可恢复）；电脑端归档同步中”；收到电脑端成功响应后再提示已按「用过 / 没用过」归档，失败时明确提示手机侧仍可恢复、电脑端未确认。
- 不改变应用名称、删除落点或恢复规则。影响文档：无（仅修正异步操作的状态反馈）。

# 2026-11-06 DSH-203：删除落点按「用过 / 没用过」分流 —— 用过的进「_已发送」（iOS 0.8.127/238 / Android 0.8.131/242）

## 手机上看得到的变化

- 删除作品时，电脑端会先看你有没有用过它：用过的进「_已发送」，从没用过的才进「垃圾样本库」
- 删除确认框和删除后的提示都说清了这件事，不再让你以为东西被扔了
- 自动删除（到期下架）也只搬用过的作品，没用过的不会被顺手清走

用户口径：
1. （2026-11-06）「手机上点击删除不是应该电脑端移动到 `_已发送` 吗？你之前那都放哪里了」
2. （2026-11-06）「垃圾样本库是我一直都没用过的才进入…我点击用过使用过，无论自动删除还是自动，那都是到已发送，你好好看看，修复」

## 问题

- `/api/online/delete-work` 里写死：手机端删除**一律**进 `_垃圾作品样本`，并在
  `manifest.json` / `quality_tag.json` 写死垃圾标记（全渠道硬拦截）。「用过没用过」根本不参与判断。
- 后果：今天从手机删的 7 个作品，`useCount` 分别是 4 / 4 / 2 / 3 / 2 / 2 / 2，
  全是发过、点过的成品，却被当废品埋进垃圾库并打了垃圾标记。
- 更早的存量同理：`_垃圾作品样本` 158 个目录里 **62 个是「用过」**，
  而 `_已发送` 才是它们该待的地方。

## 修复

- 新增 `OnlineGalleryService._work_has_been_used(work)` 作为唯一判据：
  内存字段 `useCount > 0` / `used is True` / `lastUsedAtMs > 0` / `firstSharedAtMs > 0`；
  再用作品目录里的 `作品标签.json`、`manifest.json` 的 `distribution` 段兜底
  （`useCount` / `lastUsedAtMs` / `firstSharedAtMs` / `dispatchedTo`）。
  文件兜底是为了 `_moved_works` 里的旧对象缺字段时不误判——宁可多判一次「用过」，
  也不能把已经发出去的成品当废品。
- `/api/online/delete-work` 分流重写：
  - 用过 → `move_work_to_stage1(..., "deleted_after_use")`，落 `_已发送`，响应 `action="archived_to_sent"`；
  - 没用过 → `_move_work_to_garbage(...)`，落 `_垃圾作品样本` 并打垃圾标记，响应 `action="garbage_deleted"`。
  响应新增 `action` 与 `usedBeforeDelete`，两端可据此提示。
- `cleanup_expired_works()` 加同一道前置判断：到期巡检**只搬「用过」的作品**进 `_已发送`，
  没用过的即便到了期也留在货架，绝不因为一个到期时间被当废品搬走。
- 两端提示文案同步改（iOS `ContentView.swift`、Android `MainActivity.java`）：
  确认框写「用过的作品移入「_已发送」，从没用过的才移入垃圾样本库并标记垃圾」。

## 存量数据修正（已执行）

- 一次性脚本 `fix_garbage_usage.py`：扫 `_垃圾作品样本`，把「用过」的作品迁回 `_已发送`，
  并撤掉 `quality_tag.json` / `manifest.json` 里的垃圾标记。
- 结果：迁移 **62 个**；`_已发送` 457 个、`_垃圾作品样本` 96 个、残留「用过」作品 **0**。
- 流水：`_portfolio_move_logs\DSH-203_已用作品从垃圾库归位_20261106_170540.csv`。
- 补充轮 `fix_garbage_usage_v2.py`（直接复用生产判据 `work_has_been_used`）：
  又抓出 1 个 `lastUsedAtMs>0` 但 `useCount=0` 的 11-05 遗留作品，迁回 `_已发送`。
  末态：`_已发送` 457 个、`_垃圾作品样本` 95 个、垃圾库里「用过」作品 **0**。
- 流水：`_portfolio_move_logs\DSH-203b_已用作品从垃圾库归位_20261106_171555.csv`。

## 验证

- `python -c "import ast; ast.parse(...)"` → 语法 ok。
- 判据单元验证（拿真实目录跑）：`useCount=3` → True、`useCount=0` → False、`used=True` → True、空对象 → False。
- 迁移后复查垃圾库 `useCount > 0` 的目录数 = 0（含补充轮把 `lastUsedAtMs>0` 的那个 11-05 遗留作品也搬回）。
- **端到端实测（造样本 → 调接口 → 看落点）**：
  - 造「用过」样本（`distribution.useCount=3`）→ `POST /api/online/delete-work` →
    返回 `action=archived_to_sent`、`usedBeforeDelete=true`、落点 `_已发送\DSH203自检_用过_171806`；
  - 造「没用过」样本（`useCount=0`）→ 返回 `action=garbage_deleted`、`usedBeforeDelete=false`、
    落点 `_垃圾作品样本\DSH203自检_没用过_172132`，并写入垃圾标记；
  - 两个样本验完已进回收站，`苏州成品` / `_已发送` / `_垃圾作品样本` 均无自检残留。
- 编译与产物由 CI `android-build` / `ios-altstore-build` 负责，装机后回读真机版本号核验。

## 自检抓到的两个「类归属」坑（写在这里防复发）

- `move_work_to_stage1()` 挂在 **`WorkScanner`** 上，不在 `OnlineGalleryHandler` 上。
  最初写成 `self.move_work_to_stage1(...)` → 真机上 `AttributeError`，HTTP 直接空响应（无 JSON、无 500）。
  现改为 `self.scanner.move_work_to_stage1(...)`。
- `cleanup_expired_works()` 在 `WorkScanner` 里，所以判据函数不能只挂在 handler 上。
  现已提成模块级 `work_has_been_used(work)`，两边共用；handler 上的 `_work_has_been_used` 只是薄包装。

# 2026-11-06 DSH-202：iOS 拉原图进度面板对齐安卓 —— 进度条 + 第几张/共几张（iOS 0.8.126/237）

## 手机上看得到的变化

- 苹果手机拉原图时有了进度窗口：进度条、第几张 / 共几张、已用几秒
- 窗口里显示当前正在下载的文件名，长时间不动也会走秒，不再像卡死
- 苹果手机弱网下拉原图更稳：同时只拉 3 张，单张最多等 3 分钟

用户口径：
1. （2026-11-06）「苹果你就不能用安卓那种感觉吗，正在从电脑 XX，然后下面是进度」。

## 问题

- iOS 拉原图只有 `UIAlertController` 的一行文字（每秒换一句），没有进度条、没有计数，
  和安卓的「标题 + 状态行 + 横向进度条 + 右侧 0/N 张」完全两种观感。
- 文字版还有个副作用：`alert.message` 每次赋值会触发布局抖动，长文件名看不全。

## 修复

- 新增 `PullProgressViewController`（`ios/Album/PullProgressViewController.swift`）：
  半透明遮罩 + 卡片，内含标题「正在从电脑同步原图到手机…」、状态行（准备中 / 正在下载：文件名 / 正在准备分享…）、
  `UIProgressView`（progress = 已完成/总数）、右侧计数「3 / 9 张 · 12 秒」、取消按钮。
- `ContentView` 的分享前拉图改用该面板；秒级 `tick()` 心跳保留（DSH-198 的假死教训），
  计数与进度条只随真实完成数前进，时间由心跳驱动。
- 删除已无引用的 `PullProgressBox`。

## 验证

- 括号收支平衡（`{` 与 `}` 均 894），新增文件由 XcodeGen `sources: Album` 目录自动纳入。
- 编译与产物由 CI `ios-altstore-build` 负责；装机后真机核验版本号。
- 面板节奏与安卓一致：`0 / N 张` → `k / N 张` → 完成即消失并唤起分享。

# 2026-11-06 DSH-201：iOS 分享前拉原图「卡住 / 拉取失败」—— 并发打满弱网 + 单张 60 秒判死（iOS 0.8.125/236）

## 手机上看得到的变化

- 分享前拉原图更稳：同时只拉 3 张，不再一次把整组推出去把网挤死
- 单张图最多等 3 分钟才判失败（原来 60 秒），重试间隔也拉长到 1.5 秒、3 秒
- 少了某一张不再整单失败，能发几张就发几张，并告诉你有几张没取到

用户口径：
1. （2026-11-06）「苹果拉取失败看看卡住什么原因，修复下」；
2. 期望：能连手机读现场，别靠猜。

## 问题

- 手机端 `downloadWorkImages` 是「有几张就同时发几张」，`httpMaximumConnectionsPerHost = 20`。
  一次 9~10 张、每张 2~4MB，20 条流同时抢弱网带宽 ⇒ 每条只剩十几 KB/s。
- 会话 `timeoutIntervalForResource = 60`：单张 3MB 在 200KB/s 以下必然被判死；
  服务端不支持 Range，重试从 0 字节重新下，越重试越堵。
- 任何一张失败 ⇒ `valid.count != total` ⇒ 整单 `.failure`，用户看到「下载图片失败」，
  哪怕另外 9 张已经在本地缓存里。

## 现场证据（不是猜）

- 手机侧缓存目录 `Library/Caches/OnlineGalleryImageCache`：1040 个文件 220.8MB，
  其中 `_full`（原图）112 个；今天 14:19 只落了 9 张 `_thumb`，**该作品一张 `_full` 都没有**。
- 昨天最后一次成功的原图落盘：`11-05 16:19:39 → 16:21:50`，10 张 30MB 用了 **131 秒**（约 230KB/s），
  时间戳呈「1 张 → 85 秒后 3 张 → 25 秒后 3 张」的超时重试节奏。
- 服务端本机回环同样 5 张 15MB 只要 0.14 秒（60~250MB/s）⇒ 电脑侧磁盘与 CPU 不是瓶颈。
- 全量审计 261 个作品 / 2217 张图，**全部 200**，没有缺图；所以不是 404 问题。

## 修复

- `OnlineGalleryClient`：原图另起 `fullImageSession`（资源超时 180s、`maximumConnectionsPerHost=3`）；
  `DispatchSemaphore(3)` 限制在飞数量；重试退避 0.5s→1.5s/3s。
- 收尾改为「拿到几张发几张」：`valid.isEmpty` 才 failure，否则 success，缺的张数在 toast 里说明。
- 服务端 `/api/online/image` 补 `[Image-serve]` 遥测（ip / bytes / sent / ms / MBps / ok）
  与 `[Image-404]`（id / file / path / resolved）。下次再卡住，一条日志就能算出链路速度、
  以及是「根本没发出」还是「发到一半被客户端掐断」。

## 验证

- `python -m ast` 语法通过；`build-local.ps1` 与 workflow YAML 解析通过。
- Swift 侧由 CI `ios-altstore-build`（macos runner）编译验证。
- 装机后需要在手机上实测一次「分享前拉原图」，看 `[Image-serve] MBps` 与是否仍失败。

# 2026-11-05 DSH-199：恢复「发送就是发送」—— 撤回 10-27 误启用的自动归档（Android 0.8.130/241 · iOS 0.8.124/235 · Windows 4.3.34 · 服务端 1.2.4）

## 手机上看得到的变化

- 发送过的作品不会再自己从货架上消失，也不会被悄悄挪进回收站
- 「已使用」的作品固定顶在最上面，最近用过的排最前
- 卡片只显示「已使用 N 次」，不再出现「剩 N 分钟」「已发送」这类倒计时
- 苹果手机分享前拉原图会显示第几张、共几张、已用几秒，不再一直转圈像卡死

> 本节是**唯一**会进手机更新弹窗的内容（由 `scripts/extract_changelog_notes.py` 抽取）。
> 写人话：一句话一条，最多 5 条，不写类名/路径/测试名/版本号/DSH 编号。

用户口径：
1. （2026-10-25）「发送就是发送」—— 手机端发送只记录次数，不把作品从在线货架藏起来、不自动进回收站；
2. （2026-11-05）核对 0.8.129 时发现 10-27 那批把开关改回了 `false`，与上面直接冲突，要求**修复**。

## 问题

- `OnlineWorkLifecycle.AUTO_ARCHIVE_DISABLED` 在 2026-10-27 被从 `true` 改成 `false`，
  等于重新启用「首发时间 + 超时」自动归档：手机端发送过的作品到点会从在线货架消失、被塞进回收站。
- 这与 DSH-197 的用户口径相反。而 `tests/test_dsh195_server_directory_fallback.py` 里
  `AUTO_ARCHIVE_DISABLED = true` 的契约断言因此变红 —— 但**该测试没被任何 CI job 调用**，
  所以从 10-27 一直红到 11-05 都没人发现（假闸门比没闸门更危险）。
- 叠加副作用：`MainActivity` 的已使用徽标会拿本地 `lifeItem.firstSharedAtMs` 反推一个到期点，
  于是 10-27~11-05 期间产生的本地记录会在货架上顶着「已发送」文案却纹丝不动 ——
  正是用户反馈过的「死卡假状态」。

## 修复

- `AUTO_ARCHIVE_DISABLED` 恢复 `true`，注释里写清 10-27 的误改与 11-05 的恢复原因，
  并提示「将来若真要恢复倒计时，必须连同那个契约测试一起改」。
- `MainActivity` 已使用徽标移除本地倒计时反推：归档机制取消后不存在任何到期点，
  统一显示「已使用 N 次」，不再出现「剩 N 分钟」「已发送」这类会误导的文案。
- 服务端 `expireAtMs` 维持恒 0（DSH-197 既定），不需要跟着改。
- 「已使用作品置顶 + 最新优先」不受影响：走 `useCount` / `lastUsedAtMs`，与归档机制解耦。

## 验证

- `tests/test_dsh195_server_directory_fallback.py` → **28 项全过**（此前 1 项红）。
- `tests/parity_ios_android.py` → **52/52 全过**。
- `scripts.test_online_gallery_service` → **78 项全过**。

**影响文档**：本文件、`android/.../OnlineWorkLifecycle.java` 类注释、`android/.../MainActivity.java` 徽标段注释。

# 2026-11-05 DSH-198：iOS 拉取进度假死根治 · 补记 0.8.127/128（Android 0.8.129/240 · iOS 0.8.124/235 · Windows 4.3.34 · 服务端 1.2.4）

用户口径：
1. 「苹果这个你看看手机截图拉取也没个进度，看着就像卡死了一样。」
2. 「手机端拉取图失败、拉取不动」（分享前拉原图，看着像死机，只能强退）；
3. （2026-10-27 定标）「手机端被使用的，**最新被使用过的必须置顶**，且同时有几条被使用时最新一条严格置顶在最顶端」；
4. 「绝不滞留显示『正在移入回收站』这种假状态」；
5. （发布口径）「修掉 UpdateChecker.java 那个假 diff / 补 CHANGELOG 区块 / 版本统一 / 提交、推、CI 五连构建、发布」。

本条目同时把 2026-10-27、10-29 两批**已上线但未记账**的改动补进 CHANGELOG（0.8.127/0.8.128 从未写过条目）。

## 一、DSH-198（本次）：iOS 分享前拉原图「零进度」假死

**根因（不是网络慢，是没有任何存活反馈）**
- `OnlineGalleryClient.downloadWorkImages(entry:onProgress:completion:)` 的 `onProgress` **只在每张图写盘完成后**回调一次。
- 弹窗文案是静态的「准备连接电脑拉取 N 张原图…」，首图慢、或某张图落到 60s 资源超时 + 3 次重试时，
  界面会连续数分钟**一个数字都不动** ⇒ 用户看到的就是卡死。
- 叠加因素：分享面板弹出时主线程跑在 modal runloop，裸 `Timer` 容易不被调度。

**修复（`ios/Album/ContentView.swift`，+46/−3）**
- 新增 `PullProgressBox`：线程安全的状态盒子，`note(done:total:name:)` 收进度，`message(elapsed:)` 出文案。
- 弹窗改为**秒级节拍驱动**：`Timer.scheduledTimer(withTimeInterval: 1.0, repeats: true)` +
  `RunLoop.main.add(ticker, forMode: .common)`，保证分享面板/弹窗期间也照常走秒。
- 文案三态（都有数字、都有用时，绝不空转）：
  | 阶段 | 文案 |
  |---|---|
  | 还没拿到第一张 | `已用时 N 秒，正在连接电脑并下载第 1 张（0/M）…` |
  | 进行中 | `k/M 张（已用时 N 秒，当前：<文件名>）` |
  | 收尾 | `已完成 M/M 张（用时 N 秒），正在准备分享…` |
- `ticker.invalidate()` 放在 completion 首行，取消路径（弹窗「取消」）也立即停表，不留幽灵 Timer。

## 二、补记 Android 0.8.127 / 0.8.128（2026-10-27 ~ 10-29 攒批）

**1）拔除「已到期 · 正在移入回收站…」死卡假状态**
- `MainActivity` 活跃货架过滤新增**双源到期兜底**：
  `effectiveExpireMs = work.expireAtMs > 0 ? work.expireAtMs : (firstSharedAtMs + moveAfterMs)`。
  旧实现只看服务端 `expireAtMs`，服务端恒回 0（DSH-197 取消自动归档）时手机端算不出到期点，
  卡片会永远顶着「已到期 · 正在移入回收站…」却一动不动 —— 就是用户说的「死卡」。
- 徽标文案同步改口径：`已使用 · 剩 N 分钟入回收站` → **`已使用 · 剩 N 分钟`**；
  `已到期 · 正在移入回收站…` → **`已发送`**。
- `OnlineWorkLifecycle.AUTO_ARCHIVE_DISABLED` 由 `true` 改回 `false`（= 恢复「首发 + 超时」倒计时归档），
  与上面双源兜底配套；开关与注释保留，随时可一键回退。

**2）已使用作品严格置顶 + 最新优先（三端真正打通）**
- **服务端 1.2.4 补记 `lastUsedAtMs`**：`use-work` 两条计数写入路径（软链接镜像 / 主路径）都记下
  `dist["lastUsedAtMs"] = now_ms`，`/api/online/works` 一并下发；未用过则为 0。
  此前 Android 侧虽然读了 `lastUsedAtMs`，但服务端压根没写过这个字段 ⇒ 恒为 0 ⇒ 实际仍按首次发送排序，
  「最新用过的严格置顶」等于没做。
- **服务端 `is_active_used` 去掉过期门槛**：旧条件 `useCount > 0 and expireAtMs > now`，
  而 `expireAtMs` 自 DSH-197 起恒回 0 ⇒ 判定永远为假、置顶恒不生效；改为只看 `useCount`。
  `used_at()` 同步改为优先取 `lastUsedAtMs`。
- **iOS 同构补齐**：`OnlineWorkEntry` 增加 `lastUsedAtMs`；`sortOnlineWorksLocally` 由
  `expireAtMs > now && useCount > 0` 改为 `useCount > 0`，排序键改 `max(lastUsedAtMs, firstSharedAtMs)`。
  旧逻辑下 iOS 的已使用作品**一次都不会置顶**。
- **Android**：`OnlineWorkEntry` 新增 `lastUsedAtMs`（旧数据自动回落 `firstSharedAtMs` 或 `updatedAt`，无需迁移）。
- parity 校验 C26 同步改为新契约（含反例守卫：不得再把 `expireAtMs` 当置顶门槛）。
- 排序规则（`MainActivity`）：`useCount > 0` 判定「已使用」→ 置顶；同组内按
  `max(lastUsedAtMs, firstSharedAtMs)` **倒序**，最新被使用的严格第一条；再以 `id` 兜底稳定排序。
  旧实现用 `firstSharedAtMs`（首次发送时间），第二次以后再用不会往上走，与用户定标不符。

**3）制作流水角标口径统一**
- `OnlineWorkEntry` 徽标判定重写，废弃 `网页GPT-A / 网页GPT-B / Codex-API` 旧口径：

  | 命中关键词 | 角标 |
  |---|---|
  | `CODEX` / `本地` | `本地GPT` |
  | `ZWMRPG` / `CDP-A` / `GPT-A` / `账号1` | `在线GPT-zwmrpg` |
  | `ORLANDOCARDOZO706` / `ORLANDO` | `在线GPT-orlando` |
  | `Z X` / `账号3` | `在线GPT-zx` |
  | `CDP-B` / `GPT-B` / `账号2` | `在线GPT-B` |
  | 其余 | `在线GPT` |

- `MainActivity` 标题清洗正则同步加 `在线GPT|本地GPT` 前缀，避免新角标词漏进作品标题。

**4）更新弹窗透明化（`UpdateChecker.java`）**
- 读取发布清单 `notes` 字段，**全量展示更新日志**：
  - 「发现新版本」弹窗：源说明 + `【本次更新内容】` + 是否立即下载；主按钮 `下载更新` → **`立即更新`**；
  - 「已准备好」弹窗：文件名 + 大小 + `【更新内容】` + 校验完成提示。
- `notes` 经 `readyUpdateNotes` 持久化，静默下载与手动下载两条链路都能带出日志。
- 附：本文件此前 773 行的「整文件 diff」是**换行被改**（LF↔CRLF）造成的假 diff，
  已按仓库 HEAD 风格归一化，真实改动 30 增 11 删。

## 三、服务端 1.2.4：手戳目录（`A手动制作`）终于能被识别

**库根改名**：`成品库（GPT+本地脚本制作）` → **`03-成品库`**（`DEFAULT_LIBRARY_ROOT` 与模块头同步）。

**1）分类直通**：`extract_category_from_folder_name` / `is_shelf_folder` 对含「手动」的目录名直接放行并原样作分类，
不再被 `制作` 关键词误杀成「产线目录」。`is_shelf_folder` 的排除词由 `制作` 收窄为 `正在制作 / 制作中`。

**2）文案智能兜底（核心）**：手戳作品常常没有 `文案.txt`，旧逻辑一律判「文案缺失（空壳，不可分发）」。
新逻辑：命中 `文案.txt` 时**仍然绝对以它为准**（2026-09-22 铁律不变）；没有时按优先级智能候选：

| 优先级 | 规则 |
|---|---|
| 0 | `文案.txt`（存在即唯一下发源） |
| 1 | `新建 文本文档.txt`（Windows 右键新建的默认名） |
| 2 | 文件名含「文案」 |
| 3 | 含 `copy / draft / caption / text / content` |
| 4 | 其余有效 txt，按修改时间新→旧 |
| 排除 | `三平台文案.txt`、`三平台文案_候选.txt`、`11版本文案_候选.txt`、`逐页迁移计划.txt`、`. / _` 开头，以及 `prompt / log / qa / test / page_map / plan` |

- 搜索用 `copy_search_blob` 与下发用 `copy_text` 分开采集，空壳作品的关键词可检索性不再丢失。

**3）标题清洗括号平衡**：仅当右括号多于左括号时才剥掉尾部 `)/]/】`，否则只剥 `_ - 空格`，
避免 `(1)`、`(副本)` 这类正常标题被啃掉半截。

**4）通用目录名提炼标题**：目录名为 `1`、`新建文件夹`、`work1`、`temp2` 时，从文案
`<<<VERSION_START:xxx>>>` 后第一行（或首个非 `#`/`<` 行）提取主题作为标题；非「新建」前缀时追加 ` (<目录名>)` 便于区分。

## 验证

- `python -m unittest scripts.test_online_gallery_service` → 新增 `test_smart_copy_fallback_for_manual_files`（无 `文案.txt` 时 `新建 文本文档.txt` 正常下发、`copyMissing=False`）。
- 服务重启后 `/api/online/status`：`version 1.2.4`、`totalWorks 264`、`staleCode=false`、
  `thumbnail.pil=true`；`/api/online/image` 原图 2.87MB/14ms、`&thumb=1` 33KB/7ms。
- 现场故障复盘：发布前发现电脑端相册服务**已僵死**（端口 45835 仍 LISTENING，但本地 `curl` 连续 3 次
  `http=000`、手机侧多条 `CLOSE_WAIT`，PID 12628 CPU 154s）。已用 `restart_online_gallery.ps1 -Port 45835`
  重启，恢复后 `status` 8ms/200、作品 264 篇、图片链路正常 —— 这也是「手机端拉取不动」的电脑侧成因之一。

## 影响文档

本文件、`docs/BUG_LEDGER.md`、`docs/AUDIT_530_WORKS_MOBILE_INTEGRITY.md`、`docs/ALBUM_WORKFLOW_DESIGN.md`
（均为库根路径改名 `03-成品库`）、`scripts/online_gallery_service.py` 模块头。

# 2026-10-25 DSH-197：发送即归档改为「电脑端 → `_已发送`」，手机端发送就是发送（Android 0.8.126/237 · iOS 0.8.123/234 · Windows 4.3.34 · 服务端 1.2.3）

用户口径：
1. 「那个『不参与扫描』的机制以后取消吧，**发送就是发送**」；
2. 「给它改个名儿，叫『已发送』文件夹，由电脑这边设置；文件夹开头要带下划线」；
3. 「电脑端拖动文件发送到其他设备，电脑本地就把文件移动到『已发送』」；
4. 「手机端用不到这个功能，手机上发送就是发送」；
5. 「本地没有这个文件夹就创建一个」。

**目录契约（唯一真源）**
- 归档目录统一为 `成品库/_已发送`；`_` 前缀 ⇒ 天然不参与扫描；服务启动/每轮扫描 `ensure_sent_folder()` 自动补齐。
- 历史目录 `_已发送1次（微信公众号可发）` **已物理改名**为 `_已发送`（394 个条目原样迁移，单次 rename 未删除任何内容）。
- 服务端 `STAGE1_FOLDER = SENT_FOLDER`，回收站「已使用」Tab 自动指向新目录；历史名仍留在忽略表，防止旧目录被扫进来。

**电脑端（Windows 4.3.34）**
- 新增 `ArchiveSentPaths()`：发送**成功后**把**本地源条目**移入 `_已发送`；失败则源文件原地保留。
- 触发点：拖拽到设备卡片、库内单发/批量发送、资源管理器右键「发送到」。
- 硬规则：只搬成品库根目录之内的条目（库外文件如桌面/下载一律不动，只记 `sent_archive_skipped`）；
  已在 `_已发送` 里的不重复搬；重名加时间戳后缀；`rename` 失败退回「复制后删源」。
- 批量发多台设备时**整批发完再搬**，避免后面的设备拿到空源。
- 「自动补货」保持不归档（自动行为，避免静默抽空货架）。

**手机端（Android 0.8.126 / iOS 0.8.123）**
- `/api/online/use-work` 取消自动搬家与首发倒计时：`should_move = bool(force_move)`、`expireAtMs` 恒回 0。
- Android `OnlineWorkLifecycle.AUTO_ARCHIVE_DISABLED = true`：`markUsed` 不再记 `firstSharedAtMs`、
  `ensureTrashed` 直接返回、`getTrashedIds`/`shouldBeInTrash`/`getActiveUsedItems` 跳过到期分支
  ⇒ 手机端发送后作品原地不动、不隐藏、不进回收站。
- 回收站「已使用」Tab 保留（手动删除/恢复仍可用），空态文案改为「电脑端发送后自动归档到这里」。

**附带小修（同期积压的技术债）**
- **信标地址纠偏**：电脑多网卡/换 DHCP 后信标载荷可能指向不可服务的网卡（现场：自报 `.107`、
  实际可服务 `.101`）。`OnlineGalleryClient.preferPacketSource()` 以「收到的 UDP 包源 IP」为准改写私网地址，
  并记 `beacon_host_mismatch`。
- **目录拉取单飞**：`directoryInFlight` 原子闸门，避免「单线程池 + 每 10s 入队 + 单次最坏 24s」的无界积压。
- **手动地址失效让位**：手动填的电脑地址连续 3 次拉取失败后，本次进程内临时让位给信标地址（`manual_url_suspended`），
  不再永久指向死地址。

**验证**
- `python -m unittest tests.test_dsh195_server_directory_fallback` → **28 项全过**（新增 `TestDSH197SendArchive` 7 项）。
- 服务端重启后 `/api/online/status`：version 1.2.3、totalWorks 341、scanErrors 0；`_已发送` 目录存在。
- ⚠️ Windows 4.3.34 **本机缺 CMake 未编译**（`build-local.ps1` 已明确提示用 GitHub Actions windows-2022 出包）。

**影响文档**：本文件、`docs/BUG_LEDGER.md`、`scripts/online_gallery_service.py` 模块头。

# 2026-10-25 DSH-196：外部分享界面重做 —— 居中模态卡片 + 两步确认流程（Android 0.8.125/236）

用户口径（同日四条反馈中的 2/3/4）：
1. 「你这个分享的界面怎么一黑一白？是不是要优化一下？说实话有点 low」；
2. 「从外部相册/文件夹分享到这个软件内，应该直接弹出一个中间弹窗让我选择在线设备，选择之后再问我一下是否发送到这个设备」；
3. 「主界面用着感觉挺对，你这个界面怎么感觉不太对」。

- **视觉根因（一黑一白）**：`AppTheme` 继承 `Theme.Material.Light`，**窗口背景默认白色**；旧版
  `ShareImportActivity` 只给根布局涂了 `getBgPrimary`，ScrollView 内容比屏幕短时下方整片露白；
  且设备项用系统默认样式 `Button`（白底黑字），与深色根布局直接冲突。
- **全局修复**：`ThemePalette.applySystemBarAppearance()` 增加 `window.setBackgroundDrawable(new ColorDrawable(bg))`
  —— 所有 Activity 的窗口背景跟随主题，ScrollView 过短/加载空隙/插边动画区都不再露白。
- **交互重做（ShareImportActivity 整文件重写）**：
  - 居中**模态卡片**（遮罩 + 圆角 22dp + elevation），点遮罩/✕ 取消，带 180ms 缩放淡入；
  - **两步流程**：① 设备列表（头像圆 + 名称/型号 + 绿色描边选中态 + chevron）→ ② 确认卡
    「发送到以下设备？」+ 文件摘要 + [取消]/[发送]；点设备不再直接发送；
  - **发送态**：品牌绿进度条 + 状态文字，成功「✓ 已发送到 X」后 900ms 自动关闭；失败回到选择步并红字提示；
  - 文件摘要显示真实文件名（`OpenableColumns.DISPLAY_NAME`，file:// 走 lastPathSegment）；
  - 全部组件走 `ThemePalette` 运行时主题（跟随系统/手动浅色/手动深色），无系统默认样式残留。
- **在线设备抖动根治（诊断日志驱动，装机后实测）**：`diagnostics` 显示「拉取每 ~40s 超时一次、
  ~7s 后成功」的抖动模式——服务端目录兜底条目与 UDP 直连条目共用 15s 新鲜度截断，一次 HTTP 拉取
  失败就把列表清空、下次成功又冒出来。修复：①`SERVER_PEER_FRESH_MS = 150s`（目录条目 10s 才刷一次，
  容忍长间隙；UDP 条目保持 15s 靠 2.5s 广播+单播）；②目录拉取超时 3s→8s 且失败立即重试一次
  （`server_directory_retry` / `server_directory_failed` 分级记日志）。实测后装回 release 0.8.125 复验通过。
- **主界面**：截屏核对主界面（深色卡片/筛选药丸/品牌绿按钮）质感本身在线，问题只在分享等二级界面
  与主界面脱节；本次统一分享界面视觉语言 + 全局窗口背景修复即达成一致。
- **测试**：`tests/test_dsh195_server_directory_fallback.py` 新增 `TestDSH196ShareModalFlow` 等共 21 项
  （两步状态常量、确认文案、模态卡片、禁止默认 Button、窗口背景跟随主题、进度反馈、
  服务端目录 150s 新鲜度窗、目录拉取重试），21 项全过。
- **影响文档**：本文件、`docs/BUG_LEDGER.md`。

# 2026-10-25 DSH-195：「在线设备」刷新不出来 —— 路由器屏蔽 UDP 广播时的服务端目录兜底（Android 0.8.124/235 · iOS 0.8.122/233）

用户口径：从系统分享面板选「相册」发送文件、以及从设置里点发送，「在线设备」反复刷新就是空的，「明明都在同一个 WiFi」。

- **取证（服务端视角）**：`/api/online/phones` 实时可见两台设备 —— vivo V2327A（.103）与红米13（.105），均 `com.zwm.gallery 0.8.122/233`、`lastSeen` 秒级刷新、`verified=true`。⇒ **手机↔电脑 HTTP 链路完全正常**，问题只出在「手机↔手机」这一段。
- **取证（UDP 实测）**：从电脑向 `255.255.255.255:45834` 广播 `ZWMDS2_DISCOVER` **零应答**；改**单播**直连 .105:45834 立刻收到完整 `ZWMDS2_HERE|2|...` 报文；单播 .103:45834 无应答（vivo 侧发现 socket 未服役，但其 HTTP 45833 正常应答 `/v2/info`）。⇒ 该路由器**拦截了客户端之间的 UDP 广播**（客户端隔离），而单播畅通 —— 这正是现象级 BUG 的根因：两端 App 的「在线设备」列表此前**只认 UDP 广播发现**。
- **修复（两端同构）**：「在线设备」列表新增**经电脑服务端目录兜底**的通路 —— 手机本来就为同步在跟服务端通信，服务端 `/api/online/phones` 手里有全量设备清单（IP/端口/名称/型号/版本/作品数/lastSeen）：
  - Android：`OnlineService` 每 10s 拉一次目录合并进 `SERVER_PEERS`，`peers()` = UDP 直连发现 ∪ 服务端目录（UDP 优先）；用户点刷新（`ACTION_DISCOVER_PEERS`）立即拉目录，并对目录内设备**补发单播 `ZWMDS2_DISCOVER`**（对方回 `ZWMDS2_HERE`，P2P 发现就此自愈）；`ShareImportActivity` 打开即主动刷新。🔴 目录拉取必须走**独立单线程池** `directoryExecutor` —— 首版误用 `serviceExecutor`（2 线程被 httpLoop/discoveryLoop 两个长跑循环永久占满），实测任务排队 10s+ 才溜进去一次，列表时有时无；0.8.124 修正后打开界面 4 秒内即出设备。
  - iOS：`PeerDirectory.mergeServerPhones()` 同构合并；`IncomingTransferService` 的 2s beacon 定时器节流 10s 拉目录；`TransferViewController` 打开时发 `.forceServerDirectory` 立即拉一次。
  - 两端都过滤「自己」（deviceId/本机 IP）与掉线设备（服务端 lastSeen 超 150s）；空态文案补充「保持电脑端在线相册服务运行，列表会经电脑中转发现」。
- **兼容性**：服务端无改动（`/api/online/phones` 已存在）；旧版本 App 行为不变；UDP 广播正常的网络下两条通路并存，UDP 信息优先。
- **测试**：新增 `tests/test_dsh195_server_directory_fallback.py`（7 项）、`tests/test_ios_dsh195_server_directory.py`（5 项）全过。
- **iOS 编译修复（commit `48af59f`，同日追加）**：run 40155789279 `ios-altstore-build` 失败，全模块唯一 error 在 `IncomingTransferService.swift:205` —— `NotificationCenter.addObserver(forName:object:queue:)` 的 `queue` 参数要 `OperationQueue`，误传本类 `DispatchQueue`（iOS 无本地编译环境，只能靠 CI 暴露）。改 `.main`（该通知本就由 `TransferViewController.reloadPeers()` 主线程投递）。版本号不动：0.8.122/233 从未成功发布过，本次即首发。run 40156698991 全绿，IPA sha256 校验 + 内部 Info.plist 回读 0.8.122/233 通过。
- **附带修复：local_latest.json 腐烂导致更新中转供旧包（同日追加）**：`online_gallery_service._read_local_update_manifest()` 读 `android/out/local_latest.json`，该文件 10-23 起停在 0.8.122/233（且指向的旧 APK 还在、校验能过），而 `build-local.ps1` 只写 `android-release-metadata.json` ⇒ 45835 中转一直供 0.8.122。已把数据文件更正为 0.8.124/235，并给 `build-local.ps1` 打补丁：构建时一并写 `local_latest.json`（UTF-8 无 BOM —— `lan_update_server.py` 以 utf-8 读，BOM 会炸 `json.loads`），新增 `-ReleaseNotes` 参数。回归测试 3 项并入 `test_dsh195_server_directory_fallback.py`（共 11 项全过）。
- **影响文档**：本文件、`docs/BUG_LEDGER.md`、新增上述 2 个测试文件。

# 2026-10-23 DSH-194：在线列表「丝滑」专项 —— 缩略图按需尺寸 + 增量加载 + 自动加载 + 离屏回收（Android 0.8.122/233 · iOS 0.8.121/232 · 服务端 1.2.2）

用户口径：「连着 WiFi 时，随便划、随便加载，要有一种很丝滑的感觉。」先实测再动手，真机取证（红米13，720×1600@320dpi，筛选后 183 套列表滚到底）：

- **基线（修复前）**：反复滚到底+手动点「加载更多」6 页后 —— 掉帧 **5.26%**（170/3233）、Slow bitmap uploads **167**、Slow issue draw commands **77**、99 分位 30ms、TOTAL PSS **372MB**。继续展开到 183 套全量后 PSS 冲到 **692MB / Graphics 222MB**。
- **根因①（缩略图超发）**：服务端 `thumb=1` 恒发 320px，而卡片缩略图实际显示 84×112dp（该机长边 224px）—— 每张多传 ~2 倍字节，解码/显存/纹理上传同步放大。全列表 344 套、2862 张图，首页 30 卡 = 252 张缩略图。
- **根因②（加载更多 = 整页重建）**：旧实现每次翻页 `removeAllViews()` 再把 60/90/120… 张卡片从头 inflate 一遍（O(n²)），是翻页顿挫的主凶。
- **根因③（无回收）**：ScrollView + 全量 inflate 架构没有 RecyclerView 回收机制，展开全部后 ~1500 个 ImageView 各自持有位图，内存无界增长。
- **修复（服务端 1.2.2）**：`/api/online/image?thumb=1&w=N` 支持按需缩放（64..320 夹紧，复用 DSH-186 三级缓存），`X-Thumb` 头带 `;w=N` 标记可核对。实测同图 320px=33.8KB → 224px=**20.3KB** → 168px=**12.4KB**，缓存命中 4ms。旧客户端不传 w 行为不变。
- **修复（Android）**：①`downloadThumb` 带 `&w=dp(112)`（按屏幕密度换算显示长边）；②「加载更多」改**增量追加**（新卡插到按钮前，已渲染视图全保留，滚动位置天然不动）；③**滚动距底 < 1.2 屏自动加载更多**（按钮仍作兜底）；④追加与大数据量全量渲染（>30 卡）都**分帧**（追加每帧 6 张 / 渲染首屏 30 + 每帧 12），把 inflate 卡顿摊薄进帧预算；⑤**离屏缩略图手动回收**：可视窗口（上 2 屏~下 3 屏）外的卡片摘掉 drawable 引用（位图归还 LruCache 淘汰，**不 recycle**，回滚进窗口按 tag 里的 cacheKey 重绑）；⑥分帧链加**渲染代际守卫**，被筛选/刷新打断时恢复 LayoutTransition 真源并释放重入锁（修掉「打断后 auto-load 永久停摆」隐患）。
- **修复（iOS）**：缩略图请求同样带 `w=Int(112×scale)`（2x=224 / 3x=336→服务端夹紧 320），与 Android/服务端同契约。
- **复测（同口径全量滚动）**：掉帧 **1.12%**（5.26→1.12，4.7 倍改善）、Slow bitmap uploads **23**（167→23，7 倍）、Slow issue draw **2**（77→2）、99 分位 26ms、Graphics **36MB**（222→36，6 倍）、PSS 344MB（692→344）。自动加载全程 5 次触发、零手动点按钮。
- **测试**：新增 `tests/test_thumb_scaled_w.py`（4 项）、`tests/test_android_smooth_scroll.py`（15 项）、`tests/test_ios_thumb_w.py`（3 项）全过。
- **影响文档**：本文件、`docs/BUG_LEDGER.md`、新增上述 3 个测试文件。

# 2026-10-22 DSH-193：深色模式下「点进某个界面主题不符合」——6 个界面白底 + 上下白边（Android 0.8.121/232）

用户反馈「点进某个界面主题不符合、某个小按钮看起来不太行」。实测手机 `ui_night_mode=2`（深色模式开启），逐界面像素采样取证，问题分两层：

- **①内容层（6 个界面白底）**：`FileBrowserActivity` / `WorkDetailActivity` / `ShareImportActivity` / `ShareActivity` 页底写死奶油白 `Color.rgb(246, 244, 240)`，卡片写死 `Color.WHITE`，辅助文字写死 `Color.GRAY`；主界面 `MainActivity` 另有刷新指示器、加载/空状态卡片、"加载更多"按钮等一批白色卡片与灰色文字。深色模式下就是「白底 + 灰字」。
- **②系统栏层（上下白边）**：`ThemePalette.applySystemBarAppearance()` **只有 MainActivity 和 SettingsActivity 调过**，其余 Activity 的状态栏/导航栏沿用 `Theme.Material.Light`。作品详情页实测：内容区 (18,18,18)，**顶部状态栏与底部导航栏却都是 (248,249,248)** —— 中间深色、上下两条浅色，非常扎眼。
- **修复**：①把 97 处硬编码换成 `ThemePalette` 动态色（其中主界面 40 处在第二轮补的徽章/卡片/按钮），新增 11 个动态色：`getAccentText`、`getDangerColor`/`getDangerSoftBg`/`getDangerSoftStroke`、`getLinkColor`、`getInfoBadge*`×3、`getWarnBadge*`×2、`getBrandSoftStroke`；②给 `FileBrowserActivity`/`WorkDetailActivity`/`ShareImportActivity`/`TransferActivity`/`ShareActivity` 在 `setContentView` 之后补 `applySystemBarAppearance`（7 个 Activity 全覆盖）。
- **刻意不动的**：文件类型图标色（文件夹/图片/视频/PDF 等 7 个语义色）、图片查看器与对比视图的纯黑遮罩、绿底/红底按钮上的白字 —— 这些在深浅两色下都要能看见，改了反而错。
- **验证**：`assembleRelease` + `lintVitalRelease` 全过，单测 106/106；真机深色模式下采样：作品详情 **顶/中/底 全部 (18,18,18)**（原顶底 248,249,248），文件浏览卡片 **(30,30,30) + (44,44,46) 描边**（原奶油白 + 纯白卡片）。新增 `tests/test_android_dark_theme.py` 7 项全过（含「全量扫描不许再有奶油白页底」「每个有内容视图的 Activity 都要应用系统栏主题且必须在 setContentView 之后」「语义图标色不许被误改」）。
- **影响文档**：本文件、`docs/BUG_LEDGER.md`、新增 `tests/test_android_dark_theme.py`。

# 2026-10-22 DSH-192：iOS 磁盘缓存淘汰挂到 App 启动链路，修掉「装上 0.8.119 却一分没裁」（iOS 0.8.120/231）

- **现象**：0.8.119 装上 iPhone 后，在线图缓存目录仍是 **884.4MB / 3621 文件**（比 DSH-188 修复前的 881.2MB 还多了 74 个文件）。
- **取证**：容器里 `Library/Caches/com.apple.dyld` 的 mtime 是 **22:22:28**，晚于 0.8.119 的安装时间 22:14 ⇒ App 确实启动过；但缓存目录 mtime 停在 **21:43:49**、`Documents/_相册状态.json` 停在 21:43:24 ⇒ 启动后没进过在线页。崩溃目录里也没有 22:22 的 Album 报告（最近一份还是 10-08 的 `Album-2026-10-08-153542.ips`），排除「启动即崩」。
- **根因**：DSH-188 把淘汰写进了 `OnlineGalleryClient` 的 `private init()`，而这个单例是**懒加载**的——只有用户点进「在线」页签才会初始化，`didFinishLaunchingWithOptions` 里根本不碰它。⇒ 「只写不删」的兜底被绑死在「用户走哪个页签」上。
- **修复**：`AlbumApp.swift` 的 `didFinishLaunchingWithOptions` 在首屏渲染前调用 `OnlineGalleryClient.shared.trimDiskCacheIfNeeded()`（内部 `imageIOQueue.async`，不占主线程）；原有「每 30 次落盘体检一次」保留。
- **验证受限（如实记录）**：Windows 上无 Xcode，iOS 包只能由 CI 产出；且 iOS 26 的开发者服务必须走 RemoteXPC tunnel（`pymobiledevice3 remote tunneld` 要求管理员权限，沙箱内拿不到），本机**无法拉起 App**。故本轮只做到「代码路径 + 回归测试」：`tests/test_ios_disk_cache_eviction.py` 8 项全过（淘汰实现契约 4 项 + 启动挂载 3 项 + 版本真源递增 1 项）。真机效果待用户下一次打开 App 后复测缓存目录体积。
- **影响文档**：本文件、`docs/BUG_LEDGER.md`、新增 `tests/test_ios_disk_cache_eviction.py`。

# 2026-10-22 DSH-191：局域网极速更新源 4348 既没常驻、又一直吐 0.8.109 陈年老包（脚本/服务端 · 无客户端改动）

- **现象**：手机设置页写着「更新源 电脑局域网 (192.168.0.106:4348)」，但 `netstat` 里 4348 从来没监听过；前台手动起一次，打印的是「Serving Latest Version: **0.8.109**」，而版本真源 `build.gradle.kts` 已经是 **0.8.120/231**。
- **根因①（版本错）**：`get_latest_apk_info()` 按 `[RELEASES_DIR, ALT_OUT_DIR]` 顺序「取第一个存在元数据文件的目录」——外部技能包发布目录里那份 0.8.109 永远压过刚构建出来的 `android/out`。附带证据：仓库 `android/out/latest.json` 至今还写着 **0.8.64/175**，同一仓库里至少 3 套版本号并存。
- **根因②（没常驻）**：`lan_update_server.py` 全仓库**只有文档提到它**（`docs/MAINTAINER_HANDOFF.md` 自 2026-09-12 起就写成「启动常驻服务」），没有任何 .ps1/.bat/.vbs 启动器，也没挂进 `install-autostart.ps1`。⇒ 它一次都没真正在后台跑过，手机点「检查更新」一直走 1.5 秒超时后静默降级到云端源。
- **修复**：①版本解析改为「扫全部候选目录 → 元数据候选 + 文件名扫描候选 → **按版本号取最大** → **sha256 现场实算**」（元数据里的假 sha 只告警、不采信）；iOS 版本号改读 `ios/project.yml` 真源，不再硬编码 0.8.45/117；日志从外部技能包目录挪回本仓库 `scripts/`；新增 `/download/apk`、`/download/ipa` 别名与 5 秒元数据缓存。②新增 `scripts/start_lan_update_server.ps1`（幂等 + `-Restart`），并挂进 `restart_online_gallery.ps1`，随既有开机自启一起恢复。
- **验证**：`tests/test_lan_update_server.py` 9 项全过（含「陈旧目录压不过新目录」「元数据腐烂时文件名兜底」「sha256 造假以实际文件为准」「跨目录解析新包」）；`http://127.0.0.1:4348/latest.json` 现吐 0.8.120/231 / sha `a89f6237…`；真机点「检查更新」后 4348 日志出现 `192.168.0.107:36120 GET /latest.json` ⇒ **局域网源第一次真正被用上**；`curl` 下来的 APK 与磁盘 sha256 逐字节一致。
- **影响文档**：本文件、`docs/BUG_LEDGER.md`、新增 `tests/test_lan_update_server.py`、`scripts/start_lan_update_server.ps1`。

# 2026-10-22 DSH-190：给 `/api/online/image` 加 `[Image-bytes]` 遥测，逐张实证 DSH-186 双链契约（服务端 1.2.1）

- **背景**：DSH-186 的契约是「查看器链加 `w=1600`，下载/分享链绝不加」。此前只验证了服务端 curl，没证明真机两条链的实际走向。
- **做法**：`/api/online/image` 在响应前打印 `file=… w=… bytes=… degraded=…`（仅非缩略图请求）。
- **实证**：红米真机打开大图 → 连续 8 张 `w=1600 bytes=428898~565832 degraded=False`；走下载/分享 → `w=0 bytes=2321877~2545802`（完整原图）。**两半契约各自成立，查看链与下载链无交叉污染。**
- **影响文档**：本文件、`docs/BUG_LEDGER.md`。

# 2026-10-22 DSH-189：扫描期间主动让出 GIL，消除 ping 超时 3.5s 与手机「连接超时」（服务端 1.2.1）

- **现象**：`logs/supervisor.log` 反复出现「判定为高并发/处理中」——即 `/api/online/ping`（超时 3.5s）连续失败，但进程活着、端口在监听。
- **实证**：探针实测（修复前）扫描期间 349 次 ping：p50=6ms、p90=90ms、**max=4484ms、1 次 >1s**。服务端后台扫描自身耗时中位 2.7s、p90 12.7s、实测尖峰 175s（5895 次采样）。
- **根因**：扫描是「每作品读 manifest + 列目录 + 拼装」的长循环，Python 只在字节码之间切换线程，成片的 CPU 工作把 HTTP 线程挤出 GIL 队列，ping 只能排队。
- **修复**：新增 `_scan_yield_if_needed()`，在 `_inspect_work_dir`（每个作品一次）每 4 个作品 `time.sleep(0.005)` 主动让出 GIL。代价约 0.4s/轮。
- **回归**：同样 50s / 450 次采样 —— p50=4.7ms、**p90=24ms（93→24）**、**max=354ms（4484→354）**、**>1s 次数 0（原 1）**。手机端「连接超时 / 离线快照」的下游症状随之消失。
- **影响文档**：本文件、`docs/BUG_LEDGER.md`。

# 2026-10-22 DSH-188：双端真机巡检发现的 6 个缺陷（Android 0.8.120/231 · iOS 0.8.119/230）

两台真机（红米 13 + iPhone）多维度巡检后修复：

1. **「加载更多作品」永远无效（严重）**：`ONLINE_AUTO_REFRESH_INTERVAL_MS=30s` 的自动刷新成功后会走 `applyOnlineCategoryFilter` → `onlinePageLimit=30` + `scrollTo(0,0)`，把用户点出来的后续页打回 30 套。改法：新增 `onlineFilterSignature()`（分类+季节+流量+搜索词），**只有筛选条件真变了才重置分页与滚动**，刷新/翻页保留滚动位置。真机回归：30 → 点击 → 60/188，跨 50 秒（两次自动刷新）后仍是 60/188。
2. **进出回收站后顶栏「文件浏览」按钮永久消失（严重）**：`switchToOnlineMode()` 把 `modeButton` 设 GONE，与 DSH-097「folderItem 双模式可见」注释自相矛盾。改回 VISIBLE。真机回归：进回收站→返回，按钮仍在。
3. **大图 ✕ 关闭按钮间歇无响应（严重/未稳定复现）**：加 `Log.d` 取证；坐标精确校准后 3/3 轮均正常关闭，翻页按钮亦正常。判定多为自动化注入/窗口焦点切换造成，保留日志便于下次抓取。
4. **传送文件页深色模式白底（一般）**：TransferActivity 13 处硬编码浅色改 `ThemePalette` 动态色，`text()` 助手默认取 `getTextPrimary`。像素采样验证：底色由 rgb(246,244,240) 变为 (18,18,18)。
5. **iOS 在线图磁盘缓存只写不淘汰（中）**：目录实测 **881.2MB / 3547 文件**，App 数据容器 1.03GB。新增 400MB 上限 + 按 mtime 淘汰到 300MB，每 30 次落盘体检一次。
6. **iOS 列表下标越界（中）**：`sizeForItemAt` 早有 guard，`cellForItemAt` / `didSelectItemAt` 却漏了，历史已致 2 次 `EXC_BREAKPOINT/SIGTRAP`（0.8.35/107、0.8.52/124）。补齐在线/本地共 4 处守卫。

- **验证**：Android 官方构建链（assembleRelease + lintVitalRelease）通过；服务端单测 77/77；红米真机 0.8.120/231 逐项回归。
- **影响文档**：本文件、`docs/BUG_LEDGER.md`。

# 2026-10-22 DSH-187：修复局域网中继 `/download/ipa` 一直转发 0.8.114 旧包（服务端 1.2.1）

- **发现方式**：DSH-186 验证时逐字节核对中继——`/latest.json` 声明 iOS 0.8.118 / sha `9ca6d655…`，但 `/download/ipa` 实际吐出 **22,646,374 字节、sha `a5d67106…`**，体积正好等于桌面上的 `album-iOS-v0.8.114.ipa`。iOS 端 `UpdatePackageValidator` 必判「更新包校验失败」，用户会以为中继挂了。
- **根因（两处）**：①`_read_local_ipa_path()` 把桌面 v0.8.114 的绝对路径**写死在候选首位**、命中即返回，所以永远选不到新包；②`_download_upstream` 的 `ipa` 分支**不校验 sha**（`apk` 分支有 `_update_expected_sha` 校验），错包被原样发出去。
- **修复**：新增 `_list_local_ipas()`（扫仓库 `_ipa/`、桌面、`D:\AICode\_ipa*`）+ `_ipa_version_tuple()`；`_read_local_ipa_path(want_version, want_sha)` 改为「按清单版本精确匹配 → 版本号降序 → 逐个验 sha，不匹配跳过」；ipa 分支传入清单 `ios.version_name` 与 sha，挑不到就回源出网，绝不发错包。
- **验证**：服务端单测 77/77；重启后 `/download/ipa` = 22,656,473 字节 / sha `9ca6d655…` 与清单一致；`/download/apk` 931,928 字节 / sha `f2b129ae…` 与 `local_latest.json` 一致。
- **影响文档**：本文件、`docs/BUG_LEDGER.md`。

# 2026-10-22 DSH-186：大图查看改拉服务端缩放图，根治「高清原图加载中」极慢（Android 0.8.119/230 · iOS 0.8.118/229 · 服务端 1.2.1）

- **现象**：苹果端「高清原图加载中」极慢——大图查看链拉的是 2.67MB 均值（最大 4.6MB）原图，2.4GHz 802.11n 半双工实际吞吐仅 1~3MB/s，单张要 1~3s 起步，叠加扫描尖刺更慢。iOS 的 `maxPixel` 只做本地解码缩放，下载的仍是全量原图。
- **服务端**：`/api/online/image` 新增 `w` 参数（长边缩放，PIL LANCZOS → JPEG q85），`build_scaled_image_bytes` 复用缩略图三级缓存（内存 LRU / 磁盘 `w{w}_{md5}.jpg` / single-flight），响应头加 `X-Scaled: ok|fallback;w=…`。实测 2.82MB 原图 → 492KB（5.9 倍缩小），缓存命中 7ms。
- **Android**：`loadFullImage` URL 加 `&w=1600`（0.8.119/230）。**分享/下载链 `downloadOneImageToFile` 不加 w，继续拉原图**（用户要原图进相册/发小红书）。
- **iOS**：`loadImageWithProgress` 新增 `serverWidth: Int? = nil`，`!isThumbnail` 时自动追加 `w=1600` query——对比视图（4920/4944）、大图页（4138）、预取（4204/5009）共 5 个调用点零改动全覆盖；下载分享链（1211 独立构造 URL）不受影响。
- **缓存口径**：两端大图磁盘缓存 key 不变，旧原图缓存继续命中复用，新下载为缩放图，均为查看器可用数据；原图下载链 key 独立互不污染。
- **验证**：服务端 curl 实测 `?w=1600` 返回 492KB / X-Scaled:ok / 二刷 7ms；Android 官方链编译通过、vivo 真机装 0.8.119/230 冷启动正常（主列表 366 套渲染正常）。
- **影响文档**：本文件、`docs/BUG_LEDGER.md`。

# 2026-10-22 DSH-183/184/185：弹窗深色适配补齐 + 预热风暴根治「高清原图加载慢/分享拉图卡死」（Android 0.8.118/229）

- **DSH-184 预热风暴（真凶，服务端）**：多维度巡检时用户反馈「苹果高清原图加载极慢、安卓点文案按钮拉取图卡死」。服务端日志实锤 `thumb prewarm complete: covers=385 elapsed_ms≈47000` 反复出现——DSH-182 预热每次扫描后全量重跑 385 张（47s/轮），持续读 2.67MB 原图 + PIL 解码，把手机端原图请求挤到 D 盘 IO 队列后面。修复：①`PREWARM_MIN_INTERVAL_SEC=600` 全局节流；②预热循环内磁盘缩略图已存在（md5(path_mtime).jpg）直接跳过，不读原图不跑 PIL；③stats 加 `skipped` 字段。重启生效（staleCode=false）。实测：修复后 vivo 点「红书自然」4 张原图 ~9s 完成并唤起分享面板，不卡死。
- **DSH-183 系统弹窗深色遗漏（Android）**：巡检抓到排序/视图弹窗深色模式下仍白底刺眼。根因 `AppTheme` 写死 `Theme.Material.Light`。修复：styles.xml 加 `AppDialogTheme.Dark/Light`；ThemePalette 加 `dialogThemeRes()/popupThemeRes()`；批量替换 33 处 `AlertDialog.Builder` + 2 处排序/视图 `PopupMenu`；6532 下载进度弹窗、6784 文案预览弹窗写死颜色改动态色。PopupMenu 首版用 5 参 Widget style 实测不生效，改 `ContextThemeWrapper` 传完整主题。
- **DSH-185 Android 原图下载优化（Android）**：`downloadWorkImages` 单张逻辑抽成 `downloadOneImageToFile`（原子 rename 口径不变 DSH-118），去逐张 `getFD().sync()` 刷盘、buffer 8KB→64KB。**并发实验证伪后回退串行**：先做过 4 线程池并发，真机实测 6 张原图反而 ~84s——WiFi 是 2.4GHz 802.11n（65Mbps 链速、实际吞吐 1~3MB/s）且半双工，多路并发互相碰撞 + 机械盘随机寻道，比串行跑满带宽更慢。故保留串行协调，只留「去 fsync + 大缓冲」的真实收益。
- **验证**：本地 parity 契约 52/52 全过；服务端单测 77/77 全过；官方构建链编译通过；vivo 真机装 0.8.118/229。
- **影响文档**：本文件、`docs/BUG_LEDGER.md`。

# 2026-10-22 DSH-182：服务端缩略图预热与缓存扩容，根治列表滑动冷图卡顿（服务端 1.2.1）

- **现象**：巡检发现服务端扫描性能是日常病——日志 730 次扫描 >10s（252 次 >30s），曾出现单次 works 请求 json 序列化 41s、后台扫描 155s 的尖刺；手机端在卡顿窗口内拉列表超时 → 显示「离线快照 · 刷新失败」→ 用旧缓存渲染导致卡片异常。
- **定位**：缩略图磁盘缓存命中数恒为 0（内存缓存 500 条先吃掉所有命中），冷生成 0.3~0.7s/张（PIL 解码 PNG），服务重启或滑到冷作品时列表明显卡顿。
- **修复**：①扫描完成后自动后台限速预热每套作品封面缩略图（single-flight，0.12s/张间隔防 PIL 抢 GIL，约 3 分钟填满磁盘缓存）；②内存缓存上限 500→1500（约 45MB）；③`thumbPrewarm` 进度（running/warmed/total/elapsedMs）暴露到 /api/online/status。
- **验证**：服务端单测 77/77 全过；重启后 refresh=1 触发扫描，预热线程实测 0.24s/张推进，磁盘文件随预热增长。
- **影响文档**：本文件、`docs/BUG_LEDGER.md`。

# 2026-10-22 DSH-181：修复 Android 顶部按钮深色模式适配（Android 0.8.117/228）

- **问题**：深色模式下主界面顶部按钮（作品夹/发送/接收/回收站/设置）图标与背景仍是硬编码浅色薄荷绿（rgb 226,244,236），深色下白圈刺眼；「已同步/已扫描」计数胶囊与在线/本地切换按钮同问题。
- **修复**：`iconButton()` 图标着色与圆形背景改走 `ThemePalette.getBrandLightText()` / `getBrandLightBg()` 主题取色；计数胶囊同款替换；`updateSourceModeButtonStyle()` 本地分支改 BrandLight 套色，在线分支深色下图标 rgb(86,190,240)/底 rgb(11,54,80)，浅色保持原蓝色不变。
- **验证**：官方构建链（单测 + assembleRelease + lintRelease + 权限/签名 v2v3）全绿；vivo 真机（10AF3319YR002ZC，USB）安装 0.8.117/228，冷启动无崩溃；系统深色/浅色双模式截图对比，顶部按钮随主题取色、浅色无回归；设置页「外观风格」（跟随系统/浅色模式/深色模式）可见可用，应用内深色覆盖实测生效后恢复跟随系统；局域网更新中转 local_latest.json 同步指向 0.8.117。
- **影响文档**：本文件、`docs/BUG_LEDGER.md`。

# 2026-10-22 DSH-180：对比视图点图进大图双端落地 + iOS 原图预缓存 + 修复 0.8.114 深色模式启动崩溃（Android 0.8.116/227 · iOS 0.8.115/226）

- **对比视图点图进大图（双端）**：对比视图点击任一图区进入全屏大图模式（定位当前页），关闭后回到对比视图原页（页码与布局模式保留）。Android 在 `showOnlineCompareDialog` 手势检测器加 `onSingleTapUp` 复用 `showOnlineImageDialog`；iOS 在 `OnlineComparePreviewController` 左右图容器加 tap，present `OnlineImagePreviewController`（当前画面 0ms 占位）。
- **iOS 在线原图预缓存**：点开作品预览/对比时后台静默并发预下载全部原图到磁盘缓存，点平台分享命中 `areAllWorkImagesCachedLocally` 快路径 0 毫秒唤起，不再现场等待整套 PNG 下载。
- **Android 启动崩溃修复**：`ThemePalette.applySystemBarAppearance` 在 `setContentView` 前调用 `getInsetsController`，MIUI/Android 15+ 上 mDecor 未创建导致 NPE 启动即崩（0.8.114 `f8fbae7` 深色模式引入，真机安装验证时捕获）。修复为调用前先 `window.getDecorView()` 触发 installDecor，`SettingsActivity` 同隐患一并消除；视觉应用由 `onResume` 二次调用兜底。
- **验证**：Android 官方构建链（单测 106 + assembleRelease + lintRelease + 权限/签名 v2v3）全绿；红米真机无线 ADB 安装 0.8.116，冷启动无崩溃，在线模式读到 388 套，对比视图→点图→大图→返回对比页交互闭环通过。iOS 待 CI 出 IPA 装机验收。

# 2026-10-21 DSH-152：对齐苹果底半屏筛选面板与全屏大图交互 + 实装双端全功能深色模式（已构建 0.8.114/225）

- **Android 沉浸全屏纯黑大图交互全面对齐苹果**：
  - 实装 `ZoomableImageView.java`：双指捏合平滑缩放（1.0x~3.5x）、双击快速 2.5x 放大还原、左右滑动手势切图。
  - 彻底淘汰旧版白色 `AlertDialog`，改为纯黑全屏沉浸大图容器，搭配顶部半透明毛玻璃药丸控制条。
  - 缩略图 0ms 占位呈现，原画静默渐变平滑替换，彻底消除闪烁。
- **Android 底部半屏筛选面板（Bottom Half-Sheet）1:1 对齐 iOS**：
  - 废弃居中弹窗，采用底部 18dp 圆角半屏浮层，背景覆盖 45% 黑色半透明遮罩，点击遮罩轻触取消。
  - 顶部对齐：左侧红色「重置清空」+ 中间加粗标题「作品标签筛选」+ 右侧灰色「取消」。
  - 标签网格：季节标签双行排布、流量标签单行排布，支持多选，选中呈现翡翠绿胶囊高亮。
  - 底部操作：全宽 46dp 高度翡翠绿「确认筛选」大按钮，触感舒适丝滑。
- **双端全功能深色模式（Dark Mode）**：
  - **Android 端架构**：实装 `ThemePalette.java`，支持跟随系统 (`THEME_MODE_SYSTEM=0`)、手动浅色 (`1`)、手动深色 (`2`)。
  - 深色调色盘遵循纯净暗黑标准（背景 `#121212`、次级背景 `#1C1C1E`、卡片 `#1E1E1E`、已发卡片 `#181818`、文字 `#F5F5F7`、高亮 `#0F8758`），全链路适配 `MainActivity`、`SettingsActivity` 与系统沉浸状态栏/导航栏。
  - **iOS 端架构**：实装 `AppThemeMode` 与 `AppThemePreferences`，设置页新增「外观」选项组，支持跟随系统、浅色模式、深色模式即时切换（`overrideUserInterfaceStyle`）。
- **服务端与契约一致性**：
  - 统一更新版本为 `0.8.114` (build 225)。
  - 回收站 Tab 角标统计口径 100% 对齐，单测 77/77 全部 PASS，契约测试 52/52 全部 PASS。
  - Android Release APK（SHA-256: 7c547c2ff4c3f07c0dd4e5a59d5ae56f2470962413a17e816ca18241c8825ab9）已部署至本地局域网更新中转与桌面。

# 2026-10-20 DSH-145/DSH-146：移动日志健壮性加固、货架未纳管目录诊断与产线改址发版（已发布 0.8.109/220）

- **DSH-145 移动日志健壮性加固**：
  - 根除 `header_needed` 未定义引用与日志静默吞异常缺陷，实装统一写入接口 `log_portfolio_move`。
  - 支持 UTF-8 BOM 兼容检测与 0 字节空文件自动补齐标准 8 列表头（`时间,设备,作品ID,原路径,目标路径,原使用次数,动作类型,备注`）。
  - 对设备名、作品ID、路径、动作与备注全字段执行换行符清洗（`\r`, `\n`），防 CSV 格式破坏。
  - 增加 `_MOVE_LOG_LOCK` 线程互斥锁与 Windows 瞬时文件锁重试保护。
  - 优化 `_original_parent_dir`：支持包含 `garbage_delete` 动作类型的父路径回溯，全局按年月时间戳倒序扫描所有候选日志文件，智能跳过中间阶段目录定位真正的 Stage 0 货架。
- **DSH-146 货架未纳管目录诊断与灵活扩展**：
  - 在货架扫描阶段对跳过的非标准分类目录执行 `_scan_error("skipped-shelf-dir", ...)` 留痕并在 `/api/online/status` 实时暴露。
  - 新增 `DSH_EXTRA_SHELVES` 环境变量支持，允许配置额外自定义货架名称无需修改源码。
- **产线中间目录迁移改址闭环**：
  - `20261016-Codex-江浙沪团建登高赏秋` 迁移至 `_API产线正在制作/` 后，全面修复目录内部 276 处硬编码绝对路径引用，确保外部工单台账与任务队列一致。
- **发版与发布闭环**：
  - 统一推进至 Android `0.8.109` (versionCode 220) / iOS `0.8.109` (build 220)。
  - CI run `39342568440` 全流水线构建通过并发布至 GitHub Releases `v0.8.109`。
  - 同步官方 SHA-256 并完成局域网更新中转（LAN Update Relay）双端安装包本地落盘。

# 2026-10-17 DSH-179：跨设备剪贴板双向同步开关默认关闭与双端按需开启（已构建 0.8.108/219）

- **默认关闭策略调整**：跨设备剪贴板双向同步开关在 Android（`OnlineService`）与 iOS（`ClipboardSyncPreferences`）两端均调整为**默认关闭（false）**，其他设备若自带微信输入法等剪贴板能力则不受任何打扰。
- **按需手动开启与防回环**：针对个别特定机型（如 32 位老旧设备），用户可直接在手机设置页中手动开启【跨设备剪贴板同步】；开启后方才激活双向同步路由与 180s 阅后即焚防残留。
- **服务端按需过滤下发**：电脑端常驻监视线程（`start_clipboard_watcher`）自动探测已连接设备的 `clipboardSyncEnabled` 状态，仅对明确开启该特性的手机下发剪贴板数据，其余设备完全跳过，省电且免扰。
- **版本对齐与自动回归**：Android `0.8.108/219`、iOS `0.8.108/219`，对等契约（51/51）、移除表面检查全部通过。

# 2026-10-16 DSH-179：跨设备剪贴板双向同步与防残留设置（已构建 0.8.107/218）

- **双向剪贴板同步**：电脑复制文案（Ctrl+C 或服务 `/api/online/send-clipboard`）通过局域网自动同步至手机后台服务（`OnlineService`），手机原生系统剪切板即刻写入，用户在小红书、微信等任意 APP 输入框中长按即可直接粘贴；手机端在相册中复制作品文案时，亦自动向电脑端回传并写入 Windows 剪贴板。
- **隐私保护与阅后即焚防残留**：剪贴板内容仅暂存于系统剪切板与易失内存，不调用高风险读取接口，不在第三方输入法（如微信输入法）中形成永久留存历史；设定 180 秒默认 TTL 延时自清除及新文案覆盖机制。
- **设置页开关管控**：在设置页（`SettingsActivity`）“接收”分组中新增“跨设备剪贴板同步”独立开关，支持随时关闭与开启。
- **局域网更新中转（LAN Update Relay）就绪**：编译并签名 release APK，配置 `local_latest.json`，电脑相册服务自动挂载本机 APK 并提供局域网更新清单，手机设置页点击“检查更新”即可一键升级安装。
- **版本对齐与自动回归**：Android `0.8.107/218`、iOS `0.8.107/218`；Gradle 单元测试（103/103）、Lint 检查（0 错误）、隐私门禁（`verify-removed-surfaces.mjs` 0 违规）、服务端完整回归（`72/72` 包含新增剪贴板端点用例）、跨端契约（`50/50`）全部通过。APK SHA-256：`ab74890eabf0d0894f1ba8ef93b5706499130dc7d7c08dbf188794338c7b910a`。
- **影响文档**：`README.md`、`CHANGELOG.md`、`ios/README.md`、`ios/CHANGELOG.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/BUG_LEDGER.md`、`docs/TEST_PLAYBOOK.md`、`docs/闭环清单.md`。

# 2026-10-15 DSH-178：修复时间排序下已使用作品不置顶（已发布 0.8.106/217）

- 还在保留倒计时内的已使用作品现在始终显示在在线相册列表顶部；活跃组按首用时间排序，其他作品仍按“时间”设置升序/降序。
- 修复服务端、Android、iOS 三处排序实现，并新增行为回归与跨端契约，锁定“活跃已用置顶、其余按时间排序”的规则。
- 自动回归：旧服务端排序先复现失败；修复后服务端全套 `71/71`、平台 `test_*.py` 脚本 `13/13`、跨端契约 `50/50` 通过。Android `0.8.106/217` 本机 Release、Gradle 单测、Lint、APK 权限和签名检查成功；本机 APK SHA-256 `e546f79dd17e900ce9bce101c52cfdbfbd91cf29c0b6c47fb874b5fab57cb037`。main CI [`38727831238`](https://github.com/zwmopen/team-video-workflow/actions/runs/38727831238) 中 Android、Windows、iOS、Relay、生产 Relay live E2E 与发布全部成功；iOS XCTest `51/51`。正式 Release [`v0.8.106`](https://github.com/zwmopen/gallery-updates/releases/tag/v0.8.106) 的 APK/IPA/EXE 分别为 `0c550beaf9bb3fd79826804b6132f683c52bebc81b2a3582b2b877d66c84f36b`、`cffeee2f49af7a75630a498a9788f05f0e45feb1b2204d9013de85f04699d7dc`、`7ed80e6a73fdcb6339ca1d9344554947df227c2466ffceec36f3cb7365dca298`，下载后哈希与 Release 清单一致；`latest.json` 和 `altstore.json` 均回读 `0.8.106/217`。手机按用户安排未安装、未操作，真机版本与交互验收未声称通过。
- 简化/防呆：复用现有 `useCount` 与生命周期到期字段，不引入新状态或网络步骤；过期使用记录仍进入普通时间排序。
- 发布证据：Release 资产与索引于 2026-10-15 19:42（+08:00）发布；回读记录见 `D:\AICode\运行数据\dsh-evidence\20261015\dsh-178-release-38727831238\release-readback.json`。影响文档：`README.md`、`ios/README.md`、`docs/BUG_LEDGER.md`、`docs/TEST_PLAYBOOK.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/闭环清单.md`、`ios/CHANGELOG.md`；设计、架构或协议无变化。

# 2026-10-12 DSH-177：生产 Relay 发布门禁修复并正式发布 0.8.105/216

- 发现主分支的正式发布 job 只依赖 Windows、Android、iOS 构建，没有依赖同次推送启动的 `remote-relay-live-e2e`；若 live E2E 失败，发布仍可能继续。
- 修复 `.github/workflows/device-share-hub.yml`：正式发布现在等待生产 Relay live E2E 与三端构建全部成功；build-only 手动运行仍不会发布。
- main 合并提交 `636c47a48e211356025d0caac77ac5275d41704d` 的 CI run [`38271093604`](https://github.com/zwmopen/team-video-workflow/actions/runs/38271093604) 全部成功：Windows、Android、iOS、生产 `remote-relay-live-e2e` 和 `publish-gallery-updates`。
- 正式 Release [`v0.8.105`](https://github.com/zwmopen/gallery-updates/releases/tag/v0.8.105) 于 `2026-10-12T15:43:26Z` 发布。APK 921,845 字节，SHA-256 `24d5f794e090c49baa8c720f738f39c6acdfa4d6f309d9a2ae53f164cde7bf62`；AltStore IPA 22,611,835 字节，SHA-256 `518db203b46bb6599d52831edfd3b7e79d6935d8a729787ea424db2a8eb35df3`；Windows EXE 7,576,576 字节，SHA-256 `820ef4cd1f1eafe610970bd440b45dc598515cd0cee591d6104dd4e08b6ea2ed`。下载文件哈希与公开清单一致。
- 更新索引反读：GitHub Contents API 和公开 `latest.json` 均为 Android/iOS `0.8.105/216`、Windows `V4.3.33`；`altstore.json` 首个版本为 `0.8.105/build 216`。发布 job 当时记录 raw CDN 仍返回旧缓存 `0.8.78`；之后按正常 URL 重新 GET 已返回 `0.8.105`，缓存传播完成。
- 用户明确要求本轮只发布、不操作手机；Android/iPhone 安装和真机验收仍未执行，不以 CI 或 Release 资产替代设备验收。
- 影响文件：`.github/workflows/device-share-hub.yml`、`README.md`、`ios/README.md`、`CHANGELOG.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/BUG_LEDGER.md`、`docs/闭环清单.md`；未改变客户端代码或协议。

# 2026-10-12 DSH-176：切换分组后缩略图排队、成批出现（候选 0.8.105/216）

- Android 在线列表切换分组、搜索或视图重绘时，现在清除尚未开始的旧缩略图请求；新列表首批仅提交 8 张，并按屏幕顺序渐进放行，避免前一组积压的请求长期挡住当前组。
- 回归：Android 缩略图优先级静态检查 4/4、Android 定向静态检查 10/10、iOS/Android 契约 50/50；本机 `build-local.ps1 -AndroidOnly` 的 `testDebugUnitTest`、Release、Lint、权限与 APK v2/v3 签名检查通过。
- APK：`0.8.105/216`，SHA-256 `C0312ECBF44F649D3189C2762762E55084B5187C0ECB34B3F98DF0F459E19647`，位于 `tools/device-share-hub/android/out/album-Android-v0.8.105.apk`。
- 版本统一到 Android `0.8.105/216` 与 iOS `0.8.105/216`。iOS 仅对齐版本元数据，本次未改 iOS 图片行为。
- 只读 `/api/online/status`：Pillow 12.3.0 可用、`fallbackOriginal=0`、内存缓存 500/500、磁盘缓存 1864/2000；这只能说明服务端具备缩略图缓存，不能代替新手机冷缓存计时。
- build-only CI `38264200990` 全部 build/relay-check jobs 成功；live relay E2E 与发布 job 按 build-only 范围跳过。CI Android APK SHA-256 `2aaa1c149ca2c86937139e63a9cd8884b92b14006aebcf01f249d9dc352934f9`，iOS IPA SHA-256 `F5A43B5226834D713C5A545AED16C7A612A64F051FD9091481E5A93C7A6CFC30`，均为 `.105/216`。
- USB-only 探针未识别本轮所说的新手机：Xiaomi 15 仅以蓝牙设备出现，唯一 USB Composite Device 是笔记本内置 RGB Camera；ADB 只有旧 M2006C3LC 无线条目，故尚未安装或测量真机冷/热缓存耗时。当时尚无正式 Release；随后由 DSH-177 发布 `v0.8.105` 并更新公开索引。
- 影响文档：README、ios/README、docs/MAINTAINER_HANDOFF.md、docs/BUG_LEDGER.md、docs/闭环清单.md、`.github/workflows/device-share-hub.yml`；客户端架构与协议未变化。

# 2026-10-12 DSH-175：iOS 后台同步状态反复闪回（候选 0.8.104/215）

- 根因：iOS 在线自动探测定时器为 6 秒，且静默自动刷新仍无条件把顶部状态改成“正在同步电脑在线作品…”。列表已可用时，后台轮询也会显示成前台加载。
- 修复：自动探测间隔调整为与 Android 一致的 30 秒；静默刷新且已有作品时保留当前同步状态，首次加载和用户主动刷新仍显示进度。
- 回归：iOS 状态/界面契约检查 31/31、iOS/Android 跨端契约 50/50；build-only CI `38260401299` 成功，XCTest 51/51。
- IPA：`com.zwm.album 0.8.104/build 215`，最低 iOS 12.0；SHA-256 `A1D97290C9DCFB4769B10B904432F341EC6BC1E3213D54658ABC8CB9D124934B`，产物位于 `D:\AICode\运行数据\dsh-evidence\20261012\ios-38260401299\`。AltStore IPA 无嵌入 provisioning profile。
- 设备状态：最新 USB-only 探针仍未识别 Apple USB 硬件，usbmux 列表为空；IPA 尚未安装，未做修复后 iPhone 截图或交互回归。build-only 未触发正式 Release 或更新索引。

# 2026-10-12 DSH-174：iOS 刷新后顶部状态仍停在“正在同步”（候选 0.8.103/214）

- 根因：`loadOnlineData` 已清除同步覆盖文案并更新作品数组，但 `renderOnlineUI()` 只刷新分类和列表，没有重新计算顶部状态标签。
- 修复：列表每次渲染时调用 `updateOnlineStatusHint()`；新增静态回归守卫。`test_ios_compare_ui.py` 29 项通过。
- 当前边界：源码与定向静态回归通过；build-only CI、IPA 安装和 iPhone 状态回读待完成。USB-only 探针本轮只枚举到 Redmi Note 8，未枚举 iPhone。没有正式 Release 或更新索引。

# 2026-10-12 DSH-173：Android 单图大预览关闭按钮固定右上角（候选 0.8.102/213）

- 现象与根因：两台小米的 Android 单图大预览中，关闭 `×` 出现在左上角。`showLargeImage()` 先加入固定宽度关闭按钮，再加入占满剩余空间的标题，因此按钮自然排在左边。
- 修复：保留标题权重，把关闭按钮移到标题之后，让它显示在顶栏右端；关闭事件和预览图片/翻页逻辑未变。
- 构建与安装：本机 Release `0.8.102/213`，SHA-256 `4338D0E7A6C5EB9B087616AA5B2F6FF5EBBC7B18ED67ED811FA1010DAEF709DF`；`testDebugUnitTest`、`assembleRelease`、`lintRelease`、APK 权限及 v2/v3 签名验证通过。已保留数据覆盖安装到 Redmi Note 8 USB 与 Xiaomi M2006C3LC 无线 ADB，PackageManager 均回读 `0.8.102/213`。
- 真机回归：两台手机单图预览截图及屏幕树均确认 `×` 在右上区域；点按后均返回列表。无线机在线列表恢复显示 367 套；全屏对比检查素材/成品、P1→P2、上下同框/左右并排及右上角关闭。日志最近 600 行未发现目标应用 FATAL。截图和脱敏屏幕树见 `D:\AICode\运行数据\dsh-evidence\20261012\xiaomi-0.8.102-full-preview\`。
- 影响文档：无（只修正既有单图预览的标题栏排列，不改变工作流、架构或通信协议）。同步更新 README、BUG_LEDGER、MAINTAINER_HANDOFF、TEST_PLAYBOOK 与闭环清单。
- CI/发布边界：build-only run `38250873510` 对提交 `0b17ead82c764500bcac7972678b6004d24f6be1` 成功；该 run 的 Android `.102/213` 与 iOS `.100/211` 构建通过。没有创建正式 Release，未改公开更新索引。

# 2026-10-12 DSH-171 设备续验：候选推送与 build-only CI（Android 0.8.101/212；iOS 0.8.100/211）

- 候选提交 `f0a6e7b` 已推送到 `codex/dsh-152-isolated-fix`。GitHub Actions run `38232030731` 全部完成成功；Android Release build/test/lint、iOS build 与 XCTest 51/51、Windows portable 和 relay 检查均通过。`remote-relay-live-e2e` 与 `publish-gallery-updates` 按 build-only/非 main 分支条件跳过，没有正式发布或更新索引。
- CI Android APK `0.8.101/212` SHA-256：`cb3db49c725f1ca1e0e71d02c2589f6fc073b2013e9e962c70c4f115bbd6ebd7`；与本轮已在 Vivo 安装并检查的版本号一致。iOS IPA `com.zwm.album 0.8.100/211` SHA-256：`bed6f64436fb1a22c8899cdf369c0cfeab9f8df3a3e1a46d1fb5bb689f8faf92`；IPA 内版本与校验文件一致。
- IPA 已生成并通过 CI XCTest，但本机最新 USB-only 探针连续未枚举 Android 或 iPhone，因此本轮没有进行 iOS 安装回读或 iPhone 视觉/交互验收。iPhone 上一次可读版本为 `0.8.95/206`；当前设备状态未取得。没有修改息屏设置。
- 当前证据证明候选已推送、CI 构建成功；不代表 iOS 已安装或正式发布。后续需 iPhone 重新 USB 枚举并解锁/信任后安装准确 IPA，再核对版本与界面。

# 2026-10-12 DSH-171 设备续验（Android 0.8.101/212；iOS 源码候选 0.8.100/211）

- Android 将上下同框加载完成后的“素材/成品”标签按 FIT_CENTER 实际图像矩形放到图片内右下角；左右并排标签放在各自图片下方并保持紧凑间距。主页缩略图继续保持完整 3:4，标签在图内底部居中。
- Android Release 本地构建、Gradle 单测、Release Lint、APK 权限及 v2/v3 签名检查通过。APK SHA-256：`D5F4827BE2F4E9A26BB6D317E849C0BC25C68D1B53FD9C509F2A392DEA9D620C`；已安装到 USB Vivo V2327A，PackageManager 回读 `0.8.101/212`。主页、上下同框、左右并排、P1→P2 翻页与右上角关闭均完成真机检查；主页显示 369 套，与只读 `/api/online/status` 的 `totalWorks=369`、`scanRevision=154`、`refreshing=false` 一致。目标应用日志未见 `FATAL EXCEPTION`。
- 证据截图：`D:\AICode\运行数据\dsh-evidence\20261012\vivo-closure-current.png`、`vivo-closure-compare-current.png`、`vivo-closure-side-by-side-current.png`、`vivo-closure-page2-current.png`、`vivo-closure-home-return-current.png`。Android 对比页面状态守卫 18/18、iOS 对比 UI 静态检查及跨端契约 50/50 通过。
- iOS 源码候选 `0.8.100/211` 已修正加载状态与短标签按 aspectFit 实际图片区域定位；静态检查通过。iPhone USB/usbmux 可枚举，息屏时应用清单回读仍为 `0.8.95/206`。没有匹配 IPA，且 Windows 无 Xcode/Swift；未安装或视觉/交互验收新候选。当前 iOS 源码还未进入远程构建环境。
- 本轮未捕获动态 `高清原图加载中 N%` 画面，不能将百分比视觉验收记为完成。未推送、未触发 CI、未发布或更新索引。
- 影响文档：`README.md`、`ios/README.md`、`ios/CHANGELOG.md`、`docs/ALBUM_WORKFLOW_DESIGN.md`、`docs/BUG_LEDGER.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/TEST_PLAYBOOK.md`、`docs/闭环清单.md`。

# 2026-10-12 DSH-157：在线列表快照秒回与后台刷新（候选 Android 0.8.100/211；iOS 0.8.99/210）

- 定位到在线列表路由同步等待全库扫描和共享锁；实测 `scan_ms` 可超过 60 秒，Android 读超时为 12 秒。序列化、压缩和服务端写出不足以解释该超时。
- `/api/online/works`、`categories` 与 `filter-options` 先返回最近完整快照，过期刷新与到期巡检移到单飞后台任务；扫描完成递增 revision，两端根据列表快照 revision 自动补拉，覆盖后台扫描先于首次指纹轮询完成的竞态。未延长客户端超时。
- Android `0.8.100/versionCode 211` Release 本地构建、单测、Lint、APK 权限与签名检查通过；APK SHA-256：`1CE5F3493484CAC70E5E95408402C9D77EE4D3900D3D0A23FFEDF37F697496F9`。候选服务端 70/70、主服务 64/64、iOS UI 静态检查通过、跨端契约 50/50。
- 主服务工作树中的定点修复已通过编译和 64 项测试，并按既有脚本重启；安全 `/api/online/status` 回读 `ok=true`、`staleCode=false`、`totalWorks=380`、`scan.revision=1`、`refreshing=false`。没有手工请求有清理副作用的 works/categories 路由。
- Android/iOS USB 当前均未枚举；Android `0.8.100/211` **未安装**，iPhone 没有匹配 IPA，未安装或触控验收。该候选未发布、未推送、未更新索引。
- 影响文档：`docs/BUG_LEDGER.md`、`docs/闭环清单.md`；应用列表协议新增 scan revision 字段，不改变作品数据格式。

# 2026-10-12 DSH-171 补充：统一高清原图加载提示并限制在图片内（Android 0.8.98/209；iPhone 0.8.97/208）

- 对比视图的素材与成品加载态统一显示“高清原图加载中 N%”；iOS 单图原图预览同步使用“高清原图加载中…”。
- Android 与 iOS 均按 FIT_CENTER/aspectFit 后的实际可见图像矩形放置右下角状态；状态框宽、高受该图像区域约束，Android 窄图缩放并省略超长文字，iOS 单行自动缩字，控件框不越出图片。
- 复用现有进度回调与页代次，不新增网络请求或加载状态机。Android `build-local.ps1 -AndroidOnly` 已通过单测、Release、Lint、APK 权限与 v2/v3 签名检查；产物 SHA-256：`8377793ed319454ebfed01c35373f2f16245c88c4aabea635804329ef64863b8`。
- 定向静态回归通过：Android 页面状态、对比卡、预取；iOS 对比 UI、预取、客户端；跨端契约 `50/50`。USB-only 探针本轮未枚举 Android 或 iPhone，因此两端均未安装或做本轮实机视觉验收；iOS 无 IPA，未进行 Xcode 构建。没有正式发布或更新索引。
- 影响文档：`README.md`、`ios/README.md`、`docs/ALBUM_WORKFLOW_DESIGN.md`、`docs/BUG_LEDGER.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/TEST_PLAYBOOK.md`、`docs/闭环清单.md`、`ios/CHANGELOG.md`；无架构或协议变化。
- 简化与防呆：复用既有图片几何和进度标签，不加新状态；在测量阶段限制控件边界，避免长文案越界。

# 2026-10-12 DSH-172：Android 本地构建提效与中文路径兼容（构建工具，不改应用版本）

- `build-local.ps1 -AndroidOnly` 遇到非 ASCII 项目路径时，自动在 ASCII 临时目录构建，验证 APK 后只回写 APK、SHA-256 与元数据；成功清理暂存目录，失败保留诊断现场。
- Android 项目显式启用 Gradle 任务输出缓存和 AndroidX；GitHub Actions 的 `setup-java` 启用 Gradle 依赖/用户缓存。
- Windows 本地 Android 候选 `0.8.97/208` 首轮构建、单测、Release Lint、APK 安全检查与 v2/v3 签名校验成功，首轮耗时 66.9 秒；稳定暖缓存复跑 14.2–14.5 秒，68 个任务中 41 个命中缓存；Gradle 守护进程重启样本为 47.5 秒。APK 920,420 字节（0.88 MiB），最终保留包 SHA-256 `18b57ff089e154cdd7977dd1b388c6cd00a8b7c2e54c7c55e4a85018c4b3b22d`。签名证书指纹与本地 `.92` APK 相同。计时仅代表当前 Windows 主机，不是性能承诺。
- 工具空间审计：Android SDK 0.54 GB、Gradle 全局缓存 0.75 GB、Gradle 9.4.1 发行版 0.14 GB（约 1.43 GB，共享工具/缓存）；项目构建目录约 3.8 MB，APK 0.88 MiB；本轮 ASCII 暂存峰值 13.33 MB，成功后已清理。共享缓存并非本应用独占。
- 尚无本轮 CI、安装、设备回归或 Release 证据；当前 ADB 未枚举 Android 设备，iOS 仍需 macOS/Xcode。未推送源码、未触发云端流水线。
- 影响文档：`README.md`、`docs/SOURCE_BUILD_AND_RECOVERY.md`、`docs/BUG_LEDGER.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/TEST_PLAYBOOK.md`；应用架构和通信协议无变化。

# 2026-10-12 DSH-171：主页对比缩略图尺寸与标签位置、iOS 加载提示锚点（源码候选 Android 0.8.97 / iPhone 0.8.96）

- Android 主页对比卡按可见条宽度放大，双图各保持 3:4，尺寸向 iOS 靠齐；双端“素材/成品”改为各自图片内底部居中标签。
- iOS 全屏原图进度按 scaleAspectFit 后实际可见图像矩形定位在右下角，不再固定贴在面板边缘。
- 版本：Android 0.8.97/versionCode 208、iPhone 0.8.96/build 207。iOS 对比 UI、Android 对比预览静态守卫、两端翻页/预取门禁、iOS 客户端和 49 项跨端契约均通过；Windows 无本地 Gradle/Xcode，本轮尚无新 CI 包、安装或真机回归。
- iPhone 熄屏期间是否影响 Sideloadly 安装待下一次 IPA 安装实测；当前没有改动手机息屏设置。没有正式 Release 或更新索引。
- 影响文档：README.md、ios/README.md、docs/BUG_LEDGER.md、docs/MAINTAINER_HANDOFF.md、docs/TEST_PLAYBOOK.md、ios/CHANGELOG.md；三端架构与协议设计文档无变化。

# 2026-10-11 DSH-170：Android 对比视图加载态、关闭位置与左右标签（候选 0.8.96 / 207）

- **用户反馈**：Android 全屏对比页的“正在加载原图”状态必须完整位于实际图片右下角；关闭叉号固定右上角；左右并排时“素材/成品”放在各自图片下方并贴近图片。
- **修复**：状态和短标签按 `FIT_CENTER` 后图片的真实显示矩形定位，不再按黑色面板边界定位；左右并排给图片底部留出紧凑标签位，标签置于图片外沿下方；顶部控件预留关闭按钮区域，关闭按钮固定到右上角。
- **版本/验证**：Android `0.8.96 / versionCode 207`；build-only CI `38149511506` 的 Android test/build/lint 全部成功。APK SHA-256：`400f60b5391cb8d0af191866693c16d95abfbcb1b99fe8b536836c774c04578a`。已安装到 Vivo V2327A（`10AF3319YR002ZC`），设备回读版本为 `0.8.96/207`。
- **真机界面回归**：检查上下同框、左右并排 P1/P4/P5/P6、切回上下模式及关闭返回主页；关闭按钮位于屏幕右上角，左右标签紧贴各自图片下方且不压图。截图/UI 证据保存在 `D:\dsh_build_20261011\ci-v0.8.96-dsh170\`。运行时图片加载太快，未截到“正在加载原图”状态；该状态的图片内右下角定位通过静态守卫和代码路径核验，动态百分比仍未验证。
- **发布边界**：run `38149511506` 的 `remote-relay-live-e2e` 与 `publish-gallery-updates` 均跳过；没有正式 Release 或更新索引。iOS 代码本轮未改，仍为 `0.8.95 / build 206`。

## 2026-10-12 DSH-170：iOS 专用侧载与设备回读补记

- run `38149511506` 的 iOS macOS 构建成功；IPA `album-iOS-v0.8.95-altstore.ipa` SHA-256 为 `D763EEEB934D020A146B6EC7E93715E26E55418822DA3A77BF14E285E9A872C5`。本机没有 Xcode，iOS 包由 CI 构建，并非 Windows 本地编译。
- 使用项目专用 `ios-sideload-automation` 技能安装；设备回读版本 `0.8.95`、build `206`。设备截图确认主页显示 `已同步电脑在线作品 · 共 395 套`，对比画面能显示素材原片和成品。
- iOS 26.6 不支持当前远程触控接口要求的 iOS 27+ 操作，且本机没有 WebDriverAgent；iPhone 点按交互仍未完成自动化验收。截图可见不等于完整交互通过。
- 本次没有正式 Release 或更新索引；run `38149511506` 的 live E2E 与发布 job 跳过。

## 2026-10-11 DSH-169：全屏对比标题控件统一与 Android 当前页优先预加载（候选 0.8.95 / 206）

- Android/iOS 全屏预览将“对比视图”标题与布局模式控件统一为居中、同高同字号的小模块；iOS 按屏宽自适应模块宽度，关闭按钮保持居中，预览画布去掉浅色卡片边框并与黑色背景融合。
- Android 对比预取改为等待当前页所有可见原图成功或失败后，才顺序预取后两页的素材/成品；翻页或关闭时使旧队列回调失效，当前页请求优先。图片客户端暂无取消句柄，翻页时最多有一条已发出的预取请求继续完成，随后不会再派发旧队列请求。
- Android `0.8.95/206` 已通过 build-only CI 并安装到 Vivo；设备上检查了上下同框、左右并排、翻页、滑动和主页状态。实测发现的加载位置、关闭位置、左右标签位置问题由 DSH-170 跟进。
- iOS `0.8.95/206` 通过 build-only CI；iPhone 已恢复 USB mux 枚举，但本轮尚未安装或完成 iOS 交互验收。冷缓存下动态原图百分比仍未捕获。
- 没有触发正式发布、生产 Relay E2E 或更新索引。

## 2026-10-11 DSH-168：对比预览图片居中与标签/加载态分离（本地候选 0.8.94 / 205）

- 左右并排时，素材/成品短标签移到各自画面顶部；上下同框时标签放到右侧留白。Android 和 iOS 图片视图不再为标签预留横向宽度，按 FIT_CENTER/aspectFit 在完整面板中居中。
- 原图加载期间显示“正在加载原图 N%”；原图成功后隐藏进度并显示“素材 / 成品”。原图失败时保留明确失败状态；没有关联素材时继续显示空素材说明。
- Android 候选为 `0.8.94 / versionCode 205`。`testDebugUnitTest` 103/103、Release 构建成功、Lint 0 错误/92 警告，APK v2/v3 验签通过，SHA-256 `C9A09CF70EE8AE26131638CCC108B964B0584EB5B03E3F4035C30B3811DD399B`。Vivo 覆盖安装被设备拒绝，手机仍为 `0.8.92/203`；安装和触控回归待设备解锁并允许安装。
- iOS 工程版本为 `0.8.94 / build 205`。Android 对比状态守卫 12/12；iOS 对比 UI 静态门禁 17/17、预取队列 11/11、客户端 15/15、跨端契约 49/49 通过；Windows 无 Xcode/Swift，iPhone USB mux 当前未枚举，没有构建 IPA 或做 iPhone 验收。
- 没有推送、CI 构建或正式发布。
- 手动 CI 默认使用 build-only；只有显式选择 full 才运行会写入生产 Relay/R2 的 live E2E。本轮未触发 CI。
- 影响文档：`README.md`、`docs/ALBUM_WORKFLOW_DESIGN.md`、`docs/MULTI_PLATFORM_SPEC_AND_GOALS.md`、`docs/BUG_LEDGER.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/TEST_PLAYBOOK.md`、`ios/CHANGELOG.md`；协议与服务端行为无变化。

## 2026-10-11 DSH-167：iOS 对比视图当前页优先与逐图预取（源码候选 iOS 0.8.93 / build 204）

- iOS 图片加载器返回可取消请求句柄；翻页取消上一页可见原图/缩略图与正在执行的预取，取消后不再派发进度、完成回调或启动缩略图重试。
- 对比预览先加载当前页成品与素材原图；冷缓存时只用已缓存缩略图占位，不启动缩略图网络请求，避免与原图争抢连接。两张当前页请求完成后，才逐张预取下一页和下下页的成品/素材。翻页会清空旧图片，并以页代次屏蔽迟到回调；素材原图失败时即使仍显示缓存缩略图，也会结束进度状态。零相似度时隐藏重复的“对比视图”徽标。
- iOS 候选版本为 `0.8.93 / build 204`；Android 未改代码，仍为 `0.8.92 / versionCode 203`。新队列静态门禁 11/11、iOS 客户端 15/15、对比 UI 10/10、跨端契约 49/49 通过。
- 当前 USB mux 已识别 iPhone，已安装 App 查询为 `0.8.77 / build 188`；本机无 `xcodebuild`、Swift 编译器或 `.93` IPA，Developer screenshot 也因缺少 DDI/tunneld 无法获取。当前修改未编译、未安装、未做 iOS 真机交互验收。
- Vivo Android `0.8.92/203` 本轮复核了 395 套状态、对比页素材/成品、上下/左右布局、P2/P3 箭头和手势翻页；未触发删除/重置/分享。没有推送、发布或更改线上更新索引。
- **影响文档**：`README.md`、`docs/BUG_LEDGER.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/MULTI_PLATFORM_SPEC_AND_GOALS.md`、`docs/TEST_PLAYBOOK.md`、`ios/CHANGELOG.md`；Android 产品代码与服务端协议无变化。

## 2026-10-11 DSH-162 / DSH-163 / DSH-164 / DSH-165：对比视图三端布局、素材页位与移动端操作栏统一（Android/iOS 0.8.92 候选）

- **持续闭环**：回读原始 iOS 对齐方案、用户长消息和会话证据，补齐 `docs/BUG_LEDGER.md` 的诉求回查矩阵；新增明确规则：只有目标端真机与发布证据齐全才标“已解决/已发布”，其余按源码、自动验证、构建、安装、真机、发布分层记录。
- **文档同步**：iOS 静态回归口径由 12/12 更正为 15/15；README、维护交接和 BUG 台账都保留当前 iOS 无 IPA/USB mux 的边界。
- **影响文档**：`README.md`、`docs/BUG_LEDGER.md`、`docs/MAINTAINER_HANDOFF.md`、`ios/CHANGELOG.md`；产品协议和 UI 行为未改变。

- Android 对比卡片改为 3:4 图块（84×112dp），素材/成品标签移到图片外侧独立一行；全屏对比去掉浅色边框和底部提示，标题统一为“对比视图”，上下同框/左右并排模块同高同字级，关闭按钮改为居中的 `×`，翻页只保留 `‹`/`›` 与页码。
- Android 本地和电脑在线作品的操作栏统一居中并固定顺序为“重置状态 / 复制路径 / 删除”；本地全屏预览也使用 `×`、`‹`、`›`。对比原图加载保留右下角百分比反馈，并按当前页、相邻页顺序预加载。
- Android `OnlineWorkEntry` 保留 `sourceImages`/`sourceNames` 的空槽位，避免某页没有素材时后续页错位；iOS 在线解析器同样按页保留空槽位，修复“该页没有关联素材”的错误关联。
- iOS 在线卡片放大为 3:4 预览高度，标签只显示“素材/成品”；对比预览去掉边框和底部提示，两个顶部模块固定同宽，操作按钮使用“重置状态”。
- 最终 Android Release APK：`0.8.92 / versionCode 203`，SHA-256 `EE0A104E13CA2B404DA7893F3FB0372210BD92833BF6B53FE3B423F22EC2B8AC`；单测 103/103，Release Lint 0 错误/94 警告，APK v2/v3 验签通过。Redmi 与 Vivo 两台均已覆盖安装并回读 `0.8.92/203`；两台都完成在线 395 套、对比上下/左右、素材/成品页位、本地全屏预览和箭头翻页回读。
- 本轮把 Android/iOS 全屏进度文案统一为“加载原图 xx%”；iOS 空素材槽位统一显示“未关联素材”，不再把空槽位写成“无素材原片”。
- DSH-165：iOS 顶部同步状态改为固定可见的状态条，切换、同步中、成功、离线快照和失败都有明确文案；成功态显示“已同步电脑在线作品 · 共 N 套”。
- DSH-165：iOS 对比卡片按屏幕宽度自适应，双图保持 3:4 并放大可视区域；对比模式去掉外层浅框，缺素材页仍打开对比预览；左右并排给容器补稳定高度，避免图片被压到顶部。
- DSH-165：老缓存只有 `sourceNames` 时按成品页位重建 `__src__` 请求标识，继续保持素材/成品页位一一对应；新增 `tests/test_ios_compare_ui.py` 静态契约。
- iOS 静态门禁 `test_ios_online_gallery_client.py` 15/15、`parity_ios_android.py` 49/49；当前 Windows 没有 Xcode、Swift、IPA 或可用 iPhone USB mux，因此没有把 iOS 静态检查冒充实机验收。
- 本轮只保留隔离工作树和本地 APK，未推送、未发布、未更新发布索引。

## 2026-10-11 DSH-154 / DSH-157 / DSH-158 / DSH-159 / DSH-160 / DSH-161：重试状态、列表超时诊断、更新反馈、三端元信息与视图文案对齐（Android/iOS 0.8.92 候选）

- Android DSH-158：无快照连接失败页不再渲染电脑局域网地址；修正启动快照预热与串行分类加载注释。
- Android DSH-159：手动检查更新立即把按钮改为“正在检查…”并禁用，结束后恢复原文案和按钮，避免长时间点击无反馈或重复请求。
- iOS DSH-154 体验补齐：点按失败缩略图重试时显示活动指示器，完成、切换图片和单元复用都会清理等待/失败状态；保留有界重试与 VoiceOver 提示。
- iOS DSH-160：在线作品卡统一显示 `💻 电脑在线 · N 图 · 使用态`，与 Android 和既定用户口径一致；季节/流量类型不再冒充设备来源标签。
- DSH-157：服务端候选为 categories/works 记录清理、扫描、聚合、JSON、gzip、响应头、socket 写入耗时及聚合字节/数量；不记录请求地址、查询、IP 或作品内容。`scan_ms` 仍合并锁等待与扫描，`write_ms` 只表示服务端 socket 写入，不代表手机收到首字节；根因仍 `UNVERIFIED`。现场服务已重启并回读 `staleCode=false`、库存 395、扫描错误 0；重启后自然记录 12 条 categories 计时（首次 cleanup 3.850 秒，后续 scan 0.731–1.850 秒，写 socket 0–1 毫秒），尚无 works 请求计时。
- DSH-157 现场复测：已解锁 Redmi `e3b58850` 安装 `.92/203` 成功，切换到“电脑在线”后 395 套作品正常渲染；服务日志自然记录 `route=works status=200`，原始响应约 4.72MB、gzip 后约 0.95MB，手机端未复现 timeout。Vivo 仍锁屏且保持 `.91/202`，因此条目保留为“部分验证、根因未完全关闭”。
- DSH-161：修正 Android 视图菜单把实际单列作品卡误称“**双列网格大图**”的问题，改为“**大图缩略图**”，与当前渲染行为一致；不改变视图状态协议或数据。
- Android `versionCode=203` / `versionName=0.8.92`；iOS `CURRENT_PROJECT_VERSION=203` / `MARKETING_VERSION=0.8.92`。
- `.91` Android 实机证据：在线启动仅一次 works 请求（排队约 1ms，12,158ms 后无状态/0 字节读超时），395 套快照保留，短提示为“连接超时”。
- 历史 `.92` Release APK 本地构建、签名核验成功，SHA-256 `A14BAA0F65D7D77F7A6C0164D464BF24A1A845043426D35F96E2518C610BF984`；Android 单测 103/103、Release Lint 0 错误/93 警告、UI 源码守卫 6/6。该包曾因设备锁屏被拒绝安装；最终候选与实机证据见上方 DSH-162/163。
- iOS 静态门禁 15/15；Windows 无 Swift/Xcode 工具链，iPhone USB mux 返回空列表，没有 `.92` IPA 或 iOS 真机验收。服务端隔离回归 63/63 通过。
- 服务端只读 `/api/online/status` 返回 200；不手工探测有到期清理副作用的列表/分类接口。Supervisor categories 超时不能证明是此次手机请求的唯一根因。
- 简化与防呆：错误态统一用固定提示；更新检查持续显示进度并防连点；缩略图复用会重置等待状态；诊断日志只保留固定路由和聚合数字。
- **影响文档**：`README.md`、`docs/ALBUM_WORKFLOW_DESIGN.md`、`docs/BUG_LEDGER.md`、`docs/MAINTAINER_HANDOFF.md`、`docs/TEST_PLAYBOOK.md`、`docs/COMPATIBILITY_AND_TEST_MATRIX.md`、`ios/README.md`、`ios/CHANGELOG.md`。只保留本地候选，不推送、不发布、不改更新索引。

## 2026-10-11 DSH-153 / DSH-152 补缺：360dp 搜索提示与回收站计数（源码候选 Android/iOS 0.8.82）

- Android 360dp 搜索栏提示缩短为“搜索标题/目录/地点”，并设置尾部省略，避免被视图、筛选、排序按钮硬截断。
- 补全 DSH-152：手机回收站顶部计数改为和当前列表同一总数，包含手机本地删除项与手机侧在线作品生命周期记录；“已标记垃圾”仅统计当前显示项。
- Android `versionCode=193` / `versionName=0.8.82`；iOS 源码版本对齐为 `CURRENT_PROJECT_VERSION=193` / `MARKETING_VERSION=0.8.82`，未改 iOS 业务代码。
- Vivo V2327A / Android 14 / 360dp：搜索提示完整显示；本地搜索 `60` 命中 1 项；在线“已删除”显示 15 套，“已标记垃圾”显示 0 套与空态；分类、视图、筛选、排序、文件浏览往返、设置滚动通过只读点击巡检。
- 自动验证：`testDebugUnitTest` 100/100 通过；`lintRelease` 0 错误、93 警告；`assembleRelease` 成功。Release APK SHA-256 `25796584803516CEC509855BB02CEA589DAC4669FB92884301C90191286F1B00`，与设备现有包签名一致，已保留数据覆盖安装并回读版本 0.8.82/193；Logcat 未见 AndroidRuntime FATAL。
- iPhone 仍安装 0.8.77/188（iOS 26.6）。首页截图仅供视觉检查：有一条作品 5 张缩略图在等待后仍显示占位，成因未证实；当前没有 0.8.82 IPA 和 iOS 触控注入能力，因此不声称 iPhone 回归通过。
- 本机相册服务 `/api/online/status` 只读返回 HTTP 200；App 自动更新检查曾提示网络失败，来源为 `UpdateChecker`，未触发更新下载。没有推送源码、运行 Actions、创建 Release 或更新发布索引。

## 2026-10-11 DSH-152：Android 本地作品与回收站状态栏跟随当前页面（源码候选 Android/iOS 0.8.81）

- 修复从电脑在线回收站、本地文件浏览切回手机本地作品/回收站时，固定状态栏继续显示上一页计数或在线回收站状态的问题。
- 进入本地作品和回收站先显示当前页面读取提示；列表渲染后分别显示手机本地作品数，或当前回收站标签及数量。
- Android `versionCode=192` / `versionName=0.8.81`；iOS `CURRENT_PROJECT_VERSION=192` / `MARKETING_VERSION=0.8.81`，iOS 业务代码未改。
- Android Redmi Android 15/API 35 已覆盖安装候选包；作品列表、文件浏览往返、回收站两个 Tab、设置页、传输方式和系统文件/文件夹选择器完成只读点击巡检。选择器均返回，没有挑选文件或传送内容。
- 自动验证：Android `testDebugUnitTest` 100 项通过；`lintRelease` 0 错误、93 条警告；`assembleRelease` 成功。APK 包名 `com.zwm.gallery`、版本 `0.8.81/192`、Release 签名核验通过，SHA-256 `B79C8108BD1CC4D912B27664BE130F00E91BE2CD95AF503CD904315F6FAD505F`；已保留数据覆盖安装并在 Redmi 实机回归。iPhone 新 IPA/触屏操作仍待 macOS 构建与可用触控链。
- 未推送源码、未运行 GitHub Actions、未创建 Release 或更新发布索引。

## 2026-10-11 DSH-151：Android 全屏对比视图底栏安全区修复（源码候选 Android/iOS 0.8.80）

- Redmi 实机 Android 15/API 35 上确认 0.8.79 全屏弹窗把页码、翻页按钮和提示画到系统导航栏后方。
- 0.8.80 通过系统栏/屏幕缺口 Insets 为根布局增加左右与底部安全边距；状态栏在全屏主题下隐藏，因此不再额外保留顶部 inset 空白。
- Android 版本 0.8.80 / versionCode 191；iOS 源码版本 0.8.80 / build 191，本轮未改 iOS 业务代码。
- 自动验证：`testDebugUnitTest` 100 项通过，0 失败/错误；`lintRelease` 0 错误（91 条警告）；`assembleRelease` 成功。APK 包名/版本/签名已核对，SHA-256：`CA6D42F67A76C472FA93407BAD138D8980D5B46F6F1423DE82FD42EB33E72244`。
- Android 实机：同签名覆盖安装 0.8.80 成功，版本 191；页码与箭头底部 y=2197、提示底部 y=2250，系统导航栏从 y=2276 起。上下/并排切换、P1→P2 按钮、快速前后翻页、左右手势返回 P1、P6 边界与关闭回首页通过；作品列表保持 395 套，未执行分享/重置/删除。
- iPhone 实机已启动当前 0.8.77/188 并截图；源代码 bundle 后缀由 Sideloadly 生成。iOS 26.6 当前工具可启动/截图、不能注入触屏；0.8.80 IPA 尚未由 macOS CI 构建，因此 iPhone 全屏操作和新版本安装仍待完成。
- 影响文档：README.md、docs/BUG_LEDGER.md、docs/MAINTAINER_HANDOFF.md、docs/TEST_PLAYBOOK.md、docs/COMPATIBILITY_AND_TEST_MATRIX.md、docs/MULTI_PLATFORM_SPEC_AND_GOALS.md；协议和 `docs/ALBUM_WORKFLOW_DESIGN.md` 无本次变更点。当前没有推送或正式发布。

## 2026-10-11 DSH-150：Android 在线相册对比视图全屏与进度显示修复（源码候选 Android/iOS 0.8.79）

- Android 对比视图改用全屏黑底窗口，标题固定为「对比视图」，切换与关闭控件固定尺寸；相似度为零时不再重复显示标题。
- 原图与素材加载状态显示百分比；完成状态保留 1.5 秒、失败状态短暂可见，并用页码代次隔离旧页面的异步回调。
- iOS 0.8.78 已有的素材映射、进度、3:4 缩略图、同步状态和「重置状态」继续保留，本轮未改 iOS 业务代码。
- Android versionCode=190 / versionName=0.8.79；iOS CURRENT_PROJECT_VERSION=190 / MARKETING_VERSION=0.8.79。
- 影响文档：README.md、docs/BUG_LEDGER.md、docs/MAINTAINER_HANDOFF.md、docs/MULTI_PLATFORM_SPEC_AND_GOALS.md、docs/TEST_PLAYBOOK.md、docs/COMPATIBILITY_AND_TEST_MATRIX.md；协议未变化。docs/ALBUM_WORKFLOW_DESIGN.md 正在另一路重写，本次不改。
- 验证状态：Android 单测 100 项通过；Debug/Release Lint 与 APK 构建均通过。Release APK 清单确认包名、版本 0.8.79/190，签名校验通过且 debuggable=false。候选版 CI、iOS 构建和真机回归尚未执行；当前没有可用 Android ADB 设备。

## 2026-10-10 DSH-149：在线相册小图加载提速（源码候选 Android/iOS 0.8.76）

- Android 列表缩略图调度从每 260ms 放行 6 张改为每 100ms 放行 12 张，降低整页补图等待时间，同时保留分批放行和 8 线程网络池。
- iOS 在线缩略图读取磁盘缓存与 UIImage 解码改在后台队列进行，避免卡片渲染期间阻塞主线程。
- **影响文档**：`docs/BUG_LEDGER.md`、`docs/MAINTAINER_HANDOFF.md`、`README.md`；协议未变化。`docs/ALBUM_WORKFLOW_DESIGN.md` 正在另一路重写，本次不改。
- Android `versionCode=187` / `versionName=0.8.76`；iOS `CURRENT_PROJECT_VERSION=187` / `MARKETING_VERSION=0.8.76`。
- **验证状态**：`git diff --check` 通过；只读服务状态证实 Pillow 可用且当前没有原图降级。未运行自动测试、CI 构建或真机回归；未生成/发布/安装 APK 或 IPA。

## 2026-10-10 DSH-148：在线相册断连后自动重发现与退避（源码候选 Android/iOS 0.8.75）

- 前台电脑地址探测失败时触发受限自动重发现，改善电脑恢复上线或地址变化后的恢复机会。
- 发现失败后从扫描完成时开始退避，间隔 15/30/60/120 秒封顶；作品列表同步成功后恢复初始间隔。
- 电脑端 Supervisor 在分类业务抽检失败后保持不健康状态，避免 ping 成功掩盖故障并清零连续失败计数。
- Android `versionCode=186` / `versionName=0.8.75`；iOS `CURRENT_PROJECT_VERSION=186` / `MARKETING_VERSION=0.8.75`。
- **影响文档**：`docs/BUG_LEDGER.md`、`docs/MAINTAINER_HANDOFF.md`、`README.md`；协议未变化。`docs/ALBUM_WORKFLOW_DESIGN.md` 正在另一路重写，本次不改。
- **验证状态**：源码静态差异检查通过；未运行自动测试、CI 构建或真机回归，未生成/发布/安装 APK 或 IPA。

# DSH-102 — iPhone 在线相册串图（image_name_index 同名冲突）

**修复日期**: 2026-09-24
**影响端**: 服务端 `online_gallery_service.py` + iOS `OnlineGalleryClient.swift` / `ContentView.swift`
**症状**: iPhone 端点击「在线相册 → 杭州分类 → 江浙沪小众秘境 Top9🍁」详情页，路径/标题/文案都对，但首图缩略图显示阳澄湖（其余图位也错位）。Android 端正常。

## 根因

服务端 `image_name_index()`（scripts/online_gallery_service.py 旧实现）按文件名裸名建索引，同名文件只保留首个命中。线上库内 393 套作品大量共用 `P1_封面.png` / `P1.png` 这类标识图，iOS 走 `?path=<裸文件名>` 旧契约拿到的是索引里**第一个被扫到的**作品对应的图，与用户点击的作品毫无关系。

DSH-101 阶段尝试改用 `resolve_image_path()` 兜底解决 404，但同名首命中问题被一起带过去，演变为 DSH-102 的「全库串图」。

## 修复

### 服务端（scripts/online_gallery_service.py）
- `/image` 路由：当 `?id` + `?file` 同时存在时，**优先**用 `work_id` 查 work 真实路径，再用 `basename(file)` 在该作品目录拼装候选路径。
- `resolve_image_path()` 仍作为兜底（兼容 DSH-101 时代旧调用）。
- `image_name_index(rebuild=True)` 仅在 `id+file` 拼不出图时触发，不会污染首命中。

### iOS 端
- `OnlineGalleryClient.loadImage(path:workId:isThumbnail:maxPixel:completion:)` 新增 `workId: String? = nil` 参数。
- 客户端 URL 拼接逻辑改为：有 `workId` ⇒ `?id=<workId>&file=<basename>&thumb=...`；无 `workId` ⇒ 保留 `?path=` 旧契约兜底。
- `ContentView.swift` 6 处调用点（`loadOnline` / `renderOnlinePreviews` / `downloadAllImages` / 三处 `loadImage` 预览/原图）全部传入 `entry.id`。

## 验证（闸门先改后判）

| 闸门 | 文件 | 改前 | 改后 |
|---|---|---|---|
| B5（iOS URL 新契约 id+file） | tests/test_ios_online_gallery_client.py | FAIL | PASS |
| B6（iOS loadImage 签名带 workId） | tests/test_ios_online_gallery_client.py | FAIL | PASS |
| B7（iOS 三个 caller 都传 workId） | tests/test_ios_online_gallery_client.py | FAIL | PASS |
| C25（服务端 id+basename 拼路径） | tests/parity_ios_android.py | FAIL | PASS |

服务端正向 curl `?id=<秘境 Top9 work_id>&file=P1_封面.png`：
- 改前：`sha256=a8077f8a52a5d46b size=2566262`（错图 = 浙江省全攻略首命中）
- 改后：`sha256=cefc78b909831e86 size=3278852`（✅ 秘境 Top9 封面真图）

iOS 升级 0.8.38/110 → **0.8.39/111**。

# 变更记录

## Windows V4.3.30 - 2026-09-27 - 把「在线相册服务」从散落的 .cmd/.ps1 收进客户端设置（DSH-119）

> **一句话**：手机端「电脑在线相册」读的是一个 Python 服务（默认 45835 端口）。
> 在此之前，客户端源码里**连 45835 这个数字都没出现过** —— 服务没起来时手机只会一直转圈，
> 用户既不知道有这个服务存在，也不知道该去点哪个黑框。

### 现象

手机端在线相册连不上电脑时，界面就停在「正在连接电脑在线相册…」。想确认服务状态只能靠手动跑脚本：

| 想做的事 | 以前要去跑 |
|---|---|
| 看状态 | `scripts\online_gallery-status.cmd` 或 `check_online_gallery.ps1` |
| 启动 | `scripts\online_gallery.cmd` |
| 重启 | `restart_online_gallery.ps1 -Restart`（还得记得这个参数） |
| 开机自启 | `install-autostart.ps1` |

四个能力散在四个文件里，客户端自己一个都不知道。

### 根因

`windows-native/src/main.cpp` 里只出现过手机端端口 45833，**没有任何一行提到 45835**。
客户端把「内容分发」和「在线相册服务」当成了两个世界，后者被完全留在脚本层。

### 修复

新增 `windows-native/src/online_service.h` / `online_service.cpp`，在「设置」窗口新增
**「在线相册服务（手机看电脑相册靠它）」** 分组，一次性把上面四个脚本的能力收进来：

| 以前要去跑的 | 现在在客户端里点 |
|---|---|
| `online_gallery.cmd` | 「启动」 |
| `restart_online_gallery.ps1 -Restart` | 「重启」 |
| （以前只能去任务管理器杀进程） | 「停止」 |
| `online_gallery-status.cmd` / `check_online_gallery.ps1` | 状态三行，**每 5 秒自动刷新** |
| `install-autostart.ps1` | 「开机自动启动服务」勾选框 |
| （无） | 「浏览器打开」「刷新」，以及解释器 / 脚本路径的「更改…」 |

状态三行分别是：

1. **状态** —— 运行中 / 未运行 · 手机可见作品数 · 服务版本
2. **详情** —— 端口 · 代码是否陈旧 · 更新中转是否正常 · 文件实时监听 · 扫描跳过的异常目录数
3. **地址** —— `http://<电脑局域网 IP>:45835`，用**只读输入框**而不是纯文本，
   这样手机自动扫不到电脑时用户能选中复制走、手动填。

### 设计与取舍

| 点 | 为什么这么做 |
|---|---|
| 探测走**后台线程** + `PostMessage` 回 UI 线程 | 探测是一次本机 HTTP 请求；放 UI 线程上跑，服务假死时设置窗口会整块卡住 |
| 探测结果带**自增序号**，过期结果丢弃 | 慢的那一次回来得晚，会把新状态覆盖成旧的 |
| 序号只比较**低 32 位** | `WPARAM` 在 32 位构建上是 `unsigned int`，拿 64 位原值去比被截断的 `WPARAM` 会**永远不等** ⇒ 状态再也不刷新 |
| 探测**节流 1 秒** | `RefreshSettingsWindow()` 有十几个调用入口（选目录、改阈值、开窗口…），不节流每次都会真的发一次请求 |
| WinHTTP 用 `WINHTTP_ACCESS_TYPE_NO_PROXY` | 这台机器上有 Clash 系统代理，走代理探 127.0.0.1 会被绕到外网去 |
| 停止前**先验身份**再结束进程 | 只按端口找 PID 就 `TerminateProcess` 很危险：端口是用户能手改的，万一撞上别的程序就把人家的进程杀了 |
| 开机自启写的是 `pythonw + 脚本` | 要开机跑起来的是**服务**，不是客户端本体 |
| 工作目录设成脚本所在目录 | 脚本里有一堆相对路径依赖，从别处启动会找不到素材库 |
| 脚本位置**逐级向上**找 6 层 | 开发期 exe 在 `build\Release`、发布期在 `out`，写死层数必然有一种布局找不到 |

### 闸门（CI 上跑纯逻辑部分）

新增 `tests/online_service_tests.cpp`，覆盖 8 个纯逻辑函数：命令行拼装、脚本位置候选、
启动前检查、状态解析、三行文案。系统操作（启动 / 停止 / 探测 / 注册表）留在真机，不进 CI。

⚠️ **用自定义 `CHECK` 而不是 `assert`**：CI 编的是 Release（`NDEBUG`），`assert` 会被整段编译掉。
仓库里已有的两个 C++ 测试就是这么写的 —— **实际上在 Release 下是空跑的假闸门**。
新测试不吃这一套：失败会打印行号并返回非零退出码。

两个「取值定位」的陷阱用例（能被变异打掉才说明判据有效）：

- `scanThrottle` 在前且带一个假的 `count`，`scanErrors` 在后带真的 `count`：
  取值器不先定位到 `scanErrors`，就会把 `scanThrottle` 的 count 当成扫描错误数。
- `thumbnail.active = false` 在前，`watchdog.active = true` 在后：
  不先定位到 `watchdog`，就会把缩略图状态当成文件监听状态。

### 编译前自检

本机没有 MSVC，**CI 是唯一编译闸门**，所以先在源码层面把能查的都查掉：
新用到的 `online_service::X` 是否都声明过、头文件声明的函数 cpp 是否都实现了、
花括号/圆括号是否平衡、6 个窗口句柄的「声明 / 创建 / 清理」是否三处配对、
8 个 IDC 编号是否唯一且都被真正用上。

⚠️ 做这个检查时自己也踩了两个坑，记在这里免得下次再踩：
- 删注释的正则会把 `L"http://192.168.1.23"` 里的 `//` 当成注释起点，从那儿一路删到行尾，
  把字符串截成半截，括号统计就全乱了 ⇒ 括号统计必须喂**原始文本**。
- 用裸 `find("Probe")` 找声明位置会先命中 `struct ProbeResult`，
  用裸 `find("Restart")` 会先命中注释里的 `-Restart（重启）` ⇒ 必须按 `名字\s*\(` 定位。

### 版本号

Windows 客户端 V4.3.29 → **V4.3.30**。

## 服务端 fix - 2026-09-24 - DSH-101：use-work 移走作品后 `/api/online/image` 仍能取原图（修服务端 `os.path.join` 重复拼接 → 404）

> **用户现场反馈**：K60 装 0.8.55/166 后点平台按钮（"数字爆款"）→ 服务端返回 `HTTP 404 下载 已发送0次（抖音小红书可发）/20260920_CodexAPI-马岭古道徒步攻略/产出素材/P2.png 失败`。
> K60 logcat 抓到完整堆栈：
> ```
> W OnlineGalleryClient: downloadWorkImages HTTP 404 | 20260920_CodexAPI-马岭古道徒步攻略/已发送0次（抖音小红书可发）/20260920_CodexAPI-马岭古道徒步攻略/产出素材/P2.png
> W OnlineGalleryClient: downloadWorkImages failed: Exception: HTTP 404 下载 ...
> ```
>
> **根因**：`handleOnlineWorkUse` 先调 `/api/online/use-work` → 服务端 `recordUse` 把作品从「已发送0次」移到「_已发送1次」→ 紧接着 `downloadWorkImages` 用同一个 `id + file_name` 调 `/api/online/image` → 老逻辑：
> ```python
> img_path = os.path.join(target_work["path"], file_name)  # ← 移走后 path 已是新分类
> ```
> `target_work["path"]` 被 use-work 更新成 `_已发送1次（微信公众号可发）/20260920_CodexAPI-马岭古道徒步攻略`，再拼 `file_name`（含「已发送0次.../产出素材/P1.png」完整前缀）→ 结果是 `_已发送1次/.../已发送0次/.../产出素材/P1.png`（两个分类前缀撞车），**根本不存在**。
>
> 老 fallback `resolve_image_path(file_name)` **理论上能解**，但代码路径是 `if not os.path.isfile(img_path)` 才进 fallback，而**前面的 `os.path.join` 已经拼错路径**——fallback 能解析原 file_name 拿到正确绝对路径，但旧代码在 `get_work` 失败分支直接 `send_error(404, "Work not found")`，**根本没机会走到 fallback**。

- **① 服务端 `image` endpoint 改走统一解析器**（`scripts/online_gallery_service.py:1607-1640`）：
  - 删除 `get_work(work_id)` + `os.path.join(target_work["path"], file_name)` + `get_work 失败 404` 三段复杂分支
  - 改成 `img_path = self.scanner.resolve_image_path(file_name) or ""`（line 1614-1620）—— `resolve_image_path` 内部 `os.path.join(self.root, raw)` 能正确处理三种形态（绝对路径 / 成品库根相对路径 / 裸文件名），避开 path/file 重复拼接陷阱
  - 索引兜底：`image_name_index(rebuild=True)` 后再试一次（line 1621-1623）
- **② 配套闸门 DSH-101**（`scripts/test_online_gallery_service.py` `TestSubdirImages`）：
  - 新增 `test_dsh101_get_work_miss_falls_back_to_image_name_index`：模拟 use-work 移走作品（`shutil.move` 到 `_已发送1次`）→ 用 file_name（成品库根相对路径）调 `resolve_image_path` → 必须命中移走后的真身
  - **改前 FAIL 验证**：HEAD 旧版跑 `resolve_image_path(moved_file)` 应该 fail（因为旧代码不走 resolve_image_path 走 os.path.join 拼错路径）
  - **改后 PASS 验证**：工作区跑 **5/5 PASS**（含原有 4 个 subdir 测试 + DSH-101）
- **③ 客户端无需改动**：Android `OnlineGalleryClient.downloadWorkImages` 已通过 DSH-099 双写捕获 `HTTP 404`（实测 9 条 OnlineGalleryClient TAG + DiagnosticLog 命中）；DSH-101 服务端修后客户端拿到的就是 200 OK。iOS `OnlineGalleryClient.loadImage` 等价 iOS NSLog 也已通过 DSH-099 落地。**DSH-099 双写 + DSH-101 服务端修复 = 完整闭环**
- **④ 装机验证**：
  - K60 已装 0.8.55/166（DSH-100），DSH-101 服务端 fix 已 `start_online_gallery_service.ps1 -Restart` 重启生效
  - 用户重插 K60 后点同一作品（已从「已发送0次」移到「_已发送1次」）的剩余平台按钮 → 期望下载成功
  - iPhone 已装 0.8.38/110（DSH-099），同样服务端 fix 覆盖
- **⑤ 与 DSH-100 协同**：DSH-100 修客户端写盘 ENOENT（mkdirs），DSH-101 修服务端取图 404（path 重复拼接）。**两个一起才能让 use-work → download 一条龙跑通**

## Android 0.8.55 / 166 - 2026-09-24 - DSH-100：downloadWorkImages 缺 mkdirs 导致"下载图片失败"（FileNotFoundException ENOENT，根因定位）

> **用户现场反馈**：「哦点击了''」（在 K60 上点平台按钮下载原图，触发 0.8.54 装的 DSH-099 修复路径）→ 我从 K60 logcat 抓到完整堆栈：
> ```
> W OnlineGalleryClient: downloadWorkImages failed: FileNotFoundException: 
> /data/user/0/com.zwm.gallery/files/work-library/online/<workId>/已发送0次（抖音小红书可发）/20260917_CodexAPI-AUTUMN-C-评3-赞2-中秋手工团建/产出素材/P1.png: 
> open failed: ENOENT (No such file or directory)
>   at com.zwm.gallery.OnlineGalleryClient.lambda$downloadWorkImages$47(OnlineGalleryClient.java:1322)
> ```
>
> **根因**：服务端 `_collect_images` 两级策略（`scripts/online_gallery_service.py:1058-1090`）—— 当图在 `产出素材/` 子目录时返回**成品库根相对路径**（如 `已发送0次（抖音小红书可发）/20260917_.../产出素材/P1.png`）。iOS 走 `?path=` 走 `resolve_image_path()` 原生解析；Android 走 `?id=..&file=` 然后 `new File(targetDir, fileName)`，**中间的子目录从未 mkdirs**，FileOutputStream 打开嵌套路径直接 ENOENT。**典型 iOS/Android 不对称 BUG**——iOS 早考虑到了（line 932 注释 + 兜底逻辑），Android 端**从来没有这个细节**。
>
> **DSH-099 价值体现**：诊断 8m 之内定位到精确行号（line 1322）+ fileName + 完整堆栈 + Caused by。换以前 0.8.52 静默失败版，用户只会看到"下载图片失败: 网络超时" toast，不知道是哪张图、哪个 workId、哪个 HTTP code、哪行抛错。

- **① `OnlineGalleryClient.downloadWorkImages` 嵌套子目录 mkdirs**（`OnlineGalleryClient.java:1303-1307`）：
  - 改动位置：`java.io.File localFile = new java.io.File(targetDir, fileName);` 之后立即加：
    ```java
    java.io.File parent = localFile.getParentFile();
    if (parent != null && !parent.exists()) parent.mkdirs();
    ```
  - **必须先 mkdirs 才能 FileOutputStream**：fileName 可能是单层文件名（"P1.png"）也可能嵌套（"产出素材/P1.png" 或更深的成品库根相对路径），parent.mkdirs 递归创建所有中间目录；已有的 `targetDir.mkdirs`（line 1284）保留，保证 targetDir 存在
  - DSH-098 / DSH-099 修的都是「下载层」（流式写盘 + 双写），**DSH-100 修的是「路径解析层」**——这一层 iOS / Android 历来不对称，是 DSH-098 / DSH-099 的盲区
- **② 配套闸门 A8**（`tests/test_android_online_gallery_client.py`）：
  - **A8** `downloadWorkImages` 嵌套子目录 mkdirs：`localFile.getParentFile()` + `parent.mkdirs` + `targetDir.mkdirs` 三处必须存在
  - **改前 FAIL 验证**：HEAD 旧版（DSH-100 没改）跑出 **A8 FAIL**（`parent.mkdirs=False`），整体 **7/8 FAIL**
  - **改后 PASS 验证**：工作区跑出 **A8 PASS**，整体 **8/8 PASS**
- **③ 版本号**：Android `0.8.54/165` → **`0.8.55/166`**（改客户端代码必须升版本号）
- **④ iOS 端**：不动（iOS 走 `?path=` 走 `resolve_image_path` 原生解析，不存在这个问题）
- **⑤ Windows 端**：不动（架构隔离）
- **⑥ 装机验证**：push 后 CI 通过 → 下 0.8.55 APK → `adb install -r` 装 K60 → 用户点同一作品平台按钮 → 应该下载成功；DiagnosticLog 应该没 `download_work_failed` 事件（除非服务端返回错误）

## Android 0.8.54 / 165 - 2026-09-24 - DSH-099：downloadWorkImages（原图下载）错误路径 Log.w + DiagnosticLog 双写（补 DSH-098 漏的双写）

> **用户口径**：2026-09-24 现场反馈 K60 触发"下载图片失败..data/user..." → 定位 `MainActivity.java:4444` toast → `OnlineGalleryClient.downloadWorkImages` catch 块只 `callback.onError`，**完全没有 Log.w + DiagnosticLog 双写**，违背"debug 回传"硬约束。
> **同步 iOS 端**：用户硬约束"苹果和电脑版你会同步做的对吧"——iOS 端 `OnlineGalleryClient.loadImage` / `fetchCategories` / `fetchWorks` 三个 catch 块也是静默失败（同样违背铁律），**iOS 等价 DSH-099 同步修**。Windows 端 `windows-native/` 零调用 `/api/online/image`（MEMORY 印证"电脑端不参加在线相册 = 架构级断点"），无需改。
>
> **我的反思**：DSH-098 修了 `downloadThumb`（缩略图 BAOS 累积 OOM）+ `loadFullImage` + `loadThumbnail` catch，**但漏了 `downloadWorkImages`（原图下载）catch**——属于"修了一半"。`downloadWorkImages` 自身已是流式写盘（line 1314-1317 `byte[8192]` + `out.write` 边读边写，DSH-098 没动这条），但失败时只有一行 `mainHandler.post(() -> callback.onError(e))`，静默失败，**根因拿不到**。这是 DSH-098 的回马枪，DSH-099 补上。**iOS 端本来就没双写**——三个 catch 块全静默，加上 `loadImage` 磁盘缓存 `try? data.write` 吞错，**四类静默失败一次扫干净**。

- **① Android `OnlineGalleryClient.downloadWorkImages` 错误路径双写**（`OnlineGalleryClient.java:1279-1360`）：
  - 加 `final String[] currentFileName = { null };` 在 try 之前；for 循环里 `currentFileName[0] = fileName;` 记录当前文件名（catch 块可定位到具体 fileName）
  - HTTP code != 200 分支：加 `Log.w(TAG, "downloadWorkImages HTTP ... | " + workId + "/" + fileName);` + `DiagnosticLog.write(context, "download_work_http_error", workId + "/" + fileName + " | HTTP " + httpCode);` 双写
  - catch 总出口：加 `Log.w(TAG, "downloadWorkImages failed: ...", e)`（含堆栈）+ `DiagnosticLog.write(context, "download_work_failed", workId + "/" + fname + " | " + e.getClass().getSimpleName() + ": " + e.getMessage());` 双写
  - 函数体共 **2 处 Log.w(TAG) + 2 处 DiagnosticLog.write**（HTTP 错误分支 + 总 catch 出口）
- **② iOS `OnlineGalleryClient` 三处 catch + 一处静默磁盘写 全部 NSLog**（`OnlineGalleryClient.swift`）：
  - **`loadImage` 失败分支**（line 434-444）：原 `guard let self = self, let data = data, let image = UIImage(data: data) else { completion(nil) }` 加 `NSLog("[OnlineGalleryClient] loadImage failed: path=%@ isThumbnail=%d", path, isThumbnail ? 1 : 0)`
  - **`loadImage` 磁盘缓存写**：原 `try? data.write(to: diskURL)` 改成 `do { try data.write(to: diskURL) } catch { NSLog("[OnlineGalleryClient] loadImage disk write failed: path=%@ error=%@", path, error.localizedDescription) }`（`try?` 吞错铁律违反）
  - **`fetchCategories` catch**（line 351）：加 `NSLog("[OnlineGalleryClient] fetchCategories failed: %@", error.localizedDescription)`
  - **`fetchWorks` catch**（line 401）：加 `NSLog("[OnlineGalleryClient] fetchWorks failed category=%@ query=%@ error=%@", category ?? "<nil>", query ?? "<nil>", error.localizedDescription)`
  - **`ensureDeviceRegistered` catch**（line 231）：**保持静默**——注释明说"白名单是辅助能力，断网/PC 未启动/超时都忽略，不影响主流程"
- **③ Android 配套闸门 A7**（`tests/test_android_online_gallery_client.py`）：
  - **A7** `downloadWorkImages` 错误路径双写：`Log.w(TAG) ≥ 2` + `DiagnosticLog.write ≥ 2` + `currentFileName` 变量存在 + 0 处裸字符串
  - 修 `extract_func_body` signature 错配：原 `public void downloadWorkImages(` 抓到 3 参 wrapper 函数（496 字符无 Log.w），改用完整签名 `public void downloadWorkImages(String workId, List<String> fileNames, DownloadProgressCallback callback)` 精确抓真身（4175 字符含双写）
  - **改前 FAIL 验证**：HEAD 旧版（DSH-099 没改）跑出 **A7 FAIL**（Log.w=0, DiagnosticLog=0, currentFileName=False），整体 **6/7 FAIL**
  - **改后 PASS 验证**：工作区跑出 **A7 PASS**，整体 **7/7 PASS**
- **④ iOS 配套闸门 B1~B4**（`tests/test_ios_online_gallery_client.py`，新增）：
  - **B1** `loadImage` 失败分支 NSLog（含 path / isThumbnail）
  - **B2** `loadImage` 磁盘写失败 NSLog（替换原 `try?` 吞错）
  - **B3** `fetchCategories` catch NSLog
  - **B4** `fetchWorks` catch NSLog（含 category / query / error 三参）
  - **改前 FAIL 验证**：HEAD 旧版跑出 **4/4 FAIL**（B1 NSLog标记=False / 真实NSLog=0，B2 含 try?，B3 NSLog数=0，B4 NSLog数=0）
  - **改后 PASS 验证**：工作区跑出 **4/4 PASS**（exit=0）
- **⑤ 版本号**：Android `0.8.53/164` → **`0.8.54/165`**；iOS `0.8.37/109` → **`0.8.38/110`**（改客户端代码必须升版本号）
- **⑥ Windows 端**：不动（架构隔离：`tools/device-share-hub/windows-native/` 零调用 `/api/online/image`，MEMORY 印证"电脑端不参加在线相册 = 架构级断点"）
- **⑦ 装机验证**：
  - Android：push 后 CI 通过 → 下 0.8.54 APK → `adb install -r` 装 K60 → 用户触发下载图片 → 失败时 DiagnosticLog 落盘 `/Android/data/com.zwm.gallery/files/diagnostic.log` → 拉到 `event=download_work_failed` / `event=download_work_http_error` 行
  - iOS：push 后 CI 通过 → iPhone 0.8.38 IPA → 用户触发分享 → 失败时 Console.app / XCode device log 可看 `[OnlineGalleryClient] loadImage failed ...` / `fetchCategories failed` / `fetchWorks failed` / `loadImage disk write failed` 四类错误日志
- **⑧ 与 DSH-098 协同**：0.8.53 (DSH-098) + 0.8.54 (DSH-099 Android) + 0.8.38 (DSH-099 iOS) 顺序装上后，**所有已知错误路径都有 Log.w / NSLog + DiagnosticLog.write / Console 双写**

## Android 0.8.53 / 164 - 2026-09-24 - DSH-098：缩略图流式写盘 + DiagnosticLog 持久化（修 K60 "获取在线相册失败"）

> **用户反馈**：2026-09-24 用户在 K60 上触发"获取在线相册失败"BUG，怀疑是内存写入问题。同时给两条硬约束——
> ① 「以后所有开发 你要注意我有很多类型设备……开发，兼容，各种 BUG」（多设备/多账号兼容）
> ② 「还有所有的开发都要有 deBUG 回传的对吧」（每个错误路径必须 Log.w + DiagnosticLog 双写）
>
> **我的反思**：`OnlineGalleryClient.downloadThumb` 用 `ByteArrayOutputStream` 把整张图累积到 byte[] 再 `BitmapFactory.decodeByteArray`——THUMB_MAX_BYTES = 512KB × N 并发（N 张缩略图同时请求），内存峰值 ≈ N×512KB，外加 BitmapFactory 解码还要再开一份内存，触发 OOM / GC 抖动，"获取在线相册失败"是其中一个症状。同时该文件全文件 `Log.w("OnlineGalleryClient", ...)` 裸字符串 + 完全没用 `DiagnosticLog.write`，违背"持久化 debug 回传"硬约束。

- **① `OnlineGalleryClient.downloadThumb` 流式写盘**（`OnlineGalleryClient.java:829-905`）：
  - **删**：`ByteArrayOutputStream` 累积 byte[] → `BitmapFactory.decodeByteArray`（图片留在内存）
  - **改**：`InputStream` → 8KB 缓冲 → `FileOutputStream(tempFile)` 边读边写（图片直接落盘）
  - **加**：累计 `totalBytes > THUMB_MAX_BYTES` 立即拒绝（服务端 `X-Thumb=fallback` 降级发原图时不会被内存打爆）
  - **加**：`tempFile.renameTo(diskFile)` 原子落盘（rename 失败抛异常回滚）
  - `loadThumbnail` caller 改用 `decodeThumbFile(diskFile)` 读盘解码（避免持有大 byte[]）
- **② 全文件错误路径 Log.w(TAG) + DiagnosticLog.write 双写**（用户铁律"所有开发都要 debug 回传"）：
  - 加类级常量 `private static final String TAG = "OnlineGalleryClient";`（logcat 过滤）
  - `downloadThumb` 5 个错误分支（http_error / fallback / oversize / rename_failed / empty）+ 1 个 catch 总出口 = **6 处 Log.w(TAG) + 6 处 DiagnosticLog.write**（含堆栈）
  - `loadFullImage` catch 块 **1 处 Log.w(TAG) + 1 处 DiagnosticLog.write**（含堆栈）
  - `loadThumbnail` catch 块 retry / final_failed **2 处 Log.w(TAG) + 2 处 DiagnosticLog.write**
  - 全文件共 **9 处 Log.w(TAG)**、**10 处 DiagnosticLog.write**，**0 处裸字符串**
- **③ 配套独立 Android 闸门**：`tests/test_android_online_gallery_client.py`（新增）：
  - **A1** `downloadThumb` 流式写盘（去 BAOS + FileOutputStream(tempFile) + byte[8192] + renameTo）
  - **A2** THUMB_MAX_BYTES 大小阈值（> 512KB 拒绝）
  - **A3** `downloadThumb` 错误路径 Log.w(TAG) ≥ 6 + DiagnosticLog ≥ 6 + 裸字符串 = 0
  - **A4** `loadFullImage` Log.w(TAG) ≥ 1 + DiagnosticLog ≥ 1 + 裸字符串 = 0
  - **A5** 类级 TAG 常量声明
  - **A6** 全文件 Log.w(TAG) ≥ 8 + DiagnosticLog ≥ 8 双写覆盖率
  - **改前 FAIL 验证**：HEAD 旧版（DSH-098 未改）跑出 **6/6 FAIL**（downloadThumb 函数不存在，0 字符 → extract_func_body 提取失败；A4 裸字符串残留 True；A6 全 0）
  - **改后 PASS 验证**：工作区跑出 **6/6 PASS**（exit=0）
- **④ 版本号**：Android `0.8.52/163` → **`0.8.53/164`**（改客户端代码必须升版本号；iOS 端不动，DSH-098 纯 Android 修复）
- **⑤ iOS 端**：不动（DSH-098 修的是 Android `OnlineGalleryClient.java`，iOS `OnlineGallery.swift` 无此 BUG）
- **⑥ 装机验证**：待 push 后 CI 通过 → `adb install -r album-Android-v0.8.53.apk` → 用户触发在线相册看是否还失败；如还失败 DiagnosticLog 已落盘可拉 `/Android/data/com.zwm.gallery/files/diagnostic.log` 分析

## Android 0.8.52 / 163 - 2026-09-24 - DSH-097 同步：Android `modeButton` 双模式可见 + 行为分流

> **用户口径**（与 iOS 一致）：「至于那个文件夹按钮，我说的在线模式也可以留……要是本地文件分发也需要那就一起」+「确定统一2的，那就安卓苹果一起升级一起改」。
> **我的反思**：Android `MainActivity.java` 的 `modeButton`（图标 `ic_file_folder`，line 417）原本在 `isOnlineMode` 时直接 `setVisibility(View.GONE)`，与 iOS `folderItem.isHidden = isOnlineMode` 是同一处破缺对称的入口砍掉。DSH-097 在 iOS 已把 `folderItem` 改成"双模式可见 + openFiles 模式分发"，Android 端必须同步。

- **① Android `modeButton` 双模式可见**（`MainActivity.java:417-425`）：
  - 删 `if (isOnlineMode) { modeButton.setVisibility(View.GONE); }`（与 iOS `folderItem.isHidden = false` 对齐）
  - 删完后 `titleRow.addView(modeButton, iconParams(false))` 始终执行
- **② Android `modeButton.setOnClickListener` 模式分发**（`MainActivity.java:418-428`）：
  - 在线模式：调 `showTrash()`（跳到 DSH-095 统一回收站入口 = `_已发送1次 + _垃圾作品`）
  - 本地模式 + fileMode：调 `showWorksMode()`（原有行为）
  - 本地模式 + !fileMode：调 `showFileMode()`（原有行为）
  - 与 iOS `openFiles` `if isOnlineMode { openTrash(); return }` 语义对齐
- **③ Android 尺寸/颜色已对齐**（`MainActivity.java:2510-2518` `iconButton` 工厂 + `:2520-2524` `iconParams`）：
  - 42dp × 42dp（与 iOS 38pt 视觉对齐，< 1dp 差）
  - cornerRadius 21（半圆）
  - 浅绿 `RGB(226,244,236)` + 深绿 `RGB(15,135,88)`
  - 顶部按钮顺序已对齐 iOS：folder → title → plane（传送）→ sourceModeButton（切换）→ leftModeButton（刷新）→ rightModeButton（回收站）→ settings（设置）
- **④ 版本号**：Android `0.8.51/162` → **`0.8.52/163`**（改客户端代码必须升版本号）
- **⑤ 闸门**：`tests/parity_ios_android.py` 由 27 项**不扩**（C22/C23/C24 是 iOS-only 源码判据，Android 改动已在既有判据范围内 — 验 `updateSourceModeButtonStyle` 双态颜色 + `showTrash` 入口已存在）
- **⑥ 本地校验**：`parity_ios_android.py`：**27/27 PASS**（保持）
- ⚠️ **待真机验证**（`adb` + 红米 0.8.51 已发版可滚动抓 dump）：
  - 顶部左文件夹按钮在两种模式都可见
  - 顶右 5 按钮（传送 / 切换 / 刷新 / 回收站 / 设置）顺序与 iOS 一致
  - 在线模式点文件夹 → 应跳到 `showTrash` 屏幕（_已发送1次 + _垃圾作品）
  - 本地模式点文件夹 → 仍 toggle fileMode（文件浏览 ↔ 作品分享）

## iOS 0.8.37 / 109 - 2026-09-24 - DSH-097：iOS 主界面 toolbar 38pt 半圆浅绿统一 + folderItem 双模式分发

> **用户原话**：「顶部最左侧好像还差个文件夹按钮」+「无论本地还是在线都要有这个 界面啊这些个按钮，分类具体看本地现在已有的」+「为何你画的顶部要做作品集和在线相册几个（选 A：都不要）」
> **我的反思**：之前 `toolbarButton` 34pt + `cornerRadius = 11` + `tintColor.withAlphaComponent(0.11)`（颜色不固定、深浅随系统 tint 变）跟 Android `ImageButton` 42dp 半圆浅绿 RGB(226,244,236) 视觉差异大；之前 `folderItem` 在线模式直接 `isHidden = isOnlineMode` 把入口砍了，违背「本地/在线 1:1 对称」需求。合并成 DSH-097。
> **设计稿**：左文件夹 + 右 5 按钮（传送 / 切换 / 刷新 / 回收站 / 设置） + 分类滚动条 + 预览卡片 + 11 按钮 + 重置/删除/复制路径；两种模式除 `modeButton` 颜色（本地浅绿 / 在线浅蓝）外完全对称。标题栏留空（与代码 `navigationItem.titleView = nil` / `headingText.setText("")` 一致）。

- **① iOS `toolbarButton` / `toolbarItem` 升级 38pt 半圆浅绿**（`ios/Album/ContentView.swift:169-184, 257-273`）：
  - 尺寸 34pt → **38pt**（与 Android ImageButton 42dp 视觉对齐，< 1pt 差）
  - 圆角 11 → **19**（半圆）
  - 背景 `tintColor.withAlphaComponent(0.11)` → **`RGB(226,244,236)`** 浅绿实色
  - 图标 `tintColor` → **`RGB(15,135,88)`** 深绿
- **② iOS `folderItem` 双模式可见**（`ContentView.swift:164-168`）：
  - `folderItem?.customView?.isHidden = isOnlineMode` → **`isHidden = false`**（两种模式都可见）
  - `accessibilityLabel` 按 `isOnlineMode` 分流（在线=回收站 / 本地=本地文件浏览）
- **③ iOS `openFiles` 模式分发**（`ContentView.swift:1212-1218`）：
  - 在线模式：调 `openTrash()`（复用 DSH-095 的统一回收站入口 = `_已发送1次 + _垃圾作品`）
  - 本地模式：保持原有 `LibraryFilesViewController` 入口
- **④ iOS 撤销 DSH-096 高对比**（`ContentView.swift:2140-2171`）：
  - `resetButton`：橙底橙字 `RGB(0.85,0.55,0.1)` + `RGB(1,0.96,0.88)` → **浅灰** `RGB(0.32,0.36,0.34)` + `RGB(0.93,0.94,0.93)`
  - `deleteButton`：红底红字 `RGB(0.8,0.25,0.25)` + `RGB(1,0.92,0.92)` → **浅灰** 同上
  - `copyPathButton`：原本就浅灰，现在三个按钮统一（与 Android 行动行三件套同款）
- **⑤ iOS `PlatformFlowView` 居中布局**（`ContentView.swift:1665-1730`）：
  - `measure(width:apply:)` 重写：每行累计 `xInLine` + 末行结算 `lineXOffset = max((width - (lineWidth - horizontalSpacing)) / 2, 0)`
  - 行末 + 末行统一 `apply`：每个 view 的 `frame.x = lineXOffset + item.xInLine`
  - 与 Android `FlowLayout.onLayout` 的 `rowXCenter` 同语义（行级居中）
- **⑥ 版本号**：iOS `0.8.36/108` → **`0.8.37/109`**（改客户端代码必须升版本号）
- **⑦ 闸门**：`tests/parity_ios_android.py` 由 24 项扩到 **27 项**（新增 C22 + C23 + C24）
  - **C22**：iOS `widthAnchor.constraint(equalToConstant: 38)` + `layer.cornerRadius = 19` + `red: 226/255, green: 244/255, blue: 236/255` 浅绿背景 + `red: 15/255, green: 135/255, blue: 88/255` 深绿图标，且浅绿字符串出现次数 ≥ 2（=`toolbarButton` + `toolbarItem` 都改）
  - **C23**：`lineXOffset` + `lineRow` + `xInLine` 三变量齐全 + `lineXOffset + item.xInLine` 应用 + 旧式左对齐 `view.frame = CGRect(x: x,` 已删
  - **C24**：`folderItem?.customView?.isHidden = false` + 旧 `isHidden = isOnlineMode` 已删 + `openFiles` 内 `if isOnlineMode {\n            openTrash()\n            return` 模式分发 + `LibraryFilesViewController(rootURL: root, currentURL: root)` 入口保留
- **⑧ 本地校验**：`parity_ios_android.py`：**27/27 PASS**（24 旧 + 3 新）
- ⚠️ **待真机验证**（iPhone `dvt screenshot` 无 tap 能力 + WDA 不可用，必须装机手动点）：
  - 顶部左文件夹按钮在两种模式都可见
  - 顶部右 5 按钮（传送 / 切换 / 刷新 / 回收站 / 设置）都是 38pt 半圆浅绿
  - 切换按钮：本地模式浅绿+手机图标 / 在线模式浅蓝+电脑图标
  - 11 个版本按钮（数字爆款 / 分天动线 / 三箭头体 / 杂志长条 / 时间轴体 / 红书种草 / 红书大纲 / 货架明细 / 包院私享 / 案例背书 / 抖音无营销）**居中**布局（不再左对齐）
  - 重置 / 删除 / 复制路径三个按钮统一浅灰（不再有橙红高对比）
  - folderItem 本地模式 → `LibraryFilesViewController`，在线模式 → `TrashView`

## iOS 0.8.36 / 108 - 2026-09-23 - DSH-095 v2（iOS HIG native 重做）：TrashView 走 navigationItem.titleView + rightBarButtonItems（DSH-095 v1 的 tableHeaderView 装 UIStackView 是 Android inline header 的硬搬，iOS HIG 不这么做）

> **用户原话**：「iOS 的回收站太不符合直觉了你就不能参照安卓开发吗」
> **我的反思**：v1 把 segmented + 按钮塞进 `tableHeaderView`（高度 56→108）是 iOS 反直觉的；
> iOS HIG 是 `navigationItem.titleView`（标题即控制）+ `rightBarButtonItems`（右上按钮）。
> v2 改成纯 iOS-native，不再有 tableHeaderView 108 高度的卡顿、滚动跳变。

- **① iOS TrashView**（`ios/Album/TrashView.swift`）：
  - `viewDidLoad`：删 `tableHeaderView = UIView() + UIStackView(segmented + btn)`，改用
    `navigationItem.titleView = segmented`（标题栏正中，标准 iOS 模式）
    + `navigationItem.rightBarButtonItems = [「💻 电脑回收站」, 「清空」]`（从右到左）
  - `viewDidLayoutSubviews`：删 108 高度的 frame 计算（不再有自定义 header）
  - `render()`：`navigationItem.rightBarButtonItems` 全遍历按 totalCount 控制可用性（之前只控单 button）
  - 删 `makeOnlineRecycleEntryButton()`（蓝底浅蓝边按钮，v1 inline header 专用；v2 用 UIBarButtonItem 取代）
  - 按钮文案简化：「💻 打开电脑端回收站（_已发送1次 + _垃圾作品）」→「💻 电脑回收站」（更紧凑不挤标题栏）
- **② Android 不动**：v2 仅 iOS HIG 重做，Android `buildOnlineRecycleEntry` 行为不变（trash2.png 已实测验过）
- **③ 版本号**：iOS `0.8.35/107` → **`0.8.36/108`**（改客户端代码必须升版本号）
- **④ 闸门**：`tests/parity_ios_android.py` 由 22 项扩到 **24 项**（新增 C18 + A5）
  - **C18**：`tv = TrashView.swift` 判 `navigationItem.titleView = segmented` + `rightBarButtonItems` 含 `openOnlineRecycle`，且不再含 `tableHeaderView = header` 和 `let header = UIView()`
  - **A5**：复跑 A4 的判据（再抽 `rightModeButton.setOnClickListener(v -> {` lambda 体），证明 v2 没动 Android
- **⑤ 本地校验**：`parity_ios_android.py`：**24/24**；`verify-work-card-ui.mjs`：**21/21**
- ⚠️ **待真机验证**：iOS DSH-095 v2 装机后需要手动点回收站（pymobiledevice3 `dvt` 无 tap + `wda` 不可用）
  - 期望：标题栏正中 segmented 已删除/已标记垃圾，右上「💻 电脑回收站」+「清空」两个按钮（从右到左）
  - 点「💻 电脑回收站」→ 跳到电脑端回收站（双 Tab）

## Android 0.8.51 / 162 + iOS 0.8.35 / 107 - 2026-09-23 - 回收站统一入口：本地/在线模式都进同一屏（DSH-095）

> **用户口径（原话）**：「手机端我再说一次哈，回收站是本地相册和在线相册共用的，
> 顶多再回收站里面你显示是在线还是本地，就现在的本地相册界面点击回收站那个界面可以，
> 在线相册点击居然没进去这个界面」

**背景**：右上「回收站」按钮之前在两端都按 `isOnlineMode` 分流到不同屏幕（手机本地回收站 / 电脑端 OnlineRecycle），用户要求**两模式都进同一屏**，里面再放一个按钮跳原电脑端回收站。

- **① Android rightModeButton**（`MainActivity.java:471-477`）：删 `else if (isOnlineMode)` 分支，
  统一调 `showTrash()`。`showTrash()`（`:807`）已处理 `if (isOnlineMode) { enteredTrashFromOnline = true; }`，
  `showOnlineRecycle`（`:3187`）会把它复位；状态机闭合。
- **② Android renderWorksCards 顶部**（`MainActivity.java:909-915`）：在
  `worksContainer.removeAllViews()` 之后插入 `buildOnlineRecycleEntry()`（浅蓝底蓝字按钮
  「💻 打开电脑端回收站（_已发送1次 + _垃圾作品）」）。**仅在 `showingTrash && enteredTrashFromOnline`
  时插入** —— 本地模式直接进 trash 时不出现，避免冗余入口。
- **③ Android buildOnlineRecycleEntry**（`MainActivity.java:3305-3322`，与 recycleLocalTrashEntry 镜像）。
- **④ iOS openTrash**（`ContentView.swift:1194-1199`）：删 `if isOnlineMode` 分支，统一 push
  `TrashViewController`。
- **⑤ iOS TrashView**（`TrashView.swift`）：header 从单 segmented 改为 `UIStackView` 装 segmented + 按钮；
  `viewDidLayoutSubviews` 高度 56 → 108；新增 `makeOnlineRecycleEntryButton`（蓝底浅蓝边、圆角 14）+ 
  `@objc openOnlineRecycle` push `OnlineRecycleViewController`。
- **闸门**：`tests/parity_ios_android.py` 由 20 项扩到 **22 项**（新增 **C17** iOS openTrash 不再按
  isOnlineMode 分支 + **A4** Android rightModeButton 不再调 OnlineRecycle）。
  - C17 / A4 都先用 regex 抽函数体 / lambda 体，再用 `git show HEAD:` 验证改前 FAIL。
  - 跑：**22/22**；`verify-work-card-ui.mjs`：**21/21**。
- **本地校验**：Android `javac` 全源集编译 **exit=0**；iOS 仍只能靠 CI 的 `xcodebuild`。
- ⚠️ **待真机验收**：在线模式点回收站图标 → 进入的是本地回收站同一屏（顶部多一个「💻 打开电脑端回收站」按钮），
  本地模式点回收站图标 → 行为不变（顶部没有这个按钮）。

## Android 0.8.51 / 162 + iOS 0.8.35 / 107 - 2026-09-23 - 老三家文案前端化：版本改名 + 重排 + 按钮完整字数（DSH-094）

> **用户口径（原话）**：「他们是一样的文案是平级的，只是前面三个版本是我规定写在文档里面在前……
> 手机那边就是跟随 `文案.txt` 识别」「按钮要完整字数，不要限制 4 字，然后按钮自适应换行」。

**背景**：手机端按钮顺序一直由「客户端自己排」决定，不是由文案决定 —— 用户要的是**文件说了算**。

- **① 版本改名（老三家）**：`原生种草` → **红书种草**、`决策矩阵` → **红书大纲**、
  `抖音避坑` → **抖音无营销**。守卫真源 `copy_formatter.py` 的 `VERSION_FAMILY` 增 3 键
  （旧键保留做向后兼容）；两处 `vname_clean` 去掉 `[:4]` 截断。
- **② 存量 386 套 `文案.txt` 改名 + 重排**：把这三块按「红书种草 → 红书大纲 → 抖音无营销」
  移到**最前**，其余 8 版保持原相对顺序。**11 版平级、不做 rank**。
  - ⚠️ **`文案.txt` 换行风格并不统一**：实测全库 **490 套裸 LF / 184 套 CRLF / 1 套混合**。
    按 CRLF 统一写回会污染 490 套（伪全量 diff）⇒ 改成了**逐文件探测 + 原字符串切片重组**。
  - 独立复核 4/4：前三位正确 **386/386**、换行零变化、前后缀零变化、块正文零丢失。
- **③ 两端去 4 字截断**：`friendlyLabelForMarker` 里的 `substring(0, 4)` / `prefix(4)` 删除。
  最长的版本名是 5 字「抖音无营销」，原本两端都会砍成「抖音无营」。
- **④ Android 按钮渲染**：`styleNeumorphicButton` 的 `setMaxLines(1)` → `2`、纵向 padding 0 → dp(6)、
  平台行按钮高度 `dp(36)` → `WRAP_CONTENT`（单行仍由 `setMinHeight(dp(36))` 兜底，外观零变化）。
- **⑤ Android 顺序对齐 iOS（关键）**：`enrichPlatformSuite` 原本把「抖音」那一版**摘出来追加到末尾**，
  末尾还有 `result.sort(getButtonRank)` ⇒ 已排在文案最前的抖音版会被甩到整行最后。
  改为多版本时**原样返回**解析结果。iOS 本来就没有这段（`if !multiItems.isEmpty { return multiItems }`）
  ⇒ 这次是**安卓向 iOS 对齐**。
- **闸门**：`tests/parity_ios_android.py` 由 17 项扩到 **20 项**（新增 C14 不截断 / C15 顺序=文案顺序 /
  C16 允许折行且 iOS 行高同源）；`scripts/verify-work-card-ui.mjs` 修到当前结构（原本断言的
  `platformRow1` 自 DSH-091 C3 起就不存在，长期为红）并扩到 **21 项**。
  **⚠️ 这两条守卫此前从未被 CI 调用** —— 等于没有守卫。已一并接进 `windows-portable` 的步骤里。
- **本地校验**（Windows 上无 Swift 编译器，iOS 语法仍只能靠 CI 的 `xcodebuild`）：
  `javac` 全源集编译 **exit=0 / 127 个 class**；`PlatformCopyParserTest` **18/18 通过**
  （含新增的 2 条）；`parity_ios_android.py` **20/20**；`verify-work-card-ui.mjs` **21 项**；
  另 4 个 `verify-*.mjs` 全 PASS；`test_online_gallery_service` **27/27 通过**。
- ⚠️ **待真机验证**：按钮顺序（应为 红书种草/红书大纲/抖音无营销 打头）与「抖音无营销」不被截断。
- ⚠️ **手机端本地已导入的作品不会自动跟改**：本地卡的 `文案.txt` 是**手机侧副本**；
  在线模式（服务端 5 秒缓存 TTL）会自动跟随，本地卡需重导或删除后重下。

## Android 0.8.49 / 160 + iOS 0.8.34 / 106 - 2026-09-23 - 安卓自己也有三处不合理，一并修（DSH-093 续）

> **用户追问**：「安卓有时候会不会有不合理的」—— 对，别把安卓当圣旨。

- **A1 在线分页首屏 25、步长 30 —— 两个数不搭。** 首屏 25 却每次 +30，
  统一为 **30 / +30**（iOS 也同步）。
- **A2 本地卡会显示自相矛盾的内容。** 状态行判 `localUsedCount > 0`，
  明细行却判 `work.used` —— 两个条件不一样。结果是会出现：
  `📱 手机本地 · 9 图 · 未使用` 下面挂着 `✓ 小红书 0 · 抖音 0` 和「N 小时后自动删除」。
  改为同一个口径。
- **A3「🗑️ 垃圾样本」前缀：本地回收站有、在线卡没有** —— 安卓自己两处格式不一致，已统一。
- **C13（iOS 侧）**：iOS 有 `.xhs3` 枚举也会生成「短文精选版」按钮，但计数只判了
  `.xhs`/`.xhs2` ⇒ 点第三个小红书槽位分享后 **iOS 不计次数**，而安卓把 XHS/XHS_2/XHS_3
  都算进去 ⇒ 两端数字会逐步分叉。已补 `.xhs3`。
- **闸门**：`parity_ios_android.py` 扩到 **17 项**（新增 C13 + A1/A2/A3 反向项）。
  ⚠️ A3 初版判据「数 🗑️ 垃圾样本 出现次数 ≥2」**改前改后都 PASS**（那个 emoji 在 badge 里
  也有）⇒ 等于没有闸门。改成查在线卡那句 `append` 的精确形态后，
  用 `git show HEAD:` 的改动前代码验证：**改前 False / 改后 True**。
- ⚠️ 安卓本次改动未经 Gradle 本地编译，**依赖 CI 的 android-build**。

## iOS 0.8.33 / build 105 - 2026-09-23 - 称呼与口径统一（以安卓为准）+ 补两处看不见的元信息（DSH-093）

> **用户要求（原话）**：「所有的这个平台，最好的统一这个称呼啊，这些细节什么的……很多问题一下子看不出来的你可以站在这个上帝视角看一下」

- **这是「上帝视角」扫出来的隐性不一致 —— 编译得过、跑得起来、但数字/叫法对不上**：
  1. **同一个本地作品，安卓和苹果显示的「已使用 N 次」不是同一个数。**
     Android 用 `xhsShareCount + douyinShareCount`，iOS 用 `shareCount`。
     后果很具体：卡片会出现「已使用 3 次 / ✓ 小红书 1 · 抖音 1」这种自相矛盾的显示，
     而且同一作品在两台手机上数字不一样 —— 用户只会以为是数据坏了。
     ⇒ iOS 改为与安卓同口径（总数 = 明细之和）。
  2. **在线卡片少了整整两行。** Android 在线卡会拼「记录：X、Y」（分发去向）和
     「垃圾备注：…」，iOS 从来没有渲染过这两行 ⇒ 同一作品在电脑上能看到、手机上没有。
  3. **「垃圾备注」在三处叫三个名字。** Android 叫「垃圾备注：」，iOS 在线回收站和本地
     回收站都叫「备注：」⇒ 统一为「垃圾备注：」。
  4. **本地卡缺自动清理倒计时。** Android 有「N 分钟后自动删除 / 即将自动删除」，
     iOS 没有 ⇒ 补齐，文案逐字一致（iOS 用 `deleteScheduledAtMs` 推算剩余时间）。
- **方法**：不靠肉眼 diff，而是把两端「卡片元信息的拼接代码」逐行对照
  （Android `MainActivity:1072` 本地 / `:3333` 在线 ⇄ iOS `WorkCell.configure` /
  `configureOnline`），把每一行的存在与否当成一项契约。
- **闸门**：`tests/parity_ios_android.py` 由 9 项扩到 **13 项**（新增 C9~C12）。
  加完先跑 **4 项 FAIL** → 改完 **13/13 PASS**。
- ⚠️ **待真机验证**：设备未连 USB，本次四项均无截图证据。

## iOS 0.8.32 / build 103 - 2026-09-22 - 全量对等补齐：预览三出口 / 在线列表分页 / 回收站分页（DSH-092）

> **用户要求（原话）**：「安卓更新得会比较完善一点……不是哪一件，而是全部挨个补充，把它完善掉」

- **审计方法（可复用）**：写 `_audit_ui_strings.py`，抽取两端「用户可点的 UI 文案」
  （Android `setText/setTitle/Toast/AlertDialog` ⇄ iOS `setTitle/UIAlertAction/UIMenu/showToast`）
  做集合差集，拿到 82 条候选，再逐条人工判定是「安卓独有模块」还是「iOS 真缺口」。
  最终确认 3 个真缺口 + 1 条误报（C8 判据写死了文案，实际 iOS 有等价实现）。
- **修复**（`ios/Album/ContentView.swift`、`ios/Album/OnlineRecycleView.swift`）：
  1. **C5 文案预览补齐三出口**：Android 长按文案弹出的是「关闭 / 复制全文 / 前往使用」三按钮
     对话框，iOS 上一轮只做了「完成」。现补齐：副标题 `【版本名】 共 N 字`
     （字数口径与 Android 一致 —— `utf16.count`，不是 Swift 的 `count`）、
     正文可选中、**复制全文**（不分享不计次数）、**前往使用**（复制 + 唤起分享）。
  2. **C6 在线列表分页**：Android 首屏 30 条 + 「加载更多作品 (已显示 X / N 套)」；
     iOS 原先一次性全渲染 —— 成品库 400+ 套时 `sizeForItemAt` 会把 400 份文案全解析一遍。
     现加 `onlinePageLimit`（首屏 30，每次 +30）与页脚按钮，切分类/改搜索词自动回到首屏。
  3. **C7 在线回收站分页**：同上，`recyclePageLimit`，多出一行「加载更多」。
     ⚠️ 顺带堵一个**必崩**的坑：「加载更多」行若允许左滑，`works[indexPath.row]` 直接越界 ——
     左滑回调已加 `guard !isLoadMoreRow`。
- **闸门**：`tests/parity_ios_android.py` 从 5 项扩到 **9 项**。
  新增 C5/C6/C7/C8 后先确认 **4 项 FAIL**，改完 **9/9 全 PASS**（exit 0）。
  ⚠️ C8 是**判据写死文案**导致的误报：iOS 用的是「继续发布全部 / 继续发布」，语义同一回事。
  已把判据改成查能力（`work.shareCount > 0` 两处拦截 + 确认按钮），不再查逐字文案。
- ⚠️ **待真机验证**：iOS 设备未通过 USB 连接，本次三项均无截图 / 录屏证据。

## iOS 0.8.31 / build 102 - 2026-09-22 - 补齐三处 iOS 缺口：长按预览文案 / 顶部搜索 / 平台使用明细（DSH-091）

> **用户要求（原话）**：「还是展开吧，展开方便我去看」「在这边长按没有弹出那个文案的预览界面」「苹果顶部搜索框加了吗」「安卓和苹果功能要不缺」

- **缺口盘点（源码级核实，全部 Android 有 / iOS 无）**：
  1. **长按平台按钮 → 文案预览**：Android `MainActivity.java:1174/3700` 有
     `btn.setOnLongClickListener`；iOS 全仓库仅 2 处长按（模式图标配地址、详情页图片多选），
     平台按钮上没有任何手势 ⇒ 用户长按无反应。
  2. **顶部作品搜索框**：iOS 全仓库无 `UISearchBar` / `searchBar`。
  3. **本地卡片平台使用明细**：Android 有 `\n✓ 小红书 X · 抖音 Y`（MainActivity:1082），
     iOS 只有「已使用 N 次」总数，没有分平台明细。
- **修复**（`ios/Album/ContentView.swift`）：
  1. 新增 `CopyPreviewViewController`；`WorkCell` 加 `onCopyPreview` 回调 +
     `platformLongPress(_:)` 手势（按 `button.tag` 定位，MULTI 下多版本同名不会串）；
     在线 / 本地两条分支都接线。**零副作用**：不写剪贴板、不调 recordUse、不移库。
  2. 顶部加 `UISearchBar`，本地 / 在线列表共用 `searchQuery`，按作品名与合集名不区分大小写过滤。
  3. 本地卡片已使用时追加 `\n✓ 小红书 X · 抖音 Y`，与 Android 逐字对齐。
  4. **平台按钮换行全展开（C3）**：删掉 `platformScroll`（单行横滚），新增
     `PlatformFlowView` —— 把 Android `FlowLayout.onMeasure/onLayout` 的数学原样搬过来
     （横向/纵向间距 dp(8)、行高 dp(36)）。卡片高度在 `sizeForItemAt` 里按行数动态补偿：
     1 行 = 212，每多一行 +44；本地卡多一行明细再 +14。宽度故意收窄 1pt ⇒ 宁可高估留白，
     不低估裁切。**V4.5 的 11 个版本现在一眼看全，不用左右滑。**
  5. **C4 生效修复**：`WorkCell.detail` 从未设置 `numberOfLines`（UILabel 默认 1），
     第 3 条加的第二行其实被截断 —— 加了等于没加。现已设 0。
- **闸门**：新建 `tests/parity_ios_android.py`（源码级三端对等契约，5 项）。
  强化后改前 **2 项 FAIL**（C3 三项全 false；C4「附加行=True / 多行生效=False」）
  → 改后 **5/5 全部 PASS**（exit 0）。
  ⚠️ 强化前 C4 是**假 PASS** —— 只查「✓ 小红书」这串文本存在，没查它能不能显示出来。
- ⚠️ **待真机验证**：本次四项均无真机截图/录屏证据（iOS 设备未通过 USB 连接）。

## iOS 0.8.30 / build 101 - 2026-09-22 - 在线分享到小红书不再「一堆一样的图」（DSH-090）

> **用户要求（原话）**：「苹果点击分享到小红书，分享了一堆一样图片，但是预览看到的是不同的图片」

- **根因**：三端在线多图分享的**载体**本应一致，iOS 在线分支是唯一异类——
  本地相册传 `NSURL`、Android 传 `Uri`，唯独 iOS 在线把 `[UIImage]`（内存位图数组）
  直接交给 `UIActivityViewController`。位图经 pasteboard 交给小红书 share extension 时
  会被读成同一张 ⇒ 分享串图；而预览走自持 UIImage 逐张加载、不经 pasteboard ⇒ 预览正常。
- **修复**（`ios/Album/ContentView.swift`，只动在线分享一条路径）：
  1. `downloadAllImages` 返回 `[URL]`：原图下载后写入
     `NSTemporaryDirectory()/online-share-<UUID>/`，文件名带 `序号_` 前缀保序且不覆盖；
  2. 分享载体改为 `urls.map { $0 as NSURL }`，与本地相册 `prepareShare` 逐字同机制；
  3. 分享面板关闭后清理临时目录；
  4. 修正假文案「✅ 原图已全部同步到手机」（代码里根本没有存相册动作）→「✅ 已准备 N 张原图…」。
- **服务端清白证明**：520 件作品 `images` 数组**完全重复 0 / basename 重复 0**；
  逐张请求 `/api/online/image?thumb=0` 算 md5，抽查 5 件（6/6/9/9/10 图）**互不相同**。
- **闸门**：`audit_three_end_parity.py` 新增第 12 项契约「在线多图分享·载体」。
  修前 **exit 1**（`AND=FILE_URI / iOS=UIIMAGE`），修后 **exit 0**（两端均 `FILE_URI`），前 11 项修前后均一致。
- iOS `MARKETING_VERSION 0.8.30` / `CURRENT_PROJECT_VERSION 101`；Android 本版**未改动**。
  iOS 本机无法编译，**须由 CI `ios-altstore-build` 验证**；装手机后要用 ≥5 图的作品实际分享到小红书复验。

## 0.8.48 - 2026-09-21 - 卡片元信息三端统一（iOS 样式 + 日期后缀）与 iOS 按钮尺寸对齐安卓

> **用户要求（原话）**：「如果是在线相册，那么他们要复制的路径都是电脑文件夹所在的路径，删除也是
> 删除电脑文件夹里的内容……除非是本地相册，那操作的就是手机上的。」「卡片的原信息，你看本地的可以，
> 你可以按苹果的那个来。你可以在后面加上那个日期，没毛病。」「引用次数的话，你可以看 iOS 那个
> 已使用多少次。反正尽量对齐。」「iOS 这边的按钮太小了。按道理来说，这些按钮应该是自适应的，
> 就和安卓那边一样那种效果。」

Android `versionName 0.8.48` / `versionCode 159`；iOS 对应 `MARKETING_VERSION 0.8.29` /
`CURRENT_PROJECT_VERSION 100`。**注意：本版未 push，未触发 CI；装上手机需另行发版。**

**① 卡片元信息两端各写一套（在线「N 张图片 · 电脑」vs「💻 电脑在线 · N 图 · 未使用」）**

统一为 **iOS 口径 + 日期后缀**：
- 在线卡片：`💻 电脑在线 · N 图 · 未使用` / `💻 电脑在线 · N 图 · 已使用 N 次`，末尾追加 ` · MM-dd HH:mm`。
- 本地卡片：`📱 手机本地 · N 图 · 未使用` / `📱 手机本地 · N 图 · 已使用 N 次`，末尾追加 ` · MM-dd HH:mm`。
- 日期解析两端同源：Android 复用既有 `extractTimestampBadge`；iOS 新增
  `WorkCell.cardDateSuffix(_:_:)`（正则与 Android 逐字相同）；取不到就省略（不显示空占位）。
- Android 在线元信息有**两个渲染器**（在线相册主列表 + 在线回收站条目），本版**两处同时改**，
  避免只改一处造成新的不一致。

**② 使用次数文案统一**

Android 平台按钮的无障碍文案由「已点击 N 次」改为「已使用 N 次」，与 iOS
`OnlineRecycleView` 既有「已使用 N 次」口径一致。

**③ iOS 按钮尺寸对齐安卓（用户报「按钮太小」）**

安卓平台/操作按钮为 `dp(36)` 高、`sp(12.5)` 字、左右 `dp(15)` 内边距；iOS 是 **28pt 高**、
`12.5` 字、左右 `10` 内边距 —— 明显偏小。本版把 iOS 五处按钮（平台/版本按钮、重置换、删除、
复制路径、空壳占位）统一为 **36pt 高 + 13pt 字 + 左右 15 内边距**，平台按钮行高 28→36、
行间距 6→8（对齐安卓 `dp(8)`），卡片固定高度随之 196→212。

**④ 闸门：先加契约项、后改实现**

`_parity_audit/audit_three_end_parity.py` 契约项 **7 → 11**，新增
`卡片元信息·在线前缀` / `卡片元信息·本地前缀` / `卡片元信息·使用次数文案` / `卡片日期·解析格式`。
留痕：**改实现前 FAIL（3 项不一致，exit 1）→ 改实现后 PASS（0 项，exit 0）**
（`_parity_audit/_before.txt` / `_after2.txt`）。

**⑤ 行尾与规格零漂移**：`MainActivity.java` 纯 LF（0 CRLF，Δ+1079B）；`ContentView.swift`
纯 CRLF（1813=1813，Δ+1714B）；两端均无 BOM。改写走字节级脚本
`_patch_card_meta_parity.py`（锚点强制唯一，命中数不符即中止），未用会把 CRLF 归一成 LF 的文本编辑。

**未做（已明确留给用户拍板）**：iOS 平台按钮仍是**单行横向滚动**，安卓是 `FlowLayout` 自动换行。
改成换行需把卡片高度从固定值改为**自适应**（`estimatedItemSize` + 自绘 flow 容器），属结构性改动，
且本机无 macOS 无法编译验证，故单独留待下一次并由 CI 验证。

## 0.8.47 - 2026-09-21 - 三端功能对等补齐：iOS 补上「空壳挡住分发」与「在线镜像区彻底删除」

> **用户要求**：「不管 iOS 还是安卓，双端的功能一定要差不多。不能只测试一个不测试另一个，
> 或者出现一个有按钮、另一个没有按钮的情况。……这块你可以再检查一下。」
> 「电脑客户端需要和手机端联动……也就是所谓开发是『三端同步』。」

本版做的是**能力集合对齐**（布局代码可以不同，有/没有不行）。Android `versionName 0.8.47` /
`versionCode 158`；iOS 对应 `MARKETING_VERSION 0.8.28` / `CURRENT_PROJECT_VERSION 99`。

**① iOS 没有「空壳作品」守卫，空壳也能点能发（DSH-088 G1）**

Android 早就有一道守卫：剥掉协议标记与 `[\s\u2800]` 后**实质字数 < 30** 即判空壳 ——
在线卡上把整排平台按钮换成**置灰占位按钮**「⚠️ 文案缺失（空壳作品，不可分发）」，
分享入口也拦。iOS 侧**两处都没有**：平台按钮照铺，`shareOnline` 只判 `isEmpty`。
本版在 `PlatformCopyParser.swift` 补 `copySubstance(_:)` / `isCopySubstanceMissing(_:)`
（正则与阈值与 Android 逐字相同），在 `configureOnlineButtons` 补 `makeCopyMissingButton()`，
在 `shareOnline` 补拦截提示「⚠️ 该作品文案缺失（空壳作品），已阻止分发」。

**② iOS「本地回收站·在线作品镜像区」左滑没反应，记录删不掉（DSH-088 G2）**

Android `onlineTrashCard` 有「恢复 + 彻底删除（二次确认）」；iOS `TrashView` 该区域左滑
直接 `return nil`，**只能点行恢复，没有彻底删除入口**。本版补上左滑 `彻底删除`
与确认弹窗（标题「彻底删除」/ 正文「彻底删除后无法恢复，确定删除？」→ `deletePermanently`），
页脚同步补「左滑可彻底删除该记录」。

**③ 空壳判定的标记正则两端写了两个版本（DSH-088 G3）**

Android 用 `<<<[^>]*>>>`，而真库里存在把结束标记写坏成 `<<<DOUYIN_END>>`（只有两个 `>`）的文案，
该正则完全匹配不到 ⇒ 两端对同一份文本会算出不同的「实质字数」。
两端统一为 `<<+[^<>]*>>+`。**取证**：全库 642 份 `文案.txt` 用新旧正则各算一遍，
`跨过 30 字判线的 = 0 份` —— 不误伤、不放过。


## 0.8.46 - 2026-09-21 - 手机端点文案按钮不再把 `<<<…>>>` 协议标记复制进剪贴板

> **用户反馈**：「手机端目前点击那个按钮会复制很多其他标识符分割符号吗？你看看这个苹果，安卓。」
> 「手机在线相册点击那个重置按钮会失败，BUG。」

本版修掉三个手机端问题（Android `versionName 0.8.46` / `versionCode 157`；
iOS 对应 `MARKETING_VERSION 0.8.27` / `CURRENT_PROJECT_VERSION 98`）。

**① 点平台按钮，剪贴板里塞满协议标记（DSH-085）**

三条泄漏路径，用真库 `文案.txt` 逐份驱动真代码测得：

| 路径 | 成因 | 命中 |
| :-- | :-- | --: |
| `parse()` 提前返回 | 不含 `COPY_FORMAT:2/3` 头也不含该平台固定标记时，**整篇原文**当结果返回；V4.5 `MULTI` 正是这形态 | 80 份 |
| `enrichPlatformSuite` 兜底 | 多版本作品仍合成「规避营销版/种草版/大纲方案版」，「种草版」兜底直接取原文 | 111 份 |
| 「伪协议」文案 | 有 `<<<COPY_FORMAT:3>>>` 头、正文用 `【小红书自然种草版】` 分节、无平台标记 ⇒ 落「发布」兜底 | 46 份 |

另有 **9 份**把结束标记写坏成 `<<<DOUYIN_END>>`（**只有两个 `>`**），会被块正则当成正文吞进来。
⇒ 标记正则统一改成 `<<+[^<>]*>>+`（原先要求正好三个 `>`，对它**完全不动**）；
抽出正文后再净化一道；按钮文案改为 `openShare(work, platform, copyText)` **直传**，
不再让消费端按平台回查（10 个版本的 `platform` 都是 `GENERAL`，回查必错）。

**② iOS 修完①仍然漏（DSH-087）**

`parseAvailablePlatforms()` 是**本地卡与在线卡共用**的出口（`ContentView:1282` / `ContentView:1474`），
它有 4 个构造 `copyText` 的位置：Android 4 个**全部**过净化，**iOS 4 个一处都没过** —— 两端移植不对齐。
本版把 iOS 四个出口补齐，并新增**出口对齐检查器**（不翻译、不编译，直接解析两端真源构造函数），
修前副本 FAIL（iOS 4 处违规）→ 修后 PASS（两端各 10 处 0 违规）。

**③ 在线「重置」按钮点下去像失败（DSH-086）**

两个独立原因：`list_stage_works()` 的 **5 秒 `_stage_cache`** 未被 `scan(force=True)` 清掉
⇒ 手机端重置后立刻重拉仍是 `useCount=1`；且重置**只写计数、不把作品从 `_已发送1次` 移回 `已发送0次`**
⇒ 作品永远挂「已使用」Tab、主页「全部」里消失。现在 `scan(force=True)` 连带清阶段缓存，
并新增 `_move_work_to_stage0()` 回迁（3 次重试 + `copytree` 兜底 + 写移动日志），
**仅当作品确实在「_已发送1次」时才回迁**（垃圾库/已在待发区的不动）。

**测试**

- Android：`PlatformCopyParserTest` 新增 5 个用例（含畸形标记、伪协议、多版本/自定义块出口）；
- iOS：`PlatformCopyParserTests` 新增 3 个用例（与 Android 用例名一一对应）；
- Java 独立验证工程：断言 26 → **32 项**，真库 **642 份** `文案.txt` ⇒ **32 PASS / 0 FAIL、脏 0**；
  `--break-guard` 错误版本 **4 FAIL**（证明闸门真会响，不是常绿）。

## 0.8.45 - 2026-09-21 - 带输入框的弹窗不再被误触关掉（丢掉已输入的备注）

> **用户反馈**：「我点击删除并备注之后的弹窗，就应该只有三个地方可以点击才对——
> 对话框、输入框、按钮；之外的界面点击该无效。现在点到外面就关了，
> 我输入的文字就消失了，很烦。」

**现象**：在「删除并备注」弹窗里打完垃圾原因，手指磕到弹窗外的界面，
弹窗直接关闭，**已输入内容全部丢失且没有任何提示**。

**根因**：Android `AlertDialog` 默认 `setCanceledOnTouchOutside(true)`。
全项目 **19 处** `AlertDialog` 里，只有 1 处（下载进度弹窗）设了防误关，
其余 **18 处全都可被点击背景关闭** —— 其中 5 处带输入框，关一次就是一次输入全丢。

**改动**：给其中 **5 处带输入框的弹窗**加 `setCanceledOnTouchOutside(false)`：

| 方法 | 弹窗 | 写入什么 |
| :-- | :-- | :-- |
| `promptRemarkThenMoveToTrash` | 垃圾备注（随作品写入元数据） | 本地作品删除时的备注 |
| `promptRemarkLocalTrash` | 垃圾备注（写入手机本地元数据） | 本地回收站备注 |
| `promptRemarkOnlineRecycle` | 垃圾备注（写入作品元数据） | 在线回收站备注 |
| `promptRemarkThenDeleteOnlineWork` | 垃圾备注（随作品写入元数据） | 在线作品删除时的备注 |
| `showEditPcIpDialog` | 设置电脑在线相册 IP | 电脑地址 |

**只禁「点背景」，保留返回键**（不用 `setCancelable(false)`）——
确保弹窗永远有退路，不会卡死。

**新增守卫用例**：`android/app/src/test/java/com/zwm/gallery/InputDialogProtectionTest.java` ——
静态扫描 `MainActivity`，凡是「含 `setView(` 且读取 `getText()`」的弹窗，
必须有 `setCanceledOnTouchOutside(false)`；只做展示的自定义布局（图片预览、进度条）不读 `getText()`，不受约束。
写在 CI 里真实执行（`:app:testDebugUnitTest`），以后新增弹窗忘了加保护就会红。

**验证**：本机跑不了 Gradle，使用逐字复刻判据的脚本做了**三态自证**：

| 状态 | 期望 | 实测 |
| :-- | :-- | :-- |
| 当前代码（已修） | 0 处违例 | 0 处 ✔ |
| 漏掉 1 处保护 | 1 处违例，能定位行号 | 第 1513 行 ✔ |
| 5 处保护全漏 | 5 处违例 | 5 处 ✔ |

> **自证过程中抓出守卫自身的两个 bug**（已修，值得记一笔）：
> ① 块边界初版画在 `.create();` 处——而保护语句天然写在它之后，
>   导致已保护的弹窗被判成未保护，守卫变成常亮噪声；
> ② `Matcher.start()` 返回的是绝对下标，被我当成相对偏移（`end + start()`），
>   块一路吞到文件尾 → 任何弹窗都能踩到某个保护语句 → **守卫永远不响**。
> 这正是本项目「装了闸门必须验证闸门本身」的现身说法。

**未修（需用户拍板）**：另外 13 处无输入框的确认弹窗（如「清空回收站」、
「重置为未发布」）点背景仍会关闭。这些丢不了内容，且部分场景下「点击空白处即取消」
是用户习惯的行为，暂不改。

## CI（非客户端发版）- 2026-09-21 - 修掉 iOS 单测「假闸门」：长期只编译、从未真正执行

> **来源**：核对 iOS 0.8.25 的 CI 绿灯（run `35561484171`，`ios-altstore-build` success）时，
> 没有直接采信绿灯，而是去翻 job 日志，发现它命中的是
> `No bootable iPhone simulator on this runner; compiling the app and test bundle.`
> + `build-for-testing` —— **只编译 app 与 test bundle，从未执行 XCTest**。

### 根因：不是 runner 没模拟器，是探测脚本自己崩了

```bash
simulator_id=$(xcrun simctl list devices available -j | python3 -c '
import json,sys
...
')
```

YAML 的 block scalar 会给**每一行**加缩进，这段 Python 到达解释器时每行都带前导空格，
CPython 直接抛 `IndentationError: unexpected indent`（本机实测：exit 1、stdout 为空）。
命令替换拿到空串 ⇒ `simulator_id` 为空 ⇒ 永远走 `else` 分支 ⇒ 永远 `build-for-testing`。
次因是过滤条件要求 `d.get("isAvailable")`，该字段在部分 Xcode 版本上不存在，同样会漏选。

**结论**：此前所有 iOS 单测（含本轮新增的 3 个 MULTI 用例）**只被编译过，从未跑过**；
`ios-altstore-build` 的绿灯一直只证明「Swift 能编译通过」。
（不影响 0.8.25 的功能改动本身，但**任何「测试通过」的说法此前都不成立**。）

### 修法

| 项 | 改前 | 改后 |
| :-- | :-- | :-- |
| 选择逻辑 | YAML 内联 `python3 -c` | 独立脚本 `scripts/pick_ios_simulator.py` |
| 设备过滤 | 要求 `isAvailable`（字段可能缺失 ⇒ 漏选） | 只看 `availabilityError` |
| 无可用设备 | 静默降级 `build-for-testing` | 取最新可用 iOS runtime，`simctl create` + `boot` 现造一个 |
| 造不出来 | 静默通过 | `::warning::` + step summary 明写「NOT executed」 |
| 跑过之后 | 无痕 | summary 写入 `Executed N test`；没有该行就再告警一次 |
| 闸门自证 | 无 | `scripts/test_pick_ios_simulator.py`（9 例），CI 新增 `Verify iOS simulator picker` 步骤 |

输出契约（stdout 一行）：`device:<udid>` 复用 / `create:<runtime>\t<device-type>` 现造 / 空 = 没戏。

### 验证

- 本机 **9/9 通过**；期间**刻意还原成错误版本**跑过一轮确认测试会 FAIL
  （iPhone-8 排序压过 iPhone-16、`devices` 非 dict 时崩溃 —— 两条都是真实捕获，非事后编造）。
- `python3 -c '<indented>'` ⇒ `IndentationError` 已在本机复现（exit 1、stdout 空）。
- workflow 的 bash 片段经 `bash -n` 语法检查，并用真实字符串验证过 `case` 拆分
  （`create:<runtime>\t<type>` 能正确拆成两个变量）。
- **待 CI 复核**：新 run 的 `ios-altstore-build` 日志里应出现 `Executed N test`。

### 待复核项（不扩大结论）

- 本修复只保证「有机会真跑」；**iOS 0.8.25 的 11 版本按钮 / 全量发图仍需真机验收**。

## CI（非客户端发版）- 2026-09-21 - 修掉 iOS 单测「假闸门」：长期只编译、从未真正执行

> **来源**：核对 iOS 0.8.25 的 CI 绿灯（run `35561484171`，`ios-altstore-build` success）时，
> 没有直接采信绿灯，而是去翻 job 日志，发现它命中的是
> `No bootable iPhone simulator on this runner; compiling the app and test bundle.`
> + `build-for-testing` —— **只编译 app 与 test bundle，从未执行 XCTest**。

### 根因：不是 runner 没模拟器，是探测脚本自己崩了

```bash
simulator_id=$(xcrun simctl list devices available -j | python3 -c '
import json,sys
...
')
```

YAML 的 block scalar 会给**每一行**加缩进，这段 Python 到达解释器时每行都带前导空格，
CPython 直接抛 `IndentationError: unexpected indent`（本机实测：exit 1、stdout 为空）。
命令替换拿到空串 ⇒ `simulator_id` 为空 ⇒ 永远走 `else` 分支 ⇒ 永远 `build-for-testing`。
次因是过滤条件要求 `d.get("isAvailable")`，该字段在部分 Xcode 版本上不存在，同样会漏选。

**结论**：此前所有 iOS 单测（含本轮新增的 3 个 MULTI 用例）**只被编译过，从未跑过**；
`ios-altstore-build` 的绿灯一直只证明「Swift 能编译通过」。
（并不影响 0.8.25 的功能改动本身，但**任何「测试通过」的说法此前都不成立**。）

### 修法

| 项 | 改前 | 改后 |
| :-- | :-- | :-- |
| 选择逻辑 | YAML 内联 `python3 -c` | 独立脚本 `scripts/pick_ios_simulator.py` |
| 设备过滤 | 要求 `isAvailable`（字段可能缺失 ⇒ 漏选） | 只看 `availabilityError` |
| 无可用设备 | 静默降级 `build-for-testing` | 取最新可用 iOS runtime，`simctl create` + `boot` 现造一个 |
| 造不出来 | 静默通过 | `::warning::` + step summary 明写「NOT executed」 |
| 跑过之后 | 无痕 | summary 写入 `Executed N test`；没有该行就再告警一次 |
| 闸门自证 | 无 | `scripts/test_pick_ios_simulator.py`（9 例），CI 新增 `Verify iOS simulator picker` 步骤 |

输出契约（stdout 一行）：`device:<udid>` 复用 / `create:<runtime>\t<device-type>` 现造 / 空 = 没戏。

### 验证

- 本机 **9/9 通过**；期间**刻意还原成错误版本**跑过一轮确认测试会 FAIL
  （iPhone-8 排序压过 iPhone-16、`devices` 非 dict 时崩溃 —— 两条都是真实捕获，非事后编造）。
- `python3 -c '<indented>'` ⇒ `IndentationError` 已在本机复现（exit 1、stdout 空）。
- workflow 的 bash 片段经 `bash -n` 语法检查，并用真实字符串验证过 `case` 拆分
  （`create:<runtime>\t<type>` 能正确拆成两个变量）。
- **待 CI 复核**：新 run 的 `ios-altstore-build` 日志里应出现 `Executed N test`。

### 待复核项（不扩大结论）

- 本修复只保证「有机会真跑」；**iOS 0.8.25 的 11 版本按钮 / 全量发图仍需真机验收**。

## iOS 0.8.25 / build 96 - 2026-09-21 - 在线相册两处真机缺陷：**文案解析没跟上安卓**（11 个版本塌成 1 个「乱码」按钮）+ **只发第一张图**

> **来源**：0.8.24 装到真机后，用户在 iOS 在线相册里点文案按钮实测反馈三句话：
> ① 「文案同步过去了，但是**乱码**，没有分隔开」；
> ② 「界面**没有其他版本按钮**」；
> ③ 「点击发布居然去其他 APP 发现**只有一张图**，没有像安卓一样全部拉取发送」。
>
> 三句对应两个根因（文案解析落后 / 只发首图），都在本轮修掉。

### 缺陷 1：`PlatformCopyParser.swift` 落后于 Android —— 文案塌成一个「乱码」按钮

**现象**：在线作品卡片只出现**一个**按钮（兜底文案「发布」），点它复制到的是
**含全部 `<<<VERSION_START:…>>>` 标记的整段原文**，即用户看到的「乱码、没分隔」。

**根因**：Android `PlatformCopyParser.java` 早已支持三套协议 ——
`<<<COPY_FORMAT:MULTI>>>` + `<<<VERSION_START:名>>>` 多版本、`COPY_FORMAT:2/3` 固定平台、
以及任意自定义标记，并且有 **7 个平台**；而 iOS 只认 `COPY_FORMAT:2/3` 与
`DOUYIN/XHS/XHS_2` **三个平台**。V4.5 的 11 版本文案头部是 `<<<COPY_FORMAT:MULTI>>>`
⇒ iOS 判定「不是协议格式」⇒ 落进兜底分支返回 `[发布, 整段原文]`。
**不是漏了一个版本，是一个都没认出来。**

**修法**：把 iOS 解析器重写为 Android 行为的 1:1 移植 —— `MULTI` 头、
`VERSION_START/END` 逐版本块、7 平台枚举（新增短文精选版 / 公众号版 / HR决策版 / 参考文案）、
`friendlyLabelForMarker` 版本短标签、通用动态标记扫描（跳过已知固定平台）。
原有 `parse()` 的三段式语义与 `ok` / `missing` / `unreadable` 状态**保持不变**。

**顺带修掉一个「点哪个版本都一样」的坑**：MULTI 的 11 个版本里有 10 个 `platform` 都是
`.general`，若分享时按 platform 回查文案会**永远命中第一条**。因此
`onShare` / `onOnlineShare` 的回调契约由「传平台」改为**直接传被点的那一条
`AvailableCopyPlatform`**；`WorkLibrary` 新增 `prepareShare(..., copyText:)` 重载承接显式文案。

### 缺陷 2：卡片只写死三个平台按钮 —— 11 个版本也只显示得下 3 个

**现象**：即使解析正确，旧布局也只能显示前 3 个版本。

**修法**：`WorkCell` 的平台按钮区由「3 个写死按钮 + `fillEqually`」改为
**按解析结果动态创建 + 横向滚动**（`platformScroll` + 内容自适应 `platformRow`），
按钮数量不设上限；「重置 / 删除 / 复制路径」独立成固定操作行。卡片高度 172 → 196
（按钮再多也不增高，靠横向滚动）。与 Android `FlowLayout` 的动态渲染对齐。

### 缺陷 3：`shareOnline` 只发第一张图

**现象**：点发布跳到小红书 / 抖音，**只有一张图**。

**根因**：函数里的注释写着「异步下载第一张或全部图片供分享」，
但实现只取 `entry.images.first` 就端出 `UIActivityViewController(activityItems: [img])`。

**修法**：新增 `downloadAllImages(paths:onProgress:completion:)`，
**按电脑端给出的顺序依次拉取全部原图**，期间用进度弹窗显示
「正在下载：<文件名>（n/N 张）」，全部到齐后再唤起分享 ——
与 Android `handleOnlineWorkUse` / `downloadWorkImages` 的流程对齐。
空文案时**直接拦住并提示**，不再拿空文案去分享。

### 验证

- **本地（算法级，Windows 上无法编译 Swift）**：把新解析逻辑等价移植成 Python，
  跑 Android 既有测试向量 + V4.5 真实形状，**四项闸门全部通过**：
  ① 旧实现在 MULTI 上确实退化成「1 个按钮 + 含标记的整段原文」（缺陷已复现）；
  ② 新实现出 11 个按钮；③ 按钮正文不含任何 `<<<` 标记；④「抖音避坑」正确归到抖音平台。
  另有 11 项新老行为差异对照（Format2/3、扩展平台、自定义标记、旧版纯文案）。
- **单测**：`ios/AlbumTests/PlatformCopyParserTests.swift` 新增 3 个用例
  （扩展平台与自定义标记 5 按钮、MULTI 11 版本、多版本文案互不串台），
  与 Android `PlatformCopyParserTest` 的同名向量逐条对齐。
- **待办复核项**：Swift 编译与 XCTest 结果以 CI `ios-altstore-build` job 为准；
  **真机验收尚未执行**（需 iPhone 在线 + Sideloadly 侧载 0.8.25 后复测
  「11 个版本按钮是否逐个出现」「点发布是否带入全部图片」）。

## iOS 0.8.24 / build 95 - 2026-09-21 - 补上 0.8.23 的漏：**有缓存数据时也必须自愈**（否则从「弹窗」变成「静默卡死」）

> **来源**：0.8.23 装到真机后，用「把 `customPcServerUrl` 写成旧网段地址再冷启动」复现原始故障场景时实测发现：
> 屏幕**不再弹窗**（0.8.23 的修复生效），但 **30 秒后缓存地址纹丝不动**，一直停在
> `http://192.168.0.107:45835` —— 即「看得见的旧列表 + 静默卡死」，**比原来的弹窗更糟**
> （用户以为正常，其实列表是陈的，点发布/删除都会失败）。

**根因（把「提示方式」与「要不要自愈」耦合在了一起）**：`loadOnlineData()` 的失败分支里，
`tryAutoDiscoverPc()` 只写在「完全没有数据」那一支；「有快照」那一支只发 toast。
而 0.8.22 之所以能自愈，恰恰是靠 `hadData` 误判成 false 走错了分支 —— 0.8.23 把误判修对之后，
**顺带把自愈也一起关掉了**。
⇒ 铁律：**有没有缓存数据只决定「用 toast 还是用弹窗」，绝不能决定「要不要去找新地址」。**

**修法**：失败即在两个分支都调 `tryAutoDiscoverPc()`（仍受 15 秒冷却保护，不会刷屏）。

**实测验证（真机，两步对照）**：

| 版本 | 冷启动（缓存地址＝旧网段 192.168.0.107）| 结果 |
| :-- | :-- | :-- |
| 0.8.23 | 无弹窗、显示旧列表；30s 后 `customPcServerUrl` 仍为旧地址 | ❌ **不自愈（静默卡死）** |
| 0.8.24 | 同上场景 | ✅ **已自愈**：38s 后地址被改写为 `http://192.168.1.27:45835`；三帧截图（t+4/12/35s）均无弹窗 |

**真机验收（2026-09-21，0.8.24 / build 95，iPhone13,2 / iOS 26.6）**：

- **判据 A（屏幕）**：冷启动后 t+4s / t+12s / t+35s 三帧真机截图**只有列表（401 套）、零弹窗**
  —— 0.8.23 换来的「不再弹窗」没有回退；
- **判据 B（缓存）**：同一时刻回读 `Library/Preferences/com.zwm.album.TXA6HP98BX.plist`，
  `customPcServerUrl` **由旧网段 `http://192.168.0.107:45835` 被自愈改写为 `http://192.168.1.27:45835`**
  —— 静默卡死消失，这才是 0.8.24 相对 0.8.23 的净收益；
- **旁证**：服务端 `GET /api/online/phones` 同时读到 `192.168.1.154 | iPhone13,2 | 0.8.24 | 95`（App 确实连上了电脑）；
  云端更新源 `gallery-updates/latest.json` 已发布 iOS `0.8.24 / build 95`
  （sha256 `993544a4…`，与 CI 产物逐字一致），notes 指向源码提交 `d55ae5f8`；
- **复现方式已脚本化**：`_v0824_verify.py`（`probe` / `run` 两模式），把
  「杀 App → 写旧网段地址 → 冷启动 → 多帧截图 → 回读 plist」固化成一条命令，**两处判据同时断言**。

## iOS 0.8.23 / build 94 - 2026-09-21 - 消除换网段后的假弹窗：数据判定改为回包时刻采样 + 自愈失败才提示

> **bug 来源**：0.8.22 装到真机后的**下一眼**就暴露了——iPhone 上列表**已经好好显示着 401 套作品**
> （`全部 401 / 中秋 18 / 国庆 18 / 游戏 71`），却同时弹着阻塞式
> `拉取在线相册失败：Could not connect to the server. / 正在自动搜索局域网内的电脑在线相册…`，
> 点「知道了」才消失。即 0.8.22 治好了「搜不到电脑」，但没治好「明明能用却报错」。

**根因（DSH-081，判定时机错位）**：`loadOnlineData()` 在**发请求前**算
`let hadData = !onlineWorks.isEmpty`，而本地快照是 `loadOnlineSnapshot()` **异步后到**的。
冷启动时序是「请求先生效（`onlineWorks` 还空）→ 快照落地并渲染 → 请求失败回包」，
`hadData` 已被固化成 `false` ⇒ 走「完全没有数据」分支弹窗。
**用来描述回包时刻界面的判据，采样自请求发出时刻** —— 两者不同步，于是弹窗与屏幕内容脱钩。

**修法（iOS 侧）**：

- 判定改为在 `group.notify`（**回包时刻**）直接读 `!self.onlineWorks.isEmpty`；有数据时只发轻量 toast；
- 无数据分支改为**先非阻塞、后升级**：先 `showToast("⚠️ 正在搜索电脑在线相册…")`，
  再自愈；**只有快轨（2.5s）+ 慢轨（/24 扫描）都失败**才放出原来的阻塞弹窗；
- `tryAutoDiscoverPc` / `finishAutoDiscover` 新增 `alertOnFailure:` 形参：
  自愈因 15 秒冷却或在途而**没跑起来**时照样弹窗，不静默吞错。

**对账证据**：修复前真机截图（列表 401 套与阻塞弹窗并存）；同时电脑端
`GET /api/devices/live-state` 读到 iPhone `appVersion 0.8.22 / versionCode 93 / traffic 11`，
证明通路**本来就是通的**，弹窗只是残留 —— 也顺带证实 DSH-079 的字段错位已归位。

## iOS 0.8.22 / build 93 - 2026-09-21 - 换网段秒级自愈：补齐单播探测 + 修正信标版本字段错位

> **bug 来源**：真机现场——电脑 Wi-Fi 换网段（`192.168.0.107` → `192.168.1.27`）后，
> iPhone 切「电脑在线」一直弹 `拉取在线相册失败：<错误> 正在自动搜索局域网内的电脑在线相册…`，
> 而安卓机手点一下就能读。Windows 面板同时把 iPhone 显示成 `相册 v0.8.3 (iOS 最新版 · build 11)`
>（真机对账是 `0.8.21 / build 92`）。

**两个根因，同源于「iOS 与安卓的发现协议没对齐」**：

1. **信标字段错位（DSH-079）**：安卓在信标第 9~11 位发
   `base64url(appVersion)|versionCode|base64url(updateCapability)`，作品计数放 12~14 位；
   iOS 当时没发这三个字段，作品计数直接接在第 9 位 ⇒ 电脑端把**泛流量篇数**当成了 `versionCode`
   （所以显示 build 11，恰好等于该机 11 篇泛流量），`workCounts` 也整块丢失。
   前端又对 iOS 写死 `0.8.3 / build 11` 的 fallback，两个 bug 互相掩护。
2. **缺单播探测（DSH-080）**：`applyBeaconUrl()` 零调用者、`beaconPort = 45832` 声明未用（死代码），
   iOS 只能靠 20 秒的 /24 单播扫描兜底，而 `resolveBaseUrl()` 又优先复用旧地址 ⇒ 换 IP 后长时间失败。

**修法（iOS 侧，最小改动）**：

- `IncomingTransferService.beaconData()` 补齐第 9~11 位，作品计数自动落回 12~14 位；
  `updateCapability` 用 `ipa-altstore-v1`（不复用安卓的 `apk-push-v1`，避免电脑端误判成「可推 APK」）；
- 版本读取统一为 `IncomingTransferService.appVersion/appVersionCode`（单一真源＝`ios/project.yml`），
  `/v2/info` 同时补上 `versionCode` / `updateCapability`；
- 新增快轨 `LanDiscovery.probeBeacon()`：BSD UDP socket **发**广播探测（发送不需要 multicast 权限），
  从临时端口收发，电脑端**单播**回一条含当前 `url` 的 JSON 信标 ⇒ 秒级拿到电脑当前地址；
  只认 `DeviceShareHub-OnlineGallery` 标识，避免误认其它 45832 占用者；
- `ContentView.tryAutoDiscoverPc()` 改为**先快轨、失败再跑慢轨** /24 扫描；
- 网段枚举收敛到 `LanDiscovery.localBroadcastTargets()`，文件传送信标与在线相册探测共用一份实现。

**自检**：本机 `node scripts/verify-auto-mobile-update.mjs` / `verify-p2p-invariants.mjs` /
`verify-removed-surfaces.mjs` 全绿；服务端 `python -m unittest test_online_gallery_service` 全绿（16 项）。
Swift 编译由 CI `ios-altstore-build`（macos-15）实机编译把关。

**回归要求**：换网段后手机端 ≤3 秒内读到在线相册；面板卡片版本号须等于手机 `设置 → 关于` 的真实值；
信标扩字段后必须验证 `workCounts` 仍可解析（只测版本号会漏掉字段错位）。

## iOS 0.8.20 / versionCode 91 - 2026-09-21 - Swift 编译错误修复（CI 暴露）

> **bug 来源**：上次发 iOS 0.8.19 时用 tree-sitter-swift 自检通过（语法层合法），
> 但 swiftc 编译器拒绝了 OnlineListCache.swift L115-116 的两行：
> - `optional chain has no effect, expression already produces '[FileAttributeKey : Any]?'`
> - `reference to member 'modificationDate' cannot be resolved without a contextual type`
> - `cannot convert value of type '[FileAttributeKey : Any]' to expected argument type 'Date'`

**根因**：把 `try? ...?.` 这种已经在 `try?` 后又加 `?` 的冗余 optional chain + dict 字面量 `[.modificationDate]`
当成了 Swift 5.x 的隐式 dict literal —— 实际上 `[FileAttributeKey: Any]?` 不能直接用 `[.modificationDate]`
这种形式做 partial key access，也不能在 optional chain 后直接 `as? Date`。

**修法**：先把 attrs 解到 `if let` 里，再做 `attrs[FileAttributeKey.modificationDate] as? Date`，
让编译器能解析出完整类型链。语义不变：attrs 拿不到就当作「没 mtime，跳过过期判断」。

**自检**：下次 iOS 自检必须用 swiftc 而不是 tree-sitter（最低成本：装个 Swift Docker 镜像或
`swift package init` 在 mac runner 上跑 build）。本机只跑 `node --check` 跳过。

## Android 0.8.43 / versionCode 154 - 2026-09-21 - 体感加速 polish：状态栏位置错位 + auto-discover 不打断 snapshot

> **bug 来源**：0.8.42 真机验证时（杀 PC 服务 + 冷启 App）发现两个连带的 design bug：
> 1. 状态栏文字「💻 电脑在线相册 (url) · 共 N 套（本地快照 · X 分钟前）」在 UI 上看不到
>    —— uiautomator dump 里完全找不到这个 TextView，要滚到列表最底部才看到。
> 2. PC 不可达时 `tryAutoDiscoverPc()` 连续两次 `setText("正在自动搜索…" → "暂未搜索到…")`，
>    把 `primeOnlineWorksInBackground()` 设的 snapshot 状态条**覆盖**了。
>    用户感受：「明明 App 里有 388 套作品秒开，但顶部只看到『暂未搜索到电脑在线相册』」。

**根因**：
1. `MainActivity.java` 的 layout 拓扑把 `statusText` `addView` 到了**滚动 root 的末尾**
   （`root.addView(worksContainer)` → `root.addView(statusText)` → `root.addView(footerNote)`），
   所以 statusText 被作品列表推到了屏幕外。
   而真正的 sticky 顶栏是 `frozenLayout`（`titleRow` + `searchBar` + `categorySelector` + `contentFrame`），
   statusText 根本不在那个 sticky 容器里。
2. `tryAutoDiscoverPc()` 是「连接失败就自动搜索局域网」，逻辑没问题，
   但它 setText 时**没考虑**用户已经能从本地 snapshot 秒开，
   应该静默而不是抢顶部状态条。

**修法（两处）**：
1. **statusText 改挂 frozenLayout**：从 `root.addView(statusText, ...)` 删掉，
   改为 `frozenLayout.addView(statusText, ...)`（在 `titleRow` 下面、`searchBar` 上面），
   做真正的 sticky 顶部状态栏。margin 调到 `(dp(12), dp(4), dp(12), dp(4))`。
2. **tryAutoDiscoverPc 加 snapshot 守护**：
   - 进入函数第一行判 `if (onlineListFromSnapshot && !onlineWorks.isEmpty() && snapshotAgeText() != null) return;`
     —— 已有 snapshot 就别打断用户。
   - 即便要走搜索，失败时不再覆盖 statusText：
     - 有 snapshot → `toast("⚠️ 暂时连不上电脑（本地快照 · X 分钟前 仍可秒开）")`
     - 没 snapshot → 保持原 setText「暂未搜索到电脑在线相册…」

**自检**：javalang 解析 OK；本次不发版前必须跑真机「杀 45835 + 冷启 App」测试，
  验证 uiautomator dump 在 y < 600 区域能看到 `💻 电脑在线相册... (本地快照 ...)`。

## Android 0.8.42 / versionCode 153 - 2026-09-21 - 体感加速 bugfix：snapshot 路径下分类条空了

> **bug 来源**：上一轮 0.8.41 部署后，用户实测发现杀 PC 服务 + 冷启动 App 后，
> 作品列表正常（snapshot 生效），但**分类条整个空白、状态栏看不到「本地快照」字样**。
> 上一轮的 release 跑在真机上时才暴露（模拟器看不出，因为模拟器总能正常连服务）。

**根因**：
1. `applyOnlineCategoryFilter()` 只筛作品 + 渲染卡片，**不重建分类条**；
   `updateOnlineCategoryCounts()` 只在「用户主动切模式 / 刷新」时被调用，
   snapshot 路径（`primeOnlineDataFromSnapshot`）里**完全没调**，
   导致分类条一直是空的。
2. `updateOnlineCategoryCounts()` 在 `catResult == null` 时连「全部 N」之外的
   派生分类按钮都不画——双重 bug：哪怕有了 works snapshot，没有 cats snapshot 也只显示「全部 N」。

**修法（两处）**：
1. `primeOnlineDataFromSnapshot()` 在 `applyOnlineCategoryFilter` 之前显式
   `updateOnlineCategoryCounts(lastCategoriesResult, onlineWorks)`；
2. `updateOnlineCategoryCounts()` 新增 **catResult 缺失时的 fallback**：
   从 `onlineWorks` 的 `destination` 字段派生目的地计数，生成可点的分类按钮。
   即使首次冷启动 + 网络不通 + 无 cats 快照，用户至少能看到「全部 N / 安吉 / 莫干山 / 千岛湖 …」并点击筛选。

自检：javalang 解析 OK（211818 B）。

---

## iOS 0.8.19 / versionCode 90 - 2026-09-21 - 与 Android 0.8.41 对齐（顶栏 + 体感）

> **新 IPA 已发布到 gallery-updates**，iPhone App 内更新即可。

把 Android 0.8.41 这一波体感加速在 iOS 上的 4 处遗漏补齐：

1. **顶栏新增「刷新作品」按钮** —— 顶栏顺序：传送文件 → 来源模式 → **刷新作品** → 回收站 → 设置（与 Android `titleRow` 排列 1:1 对齐）
2. **loadOnlineData 改为并行请求** —— 分类与列表同时发出，列表先到先渲染；旧实现是串行白白多一个网络往返
3. **失败不清屏（与 Android 一致）** —— 已有快照/旧数据时，刷新失败不发错误、不 auto-discover，只弹一条轻量 toast 保留用户看到的内容
4. **模式按钮 accessibilityLabel 改用 Android 同款文案** —— "当前：手机本地作品 (点击切换到电脑在线)" / "当前：电脑在线作品 (点击切换到手机本地)"（iOS 旧版用的是 "为..."、"..." 与 Android 不一致）

self_check：tree-sitter 解析 ContentView.swift，1 处 ERROR 为 `as? T ?? default` 的已知误报（与第二十一节注释一致）。

---

## iOS 0.8.18 / versionCode 89 - 2026-09-20 - 在线相册本地快照秒开（对齐 Android）

> **新 IPA 已发布到 gallery-updates**，iPhone App 内更新即可。
> **服务端改动对已装机的旧版也立即生效**（URLSession 自动协商 gzip）。

把 Android `OnlineListCache` 的思路搬到 iOS：

- 新增 `OnlineListCache.swift`（Documents/online_cache/，原子写 + 7 天保质期，只缓存全量列表 JSON Data，解析失败自动清盘）
- `OnlineGalleryClient.fetchWorks` 成功后，仅「全量列表」请求落快照（带分类/关键词的子集**不**落，避免下次秒开看到残缺列表）
- `OnlineGalleryClient.fetchCategories` 成功后落快照
- `ContentView.viewDidLoad` 在 `loadOnlineData()` 之前先调 `primeOnlineDataFromSnapshot()`：
  存在快照就把 UI 直接铺满，再让后台静默拉最新；
  网络失败时也保留上次的内容（电脑关机也能看到）

自检：tree-sitter 解析三个 Swift 文件，3 处 ERROR 均为 `as? T ?? default` 的已知误报（第二十一节注释一致）。

---

## Android 0.8.41 / versionCode 152 - 2026-09-20 - 在线相册体感加速三件套

> **新 APK 已发布到 gallery-updates**，手机 App 内更新即可装上。
> **服务端改动对已装机的旧版也立即生效**（HttpURLConnection 自动协商 gzip），
> 重启电脑端 `start_online_gallery_service.ps1 -Restart` 即可，无需等 APK。

### 用户能直接感受到的体感

| 场景 | 之前 | 现在 |
| :-- | :-- | :-- |
| 点进「电脑在线相册」 | 长时间停在「正在连接电脑在线相册…」 | 状态栏只说「正在后台刷新…」，列表先到先渲染 |
| 杀进程冷启动再点进 | 同样的「正在连接」等待 | 本地快照先铺满屏幕，离线也能秒开 |
| 手机端总传输量 | 单次 2.75 MB | 单次 **420 KB（-85%）** |

### 改动内容

1. **服务端传输瘦身 + gzip**（`online_gallery_service.py`，所有客户端零改动即受益）
   - `/api/online/works` 与 `/api/online/recycle` 响应剥离 `searchBlob`（服务端关键词检索专用，41% 体积）与 `slotGuard`（诊断块，1.4% 体积），两端客户端均不解析
   - 按 `Accept-Encoding` 协商 `gzip`，实测 **2751.8 KB → 419.9 KB**；gzip 结果按 blake2b 内容摘要缓存（LRU 6 条），命中不再重复压缩
   - `/api/online/status` 新增 `wire` 健康块（`gzipCache` 命中率、`listOmitFields` 等），便于监控
2. **Android 本地快照秒开**
   - 新增 `OnlineListCache`：原样落盘服务端返回的全量列表 JSON（原子写、7 天保质期、解析失败自动清盘）
   - 仅「全量列表」请求落快照，带分类/关键词的子集**不**落快照（避免下次秒开看到残缺列表）
3. **Android 开机预热**（`primeOnlineWorksInBackground`，`onCreate` 即调）
   - 先读快照进内存，再后台静默拉最新列表 + 分类
   - 用户点进在线相册时大概率已经渲染好，**不再有阻塞感**
4. **Android `refreshOnlineWorks` 三点改造**
   - 分类与列表**两请求并行**（之前串行白白多一个网络往返）
   - 已有数据时状态栏只说「正在刷新…」，不再把「正在连接电脑在线相册…」摆在用户面前
   - 失败**不清屏**：有快照数据时只做软提示并保留列表，电脑关机时用户仍能看到上次内容
5. **列表/分类请求收紧超时**：连接 4 s / 读 12 s（原 15 s/15 s，电脑关机时最多白盯 30 秒）

### 自检（22/22 全绿，含还原-失败证明）

- `python -m unittest test_online_gallery_service` **22 项全绿**
- 包含还原-失败证明（第二十一节要求）：把 `slim_works_for_wire` 临时换回「不过滤」版本，端到端契约断言**会失败**，闸门有效
- Java 端 javalang 解析 3 个文件 OK
- 装机包 dex 内 `OnlineListCache` / `primeOnlineWorksInBackground` / `silentPrefetchOnlineWorks` / 「正在后台刷新」字符串均命中

### 兼容性

- **iOS 不需出新包**即可享受传输瘦身 + gzip 的服务端收益
- 旧 Android 版本也可享受服务端收益（自动协商 gzip，HttpURLConnection 透明解压）
- 本地快照机制是 Android-only 新增；iOS 后续若需要可参考 `OnlineListCache` 思路

---

## 服务端（无客户端改动）- 平台槽位守卫：拦住「标记齐全但正文是模板骨架」的作品

> **无需出新 APK**：改动全在 `scripts/online_gallery_service.py`，重启服务即生效。
> 手机端 `PlatformCopyParser` 的既有逻辑会自动消费净化后的载荷。

**现象**：384 套在线作品里，**9 套**（全部在 `已发送0次（抖音小红书可发）`）的「文案」其实是
**产线只落了骨架、没跑填充**的模板占位语。手机端每套会渲染 2 个可点击按钮，用户点「种草版」拿到的就是：

```
<<<DOUYIN_START>>>  抖音短平快口播脚本，痛点切入+亮点+留资号召        <<<DOUYIN_END>>>
<<<XHS_START>>>     小红书主标题 / [小红书种草正文，带两日详细行程排期…]  <<<XHS_END>>>
<<<XHS_2_START>>>   HR方案决策版大纲，包含方案名称、适用对象、预算参考…  <<<XHS_2_END>>>
```

**根因 —— 第二例「假闸门」**：`MIN_COPY_DISTRIBUTABLE` 的判定对象是**整段文案**（`copy_substance_len(copy_text) >= 30`），
而这批骨架整段实质 **107 字**，直接放行；然而手机端是按**单个平台槽位**独立出按钮的。
**闸门测的粒度（整段）与用户消费的粒度（单个槽位）不在同一层级** —— 与 `staleCode` 那次同源。
更讽刺的是：该守卫第 147 行注释明写它的目的正是「杜绝**标记齐全但正文全空**」，它被自己的靶子骗过去了。

**修复**：

- 新增 `MIN_PLATFORM_SUBSTANCE = 30` + `_PLACEHOLDER_SLOT_RE`（占位语特征）+ `sanitize_platform_copy()`：
  下发前按槽位剔除「**占位骨架** 或 **实质字数 < 30**」的块（**仅净化工下发的载荷，不动磁盘原始文件**）；
- `copyMissing` 口径升级：净化后已无真实槽位、或整段实质不足 30 字 → 判为缺失，
  手机端既有逻辑会整块置灰标红「⚠️ 文案缺失（空壳作品，不可分发）」；
- **按 span 删除而非按块重建**，原样保留 `<<<COPY_FORMAT:n>>>` 头部与 `<<<VERSION_START:名>>>` 等本函数不解析的块；
- `searchBlob` 仍用未净化原文 → 被剔除的作品**照样能被关键词搜到**，可检索性不因守卫而丢失；
- `/api/online/status` 新增 `slotGuard` 健康块（`scanWorksAffected` / `scanSlotsDropped` / `hint`），
  计数按**每轮扫描**重置；`slotsDropped > 0` 是**响铃**，表示文案骨架未填充、需回流产线重生成。

**实测效果（重启后线上全量 384 套，逐条对照）**：

| 项 | 结果 |
| :-- | :-- |
| 按钮集合发生变化的作品 | **10 套**（其中 9 套为真实变更，1 套为对照脚本读文件差异、服务端 `dropped=0` 未动） |
| 从「2 个占位按钮」→ 整块置灰 | **9 套**（即骨架作品，与 `/status` 的 `worksAffected` 对齐） |
| 真实作品被误伤 | **0 套**（`slotGuard.droppedCount = 0`，`copyText` 逐字节原样） |
| 混合作品（真 XHS + 占位 XHS_2） | 保留真实槽位、仅剔除占位槽位，**未整块置灰**（1 套） |

**顺手修掉「长期红灯」的既有测试漂移（16 项全绿）**：

- 基线 `HEAD` 为 **10 项 2 败**，且 2 败 **不是实现坏了，是用例还在断言已被替换掉的旧业务规则**：
  `test_two_uses_protection_rule` 断言「首次使用不移动、`remainingUses=1`」，
  而现行铁律是「**首次使用即物理移入 `_已发送1次（微信公众号可发）`**」，故 `remainingUses=0`、`moved=True`；
- 第二个失败是**用例互相污染**：上述用例把共享扫描根里的样例作品**真的挪走了**，
  按字母序后跑的 `test_works_search_and_filter` 于是搜不到作品而误报。已改为自带 `addCleanup` 复原；
- `_move_work_to_stage1` 对已在目标位置的目录是**幂等**的（返回「作品已位于…」），
  故第二次使用断言的是「**不得产生重复目录**」这一真正的不变量，而不是 `moved=False`；
- 结果：**10 项 2 败 → 16 项 0 败**。长期红的套件会训练人无视红色 —— 它本身就是一种坏闸门。

**新增测试（`TestPlatformSlotGuard`，6 项）**：骨架端到端判缺、真实文案零改动、混合只剔占位、
空槽位与零字节、**守卫必须接线进载荷（防「只声明不调用」型假闸门）**、剔除后仍可检索。
并附「**还原成错误实现**」证明：把 `sanitize_platform_copy` 还原为原样返回后，
3/3 条核心断言 **FAIL**（`copyMissing=False`、`droppedCount=0`、骨架槽位原样下发）—— 证明测试不是空转。

## Android 0.8.40 / iOS 0.8.17 - 在线回收站长期卡「正在读取…」根治 + 缩略图链路加固

> **版本说明**：Android 0.8.39（versionCode 150）已于 22:27 发布，但其构建**不含**客户端的
> 「缩略图失败重试一次」。为让更新机制能把该修复真正下发到手机，Android 升至
> **0.8.40 / versionCode 151**。iOS 本轮无客户端改动，保持 **0.8.17 / build 88**。

> 来源：手机端进入在线回收站长时间停在「正在读取电脑在线回收站…」，卡片迟迟不渲染；
> logcat 里 `OnlineGalleryClient: loadThumbnail failed ... timeout` 刷屏。

**真凶（服务端，物理铁证）**：电脑端服务进程跑的是**旧代码**（进程启动于 06:58，脚本最后修改于 14:44），
`thumb=1` 被静默忽略并回落成**原图**。实测同一张图 `thumb=0` 与 `thumb=1` 返回字节**逐字节相同**：

| 项 | 修复前 | 修复后 |
| :-- | :-- | :-- |
| 单张「缩略图」体积 | 2,678.7 KB（原图 PNG） | **37.1 KB**（320×320 JPEG） |
| 400 张总流量 | ≈ 1.0 GB | **12.1 MB** |
| 400 张总耗时（并发 8） | 10.79 s | **0.53 s** |
| P95 时延 | 0.164 s | **0.021 s** |
| 吞吐 | 37 张/s | **754 张/s** |

手机端每进一次在线回收站要为几百张卡片拉 GB 级原图，4 线程 + 8s 超时 → 大面积超时 + 原图解码 GC 风暴 → UI 冻结。

- **服务端（`online_gallery_service.py`）**：
  - 修复「**只声明从未使用**」的缩略图内存缓存（`THUMB_CACHE` 死代码），改为带 LRU 淘汰的真实缓存，
    并新增**同图并发生成单飞锁**，避免几十个请求同时跑 PIL；
  - 缩略图链路改为「内存 → 磁盘 → PIL 生成」三级，并新增 `THUMB_STATS` 命中计数；
  - **杜绝静默降级**：Pillow 缺失或生成失败时打印明确日志，并在响应头下发 `X-Thumb: fallback`，
    客户端可观测、运维可诊断；
  - `/api/online/status` 新增 `thumbnail` 健康块（`ok` / `pil` / `pilVersion` / 缓存目录与条数 / 命中统计 / `hint`），
    一条 `curl` 即可判断缩略图链路是否真的生效；
  - **补齐 iOS 旧契约**：`/api/online/image` 此前只认 `id`+`file`，iOS 一直用 `?path=` → **HTTP 400，图片全拉不到**。
    现支持 `path` 的三种形态（绝对路径 / 相对成品库路径 / 裸文件名经索引解析），并做**目录穿越防护**
    （越界路径一律 404）。
- **Android（`OnlineGalleryClient.java`）**：
  - 缩略图改用**独立 8 线程池**，不再与列表 / 分类 / 操作请求抢同一个 4 线程池；
  - 新增缩略图**磁盘缓存**（`online_thumbs`，二次进入在线列表几乎零流量），仅缓存体积合理的缩略图，
    不把降级原图写进缓存；
  - 新增**在途请求去重**：同一 `(workId, fileName)` 并发只发一次网络请求，结果广播给全部等待者；
  - 按目标边长（384px）**降采样解码**，服务端降级发原图时也不会打爆内存；
  - 新增**失败重试一次**（延迟 900ms）：冷缓存时服务端要现场跑 PIL 生成缩略图，几 MB 的大图在并发下
    可能超过 8s 读超时——本质是「客户端先放弃、服务端其实还在生成」，重试一次基本命中缓存。
    （真机实测：一次进页 231 次取图里曾出现 7 次此类超时，集中在两套 3–4 MB 大图作品上）
- **Android（`MainActivity.java`）**：
  - 在线列表缩略图改为**整页调度**：旧实现每张卡片前 4 张立刻发请求（382 作品 → 1500+ 请求同时压入线程池），
    现改为整页**首发预算 18 张**，其余入队按 260ms/6 张的节拍渐进放行 → UI 先出骨架再补图。
- **范围**：未改动任何在线回收站按钮结构、数据字段与文案；纯性能与可靠性加固。
- **防复发（代码新鲜度自检）**：本次真凶是「进程跑着旧代码」，所以补了两道闸：
  - `/api/online/status` 新增 `code` 块（`startedAt` / `scriptShaRunning` / `scriptShaOnDisk` /
    `scriptMtime` / `staleCode` / `hint`）——`staleCode=true` 时直接给出「请重启在线相册服务」的提示；
  - 开机自启脚本 `DeviceShareHub-OnlineGallery.vbs` 由「直连 pythonw」改为「调用启动器 `-Restart`」——
    旧写法在已有进程占着 45835 时仍会再起一个，两个进程并存正是静默事故的温床。
    （该文件在系统启动目录，不入库；原文件已备份到交付工作区。）
  - ⚠️ **该自检的初版实现是无效的，已二次修复（教训）**：初版写的是
    `SCRIPT_MTIME = os.path.getmtime(SCRIPT_PATH)`（导入时取一次快照）
    再去比 `SCRIPT_MTIME > PROCESS_STARTED_AT`——而脚本肯定早于进程存在，
    这个条件**在启动瞬间必然不成立**，`staleCode` 恒为 `False`。
    也就是说，这道"防复发闸门"本身是一道**安静失效的假闸门**，给的是虚假安全感。
    现改为「启动时的脚本内容 SHA」 vs 「实时读盘的脚本内容 SHA」做对比：
    内容不一致 ⇒ 磁盘上的代码已不是正在跑的那份 ⇒ `staleCode=true`。
    用内容哈希而非 mtime，mtime 会被 checkout / 复制 / 时区干扰，内容哈希不会。
    并补了**真实场景回归测试**（`TestCodeFreshness`，4 项）：测试必须**真的去改磁盘文件**再断言，
    否则又会漏掉——已用「还原成旧实现」的副本验证过该测试确实会 FAIL 并抓出此 bug。
- **服务端（缩略图磁盘缓存无上限）**：磁盘缓存 key 是「图片路径 + mtime」，图片一改就生成新条目、
  旧条目永不失效，而此前只有内存 LRU 有 500 条上限，磁盘缓存没有任何上限
  （现实体量 890 个文件 / 26.0 MB，图库长到万张级会累积到约 300 MB 且不自动回收）。
  现加 `MAX_DISK_ENTRIES = 2000` 上限，超限时按 mtime 删最旧的一批、只保留 90%；
  **低频触发**（每 200 次写盘才真扫一次目录，且只在超限时才排序）⇒ 不在取图热路径上引入抖动。
  `/api/online/status` 的 `thumbnail` 块新增 `diskCacheLimit`，`stats` 新增 `diskEvicted`。
- **iOS 版本号单一源修复（本轮 CI 抓出的真实缺陷）**：
  iOS 产物在 `ios/project.yml` 里有**两处**版本声明 —— `settings.base` 的 `MARKETING_VERSION` / `CURRENT_PROJECT_VERSION`
  与 `info.properties` 里**硬编码**的 `CFBundleShortVersionString` / `CFBundleVersion`。
  升版本只改前者时，xcodegen 会用后者覆盖生成的 Info.plist，打出的 IPA 版本与 CI 断言不一致
  → `Package AltStore IPA` 步骤断言失败、iOS 产物发不出去（而 android-build 是绿的，极易误判成「iOS 环境抖动」）。
  现改为引用构建设置（`"$(MARKETING_VERSION)"` / `"$(CURRENT_PROJECT_VERSION)"`），版本号回到**单一源**，
  这类「改一处忘一处」的失败从此不可能再发生。
- **CI 验证结论（本轮）**：run `35515813427`（源码提交 `95e5d47`）——
  `android-build` ✅ / `ios-altstore-build` ✅ / `windows-portable` ✅ / `publish-gallery-updates` ✅，
  仅 `remote-relay-check` ❌（长期已知红点，与本次改动无关）。
  iOS 版本单一源修复**验证通过**：`album-iOS-v0.8.17-altstore.ipa`（21.3 MB）已随 `v0.8.39` release 正常发布；
  线上 `latest.json` 已刷新为 Android `0.8.39` / versionCode `150`、iOS `0.8.17` / build `88`。
- **对照基线**：服务端自带单测 9 项中 2 项失败（`test_two_uses_protection_rule` / `test_works_search_and_filter`），
  已用 `git archive HEAD` 取原版测试确认**同为失败**，属历史遗留，与本次改动无关。
  新增的 `TestCodeFreshness` 4 项全绿。

## Android 0.8.38 / iOS 0.8.16 - 在线卡片副标文案去掉「真源」二字

> 来源：手机端在线相册卡片副标显示「8 张图片 · 电脑真源」，用户反馈「电脑真源」看着别扭，电脑就电脑。

- **Android**（`MainActivity.java`）：
  - 在线作品卡片副标 `N 张图片 · 电脑真源` → `N 张图片 · 电脑`（两处渲染器同步）；
  - 原图拉取状态文案 `准备连接电脑真源拉取 N 张原图…` → `准备连接电脑拉取 N 张原图…`。
- **iOS**（`OnlineRecycleView.swift`）：
  - 列表分组头 `已使用（N）· 电脑在线真源` → `已使用（N）· 电脑`；
  - 单元格副标 `💻 电脑真源 · N 张图片` → `💻 电脑 · N 张图片`。
- **范围**：纯文案，未触碰任何业务逻辑、按钮结构与数据字段。

## Android 0.8.37 / iOS 0.8.15 - 真机复现并修复「切换来源模式后刷新作品」FATAL 崩溃

> 来源：0.8.36 装机到红米13（23124RN87C）后，用 adb 真机端到端验证时在 logcat 抓到 FATAL 异常。

- **崩溃现象**：切换来源模式（电脑在线 ↔ 手机本地）后刷新作品，App 直接挂掉：
  ```
  FATAL EXCEPTION: main
  java.util.concurrent.RejectedExecutionException:
    Task ...MainActivity$$ExternalSyntheticLambda47 rejected from
    ThreadPoolExecutor@... [Terminated, pool size = 0, active threads = 0]
      at com.zwm.gallery.MainActivity.refreshWorks(MainActivity.java:697)
      at com.zwm.gallery.MainActivity.lambda$importSelectedTree$69(MainActivity.java:2056)
  ```
- **根因**：`onDestroy()` 里 `worker.shutdownNow()` 关掉线程池，但**已经排进主线程队列**的
  后台任务回调仍会执行 —— 典型是 `importSelectedTree` 扫完文件夹后在 `runOnUiThread` 里再调
  `refreshWorks()`，此时 `worker` 已终止，`worker.execute(...)` 在 UI 线程抛
  `RejectedExecutionException`，无人接管 → FATAL。
- **修复**：新增 `submitToWorker(Runnable)` 兜底提交 —— 前置判断
  `isFinishing() || isDestroyed() || worker.isShutdown()`，并 catch `RejectedExecutionException`
  记一条 `worker_task_rejected` 诊断日志后静默丢弃（不再让 UI 线程崩）。
  MainActivity 里 **9 处 `worker.execute(...)` 全部改为 `submitToWorker(...)`**，
  覆盖刷新作品、恢复、重置、清空回收站、移动回收站、导入文件夹、备份清理等所有后台入口。
- **验证**：修复前 `logcat` 稳定复现；修复后同路径反复切换模式/进出回收站，`logcat` 无
  `FATAL` / `AndroidRuntime.*com.zwm.gallery` 记录（过滤必须锚定自己包名，国产 ROM 系统进程会刷噪音）。
- **版本号**：Android versionCode 148 / versionName 0.8.37；iOS CURRENT_PROJECT_VERSION 86 / MARKETING_VERSION 0.8.15。

## Android 0.8.36 / iOS 0.8.14 - 本地 ↔ 在线「按钮与回收站细节」强制 1:1 对等

> 规则来源：本地相册与在线相册必须一样的按钮数量 —— 不能「你有『备注并删除』我没有、你有回收站细节我没有」。

- **本地作品删除补齐「备注并删除」（两端）**：
  - 修复前：本地作品删除只有「取消 / 移到回收站」两选项，而在线作品早有「取消 / 备注并删除 / 删除」三选项；
  - 现在：本地与在线**同一条对话框形态**，先填垃圾原因再删除，备注随作品写入手机本地元数据。
- **备注落盘链路（两端新增）**：
  - Android：`WorkLibrary.moveToTrash(id, trashedAtMs, garbageRemark)` 写入 `.meta` 的 `garbageRemark`；
    `WorkEntry.garbageRemark` + `WorkEntry.isGarbage()` 读回；
  - iOS：`WorkState.garbageRemark`（Codable）；`WorkLibrary.moveWorkToTrash(_:remark:)` 落盘；`TrashItem.garbageRemark` + `isGarbage` 读回；
  - 语义与在线版 `quality_tag.json` 的垃圾备注**逐字对齐**。
- **本地回收站补齐与在线回收站同规格的条目操作（3 项对 3 项）**：
  - 修复前：本地回收站条目只有「恢复」，在线回收站条目有「恢复 / 删除(或备注) / 复制路径」；
  - 现在：**本地回收站条目 = 恢复（点行/按钮）+ 备注 + 复制路径**，与在线回收站条目操作数严格一致；
  - 新增 `WorkLibrary.updateTrashRemark(...)`（两端）：本地回收站可直接补写/改写垃圾备注，传空串即清除标记；
  - 新增本地回收站条目的「复制路径」：复制**手机上**该作品（回收站内）文件夹的绝对路径。
- **「恢复」即撤销垃圾标记（与在线语义对齐）**：Android `WorkLibrary.restore` / `rollbackTrashMove`
  与 iOS `WorkLibrary.restore(_:)` 恢复时一并清除 `garbageRemark`。
- **iOS 在线回收站的返回按钮修复 + 入口与 Android 对齐**：
  - 修复前：在线回收站把「📱 本地回收站」放在 `navigationItem.leftBarButtonItem`，**顶掉了系统返回按钮**；
  - 现在：入口改为**列表底部按钮**（与 Android 页面底部同名入口同位置），系统返回按钮恢复可用。
- **本地回收站也有双 Tab（与在线回收站结构同构）**：
  - 修复前：在线回收站有「已使用 / 已标记垃圾」两枚 Tab 按钮，本地回收站一枚都没有（顶栏只有「清空」）；
  - 现在：本地回收站同样两枚 Tab —— **「已删除」/「已标记垃圾」**，判据与在线版垃圾标记同一套（垃圾备注是否为空）；
  - Android：`localTrashTabBar` + `localTrashDeletedTabButton` / `localTrashGarbageTabButton`，
    `selectLocalTrashTab` / `refreshLocalTrashTabStyles`，`renderWorksCards` 内按 Tab 过滤并刷新角标；
  - iOS：`TrashViewController` 挂 `UISegmentedControl`（沿用在线回收站的 `AppColors.groupedTableStyle` + 56pt header 方案），
    分区标题随 Tab 变为「📱 本地已删除 / 📱 本地已标记垃圾」；
  - 两个 Tab 的角标数字与各自列表 total 严格一致，不会出现「角标 N、列表 M」。
- **本地回收站条目亦展示垃圾备注**：已标记为垃圾样本的本地作品，卡片/行副标题直接显示
  `🗑️ 垃圾样本 / 备注：…`，与在线回收站垃圾 Tab 的展示形态一致。
- **版本号**：Android versionCode 147 / versionName 0.8.36；iOS CURRENT_PROJECT_VERSION 85 / MARKETING_VERSION 0.8.14。

## Android 0.8.34 / iOS 0.8.12 - 作品「复制路径」按钮 + iOS 在线相册发现修复

- **修复 iOS「读不到电脑在线相册」的根因（`LanDiscovery.swift`）**：
  - 根因：原实现把 `getifaddrs` 返回的**所有**非回环 IPv4 都拿去做 /24 单播扫描，
    其中包含蜂窝接口 `pdp_ip0`（运营商大内网 10.x / 172.x / 100.64.x）。
    手机同时开着 Wi-Fi 和蜂窝时候选地址翻倍到 500+ 个，而扫描总预算是 12 秒 ——
    一旦先扫到蜂窝那个 /24，预算是被 254 个不可达地址耗尽，**Wi-Fi 网段还没轮到**就跳出，
    `discover()` 返回 nil，表现就是「iPhone 读不到在线相册」。
  - 修复：按接口名只保留 `en*`（Wi-Fi / 以太网），剔除蜂窝 `pdp_ip*`、
    VPN/隧道 `utun*`/`ipsec*`、AirDrop P2P `awdl*`/`llw*`、网桥 `bridge*`；
    并按 192.168.x → 10.x → 172.16-31.x → 其它 排序，优先扫最可能的家庭/公司网段；
    扫描总预算 12s → 20s（单 /24 在 48 并发 + 1.6s 超时下约需 8~9s）。
  - 另记：iOS 侧 `applyBeaconUrl` 目前**没有任何调用点**，因此 `resolveBaseUrl()` 里
    「局域网信标地址」那一档在 iOS 上是死代码 —— iOS 完全依赖单播扫描。
    后续若要彻底稳定，需要让电脑端把信标**单播**发给 iPhone 的已知 IP
    （iOS 14 起收广播/组播需要 Apple 单独审批的 multicast 权限，AltStore 侧载拿不到）。
- **新增「复制路径」按钮，统一排在「删除」按钮之后**（顶栏顺序与卡片按钮顺序两端严格一致）：
  - **本地相册 / 本地回收站**：复制**手机上**该作品文件夹的绝对路径
    （Android 取 `WorkLibrary.WorkEntry.directory`，iOS 取 `WorkItem.folderURL.path`）；
  - **电脑在线相册**：复制**电脑成品库**中该作品文件夹的绝对路径
    （取服务端 `/api/online/works` 已下发的 `path` 字段，无需改后端）；
  - **在线回收站（已使用 / 已标记垃圾两个 Tab）**：同样复制电脑端文件夹路径。
- **每个作品路径独一无二**：路径含「已发送0次 / _已发送1次 / _垃圾作品」等阶段目录与作品文件夹名，
  可用于溯源、排查与人工核对。
- **iOS 交互对齐**：卡片上为「复制路径」按钮（紧跟「删除」）；在线回收站页为左滑动作，
  排在「删除 / 备注」之后。
- **路径缺失时明确提示**：复制空路径不再静默失败，Toast 提示「该作品没有可复制的文件夹路径」。
- **版本号**：Android versionCode 145 / versionName 0.8.34；iOS CURRENT_PROJECT_VERSION 83 / MARKETING_VERSION 0.8.12。

## Android 0.8.33 / iOS 0.8.11 - 在线回收站双 Tab（已使用 / 已标记垃圾）与垃圾备注

- **在线模式「回收站」错进本地回收站的 Bug 修复**：
  - 修复前：在线模式点顶栏「回收站」会走 `showTrash()`，读到的是**手机本地回收站**，电脑端「_已发送1次」与「_垃圾作品」两个阶段库在手机上完全不可见；
  - 现在：在线模式点「回收站」直接进入**在线回收站**，Android 用顶栏下方双 Tab 切换，iOS 用 `UISegmentedControl` 切换，两端功能一一对应。
- **双 Tab 与电脑端阶段库严格映射**：
  - `已使用` → 电脑端 `_已发送1次（微信公众号可发）`（点过平台按钮、useCount ≥ 1 的作品）；
  - `已标记垃圾` → 电脑端 `_垃圾作品（后续参考分析）`（手机端判定为垃圾的作品，永久保留、电脑端绝不自动清理）；
  - 两个 Tab 的角标数字取同一份 `counts`，与各自列表 `total` 严格一致，不会出现「角标 586、列表 546」这类对不上的情况。
- **「恢复」语义（两个 Tab 通用，按既定设计决策）**：
  - `已使用` Tab 的「恢复」= 移回「已发送0次（抖音小红书可发）」并把使用次数归零；
  - `已标记垃圾` Tab 的「恢复」= 移回「已发送0次」并**同时撤销垃圾标记**（摘除 `quality_tag.json` / `manifest.json` 的 garbage 块，恢复微信等全渠道可发）；
  - 恢复时优先读 `_portfolio_move_logs/delete_move_log_*.csv` 反查原路径，把嵌在「作品集_xxx[转]」里的作品**放回原作品集**，而不是抖到成品库根目录。
- **垃圾样本备注（可视化标注）**：
  - 垃圾 Tab 的作品卡片显示已有的 `garbageRemark`，并可现场补填/修改；
  - 走 `POST /api/online/remark-garbage`，同时写入 `quality_tag.json` 与 `manifest.json`。
- **本地回收站入口保留**：在线回收站页面底部（Android）/ 左上角（iOS）保留「📱 本地回收站」入口，避免在线模式再也进不去手机本地回收站。
- **iOS 与 Android 严格对齐**：顶栏按钮顺序不变（传送文件 → 来源模式 → 回收站 → 设置），进入在线回收站后右侧按钮统一为「刷新」，左滑动作与 Android 卡片按钮一一对应（已使用 Tab：删除；垃圾 Tab：备注）。
- **PC 服务端 `/api/online/reset-work` 重复归零代码合并**：原先 manifest 归零块被复制粘贴了两遍（各写一半字段），现合并为一份并补齐 `distribution.status = 待发手机`，避免扫描器读到非 0 次数。
- **回归测试**：`scripts/tests/test_online_recycle.py` 29 项断言全部通过（含合集恢复、缓存冷热对比、垃圾备注落盘回读、404 边界）。
- **版本号**：Android versionCode 144 / versionName 0.8.33；iOS CURRENT_PROJECT_VERSION 82 / MARKETING_VERSION 0.8.11。

## Android 0.8.23 - 中秋国庆时令专题置顶聚合、原画双阶段加载与单键动态同步分享

- **中秋与国庆节日时令专题置顶聚合（PC服务与客户端深度联动）**：
  - PC 服务端 `online_gallery_service.py`：智能扫描作品标题与文案，将“中秋”与“国庆/十一”作品独立提取为高优先级节日专题分类；在 `/api/online/categories` 中强制置顶：`【🌕 中秋】`（29套）与 `【🇨🇳 国庆】`（15套），彻底突破单一目的地限制，实现跨地域（西山岛、杭州、湖州、上海、通用等）节日笔记一键聚合；
  - 手机端 `MainActivity.java`：升级 `applyOnlineCategoryFilter`，自动剥离 Emoji 符号并穿透比对作品标题及 `copyText` 全文字段，点击顶部【🌕 中秋】或【🇨🇳 国庆】胶囊瞬间完成全量跨地域专题作品聚合呈现。
- **大图高清双阶段无缝加载（彻底告别模糊马赛克）**：
  - 服务端重写 `/api/online/image`：请求 `thumb=0` 时直接流式下发原始保真大图，绝不经过 Pillow 降采样；
  - 客户端双阶段渲染：点击卡片缩略图第 0 秒立即展示当前已缓存缩略图（零白屏等待），右上角显示 `⏳ 拉取原画中…`，后台异步拉取真实原图后平滑淡入替换，右上角变更为绿底 `✅ 100% 原画`，支持毛孔级清晰度全屏大图查看。
- **单键极速动态同步与无缝呼起分享（零手动搬运）**：
  - 修复 `ShareFileProvider.java` 中文/Emoji/空格文件夹被误报 `SecurityException` 拦截的致命 Bug，放行所有合规中文作品路径；
  - 点击卡片下方的绿色版本按钮（如【规避营销版】），手机端瞬间弹出液态微拟态动态进度条：`正在从电脑同步原图到手机… (x/y 张)`；
  - 原图全部下载落盘至手机私有缓存瞬间，文案自动复制入系统剪贴板，动态关闭进度弹窗并瞬间呼出原生系统分享面板（直达小红书/抖音发布），用户长按粘贴即可直接发布。
- **PC 服务 Windows 开机自启常驻后台**：
  - 落地启动脚本 `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\DeviceShareHub-OnlineGallery.vbs`，通过 `pythonw.exe` 静默守护运行，0 黑框、不随开发终端启闭中断，保持 45835 端口局域网常驻在线。
- **版本号**：Android versionCode 134 / versionName 0.8.23。


- **手机端电脑在线相册一键删除与两级二次弹窗确认**：
  - 手机端在线作品卡片装配危险红字拟态【删除】按钮 (`STYLE_DANGER_WHITE`)；
  - 点击后调出 AlertDialog 二次确认弹窗，动态根据作品状态精准区分文案：
    * 若 `useCount == 0`（未发布）：提示“该作品尚未发布。删除后将从电脑首发库移入「_垃圾作品（后续参考分析）」归档保存。确认删除？”；
    * 若 `useCount > 0`（已使用）：提示“该作品已使用 N 次。删除后将从电脑首发库物理移入「_已发送一次」归档。确认删除？”；
  - 用户确认后异步向 PC 发起 POST `/api/online/delete-work` 请求，根据返回结果实时 Toast 提示（如 `📦 已移入电脑「_已发送一次」` 或 `🗑️ 已移入电脑「垃圾作品库（供后续参考分析）」`），动态平滑移出卡片、更新顶部计数并自动重查刷新。
- **PC 端物理流转分流与审计追踪 (`online_gallery_service.py`)**：
  - 实现 POST `/api/online/delete-work`（兼容 `/api/online/delete`）：
    * 未使用作品：安全原子物理移动 (`shutil.move`) 至 `_垃圾作品（后续参考分析）`，供后续参考分析；
    * 已使用作品：安全原子物理移动 (`shutil.move`) 至 `_已发送1次（微信公众号可发）`；
    * 目标目录自动判别与创建，如遇同名文件夹自动附带时间戳规避覆盖冲突；
    * 审计日志：在 `_portfolio_move_logs/delete_move_log_YYYYMM.csv` 实时追加精确记录（时间、设备名、作品ID、原路径、目标路径、原使用次数、动作类型）；
    * 移动完成后即时触发 PC 端内存缓存重扫，保证两端状态绝对同频。
- **本地目录结构规范与扫描器规则双重封死**：
  - 本地作品库目录 `已发送1次（微信公众号可发）` 正式重命名为带下划线前缀的 `_已发送1次（微信公众号可发）`；
  - PC 服务扫描逻辑全面加固：所有带下划线前缀 `_` 的文件夹（以及 `IGNORED_NAMES` 中的黑名单项）在任何层级均被 100% 物理跳过，严禁流转后的作品回流进首发活跃池。
- **版本号**：Android versionCode 132 / versionName 0.8.21。

## Android 0.8.20 - 手机相册界面深度净化、去机器化标题与PC在线首发严格锁死

- **彻底消除阶段分类与重复分组（PC服务与客户端双保险）**：
  - PC 端 `online_gallery_service.py`：扫描范围彻底锁死为「已发送0次（抖音小红书可发）」与根目录直出合法成品，严格物理隔离「已发送1次」与「已发送2次」；`/api/online/categories` 彻底剔除“待首发”、“已发1次”、“已发2次”，仅返回纯净目的地（上海、杭州、千岛湖、莫干山、安吉等），总数精准锁定为 331 套首发成品；
  - 手机端 `MainActivity.java`：在 `updateOnlineCategoryCounts` 中增加端侧硬拦截，强制忽略“待首发”与“已发”等阶段名，顶部分类栏仅保留单个首位【全部 331】+ 纯净目的地胶囊，绝无重复“全部”。
- **卡片标题去机器化与自然方案名直显**：
  - 前后端双重递归剥离 `\d{8}_\d{6}` 时间戳、`网页CDP-`、`Codex-`、`CodexAPI-`、`COPY_FORMAT_x` 等机器流水线前缀与残留标记；
  - 卡片主标题清爽直显人类可读的核心方案名称（如【🔥秋天的第一场团建，员工直呼d】、【阳澄湖秋日2天1夜团建🦀稻田农庄抓蟹吃蟹】）；
  - 时间戳优雅收纳至卡片副标（如 `8 张图片 · 电脑真源 · 09-17 15:29`），标题单行截断采用标准省略号，信息主次分明。
- **在线模式界面纯净度与交互优化**：
  - 电脑在线模式下自动隐藏左侧本地“文件浏览”绿色文件夹图标 📁，避免用户困惑；
  - 缩略图横向首屏预载从 3 张提升至 4 张，滑动 20dp 即触发后续加载，彻底根除横向滑动露灰块；
  - 实装 `PREF_IS_ONLINE_MODE` 模式持久化，冷启动无感直接进入电脑在线相册，无需用户每次重新手动切换。
  - 底栏文案彻底清除“两次使用保护”等废弃字样，替换为自然清晰的交互指引。
- **版本号**：Android versionCode 131 / versionName 0.8.20。

## Android 0.8.18 - 在线与本地三版本文案按钮全面统一与PC服务无窗静默守护

- **文案三版本按钮全面规整统一（enrichPlatformSuite）**：
  - 彻底解决旧作品单文案时卡片只展示单个【发布】按钮的缺陷，将旧版单文案统一归并为【种草版】；
  - 无论本地模式还是电脑在线模式，全部卡片统一渲染标准三版本：`[ 规避营销版 ]` (排第1)、`[ 种草版 ]` (排第2)、`[ 大纲方案版 ]` (排第3)；已用作品动态追加 `[ 重置 ]`，两端体验 100% 对齐。
- **PC 在线相册服务无窗静默守护与刷屏消除**：
  - 重写 `OnlineGalleryHandler.log_message`，彻底静默所有图片缩略图高频拉取请求日志，杜绝控制台刷屏；
  - 移除“两次使用保护机制”等历史陈旧日志，仅保留纯净首发保障；
  - 启动脚本 `start_online_gallery_service.ps1` 升级为 `pythonw.exe` 无窗静默守护，彻底消除桌面黑框弹窗。
- **版本号**：Android versionCode 129 / versionName 0.8.18。


- **顶部常驻即时搜索栏（Search Bar）**：
  - 在相册顶部冻结区无缝嵌入圆角胶囊搜索框（38dp），白底带淡灰微边框，左侧放大镜矢量图标，中间即时输入框，右侧动态清空叉号按钮（`✕`）；
  - 支持按**目的地/文件夹名**（如“安吉”、“莫干山”、“团建游戏”）与**作品标题关键字**（如“慢下来”、“温泉”、“秋季”）双向即时过滤；
  - 支持空格多关键词交集筛选（如“安吉 温泉”同时匹配对应文件夹与标题）；
  - 大小写不敏感，首尾空格自动修剪。
- **跨文件夹搜索平滑回退与交互保护**：
  - 若在特定分类标签下（如“安吉”）搜索了其他文件夹的内容（如“莫干山”），系统自动平滑切回“全部”分类展示，杜绝用户陷入由于分类标签限制导致空白屏幕的困惑；
  - 搜索结果为 0 时提供大白话友好空态提示（`未找到匹配「...」的作品\n请尝试搜索其他标题或文件夹关键字`）；
  - 手机手势/物理返回键（Back）：有搜索词时优先一键清空搜索框并收起软键盘；
  - 滚动列表时自动收起软键盘防遮挡；
  - 文件浏览与回收站模式自动隐藏搜索栏。
- **版本号**：Android versionCode 125 / versionName 0.8.14。

## Android 0.8.13 - 待机300%发烫根除与按需双锁保活

- **待机 300% CPU 发烫递归死循环彻底根治**：
  - 查明并切断 `publishWorkInventory` -> `requestImmediateBeacon` -> `ACTION_REFRESH_STATUS` -> `onStartCommand` -> `runCleanup` 每秒数百次的死循环链路；
  - 剥离高频启动清理与状态去重，待机 CPU 从 257%~300% 暴跌至 0.0% ~ 1.0%，彻底消除发烫与电量消耗。
- **按需动态双锁保活机制**：
  - 动态申请 `PARTIAL_WAKE_LOCK` 与 `WIFI_MODE_FULL_HIGH_PERF`，传输时全速并发，结束即刻安全释放；
  - 实现黑屏、锁屏与休眠状态下纯 Wi-Fi 毫秒级稳定接收与解包落盘。
- **版本号**：Android versionCode 124 / versionName 0.8.13。

## Android 0.8.12 / iPhone 0.8.5 - 已用作品临时置顶复盘与卡片【重置】误触回滚

- **已发作品临时浮动置顶（Floating Top Retention）**：
  - 解决用户从 20+ 套作品中挑选发布某篇后，因卡片变灰沉底需要滑到很深处才能复盘的痛点；
  - 凡 `shareCount > 0` 的作品自动浮动置顶至列表顶部，卡片标题附加 `📌 ` 醒目标记；多套已用作品按最近使用时间倒序排列（最新使用的置于最前），未发作品维持自然名称升序。
- **卡片新增【重置】状态按钮（Reset Share Action）**：
  - 在已分享卡片的【删除】按钮左侧动态显示深灰拟态【重置】按钮；
  - 点击后弹窗二次确认防误触，确认后立即清空分享记录（`shareCount = 0`）、解除变灰恢复未发初始状态、取消 1 小时自动删除排期，并从置顶区自动归位回到普通列表；完美解决误触点击或改期明天再发的诉求。
- **双端架构完全对称对齐**：
  - Android：`WorkLibrary.java` 新增 `resetShare(id)` 与浮动置顶排序，`MainActivity.java` 动态注入 `[重置]` 按钮与即时刷新；
  - iOS：`WorkLibrary.swift` 新增 `resetShare(work)` 与状态保存，`WorkScanner.swift` 实现浮动置顶与时间排序，`ContentView.swift` 动态注入 `[重置]` 按钮；
  - 版本号：Android versionCode 123 / versionName 0.8.12；iPhone build 76 / marketing version 0.8.5。

## Android 0.8.3 / iPhone 0.8.3 - 文案与会话元数据选择隔离（源码候选）

- 修复 Android ZIP、SAF 和隐藏目录扫描在同时存在 `会话追踪.txt` 与真实文案时，按自然排序误选会话元数据并复制到剪贴板的问题。
- 文案选择优先级统一为 `文案.txt` → `小红书文案.txt` → `抖音文案.txt` → 其他非元数据 TXT；`会话追踪.txt`、`生产记录.txt`、`质量报告.txt`、标签/元数据/日志类 TXT 不再作为文案。
- 只有会话元数据而没有真实文案的目录不再识别为作品；旧目录仍保留其他名称 TXT 的兼容兜底。
- iOS 递归扫描同步采用相同规则，避免双端行为不一致。
- Android versionCode 114 / versionName 0.8.3；iPhone build 74 / marketing version 0.8.3。已发布至 `gallery-updates` 的 `v0.8.3`；实体手机覆盖安装与点击发布验收仍待设备在线。

## Android 0.7.9 / iPhone 0.7.9 - 作品卡片操作按钮流式自适应折行与双端防挤压布局

- **操作按钮原生流式自适应折行（FlowLayout）**：
  - **Android**：淘汰原单行 `LinearLayout(HORIZONTAL)`，引入原生零依赖流式折行容器 `FlowLayout`；
  - 动态计算卡片可用宽度与按钮尺寸，当 3 个文案版本（`[规避营销版]`、`[种草版]`、`[大纲方案版]`）与 `[删除]` 按钮总宽超出单行时，`[删除]` 按钮（及多余按钮）**自动换行至第二行**；
  - 设置 `horizontalSpacing = dp(8)` 与 `verticalSpacing = dp(8)`，彻底解决在窄屏或较大字体下删除按钮被挤出可视区域的问题。
- **iOS 2行网格式自适应平衡布局**：
  - **iOS**：重构 `WorkCell` 底部按钮结构为垂直容器 `platformContainer`，包含双行水平 `UIStackView`；
  - 当按钮数 `<= 3` 时，单行等宽紧凑展示；
  - 当按钮数 `> 3`（3 平台文案 + 1 删除）时，自动采用 2×2 对称网格排布（第一行 `[规避营销版]` + `[种草版]`，第二行 `[大纲方案版]` + `[删除]`），每行按钮各占 50% 宽度，文字清晰不缩小，触控防误触。
- **版本号**：
  - Android versionCode 110 / versionName 0.7.9；iPhone build 70 / marketing version 0.7.9。

## Android 0.7.8 / iPhone 0.7.8 - 顶部动态文件夹合集 Tab 栏与自适应截断（双端对齐）

- **顶部分类 Tab 栏全面升级为动态文件夹合集**：
  - 彻底移除原先硬编码的固定分类按钮（`全部 / 精准流量 / 泛流量 / 未分类`）；
  - 顶部 Tab 栏完全根据相册内实际存放作品的**文件夹合集名称**动态生成；
  - 第一项固定为 `全部 (总数)`，后续项按作品包含的实际合集名动态呈现并附带对应作品数；
  - 点击对应合集 Tab 即时按合集归属过滤展示该合集下的作品；
  - 当选中的合集作品被清空或删除时，平滑回退至“全部”视图。
- **合集名称自适应 5 字符截断规则**：
  - 规则严格对齐：若合集名长度 `<= 5` 字符（如 `安吉站`），完整显示；超过 5 字符截取前 5 字并追加 `...`（如 `作品集_100` 显示为 `作品集_1...`）；
  - Android 与 iOS 双端 100% 对齐格式化算法与单元测试。
- **横向平滑滚动防挤压容器**：
  - Android：`categoryBar` 升级包裹进无滚动条平滑 `HorizontalScrollView`，按钮采用自适应内容宽度的圆角胶囊设计；
  - iOS：原静态 `UISegmentedControl` 重构为基于 `UIScrollView` + `UIStackView` 的胶囊按钮组，多文件夹合集横向平滑随手滑动，杜绝界面挤压变形。
- **合集数据源解析链路对齐**：
  - Android `WorkArchiveImporter` 导入时完整保留 `plan.directory` 顶级文件夹至 `sourceRelativePath`；
  - Android `DocumentTreeImporter` 递归扫描层级时透传并在作品元数据中记录真实相对路径；
  - `WorkEntry.getFolderName()` 与 iOS `WorkItem.folderName` 双端统一从相对路径中精准解析顶级合集文件夹名。
- **版本号**：
  - Android versionCode 109 / versionName 0.7.8；iPhone build 69 / marketing version 0.7.8。

## Android 0.7.7 / iPhone 0.7.7 - 文案按钮命名彻底统一与健壮并发导入（已正式发布）

- **文案按钮命名双端彻底统一**：
  - 3 文案作品（最新精准转化）：并列展示 `[规避营销版]`、`[种草版]`、`[大纲方案版]`、`[删除]`。
  - 2 文案作品（旧版双平台文案）：统一展示为 `[规避营销版]`、`[种草版]`、`[删除]`，彻底移除“发抖音 / 发小红书”字样。
  - 1 文案作品（泛流量、小游戏、攻略等单文案）：兜底展示为 `[发布]`、`[删除]`。
- **Android 底层稳定性与并发修复**：
  - `WorkLibrary.java` 引入全局静态类级锁 `IMPORT_LOCK`，彻底杜绝 SAF 目录变更监听与后台网络接收线程并发写入同一作品时的死锁与冲突。
  - 导入暂存目录由固定路径改为纳米时间戳（`.import-{id}-{nanoTime}`），消除同 ID 作品暂存清理碰撞。
  - `importWork` 实现幂等复用：若目标作品在活动库已存在且元数据有效，直接返回现有条目，不再抛出 `IOException("作品已存在")` 导致整批次 500 报错。
  - `OnlineService.java` 任务提交异常全链路强制复位 `state = "online"`，彻底杜绝接收卡死在 `receiving` 状态。
- **三端实机验证 100% 闭环**：
  - **红米 13**：ADB 实机覆盖安装 `v0.7.6/107`，132 套作品完整在线（94 精准 / 34 泛流量），实机截图确认小游戏单文案卡片已渲染为 `[发布]`。
  - **小米 15**：USB 连线即时自动静默升级 `v0.7.6`，实机弹窗确认“当前已经是最新版本 0.7.6”。
  - **iPhone 12**：云端完成 AltStore 打包后，通过 Sideloadly 守护进程与本地加密缓存自动签名通道经 USB 秒级刷入；`pymobiledevice3` 底层回读与实机运行均确认为 `Version 0.7.7 Build 68`，卡片按钮实机显示为 `[规避营销版]` 与 `[种草版]`。
- **版本与云端发布**：
  - Android versionCode 108 / versionName 0.7.7；iPhone build 68 / marketing version 0.7.7。
  - GitHub Actions run `33783200715` 编译打包通过；正式发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.7.7>。
  - 线上 `latest.json` 与 `altstore.json` 已全部同步指向 0.7.7。

## Android 0.6.62 / iPhone 0.6.45 / Windows V4.3.29 - 作品卡片直接预览与横排操作（已正式发布）

- 移除作品卡片上的“预览”按钮，缩略图本身可点击；点击第几张就从第几张进入全屏大图，并可继续切换图片。
- Android 与 iPhone 的作品卡片底部统一为横排“发抖音 / 发小红书 / 删除”，删除始终可见并在确认后移入回收站。
- Android 全屏预览改为真正铺满屏幕并保留“上一张 / 下一张 / 关闭”；iPhone 继续使用全屏分页预览并从点击的缩略图开始。
- Android versionCode 100 / versionName 0.6.62；iPhone build 64 / marketing version 0.6.45；Windows V4.3.29。
- GitHub Actions run `33036449234` 的三端构建、P2P/ACK 静态门禁、远程中继检查、线上验证和发布任务全部成功；正式发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.62>。
- `latest.json`、`altstore.json` 以及为兼容旧安装保留的 `latest-beta.json`、`altstore-beta.json` 已统一指向 Android 0.6.62/versionCode 100 和 iPhone 0.6.45/build 64。
- Android APK SHA-256：`b2bc21687d0a126d696ce66f33668564d57ce70127ff76652b428ba417f5b3aa`；iPhone IPA SHA-256：`cae9c6739bed206703c9669a97930f4955738b2fbc67f912acdf413a16677ca2`。
- 当前机器的 AltServer 与 Sideloadly 后台服务在运行，但没有识别到实体手机；签名续期、覆盖安装、真实 P2P/HTTPS 回退和自动补货仍不能用云端构建替代。

## Android 0.6.61 / iPhone 0.6.44 - 接收任务重试与回执修复（源码候选）

- 修复电脑提交阶段遇到超时/HTTP 500 后，手机提前删除任务，电脑下一次重试被误报“任务不存在”的问题。
- Android 保留提交失败的任务、文件和断点清单，等待同一任务 ID 重试；任务闲置超时后才清理。
- Android 与 iPhone 都保存最近 128 个已完成任务回执；重复查询、创建或提交同一任务只补发完成回执，不会重复导入作品。
- iPhone 增加 `GET /v2/tasks/{taskId}` 状态接口，电脑可以在提交前确认断点和已完成状态。
- Android versionCode 99 / versionName 0.6.61；iPhone build 63 / marketing version 0.6.44。尚未云端构建、发布或进行实体手机验收。

## Android 0.6.60 / iPhone 0.6.43 - 作品操作模块重排（源码候选）

- Android 与 iPhone 作品列表统一为单列全宽操作模块，不再把作品压成两列卡片。
- 每个模块显示缩小后的标题、顶部横向缩略图带和底部“预览 / 发抖音 / 发小红书”三个紧凑按钮；缩略图可横向查看全部图片。
- 保留原有预览、系统分享、平台点击计数、灰色已点击状态和作品库逻辑；本轮未改变传输协议与权限。
- Android versionCode 98 / versionName 0.6.60；iPhone build 62 / marketing version 0.6.43。尚未云端构建或发布。

## Android 0.6.59 / iPhone 0.6.42 - 统一正式入口与 iOS build 检测

- Android versionCode 97 / versionName 0.6.59；iPhone build 61 / marketing version 0.6.42。
- Android、iPhone、Windows 继续只使用同一个正式更新入口，不再区分稳定版和测试版。
- iOS 更新检查同时比较 marketing version 和 build；即使版本名不变，build 递增也会提示更新，避免云端已发布但手机显示“已经是最新版本”。

## Android 0.6.58 - 自动接收开关（统一正式入口）

- 设置页新增“自动接收”开关，默认开启，升级不会改变已有接收习惯。
- 关闭后同时拒绝局域网 HTTP、P2P 和远程中继的新内容；正在接收的临时任务会停止并清理，不会写入半成品。
- 设备仍保持在线发现、版本上报和本机查看能力；重新打开后恢复接收。
- `/v2/info` 增加 `autoReceiveEnabled` 状态字段，便于电脑端识别手机当前是否允许投送。
- versionCode 96 / versionName 0.6.58；Android、iPhone 和 Windows 统一读取正式更新入口。
## 修复候选：Android 0.6.57 - Android 10 Keystore 不阻断局域网在线

- 修复 Redmi Note 8 / Android 10 实测的 `Unknown purpose: 64`：旧款 OEM Keystore 不支持远程中继 ECDH 密钥用途时，不能再阻断 `deviceInfo()`。
- 局域网 UDP 发现和本地 HTTP 接收现在会正常上报；仅将可选 Cloudflare 中继标记为不可用，等后续设备支持时再启用，不影响同 Wi‑Fi 传输。
- versionCode 95 / versionName 0.6.57；已在目标 Redmi Note 8（Android 10）覆盖安装并实测闭环：工作台 UDP 发现成功、HTTP 45833 `/v2/info` 成功、状态 `online`、原作品库存 `2` 正常上报；该机仅 `relayEnabled=false`，不影响局域网传输。

## 修复候选：Android 0.6.56 - Note 8 局域网发现与接收服务自恢复

- Android 接收端持有 Wi-Fi 多播锁，兼容部分旧款小米系统对局域网发现包的省电过滤；停止服务时释放锁，不改变作品数据和传输协议。
- 发现广播在系统未返回接口广播地址时按 IPv4 网段补算广播地址，并保留 `255.255.255.255` 兜底。
- HTTP 接收线程和 UDP 发现线程分别记录运行状态；任一线程瞬时失败后，下一次前台刷新可以只恢复缺失线程，不再因总服务仍标记运行而永久离线。
- versionCode 94 / versionName 0.6.56；本地源码修复候选，尚未发布 Beta，需构建与 Redmi Note 8 真机回归后再发布。

## Beta：Android 0.6.55 - 断点接收提交容错

- 修复自动补发 ZIP 已上传完成、提交阶段却因 `trash/<id>/meta.properties` 残留目录返回 500 的问题；作品库现在会安全跳过确认已孤立的回收目录，不删除目录、不影响正常作品。
- 断点发送端在任务大小与 SHA-256 一致时复用接收端原文件名，避免重试生成新时间戳文件名导致“断点任务的文件名不匹配”。
- Android versionCode 93；由 GitHub Actions run `32803292676` 构建通过，真实红米 13 仍需安装 0.6.55 后用同一断点任务验收落库与自动补发。

## 0.6.54 / iPhone 0.6.41 - 2026-08-24（已发布 Beta）

- Android 接收端在最终 commit 失败后清理临时任务并恢复在线，避免卡在“接收中”导致电脑端永不重试。
- iPhone 预览页增加确认删除按钮，修复预览计数；长按图片进入多选时避免普通点击抢占。
- Device Share Hub run `32688671241` 的三端构建、中继 E2E 和发布校验全部通过；Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.54-beta.1>。
- 稳定版索引保持 Android 0.6.29 / iPhone 0.6.16；真实设备安装和自动补货仍需手机现场验收。

## Beta：Windows V4.3.29 / Android 0.6.53 / iPhone 0.6.40 - USB 失败自动降级

- USB 传送失败后会先清理临时目录，再自动继续走同一 Wi‑Fi、P2P 直传和 HTTPS 中继；用户不需要手动重发。用户主动取消时仍立即停止，不会偷偷改走另一条通道。
- 保留 USB 的事务性暂存与回滚，避免 USB 部分写入后产生重复作品；新增 USB 失败降级回归门禁。
- 三端版本提升为 Windows V4.3.29、Android 0.6.53/versionCode 91、iPhone 0.6.40/build 59；本轮需要由 GitHub Actions 云端构建并更新 Beta 索引。
- 真实 Android/iPhone 的 USB、同 Wi‑Fi、跨网 P2P、HTTPS 回退、作品库 ACK 和精准库存低于 5 自动补货仍必须现场验收。

## Beta：Windows V4.3.28 / Android 0.6.52 / iPhone 0.6.39 - 远程更新包与混合传输闭环

- 安卓 APK 更新包现在明确标记为 android-update；Cloudflare 中继、Windows 原生 P2P 和安卓接收端统一传递并校验该类型，只有 APK 完成签名/版本校验并写入更新缓存后才发送 ACK。
- Beta Windows 不再读取稳定版 latest.json，自动移动端更新改读 latest-beta.json；APK 不再走只复制文件的 USB 分支，避免误报“更新已送达”。
- iOS 明确拒绝安卓更新包，不会把 APK 当成普通作品导入；普通作品仍保持 USB、同 Wi-Fi、P2P 优先、HTTPS 中继兜底。
- 线上 Worker 已部署版本 `4feb3749-a8fd-4a20-a218-6cf5628b51fc`；真实线上 E2E 已覆盖健康检查、P2P 信令、普通作品 R2 闭环，以及 `android-update` P2P/收件箱/ACK 清理。
- Windows 直连 Wi-Fi 发生端口、连接或提交错误时，现在会清理未完成的局域网任务并自动尝试 P2P，再回退到 HTTPS 中继；不再因为“发现了 Wi-Fi”就放弃远程兜底。
- 本轮三端由 GitHub Actions 云端构建并发布 Beta；实体 Android/iPhone 的安装、P2P、HTTPS 回退和自动补货仍需现场验收。

## Beta：Windows V4.3.27 / Android 0.6.51 / iPhone 0.6.38 - 原生 P2P 数据面验收

- Windows 原生 libdatachannel 新增双 PeerConnection loopback：实际发送 256 KiB+137 字节二进制分片，接收端校验帧顺序和完整字节后回 ACK；云端 CTest 已通过并报告 100% tests passed。
- 修复 Windows P2P 发送端和接收端 DataChannel 生命周期：清理前阻断 SDP/ICE/状态回调，释放 PeerConnection；避免发送返回后回调触碰已释放状态。
- 本轮 Device Share Hub run `32601626368` 的 Android、iOS、Windows、remote-relay check 和线上 Worker E2E 全部通过；PR 分支验证完成，合并 main 后才会触发 Beta 发布索引。
- 真实 Android/iPhone 的 USB、同 Wi-Fi、跨网 P2P、HTTPS 回退、作品库落库/ACK、精准低于 5 自动补货仍需手机在线现场验收，不能用云端 loopback 代替真机证据。

## Beta：Windows V4.3.26 / Android 0.6.50 / iPhone 0.6.37 - HTTPS 代理与远程设备列表容错（已发布）

- Windows 远程中继新增可选 `ZWM_DEVICE_SHARE_RELAY_PROXY` 环境变量和 `%LOCALAPPDATA%\ZwmDeviceShareHub\relay-proxy.txt` 配置；只通过 HTTPS CONNECT 代理访问 Cloudflare，不降级到明文 HTTP。修复远程模块 User-Agent 仍写 V4.3.22 的版本不一致。
- 修复 Worker `/v1/devices` 遇到历史损坏成员记录时整页返回 500；现在记录告警并跳过损坏项，其他有效设备仍能继续在线和自动分发。
- 三端版本同步为 Android 0.6.50/versionCode 88、iPhone 0.6.37/build 56、Windows V4.3.26；Device Share Hub run `32596690436` 的三端构建、remote-relay check 和线上 Worker E2E 全部通过。Worker 最新部署版本为 `fb0ba8fb-6f15-46f3-b31d-00cbeba36c59`。
- Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.50-beta.1>；Android SHA-256：`f007889e30526059438df53d816e5a6d8f348b01371e1da74958a96fe3f19b64`；iPhone IPA SHA-256：`6cfaa0f7e7db5bf544cdbf172f663d06e9f6c0b06b1ffe59dae9568615dfe2e0`；Windows SHA-256：`b7319e0b72d049ea641fca5f944401b6c7fbdc2b8a104efb84128dfccd8c646`。
- Beta `latest-beta.json` 与 AltStore Beta 源已同步并复核；稳定 `latest.json` 保持 Android 0.6.29/versionCode 67、iPhone 0.6.16/build 35。三端包已同步到 `C:\Users\z\Desktop`，桌面中控当前运行 V4.3.26、TCP 45833/UDP 45834。真实手机 USB/Wi-Fi/P2P/HTTPS、落库、ACK 和自动补货仍待现场设备验收。

## Beta：Windows V4.3.25 / Android 0.6.49 / iPhone 0.6.36 - P2P 信令会话清理修复（已发布）

- 修复 Android/iPhone P2P 传输完成、失败或取消后只关闭 WebRTC PeerConnection、未释放 Cloudflare 信令会话的问题；现在会关闭信令会话，避免下一轮在线轮询重复接收旧会话并重新协商。
- 三端版本同步为 Android 0.6.49/versionCode 87、iPhone 0.6.36/build 55、Windows V4.3.25；Device Share Hub run `32594831524` 的 Android、iOS、Windows、remote-relay check 和线上 Worker E2E 全部通过。
- Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.49-beta.1>；Android SHA-256：`06fdbfa2ce1a55eccd00b958fe1723fbab4c798c74d39b3d0c7cd30959e0b515`；iPhone IPA SHA-256：`4687f0fa1163c428e06610ce10fc8edcb367530274288f6c9467b7f76e24edca`；Windows SHA-256：`50c3693612ccdf256d52f04b23bf9ae71a5aa3207b402e083128199a8e3724f0`。
- Beta `latest-beta.json` 与 AltStore Beta 源已同步并以 Raw URL 复核；稳定 `latest.json` 保持 Android 0.6.29/versionCode 67、iPhone 0.6.16/build 35。三端包已同步到 `C:\Users\z\Desktop`，桌面中控当前运行 V4.3.25、TCP 45833/UDP 45834。真实手机 USB/Wi-Fi/P2P/HTTPS、落库、ACK 和自动补货仍待现场设备验收。

## Beta：Windows V4.3.24 / Android 0.6.48 / iPhone 0.6.35 - iOS P2P ICE 与版本元数据修复（已发布）

- 修复 iOS P2P 信令轮询与 WebRTC 回调并发读写 ICE 候选队列的竞态；新增 P2P ICE、ACK 延迟刷新、会话回收、HTTPS 回退和库写入顺序静态门禁。
- 统一 iOS `MARKETING_VERSION`/`CURRENT_PROJECT_VERSION` 与 `Info.plist`：0.6.35/build 54；Android 为 0.6.48/versionCode 86；Windows 为 V4.3.24。
- Device Share Hub run `32593184579` 的 Windows、Android、iOS、remote-relay check 和线上 Worker E2E 全部通过；Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.48-beta.1>。
- Android SHA-256：`501f1bed085a1b37b13deb89a2bc5879b07a01c1ec42c6108a59bb49ce53d15d`；iPhone IPA SHA-256：`2ad5da8a18d7b62565812d6d9c81cdb164f204605354a4686c8db2244e06921b`；Windows SHA-256：`7f622d23ce8c66dfd80df4445549bbc758bae155ef99309d4d9d65bb71cd1776`。
- Beta `latest-beta.json` 和 AltStore Beta 源已同步；稳定 `latest.json` 保持 Android 0.6.29/versionCode 67、iPhone 0.6.16/build 35。真实手机 USB/Wi-Fi/P2P/HTTPS、落库、ACK 和自动补货仍待连接验收。

## Beta：Windows V4.3.23 / Android 0.6.47 / iPhone 0.6.34 - 可选测试版更新通道（已发布）

- Android 和 iPhone 设置新增“更新通道”：默认稳定版，切换到测试版后分别读取 `latest-beta.json` 和 `altstore-beta.json`，不会把 Beta 包推给稳定用户。
- Android 测试版更新会继续使用 HTTPS 下载、SHA-256 校验和系统安装确认；iPhone 会复制当前通道对应的 AltStore 源，仍由 AltStore/AltServer 完成签名更新。
- Device Share Hub run `32590760825` 的 Windows、Android、iOS、remote-relay check 和线上 Worker E2E 全部通过；Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.47-beta.1>。
- Android SHA-256：`ad3e248c6d988b9c832c4ed5a7b3272b7e13f62d7ad33769b37f76faffc9e465`；iPhone IPA SHA-256：`6e2e34a9ec46c4e013a6beeaefd2913d9c685c5674c6f06e47e12c0601e11a88`；Windows SHA-256：`0dcc312aadd7b883a79b0436e6a98f5dbe4ffeb8c14e5b21f14b0ff2b5d7d4cb`。
- Beta `latest-beta.json` 和 AltStore Beta 源已同步；稳定 `latest.json` 保持 Android 0.6.29/versionCode 67、iPhone 0.6.16/build 35。真实手机 USB/Wi-Fi/P2P/HTTPS、落库、ACK 和自动补货仍待连接验收。

## Beta：Windows V4.3.23 / Android 0.6.46 / iPhone 0.6.33 - 混合通道状态合并修复（已发布）

- 修复同一台手机同时被局域网探测和 Cloudflare 中继发现时，局域网记录会覆盖远程在线状态、凭证和库存的问题。
- 为 Wi‑Fi 路由保存独立的最近观察时间；远程心跳不再把旧 IP 伪装成当前 Wi‑Fi 路由，远程设备会正确进入 P2P 优先、HTTPS 中继兜底路径。
- 发送前只把 35 秒内真实观察到的 Wi‑Fi 当作直连；旧地址失效时不再卡在错误 Wi‑Fi 路径。新增源码回归门禁，并同步更新 Windows 网络 User-Agent。
- Device Share Hub run `32589239907` 的 Windows、Android、iOS、remote-relay check 和线上 Worker E2E 全部通过；Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.46-beta.3>。
- Windows SHA-256：`3a560cb55968173324b80c545ab7315e79f8625e3e1227dc339972ba70ff7b51`；Android SHA-256：`4278644080854a55380f4ad5c160935270fd7d04d316f925cccb58168745b955`；iPhone IPA SHA-256：`3d011d2331b70b6a3f023f1045814a41253202c71c0df36cac24012bd9efc5ba`。
- 三端包已同步到 `C:\Users\z\Desktop`；稳定 `latest.json` 和 AltStore Beta 源不切换，真实手机 USB/Wi-Fi/P2P/HTTPS、落库、ACK 和自动补货仍待连接验收。

## Beta：Windows V4.3.22 / Android 0.6.46 / iPhone 0.6.33 - 远程库存合并边界修复（已发布）

- 修复同一台手机同时被局域网和远程中继发现时，缺失的远程库存字段覆盖本地完整库存的问题；远程字段只有在实际携带值时才合并，精准自动补货不再因心跳缺字段偶发漏发。
- Device Share Hub run `32587368303` 的 Windows、Android、iOS、remote-relay check 和线上 Worker E2E 全部通过；Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.46-beta.2>。
- Windows SHA-256：`8888a99131fb7174a5d5730f5cf2a9cbcec1c9d570b9d920d76dbe9a58ac5da1`；Android/iPhone 沿用 Beta1 已核对的 SHA-256；稳定 `latest.json` 和 AltStore Beta 源不变，实体手机验收仍待连接。

## Beta：Windows V4.3.21 / Android 0.6.46 / iPhone 0.6.33 - 远程库存心跳与自动补货闭环（已发布）

- 修复远程中继只上报在线状态、不上报手机精准库存的问题；Android/iPhone 每 10 秒心跳同步总数、精准/泛/未分类库存和版本信息，Durable Object 校验后提供给 Windows。
- Windows 远程设备现在合并库存并统一进入 USB/Wi-Fi/远程三路可用判断；右键“发送到”、自动更新候选和精准流量低于阈值的自动补货都不再漏掉无局域网 IP 的远程手机在线设备。
- 旧手机没有分类库存字段时继续按“未知”处理，不会拿总作品数冒充精准流量；Device Share Hub run `32586026767` 的 Windows、Android、iOS、remote-relay check 和线上 Worker E2E 全部通过。
- Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.46-beta.1>；Android SHA-256：`30a0d3ca3376e00f1f6c3a0563e71804a7a80bd6aaddad34d2290fc8b27f902c`；iPhone IPA SHA-256：`d1953c1e8dc5b0ff6851d62c8eecbc3bba663b51341e01bffac8ace70b9e4f6f`；Windows SHA-256：`4429a9a7f9f295fa68989ab1d76b191638c651e01f2ac496f5aca79243524977`。
- 三端包已同步到 `C:\Users\z\Desktop`；AltStore Beta 源内容提交为 `4578bce603ea5476252f25bc8a74c2ef719e30b5`，稳定 `latest.json` 仍保持 Android 0.6.29/versionCode 67、iPhone 0.6.16/build 35；实体手机验收仍待连接。

## Beta：Windows V4.3.20 / Android 0.6.45 / iPhone 0.6.32 - 自动补货递归发现修复（已发布）

- 修复自动补货只扫描作品库第一层的问题；现在会递归发现实际生产目录下的 `作品集_xxx[转]` / `作品集_xxx【转】` 精准作品文件夹，仍不会拿泛流量目录替代精准库存。
- 新增源级回归门禁，要求自动补货使用递归扫描并保留精准标签判断；Device Share Hub run `32583765953` 的 Windows、Android、iOS、remote-relay check 和 live E2E 全部通过。
- Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.45-beta.3>；Android SHA-256：`e19f189b276a239059a5d884f5dd12129d61ef174cc848bd489922ed0ca05784`；iPhone IPA SHA-256：`302e9bd46d9dfd5fe558adec096891224681a97315465ed4cae167addc89bb04`；Windows SHA-256：`69305cec244bb37f928bba13cf86868cceb120a56fa191bf4693ff752ba2ef50`。
- 三端包已同步到 `C:\Users\z\Desktop`；稳定 `latest.json` 和 AltStore Beta 的 iOS 语义版本不变，真实手机验收仍待连接。

## Beta：Windows V4.3.19 / Android 0.6.45 / iPhone 0.6.32 - 自动分发默认配置修复（已发布）

- 新建或升级 Windows 内容数据库时，自动手机更新、精准流量自动补货和阈值 5 会自动写入默认值；用户明确关闭或修改阈值后不会被覆盖。
- 当前电脑数据库已同步为 `auto_mobile_update_enabled=1`、`auto_restock_enabled=1`、`auto_restock_threshold=5`，原数据库备份保存在临时目录；手机上线后会直接进入自动分发验收。
- Device Share Hub run `32581609531` 的 Windows、Android、iOS、remote-relay check 和 live E2E 全部通过；Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.45-beta.2>。
- Android SHA-256：`4e91dff5c7e926e8ba668c2322542d45584055345c6471c76ae09deb1ca06d2b`；iPhone IPA SHA-256：`19e1ab04cc83ac0f0df573c03c52dd6167a267d776af3408013f0b75cd01a52d`；Windows SHA-256：`bc570acacda62b490a3f73503d72fa3808e7e64d7111f19f20b7a00a2118c2f9`。
- 三端包已同步到 `C:\Users\z\Desktop`；AltStore Beta 源已指向 Beta 0.6.45 的 iOS 包，源提交 `83de151d181976cb72e7389790acfaa12cb2eec5`。稳定 `latest.json` 和 Android/iOS 稳定版本不变；实体手机回归仍待连接。

## Beta：Windows V4.3.18 / Android 0.6.45 / iPhone 0.6.32 - 2026-08-22

- 修复 Windows 手机自动更新在传输开始前就写入“已发送”状态、失败后永久不重试的问题；现在只在传输成功后写入已送达记录，失败会记录可重试状态。
- Android/iPhone 在线信标新增向后兼容的精准、泛、未分类库存尾字段；Windows 可在 /v2/info 暂时不可用时继续按精准流量判断自动补货。
- 新增自动更新重试和库存信标源级回归门禁；Device Share Hub run `32579462284` 的 Android、iOS、Windows、remote-relay check 和 live E2E 均通过。
- Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.45-beta.1>；Android SHA-256：`220ea5a469e37ee051840ecbe541705f9267888a3d8c55c6e14aaecc90102aa0`；iPhone IPA SHA-256：`21106f8ca543bfcb940dd15fa7fada8735e3a075a5364b5026acf9833ee569f8`；Windows SHA-256：`d2d02e0e1cf313cf8e42efd3aa4cd58a8a2af437e8f56eee39b8606081b74e35`。
- 三端云端包已同步到 `C:\Users\z\Desktop`；AltStore Beta 源已更新为 iOS 0.6.32/build 51，源提交 `a0591f1401365e4ae252882083ea9eda51082f8e`。稳定 `latest.json` 仍保持 Android 0.6.29 / versionCode 67、iPhone 0.6.16 / build 35；实体手机回归仍待连接。

## Beta：Windows V4.3.17 / Android 0.6.44 / iPhone 0.6.31 - 2026-08-22

- 修复 P2P 已写入作品库但 ACK 丢失后，Windows 回退 HTTPS 中继造成 Android 重复入库的问题；已导入的 transfer 现在只补发 ACK，不会再次下载或创建作品。
- Android 成功 ACK 后清除远程收件占位并清理重试缓存；iOS 重复 P2P 完成路径释放活动引擎。
- 版本递增为 Windows 4.3.17、Android versionCode 82 / versionName 0.6.44、iPhone 0.6.31/build 50；Device Share Hub run `32575362864`、Repository quality `32575362946`、Secret scan `32575362919` 和线上 Worker E2E job `97036844830` 全部通过。
- Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.44-beta.1>；Android SHA-256：`0fe499cf1040d12c28ba9ef8c5aa8e7f2d214475d6de7c88e985f27d4430381d`；iPhone IPA SHA-256：`1db6768df098beb2c8924d5b7fb0b923d81ff53678b840bc297787fe1cd25c92`；Windows SHA-256：`f89106a50bd4d73295a098e803382648680c3fbd90d642d70499a0c736a4af52`。
- 三端包已同步到 `C:\Users\z\Desktop`；AltStore Beta 源已更新为 iOS 0.6.31/build 50，源提交 `f46cca7fd98504ea4c195e89a75a6697a80d197a`。稳定 `latest.json` 仍保持 Android 0.6.29 / versionCode 67、iPhone 0.6.16 / build 35。

## Beta：Windows V4.3.16 / Android 0.6.43 / iPhone 0.6.30 - 2026-08-22

- 修复 Windows 远程中继任务在上传/提交失败后没有立即取消的问题；失败时清理 R2 临时对象和收件箱任务，避免孤立任务等待 TTL。
- 三端版本递增为 Windows 4.3.16、Android versionCode 81 / versionName 0.6.43、iPhone 0.6.30/build 49；Device Share Hub run 32571763937、Repository quality run 32571763918、Secret scan run 32571763916 全部通过，正式 Worker E2E job 97028121778 通过。
- Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.43-beta.1>；Android SHA-256：15131AC4163FDD0111B0BC9497868D50E1B82E8E8F5352BA1845501B4828FBF9；iPhone IPA SHA-256：5E8DE6EF4FA435D19B361B889B791B9B8DED80989AF4E6A7CA08DD15587214E5；Windows SHA-256：AE8893BFA3F2B2072CCCB44413848E9DFB341985702014B7A818320AFA912F11。
- 三端新云构建包已同步到 C:\Users\z\Desktop；AltStore Beta 源已更新为 iOS 0.6.30/build 49，源提交 6131dcf4faea6f39c0b49261b471f05079a1c3d6。稳定 latest.json 仍保持 Android 0.6.29 / versionCode 67、iPhone 0.6.16 / build 35。

## Beta：Windows V4.3.15 / Android 0.6.42 / iPhone 0.6.29 - 2026-08-22

- 修复 Android P2P ICE 候选入队与远端 Description 回调同时发生时的竞态；候选入队和排空现在由同一把锁保护，避免候选丢失后不必要地回退中继。
- 三端版本同步提升为 Windows 4.3.15、Android versionCode 80 / versionName 0.6.42、iPhone 0.6.29/build 48；GitHub Actions Device Share Hub run 32565416952、Repository quality run 32565417059、Secret scan run 32565416950 已通过。
- Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.42-beta.1>，AltStore Beta 源已更新；Android SHA-256：B53D470F0D30115CA493BF162F9E196F6277962B9E4EF00E712B6FA6DCBC6955；iPhone IPA SHA-256：716730F02C949338BB923FD28485F053D4856897D4795088EAE35496AE362017；Windows SHA-256：DD9E256A4A6B41C2084719E2B82CF5FB09858351827DD2BB3798DAD3D1A8784C。
- 三端云构建包已同步到 C:\Users\z\Desktop；稳定 latest.json 仍保持 Android 0.6.29 / versionCode 67、iPhone 0.6.16 / build 35。真实 Android/iPhone/Windows 设备验收仍待连接，未使用本地 Android Gradle、Xcode 或 Windows 构建替代证据。
- 工程门禁新增正式 Cloudflare Worker 线上 E2E；最新 run 32568228480 的 `remote-relay-live-e2e` job 97019921822 已验证中继控制面、P2P 信令、R2 临时对象和 ACK 删除，仍不替代实体手机跨网实传验收。
- 校正 `docs/REMOTE_PROTOCOL_V1.md` 的过期状态，明确当前是公开作品 `plain` 链路、三端 P2P 数据面已接入、Cloudflare 已部署，且真机跨网验收仍是未完成项。
- 新增云端隐私回归门禁：Android/iOS 构建前检查截图监听、悬浮窗、后台读剪切板和相册读取入口，APK 产物再检查已删除的高风险权限，防止旧功能回归。
- 修复 Windows 远程中继在任务已创建后上传/提交失败时未立即取消任务的问题；现在会清理 R2 临时对象、收件箱任务和本次失败的 transferId，避免孤立任务等待 TTL。

## Beta：Windows V4.3.14 / Android 0.6.41 / iPhone 0.6.28 - 2026-08-22

- 修复 Android P2P 引擎跨 WebRTC 回调、信令轮询、文件队列和超时线程读取状态时的可见性问题；peer、channel、finished 和远端描述状态现在使用 volatile，避免活连接被误判为超时或结束后继续清理。
- GitHub Actions Device Share Hub run 32562005856 已通过；Repository quality run 32562005857、Secret scan run 32562005864 已通过，remote-relay 测试 13/13 通过。
- Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.41-beta.1>，已包含 Android 0.6.41、iPhone 0.6.28 和 Windows 4.3.14 三端资产；AltStore Beta 源内容提交为 e58a7b76cb0ecb96b7de05e519f89acf6fc27b41。
- Android SHA-256：e9bd39eb83b1bdc516c4824fdb4a451cdad97dc31d741d16fc0a9f8de9989cb5；iPhone IPA SHA-256：b03f6fa4ba9830b88f059fc1a5fe41f07d4b24d8e852ec6049c7e77e4a28deed；Windows SHA-256：a65a325f248e397cba5eacc8057ebffe03227c8cdb3296720353d9d9c11b5bd0。
- 三端云构建包已同步到 C:\Users\z\Desktop；稳定 latest.json 仍保持 Android 0.6.29 / versionCode 67、iPhone 0.6.16 / build 35，没有把 Beta 推入稳定通道。
- 真实 Android/iPhone/Windows 设备当前仍未连接；云构建、协议测试和发布资产不能替代真机安全扫描、P2P 成功与 HTTPS 中继回退验收。

## Beta：Windows V4.3.13 / Android 0.6.40 / iPhone 0.6.27 - 2026-08-22

- 清除 Android Manifest 中遗留的 `READ_MEDIA_IMAGES` 与 `READ_MEDIA_VISUAL_USER_SELECTED`；手机端没有自动截图采集、截图观察器或悬浮窗功能，不再为这条旧链路声明相册读取权限。
- 保留 Android 10 隐藏作品兼容通道所需的旧存储权限声明与 SAF 文件夹授权；它只在用户主动选择作品文件夹后用于兼容导入，不读取系统剪切板或自动扫描截图。
- Windows、Android、iPhone 版本同步提升为 `4.3.13`、`versionCode=78` / `versionName=0.6.40`、`0.6.27/build 46`；GitHub Actions Device Share Hub run `32559885341`、Secret scan `32559885315`、Repository quality `32559885563` 全部通过。
- Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.40-beta.1>；Android SHA-256：`f14d708707c8d1ed5be3ae81e0873f644ec5d30d2496592439a6898cba2d6faa`；iPhone IPA SHA-256：`98d671107d6ad686870fcebdd1f64a0198960e14276cd532ac2b6baeabbbd61f`；Windows SHA-256：`994a20ecb0ef01f533bb99e71dfacf1d73886c019127e986ef5a54d48cbcff23`。
- 桌面包已同步到 `C:\Users\z\Desktop`；AltStore Beta 源已更新为 iOS `0.6.27/build 46`，内容提交 `d64b3df036109a52fa62b1fc997cb938419d9b6e`。稳定 `latest.json` 仍保持 Android `0.6.29` / versionCode `67`、iPhone `0.6.16` / build `35`。
- 真实 Android/iPhone/Windows 设备仍需连接后复测安装、权限列表、安全扫描、作品收发、P2P 和 HTTPS 中继回退；云构建和发布不替代真机业务验收。

## Beta：Windows V4.3.12 / Android 0.6.39 / iPhone 0.6.26 - 2026-08-22

- 修复 Android P2P 引擎在 PeerConnection 创建瞬间失败后仍被放进活动 map 的问题；现在启动即失败会被丢弃，下一轮收件轮询可以正常重试，不会卡成“已处理中”。
- Android 取消已结束的 P2P 引擎时安全忽略重复清理，不再因为已关闭的执行队列抛出异常；iOS 原有的启动失败保护保持一致。
- 版本号已提升为 Windows `4.3.12`、Android `versionCode=77` / `versionName=0.6.39`、iPhone `0.6.26/build 45`。
- GitHub Actions run `32558264352` 已完成 Android、iOS、Windows 和 remote-relay 检查；安全扫描 run `32558264343`、质量检查 run `32558264394` 通过。Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.39-beta.1>。
- Android SHA-256：`ff6153918f9c8ac7793e9ce7a0c1284ed20e63243a94c8780d106a41e0bd3f23`；iPhone IPA SHA-256：`189cd17b4904dd97b8fa750559fcb6eeabb018a3274c1367967c2534339b8506`；Windows SHA-256：`ea87a27b79198e091a09e927c0a3369bc919bfd3846ac38210bd284a4d28bb13`。
- 桌面包已同步到 `C:\Users\z\Desktop`；Beta iOS 更新源已更新为 0.6.26/build 45。稳定 `latest.json` 保持 Android `0.6.29` / versionCode `67`、iPhone `0.6.16` / build `35`，没有把 Beta 推入稳定通道。
- 真实 Android/iPhone/Windows 设备互传验收仍待连接设备，不把云构建、协议测试或 Release 发布当作真机业务通过。

## Beta：Windows V4.3.11 / Android 0.6.38 / iPhone 0.6.25 - 2026-08-22

- 修复 Android/iOS P2P 收件端在发送端没有建立 DataChannel 时可能长期等待的问题；现在建连超过 20 秒会主动失败并进入 HTTPS 中继回退。
- Android 不再在 WebRTC 回调线程执行文件写入和 SHA-256 校验，先复制数据帧，再交给串行传输队列处理，降低大文件传送卡死和回调阻塞风险。
- 版本号已提升为 Windows `4.3.11`、Android `versionCode=76` / `versionName=0.6.38`、iPhone `0.6.25/build 44`。
- GitHub Actions run `32556181728` 已完成 Android、iOS、Windows 和 remote-relay 检查；安全扫描 run `32556181727`、质量检查 run `32556181732` 通过。Beta 发布页为 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.38-beta.1>。
- Android SHA-256：`9558e76b1fac6ae5bea98219a86645f594d783e6e324f3a07cc141fe09f7a368`；iPhone IPA SHA-256：`14920197a1811a144be995be9eb8f082245a0cd1d54df0a7f0799aa76b5f12e2`；Windows SHA-256：`22353fd7631fe32730205e00646ae5f91546789a749e0471c4e0489ec0c2876e`。
- 桌面包已同步到 `C:\Users\z\Desktop`；Beta iOS 更新源已更新为 0.6.25/build 44。稳定 `latest.json` 保持 Android `0.6.29` / versionCode `67`、iPhone `0.6.16` / build `35`，没有把 Beta 推入稳定通道。
- 真实 Android/iPhone/Windows 设备互传验收仍待连接设备，不把云构建、协议测试或 Release 发布当作真机业务通过。

## Beta：Windows V4.3.10 / Android 0.6.37 / iPhone 0.6.24 - 2026-08-22

- 修复 Android/iOS P2P 接收端失败后只清本地引擎、没有立即关闭 Cloudflare 信令会话的问题；现在失败会异步关闭控制面会话，不阻塞 WebRTC 失败回调，避免等 2 分钟 TTL 才回收并让 HTTPS 回退更干净。
- 版本号已提升为 Windows `4.3.10`、Android `versionCode=75` / `versionName=0.6.37`、iPhone `0.6.24/build 43`。
- GitHub Actions run `32553627094` 已完成 Android、iOS、Windows、remote-relay、质量检查和安全检查；三端安装包已上传到 Beta 发布页 <https://github.com/zwmopen/gallery-updates/releases/tag/v0.6.37-beta.1>。
- Android SHA-256：`f13132b8311f333b07aba44d8527e644a16c474838f696f81d5a30721e2dc011`；iPhone IPA SHA-256：`44d768c2f401ba25e926bbec4b769094d4695a9732359fcfc986fd806bcdeb`；Windows SHA-256：`9eeefaf815fc841bfcf616029ece0c654e6278ba94a974690515a46186d71bf2`。
- 桌面包已同步到 `C:\Users\z\Desktop`；真实 Android/iPhone/Windows 设备互传验收仍待连接设备，不把云构建当作真机业务通过。

## Beta：Windows V4.3.9 / Android 0.6.36 / iPhone 0.6.23 - 2026-08-22

- 修复 P2P 成功 ACK 刚写入发送队列就关闭 DataChannel 的尾部竞态；移动端等待短暂刷新窗口后再关闭，避免电脑误判失败并重复走 HTTPS 中继。
- iPhone 成功导入后清理 P2P 临时缓存；Windows DataChannel 背压连续停滞 20 秒时主动失败，让既有 HTTPS 中继回退真正生效，不再无限卡住。
- 修复 Windows 在 P2P 会话已创建后发生文件校验、信令或传输异常时未关闭控制面会话的问题；现在所有异常路径都会先清理会话，再进入 HTTPS 中继回退，避免留下脏会话。
- Android `versionCode=74` / `versionName=0.6.36`；iPhone `0.6.23/build 42`；Windows `4.3.9`。同一次 GitHub Actions 三端云构建已通过，实体设备业务验收仍待连接手机。

## Beta：Windows V4.3.8 / Android 0.6.35 / iPhone 0.6.22 - 2026-08-22

- 把之前只有 SDP/ICE 信令的“P2P”补成真实 DataChannel 数据面：Windows 使用 libdatachannel，Android 使用 WebRTC SDK，iPhone 使用 WebRTC XCFramework。
- 传输顺序固定为 manifest → 48 KiB 二进制分片 → 完整性校验 → 作品库导入 → ACK；任何建连、断线或校验失败都会自动回退到现有 Cloudflare HTTPS 中继。
- P2P 信令仍只经过 Cloudflare，公开作品字节不进 Worker/R2；本阶段不增加应用层加密、截图、剪切板、悬浮窗或无障碍权限。
- Android `versionCode=73` / `versionName=0.6.35`；iPhone `0.6.22/build 41`；Windows `4.3.8`。必须以同一次 GitHub Actions 三端构建和实体手机业务验收作为交付边界。

## Beta：Windows V4.3.7 / Android 0.6.34 / iPhone 0.6.21 - 2026-08-21

- 补齐混合传输实际链路：Windows 首次发现手机时读取手机公钥，自动签发成员凭证并通过现有局域网下发；手机保存后每 10 秒登录 Cloudflare 中继并上报在线状态。
- Windows 原生面板新增远程中继发送兜底和远程设备在线轮询；USB/Wi-Fi 不可用时，自动创建普通公开任务、上传 R2、提交，手机写入作品库后 ACK 清理。
- 修复 Worker 路由要求工作区身份但移动端后续请求未带 `X-Workspace-Id` 的断链问题；Android/iOS 的心跳、收件箱、任务查询、对象下载和 ACK 全部补齐工作区头。
- 新增真实部署烟测 `remote-relay/scripts/cloudflare-e2e.mjs`，已实测健康检查、设备会话、在线心跳、R2 上传、提交、下载 SHA-256、ACK 与 R2 删除。
- Windows 原生面板 `4.3.7`；Android `versionName=0.6.34` / `versionCode=72`；iPhone `0.6.21` / build `40`。

## Beta：Android 0.6.33 / iPhone 0.6.20 - 2026-08-21

- 远程中继新增 `mode: plain` 普通公开作品传送：电脑上传普通 ZIP，手机按对象字节数与 SHA-256 校验后写入现有作品库，成功后才发送 ACK；失败不会 ACK，云端临时对象会继续保留等待重试或过期清理。
- Android 与 iPhone 都已接入远程对象流式下载、临时文件校验、作品库导入和 ACK；重复轮询与 ACK 失败恢复不会重复导入已确认的任务。
- 新增桌面发送脚本 `remote-relay/scripts/send-public-work.mjs`，支持作品文件夹自动打包或直接发送 ZIP。文件内容不做应用层加密；链路仍要求 HTTPS，认证凭证不写入仓库。
- Android `versionName=0.6.33` / `versionCode=71`；iPhone `0.6.20` / build `39`。
- 本地中继协议测试已覆盖“创建 → 上传 → 提交 → 收件箱 → 下载对象 → ACK 删除”。Cloudflare Worker、Durable Object 和 R2 已部署到 `zwm-device-share-relay.zwmrpg.workers.dev`；真实手机安装与异地网络实传仍需单独验收。
- Android 长按多选改为只更新已渲染列表，不再触发完整扫描；iOS 图片多选只刷新受影响的图片格，避免长按选择出现卡顿。

## Cloudflare 中继正式部署 - 2026-08-21

- Worker `zwm-device-share-relay` 已部署，Durable Object 使用 `WorkspaceRelay`，R2 暂存桶为 `zwm-device-share-relay`。
- Wrangler 实读部署版本已更新为 `b4fc48b0-9b3b-4e73-b828-d51abe59ba4c`，部署占比 100%；本机直连烟测受 DNS/连接异常影响，真实手机安装与异地网络实传仍需单独验收。
- 当前账号没有活动 Zone，暂使用 `workers.dev` 公网地址；本机网络对该域名的 DNS/连接异常只影响本机烟测，不改变 Cloudflare 部署状态。
- 混合传输当前是“局域网/USB 直传优先 + HTTPS 中继兜底”；WebRTC/QUIC 打洞仍是后续优化项，中继兜底已经接入 Windows 原生面板。

## Beta：Android 0.6.31 / iPhone 0.6.18 - 2026-08-21

- 在上一版远程身份、会话和心跳基础上，Android/iOS 开始轮询远程收件箱。
- 客户端只接受接收设备匹配、状态为 `ready`、对象序号不重复、密文大小与 SHA-256 格式有效的任务；过期、上传中、目标不匹配或字段损坏的任务会被忽略。
- 同一远程任务在客户端进程内去重，避免每 10 秒心跳重复触发；现有 USB/LAN V2 不变。
- 这一版仍未接入普通文件下载、作品库导入和 ACK，也未部署正式 Cloudflare 服务；后续已由 0.6.33 接续实现普通公开作品链路。
- Android `versionName=0.6.31` / `versionCode=69`；iPhone `0.6.18` / build `37`。

## Beta：Android 0.6.30 / iPhone 0.6.17 - 2026-08-21

- 这是高级远程传送第一阶段的可安装 Beta 测试包，不替换正式稳定版 `main`。
- 继续保留现有 USB、局域网 Wi-Fi、作品列表、精准流量/泛流量口径和隐私收口；本次增加远程中继控制面、设备身份、会话心跳和可续传任务基础。
- Android `versionName=0.6.30` / `versionCode=68`；iPhone `0.6.17` / build `36`。
- Beta 仍未完成真实跨网络收发验收，安装后重点测试启动、作品收发、更新检查和设备在线状态。

## 高级远程传送第一阶段（开发中）- 2026-08-21

- 远程中继任务状态增加对象级上传进度、已上传密文字节数和下一待传对象索引，客户端重启后可继续原任务。
- 同一任务对象重复上传时，服务端校验现有密文大小与哈希元数据后返回 `reused=true`，避免断线重试重复写入。
- Android 与 iOS 接收服务启动时各自在系统密钥存储生成远程签名/密钥协商用 P-256 密钥；私钥不进入日志、发现广播或网络请求。
- Android 与 iOS 新增 HTTPS 中继控制面客户端：用设备签名密钥完成挑战登录，使用短期 Bearer 会话发送在线心跳并读取收件箱/任务状态；收件箱为空和非法地址均有明确边界。
- Android 与 iOS 新增远程登记资料存储：只保存 HTTPS 地址、公开成员凭证和管理员签名；私钥继续留在 Keystore/Keychain，Bearer 会话令牌不落盘。
- Android 前台接收服务与 iOS 局域网接收服务已接入独立远程心跳调度器：未登记时不联网，登记后每 10 秒重新认证/发送心跳，失败只丢弃内存会话并等待下一轮重试。
- 修复远程地址边界：拒绝带路径、查询参数、片段或用户信息的地址，避免接口路径拼接错误；远程登录/心跳失败加入最长 5 分钟退避，并在凭证轮换时立即重新登录。
- 本阶段尚未发布手机包；三端设备凭证、在线会话和真正跨网络收发仍在后续开发与实机验收中。

## Android 0.6.29 / iPhone 0.6.16 更新闭环优化 - 2026-08-20

- Android 从后台回到前台且超过 6 小时未检查时，会静默检查并准备更新，不重复打扰用户。
- iPhone 检查到新版本时，可直接打开 AltStore，或复制更新源；不再把 AltStore 用户引导回旧的“连接电脑”提示。
- Android `0.6.29` / versionCode `67`；iPhone `0.6.16` / build `35`。

## Android 0.6.28 / iPhone 0.6.15 AltStore 自动更新源 - 2026-08-20

- iPhone AltStore 更新源已接入云端发布流水线：首次添加 `https://raw.githubusercontent.com/zwmopen/gallery-updates/main/altstore.json` 后，后续 IPA 发布会自动进入 AltStore 更新列表。Android `0.6.28` / versionCode `66`；iPhone `0.6.15` / build `34`。

## Android 0.6.27 / iPhone 0.6.14 分类名称统一 - 2026-08-20

- 手机端顶部分类按钮统一显示“精准流量”和“泛流量”；电脑端自动补货继续使用同一精准流量口径。
- 仅调整用户界面文案，内部 `conversion` 字段、`[转]`/`【转】` 目录识别和自动补货规则保持不变。
- Android `versionCode=65` / `versionName=0.6.27`；iPhone `0.6.14/build 33`。发布状态以云端构建、Release 和 `latest.json` 为准。

## Android 0.6.26 / iPhone 0.6.13 平台按钮即时状态 - 2026-08-20

- 点击“发抖音”或“发小红书”后，对应按钮立即变为灰色；灰色只表示该平台已经点击过，按钮仍可再次点击。
- Android 从分享页返回作品列表时重新读取已保存的分享次数；iOS 按抖音/小红书各自的点击次数恢复按钮状态，分享准备失败时回滚即时状态。
- 修正云端发布步骤，同时上传 Android APK 与 iOS IPA，并同步 `latest.json` 的两端版本，确保苹果端也能检测到本次更新。
- Android `versionCode=64` / `versionName=0.6.26`；iPhone `0.6.13/build 32`。云端 Actions、Release、`latest.json` 与真实手机安装仍分别核验。

## Android 0.6.25 / iPhone 0.6.12 按钮层级优化 - 2026-08-19

- 作品卡片内的“预览 / 发抖音 / 发小红书”改为纵向紧凑布局，按钮按内容自适应宽度，不再横向等分铺满。
- “预览”改为轻量描边按钮，两个平台入口保留绿色主按钮与分享次数无障碍说明；预览和分享行为不变。
- Android `versionCode=63` / `versionName=0.6.25`；iPhone `0.6.12/build 31`。发布状态以云端 Actions、Release、`latest.json` 和桌面包哈希为准。

## Android 0.6.24 / iPhone 0.6.11 隐私与作品预览收口 - 2026-08-18

- 两端删除自动截图采集、截图中转和自动读取/同步系统剪切板；iOS 删除 `ClipboardBridge`、接收接口和设置开关，Android 继续保留的复制动作都只在用户点击后发生。
- 作品卡片改为一行三个紧凑入口：“预览”“发抖音”“发小红书”，整行仍保持可读性和无障碍说明；平台计数保留在作品信息中。
- Android 作品预览增加“上一张/下一张”；iPhone 作品预览改为左右分页滑动，并显示当前张数。
- Android `versionCode=62` / `versionName=0.6.24`；iPhone `0.6.11/build 30`。本节记录的是云端交付候选，发布状态以 Actions、Release 和 `latest.json` 的一致性核验为准。

## Android 0.6.23 移除剪切板、截图与悬浮窗模块 - 2026-08-18

- 移除手机端共享剪切板、悬浮剪切板、截图监听、截图自动发送和截图中转整套功能；删除对应界面、后台观察器、接收器、HTTP `/v2/clipboard` 接口及中继任务路径。
- 删除 `SYSTEM_ALERT_WINDOW` 悬浮窗权限；普通文件/图片传输仍保留所需的媒体访问权限。用户主动点击“复制并分享”或“复制诊断信息”时的明确复制动作不受影响。
- 该版本移除了会触发系统隐私/风险提示的自动剪切板读取、系统剪切板写回、悬浮窗和截图监测行为；是否仍被厂商安全扫描提示需在真实设备安装后复测。
- Android `versionCode=61` / `versionName=0.6.23`；当前为本地构建候选，未自动发布或安装。

## iPhone 0.6.9 分类库存统一 - 2026-08-18

- iPhone `/v2/info` 新增 `workCounts`，上报精准流量、泛流量和未分类数量，与 Android/Windows 使用同一字段口径。
- Windows 自动补货改为只看精准流量（`conversion`）库存；字段缺失时不自动补发，不再用总数替代。
- iOS GitHub Actions 的 IPA 名称、Artifact 名称和包内版本校验改为从 `project.yml` 动态读取，不再被旧版 0.6.8/build 27 断言卡住。

## Android 0.6.22 手动下载入口 - 2026-08-17

- “设置 → 软件说明”增加可点击的 `gallery-updates` 发布页地址，方便网络受限或不想使用应用内更新时手动下载 APK。
- 点击只打开系统浏览器，不自动安装、不绕过 Android 安全确认；没有可用浏览器时给出明确提示。
- 发布页地址与应用内更新检查共用同一地址常量，避免维护时出现两个不同下载入口。

## Android 0.6.21 大文件断点续传候选 - 2026-08-14

- 修复电脑发送大文件中途断线后必然从头传的问题：电脑为同一内容复用稳定任务 ID，手机保留 `.receiving` 临时文件和任务清单。
- 新增 `GET /v2/tasks/{taskId}` 状态查询；重试前读取手机已收字节，通过 `X-File-Offset` 只发送剩余部分。
- 手机对已有字节和本次续传内容合并计算 SHA-256，完整校验通过后才提交；明确取消任务才会清理断点。
- 未升级的旧手机没有状态接口时仍兼容从头传输；不会把旧协议误判成已支持断点。
- 已通过 Android 单元测试、Python 传输技能单元测试和语法检查；当前 VIVO 仍需安装 0.6.21 后执行真实中断/续传验收。

## 文件传输第一批稳定性修复 - 2026-08-14

- `device-folder-transfer` 的设备发现不再逐个记录局域网超时；改为记录扫描数量、成功数、失败数，并将 Python 日志按大小滚动，避免单次无设备扫描把日志撑到几十 MB。
- Android 接收端会每分钟清理超过 5 分钟没有活动且尚未上传完整的中断任务，删除临时文件并恢复为可接收状态；已收齐文件的提交处理不会被维护任务打断。
- Windows USB 传送先使用临时名称写入，全部完成后再改成正式名称；USB 已开始写入但未完成时停止，不再盲目切换 Wi-Fi，避免半份文件和重复传输。
- 补充 USB 多项目提交回滚：改名阶段中途取消或失败时，已改成正式名称的项目也会按对象 ID 清理，避免留下半批正式文件；普通 Python 发送在 UDP 已找到设备时也跳过无意义的整段局域网扫描。
- Python LAN 发送增加“设备 + 文件名 + SHA-256”成功指纹账本和并发占用；同一文件第二次发送会在创建手机任务前拒绝，避免手机产生第二份接收目录。
- 本轮已通过 Python 传输技能单测（27 项）和 Python 语法检查；缓存的 Gradle 已启动，但因缺少 Android SDK 未进入安卓测试；Windows 原生编译与真机传输验收仍需补验。

## USB 一键复制脚本 - 2026-08-14

- 新增 `scripts/copy-usb-apk.ps1`：自动寻找电脑端最新 APK、筛选已授权 USB Android 手机，并复制到手机的 `Download` 文件夹。
- 复制前读取手机上的同名文件 SHA-256；相同就跳过。复制采用临时文件、传输后校验、最后改名，避免留下不完整文件。
- 桌面提供 `相册_USB一键复制.cmd` 双击入口；脚本只复制文件，不调用 `adb install`，不修改手机应用版本和数据；多台手机时要求明确选择，避免误传。

## Windows V4.3.6 / Android 0.6.20 双通道更新候选 - 2026-08-14

- 手机启动和刷新作品库后，通过在线信标与 `/v2/info` 上报版本、版本码、总作品数、分类库存和更新能力。
- Windows 设备卡显示手机版本及精准/泛库存；版本信息缺失时不自动推送更新包。
- Windows 发送带版本号的 APK 后自动保存本地缓存；手机上线且版本较低时，自动复用现有 LAN V2 更新包投送链。
- 源码推送后由 GitHub Actions 云端构建并生成版本化 Android APK、SHA-256 和 `latest.json`；Windows 不再定时轮询公开索引。
- 仅在发现低版本手机在线且本地没有候选包时，Windows 按需取回已发布包作为 LAN V2 备用通道，电脑和手机使用同一版本。
- GitHub 仍是手机的首选更新通道，电脑局域网推送是 GitHub 不可用时的备用通道；手机端校验和用户确认安装边界不变。
- 本轮仍是源码候选，未宣称 Android 0.6.20 已发布或已完成 VIVO 真机升级验收。

## Android 0.6.19 immediate inventory beacon candidate - 2026-08-13

- After the phone refreshes its local library, the receiver requests one immediate status beacon; the regular beacon and Windows polling remain as fallbacks.
- Category-inventory-unknown protection, approval, threshold, retry, and de-duplication rules are unchanged.
- Source candidate only; not a public release. Complete Android tests, Release/Lint, and real-device verification before publishing.

## Android 0.6.18 旧版 Android 启动兼容候选 - 2026-08-13

- 修复 Android 10 在主界面恢复时拒绝普通后台 `startService`，导致 0.6.17 安装成功后立即崩溃、被误判为 APK 解析/安装失败的问题。
- 浮层刷新在 Android O+ 改走 `startForegroundService`，并将系统拒绝记录到诊断日志；不改包名、签名、作品数据或传输协议。
- 真实 Redmi Note 8（Android 10 / API 29）已覆盖安装并启动验证通过；0.6.18 尚未发布到公开更新通道。

## Windows V4.3.4 更新检测兜底 - 2026-08-08

- 实机手动检查遇到 GitHub 公共 API 限流后，自动改用公开 Release 最新页跳转读取版本标签，不再直接报错结束。
- 保持 V4.3.3 的独立设置中心、数据键和主界面收纳方式不变。

## Windows V4.3.3 独立设置中心 / iPhone 0.6.8 中文导航 - 2026-08-08

- Windows“设置”改为与主应用风格一致的独立小窗口，不再从右上角弹出临时菜单。
- 原始目录、归档目录、自动检测更新、手动检查更新、发送更新包、自动补货与阈值、开机自启、暗色模式、诊断日志和软件介绍统一收纳到设置中心。
- Windows 主界面删除重复的低频配置入口，只保留日常文件浏览、归档、发送和设备操作。
- iPhone 设置、回收站等二级页面的返回按钮统一为中文“返回”，版本升级到 0.6.8/build 27，应用标识和数据目录不变。

## Windows V4.3.2 通用设置 - 2026-08-07

- Windows 主窗口右上角新增“设置”入口，集中管理原始目录、GitHub 更新检查、补货与更新包设置及软件介绍。
- “素材库 / 发送根目录”统一提升为“文件库 / 原始目录（收发文件根目录）”；继续使用原有 `library_path` 键，旧配置无需迁移。
- 原始目录说明明确为通用文件收发目录，可发送和接收任意文件或文件夹，不再把产品用途限制为素材。
- 新增 GitHub Release 版本检查：支持手动检查和默认开启的 6 小时自动检查；发现新版本只打开公开发布页，由用户确认下载和替换。

## Android 0.6.16 / Windows V4.3.1 功能设置 - 2026-08-07

- Android 更新改回应用内 HTTPS 断点下载：下载完成后执行 SHA-256、APK 包名、版本号、版本码和签名校验，再由用户点击通知进入系统安装器，避免 MIUI/部分系统的 DownloadManager 失败。
- Android 接收端识别电脑投送的 APK 更新包：同样执行包名、版本码和签名校验，合格后进入应用私有更新目录并提示安装；普通素材接收路径不变。
- Windows 新增“功能设置”：可开启通用自动补货、设置低库存阈值（默认 7 个作品），按作品文件夹（帖子文本 + 图片）自动投送到低于阈值的在线设备。
- Windows 新增更新包投送入口，可把 APK/EXE/ZIP 发送到选中设备；Android APK 会进入校验安装流程，电脑端继续沿用现有 USB → Wi-Fi、进度、校验和完成反馈。
- Android 单元测试、Release 构建和 Release Lint 已通过；已用一台真实 Android 11 旧版手机完成 0.6.16 APK 的 LAN/V2 投送并收到 commit。Windows 真机/安装包仍需在有 Visual Studio 工具链后验收。

## Android 0.6.15 / iPhone 0.6.7 / Windows V4.2.1 - 2026-08-02

- 修复 Windows 将“发送到”下的子文件夹视为普通复制目的地、导致用户文件被误复制进系统 `SendTo` 目录的问题。
- 右键入口改为根目录单一快捷方式“发送到相册设备”；点击后由中控弹出在线设备选择菜单，再直接读取原文件或文件夹发送。
- 不建立长期备份；现有 ZIP/网络缓冲仍按传送任务结束清理。旧版自有子目录只清理标记文件和快捷方式，遇到未知内容绝不自动删除。
- 增加无预选设备的命令行解析、IPC 序列化回归测试；保留指定设备参数的向后兼容。
- 设备选择改在单实例 IPC 返回后异步弹出，避免用户选择期间第二进程 5 秒超时并误报失败。
- 右键入口改为纯发送：不再查询或拦截“是否传送过”，选择设备后立即显示主窗口进度条和状态，结束时弹出成功/失败结果。
- 右键发送增加不抢焦点的短文字提示：开始、传送状态和完成/失败结果会在屏幕右下角短暂显示，不保留常驻进度窗。
- 应用内选择设备后直接传送也使用同一组短文字提示，避免只有右键入口有反馈。
- 修复右键入口强制拉起主界面的问题：未运行时静默启动后台发现/接收进程，运行时保持原窗口状态，只显示设备选择菜单和短提示。
- “发送到相册设备”快捷方式不再随普通退出删除，右键可直接按需唤起隐藏后台实例；更新或卸载时由安装流程清理。
- 明确 Windows 自带“发送到 → 桌面”仍是本机复制；发送到手机/电脑设备应选择“发送到相册设备”。
- Android 接收端增加静默系统进度通知和完成结果通知；“声音提醒”只控制声音，不再把通知整体关闭。
- “设置素材目录”改为“设置发送根目录”，该目录同时作为电脑端发送浏览和接收落盘位置；左侧列表支持逐级展开文件夹并选择任意层级文件或文件夹发送。

## Android 0.6.14 / iPhone 0.6.7 / Windows V4.2.0 - 2026-08-02

- Windows 运行期间动态维护资源管理器“发送到 → 相册在线设备”子菜单，只显示当前可用的 USB/Wi‑Fi 设备。
- 增加默认局域网 `/24` 的原生并发 V2 探测兜底，解决路由器抑制 Wi‑Fi 广播回复时共享技能能找到手机、电脑版却显示空列表的问题。
- 右键选中的一个或多个文件、文件夹通过单实例 IPC 交给已打开的中控，直接复用现有传送进度、取消、通道选择、重复提醒和完成回执。
- 设备离线后自动移除菜单项；中控正常退出时清理自身菜单目录，不触碰用户的其他“发送到”快捷方式。
- 快捷方式参数使用编码后的设备 ID，文件路径仍由 Windows 原样传入；主进程会再次校验目标、路径、数量和在线状态。
- 新增参数编码、IPC 序列化和反序列化自动测试；右键入口不需要管理员权限或资源管理器扩展 DLL。

## Android 0.6.14 / iPhone 0.6.7 / Windows V4.1.2 - 2026-08-01

- 按用户确认恢复 Android 系统下载更新：打开应用自动检查，发现新版先提醒，点击“系统下载”后交由 DownloadManager 显示进度与完成通知。
- 用户从系统下载通知进入安装；相册不再声明 `REQUEST_INSTALL_PACKAGES`，也不再申请“允许来自此来源”。
- 删除应用自有 APK 下载服务、私有安装包、应用内安装 Activity 和主动拉起安装器的路径；后台文件传送保持不变。
- 系统下载完成后仍按任务 ID 与 SHA-256 后台核对，错误文件自动移除并在下次进入相册时提示。
- 更新包保持纯英文 `.apk` 文件名；本机 20 个测试套件共 66 项测试、Release 构建、Lint、清单、版本和 v2 签名检查通过。
- Android 传送页增加“自动 / USB / Wi‑Fi”选择并记忆。USB 模式提供系统 USB 网络共享入口；经 `rndis/usb/ncm/tether` 网卡发现的电脑显示为 `USB`。
- 手机→电脑的 USB 通道复用 V2 传送协议；普通 MTP 仍用于电脑→手机，不伪装成手机可主动访问的双向协议。

## Android 0.6.13 / iPhone 0.6.7 / Windows V4.1.2 - 2026-08-01

- 更新流程改为确认式：打开应用自动检查，发现新版先弹窗，用户点击后才开始下载。
- 下载完成并校验后不再强行启动可能被系统拦截的安装页，改为应用内“安装”按钮与常驻通知双入口。
- 安装提醒明确显示版本、纯英文 `.apk` 文件名和文件大小；点击“安装”后才交给 Android 系统安装器。
- 后台文件传送逻辑不受本次更新交互调整影响。
- 更新包改由相册自己的 HTTPS 下载服务获取，绕开 MIUI/迅雷下载内核访问 GitHub 时返回状态 700 的故障；下载进度常驻通知，网络中断保留 `.part` 并可续传。
- 下载仅接受 HTTPS 及有限 HTTPS 跳转；完成后严格核对 SHA-256、APK 解析、包名、版本号、版本码和签名，再保存为纯英文 `.apk`。
- 更新检查改读 GitHub Release API 和同一 Release 的校验清单，解决中国移动网络访问 `raw.githubusercontent.com` 连续超时。
- APK 签名校验同时读取 Android 新旧签名字段，兼容 Redmi/Android 10 能解析 v2 APK、但新版归档签名字段为空的厂商实现。
- 0.6.11 作为修复后的实体升级起点；0.6.12 真机下载已到校验阶段，最终版提升为 0.6.13。

## Android 0.6.8 / iPhone 0.6.7 / Windows V4.1.2 - 2026-08-01

- Android 文件夹模式入口移到首页左侧，解决窄屏顶部操作挤在右侧的问题。
- 修复分类白色滑块覆盖文字，并校正内边距与四等分宽度；切换动画保留。
- 下拉刷新增加拉动、释放、加载中旋转进度和完成数量反馈。
- 设置开关改为应用独立绘制的完整 iOS 胶囊，统一绿色、灰色、白色滑块和过渡动画，不再受厂商 Switch 样式影响。
- 截图自动发送增加主设备选择行与在线状态；未选择目标时开启自动发送会立即弹出选择。
- APK 下载并验证通过后，应用在前台会自动打开系统安装页；后台场景继续使用完成通知作为系统兼容回退。
- Redmi Note 8 同签名覆盖安装、分类、下拉刷新、设置开关和主设备选择完成实体检查；Android 65 项单元测试、Release 构建与 Release Lint 通过。

## Android 0.6.7 / iPhone 0.6.7 / Windows V4.1.2 - 2026-08-01

- 双端首页删除顶部刷新按钮，作品和文件列表统一使用下拉刷新，减少重复入口；Android 回收站返回不受影响。

## Android 0.6.6 / iPhone 0.6.6 / Windows V4.1.2 - 2026-08-01

- 双端首页移除重复的“作品 + 总数”，分类数量成为唯一总量入口；iPhone 增加文件浏览入口和双箭头刷新图标。
- Android 统一为 iPhone 式浅灰、白色内容面和绿色主色，增加分类滑块、内容过渡、边缘阻尼回弹及下拉刷新。
- iPhone 设置重排，移除早期工作方式和导入入口，补齐前台剪切板同步、截图识别、自动发送、主设备选择与主设备接收，并修复长说明拥挤。
- 软件说明与双端交互规则同步更新；iOS 平台限制在界面内明确说明。

## Android 0.6.5 / iPhone 0.6.5 / Windows V4.1.2 - 2026-08-01

- iPhone 首页补齐四个分类筛选：全部、转化、泛流量、未分类，并显示各分类作品数量；修复筛选后点卡片可能打开未筛选列表中同位置作品的问题。
- iPhone 分类栏使用紧凑的系统分段控件，在窄屏上缩短标签但保持完整分类语义；总数徽标始终显示全部作品数。
- Android 自动整理改成两条紧凑设置行，点开选择立刻、1/3/6/24 小时或自定义 0～720 小时，选择后即时保存，不再长期占用设置页。
- Android 设置开关改成标题与说明分层显示：标题保持正常字号，说明使用更小、更浅的文字并按内容自动增高，修复窄屏和大字体下说明被截断的问题。
- iPhone 自动整理同步相同的常用预设、自定义范围和即时保存交互；彻底删除时间仍不能早于移入回收站时间。
- Redmi Note 8 已从正式 0.6.4 同签名覆盖到 0.6.5 候选版，作品、目录和设备名保留；分类、设置排版、预设选择、130% 系统字体与恢复默认值完成实体操作。
- 三端自动构建与协议闭环最终全部通过；正式安装包、源码和校验清单已发布，Android 更新索引已切换至 0.6.5/code 43，公网 APK 重新下载校验及覆盖安装通过。

## Android 0.6.4 / iPhone 0.5.3 / Windows V4.1.2 - 2026-07-31

- Android 悬浮剪切板首次改为可用屏幕宽高各 50%，默认位于状态栏下方并水平居中；保持拖动、缩放和位置尺寸记忆，点悬浮窗外部收起面板且不吞掉原应用点击。
- 悬浮球长按 5 秒的暂停期限统一为 1 分钟、30 分钟和永久关闭；临时期限到期自动恢复。
- 三端剪切板消息增加来源、消息 ID 和跳数，接收端按一小时窗口去重并转发；Android 自动写入系统剪切板，iPhone 只在前台读写，Windows 轮询本机系统剪切板。
- Android 新截图可自动发送到指定主设备；没有启用自动目标时保留待确认记录，进入应用再选择设备。发送端截图识别、自动发送和接收端允许接收分别独立控制。
- V2 任务增加兼容旧客户端的中转元数据。Android、iPhone、Windows 可在可信局域网或热点拓扑中暂存并转发，队列一小时过期，按消息 ID 去重和跳数限制防止循环。
- Android 更新下载统一使用 `album-Android-<version>.apk`。下载完成后校验 SHA-256、APK 解析、包名、版本号和签名，再提供安装；损坏或不匹配的包删除并重下。
- Android 0.6.4/code 42 已通过本机单元测试、Release 构建和 Release Lint；三端实体设备链路与覆盖安装结果以连接设备后的逐机记录为准。

## Android 0.6.3 - 2026-07-30

- 修复最新剪切内容过长时撑满悬浮窗口、导致固定常用语无法下滑到达的问题。
- 长剪切默认折叠为 3 行摘要并显示“展开”；展开后可查看完整内容，顶部按钮随时切换为“收起”。新剪切到达时自动恢复折叠，避免继承上一条的展开状态。
- 悬浮窗和普通剪切板页面都改为单一纵向滚动区域，最新剪切、固定常用语和新增入口按同一滚动链排列，不再使用互相争抢手势的嵌套滚动视图。
- 悬浮球长按 5 秒弹出关闭时长，可选 30 秒、5 分钟、1 天或永久关闭；临时关闭到期自动恢复，永久关闭后可从设置重新开启。

## Android 0.6.2 - 2026-07-30

- 修复同一手机离线后以原网络地址重新上线时，不会重新补齐最新剪切板和固定常用语的问题。
- 点击固定常用语后立即把它写成最新剪切并同步在线手机，不再等下次打开悬浮窗；剪切板物理存储也只保留最新一条，避免历史和墓碑长期堆积。
- 悬浮面板改为可获取焦点，并在窗口稳定后再读取剪切板，提高 Android 10+ 跨应用读取成功率；点右上角新增时先收起悬浮窗，避免遮住编辑页。
- 剪切板文件读写改为跨实例统一串行，修复接收、编辑与悬浮窗并发写入可能互相覆盖的问题；同一时间戳的多机冲突使用确定规则收敛到同一版本。
- 更新下载会识别正在下载和已经校验完成的同版本 APK，避免重复下载；覆盖安装成功后自动移除本 App 跟踪的旧安装包，失效任务允许重新下载。

## Android 0.6.1 - 2026-07-30

- 移除手机主界面左下角的重复剪切板按钮，只保留默认开启的系统悬浮圆点入口。
- 悬浮圆点支持在整块屏幕内横向、纵向自由拖动，首次默认位于屏幕上方约四分之一处，并记住位置。
- 点击圆点直接打开带边框的悬浮剪切板，不再强制跳转普通页面；悬浮窗可拖动，右下角可拉伸大小，并持久保存位置和尺寸。界面顶部只显示最新一条剪切内容，下面显示固定常用语，右上角可新增。
- 从电脑端正式《前端私聊承接与拉群 SOP》写入 8 条当前推荐前端话术；只在缺失时初始化，用户修改或删除后不会被升级反复覆盖。
- 剪切内容只向当前在线手机同步最新一条，不灌入整套历史；固定常用语持续同步全部增删改，设备重新上线后自动补齐当前版本。

## Android 0.6.0 - 2026-07-29

- Android 系统分享面板新增“相册”目标，可把其他应用中的图片、文字和文件直接发到同一 Wi‑Fi 下的在线设备。
- 区分“普通作品/文件传送”和“图片＋文字直接分享”：普通传送始终按真实文件夹落盘，不再误触发发布分享；只有系统分享进来的图片＋文字会进入分享准备。
- 原“流量转化”入口升级为共享剪切板：左侧剪切板记录、右侧常用语，同一组已发现手机自动同步新增、修改和删除；悬浮“贴”按钮默认开启，可在设置关闭。
- 新增截图发送提醒，可指定主设备；新截图出现后以不遮挡操作的系统通知询问，点“发送”后显示发送进度和结果。
- 顶部分类显示“全部、转化帖、发流量帖、未分类”及各自数量；接收的平铺内容统一整理进真实文件夹，继续以用户授权文件夹为准自动对账。
- 保留每次打开自动检查并下载更新、明确 `.apk` 文件名、SHA-256 校验和系统安装确认；手机版不加入坚果云。

## Android 0.5.10 - 2026-07-29

- 修复部分 Android / HarmonyOS 手机通过系统下载更新后文件名没有 `.apk` 后缀的问题；现在明确保存为 `相册-Android-版本号.apk`，无需手动改名。
- 保留每次打开自动检查、发现新版自动下载、SHA-256 校验和系统安装确认流程。

## Android 0.5.9 - 2026-07-29

- 手机作品页新增“全部、转化帖、泛流量帖、未分类”四个顶部筛选，默认显示全部；作品按 `[转]`、`[泛]` 目录自动归类。
- 修复 HarmonyOS / EMUI 文件索引失效导致整库显示 `FileNotFoundException`、长按删除失效和回收站无法清空的问题；单条坏索引不再中断扫描，并以真实 Lark 目录兜底。
- 清空回收站会同时移除外部原文件夹和 App 记录，并兼容华为删除图片时即时生成的 `.hwbk` 备份文件。
- 已分享作品显示分享次数与自动删除倒计时；默认 1 小时，支持立刻、1/3/6/24 小时预设及 0～720 小时自定义。
- 每次启动可自动检查并下载更新；接收文件使用持久进度通知，完成时显示文件数和耗时，失败详情沉淀到操作记录。
- 首页增加“流量转化”入口，连接电脑端转化助手以浏览 SOP 和复制话术；坚果云同步继续只由电脑端负责，不进入手机版设置。
- 华为 P30（Android 10 / HarmonyOS 4）完成覆盖安装、27 个作品读取恢复、分类、长按删除、真实目录移动及回收站清空验证。

## Windows V4.1.1 - 2026-07-27

- 修复已发现设备 15 秒后被移除、点击刷新又先清空列表的回归；刷新改为保留已知设备并立即发送探测。
- 将局域网设备保留窗口延长到 10 分钟，兼容 Android/iOS 进入后台后广播被系统节流的情况。
- 单窗口比例改为素材区约 38%、设备区约 62%，设备卡片重新成为主操作区域。
- 标题说明重新明确“把任意文件或文件夹拖到设备卡片”，原拖放、设备备注、作品数、通道开关和传送能力均保留。

## Windows V4.1.0 - 2026-07-27

- 把素材库、素材目录、归档目录、在线设备和传送状态合并进同一个主窗口，移除独立素材库弹窗。
- 主界面改为清晰的左右工作流：左侧选择作品，右侧选择设备；“传送选中素材”成为唯一绿色主操作。
- 保留任意文件或文件夹传送、拖放、设备刷新、取消、诊断和安全归档能力；系统目录选择器与归档确认按需出现。
- 增加最小窗口尺寸，避免缩小时素材操作和设备区域互相挤压或被裁切。

## Windows V4.0.0 - 2026-07-27

- Windows 中控新增独立“素材库与安全归档”窗口，可设置任意素材目录、读取一级作品文件夹、刷新列表，并把选中项传给主窗口当前设备。
- 成功传送记录由 TSV 升级为 Windows 自带 SQLite 数据库；旧 TSV 自动且只迁移一次，保留原文件，并保留初始化失败时的旧记录降级路径。
- 数据库新增内容、传送、设置、归档事件与 `ready/archive_ready/archived` 状态；重复提醒继续沿用原内容指纹，不因改名而失效。
- 新增“已使用并归档”：压缩后检查 ZIP 结构、条目数和 SHA-256，拒绝覆盖同名包；成功后将原文件夹移入 Windows 回收站，不做不可恢复删除。
- Windows CI 新增 SQLite 迁移、幂等导入、记录查询、设置读写与归档状态测试，并把测试失败纳入 Windows 构建失败条件。
- 远程 HTTP 闭环对本地 R2 下载启动瞬态 500 增加有限重试；协议、类型检查和真实 Worker/DO/R2 闭环仍必须全部通过。

## 未发布 - 远程传送服务基础

- 新增独立 `remote-relay/` Cloudflare Worker：使用 Durable Object 保存设备组与真实在线会话，R2 只保存短期密文。
- 工作区 ID 与管理电脑公钥绑定；成员使用电脑签发凭证和设备签名挑战登录，伪造管理电脑不能替换根身份。
- 增加远程开关、设备撤销、会话立即失效、WebSocket 在线通知、密文上传/提交/下载/取消/确认和最长 24 小时过期清理。
- 中继包升级到 0.1.1，增加 HTTPS 在线心跳、收件箱/发件箱轮询和结构化请求日志；移动端即使不能长期保持 WebSocket，也能上报真实在线状态并拉取已提交任务。
- 云端清单不含文件名、用户路径、明文或明文密钥；接收成功 ACK 后立即删除密文。
- 协议测试增至 10 项，覆盖在线心跳与收发箱可见性；Cloudflare API 类型检查、依赖高危审计和 Wrangler 部署预检通过。第二备用 CI run `30266289195` 已实际启动 0.1.1 Worker，并跑通 Durable Object、R2 密文上传/下载与 ACK 删除；同一 run 的 Windows、Android、iPhone 构建全部成功。
- 同一 CI run 的 Windows、Android、iPhone 原有构建全部成功；本机 Cloudflare 运行时仍因 Windows `workerd` 访问冲突无法启动，Linux CI 是当前集成运行证据。
- 本阶段未部署云端、未接入三端客户端、未完成异网真机传送，正式版继续隐藏“远程”标签。

## Windows V3.9.1 - 2026-07-26

- 修复同一台 Redmi K60 因 WiFi 上报硬件型号、USB/MTP 上报市场名称而显示为两张卡的问题；合并后保留电脑备注和作品数，并在右侧同时显示 WiFi、USB。
- 同步兼容 Redmi 9A、Redmi 13 已知硬件型号别名；不恢复“只有一台安卓就猜测合并”的危险逻辑。
- 设备卡右侧改为独立通道标签，严格按 USB → WiFi → 远程排列，只显示当前真实可用的路线；未部署的远程服务不会显示。
- 增加设备通道诊断状态，记录 USB 可写、WiFi 地址与远程会话是否真实连通，便于处理多手机、MTP 名称差异和高 DPI 界面问题。
- 在 Redmi K60 实机完成 Windows → 手机 USB 和 WiFi 两条路线落盘测试；接收文件均位于 `Download/Lark`，电脑与手机 SHA-256 一致，测试文件验收后已删除。

## Android 0.5.8 / iPhone 0.5.2 / Windows V3.9 - 2026-07-26

- Windows 设备卡片改用安卓机器人与手机轮廓标识；电脑备注优先显示，下一行保留手机名称和原始型号。
- 卡片只显示当前真实可用的 USB、WiFi、远程通道，不再重复显示“在线”；传送期间显示对应通道和进度。
- 设备右键菜单新增“传送方式”，可分别允许或关闭 USB、WiFi、远程传送；设备首次登记默认允许，手动关闭后长期记住。
- 当前发送自动按 USB → WiFi 选择最快可用通道；后续远程服务接通后再追加 P2P 直连与加密中继兜底。
- Android 与 iPhone 在同一局域网发现电脑后持久记录电脑身份，为远程公钥登记与设备撤销保留升级入口。
- Android 与 iPhone 的设备选择列表显示 WiFi 通道，发送进度明确标注“WiFi 传送中/完成”；远程接通后同一位置显示“远程直连”或“远程中继”。
- 首次自动登记时，电脑提示设备已登记，手机提示“电脑已确认传送权限”；通道开关、传送中、完成与撤销均使用一致的短文字状态。

## Android 0.5.7 / Windows V3.8 - 2026-07-26

- Windows 新增内容指纹和按设备成功传送历史；重复拖入时显示上次时间并默认跳过，允许明确重传。
- Windows 新增 Android MTP 与 iPhone 文件共享 USB 通道；USB 可写时优先，失败自动回到 Wi‑Fi。只连接充电/调试接口时会显示待切换文件传输。
- 只检测到充电/调试接口时不再显示底层驱动名，统一使用“安卓手机”和“切换为文件传输”的中文提示。
- 无法从 USB 接口确认真实设备名时不再猜测并合并到唯一的 Wi‑Fi 安卓设备，避免多手机环境下把 USB 状态或发送目标关联错设备。
- 同一台 Android 开启 MTP 后，按 USB 厂商和设备硬件标识合并可传文件接口与底层接口，避免一台手机显示两张卡。
- 优先读取 USB 总线提供的真实机型名；Windows 设备路径格式不一致时仍可用真实名称将 MTP 与底层接口合并。
- 过滤 Windows 设备管理器残留的无名称且不可打开的便携设备条目；真实 MTP 打开失败时写入不含设备标识的诊断原因。
- 部分 MIUI 同时返回“有名称的底层 USB”和“无名称但可写的 MTP”；仅在两边都唯一时配对为一张真实设备卡，多设备或多匿名接口时不猜测。
- Android 以所选外部目录为来源真相，清除文件管理器已删除但私有库仍保留的幽灵作品和回收项；网络接收且无外部来源的内容不受影响。
- 厂商文件服务单次空列表不触发删除，缺失来源必须经过延时二次确认。
- 红米 K60 正式包覆盖到 0.5.7/code34，现有授权和数据保留；真实目录与首页均为 24 个作品，私有幽灵回收项从 2 个归零。

## Android 0.5.6 / iPhone 0.5.1 - 2026-07-26

- Android 的作品分发与文件浏览改为同一首页内原地切换：冻结顶栏、传送、刷新、回收站和设置位置不变，只替换下方内容；返回键先退出文件夹层级或切回作品，不再像进入另一套页面。
- 顶部标题、数量、圆形按钮和间距重新压缩；模式、传送、刷新、回收站和设置点击后增加简短文字反馈，兼顾纯图标的简洁与可理解性。
- 文件浏览改用接近系统文件管理器的文件夹、图片、文档、PDF、压缩包、视频、音频和普通文件图标；ZIP 使用“文档 + 拉链”造型，不再与垃圾桶混淆。
- Android 与 iPhone 将旧版自然日记录迁移为北京时间下的精确时间：昨天及更早的旧记录立即按当前规则整理；当天旧记录从升级时起保留完整 1 小时，避免猜测分享时刻。
- iPhone 的自动移入回收站与彻底删除统一为独立 1～10 小时设置，默认均为 1 小时；前台每分钟检查，重新打开应用立即检查。旧回收站中没有状态记录的文件夹从升级时起保留 1 小时后再删除。
- 保持 Android 包名、签名、iPhone 状态文件和目录授权兼容；覆盖升级不重置设备名称、作品、分享次数或所选文件夹。

## Android 0.5.5 - 2026-07-26

- “复制并分享”改为点击后立即、且只记一次，不再依赖不同厂商不稳定的系统分享目标回调；已经发起过的作品再次分享前会明确提醒。
- 修复 Android 10 同一隐藏作品被 SAF 与旧存储兼容通道分别导入的问题；升级时以“文案 + 图片内容指纹”识别当前列表与回收站中的同一作品，并清理应用私有副本内的重复图片，不修改用户原作品。
- 首页新增“小红书笔记 / 文件浏览”模式切换；文件模式可浏览已授权根目录、进入子文件夹、查看普通文件并交给系统打开。
- 默认在首次分享 1 小时后进入回收站并从文件管理中彻底删除；设置可分别填写 1～10 小时，彻底删除时间不得早于回收时间。
- MediaStore 分享副本、接收暂存和传送压缩临时文件统一在生成 1 小时后清理，不触碰作品原文件。
- 保持 `com.zwm.gallery`、原签名和原数据结构覆盖升级；旧作品不会因新清理规则追溯删除。

## Android 0.5.4 - 2026-07-23

- 修复部分 HarmonyOS / EMUI 系统选择器先返回页面、后送达目标应用回调时，图片已经分享但作品次数没有增加的问题；增加短暂回调宽限，不影响 VIVO 分身冷启动等待逻辑。
- 作品卡片从 190dp 收紧为 174dp，减小内边距和卡片间距；四角从明显投影改为 1dp 柔和阴影加暖灰细描边，已分享与多选状态继续保持清晰。
- 重写设置中的“软件说明”，按核心场景、作品工作流、跨设备传送和设计思路介绍当前完整能力，不再以权限限制作为产品介绍主体。
- 保持 `com.zwm.gallery`、原签名和现有数据结构，可直接覆盖升级；目录授权、作品、分享次数和回收站不会因本次升级重置。

## Android 0.5.3 - 2026-07-23

- 撤掉 `REQUEST_INSTALL_PACKAGES`，相册不再申请“安装其他应用”能力，也不再直接打开 APK 安装器。
- 设置里检查到新版后交给 Android 系统下载；下载完成时点系统通知，再由系统确认安装，不跳 GitHub 页面。
- 系统下载完成后仍按发布索引核对 SHA-256；校验不一致会删除下载文件，并在下次打开相册时提示重新下载。
- CI 新增正式 APK 权限回归：只要重新带入安装包请求权限或 Debug 标志，构建即失败。
- 继续沿用 `com.zwm.gallery`、原签名和数据结构，可覆盖升级并保留目录授权、作品、分享次数和回收站。

## Android 0.5.2 - 2026-07-23

- 修正 0.5.1 顶部作品数字被弹性标题区域推远的问题，数字现在紧跟在“作品”右侧。
- 传送、刷新、回收站和设置保留 48dp 点击范围，视觉改为真正圆形，并为每个圆形入口增加一致间距，减少拥挤感。
- 继续沿用同一包名、签名和数据结构，可覆盖升级并保留现有作品状态和回收站。

## Android 0.5.1 - 2026-07-23

- 顶部冻结工具栏增加 Android 15+ 状态栏、导航栏和水滴/刘海安全区适配；横屏时同时避开左右挖孔区域。
- 传送、刷新、回收站和设置扩大为 48dp 点击区域，并重新平衡标题、数字和顶部留白，兼顾 Redmi 9A 等较窄屏幕。
- 正式交付改为同签名 Release APK，关闭 `debuggable`；包名、签名和数据结构不变，可覆盖升级并保留目录授权、作品、分享次数和回收站。
- 本机已完成单元测试、Release 编译、Release Lint、APK 签名与清单核对；水滴屏实体手感和厂商安全提示等待连接真机复核。

## 0.5.0 / Windows V3.7 - 2026-07-23

- 手机作品卡片增加文件夹式内容预览：文案单独显示，图片按原作品常用 3:4 比例两列排列；TXT、ZIP、JSON、PDF 等其他文件显示文件名、类型和大小，并可交给系统预览。
- 多选后使用垃圾桶、三点连线分享、小飞机三个图标，可将所选图片移入作品内图片回收站、分享到其他应用或传送到同网络设备；图片回收站保留 7 天并支持恢复。
- Android 分身分享等待系统媒体写入完成，并识别 VIVO 分身冷启动后分享目标提前返回的情况；未真正打开目标时不增加分享次数。
- iPhone 图片缩略图和大图改为按设备尺寸降采样，降低 iPhone 6 打开多图作品时的内存压力；同一 IPA 继续兼容 iOS 12 与新系统。
- Windows 使用手机端同款应用图标，设备名前增加 Android / iPhone 标识，统一圆角设备卡和操作按钮，压缩底部状态区并继续隐藏本机设备。
- Android、iPhone 和 Windows 均保持原包名/签名/数据结构覆盖升级，作品、目录授权、分享次数和现有回收站不重置。

## Android 0.4.9 - 2026-07-22

- 修复部分旧 Android / MIUI 在 Wi‑Fi 短暂中断后，HTTP 接收仍正常但 UDP 设备发现线程永久退出的问题。
- 设备发现遇到临时网络错误后自动重建，并记录“正在恢复 / 已恢复”诊断状态，不再要求重启应用。
- 新增发现循环恢复单元测试；保持原包名、原签名和覆盖升级数据兼容。

## Android 0.4.8 - 2026-07-20

- 长按作品进入批量选择模式，所有作品卡片显示复选框，可继续勾选多个作品；右下角垃圾桶一次移动全部选中项。
- 顶部标题实时显示“已选 N 个”；取消最后一项或按返回键退出多选，不触发分享或删除。
- 批量移动逐项执行，成功项进入现有回收站，失败项保持选中并显示成功/失败数量，不用一次失败回滚已经安全完成的作品。

## 0.4.7 / Windows V3.6 - 2026-07-20

- Android 10+ 分享图片改走系统 MediaStore 临时分享区，并对可见分享目标补充显式读取授权，改善小米、VIVO 应用分身无法打开或卡住的问题；Android 8/9 保留原私有分享通道。
- 临时媒体副本只为跨空间分享使用，原图、作品状态和回收站不变；副本在下一自然日启动分享时清理。
- Android 首页顶部工具栏固定，不再随作品列表滚动；长按作品可选中并通过右下角垃圾桶移入现有回收站，真实文件夹移动失败时不伪装成功。
- Windows、Android、iPhone 和共享技能统一把已知数量显示为“设备名（作品数 25）”；旧客户端数量未知时只显示原设备名。
- Android 增加覆盖升级数据回归，验证作品、分享次数和回收站记录在同包名、同签名原地升级后保留。

## 0.4.6 / Windows V3.5 - 2026-07-20

- Android 与 iPhone 把当前扫描得到的作品数量加入局域网设备状态；只公布整数，不读取或发送作品名称、文案、图片和路径。
- Windows 每台手机卡片在在线状态后显示作品数，例如“在线 · 15”；旧版手机继续正常显示在线，但不显示未知数字。
- Android 与 iPhone 的互传设备列表同步显示对方作品数。
- 共享技能新增作品数查询，可回答“每台手机现在有多少作品”，也可按设备名称单独查询。
- 扩展发现协议和 `/v2/info`，保持旧客户端向后兼容。

## 0.4.5 - 2026-07-20

- 修复接收重名目录后生成的“相册回收站 (1)/(2)”被当成作品库继续递归扫描，造成旧作品重复显示的问题。
- Android 与 iPhone 使用同一判定规则：只排除真实回收站及系统生成的数字重名副本，不误伤“相册回收站教程”等普通文件夹。
- iPhone 6 实体安装继续保持 iOS 12 兼容，设置页保留 App 内“选择作品文件夹”。

## 0.4.4 - 2026-07-20

- Android 更新改为 App 内直接下载 APK，增加进度、取消、SHA-256 校验、安装权限引导和清晰诊断，不再跳转发布网页。
- iPhone 更新检查不再跳转网页，并明确侧载版需要电脑重新签名覆盖。
- iOS 12 增加 App 内“选择作品文件夹”，可从相册接收目录及其子目录中选择递归扫描根目录；iOS 13+ 保留系统外部文件夹选择器。
- 同一 Android 包和同一 IPA 继续覆盖 Redmi、Huawei、iPhone 6 和较新 iPhone，不按机型分叉。

## 0.4.3 - 2026-07-19

- iOS 12 固定作品库增加文件/ZIP 导入，支持标准 Deflate ZIP。
- Android 与 iPhone 增加默认关闭的声音通知和震动开关。
# Android 0.6.17 - 2026-08-10

- `/v2/info` 新增向后兼容的 `workCounts` 聚合分类库存；保留原 `workCount` 总数。
- 分类统计复用作品库现有 `category`，覆盖刷新、导入、接收提交和自动清理后的更新路径。
- 新增分类统计单元测试；旧客户端没有分类字段时保持“未知”，不将总数冒充分类数。
## [Unreleased]

### Fixed - DSH-104 在线相册分类置顶已用过作品（2026-09-24）

- **症状**：华为/手机端在线相册点开分类，已用过（`useCount > 0`）的作品没置顶，要往下翻才能找到。
- **根因**：服务端 `api/online/works?category=` 路由 `filtered.append(w)` 完直接返回，**没排序**——`useCount > 0` 的作品按磁盘扫描顺序混在中间。
- **修复**：`filtered` 后加 `filtered.sort(key=lambda w: (-(w.get('useCount') or 0), w.get('used') or False, w.get('index') or 0))`，三键稳定排序：
  - 主键 `useCount` 降序（用过的优先置顶）
  - 次键 `used`（已耗尽的也置顶，方便回收站查看）
  - 末键 `index`（磁盘扫描顺序兜底，保证幂等）
- **闸门**：`tests/parity_ios_android.py` 新增 C26，断言这三行 sort 代码必须存在。
  - 改前：29/29 FAIL（验过）
  - 改后：29/29 PASS（验过）
- **重启**：服务端 PID 11840 → 30072，curl `/api/online/works` 已确认在线。
- **客户端无需改动**：Android/iOS 早已用 `?id+?file` 新契约（DSH-099/102），服务端一修两端自动生效。
- **注意**：库里当前 `useCount` 全 0（phone sync 没收到），curl 看不到肉眼排序效果；等下次用户点平台按钮后数据回流，下次 push 验证生效。

## [Unreleased]

### Fixed - DSH-107 Android 顶部不再显示「已连接电脑在线相册 (url)」（2026-09-24）

- **症状**：用户反馈"安卓顶部那个已连接电脑XXXXX就别显示了"——电脑 IP + 端口这种技术字段不该堆在主屏顶部。
- **修复**：Android `MainActivity.java:2906` `statusText.setText("💻 已连接电脑在线相册 (" + url + ") · 共 N 套")` → `"已同步电脑在线作品 · 共 N 套"`，去除电脑 IP/端口字段，**保留作品数**（用户还要看数据量）。
- **闸门**：`tests/parity_ios_android.py` A6：检测 `statusText.setText(...)` 调用里没有 "已连接电脑在线相册" 字符串，且保留 `onlineWorks.size()`。
  - 改前：30/30 FAIL（验过）
  - 改后：30/30 PASS（验过）
- **iOS 端**：无此字段（之前就没显示），DSH-107 不需要新增 iOS 代码。
- **客户端**：Android 升 0.8.55/166 → **0.8.56/167**。

## [Unreleased]

### Changed - DSH-105 iOS 重置按钮默认展示（与 Android 对齐）（2026-09-24）

- iOS `ContentView.swift:1990`（在线模式）+ `ContentView.swift:2159`（本地模式）去掉 `if entry.useCount > 0` / `if work.shareCount > 0` 守卫。
- 重置按钮现在常驻可见，与 Android `MainActivity.java:1201` 默认无条件展示对齐。
- iOS 升 0.8.39/111 → **0.8.40/112**。
- 客户端行为不变：未使用的卡片点重置 → 弹「该作品尚未使用」toast；已使用 → 弹原确认框。


## [Unreleased]

### Changed - DSH-108 底部三按钮顺序统一 + Android 搜索框位置（与 iOS 对齐）（2026-09-24）

- **iOS** `ContentView.swift` 两处 `actionRow.addArrangedSubview` 顺序：`reset → copyPath → delete`（原 `reset → delete → copyPath`）。
- **iOS** 闸门 `tests/test_ios_online_gallery_client.py` 新增 **B9**：检测两处顺序 = reset → copyPath → delete，且旧顺序消失。
  - 改前：1/9 FAIL（验过）
  - 改后：9/9 PASS（验过）
- **Android** `MainActivity.java` `onlineWorkCard()` 函数体内：将三按钮（reset / copyPathButton / delete）从 platformRow 拆出，单独一行横排在平台按钮下方（参考 iOS 底部三按钮布局）。顺序为「reset → copyPath → delete」（不再按文案顺序筛选）。
- **Android** `MainActivity.java` `buildUi` 内 `frozenLayout.addView` 顺序改：原顺序 `titleRow → statusText → searchBar → recycleTabs → categorySelector → contentFrame`（搜索框在分类按钮之上）→ 新顺序 `titleRow → statusText → recycleTabs → categorySelector → searchBar → contentFrame`（搜索框在分类按钮之下）。
- **Android** 闸门 `tests/parity_ios_android.py` 新增 **A7**（底部三按钮缩窗到 onlineWorkCard 函数体内，缩窗避免误命中本地 workCard）+ **A8**（搜索框位置缩窗到 buildUi 的 frozenLayout 装配片段）。
  - A7 改前：1/31 FAIL（验过）
  - A7 改后：31/31 PASS（验过）
  - A8 改前：1/32 FAIL（验过）
  - A8 改后：32/32 PASS（验过）
- **Android** 升 0.8.56/167 → **0.8.57/168**；iOS 升 0.8.40/112 → **0.8.41/113**（只改 ContentView 按版本号随代码上前移）。

## [Unreleased]

### Added - DSH-109 在线相册排序机制（搜索框右侧 5 种排序 + 服务端 sort 参数 + sizeBytes 字段）（2026-09-24）

**用户诉求**：「最好能实现以下效果：1. 只要在电脑端添加了图片，手机端刷新就能看到最新的。2. 手机端能有排序功能，让最新的图片直接置顶显示；增加一个排序机制，看增加在搜索框的右侧比较好；默认按时间排序，最新在底；筛选 = 名称 / 大小」。

**实时看图机制**（已存在，DSH-109 复用）：
- `/api/online/works?refresh=1` 触发服务端 `scan(force=True)` 强制重扫磁盘。手机端每次点刷新都带 `refresh=1`，磁盘新增图片 5 秒内可见。
- 三门槛：① 文件夹在 `D://AICode//项目推进//projects//江湖有旅人//主项目//03-成品库`（非 `.`/`_` 开头）；② 至少 1 张图（`.jpg/.jpeg/.png/.webp/.bmp`，顶层优先 → 回落 `产出素材/`）；③ 有 `文案.txt`（缺则按钮置灰 `copyMissing=true`）。

**排序键**（5 种 + 1 default）：
- `time_asc`（默认，用户口径）：updatedAt 升序，最新作品排在最底
- `name_asc` / `name_desc`：按 title 字典序升降（用 `ReverseStr` 包装类做反向 sort）
- `size_desc` / `size_asc`：按作品目录总字节数升降（用 `_dir_size_bytes()` 递归算）
- `default`：保留 DSH-104 行为（useCount desc 已用置顶），向后兼容

**服务端**（`scripts/online_gallery_service.py`）：
- 新增 `SORT_KEYS` 常量 + `ReverseStr` 包装类 + `_dir_size_bytes()` 递归工具
- `/api/online/works` 接 `?sort=<key>` 参数（白名单校验，不在白名单则 fallback `default`）
- work dict 增加 `sizeBytes` 字段（递归算作品目录总字节数，单文件 stat 失败容错跳过）
- 排序逻辑：一级 useCount desc（DSH-104）+ 二级 sort_key（同 useCount 内的相对顺序）

**Android**（`MainActivity.java` + `OnlineGalleryClient.java`）：
- `PREF_ONLINE_SORT_KEY` + `DEFAULT_ONLINE_SORT = time_asc` 持久化（SharedPreferences）
- 搜索框右侧新增 `sortKeyButton`（`STYLE_MUTED_GRAY` 38pt 半圆浅绿），点开 PopupMenu 5 个排序选项
- `applySortKeyChange()` 改完 sortKey：写 prefs → 更新按钮文案 → 重新 `applyOnlineCategoryFilter`
- `OnlineGalleryClient.fetchWorks(category, query, sortKey, callback)` 新增 sortKey 参数（向后兼容旧签名），URL 拼 `&sort=<key>`
- MainActivity 两处 `onlineClient.fetchWorks` 调用都改成 4 参数版（带 `currentSortKey`）

**闸门**：`tests/parity_ios_android.py` 新增 **A9**：9 项硬判据（按钮存在 / PopupMenu / Prefs / 调用点 / 客户端签名 / URL 拼装 / 服务端 SORT_KEYS / ?sort= / sizeBytes）。
  - 改前：1/33 FAIL（验过）
  - 改后：33/33 PASS（验过）

**Android 升 0.8.57/168 → 0.8.58/169**。
**iOS**：DSH-109 暂未同步 iOS 端（用户口径「安卓直接参照苹果的来」，本次只动 Android）。iOS 端排序按钮将在 DSH-110 跟做。

## [Unreleased]

### Added - DSH-110 在线相册一键启动 + 永远在线 + 文件监听自动刷新（2026-09-25）

**用户诉求**：「怎么样才能用上在线相册？有一键启动方式吗？应该如何合理？应该怎么做才能保存那个在线相册让它一直在线？新增的作品，无论是手动移动文件夹进去，还是添加什么东西，手机端都能自动刷新」。

**3 件套一并交付**：A. 一键启动桌面入口 / B. 开机自启 / C. 服务端文件监听 watchdog。

**A. 桌面一键启动入口**（3 个 .lnk 已创建到 `C:\Users\z\Desktop\`）：
- `在线相册.lnk`（图标 shell32.dll #13）：双击启动电脑端服务（pythonw.exe 无黑框）。
- `在线相册-状态.lnk`（图标 #21）：健康检查（IP + 端口 + 总作品数 + 文件监听状态 🟢🟡❌）。
- `在线相册-开机自启.lnk`（图标 #166）：注册/卸载 Windows 启动文件夹开机自启。
- 创建脚本：`tools/device-share-hub/scripts/create-desktop-shortcuts.py`（系统 Python 3.11 + pywin32）。
- 3 个 .cmd：`online_gallery.cmd` / `online_gallery-status.cmd` / `online_gallery-autostart.cmd`（去 emoji 让 COM 兼容）。

**B. 开机自启**：
- `tools/device-share-hub/scripts/install-autostart.ps1`：在 Windows「启动」文件夹（`shell:startup`）创建 `DSH-OnlineGallery-AutoStart.lnk`，用 PowerShell -WindowStyle Hidden 跑 `restart_online_gallery.ps1`。
- 优点：零依赖（NSSM 第三方工具不需要），NT 内核权限不需要，用户态 pythonw.exe 完全够用。
- 卸载：`install-autostart.ps1 -Uninstall`。

**C. 服务端文件监听 watchdog**（`scripts/online_gallery_service.py`）：
- `WorkScanner` 新增：
  - `_walk_root_paths()`：遍历 `DEFAULT_LIBRARY_ROOT` 下所有 (path, mtime)，跳过 `._` 开头目录；与 `scan()` 同口径（直出 + 已发送0次下钻一层 + _已发送1次）。
  - `_poll_diff()`：对比 `_watchdog_paths` 与当前，发现新增 / 删除 / mtime 变化 → `scan(force=True)` 触发重扫。
  - `_start_watchdog_loop()`：daemon 线程，每 60 秒跑一次 `_poll_diff()`，优雅退出用 `_watchdog_stop` event。
  - `watchdog_status()`：暴露 active / intervalSec / lastPollAt / lastChangeAt / trackedPaths / rootDir。
- `run_service()` 启动 watchdog 线程；KeyboardInterrupt / crash 时 `stop_watchdog()` 优雅退出。
- `/api/online/status` 响应新增 `watchdog` 字段（手机端 statusText badge 用）。
- **修复老 bug**：`scan()` 之前没 `return results`，调用方 `len(scanner.scan(force=True))` 实际拿到 None（只是之前没人 print 出错就过去了）。

**单元测试**（DSH-110 验证 watchdog 真的能识别新增/删除/无变化）：
```
初次 paths=3
[DSH-110 watchdog] 检测到变更 → force scan: +0 / -0 / ~1   # 新增文件
新增后 _poll_diff → result=True
[DSH-110 watchdog] 检测到变更 → force scan: +0 / -0 / ~1   # 删除文件
删除后 _poll_diff → result=True
无变化 _poll_diff → result=False   # 不变不触发（稳）
```

**真实启动验证**（端口 45836）：
```
service started PID=420
watchdog.active = True
watchdog.intervalSec = 60.0
watchdog.trackedPaths = 0  # 首次轮询还没跑（sleep 10s）
watchdog.rootDir = D:\AICode\项目推进\projects\江湖有旅人\主项目\03-成品库
totalWorks = 472
```

**闸门 A10（7 项硬判据）**：
- 改前 1/34 FAIL（验过：watchdogMethods 强制 False）
- 改后 34/34 PASS（验过）

**版本号**：客户端零改动，**Android / iOS 不升版本号**。

## DSH-109 fix — 排序 PopupMenu 当前选中项打勾（状态显示）

- Android `MainActivity.showSortKeyMenu()`：给 `currentSortKey` 对应项 `setCheckable(true) + setChecked(true)`
- 弹出 PopupMenu 时当前选中的排序右侧显示打勾标记（Android Material 默认行为）
- 默认排序仍是 `time_asc`（按时间最新在底），未变
- 按钮文字 `sortKeyButton.setText(sortKeyLabel(...))` 仍保留（双状态显示：按钮文字 + PopupMenu 选中）

**闸门 A11**（3 项硬判据）：
- 改前 setCheckable 不在源码 → A11 FAIL
- 闸门自检：强制 `a11_and_sort_checkable = False` → A11 FAIL（确认非恒真）
- 改后 35/35 PASS

**版本号**：Android `0.8.58/169` → `0.8.59/170`。iOS 零改动不升。


## DSH-109 fix2 — 排序菜单补齐 time_desc（新→旧）

- 用户口径：「还差一个按时间 新→旧 / 旧→新」
- 名称/大小都成对（A→Z / Z→A、大→小 / 小→大），唯独时间只有单向（time_asc）
- 服务端 `SORT_KEYS` 早就支持 `time_desc`，只是 Android 客户端菜单漏列
- 菜单从 5 项 → 6 项：按时间（新→旧）/ 按时间（旧→新）/ 按名称 A→Z / Z→A / 按大小 大→小 / 小→大
- `sortKeyLabel()` fallback 改为查 `DEFAULT_ONLINE_SORT`（原来返回 SORT_MENU[0]，第一项现在是 time_desc 会错）

**闸门 A12**（4 项硬判据）：
- time_desc 在 SORT_MENU 里
- 6 个排序键全部出现
- fallback 不再返回 SORT_MENU[0][1]
- fallback 走 DEFAULT_ONLINE_SORT
- 闸门自检：删掉 time_desc 那行 → A12 FAIL（timeDesc=False allSix=False）
- 改后 36/36 PASS

**版本号**：Android `0.8.59/170` → `0.8.60/171`。iOS 零改动不升。


## DSH-111 — 在线相册自动刷新（手机不用下拉也能看到电脑的新作品）

**背景**：DSH-110 的服务端 watchdog 已经让作品数据实时正确（60 秒内识别新增/删除），
但客户端只会（a）下拉刷新、（b）进页面时拉一次 —— 用户坐那儿不动就永远看不到新东西。

**做法（两端同口径）**：
- 页面在前台时，每 30 秒发一个**极轻的** `/api/online/status` 请求，
  只取 `totalWorks` + `watchdog.lastChangeAt` 拼成指纹
- **指纹没变 → 完全不动 UI**（不清列表、不闪状态栏）—— 对用户零打扰
- 指纹变了（用 lastChangeAt 而非只数总数：加了 1 套又删 1 套也能抓到）→ 才真正刷新列表

**不打扰用户的四道守卫**：
- 你正在**滚动**列表 → 跳过这轮（等下一轮），免得列表被拽回顶部
- 你正在**搜索框打字** → 跳过
- 你**最近 8 秒动过** → 跳过（刚点/刚滑都算）
- App**退到后台** → 立刻停表，不在后台空转耗电

**改动文件**：
- `MainActivity.java`：定时器 + canAutoRefreshNow 守卫 + onStart/onStop 挂载 + 滚动/搜索里记操作时刻
- `OnlineGalleryClient.java`：新增 `fetchServerFingerprint()`
- `ContentView.swift`：`Timer.scheduledTimer` + canAutoRefreshNow 守卫 + viewWillAppear/Disappear 挂载
- `OnlineGalleryClient.swift`：新增 `fetchServerFingerprint(completion:)`

**体感**：电脑放新作品 → 最快 30 秒、最慢 90 秒手机上自动出现（服务端 60 秒扫一轮 + 客户端 30 秒问一次）。

**版本号**：Android `0.8.60/171` → `0.8.61/172`；iOS `0.8.41/113` → `0.8.42/114`（两端都改了代码）。


## DSH-112 — 苹果端补上排序按钮（DSH-109 漏做的那半边）

**根因**：DSH-109 只做了 Android。iOS `Album/` 下 0 处 sortKey / sortBy，
而 A9 闸门**只查 Android 端**，所以一路绿灯 —— 单端通过冒充了两端通过。

**实现**（与 Android 对等）：
- `ContentView.swift`：搜索框右侧加排序按钮（96×32），6 种排序：
  按时间新→旧 / 旧→新、按名称 A→Z / Z→A、按大小 大→小 / 小→大
- 菜单用 `UIAlertController(actionSheet)`：**部署目标是 iOS 12**，
  用不了 iOS 14 的 UIMenu / showsMenuAsPrimaryAction
- iPad 上 actionSheet 必设 `popoverPresentationController`，否则直接崩
- 当前选中项标题前加 ✓（用户口径「选中后有个状态显示就行」）
- `UserDefaults` 键 `online_sort_key` 持久化，默认 `time_asc`
- `OnlineGalleryClient.swift`：fetchWorks 加 sortKey 形参 + URL 拼 `sort=`

**闸门 A9 修好**：从「只查 Android」改为**两端都查**，新增 6 项 iOS 判据
（按钮 / 6 键菜单 / UserDefaults / 真的传 sortKey / 客户端形参 / URL 参数）。
自检：把 iOS `onlineSortButton` 改名（用不含原串的名字）→ A9 正确 FAIL。

**顺带修的 DSH-110 遗留**：开机自启 .lnk 曾指向一个没人会生成的
`_autostart_wrapper.ps1`（我早前测试时的临时产物），重跑就失效。
已删除 wrapper 并把 .lnk 重新指向真正的 `restart_online_gallery.ps1`。

**版本号**：iOS `0.8.42/114` → `0.8.43/115`。Android 本次没改代码，不升。


## DSH-112 fix2 — 开机自启 .ps1 补 UTF-8 BOM（脚本原本根本跑不起来）

- 症状：`install-autostart.ps1` 一跑就报「表达式或语句中包含意外的标记」，脚本完全不可用
- 根因：这三个 .ps1 存成 **UTF-8 无 BOM**。PowerShell 5.1 会按 GBK 去读，
  中文/emoji 全变乱码（`✅ 已注册开机自启` → `鉁?宸叉敞鍐屽紑鏈鸿嚜鍚�`），
  这些乱码落在 `Write-Host "..."` 字符串里就变成语法错误
- 注释里的乱码还能侥幸跑（所以 `start_online_gallery_service.ps1` 一直能用），
  字符串里的直接挂 —— 这就是为什么现象这么迷惑
- 修法：给 `check_online_gallery.ps1` / `install-autostart.ps1` /
  `restart_online_gallery.ps1` 补 UTF-8 BOM（与仓库老脚本
  `build-local.ps1` / `copy-usb-apk.ps1` 保持一致）

**闸门 A14**：检查这三个 .ps1 的前 3 字节是否 `EF BB BF`。
- 自检：剥掉 `install-autostart.ps1` 的 BOM → A14 正确 FAIL（`install-autostart=False`）
- 改后 38/38 PASS

**版本号**：只动脚本和测试，**客户端版本号不动**。



## DSH-112 fix3 — 开机自启「两份入口抢同一个服务」+ restart 没真传 -Restart

两个都是**静默故障**：不报错，只是行为不对，所以一直没人发现。

### ① restart_online_gallery.ps1 注释说谎

- 注释写着「传 -Restart 保证幂等」，代码里是 `& $StartScript -Port $Port` —— **根本没传**
- 不带 `-Restart` 时：若旧进程还在监听且能应答，脚本直接打印「already running」就 return
- 后果：开机后服务继续用**旧代码**跑。`start_online_gallery_service.ps1` 是磁盘上的新代码，
  但跑着的还是昨天那个进程 —— 历史上 `thumb=1` 就是这么静默回落成发原图，
  手机端在线回收站直接卡死
- 修法：补上 `-Restart`（先 kill 旧监听者，再拉新进程），并把「为什么不能省」写进注释

### ② 启动文件夹里躺着两份开机自启

- `DeviceShareHub-OnlineGallery.vbs`（2026-09-20 那版的遗留）
- `DSH-OnlineGallery-AutoStart.lnk`（DSH-110 装的）
- 同一个服务、两份入口 ⇒ 开机瞬间并发抢 45835 端口
- 更要命的：`install-autostart.ps1 -Uninstall` **只删 .lnk**，
  卸载后 .vbs 照样把服务拉起来 —— 用户以为卸了，其实没卸
- 修法：`install-autostart.ps1` 的**注册 / 卸载两条路径**都顺手清掉历史遗留 .vbs（幂等）
- 本机已把那个 .vbs 送进回收站（`$IUZK5WI.vbs`，可恢复），启动目录现只剩一份入口

**闸门 A15**（新增，39 项）：
- `a15_restart_call`：`& $StartScript -Port $Port -Restart` 完整调用语句
- `a15_legacy_named`：install 脚本里出现 legacy .vbs 名 + `$LegacyVbsPath`
- `a15_legacy_cleanup`：`Remove-Item -LiteralPath $LegacyVbsPath` 出现 ≥2 次（注册 + 卸载）

判据粒度纪律（又一次踩到）：**`-Restart` 在注释里也出现了 3 次**，
只查裸子串的话把实现删光闸门照样 PASS ⇒ 改成查完整调用语句 + 正则定位 Remove-Item。

自检（源码级删除，不用 cp 备份 —— 安全中心会拦）：
- 删掉 `-Restart` → A15 FAIL（`restartCall=False`）
- 删掉注册路径的清 legacy → A15 FAIL（`legacyCleanup=False`）
- 反向 replace 还原 → PASS，且校验字节与原始完全一致

**版本号**：只动 Windows 脚本 + 测试，**客户端版本号不动**（Android 0.8.61/172、iOS 0.8.44/116）。



## DSH-113 — 局域网更新中转：手机连不上 GitHub，让电脑代取（**发布根本没送到手机上**）

### 症状（极具迷惑性）

- CI 全绿、包也发了、`latest.json` 上写的就是 `0.8.61/172`
- 但真机 `/api/online/phones` 上报的两台安卓机**全是 `0.8.58/169`**
- 用户的体感就是：「苹果的按钮还是没有」「怎么手机上还是旧的」

### 根因

手机端 `UpdateChecker.fetchManifest()` 会**先问电脑要** `lanServer + "/latest.json"`，
拿不到才回落 `raw.githubusercontent.com`。而实测：

| 路径 | 结果 |
|---|---|
| 电脑端 `/latest.json`（45835） | **404** —— 服务端压根没这个路由 |
| 本机直连 `raw.githubusercontent.com` | **10 秒超时**（`http_code=000`） |
| 本机走代理 7897 | 200，0.46s |

手机没有代理 ⇒ **永远拿不到清单** ⇒ 一直停在旧版本。
不是没发布，是**发布根本没送到手机上**。

### 修法

电脑有代理，让电脑当代购：`online_gallery_service.py` 新增

- `/latest.json`（同时兼容 `/altstore.json`）：走 7897 代理取 GitHub 清单，
  把 `apk_url` / `ios.ipa_url` 改写成局域网地址，**版本号和 sha256 原样保留**
- `/download/apk`、`/download/ipa`：代取安装包，按版本落磁盘缓存（两台手机只出网一次）
- `/api/online/status` 新增 `updateRelay` 健康快照 + 能力位 `lanUpdateRelay`

**客户端一行都不用改** —— Android 本来就优先问 LAN，拿到就用。
每次 app 回前台都会检查（`checkOnResume`，6 小时节流），下次打开就会升到 0.8.61。

### 中途踩的坑：自创判据把真包判废

第一版用「下载到的包必须 > 1 MB」当成功判据，结果 0.86 MB 的真 APK 被整包判废。
**判据应该是清单里本来就带的 sha256**，跟手机端校验的是同一个值。
实测中转拿到的包 sha256 与 GitHub 原包**逐字节一致**（`19d54a84…`）。

### 闸门 A16（40 项）

10 条判据，源码级删除自检三项全部正确 FAIL：
- 删 `/latest.json` 路由 → `route=False`
- 把 sha256 校验换成假实现 → `sha=False`
- 去掉代理 → `proxy=False`

判据粒度纪律（**第三次踩**）：`/download/apk`、`sha256` 这些串在注释里也出现，
只查裸子串的话删光实现照样 PASS ⇒ 一律查**完整语句**。

### 还没解决的半边：iOS 没有局域网更新通道

`AlbumUpdateChecker.swift` 里 **0 处** LAN 逻辑，只认 GitHub —— 而 iOS 本来就
不能自行安装 IPA（靠电脑侧载）。所以 iPhone 的更新仍然走**电脑装机**
（技能 `ios-sideload-bypass-sandbox`），本次不改造 iOS 客户端。



## DSH-114 — 扫描缓存**永远命中不了**：TTL 5 秒 < 单次扫描 5.2~10 秒

### 症状

手机每次连接/刷新都要在「正在连接电脑在线相册…」上**干等 8~11 秒**。
实测同一个接口间隔 7 秒连打三次：11.42 / 10.63 / 7.95 秒 —— **没有一次是快的**。

### 根因（一个非常隐蔽的算术错误）

`WorkScanner.scan()` 的缓存判据写死 `now - self._last_scan_time < 5.0`，
但**一次全量扫描本身就要 5.2~10 秒**（473 个作品：逐个读 `文案.txt` +
枚举图片 + 跑槽位守卫正则）。

> **扫描耗时 > 缓存时长 ⇒ 缓存刚写完就已经过期 ⇒ 缓存命中率恒为 0**

最直白的证据：

| | 耗时 |
|---|---|
| 改前：`scan()` 紧接着再 `scan()` | **5.244 秒**（本该是 0） |
| 改后：`scan()` 紧接着再 `scan()` | **0.0000 秒** |

也就是说，那个「5 秒缓存」从第一天起就没起过作用，而且因为不报错，
没人知道它坏了 —— 又是一个**静默故障**。

### 修法

TTL `5.0` → `SCAN_CACHE_TTL = 30.0`。

新鲜度**不靠时间，靠 DSH-110 的 watchdog**：它每 60 秒轮询一次，
一旦发现增删改就 `scan(force=True)` 主动作废缓存。所以 TTL 放宽到 30 秒
**不会**让手机看到更旧的数据 —— 之前 5 秒 TTL 也没有比 watchdog 更快。

顺带把服务 `version` 从 `1.0.0` 提到 `1.1.0`（行为对外可辨识）。

### 效果

同样间隔 7 秒打三次：`0.025s / 0.015s / 7.85s`
（第三次是被 watchdog 或手机端动作作废缓存后重扫，属正常）。
改前是 `11.42 / 10.63 / 7.95`。**三次里两次瞬时，改前零次。**

### 闸门 A17（41 项）

3 条判据：常量存在 / scan 用它 / 不许再出现写死的 `5.0`。
自检两项均正确 FAIL（把判据改回写死 5.0 → `ttlUsed=False`；把常量改回 5.0 → `ttlConst=False`）。

**回归**：服务端 29 项单元测试全过（放宽 TTL 没打破任何「改完立刻重扫」的用例）。



## DSH-115 — 中转出网代理不再写死 7897（Clash 端口会跳、节点会抽风）

### 症状

DSH-113 建的「局域网更新中转」忽然代取不到安装包：
`/download/apk` 只返回一个 **110 字节**的报错体
（`{"ok": false, "error": "<urlopen error [WinError 10054] ...>"}`）。
手机拿到它连体积校验都过不了，等于中转静默失效。

### 根因

`UPDATE_UPSTREAM_PROXY` 写死 `http://127.0.0.1:7897`。而：

- **Clash 混合端口会在 7890 / 7897 之间回跳** —— 2026-09-25 CDP 内容产线就因
  此整条停产过一次（守护环境变量停在 7890、实际端口跳到 7897）；
- 代理节点本身也会偶发掉线（本次实测 `WinError 10054 远程主机强迫关闭了一个现有的连接`，
  同一时刻 7890 正常、7897 抽风，几分钟后又自己恢复）。

写死任何一个端口，都会在它跳走/抽风时让中转**静默失效** —— 不报错，就是不给你包。

### 修法

出网改为**多候选轮试**：

1. 上次成功的代理（记在 `_UPDATE_PROXY_HINT`，典型情况下零额外开销）
2. 环境变量 `DSH_UPDATE_PROXY` 显式指定
3. `7897 → 7890 → 7891 → 7892`
4. 直连兜底（本机直连实测 10 秒超时，留着只为环境变化）

新增 `_update_fetch(req, timeout)`：第一个成功的赢并把地址记成下次提示；
清单和安装包**两处出网都走它**。`/api/online/status` 的 `updateRelay.proxy`
改为暴露**当前真正生效**的那个（原来是死的常量）。

### 闸门 A18（42 项）

6 条判据，源码级回退自检三项全部正确 FAIL：
- 把安装包出网回退成单点 opener → `noSingle=False`
- 删掉 7890 候选 → `twoPorts=False`
- 删掉候选常量 → `candidates=False`

⚠️ 自检踩到的坑：服务脚本是**纯 CRLF**，第一版变异串只写 `\n` 匹配不上，
脚本直接 assert 失败 —— 变异串必须带 `\r\n`。

**回归**：服务端 29 项单测全过。



## DSH-116 — 更新中转的安装包缓存只按版本落名（同版本重发 ⇒ 手机校验必失败）

**发现**: 2026-09-26（全屋巡检「看看具体状态」时抓到）
**影响端**: 服务端 `online_gallery_service.py`（局域网更新中转）

### 现象

中转看起来一切正常：`/api/online/status` 里 `downloads` 在涨、
`downloadFailures=0`、`lastError` 为空；手机也确实能下到 883308 字节的 APK。
但**装不上** —— Android `UpdatePackageValidator` 算出的 sha256 与清单里声明的
对不上，直接判「更新包校验失败」并把包删掉。
中转侧全绿，客户端侧永远失败，**没有任何一方报错**。

### 根因

缓存文件名只按版本号拼：`album-Android-0.8.61.apk`。
而 GitHub 会以**同一个 version_name** 重发**重新构建过**的包 ——
实测 v0.8.61 就被重发过一次：字节不同，体积却一模一样（都是 883308）。

于是缓存命中旧字节，配的却是新清单里的 sha256：

- 清单声明 `362908b0…`（GitHub 的 SHA256SUMS.txt 也是这个）
- 中转端出去 `45635c6a…`（上一次构建留下的旧字节）
- 旧的命中分支 `if isfile(...)` 读完**直接 return，完全不校验**

只有「缓存不存在、重新下载」那条路才校验 sha —— 而这条路永远走不到。

### 修法

1. `_update_cache_file(kind, version, sha)`：缓存名把 sha256 前 12 位编进去；
2. 命中分支也重算一遍 sha，不一致就 `os.remove` 后重新下载；
3. 不一致次数进 `_UPDATE_RELAY_STATS["shaMismatch"]`，当前端出去的包进
   `cachedSha` —— 两者都在 `/api/online/status` 的 `updateRelay` 里一眼可见。

### 闸门 A19（契约总数 43）

8 条判据，源码级回退 4 处全部正确 FAIL：

- 缓存名去掉 sha → `shaInName=False`
- 命中分支不校验 → `hitVerify=False`
- 不一致时不删旧文件 → `discard=False`
- 健康快照字段改名 → `health=False`

⚠️ 自检踩到的坑：变异串**不能是空串** —— 空串在文件里出现十几万次，
反向替换的锚点直接失效，还会把文件**留在变异态**。一律用「同长度改名」做变异。

**回归**：契约 43/43；服务端单测 29 项全过；实取 `/download/apk`
883308 字节，sha256 `362908b0…` 与清单、与 GitHub SHA256SUMS.txt 三方一致。

## 文档 — 局域网更新中转说明（2026-09-26）

- 新增 **`docs/LAN_UPDATE_RELAY.md`**：把 DSH-113~116 一次讲透 —— 为什么必须有它
  （电脑有代理、手机没有）、链路图、三个对外接口、清单里**改了什么 / 没改什么**
  （sha256 一个字节都不能动，否则手机必判废）、四条硬规则、DSH-116 详解与三套字节证据、
  健康自查（一条 curl + 三方 sha256 比对）、排障手册（症状→原因→确认→修）、验收清单。
- `README.md` 抬头版本号从 **0.8.44 / 0.8.25** 更正为 **0.8.61 / 0.8.44**，
  并新增「手机是怎么拿到新版本的」一节 + 指向新文档的链接。
  原文**完全没提局域网更新中转**，还写着「电脑不做定时轮询」，读起来会误导。
- `docs/MAINTAINER_HANDOFF.md` 顶部补 DSH-113~116 交接条目（一句话版 + 闸门 + 现状）。


---

## 服务端 v1.2.0 + Android 0.8.62 / 173 + iOS 0.8.45 / 117 - 2026-09-27 - DSH-117 / DSH-118：全库「上帝视角」审计后的健壮性批次

> **来源**：2026-09-26 用户要求「站在上帝视角把所有代码查一遍，两端有什么毛病、有没有功能缺失」。
> 审计结论里属于**同一个根因族**（炸了但查不到 / 慢了但查不到 / 两端口径不一致）的一并落到这里。

### DSH-117 服务端（online_gallery_service.py，v1.1.0 → v1.2.0）

| # | 问题 | 用户看到的现象 | 修法 |
|---|---|---|---|
| P0 | `WorkScanner._lock` 是普通 `Lock`，而 `get_work()` 已持锁时内部还要调 `scan()` 再拿一次同一把锁 ⇒ **自死锁** | 服务刚起、缓存还没建时，手机点开任意一个作品详情 ⇒ 整个 45835 端口永久卡死，不报错、不超时 | 换成 `threading.RLock()` |
| P0 | 根目录直出的扫描循环只有**外层**一个 `try`，任一作品目录读炸（权限 / 非法编码名 / 删到一半）就把整轮扫描全部吞掉 | 根目录直出的成品「整套凭空消失」，而且零报错；stage0 分支因为有内层 try 却安然无恙 —— 两端行为不一致 | 每个作品单独 `try`，失败只跳过它自己并留痕 |
| P1 | `send_json` 里 `json.dumps` 抛异常（目录名含代理项 / 非法 UTF-8） | 整条响应 500、连接被重置，手机端「列表空白、无任何报错」 | 三级降级：留痕 → `default=str` → 最小可解析错误体 |
| P1 | `/api/online/status` 每次都走全量 `scan()` | 手机每几秒探一次心跳，冷缓存单次要 5~10 秒；两三部手机同探就把服务打满，表现为「正在连接电脑在线相册…」一直转圈 | 新增 `snapshot_count()`：缓存已建立就只读计数，绝不触发扫描 |
| P1 | `refresh=1` 没有任何限速 | 下拉刷新连点、多部手机一起下拉 ⇒ 几秒内叠 N 次全盘扫描，请求堆积成假死 | 新增 `scan_throttled()`，HTTP 入口强制扫描最多 3 秒一次 |
| P2 | 默认 `ThreadingHTTPServer` 的 `request_queue_size` 只有 5 | 多部手机同时拉列表 + 缩略图，第 6 个连接被内核直接拒掉，服务端零报错 | 子类化：`daemon_threads=True` + `request_queue_size=128` |
| P2 | `/api/online/sync-phone-counts` 的 `hosts` 完全不校验 | 任何能访问 45835 的人都能让这台电脑当跳板去打任意地址（内网端口扫描 / 探测路由器·NAS·摄像头） | 新增 `_normalize_sync_host()`：只允许 10.x / 172.16-31.x / 192.168.x / 169.254.x，其余显式拒绝并返回 `rejected` |

配套 Debug 回传：`status` 新增 `scanErrors`（最近 50 条被跳过的扫描异常，含 tag / path / 异常类型）与
`scanThrottle`（限速阈值 + 已拦截次数）。这两个数 > 0 就是响铃，不是噪音。

### DSH-118 客户端（Android + iOS）

**Android**

| # | 问题 | 现象 | 修法 |
|---|---|---|---|
| P0 | `ACTION_REFRESH_STATUS` / `ACTION_DISCOVER_PEERS` 用 `startForegroundService()` 拉起，却只置标志位就 `return START_STICKY` —— 5 秒内没有 `startForeground()` | Android 8+ 抛 `ForegroundServiceDidNotStartInTimeException` 直接杀进程：用户看到「点一下闪退」；即便侥幸不崩，`ensureNetworkLoops()` 没调 ⇒ 信标/接收循环压根没起，在线状态永远不刷新 | 抽出 `ensureForegroundAndLoops()` 三件套，两个分支都必须调用 |
| P0 | `GalleryShareBridge.publish()` 直接用 `RELATIVE_PATH` / `IS_PENDING` / `VOLUME_EXTERNAL_PRIMARY`（**均为 API 29+**），而 `minSdk = 26` | Android 8/9 设备上运行时抛 `NoSuchFieldError`（编译期不报错，CI 永远发现不了）⇒ 「一点分享立刻闪退」 | 加 `SDK_INT < Q` 分支，走 `publishLegacy()`：写公共 Pictures 目录 + 手动 `scanFile`（严格先写完整文件再索引） |
| P1 | `downloadWorkImages` 原图**直写最终文件** | 中途失败（Wi-Fi 断 / 磁盘满 / App 被杀）会留下一个「名字符合预期但内容残缺」的文件；下一轮 `exists() && length() > 0` 判定会当成成品复用 ⇒ 用户看到半张图 / 打不开的图，全程零报错 | 与缩略图链路同口径：`.part` 临时文件 + `sync` + 原子 `renameTo`，失败即删；跨分区 rename 失败时退化为显式拷贝 |
| P1 | `OnlineListCache` 全部只 `Log.w` | logcat 会被系统随时清空 ⇒ 「秒开为什么没生效」永远查不到现场 | 快照写失败 / 改名失败 / 读失败三处补 `DiagnosticLog.write` |
| P1 | `DiagnosticLog` 只有带 `Context` 的重载，而 `DocumentTreeExporter` / `TransferClient` 这类静态工具类拿不到 Context | 这两条链路**完全零留痕**：导出失败只有弹窗、传送失败只有 throw，磁盘上什么都没留下 | 新增「无 Context」重载 + 进程级缓存 `ApplicationContext`（只存 app context，不持有 Activity，不泄漏） |

**iOS**

| # | 问题 | 现象 | 修法 |
|---|---|---|---|
| P0 | `RemoteIdentity.loadKey` 用 `result as! SecKey` 强制解包 | `SecItemCopyMatching` 成功 ≠ 返回的一定是 `SecKey`（存在同 `applicationTag` 的证书/通用密码项时会命中别的类型）⇒ 直接崩溃，且只在特定机型 + 特定历史数据下复现 | 先判 `CFGetTypeID(key) == SecKeyGetTypeID()`，类型不对就当没取到，走重新生成分支 |
| P1 | `RemoteRelayClient` 两处 + `OutgoingTransferClient` 一处 `semaphore.wait()` **无超时** | 对端设备断连 / 息屏 / 切后台导致回调不来 ⇒ 线程永久挂住，界面停在「正在下载…」转圈，既不报错也不超时，只能杀 App | 全部改成 `wait(timeout:)`，超时即 `task.cancel()` 并显式抛错（用户看见「对方 N 秒无响应」而不是无限等待） |
| P1 | `ContentView` 分享前本地写盘用 `try? payload.write(...)` | 写盘失败（磁盘满 / 目录只读 / 名字非法）被静默吞掉，而 URL 仍被记进结果 ⇒ 后续分享指向**根本不存在**的文件，用户只看到「分享失败」 | 改 `do/catch`，失败留痕并跳过该文件 |
| P1 | `TransferViewController` 用 target-action 版 `Timer`（强引用 target），而 `invalidate()` 写在 `deinit` 里 | `deinit` 永远不执行 ⇒ 定时器永不失效：页面关掉后仍在每 2 秒扫一次局域网，控制器与整棵视图树一起泄漏 | 改 block 版 + `[weak self]` |
| 口径 | 图片回收站目录名 iOS `.图片回收站` vs Android `.image-trash` | 同一作品两端各算一套，跨端对账 / 备份还原会对不上 | 统一成 `.image-trash`（写入用新名）；读取**兼容旧名**，老用户已删的图不会凭空消失 |
| 口径 | 字数统计 iOS 用 `.count`（字形簇），Android 用 `String.length()`（UTF-16 码元） | 同一个空壳判据（< 30 字）两端结果不同：一端判废一端放行 | iOS 改 `.utf16.count` |
| 口径 | iOS 详情页多一个「🚀 一键直接发布」按钮 | Android 在这一态下只有一行提示、没有按钮；且「直接发布」名不副实 —— iOS 只能拉系统分享面板，并不能直接发到小红书/抖音 | 移除该按钮 + `publishAllImages()`，改为对齐 Android 的提示文案；工具栏按钮改名「分享所选 N 张」；确认按钮措辞统一为 Android 的「继续分享」 |

### 闸门与自检（全部「改前 FAIL → 改后 PASS」）

| 闸门 | 判据数 | 源码级变异自检 |
|---|---|---|
| A20 服务端可重入锁 + 单目录异常不连坐整轮 | 5 | 2 项回退全部 FAIL |
| A21 心跳只读计数 + refresh=1 限速 | 6 | 2 项回退全部 FAIL |
| A22 回写接口私网白名单 + 监听队列 | 7 | 2 项回退全部 FAIL |
| A23 两端口径统一（回收站名 / utf16 / 去掉名不副实的入口） | 6 | 4 项回退全部 FAIL |
| A24 崩溃 / 挂死 / 静默失败必须留痕 | 8 | 8 项回退全部 FAIL |
| C8（**修正判据**：按形状判定，不再只看字面） | 2 | 1 项回退 FAIL |

合计 **19 项源码级变异自检全部 FAIL 且逐字节还原**；`parity_ios_android.py` 48/48；
服务端单测 29/29；Android 全量 `javac` 除「程序包 R 不存在」（Gradle 才生成）外**零语法错误**。

**版本号**：服务端 v1.1.0 → **v1.2.0**；Android 0.8.61/172 → **0.8.62/173**；iOS 0.8.44/116 → **0.8.45/117**。


## DSH-120 — Windows 便携版发布：取地址 KeyError + 中文文件名被 artifact 静默截断（2026-09-27）

### 背景

DSH-119 补二给 CI 加了「Windows 便携版也进 Release」。第一跑就暴露两个问题：
一个是明红（好查），另一个**全程零报错** —— Release 上出现了一个名字残缺的附件。

### 问题 1：取下载地址 KeyError（CI 直接红，发版链断）

| 项 | 内容 |
|---|---|
| 现象 | `publish-gallery-updates` job 报 `KeyError: 'browser_download_url'`，整个发版链断 |
| 根因 | `gh release view --json assets` 走的是 **gh 模板字段**，asset 对象里叫 `url`；`browser_download_url` 是 **REST API** `/releases/.../assets` 的字段名。两套 API 面字段名不同，写错即 KeyError |
| 旁证 | `UpdateChecker.java` 里那份 `optString("browser_download_url", "")` 是对的 —— 它走的是 REST API。所以「同一个名字，一处对一处错」 |
| 修法 | 改成取 `url` 字段；拿不到时兜底按 `https://github.com/{repo}/releases/download/{tag}/{file_name}` 拼；最后**必须 curl 到 200 才往下走** |

### 问题 2：中文文件名被 artifact 中转截断（**不报错，静默损坏**）

| 项 | 内容 |
|---|---|
| 现象 | Release 上的 Windows 附件叫 `-Windows-V4.3.30.exe`，中文前缀「文件收发中控」整段丢失；而 CI 日志里打印的还是完整中文名 |
| 根因 | `windows-portable` job 在 **Windows runner** 上传 artifact，`publish` job 在 **Linux runner** 下载；非 ASCII 文件名在这一跳被截断（GitHub artifact 服务对非 ASCII 文件名不可靠） |
| 危害 | 不红、不报错：文件照样上传、sha256 照样对、日志照样打印完整中文名，**只有 Release 页面上那个附件名是残缺的** —— 典型静默故障 |
| 修法 | 发布前统一改成 ASCII 名 `DeviceShareHub-Windows-V{版本}.exe`，内容字节不变，改名后**断言 sha256 一致**；`使用说明.md` 同样按 ASCII 名 `USAGE-Windows.md` 重新落一份 |
| 自愈 | 每次发布顺带删掉本 tag 下「`.exe` 结尾且名字 ≠ 本次发布名」的旧附件，历史遗留的残缺附件自动清掉；正常附件不会误伤 |

### 顺带

- Release 现在同时提供 `USAGE-Windows.md`（电脑端使用说明），跟 `device-share-hub-source-<版本>.zip` 一样，不用再去主仓库翻 README。

### 验证（`_verify_workflow_dsh120.py`，全绿）

| 判据 | 结果 |
|---|---|
| YAML 块标量完整性（`yaml.safe_load` 后 run 块 258 行首尾完整） | PASS |
| `bash -n` 语法检查 | PASS |
| 取 URL 片段喂真实 `gh release view` 返回能取到 `url` | PASS |
| 取不到时返回空串 ⇒ 走兜底拼 URL 分支 | PASS |
| **旧写法喂同一份数据确实抛 `KeyError`**（证明修复是真修，不是假绿） | PASS |
| 清理片段只列被截断的旧 exe，不误删正常 apk / 本次发布的 exe | PASS |
| 否定判据只看代码行（注释里提 `browser_download_url` 不算违规） | PASS |
| 改名后断言 sha256 不变 / 拿不到下载地址直接红 | PASS |


### DSH-120 补充（第二轮，2026-09-27）

第一轮的修法只改对了一半：改用 `url` 字段后确实取到地址了，但**清理残留附件时又红了** —— `gh: Not Found (HTTP 404)`。

| 项 | 内容 |
|---|---|
| 现象 | 改名 + 上传都成功了（Release 上已出现 `DeviceShareHub-Windows-V4.3.30.exe`），但清理历史残缺附件时 404，整个 job 挂掉 |
| 根因 | **混用了 gh 的两套 API 面**：`gh release view --json assets` 走 GraphQL，给的 `id` 是 `RA_...` **节点 ID**；而 REST 删除接口 `releases/assets/<id>` 要的是**数字 ID** |
| 实测证据 | `gh api -X DELETE .../assets/RA_kwDOTcht984jPLCm` ⇒ `404 Not Found`；`gh api -X DELETE .../assets/591179942` ⇒ `204` 成功（顺手把历史残留清掉了） |
| 修法 | **只走一套，不混用**：assets 清单统一取自 `gh api repos/{repo}/releases/tags/{tag}`（REST），id 是数字、下载地址字段叫 `browser_download_url`；删除与取 URL 共用同一份清单，只调一次 API |
| 顺序陷阱 | 清单必须在 `gh release upload` **之后**取，否则本次新传的附件不在列表里（闸门里加了行号先后断言） |

两轮合起来看：同一个工具的两套 API 面，**字段名和 ID 形态都不一样**。要么全走 A 面，要么全走 B 面 ——
混用的后果不是「可能出错」，而是必错。仓库里 `UpdateChecker.java` 用 `browser_download_url` 是对的，
因为它走的是 REST 面。

## DSH-120-B — C++ 测试里 20 条判据一直在空跑（Release 下 assert 被编译掉）（2026-09-27）

| 项 | 内容 |
|---|---|
| 现象 | `content_store_tests`（8 条）+ `send_to_integration_tests`（12 条）用 `assert(...)` 做判据，CI 每次报 `4/4 passed` |
| 根因 | CI 编的是 **Release**（预定义 `NDEBUG`），`assert` 被预处理器**整段编译掉** ⇒ 这 20 条判据一条都没执行，测试只是「跑一遍业务逻辑然后 return 0」 |
| 危害 | **假绿**。比没闸门更危险 —— 没闸门你知道要补，假闸门给的是假的安心（DSH-119 已记账，本条是修复） |
| 修法 | 抽 `tests/test_check.h` 提供 `CHECK` / `CHECK_MSG` / `Finish()`（普通函数，不受 `NDEBUG` 影响）；三个测试文件改用 CHECK；收尾走 `return dsh_test::Finish(...)` 把失败翻译成退出码 |
| 防复发 | 新增闸门 `scripts/check-cpp-test-assertions.py`（已挂 CI），盯的是「闸门有没有真在跑」而不是「代码对不对」：①禁用 `assert` ②禁用 `<cassert>` ③必须有失败返回非 0 的出口 ④断言数 ≥ 3 ⑤每个 `tests/*.cpp` 都必须被 `add_executable` + `add_test` 注册（没注册 = 永远不跑） |
| 变异自检 | 5 项退回坏版本 ⇒ **5/5 FAIL** 且逐字节还原 |
| 意外收获 | 变异自检当场抓出**闸门自己的假绿**：扫 CMakeLists 时没跳过 `#` 注释行，把 `add_test(...)` 注释掉后正则照样匹配得到 ⇒ 闸门不响。已加 `strip_cmake_comments()` 修掉 |


## DSH-121 — 电脑端永远收不到更新提示：拿手机端版本号跟电脑端版本号比（2026-09-27）

### 现象

用户：「我一直觉得这个电脑客户端需要升级」。而客户端的「检查更新」永远回「当前已是最新版本」。

### 根因

`CheckForUpdates()` 读的是**主仓库** team-video-workflow 的手工 Release tag，再拿它跟
`APP_VERSION` 比。两个坑叠加：

| # | 坑 | 后果 |
|---|---|---|
| ① | 主仓库的 Release 是**人手发**的，CI 不会更新它 | 忘了发就永远停在旧版本（实测停在 V4.3.29，而代码当时已经是 V4.3.30） |
| ② | 一旦那个 tag 不是 Windows 版本（比如手机端的 v0.8.63） | `4.3.30 > 0.8.63` ⇒ 永远判「已是最新」，用户从此再也收不到电脑端更新提示，**全程零报错** |

### 修法

真源换成一个：**发布仓库 gallery-updates 的 `latest.json` 里的 `windows` 段** —— 那是 CI
每次发版自动写的（DSH-120 加的）。判定逻辑抽到 `src/update_check.{h,cpp}`（纯逻辑、可单测），
原来的 GitHub Release 检查保留为兜底，并在清单不可比时把原因一起报出来。

### 新增判据（tests/update_check_tests.cpp）

| 判据 | 说明 |
|---|---|
| **口径错配守卫** | 当前版本比清单新**且主版本号不同** ⇒ 判定口径错配、拒绝比较，而不是静默说「已是最新」 |
| 主版本升级不被误伤 | 4.3.30 → 5.0.0 必须正常报更新 |
| windows 段缺失 / 版本号为空 | 说「不知道」，不说「没有更新」 |
| 嵌套对象里的同名键 | `{"ios": {"windows": {...}}, "windows": {...}}` 必须取**顶层**那个 |
| 前缀键 `windows_note` | 不能被当成 windows 段 |
| 字符串里的括号 | `"a}b"` 不能参与配对（陷阱要用不平衡括号，平衡的话陷阱失效） |

### 验证

本机没有 MSVC / g++，**CI 是唯一的真编译闸门**。所以分三层：

| 层 | 手段 | 结果 |
|---|---|---|
| 判据设计有区分度 | `_verify_update_check_logic.py`：Python 逐行复刻 C++ 逻辑，用开关翻转模拟「判据被去掉」 | 5 项变异中，去掉任意一条判据，对应断言都会失效 |
| C++ 里确实有这些判据 | `scripts/check-cpp-test-assertions.py` + 静态自检 | 全绿 |
| 真编译真运行 | CI 的 `ctest`（新增 `update_check_tests`） | 见 CI |

### 顺带修的

- **新闸门当场抓到未注册的测试**：`update_check_tests.cpp` 建好但还没写进 CMakeLists 时，
  P5 判据（每个 `tests/*.cpp` 都必须被 `add_executable` + `add_test` 注册）直接红了 ——
  而且挂在昂贵的 vcpkg 构建**之前**。这正是设计 P5 的目的。
- **闸门自己先红了一次（我自己的 bug）**：脚本打印中文在 Windows runner 上
  `UnicodeEncodeError`（默认 stdout 是 cp1252）。已加 UTF-8 输出兜底。
  并新增 **P7 判据**扫全仓，顺带抓出另外 3 个脚本（`create-desktop-shortcuts.py` /
  `phone_sync.py` / `test_online_gallery_service.py`）缺同样的兜底，一并修掉。
- `content_store_tests` 没加 `/utf-8`：它里面有 `L"D:\素材库"` 这类中文宽字符串，没有这个
  选项 MSVC 按 GBK 解释源文件字节 ⇒ 宽字符串其实是错的，但测试只断言「存进去再取出来相等」，
  两边都错照样过 —— 静默错误。已给所有测试 target 补上 `/utf-8`。

**版本号**：Windows V4.3.30 → **V4.3.31**。

## Windows V4.3.32 - 2026-09-27 - 电脑客户端升级：设置窗口能滚能缩放 + 在线手机面板 + 桌面快捷方式（DSH-122 / DSH-123 / DSH-125）

**影响端**：仅 Windows 电脑端（`windows-native/`），手机端与服务端无改动

### DSH-125 — 设置窗口底部点不到（先修，因为它挡住了后面要加的东西）

| 项 | 内容 |
|---|---|
| 现象 | 设置窗口写死 760×900，**且不可缩放**；内容底部在 y=864 |
| 后果 | 1366×768 / 1440×900 笔记本上，窗口比屏幕工作区还高 ⇒ 底部「常规与软件」整组和「关闭」按钮掉到屏幕外，拉不回来，也没有滚动条 |
| 为什么之前没暴露 | 开发机都是 1080p 以上的大屏，900px 刚好放得下 |

改动：

- 初始尺寸按 `SystemParametersInfoW(SPI_GETWORKAREA)` 自适应：`height = clamp(工作区高 - 60, 480, 900)`。
  拿不到工作区时退回 1280×800，绝不能算出 280px 宽的窄条。
- 窗口样式加 `WS_THICKFRAME | WS_MAXIMIZEBOX | WS_VSCROLL` ⇒ 可以缩放、可以最大化、能滚动。
- 内容高度**常量化**（`kSettingsContentBottom`），滚动时按「初始 y − 偏移量」整体平移所有子控件。
- `WM_GETMINMAXINFO` 设最小 620×420，防止被拉成什么都看不见的小条。
- 控件初始 y 在 `WM_CREATE` **全部建完之后**才记录 —— 早一步会漏掉后面建的控件，那些控件滚不动。

### DSH-122 — 「在线手机」面板：服务端接口早就有了，客户端没入口

服务端本来就有 `GET /api/online/phones`（扫 /24 找在线手机）和
`POST /api/online/sync-phone-counts`（把手机本地分享次数回写到电脑），
但**客户端源码里这两个字符串一次都没出现过** —— 想看「哪台手机在线」只能自己去跑
`scripts/phone_sync.py`。

新增 `src/phone_panel.{h,cpp}`，设置窗口加一组「在线手机（看谁在看你的电脑相册）」：

| 元素 | 说明 |
|---|---|
| 状态行 | 在线几台 · 扫描时间；有非本产品占端口时会另说一句；一台都没有时说明前提（同网段 + App 在前台） |
| 设备列表 | 一台一行：`IP:端口  设备名（机型） V版本 · 手机内 N 个作品`；未验证的会带上具体原因 |
| **刷新** | 丢掉服务端 30 秒缓存，重扫整个 /24（要等几秒） |
| **预演同步** | 干跑：只报告会回写哪些，**不落盘** |
| **同步次数** | 真落盘，把手机端分享次数补回电脑端元数据 |

边界（照抄服务端，客户端不另起一套口径）：**只补次数不搬文件**、**只增不减**。

### DSH-123 — 桌面快捷方式一键生成

`scripts/create-desktop-shortcuts.py` 原本要手动跑、还依赖 pywin32。
新增 `src/desktop_shortcut.{h,cpp}`，直接用 `IShellLink` COM 生成，设置窗口
「常规与软件」里加了「桌面快捷方式」按钮。

- 三个入口：启动 / 状态 / 开机自启，图标各不相同（图标一样桌面分不清）。
- 「启动」用最小化窗口：那是后台服务，弹黑框会被当成崩溃顺手关掉。
- 图标名与描述不含 emoji，并有 `HasSurrogatePair()` 守卫兜底。
- 目标 .cmd 不在时会明确标注「⚠ 双击会失败」—— 这种 .lnk 建得出来但点了没反应，
  属于典型静默失效。

### 新增判据

| 文件 | 覆盖 |
|---|---|
| `tests/phone_panel_tests.cpp` | 真实面板解析、6 条陷阱、拒绝非面板数据、文案口径、同步结果、请求体转义 |
| `tests/desktop_shortcut_tests.cpp` | spec 拼装、目录带尾斜杠、emoji 守卫、空 spec 早退 |

6 条陷阱分别是：①嵌套 `devices` ②值里不平衡右括号 ③值里转义引号
④设备对象内嵌子对象同名字段 ⑤多台设备字段串台 ⑥光有 `{"ok":true}` 不算面板数据。

### 验证

本机没有 MSVC / g++，**CI 是唯一的真编译闸门**，所以分三层：

| 层 | 手段 | 结果 |
|---|---|---|
| 判据有区分度 | `_verify_phone_panel.py`：Python 逐行复刻解析核心，用开关翻转模拟「守卫被去掉」 | 6 条陷阱**逐个关掉对应守卫 ⇒ 6/6 全部 FAIL**，还原后回绿 |
| C++ 里确实有这些判据 | `scripts/check-cpp-test-assertions.py`（P1–P7） | 全绿，7 个测试目标全部已注册 |
| 真编译真运行 | CI 的 `ctest` | 见 CI |

### 意外收获：复刻器抓出一个会让全部解析失效的真 BUG

`ObjectBody()` 里 `depth` 初值给了 1，但循环又从 `{` 本身开始扫了一遍 ⇒ depth 变成 2，
结尾的 `}` 永远回不到 0 ⇒ **任何响应都会被判成「不是合法 JSON」**。
这个 bug 在 CI 编译之前发现不了，而 Python 复刻等价实现时当场暴露。

### 两条造陷阱的教训（本轮现踩）

1. **陷阱数据必须先验证「坏实现确实会挂」**。第一版陷阱 4 写的是「值里出现 `devices` 字样」，
   但 JSON 字符串值里的字面引号必须前置反斜杠 ⇒ `"devices"` 这个子串**在字符串值里根本不可能出现**
   ⇒ 连最笨的子串搜索都匹配不到 ⇒ 判据白过。改成「设备对象内嵌子对象同名字段」才真正有区分度。
2. **陷阱要带不平衡括号。`a}b{c` 左右抵消，不带字符串感知的实现也能误打误撞配对成功**（第二次栽）。

**版本号**：Windows V4.3.31 → **V4.3.32**。

## Windows V4.3.33 - 2026-09-27 - 服务日志自动轮转 + 客户端一键查看（DSH-126 / DSH-127）

**影响端**：Windows 电脑端（`windows-native/`）+ 在线相册服务（`scripts/online_gallery_service.py`）

### DSH-126 — 服务日志无上限增长（服务端，治本）

| 项 | 内容 |
|---|---|
| 现象 | `scripts/online_gallery_service.log` 是 stdout/stderr 重定向出来的，**纯追加、没有任何上限** |
| 后果 | 服务是 7x24 常驻进程，跑上几周就是几百 MB 甚至 GB 级；而这个文件就在 scripts 目录里，磁盘被自己吃光也没人发现（实测 2026-09-27 已 1MB） |
| 为什么之前没人管 | 故障表现是「磁盘慢慢变少」，没有报错、没有崩溃，谁也不会往服务日志上想 |

改动：

- 新增 `rotate_log_if_needed(path, max_bytes, backups)`：超过阈值就走一遍改名链条
  `x.log -> x.log.1 -> x.log.2 -> x.log.3`，最老的踢掉。
- 新增 `RotatingLogStream`：接管 `sys.stdout` / `sys.stderr`，写满阈值自动切。
  **写和切共用一把锁** —— 服务是 `ThreadingHTTPServer`，print() 会同时从好几个线程进来，
  而轮转要关掉旧文件再开新的，撞上就会往已关闭的句柄里写。
- 阈值：`LOG_MAX_BYTES = 8MB`、`LOG_BACKUP_COUNT = 3`、`LOG_CHECK_EVERY_CHARS = 200000`
  （每累计 20 万个字符才 `stat` 一次磁盘，不能每条日志都碰一次）。
- **启动时先切一次**：上次跑大的文件别一直顶着等写满 20 万字符。

### DSH-126-B — 两个都是「静默失效」，靠变异验证才逼出来

| # | 错法 | 后果 | 修法 |
|---|---|---|---|
| 1 | 在文件**还开着**的时候 `os.replace` | Windows 上直接 PermissionError，而本类异常一律吞掉 ⇒ **日志永远轮转不了且零报错** | 顺序必须是「先关 -> 再切 -> 再开」（跟 Linux 上「先改名再关」的直觉相反） |
| 2 | 轮转后 `open()` 失败没兜底 | 磁盘满 / 目录被删 / 权限变了 ⇒ 异常冒出 `print()` ⇒ `ThreadingHTTPServer` 的请求线程直接挂 | 降级到 `os.devnull`。日志没了能忍，服务挂了不行 |

这两条**都不是靠读代码看出来的**，是跑变异验证时测试没过才暴露的 —— 第一版实现
在真机上「看起来在轮转，磁盘上文件却一直在涨」。

### DSH-127 — 客户端一键查看服务日志

设置窗口「在线相册服务」里加了「日志」按钮，右边还显示日志当前多大：

- 点「日志」用系统默认的程序打开（`ShellExecuteW` + `open`，不写死 notepad ——
  用户可能装了别的编辑器）。
- 大小那一行跟服务状态一起每 5 秒刷新；服务从没跑过时显示「日志 暂无」。
- 日志路径优先取「已配置的脚本路径」的父目录，没配置过再按 exe 位置逐级向上找。

### 新增判据与验证

`scripts/test_online_gallery_service.py` 新增 `TestLogRotation`（10 条），
服务端套件 **29 -> 39 项全绿**。

| # | 判据 |
|---|---|
| 01-03 | 改名链条 / 没超阈值一刀别切 / 文件不存在时是 no-op |
| 04-05 | 备份链顺序（`.1` 最新） / 备份份数封顶 3 份，最老的被踢 |
| **06** | ★核心★ **通过流写入必须真的会轮转** —— 专抓「文件开着改不了名」的静默失效 |
| 07-08 | 没到阈值不能切 / 切完之后必须继续往新文件里写 |
| **09** | 重开失败必须降级，不能把调用方炸掉 |
| 10 | 默认阈值量级合理（1MB ≤ 单文件上限 ≤ 64MB） |

**闸门有效性（不是绿色就算数）**：`_verify_dsh126.py` 造了 5 个错误实现，
逐个确认测试会 FAIL 再逐字节还原：

| 变异 | 期望 | 实际 |
|---|---|---|
| M1 阈值判定反转（`<` 改 `>`） | FAIL | FAIL（5 条挂） |
| M2 `_rotate` 先 flush 不 close（回到静默失效） | FAIL | FAIL |
| M3 备份链改成正序 | FAIL | FAIL |
| M4 阈值放大 10 万倍（永远不触发） | FAIL | FAIL |
| M5 去掉「重开失败降级」 | FAIL | FAIL |

**5/5 全部被抓到**，还原后 sha256 与原始一致、回归回绿。

**版本号**：Windows V4.3.32 → **V4.3.33**。

## 服务端 DSH-128 - 2026-09-27 - 「作品移走登记表」只增不减，常驻内存单调增长

**影响端**：仅在线相册服务（`scripts/online_gallery_service.py`）。
客户端（Windows / Android / iOS）无改动，**Windows 版本号保持 V4.3.33**。

### 问题

`WorkScanner._moved_works` 是「作品被移走之后还能按 id 找回原图」的登记表。
它在 `__init__` 里初始化之后**只增不减**：

| 往里塞 | 往外拿 |
|---|---|
| 扫阶段目录（`_scan_stage_folder`，每条作品都登记） | restore 回「已发送0次」时 pop 一条 |
| 按 id 定位（`resolve_stage_work`） | —— |
| 作品被移走（use-work / 移垃圾库 / restore） | —— |

服务是 7x24 常驻进程 ⇒ 这个字典单调增长，跑几个月就是上万条。

关键在**每条存的是什么**：不是路径字符串，而是**完整作品对象**，含
`copyText`（V4.5 全系 11 个版本的文案）和 `images` 列表 —— 单条几 KB 到十几 KB。
所以这不是「多占几 KB」，而是常驻内存单调涨到**上百 MB**，且零报错。

### 修法

- 新增 `WorkScanner.prune_moved_works(limit=None)`：清掉路径已不存在的条目，
  并把总量压回 `MOVED_WORKS_LIMIT = 800` 以内。
- 挂在 `scan()` **真正全盘扫描的收尾**，不挂缓存命中的提前返回路径上
  （清理要 stat 每一条，没必要在高频短路径上反复跑）。

### ⛔ 判据只能用「路径还在不在」

**绝不能**按「这次 scan 的结果里有没有」来删 —— `scan()` 只扫「已发送0次」，
而 `_moved_works` 里登记的绝大多数是「已发送1次」/「垃圾作品」里的作品，
按 scan 结果删会**当场误删一大片**，把「移走后取原图」的兜底直接干掉。
路径都没了的条目本来就救不了任何请求（`get_work()` / `image_name_index()`
里也都有 `os.path.exists` 校验），留着只是白占内存。

### 判据与验证

`scripts/test_online_gallery_service.py` 新增 `TestMovedWorksPruning`（7 条），
服务端套件 **39 -> 46 项全绿**。

| # | 判据 |
|---|---|
| 01-03 | 陈旧条目清掉 / **路径还在的一条都不能删** / 混合场景只清陈旧的 |
| 04 | 超过上限要压回来（limit 做成可注入参数，测试不必造上千个目录） |
| 05 | 真的扫一轮之后会被清掉（证明清理挂在了扫描路径上） |
| 06 | 幂等：连清两次结果不变 |
| 07 | 默认上限量级合理（100 ≤ limit ≤ 5000） |

`_verify_dsh128.py` 造 4 个错误实现，逐个确认会 FAIL 再逐字节还原：

| 变异 | 期望 | 实际 |
|---|---|---|
| M1 `prune` 直接 `return 0`（等于没清理） | FAIL | FAIL（5 条挂） |
| M2 判据反转（删活着的、留陈旧的） | FAIL | FAIL（6 条挂） |
| M3 去掉上限压制 | FAIL | FAIL |
| M4 去掉 `scan` 里的清理调用 | FAIL | FAIL |

**4/4 全部被抓到**，每轮 sha256 与原始一致，还原后回归回绿。

### 事故：变异脚本被 SIGTERM 打断，把源文件留在了变异态

第一轮跑 `_verify_dsh128.py` 时前台 120 秒超时被 `SIGTERM` 杀掉。
**`try/finally` 里的还原没有执行** —— SIGTERM 默认直接终止进程，不抛异常。
结果 `if extra > 0:` 被换成 `if False:` 留在了源文件里（size 少了 4 字节），
得专门写 `_restore_dsh128.py` 反向替换才救回来（不能用 `git checkout`，
因为 DSH-128 的改动还没 commit，那样会把改动一起丢掉）。

已加固：变异脚本注册 `SIGTERM` / `SIGINT` 处理器，收到信号先还原再退出；
并且这类脚本一律**后台运行**（跑 6 轮测试约 3.5 分钟，远超前台超时）。

## 服务端 DSH-129 - 2026-09-27 - 缩略图「单飞登记表」只增不减，常驻进程慢泄漏

**影响端**：仅在线相册服务（`scripts/online_gallery_service.py`）。
客户端（Windows / Android / iOS）无改动，**Windows 版本号保持 V4.3.33**。

### 问题

缩略图生成是 CPU 密集活，所以 `build_thumbnail_bytes()` 用「每个缓存键一把锁」
做**单飞**（同一张图并发生成时只让一个线程真正跑 PIL，其余等结果）。

但登记表 `THUMB_INFLIGHT` 从模块加载之后就：

| 往里塞 | 往外拿 |
|---|---|
| `_inflight_lock()` 每次调用都 `THUMB_INFLIGHT[key] = lock` | **全文件没有任何一行** |

键是 `md5(路径_mtime)` ⇒ 每请求过一张新图、或某张图的 mtime 变了，就**永久多一条**。
服务 7x24 常驻，跑几个月堆出几万个锁对象，单调增长、**零报错零日志**。

同类问题还有一张 `_phone_sync_last`（手机「顺手回读」的冷却表，按 IP 记录）：
手机 DHCP 每换一个 IP 就永久留一条。单条只有几十字节，但同属「没人负责往外拿」。

> 这两条都是同一条排查手法挖出来的：**凡是在常驻进程里「往容器里加东西」的代码，
> 都去问一句「谁负责往外拿」**。答不上来就是慢变量隐患。

### 修法

- 登记表的值从「裸锁」改成「带引用计数的票」：`{"lock": ..., "users": N}`。
  `_inflight_acquire()` 时 +1，`_inflight_release()` 时 -1，**归零才真正删除**。
- `build_thumbnail_bytes()` 的调用点用 `try/finally` 包住 —— 失败路径
  （图打不开 / PIL 抛异常）也必须 release。
- 新增 `prune_inflight_entries(limit)` 作**兜底安全网**（正常路径走不到），
  `MAX_INFLIGHT_ENTRIES = 2000`。
- 手机冷却表抽出 `_prune_phone_sync_cooldown(now, cooldown)`，挂在心跳路径上。

### ⛔ 最关键的一条：不能按 LRU / 上限直接删

删掉一把**还有线程正在等**的锁，单飞保护会**静默失效** —— 不报错、不崩溃，
只是同一张图被重复生成，CPU 白白翻倍。这种 BUG 几个月都查不出来。

所以：

- `prune_inflight_entries()` **绝不动 `users > 0` 的条目** —— 宁可超限也不破坏单飞；
- 它只是兜底，真正的回收靠引用计数归零。

### 健康可见性

`thumbnail_health()`（/api/online/status）新增三个字段：

| 字段 | 含义 |
|---|---|
| `inflightEntries` | 登记表当前条目数（**正常应该在请求结束后回落到 0**） |
| `inflightInUse` | 当前有多少线程正引用着 |
| `inflightLimit` | 安全网上限 |

它之前能潜伏数月，一半的原因就是**没有任何出口暴露它**。

### 判据与验证

`scripts/test_online_gallery_service.py` 新增 `TestThumbInflight`（11 条），
服务端套件 **46 -> 57 项全绿**；三端对等闸门 **49/49**。

| # | 判据 |
|---|---|
| 01-03 | release 后条目真删 / 还在用时留着 / 两个调用方拿到**同一把锁**且只占一条 |
| 04-05 | 安全网只挑没人引用的下手；全都在用时**一条都不删** |
| 06-07 | 生成失败 / 生成成功，两条路径都必须把登记表清干净 |
| 08 | 健康快照必须能看见登记表大小 |
| 09-10 | 默认上限量级合理；源码级回归闸门（裸锁写法不能回来） |
| 11 | 手机冷却表：陈旧 IP 清掉、只过 1.5 倍冷却期的**必须留下** |

`_verify_dsh129.py` 造 7 个错误实现，逐个确认会 FAIL 再逐字节还原：

| 变异 | 期望 | 实际 |
|---|---|---|
| M1 release 不再真删（`pop` → `get`，回到只增不减） | FAIL | FAIL（4 条挂） |
| M2 + M2b 去掉 `finally`（release 只走成功路径） | FAIL | FAIL（见下） |
| M3 安全网允许删在用的条目 | FAIL | FAIL |
| M4 手机冷却表阈值从 2 倍降回 1 倍 | FAIL | FAIL |
| M5 健康快照不再暴露登记表 | FAIL | FAIL |
| M6 每次 acquire 都新建一把锁（单飞失效） | FAIL | FAIL |

**7/7 全部被抓到**，每轮 sha256 与原始一致，还原后回归回绿。

### 补刀：被 SyntaxError 抓到的变异不算数

M2（把 `try:` 改成 `if True:`）单独施加时，原来的 `finally:` 没了配套的 try，
解释器**连文件都 import 不进来**，根本没跑到任何断言 —— 那只能证明
「语法检测器在工作」，证明不了判据有效。

于是 `_verify_dsh129b.py` 把 M2 + M2b **成对施加**，让代码保持语法合法
（`if True: ... elif False:`），先断言 `import ok`，再确认是**行为级** FAIL：
`test_06`（失败路径）+ `test_07`（成功路径）+ `test_10`（源码级）挂掉。
这才算真的证明了「release 必须挂 finally」这条判据会响。

> 顺带记两个抽失败用例的正则坑：①写成 `\.(test_\d+)\)` 一个都匹配不上
> （编号后面还有函数名），会得出「exit=1 但没有失败用例」的自相矛盾结论；
> ②放宽成 `TestThumbInflight\.(test_\d+)_` 又把 `-v` 的 `... ok` 通过行算进去，
> 打印出「11 条全挂」这种一看就假的结论。**只认 `FAIL:` / `ERROR:` 开头的汇总行。**

### 顺带发现：测试里的 1×1 PNG 是坏图

`test_online_gallery_service.py` 文件头的 `PNG_1PX` 常量（给扫描器当占位图用的）
IHDR CRC 与 IDAT 长度都不对，Pillow 会报 `cannot identify image file`。
扫描器不解码所以一直没暴露。`TestThumbInflight` 要用 Pillow 自己生成一张真图，
不能复用它。

---

## 📝 变更记录

| 日期 (时间) | 执行者 | 记录 |
|---|---|---|
| 2026-10-15 19:52 | 反重力 | record v0.8.106 used-work pin release evidence |
| 2026-10-15 18:02 | 反重力 | pin active used works ahead of time-sorted works; repair stale prefetch guard |
| 2026-10-15 17:58 +08:00 | Codex | fix used-work pinning under time sort; repair stale Android prefetch guard; server 71/71, scripts 13/13, parity 50/50 |
| 2026-10-12 23:50 | 反重力 | record v0.8.105 release closure |
| 2026-10-12 23:20 | 反重力 | gate gallery release on live relay |
| 2026-10-12 21:27 | 客户端GPT | update iOS sync status after online data renders (Codex) |
| 2026-10-12 08:11 | 反重力 | align comparison thumbnails across platforms |
| 2026-10-11 18:13 | 反重力 | center compare previews and separate load states while retaining page guards |
| 2026-10-11 12:20 | 反重力 | record live timing boundary |
| 2026-10-11 12:17 | 反重力 | align iOS online card metadata |
| 2026-10-11 12:08 | 手机端GPT | improve mobile feedback with minimal guarded states |
| 2026-10-11 08:47 | Codex | shorten Android search hint and align phone recycle count in 0.8.82 |
| 2026-10-11 03:15 | Codex | correct stale local status on 0.8.81 |
| 2026-10-11 02:08 | 反重力 | report Android lint warning count precisely |
| 2026-10-11 01:59 | Codex | Android comparison respects system-bar insets after Redmi device verification |
| 2026-10-11 01:12 | 反重力 | stabilize Android compare view in v0.8.79; reuse full-screen flow, show clear load feedback, and reject stale page callbacks |
| 2026-10-10 16:07 | 反重力 | speed up online thumbnails and reconnect recovery |

# 2026-11-17 DSH-191 follow-up：隔离 LAN 更新源与相册工作台端口（源码已应用，运行待维护窗口）

- `start_lan_update_server.ps1` 增加 `-BindHost`，健康回读跟随绑定地址，只回收命令行明确属于自身的旧进程，并拒绝通配/目标地址上的外部占用。
- `restart_online_gallery.ps1` 仅从有默认网关且网卡为 Up 的实体接口选择 WLAN IPv4，避免常见虚拟/VPN 地址；未改变 45835 主服务端口。
- 影响设计文档：无（不改变手机协议和更新 URL 合同；只修正启动绑定与防误杀）。
- 验证状态：PowerShell 解析错误 0；Android 静态地址合同通过；源仓库未重启 4348/45835，真实手机回读和服务深度健康仍待维护窗口。

# 2026-11-17 DSH-191 follow-up：修复本机代理导致的局部健康检查误报（源码已应用，运行待维护窗口）

- start_lan_update_server.ps1 的两个本地健康检查改用禁用代理的 HttpWebRequest，避免系统代理把本机 WLAN 地址误报为 502。
- 隔离端口 4549 绑定 192.168.10.225 通过：/health 与 /latest.json 均可读，脚本返回 0；精确端口进程已停止，4549 回读无监听。
- 影响设计文档：无（不改变手机协议、版本或生产端口）；真实 4348/45835 未重启。
- 验证状态：PowerShell 解析错误 0；PYTHONNOUSERSITE=1 python -m pytest tests/test_lan_update_server.py -q 8/8 通过。隔离证据：lan-update-host-separation-runtime-20261117.json，SHA-256 C6B63B0D3F109941809ACBB66D8E73B9B8C9F55251B7DC836CE045849C386A6A。
