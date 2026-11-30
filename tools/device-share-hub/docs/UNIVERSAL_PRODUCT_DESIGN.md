# Windows 脚本入口与通用成品库

Windows 管理界面和脚本调用同一个在线相册服务。打包入口是 scripts/package-gallery-portable.py。源码包和便携包均以 Start-OnlineGallery.cmd 启动，便携包同时携带兼容的 Python 运行环境。

- 本机路径与配置保存在 %LOCALAPPDATA%\DeviceShareHub\Gallery\settings.json。新配置为空白、默认需要批准、默认关闭图片加工、自动 LIVE 和跨网中继。显式选择直接浏览可在受信局域网内只读分享选中的目录。
- 通用库按成品库／分类／作品读取，沿用现有文案、页序和元数据解析。旧目录使用 legacy 兼容模式。通用库的外部原素材挂载、增量索引、30 万图片与手机完整回归仍在实施。
- 资源包由用户从界面发起下载。Windows 渲染包保存在用户目录，校验 SHA-256 后安装。现有移动图片加工模块的拆分以同条件包体分析为准。
- 打包时选择独立输出和空暂存目录。发布资料以实际构建摘要、校验值和设备验收为准。

当前用法见 [Windows 候选使用说明](USAGE-Windows-GALLERY.md)。V19 的实现和验收条款见 [正式实施规范](STANDALONE_ALBUM_IMPLEMENTATION_SPEC.md)。
