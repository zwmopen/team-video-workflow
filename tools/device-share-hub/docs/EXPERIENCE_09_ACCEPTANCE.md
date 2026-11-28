# 团队工作相册 0.9 候选验收与交接

## 发布与源码

- 稳定版 Android/iOS 0.8.155 build 266 与 Windows 原生便携版 V4.3.35 已公开。发布资产含两个移动包、Windows 便携程序、源码 ZIP、校验文件和 Windows 说明。客户端更新索引读回 0.8.155。 [稳定版发布](https://github.com/zwmopen/gallery-updates/releases/tag/v0.8.155)
- 0.9 系列提交在 `codex/image-processing-core`。正式分支 `main` 的 push 会触发稳定更新索引发布。目前通过 PR 保留候选实现与验收记录。 [合并请求](https://github.com/zwmopen/team-video-workflow/pull/37)

## 已取得的实测结果

| 环境 | 已验证 | 证据 |
| --- | --- | --- |
| Windows 0.9.0 核心 | JPEG、PNG、WebP 实际导出，多轮 JPEG 量化表、方向、透明、种子复现、来源与派生文件校验以及输出冲突保护 | [Windows CI](https://github.com/zwmopen/team-video-workflow/actions/runs/46155289793)，本机回归也通过。 |
| Windows 100 张 | 12 MP 合成样本，单张 2.46 秒，100 张 245.35 秒，批量峰值工作集 101,433,344 字节，SSIM 0.99844，PSNR 38.14 dB。该 CI CLI 为 1,558,016 字节。 | 同一 run 的 `image-processing-windows` 包内 `benchmark.json`。 |
| Android 0.9.0/267 | 小米 15 安装、版本回读、启动、打开旧设置弹窗与算子控件 | [Android 安装包构建](https://github.com/zwmopen/team-video-workflow/actions/runs/46154530740)，截图只保存在本机验收目录。 |
| iOS 0.9.0/267 | macOS CI 构建通过，通过 USB 签名安装并从 iPhone 回读实际版本 | [iOS 构建](https://github.com/zwmopen/team-video-workflow/actions/runs/46154530740)。 |
| Android 资源基线 | 小米 15 短时空闲采样峰值 PSS 242,501,632 字节。该数是整进程的空闲基线。 | 本机 `android-idle-baseline.json`，100 张真机负载待测。 |

## 0.9.1 所改路径

- Android 和 iOS 的图片加工使用独立可滚动页面。保存或取消处在滚动区域之外。强度、算子、元数据和高级参数保存于本机首选项。预览使用与分享相同的原生加工器。
- 统计以本机历史、当前云端配置、电脑统计服务、手机当前访问云端及团队用量分别显示。Android 旧版的本机用量来自持久化接收累计，团队云端数字来自实时请求或电脑转存，两者的更新时间和授权依赖不同。历史有数值与当前无授权或无法访问可以同时成立。
- Android 传统工具弹窗通过统一选择四种配色资源，覆盖当前调用统一主题的页面。移动端统计页面对各自请求设独立状态，有重试和总等待上限。iOS 本机三项用量暂未找到同义客户端历史计数，显示未知。
- 设置可见文案调整为界面风格、显示模式、连接方式、实况生成方式和传输用量。Android 更新说明移除默认显示的网络地址。

## 待验收与边界

| 范围 | 后续验证 |
| --- | --- |
| 0.9.1 图片加工与用量 | 在 Android 和 iPhone 核对独立设置、两种界面风格和深浅组合、增大字体、返回与保存、重启恢复、原图文件保护、加工失败回滚。真实云端按有权限、未配置、访问失败、成功和超时逐项记录，并保留刷新时序。 |
| 剩余全局页面 | 三种相册、传送、实况、分享、自动整理、回收站、剪贴板和更新逐页验收。自绘菜单、系统分享面板、Windows 两种显示模式及应用弹窗还须排查。 |
| 跨端 | 首选项同步、相同输入在三端的派生文件一致性、耗电及温度负载均须单独实测。 |
| 引擎 | HEIC、较高位深输入以及完整设备元数据模板仍待实现。本次 Windows 对比界面作为单独工作台交付。 |

0.9.1 构建日志见 [候选 CI](https://github.com/zwmopen/team-video-workflow/actions/runs/46156302869)。编译和装机结果与实际功能验收分别记录。
