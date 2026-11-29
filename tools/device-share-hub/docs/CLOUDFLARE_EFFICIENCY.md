# Cloudflare 资源专项

北京 2026-11-29 00:06 的 75% 告警和小时接口表来自用户提供的账户快照。另用 Cloudflare API 只读回查截至同一时刻的过去 24 小时，并按 Asia/Shanghai 分桶，得到跨两个自然日共 177,975 条，不能与告警日累计直接作差。相册两个数据集共 162,071 条。生产脚本回查成功，控制台日志和 invocation logs 均开启，日志采样 100%，追踪 1%。尚不能把最多流量归因到具体手机。

## 根因与改动

- Android 后台接收服务空闲时每 1.5 秒查一次 P2P 会话列表。该路由需要查询 Durable Object 存储中的会话记录。已复用现有已认证 WebSocket 的 p2p-session-ready、transfer-ready，保持后台接收。通知连接健康时，P2P 对账每 15 秒、收件每 45 秒、设备清单心跳每 60 秒。失去通知时恢复原有 HTTP 间隔，连接失败使用有限上限的退避。正在协商的会话继续使用原信令请求。
- 电脑待取原图队列原本有通知但仍每三秒查一次。连接收到 ready 后改为每 30 秒对账，断线和重连立即补查，HTTP 兜底仍为三秒。实际目录上传已有扫描版本号门禁，保持该机制。目录事件仍每四秒查询，本轮保留原语义。
- Worker 禁用自动 invocation 日志，正常高频接口的显式成功日志采样 1%。状态变更、HTTP 失败和业务错误仍记录。全局日志采样仍为 100%，追踪保持 1%。本 Worker 绑定为 Durable Object 和 R2，无 D1 绑定。
- P2 滴答清单网关只读检查显示现有配置采样 10%，未在其应用源码内发现常驻轮询，暂未修改。其余本地 Worker 尚未逐个归因。

## 可复测的数据

本机 Wrangler/Workerd、Durable Object 和 R2，使用真实 HTTP 和 WebSocket。两个 16 秒空闲窗口分别按 1.5 秒和 15 秒发送请求，Worker 实际收到 11 次和 2 次，减少 81.8%。这段短窗的请求样本最大延迟分别 16 ms 和 40 ms，无法用于统计真实 p95。创建会话到接收端收到通知 21 ms，随后 GET 9 ms。收到文件通知、断开通知连接后仍能经 HTTP 拉取原字节、ACK 删除对象，均已断言。运行方式为本机 Wrangler dev 后，在 remote-relay 目录以 RELAY_IDLE_PROBE=1、RELAY_BASE_URL=http://127.0.0.1:8797 执行 npm run test:http。

JVM 2 项调度测试实际执行，稳定连接一小时的受控时钟计数为 P2P 240 次、收件 80 次、心跳 60 次。此数据用于回归节奏而非生产量估算。相册 Worker 17 项测试及类型检查通过，电脑桥接 4 项通过、1 项因可选 aiortc 缺失跳过。没有生产变更，因此尚无生产前后日志、请求、费用或真机耗电比对。

## 长期监控及回滚

- [Cloudflare Workers Logs](https://developers.cloudflare.com/workers/observability/logs/workers-logs/) 与请求分析分别看存储事件数与真实请求。按同一时区、同一小时及在线设备数归一化，分别记录日志线、Worker 请求、DO 读写、R2 请求/存储、通知至收件延迟和失败率。
- scripts/check_cloudflare_log_budget.py 使用只读授权环境变量查询 UTC 日用量。传入当期核实的额度及阈值，返回 2 表示越线。生产已有 75% 平台告警。本脚本随候选交付，定期执行及通知接线待配套配置。禁止将令牌写入任务定义或仓库。
- 灰度先验证 Worker 显式日志仍可查阅，再用测试手机长时锁屏/蜂窝、主动制造通知断线和恢复，并验收 WebRTC 成功与 R2 回落。若漏收或延迟异常，分别回退 Android、电脑桥接或 Worker 提交。新版/旧版通过原有 HTTP/API 与通知协议兼容。

同一探针及等量请求在两个独立本机 Worker 上复跑。在 Wrangler 本地观测数据库查询 /v1/p2p/sessions 的显式 relay_request 记录，基线 15 条，候选 1 条（创建会话保留）。候选其他路径仍实测记录了 1 条失败告警。这是相同请求量下的显式日志实录，不含云平台自动 invocation 日志和 Trace。Android 签名构建及 Worker 本地 HTTP/DO/R2 工作流已通过，[构建 46170570043](https://github.com/zwmopen/team-video-workflow/actions/runs/46170570043)。

同一次构建最终通过 Worker 检查、Android 签名构建、iOS AltStore 构建、Windows 便携包及 Windows 图片加工组件。生产远程 E2E 与发布任务未执行。构建产物可从 Actions 下载。

P2 补查本机可见的任务板、素材代理及抖音解析 Worker。任务板此处的界面实时更新采用 EventSource，事件刷新合并为 120 ms 防抖。素材代理和解析 Worker 源码未见定时轮询入口。此检查未覆盖外部调用方和各服务生产请求量，候选未改动这些项目。

## 生产基线与设备接续（2026-11-29）

北京时间 00:50–01:50 的一小时窗口经 Cloudflare API 只读取得 15,449 条账户可观测性事件。相册 14,299 条，其中 Workers 数据集 13,889 条、OTel 410 条；AI 调度中心 1,150 条。生产相册 Worker 设置回查仍为 invocation 日志开启、日志 100%、Trace 1%。本窗口属于生产基线，同时记下采集窗口及口径；日用量、请求量与本条日志事件统计分别处理。候选未部署，生产后测、费用和实际节省比例留空。灰度时按同口径补齐 Workers 请求、Durable Objects、R2、可观测性结果，调度中心另补 D1 读写指标。

本机枚举两台安卓和一台 USB iPhone。红米 K60 主应用为 0.9.3 (270)，小米 15 主应用为 0.9.2 (269)，两台当时 Wi-Fi 开启、移动数据关闭。候选构建同为 0.9.2 (269)，因此单看版本号不足以证明装的是性能候选。保留双方现有安装，待候选独立构建标记和真机测试网另测锁屏、蜂窝和端到端接收。

跨项目规则与模板已纳入共享技能 software-dev-standards。额度探针的通知适配复用 shared-notification，按账户和额度日去重。阈值和去重逻辑在本机通过测试；仍以现有 75% 平台通知为生产出口。此工作机未配置长期只读巡检令牌，没有新增定时查询。

另建独立测试 APK com.zwm.gallery.cloudqa / 0.9.2-cloudqa (269)，使用 ce38969 的 Android Java 代码以及同次 CI 的 arm64 加工库。SHA-256 为 12719241d12689cc71c3aab4567a8063acda978dd4afc85a1c709943a987df9d。K60 有线安装两次由系统返回 INSTALL_FAILED_USER_RESTRICTED，已恢复原 Wi-Fi 状态；小米 15 无线 ADB 安装并读回该独立包成功。没有用测试包向生产服务申请加入，真机实际收件、P2P、R2 和耗电仍待在已授权的隔离环境验证。三台设备的正式安装均未替换。
