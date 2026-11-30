# Device Share Protocol V2

## 目标

- 同一局域网自动发现，无人工配置。
- Windows、Android 和 iPhone 直接互传，不经过云端或电脑 HTTP 中转服务。
- 设备 ID 在局域网与未来云端模式中保持一致。

## 端口

- UDP `45834`：设备发现。
- TCP `45833`：Android / iPhone 接收端 HTTP 服务。

## 发现

设备每两至三秒向 UDP 广播地址发送主动探测或在线消息；探测格式为：

```text
ZWMDS2_DISCOVER
```

手机接收端回复：

```text
ZWMDS2_HERE|2|deviceId|httpPort|base64url(name)|base64url(model)|base64url(state)|taskId|workCount
```

`workCount` 是可选的非负整数，表示手机最近一次本机扫描得到的作品数量。Windows 或旧客户端可发送 `-1` 或省略该字段；接收端必须把它显示为“未知/不显示”，不能当作 0。该字段不包含作品名称、文案、图片或路径。

新版 Android 与 iOS **都必须**在第 9 个字段之后继续追加三个可选发现字段（三端统一，勿各写各的）：

```text
|base64url(appVersion)|versionCode|base64url(updateCapability)
```

更新能力值分平台：Android 为 `apk-push-v1`（电脑端可直接推送已缓存的 APK 作为更新任务），
iOS 为 `ipa-altstore-v1`（只能 AltStore 侧载，电脑端**不得**按 apk-push 处理）。
旧客户端忽略这些扩展字段，仍可正常发现和传送。版本检查使用 `versionCode`/版本号判断是否落后，不能只根据设备型号推断。

⚠️ **字段顺序是硬契约**：作品计数（`conversion|traffic|uncategorized`）必须在**第 12~14 位**。
历史事故 DSH-079：iOS 曾跳过 9~11 位、把计数直接接在第 9 位，电脑端于是把「泛流量篇数」
当成 `versionCode`（面板显示 build 11），`workCounts` 整块丢失。任何新增字段都必须追加在**末尾**（`net:` 之前）。

## 在线相册服务发现（UDP 45832）

「电脑在线相册」（端口 45835，`online_gallery_service.py`）与上面的设备发现是**两条独立通路**。

- 电脑每 2 秒向全局广播与各网段定向广播地址发 JSON 信标（`service: DeviceShareHub-OnlineGallery`，含 `url` / `ip` / `port`）。
- 手机可**主动发**探测报文 `ZWMDS2_GALLERY_DISCOVER` 到电脑 UDP 45832；
  电脑收到含 `ZWMDS2` 的报文后会**立刻单播回**同一格式的 JSON 信标给发送方地址。
- 两端都必须实现「主动探测」这条快轨：
  - Android 已实现（并用它换网段后 2 秒自愈）；
  - iOS 收不到广播/组播（`com.apple.developer.networking.multicast` 需 Apple 审批，AltStore 侧载拿不到），
    但**发广播、收单播回信都不需要该权限** —— 因此 iOS 也必须发探测（`LanDiscovery.probeBeacon()`），
    整段 /24 单播扫描只能作为兜底（慢轨）。
- 事故参考 DSH-080：iOS 缺这条快轨时，电脑换 IP 会表现成长时间「拉取在线相册失败」。

三端同时发送全局广播和当前子网定向广播，兼容部分路由器不转发无线客户端全局广播的情况。设备超过 15 秒没有刷新即视为离线；进入传送页和手动刷新会主动重新探测。

## 投送流程

### 1. 创建任务

```http
POST /v2/tasks
Content-Type: application/json

{
  "taskId": "task-...",
  "text": "可选文案",
  "autoShare": false,
  "fileCount": 8,
  "messageId": "msg-...",
  "originId": "android-...",
  "destinationId": "windows-...",
  "contentKind": "screenshot",
  "expiresAt": 1785315600000,
  "hopLimit": 4
}
```

`autoShare` 是可选布尔值，缺省为 `false`。普通文件、文件夹和截图传送必须为
`false`，接收端只落盘；Android 系统分享目标收到“图片＋文字”时可设为 `true`，
接收端完成真实文件夹导入后才进入分享准备。旧客户端不发送该字段时行为保持安全。

`messageId`、`originId`、`destinationId`、`contentKind`、`expiresAt` 和
`hopLimit` 均为可选中转字段。没有这些字段时仍按旧版直接传送；存在最终目标且当前
设备不是目标时，可信新版客户端把完整任务保存为 `queued`，返回 HTTP `202`，再选择
直连目标或下一台新版可信设备转发。每次转发减少 `hopLimit`，同一 `messageId`
只处理一次；任务在最终目标确认接收、超过 `expiresAt` 或一小时后删除中转副本。
旧客户端可以继续发现和直传，但不能承担多级中转。

### 2. 上传文件

```http
PUT /v2/tasks/{taskId}/files/{index}
Content-Length: ...
X-File-Name: percent-encoded-utf8
X-File-Mime: image/jpeg
X-File-Sha256: ...

<raw bytes>
```

大文件支持断点续传。支持续传的发送端在创建任务时附带稳定的 `taskId`、
`resume: true`、`transferKey` 和文件清单；接收端会把未完成内容保留在任务目录中，
失败后不得把它当成已取消任务删除。发送端可查询：

```http
GET /v2/tasks/{taskId}
```

返回每个文件的 `receivedBytes`、`size` 和 `complete`。继续上传时，`PUT` 使用：

```http
X-File-Offset: 104857600
X-File-Length: 734003200
Content-Length: 629145600
```

`X-File-Offset` 必须等于接收端当前临时文件长度，`X-File-Length` 是完整文件长度，
`Content-Length` 是本次剩余字节数。接收端会对“已有字节 + 本次字节”一起做 SHA-256
校验，只有完整校验通过后才允许 `commit`。明确调用 `POST /cancel` 才会删除未完成
任务；旧接收端没有状态查询接口时，发送端自动退回从头传输的兼容模式。

### 3. 提交任务

```http
POST /v2/tasks/{taskId}/commit
```

接收端校验文件完整后写入私有作品库，并通知手机作品列表刷新。若任务是单个 ZIP，接收端会把其中每个有效作品文件夹分别导入；不会自动弹出分享页。

## 共享剪切板同步

> Android 0.6.23 起已移除该能力：新版 Android 不再读取/写回系统剪切板、不再提供悬浮窗或截图中转，也不再接受 `/v2/clipboard`。以下协议仅保留给仍支持它的旧版/其他端兼容说明。

同一可信 Wi-Fi 下已互相发现并登记的 Android 设备可发送：

```http
POST /v2/clipboard
Content-Type: application/json

{
  "senderId": "android-...",
  "originId": "android-...",
  "messageId": "clipboard-uuid",
  "hopLimit": 4,
  "items": [
    {
      "id": "android-...-uuid",
      "kind": "clipboard",
      "text": "内容",
      "updatedAt": 1785312000000,
      "deleted": false
    }
  ]
}
```

`kind` 为 `clipboard` 或 `phrase`。删除使用墓碑记录；相同 ID 按
`updatedAt` 后写优先合并。接收端只接受当前局域网来源 IP 与已登记设备一致的请求。
这仍是可信局域网便利机制，不等同于远程模式的密码学身份认证。

新版实时剪切只保留最新一条，使用 `messageId + originId` 在一小时窗口内去重；
需要中转时逐跳减少 `hopLimit`。旧版 Android 可把收到的最新值写入系统剪切板，iPhone
仅在前台读写，Windows 使用桌面剪切板；固定常用语仍按条目 ID 同步增删改。

### 4. 取消失败任务

```http
POST /v2/tasks/{taskId}/cancel
```

## 状态

发现包中的 `state`：

- `online`：空闲。
- `receiving`：正在接收文件。
- `ready`：兼容旧版客户端的保留状态；V3 正常提交后直接回到 `online`。
- `sharing`：兼容旧版客户端的保留状态；V3 分享操作不阻塞继续接收。

`GET /v2/info` 在手机端同时返回 `workCount`。旧版还可能返回
`relayVersion`、`relayEnabled` 和 `screenshotReceiveEnabled`；扩展字段均为可选，
Android 0.6.23 不再上报这些已移除的能力，旧客户端忽略未知字段仍可继续发现和直接传送。

## 分类库存扩展

Android 0.6.17、iPhone 0.6.9 起，`GET /v2/info` 可选返回：

```json
{"workCount":15,"workCounts":{"total":15,"conversion":8,"traffic":7,"uncategorized":0}}
```

这些值仅是本机作品库的聚合数量，不包含作品名称、文案、图片或路径。按分类自动补货必须读取对应分类；字段缺失时分类库存为未知，不能用 `workCount` 总数代替。旧客户端可以忽略该扩展。

## 安全边界

V2 局域网模式按产品要求不做配对和鉴权，只应在可信任的专用 Wi‑Fi 中使用。未来远程模式必须使用工作区身份、设备密钥与加密传输，不能把无鉴权的局域网端口直接暴露到公网。

远程传送不复用本页无鉴权 HTTP 入口。远程设备组身份、签名挑战、端到端密文、撤销和临时中继入口见 [`REMOTE_PROTOCOL_V1.md`](REMOTE_PROTOCOL_V1.md)。


## 通用成品库的作品列表分页

现有 GET /api/online/works 不带分页参数时仍返回兼容列表。通用库可传 limit（1 到 200，带游标时省略 limit 则为 50）。响应附 scanRevision、total 和 nextCursor，最后一页的 nextCursor 为 null。下一页保留分类、排序和筛选参数，并传 cursor=nextCursor。普通 HTTP 授权仍适用。

修改筛选后需从第一页请求，游标与筛选不匹配返回 400 invalid_catalog_cursor。目录快照更新或电脑服务重启后，旧游标返回 409 catalog_snapshot_changed，客户端应从第一页按新快照读回。真实目录叫「全部」时可用 categoryName=全部 精确读取，兼容参数 category=全部 仍表示汇总。

通用作品同时返回 contentVersion，根据作品直属文件的相对名称、修改时间和大小推导。后台空跑且内容不变时保留快照版本。旧客户端可以忽略这些字段。当前候选完成作品列表分页和页切换契约，图片页、目录增量传送和三端分页接入待实施。


## 传输统计的账期选择

电脑 GET /api/online/transfer-stats 与中继 GET /v1/stats 均接受可选 month=YYYY-MM，省略时使用 UTC 当前月份。电脑返回 local.monthKey 和 local.monthKnown。中继返回 monthKey，缺少该月项目记录时返回 month=null，历史月份的设备用量只按该月记录选取。当前暂存量独立于月切换。手机端可独立查看已留存的本机使用记录。

中继 workspace 计数可用于分析项目操作，账号级计费用量未知时，进度比例和费用估算均为 null。标准存储额度单位为 GB-month。电脑本机授权统计可在云端不可达时返回，网络刷新失败不写入历史空数据。手机端月份控件和 R2 专属详情继续按 V19 原型实现。
