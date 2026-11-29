# 远程传送协议 V1

状态：Cloudflare Worker、Durable Object 和 R2 已部署。Android 候选已通过蜂窝相册、独立 R2 收件，以及 Windows 协议测试发送器发起的蜂窝 WebRTC 直传。Windows 原生面板的自动回退和 iPhone 蜂窝仍需实测。

## 同工作区 HTTPS 备用入口

- 电脑服务通过 `ALBUM_RELAY_BACKUP_ENDPOINT` 配置同一个 Worker 或同一后端工作区的 HTTPS 源站。新一轮现有局域网自动授权会下发 `relayRoutes`、`relayRoutesSignature` 和 `relayRoutesIssuerKey`。路由使用主备 authority、工作区 ID 与 ES256 签名。
- Android 和 iOS 13 及以上会检查签名、签发公钥指纹和工作区 ID。旧版或无备用入口的授权资料仍可使用原入口。
- 主入口会话建立遇网络故障或服务端 5xx 时，使用备用入口重新取得挑战和会话。已认证 JSON 请求遇到上述故障后，下次调用会重建会话，不自动重放刚失败的有副作用请求。鉴权拒绝沿用原处理。
- 两个入口需核对到同一工作区。部署备用入口后验收实际手机蜂窝：用 Windows 正式界面验证目录、设备心跳、P2P、同次自动回落 R2 及最终回执。只有局域网时仍从原发现与本地传送入口使用。

## 远程相册素材对比

远程目录同步与成品页对齐的 `sourceImages`，空槽表示该页没有已解析素材。素材键使用现有 `__src__:<成品文件名>`，仅在作品清单列出的键才允许上传。缩略图缺失时用 `__preview__:__src__:<成品文件名>` 发起已有按需 R2 拉取请求，由电脑生成缩略图。高清图使用原素材键请求原文件，维持 SHA-256 校验和 ACK 清理。电脑物理路径留在本机。

电脑服务 1.2.13 预热作品首张的成对缩略图。目录同步和预热在后台执行，原图拉取由独立线程处理。电脑通过已认证的 `/v1/socket` 收到 `catalog-pull-requested` 后处理任务，HTTPS 待办查询每三秒补捞。WebSocket 使用可选的 `websocket-client`，缺少该依赖或长连接失败时，HTTPS 拉取仍可用。

移动端按需原图下载继续通过 `/v1/catalog/pulls/{id}/file`，Worker 在上传完成前以 HTTP 404 `pull_not_ready` 明确表示暂不可读；成功后继续使用原有 Range、SHA-256 与 ACK 清理。Android 复用后台在线服务已经建立的 `/v1/socket`，按 `workspaceId + pullId` 将 `catalog-pull-ready` 事件唤醒对应下载，不新增连接或 DO 握手；首读仍立即执行，网络断开、服务未运行或事件丢失时继续使用最长45秒的 HTTP 兜底和 650ms、1.3s、2s 封顶退避。iOS 暂无可复用的同类移动端 Relay WebSocket，继续使用同一有界退避；其他 HTTP 错误不作就绪重试。

电脑服务 1.2.14 在 `aiortc` 可用时公布 `catalogDirectDeviceId`。Android 0.8.148 读取目录后用现有认证信令创建 WebRTC 会话，offer 带 `catalogOriginals: 1`，打开 `album-catalog-original-v1` 的有序通道。连接准备在后台完成。打开高清时通道未就绪则即刻走 R2；已就绪请求三秒未完成则回落 R2。R2 优先策略始终使用 R2。iOS 目前继续用原有 R2。

手机用 JSON 请求随机 ID、作品 ID 和已公布的图片标识。电脑返回长度和 SHA-256，二进制块为 16 字节请求 ID、4 字节大端偏移和最多 32 KiB 文件内容。手机校验大小、连续偏移和哈希后再移动到原图缓存。直连单文件限制 32 MiB，超出采用现有中继，电脑仅响应该作品已公布的文件。

## 已授权手机的局域网相册

电脑服务 1.2.17 与手机 0.8.154 / Build 265 支持配对后直读。手机在 Wi-Fi 下先尝试局域网，读取目录成功后才显示「局域网已连接」。蜂窝网络优先尝试远程目录。前台切换网络后重新检查连接。

局域网发现与作品访问有独立结果。发现端点只表明服务地址可达。目录、分类和图像的局域网读取由电脑使用现有工作区已批准成员的公钥验证。签名绑定请求方法、完整请求目标、时间和一次性标识。局域网重置还将签名绑定请求正文，再调用原有重置逻辑。手机不通过局域网发送云端会话令牌。电脑短时缓存成员授权，授权页面上的修改立即清除缓存。无法取得有效授权状态时拒绝访问。

已配对设备可通过电脑设备权限页暂停或恢复。新设备通过局域网提交配对申请并等待电脑批准。局域网重置仅在能够到达电脑相册服务时可用，远程目录开放继续沿用工作区权限。

## 普通公开作品模式（当前产品选择）

用户已明确作品均为公开内容，因此当前远程传送使用 `mode: "plain"`，不生成、不上传应用层密钥包，也不做 AES/E2E 文件加密。HTTPS 仍是强制传输层，设备签名会话仍用于限制谁可以创建或接收任务。

电脑端把一个作品文件夹打成普通 ZIP，创建任务时提交：

```json
{
  "mode": "plain",
  "recipientDeviceId": "device_phone_01",
  "objects": [{
    "index": 0,
    "bytes": 1234,
    "sha256": "...64位十六进制...",
    "name": "album-folder-作品集[泛].zip",
    "mime": "application/zip"
  }]
}
```

接收端严格按以下顺序执行：

```text
中继对象下载 → 本地大小/SHA-256 校验 → ZIP 安全导入作品库 → 刷新库存 → ACK → 中继删除临时对象
```

任一步失败都不发送 ACK。设备重启或 ACK 失败时，任务仍会在收件箱中等待；客户端会用 transferId 持久化已完成导入，避免重试造成重复作品。

## 目标与边界

- 保留现有 USB → 局域网 WiFi 优先级，只在两者都不可用时尝试远程；
- 不暴露手机或电脑入站端口，不要求 IP、配对码或命令行；
- 当前 `plain` 模式是用户明确选择的公开作品链路：云端会看到任务中的安全文件名、MIME、字节数和 SHA-256；不把作品明文以外再做应用层加密；
- 每台设备使用独立签名/协商身份，私钥不能写入仓库或所有安装包；
- 服务部署、客户端编译和跨网络实体传送是三种不同证据。

## 设备组身份

### 密钥

每台设备首次安装生成两组 P-256 密钥：

- ECDSA P-256：签名身份挑战和成员凭证；
- ECDH P-256：为接收设备封装单次传送密钥。

私钥保留在系统密钥存储中，不进入发现广播、日志、仓库或云端。公钥使用不含 `d` 的 EC JWK。

### 工作区

管理电脑生成自签名管理员凭证。工作区 ID 固定为：

```text
ws_ + SHA-256(canonical(adminSigningPublicJwk)) 的前 32 个十六进制字符
```

因此另一把管理密钥不能抢占相同工作区。服务端第一次登记后固定管理员公钥指纹；后续管理员登录必须与这把根密钥一致。

### 成员凭证

管理员为每台 Android、iPhone 或其他电脑签发：

```json
{
  "version": 1,
  "workspaceId": "ws_...",
  "deviceId": "device_...",
  "deviceName": "用户可见名称",
  "role": "member",
  "signingPublicKey": { "kty": "EC", "crv": "P-256", "x": "...", "y": "..." },
  "agreementPublicKey": { "kty": "EC", "crv": "P-256", "x": "...", "y": "..." },
  "serial": 1,
  "issuedAt": 0,
  "expiresAt": 0
}
```

签名输入使用递归键名排序、无多余空格的 canonical JSON UTF-8。签名算法为 ES256；协议传输统一使用 64 字节 `r || s` 原始签名的 base64url 表示。Android/Windows 若系统 API 返回 ASN.1 DER，客户端层必须做严格转换。

## 登录

1. `POST /v1/challenges` 创建 5 分钟有效的随机挑战；
2. 设备使用自己的签名私钥签署完整挑战对象；
3. `POST /v1/sessions` 同时提交成员凭证、管理员签名和挑战签名；
4. 服务端核对根身份、凭证序号、撤销/远程开关和挑战后，发放 24 小时短期 Bearer 会话；
5. 前台客户端优先用短期会话连接 `/v1/socket`；无法长期保持 WebSocket 的移动端每 10 秒调用 `/v1/presence`，并可携带 `workCount`、`workCounts.total/conversion/traffic/uncategorized`、`appVersion`、`versionCode` 和 `updateCapability`；20 秒内收到的心跳同样视为真实在线，超过 60 秒的心跳记录自动清理。服务端只保留合法非负库存，字段缺失代表未知。

关闭远程会立即失效该设备的全部会话并断开 WebSocket；撤销设备还会保留独立的撤销状态。客户端必须分别显示“远程已关闭”“设备离线”“设备已撤销”。

## 应用层明文作品（当前选择）

当前产品只使用 `mode: "plain"`，因为传送的是公开作品。传输仍强制 HTTPS，任务和对象只在中继短期保存，接收端完成本地校验和作品库导入后才 ACK；ACK、取消或过期后由服务删除对象。

接收端按以下顺序处理：

```text
HTTPS 下载 → 本地大小/SHA-256 校验 → 安全暂存 → ZIP 安全导入作品库 → ACK
```

只有本地落盘、哈希校验和作品库导入都成功后才能发送 ACK。P2P DataChannel 直传时使用同一份清单、分块协议、大小/哈希校验和 ACK 语义，不经过 R2；直连失败由 Windows 发送端自动切换 HTTPS 中继。

## 服务入口

| 入口 | 作用 |
|---|---|
| `GET /v1/health` | 无敏感信息的运行状态 |
| `POST /v1/workspaces/register` | 首次固定管理电脑根身份 |
| `POST /v1/challenges` | 创建签名挑战 |
| `POST /v1/sessions` | 验证设备并创建短期会话 |
| `GET /v1/socket` | 在线状态和任务通知 |
| `POST /v1/presence` | 移动端后台受限时的在线心跳 |
| `GET /v1/devices` | 当前成员与真实在线状态 |
| `GET /v1/inbox` | 接收端轮询已提交且可下载的任务 |
| `GET /v1/outbox` | 发送端查看上传中、已提交及终态任务 |
| `POST /v1/devices/{id}/remote` | 管理电脑开启/关闭远程 |
| `POST /v1/devices/{id}/revoke` | 管理电脑撤销设备 |
| `POST /v1/transfers` | 创建作品对象传送清单 |
| `PUT /v1/transfers/{id}/objects/{index}` | 上传单个作品对象 |
| `POST /v1/transfers/{id}/commit` | 全部作品对象上传后通知接收端 |
| `GET /v1/transfers/{id}` | 读取加密清单与状态 |
| `GET /v1/transfers/{id}/objects/{index}` | 接收端下载作品对象 |
| `POST /v1/transfers/{id}/ack` | 接收成功并删除云端作品对象 |
| `POST /v1/transfers/{id}/cancel` | 取消并删除云端作品对象 |

### 断点与重试语义

- `GET /v1/transfers/{id}`、`GET /v1/inbox` 和 `GET /v1/outbox` 会返回每个对象的 `uploaded`、`uploadedAt`，以及任务级 `uploadedObjectCount`、`uploadedBytes`、`nextObjectIndex`；`plain` 模式的安全文件名、MIME、大小和哈希也属于任务清单。
- 发送端重启或网络中断后，应先读取任务状态，再从 `nextObjectIndex` 或首个 `uploaded=false` 的对象继续；不能直接创建第二个任务。
- 对同一任务、同一对象、同一 SHA-256 重复 `PUT` 时，中继会校验 R2 中现存对象的字节数和哈希元数据并返回 `reused=true`，不会重复写入对象。
- 对象级幂等不等于整文件字节级续传；大对象的分片续传留在后续客户端接入阶段，当前 V1 仍以一个 ZIP 作品对象为最小提交单位。

## 当前限制

- Cloudflare Worker、Durable Object 和 R2 已部署；GitHub Ubuntu runner 已通过正式 Worker 的健康检查、设备会话、presence、P2P offer/answer/close、R2 上传/下载、SHA-256、ACK 和对象删除 E2E；
- Android/iOS/Windows 的 P2P DataChannel 数据面和 HTTPS 兜底代码已接入，但没有实体 Android、iPhone、Windows 三端同时在线时，不能宣称真实跨网络直连、自动回退、权限和文件落库验收完成；
- `mode: "plain"` 不提供应用层加密；若未来传送私密作品，必须另立加密协议和更新版本，不能把当前公开链路误称为端到端加密。

### 工作相册标签

在线作品和 R2 目录条目可带可选 \`workLabels\` 对象。引擎、渠道、季节、流量定位、内容类型分别为 \`generationEngine\`、\`productionChannel\`、\`seasons\`、\`flowType\`、\`contentType\` 字符串数组，\`applicableMonths\` 为 1 至 12 的整数数组，真实记录的 \`producedAt\` 为日期字符串。投影不包含账户或运行凭证。缺失字段可省略，旧客户端照常读取原字段。R2 同步原 \`dispatchedVersions\` 与 \`dispatchedTo\`，以保留分版本显示。

Android 0.8.144 仅对默认中继主机使用 HTTPS DNS 查询，短期缓存应答。自定义中继使用系统解析。默认主机无法得到可信应答时回退系统解析，HTTPS 始终校验原域名。

默认中继的直连健康探测失败时，Android 可对已运行的本机 127.0.0.1:7890 HTTP CONNECT 代理执行同域 HTTPS 健康探测。只有探测成功才临时选用，且只应用于默认中继 HTTPS 请求。自定义中继、局域网请求与系统代理配置不受影响。

---

## 📝 变更记录

| 日期 (时间) | 执行者 | 记录 |
|---|---|---|
| 2026-11-29 23:32 | 反重力 | reduce catalog pull readiness requests |
