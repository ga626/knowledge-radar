# 能力包与本地健康台

KnowledgeRadar 不会要求你在第一次安装时配置所有服务。核心网页研究、学术资料、视频理解和需要登录的平台是相互独立的能力包；未配置的能力会显示为“待按需配置”，不会把核心能力标记为故障。

## 配置中心与本地组件的分界

| 能力包 | 何时配置 | 本机保存内容 | 重要边界 |
| --- | --- | --- | --- |
| 核心网页研究 | 希望搜索或提取公开网页时 | 你选择的搜索服务配置 | 优先使用已授权、已配置的 AnySearch，免密钥 DDGS 用于补充；需要更广覆盖、稳定性或特定索引时再配置搜索服务。额度、网络与来源可访问性仍会影响结果。 |
| 学术资料 | 希望扩展学术元数据来源时 | 可选 API 配置 | 机构授权、付费墙和 provider 额度不会被绕过。 |
| 模型服务 | 需要视频、图片或模型理解时 | 可选模型 API 配置 | 调用可能计费；本地转写模型与媒体缓存不在能力中心配置。 |
| 登录平台与招聘 | 实际访问需要登录的平台时 | 你的浏览器 Profile 与本地状态 | 登录/扫码由本人完成；暂时风控等待到期后作有界只读尝试，不自动解验证码或绕过挑战。 |

能力中心只展示上述需要填写 Key、URL 或完成人工登录的配置。
普通网页发现支持三种路由偏好：`auto`（有 AnySearch Key 或自定义地址时优先已配置来源，没有时优先 DDGS）、`keyless_first`（优先免 Key 来源）和 `configured_first`（优先已配置服务）。路由切换会记录实际来源和降级原因；免 Key 公共网页搜索不等于平台站内搜索。可在控制台「配置中心 → 网页搜索顺序」选择，也可在 `config/runtime.env` 中设置 `KR_WEB_SEARCH_MODE`。诊断与隐私属于“设置与帮助”，不再伪装成一个待配置能力。

- 自动网页搜索默认共用 12 秒，每轮最多 5 秒。保留已有结果；网站暂停、配置未授权和实际发送分开记录。只指定一个来源时不扩大发送范围。
- DDGS 网站可选 DuckDuckGo 或 Yahoo，`DDGS_BACKENDS` 只指定一个网站。换网站不会开启被旧配置禁用的 DDGS，请在来源详情中单独启用。DuckDuckGo 要求验证时会暂停 30 分钟；网站选择和查询顺序不会关闭已授权的计费补充。SearXNG 已退役，旧配置不会执行。
- 配置中心按已有回执展示最近一次结果和上次成功时间；候选只证明搜索发现，详情按当次请求判断。没有回执表示未知。归档状态只读登记的缺口，不扫描或重建笔记。


本地组件页按功能展示，而不是按“电脑已有软件 / 任务时下载”分类。插件本体只安装控制台与基础研究路径；Browser Link 与 KR OpenCLI Bridge 扩展文件随包校验并准备；具体平台只启用其调用合同要求的通道，首次由本人在 Chrome 加载和确认。其他需要下载的运行时/模型先生成计划、再第二次确认；打开页面不会自动下载。Chrome、Node 与 Obsidian 软件提供官方引导。

| 按需能力 | 下载到哪里 | 何时需要 | 不会做什么 |
| --- | --- | --- | --- |
| Playwright Chromium | 网页采集与自动化 | 动态网页或受支持的浏览器流程 | 不自动登录、不调用付费 API。 |
| 小红书、BOSS 与微信日常浏览器连接 | 当前数据根的 OpenCLI 依赖与无密钥绑定 | 小红书站内搜索和深读、BOSS 动态页、微信读书与公众号补读 | 需要 Node.js、日常 Chrome 与本人确认扩展权限；单账号，不复制 Cookie、不关闭日常浏览器。 |
| 媒体下载器 | 本地媒体理解与转写 | 需要获取公开音视频时 | 仅在控制台确认后安装；实际任务仍遵守内容访问规则。 |
| 本地语音转写（0.6B） | 本地媒体理解与转写 | 无字幕且需要转写时 | Qwen3-ASR 0.6B 运行时与固定版本权重统一安装；任务结束后退出。 |

Chrome、Node.js/npm、FFmpeg 不再单独归入“电脑已有软件”：它们分别显示在平台账号或本地媒体处理功能内，提供官方安装引导和重新检测。组件页不再列出 Camoufox、FunASR、sherpa-onnx 或其他实验模型。Office 解析使用无模型 Docling；扫描件和图片文字默认上传硅基流动 PaddleOCR-VL 1.5；云端失败不自动转 CPU。本地可选组件仅语音转写和 Office 解析，共用一个计算名额。云端图文语义与音视频理解继续使用百炼 Omni。

仍可手动使用安装器：先运行 `capability-plan`，确认网络、登录、费用和重启边界，再将本次返回的令牌传给 `capability-apply`。令牌只对当前版本与数据根的当前计划有效。

```bat
python scripts\product_install.py capability-plan --capability browser
python scripts\product_install.py capability-apply --capability browser --confirmation <plan 中的 confirmation_token>
```

小红书不再使用上面的旧 bridge 安装入口。维护者先用 `python scripts/kr_opencli.py prepare --source-root <已审查的OpenCLI构建>` 准备固定版本，再运行 `start` 和 `inventory`；本人在日常 Chrome 加载随包 KR OpenCLI Bridge 后，用 `bind --browser chrome --context-id <核对的context>` 绑定。`status` 只读检查连接。运行时准备要求固定受审查构建；随包扩展不自动获得浏览器权限。组件页分别显示文件准备、通道连接与站点登录，扩展在线不等于账号已登录。

## 本地健康台

学术检索保留现有 `search_academic` 入口。中文任务会纳入国家科技期刊平台开放获取库（`napstic_oa`），无需注册或 Key 即可检索论文元数据和摘要；全文下载按原站登录与授权要求处理。Semantic Scholar 已有适配及本地 Key 配置入口，配置获批 Key 后参与按需补查；未配置时其他公开学术来源仍可使用，匿名调用可能限流。

Release 用户运行 `%LOCALAPPDATA%\KnowledgeRadar\console.cmd`（`configure.cmd` 兼容）后，浏览器中的固定本地页面会显示：

- 哪些能力包已具备最小配置；
- 哪些浏览器组件已准备、小红书日常 Chrome 是否连接，以及各自的安装引导；
- 产品数据根的分类空间摘要；
- 只针对已过期媒体缓存的可恢复隔离操作。

控制台可生成脱敏的数据根迁移计划，再确认执行；恢复原目录也需两次点击确认。复制、校验、路径重绑定及切换沿安装器同一合同，命令行入口仍可用。脱敏诊断可在本机查看或导出，适合在提交 Issue 前人工核对；不要上传任何 Profile、Cookie、日志或原始配置文件。

页面只监听 `127.0.0.1`。密钥不会回显，空间摘要不显示文件名、路径或内容。隔离操作要求同源会话 token，且只会把 manifest 已登记且过期的媒体缓存移入可恢复隔离区；它**不会**删除 API Key、浏览器 Profile、Cookie、日志、模型或未知文件。

## 更新与排错

- 更新程序不会改写产品数据根；你已填写的配置和已登录的资料会保留。
- 若新版本无法运行，使用 `python scripts\product_install.py rollback` 恢复上一个 active 版本；不会删除数据。
- 安装后需要重启或按 Codex 支持的方式刷新，令 Codex 重新读取唯一的 MCP 配置块。详见 [产品安装与更新](PRODUCT_INSTALL.md)。
- `health_check` 与 `get_capabilities` 返回的是运行时的脱敏状态；“需要人工操作”或“预期降级”不等于核心服务崩溃。

## Obsidian 与知识归档

组件页区分软件安装与归档目标授权，提供 Obsidian 官方下载。授权后按动态项目名/年份/日期时间任务保存总报告和全部有效来源文本；报告已到、资料待补和完整交付分别显示。状态位于本人选择的数据目录，升级保留。旧布局通过有归属、身份和哈希检查的计划迁移，人改内容保留。


### 从线索到证据

`kr_research` 的 `first_wave` 对选中的小红书和招聘来源只查公开索引，按域名过滤，不能推断账号可见范围。需要站内搜索时仍使用 `search_xiaohongshu` 或 `search_recruitment`。B 站使用 HTTP 搜索；视频简介不是字幕。GitHub 公开资料可通过 REST 读取，`gh` 按需启用；智联仅保留历史离线解析。

`get_capabilities` 的 `read_routes` 是声明，`get_content_detail` 的 `capability_route` 是请求计划。评论、转写、图片 OCR、媒体处理可同时请求，以 `content_coverage`、实际来源与固定证据为准。微信默认先读 HTTP，仅结构缺失且已绑定时补读；设置 `transport=http` 可排除浏览器。BOSS 和猎聘优先核对公开职位详情；登录、风控、任务未知状态仍按站点约束处理。控制台「浏览器连接中心」按平台提示下一步；连接就绪不证明站点已登录。

锁定的 Windows 运行时包含 DDGS 和 Playwright 的 Python 库；这不代表已下载 Chromium、安装可选的 yt-dlp、FFmpeg 或本地转写模型。浏览器扩展、运行组件与登录状态分别核验。保存固定证据不要求安装 Obsidian。
