# Cloudflare v9 404 路由级根因核查增补（2026-11-29）

## 核查范围

本增补记录 Cloudflare Telemetry dry query 对 `zwm-device-share-relay` v9 部署窗口 `2026-11-29 06:39:19–06:40:37Z` 中 HTTP 404 请求的路由聚合结果。Telemetry 查询为只读；代码对照使用本 PR 基线快照 `11b1d0f`，不修改生产配置或设备，也不部署。

前序版本与请求量口径核对见[Cloudflare 生产版本回滚与 Analytics 口径核对](CLOUDFLARE_PRODUCTION_RECONCILIATION_2026-11-29.md)。

## 新的路由级证据

Telemetry dry query 将 v9 窗口内的 HTTP 404 按路由聚合后，发现 404 **主要集中在**：

```text
/v1/catalog/pulls/{id}/file
```

这里的 `{id}` 是路由归一化后的占位符。该结果将 404 高发收敛到按需拉取原图文件接口；本次记录没有取得可公开复核的逐请求导出、精确分组计数或客户端构建版本归因，因此不据此声称每条请求都来自同一设备、同一客户端版本或同一 pull 状态。

主线程随后回传的同类 dry query 工具输出中，最高频 path bucket 的动态 ID 被 connector 显示为 `REDACTED`，对应 count=`1,697`；其他可见且未脱敏的 path 分组计数为 `47 / 33 / 21 / 13 …`，完整分组未取得。该 1,697 是一个包含已脱敏动态 ID 的聚合 bucket；不能确认其覆盖单个还是多个 pull ID，也不能据此归因到单一客户端、单个 pull 或客户端版本。

## 修复前 main 快照中与该路由相符的重试机制

PR #41/#42 合入后的基线快照 `11b1d0f` 中，Android 客户端 `RemoteRelayClient.downloadCatalogPull` 在创建 pull 后请求上述 `/file` 路由；等待电脑桥接端上传原图时，循环最长 45 秒。收到 HTTP 404 或 409 后，客户端休眠 650 毫秒再试：

- [`RemoteRelayClient.java`](../android/app/src/main/java/com/zwm/gallery/RemoteRelayClient.java) 的 `downloadCatalogPull`：建立 45 秒 deadline，并对 404/409 以 650 毫秒间隔重试。
- [`relay-core.js`](../remote-relay/src/relay-core.js) 的 `downloadCatalogPullFile`：pull 不存在、工作区或请求设备校验不匹配，或状态不为 `ready` 时，返回 HTTP 404 `pull_not_ready`；进入 `ready` 后才返回 204 及 R2 对象信息。

因此，“电脑仍在上传、pull 尚未 ready”会让当前接口返回 404，而当前 Android 代码会把这个 404 视为可重试状态。若响应很快且 pull 长时间未就绪，一次 pull 等待在量级上可能产生约 `45,000 / 650 ≈ 69` 次等待间隔对应的重复请求；实际请求数受 HTTP 延迟、调度和 pull 提前就绪影响，不能把这个量级估算当成该窗口的实测计数。

## 根因判断与证据边界

Telemetry 将 v9 窗口 404 的主要路由定位到 `/v1/catalog/pulls/{id}/file`，而上述基线 Android 与 Worker 代码存在“未就绪时返回 404、客户端每 650 毫秒重试且最长等待 45 秒”的闭环机制。两项证据高度吻合，**支持将原图 pull readiness 轮询视为 v9 404 高发及请求放大的主要候选机制**。

这仍不是对 v9 精确部署源码或每条请求客户端来源的证明：Cloudflare 历史版本接口不提供 v9 历史模块源码；基线和后续客户端候选源码都不能单独证明 v9 部署包与其完全相同。此次路由聚合也没有提供可验证的设备版本/客户端构建号与每次请求的关联。故不应写成“已证明 v9 每个 404 都由该代码产生”或“已证明具体旧版/新版客户端触发”。

要把候选机制提升为已证实的 v9 源码根因，还需取得 v9 对应的不可变构建产物或源码映射、部署清单（源提交 SHA 与 Worker Version ID 的对应关系），并以对齐时间的客户端构建信息或请求记录核验实际调用方。前序 Analytics 口径差异仍按上述主报告记录，不能用本次路由聚合替代请求总量对账。

## 本次操作记录

- 路由级生产证据及 Telemetry 分组由主线程提供；本补充未取得逐请求导出或未脱敏动态 ID。
- 本 PR 在基线后增加 Android/iOS 明确 `pull_not_ready` 退避候选及协议/Android 自动化回归，Worker 生产代码不变。
- 未部署 Worker、未升级 Android/iOS/Windows 设备，也未声称 Cloudflare 请求量或 DO 调用量已下降。
- 本文对 v9 的代码比较以 `11b1d0f` 基线为准，不代表历史 v9 源码已取回或已部署。

---

## 📝 变更记录

| 日期 (时间) | 执行者 | 记录 |
|---|---|---|
| 2026-11-29 23:32 | 反重力 | reduce catalog pull readiness requests |
