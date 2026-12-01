# 团队工作相册

**让手机和电脑共享工作素材与作品库。** 一套面向日常工作、跨设备文件收发和内容发布准备的工具，支持 Windows、Android 与 iOS。可以独立使用，团建工作台只是可选入口，不是安装前提。

[下载安装](https://github.com/zwmopen/gallery-updates/releases/latest) · [使用与架构指南](docs/工作相册-使用与架构指南.md) · [更新日志](CHANGELOG.md) · [AI 开发交接](AGENTS.md)

## P0｜工作相册唯一化（2026-12-01 新增开发待办）

用户目标：Windows 只保留一个正式独立「工作相册」入口；先将旧独立相册与素材分发中控的有效文件传送、Windows「右键 → 发送到 → 工作相册」、在线设备选择、图标、配置及授权能力合并到本产品，再经过真实传输验收和备份后逐项清理旧安装。**目前只确认云端文档，未核验本机三个安装入口、未执行卸载。**

唯一执行与验收主文档：[三应用归并、右键发送与旧版清理任务](docs/WORK_ALBUM_UNIFICATION_AND_LEGACY_REMOVAL.md)。实现应遵循原 V19 规范、原有文件发送回归和独立交付要求，不创建第二套项目。

## 软件能做什么

| 模块 | 用途 |
| --- | --- |
| 电脑在线相册 | 手机按需浏览电脑成品库、图片、文案；不需要同步整库。 |
| 手机本地作品与相册 | 管理接收的作品、查看图片及准备系统分享。 |
| 文件传送 | 在受信任设备之间收发文件，核对传输回执和文件完整性。 |
| 原图与实况 | 查看高清素材，使用受支持版本的图片加工与实况能力。 |
| 设备与权限 | 电脑确认设备身份、管理在线目录访问和操作权限。 |
| 可选跨网连接 | 支持版本对应的 P2P 与 R2 中继能力；不保证所有网络都能直连。 |

上表概括项目已有能力方向，具体客户端支持、限制与验收状态以对应版本及交接记录为准。

## 下载与版本状态

| 平台 | 正式安装入口 |
| --- | --- |
| Windows | [Release 中的 Windows 产物](https://github.com/zwmopen/gallery-updates/releases/latest) |
| Android | [Release 中的签名 APK](https://github.com/zwmopen/gallery-updates/releases/latest) |
| iOS | [Release 中的 IPA](https://github.com/zwmopen/gallery-updates/releases/latest)，按侧载签名条件安装 |

唯一正式版本索引：[gallery-updates/latest.json](https://github.com/zwmopen/gallery-updates/blob/main/latest.json)。它记录版本、下载地址、SHA-256 及构建源码 commit；本页不另维护易过期的手工版本表。

**开发与交付状态（2026-12-01 云端核对）**

- 正式版本以实时发布索引为准；本次 [v0.9.4 发布](https://github.com/zwmopen/gallery-updates/releases/tag/v0.9.4) 包含 Android 0.9.4（272）、iOS 0.9.3（270）及 Windows 4.3.35。构建源码 `57317c0`，CI [46600328490](https://github.com/zwmopen/team-video-workflow/actions/runs/46600328490) 7 个 job 全部通过，发布索引的源码记录已根据实际构建日志校正。
- V19 正式实施规范已进入 main，属于确认后的开发合同，不代表全部功能已经实现。
- Android 两台真机覆盖升级与局域网浏览验收见[闭环清单](docs/闭环清单.md)（本地执行记录）；iOS 真机验收以及 Windows 独立交付完整验收不能由 CI 成功推断。具体待办见[GitHub Issues](https://github.com/zwmopen/team-video-workflow/issues)。
- [已确认的电脑设计](docs/prototypes/desktop-approved.html) / [手机设计](docs/prototypes/mobile-approved.html) 是开发参考，不是已发布软件截图。

## 首次使用

1. Windows：完整解压或按所选版本的说明安装，启动实际相册服务；选择自己的成品库根目录及独立接收目录。
2. Android/iOS：按相应平台安装条件操作。已有应用升级时先确认签名兼容，不以卸载绕过签名错误。
3. 先在同一个可信局域网连接，确认电脑端设备权限，用无隐私的测试作品完成浏览、文案复制及文件收发。
4. 成功后再启用必要的自启动、远程配置等功能；V19 目标为 R2 默认关闭、P2P 优先，使用已发布版本时核对实际设置，不继承他人的账户和授权。

详细操作、排障、独立交付及限制见 [使用与架构指南](docs/工作相册-使用与架构指南.md) 和所下载版本的随包说明。

### 成品库数据结构

```text
成品库/
  安吉/
    某作品/
      P1-封面.jpg
      P2-内页.jpg
      文案.txt
      metadata.json
  莫干山/
  团建小游戏/
  民宿主题/
  _历史归档/
```

V19 合同：一级实际文件夹为分类，二级为作品；精准/泛流量属于标签维度，而非固定分类。下划线开头的目录忽略。保留原有文案与 metadata 契约，不为安装软件迁移或重写原库。旧版本行为可能不同。

## 架构与仓库边界

```text
team-video-workflow/
  tools/device-share-hub/     # 唯一相册开发入口
    android/                 # Android 客户端
    ios/                     # iOS 客户端
    scripts/                 # 服务、构建与维护工具
    docs/                    # 产品合同、指南、测试及交接
  tools/image-processing-core/ # 共享图片加工核心
  tools/live-photo-core/       # 共享实况核心

gallery-updates/              # 安装包、更新清单、发布源码快照
```

Windows 后台管理电脑作品库与文件传输，管理界面提供操作入口；手机按需浏览或接收文件。远程信令用于建立连接，P2P 尽量直连，R2 为可选中转。正式版本的协议及路由以对应源码和验收证据为准。

两个仓库属于同一个产品：源码在这里维护，发布仓库只分发，不另建产品真源。

## 文档导航

| 阅读目的 | 文档 |
| --- | --- |
| 普通用户：使用、安装、排障 | [使用与架构指南](docs/工作相册-使用与架构指南.md) |
| 项目结构与朋友交付 | [项目结构与分客户端交付](docs/PROJECT_STRUCTURE_AND_DELIVERY.md) |
| 正式产品规范 | [V19 实施合同](docs/STANDALONE_ALBUM_IMPLEMENTATION_SPEC.md) |
| AI 开发与维护 | [AGENTS](AGENTS.md) / [执行指令](docs/LOCAL_AI_EXECUTION_PROMPT.md) / [维护交接](docs/MAINTAINER_HANDOFF.md) |
| 网络及设备协议 | [协议](docs/PROTOCOL.md) / [局域网更新中转](docs/LAN_UPDATE_RELAY.md) |
| 构建、签名、恢复 | [源码构建与恢复](docs/SOURCE_BUILD_AND_RECOVERY.md) |
| 验收与故障 | [测试手册](docs/TEST_PLAYBOOK.md) / [问题台账](docs/BUG_LEDGER.md) |
| 历史变化 | [CHANGELOG](CHANGELOG.md) / [原 README 历史快照](https://github.com/zwmopen/team-video-workflow/blob/fee1a8d39277fc65ea12aa455d99ed8e3861fe01/tools/device-share-hub/README.md) |

## 维护与发布原则

- 以正式 main 合同和实际工作树为准，先核实 Git 差异、运行状态、签名与数据边界；不以文档推断已上线。
- 自用和朋友交付采用同一产品、独立配置；不提交业务作品、个人运行数据、账号令牌或签名私钥。
- 源码提交、构建、签名、真机测试、正式发布分别记录；稳定索引只能指向经过批准及验收的真实产物。
- 每次发布同步更新 CHANGELOG、发布说明和机器可读版本索引，README 保留产品导航，不堆积历史开发日志。
