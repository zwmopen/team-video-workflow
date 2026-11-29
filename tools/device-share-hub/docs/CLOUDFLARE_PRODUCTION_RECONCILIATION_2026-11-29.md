# Cloudflare 生产版本回滚与 Analytics 口径核对（2026-11-29）

## 范围与方法

对生产 Worker `zwm-device-share-relay` 进行只读核对。部署记录和版本信息来自 Cloudflare Workers API；调用量来自 Cloudflare GraphQL Analytics API 的 Workers 与 Durable Objects Adaptive 数据集。时间均以 UTC 标记；北京时间为 UTC+8。未部署、未更改生产配置、未升级设备。

## 最新生产复核（2026-11-29 15:02 UTC，只读）

以下是本报告稍早查询后的独立复核结果，保留早期查询表供口径对比；新快照显示 Adaptive 查询在相同历史窗口也会漂移，因此不以单一估算当作账单值。

- 部署：当前 100% 流量仍在版本 8（`0f66dbdc-96f9-47aa-b993-2eab57ca3274`）；版本 9（`d4aff730-6025-4d71-bb11-d884610e6b11`）曾在 `06:39:19.964Z–06:40:37.118Z` 以 100% 流量运行约78秒后回滚。客户端 `0.9.4/272` 候选未安装，Worker 资源优化未形成生产闭环。
- 完整周期 `2026-11-28 00:00Z–2026-11-29 00:00Z` 的 Adaptive 加权估算：Worker `122,215`；DO HTTP `122,911`、Alarm `2,795`、Hibernation `21`，合计 `125,727`。这与稍早本报告中的 `81,350/82,454` 查询结果冲突，也与用户提供的 `140,712/125,726` 不一致；须以数据集、查询参数、采样口径进一步对账，不能覆盖或平均这些数值。
- Rolling 24h `2026-11-28 15:02:43Z–2026-11-29 15:02:43Z`：Worker 估算 `311,673`（旧版 `0f66…` 为 `295,716`，候选短暂部署 `d4af…` 为 `15,957`）；DO HTTP `320,336` + Alarm `2,028` + Hibernation `14` = `322,378`。Worker 与 DO 的比值不是一对一，且 DO HTTP 高于 Worker 估算约 `8.7k`。
- 同一 rolling 24h 中，`/v1/catalog/pulls/{id}/file` 的 404 估算 `83,166`（HTTPRequests 数据集，样本行 `30,660`）；单个 pull ID bucket 估算 `1,714`，同一路由还有多个 ID。Worker Invocations 404 总估算约 `198,969`，因此原图文件路由占重要部分但不是所有 404。`/v1/socket` 的 500 估算 `1,534`、101 升级成功估算仅 `14`，需另查连接失败是否持续重试。
- 48分钟窗口 `2026-11-29 00:00Z–00:48Z`：Worker Invocations 估算 `4,238`；DO HTTP `3,396` + Alarm `50` + Hibernation `1` = `3,447`。另一个 HTTPRequests host 过滤查询估算 `2,811`，与 Invocations 数据集不同；此差异未解。用户提供的 Observability 事件（例如 `8,730`）不是请求量。
- DO workspace 分布中，主 WorkspaceRelay 对象约 `320,197` 次 HTTP 和 `1,999` 次 Alarm，其他对象显著更低。当前 Worker Observability 日志/持久化开启、head sample `1.0`、invocation logs 关闭、trace sample `0.01`；`redact_query_string=false` 是待整改的敏感信息脱敏风险。Billing usage 请求因缺少 `billing:read` scope 返回403，无法读取账单级准确额度。本次没有提高权限或改变设置。

本次复核的 Analytics 均为自适应采样估计（`sum(sampleInterval)`），并非精确账单数据。没有证据证明当前生产调用量已下降；应先完成候选真机验证、发布审批和可回滚部署，再按统一查询口径测量发布前后。

Cloudflare 官方说明 Adaptive 数据会采样并提供置信区间；Durable Objects 也分别暴露 invocation、periodic 和 subrequest 等不同数据集。比较数据前必须确认数据集、时间窗和计量单位一致：[Workers GraphQL 查询说明](https://developers.cloudflare.com/analytics/graphql-api/tutorials/querying-workers-metrics/)、[GraphQL Adaptive 数据差异说明](https://developers.cloudflare.com/analytics/faq/graphql-api-inconsistent-results/)、[Durable Objects 指标说明](https://developers.cloudflare.com/durable-objects/observability/metrics-and-analytics/)。

## 生产部署回读

| 版本 | Worker Version ID | 创建 / 部署时间（UTC） | 线上流量比例 | 结果 |
| --- | --- | --- | --- | --- |
| 9 | `d4aff730-6025-4d71-bb11-d884610e6b11` | 2026-11-29 06:39:19Z | 100% | 约 78 秒后回滚 |
| 8 | `0f66dbdc-96f9-47aa-b993-2eab57ca3274` | 2026-11-29 06:40:37Z 回滚 | 100% | 当前生产版本 |

Cloudflare 部署记录将版本 9 标为意外部署回滚，版本 8 恢复为 100%。版本 8 与 9 的运行时、Worker 处理器及 R2 / Durable Object 绑定摘要一致；脚本 ETag 不同，但 ETag 本身不能说明代码差异。

### 版本 9 短时流量

在版本 9 实际部署窗口 `2026-11-29 06:39:19Z` 至 `06:40:37Z`（GraphQL 查询边界按整秒）按版本 ID 过滤：

- Worker 请求估算：`2,149`，95% CI 为 `1,888.0–2,410.0`；子请求 `2,147`；Worker runtime error `0`。
- HTTP 状态：`404` 且 runtime `success` 为 `1,844`；`404` 且 `clientDisconnected` 为 `2`；`410` 为 `146`；`200` 为 `126`；`201` 为 `31`。总计 `2,149`，约 86% 的响应为 HTTP 404。
- 同一时间窗 Durable Objects 指标归于版本 8：HTTP invocation `2,317`、Alarm `2`；查询未返回版本 9 的 DO invocation 行。

`runtime success` 表示 Worker 成功生成 HTTP 响应，不代表 HTTP 业务状态成功。因此这些 404 是真实的应用层响应异常信号。GraphQL 汇总没有 URL/path 维度，不能据此定位具体路由；也不能仅凭版本 ID 分裂推断 DO 代码未执行。

## 可复核的 24 小时基线

核对用户报告的北京时间 `2026-11-28 08:00` 至 `2026-11-29 08:00`，对应 UTC `2026-11-28 00:00Z` 至 `2026-11-29 00:00Z`。该时间窗结束早于版本 9 部署，因此本窗只观察到版本 8。

| 数据集 / 资源 | 估算请求数 | 95% 置信区间 / 组成 |
| --- | ---: | --- |
| `workersInvocationsAdaptive`：`zwm-device-share-relay` | 81,350 | 80,953.8–81,746.2；样本量 73,084 |
| `workersOverviewRequestsAdaptiveGroups`：同一 Worker | 81,349 | 80,952.8–81,745.2；与上项相差 1 |
| `durableObjectsInvocationsAdaptiveGroups`：总计 | 82,454 | HTTP 80,351；Alarm 2,082；Hibernation 21 |
| `workersInvocationsAdaptive`：`universal-ai-gateway` | 16,646 | 同一账户窗口交叉查询 |

Workers 的两个官方请求数据集在同一账户、脚本和 UTC 窗口下相差一次。DO 各类型的请求估算及各自置信信息见 Cloudflare GraphQL 原始查询结果；稀少的 Hibernation 记录样本过少，不应据此计算稳定置信范围。

另核对北京时间 `2026-11-29 08:00–08:48`（UTC `00:00–00:48Z`）：Worker 请求估算为 `2,824`（95% CI `2,744.3–2,891.7`，子请求 `2,780`）；DO invocation 为 `2,822`，其中 HTTP `2,771`、Alarm `50`、Hibernation `1`。用户提供的 `8,730` 是 Observability 事件数，不能直接当作 Worker/DO invocation 数。

## Analytics 数字差异判断

用户此前引用的同一 24 小时数字为：全账户 Workers `140,712`、相册 Worker `122,214`、相册相关 DO `125,726`。本次通过官方 GraphQL Adaptive 数据集复核得到：全账户列出的 Worker invocation 合计 `98,408`、相册 Worker `81,350`、DO invocation `82,454`。与用户数字分别相差 `42,304`、`40,864`、`43,272`。

本次 Worker 两个请求数据集彼此吻合；相册 Worker 的 95% 区间宽约 792 次，DO HTTP 的区间宽约 809 次，远小于数万次差额。因此，Adaptive 抽样误差不足以解释该差异。现有证据不能判定用户引用数字来自不同时间窗、不同 dataset、计量单位或聚合筛选；需取得原始 Analytics 查询参数、dataset、UTC 起止时间及是否合并 subrequests/telemetry，才能完成对账。Observability event 数与 invocation 数的单位差异可以解释事件数不能直接比较，但不能解释上述 24 小时请求数字的差额。

## 版本 9 源码与发布归因限制

Cloudflare 受支持的历史 Worker Version API 返回版本号、创建信息、脚本 ETag、处理器、运行时和绑定摘要，不返回历史模块源码。版本 9 的 ETag 为 `9b1dcd5b695925df0ffa9f9c296e5d9510362a3b944a880da2ae8289f5f29022`；版本 8 的 ETag 为 `725215e8d32639df1af0df12700691d908947a811bd7eeac322c920943543f11`。本地 Git 候选提交不能仅凭时间或 ETag 确认为版本 9 的源码，当前未找到能证明部署版本 9 对应提交的发布清单或构建产物。

因此，当前能够确认版本 9 发生过约 78 秒生产发布、其 Worker 流量及 404 分布、Cloudflare 的回滚记录和当前版本 8 部署状态；尚不能从历史 API 读取版本 9 源码，也不能确认 404 的具体 URL 或根因。未来发布应保存不可变的构建产物、源提交 SHA、Worker Version ID/ETag 与部署时间映射。

## 结论与边界

- Cloudflare 当前生产 Worker 为版本 8；版本 9 已回滚，不应作为已生效优化版本。
- 版本 9 的短时流量以 404 为主，足以构成回滚和发布失败证据；没有证据支持其降低了请求量。
- 本次 24 小时 GraphQL 基线未复现用户先前引用的请求估算；误差区间无法解释差值，口径对账仍未完成。
- 现有 GraphQL 指标可验证请求数和响应状态，但不含请求路径。版本 9 历史源码不可由官方版本 API 取回；404 路由根因仍未知。
- 本记录只更新审计文档，不包含源码优化、生产部署、设备安装或生产数据变更。候选分支仍需独立审查、构建及真机验证后才能进入发布审批。

---

## 📝 变更记录

| 日期 (时间) | 执行者 | 记录 |
|---|---|---|
| 2026-11-29 23:32 | 反重力 | reduce catalog pull readiness requests |
