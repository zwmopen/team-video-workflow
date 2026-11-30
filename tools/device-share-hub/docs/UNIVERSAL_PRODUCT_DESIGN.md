# 电脑在线相册通用版

Windows 应用和脚本使用同一服务和每用户配置。主界面提供相册目录、手机访问方式、加工开关、启动状态和设备批准。文件收发中控沿用自己的收发路径。电脑相册应用可单独运行。

## 日常使用

完整解压 Windows x64 便携包后双击 Start-OnlineGallery.cmd。两个项目交付包均包含源码。便携包额外提供 Python 运行环境。完整首启、配置、改造与回退说明见 [朋友与 AI 交接](USAGE-Windows-GALLERY.md)。

## 设计与配置

- 本机配置位于 `%LOCALAPPDATA%\DeviceShareHub\Gallery\settings.json`。默认相册目录为空、同网段只读、图片加工与自动 LIVE 关闭、跨网中继关闭。设置和资源与程序目录分离。
- 普通目录按文件夹分组显示图片和 MP4，跳过指向目录外的链接。保留已有生产库的货架扫描作为迁移模式。
- 设备审批复用手机签名验证和电脑批准页面。局域网浏览只授权读取相册。老用户的工作台在保留业务兼容配置时仍支持已有签名操作，通用目录不开启该选项。
- 本机 FFmpeg 资源按需下载约 31.2 MB，校验固定 SHA-256 后只提取渲染程序。手机上的本机 LIVE 偏好仍由用户控制。资源来源见 [ImageIO FFmpeg 0.6.0](https://pypi.org/project/imageio-ffmpeg/0.6.0/#files)。
- Windows 便携包只包含源码及基本运行环境。大型加工资源保留独立下载，后续可提供离线组合包。

## 维护与发布

`scripts/package-gallery-portable.py` 从同一允许清单生成源码包与 Windows x64 便携包，依赖见 `scripts/gallery-runtime-requirements.txt`。生产库路径、用户设备、资源和本机日志保留在使用电脑。公开分发前在另一台 Windows 与 Android/iPhone 真机核对安装、目录、批准与更新，再从对应源码标签生成发布附件和校验值。现有稳定升级通道与本机安装候选分别管理。
