# 维护与恢复：仅在处理相应问题时读

正常交付仍由主 Skill 的绑定、提交、回读完成；以下不是每次研究的检查表。

- 历史归档：新任务按项目／年／月／日／时间任务归档，任务名只留时间与标题；恢复沿原研究日期，不另建“补档”项目。已有文件先计划核对身份与哈希，再原地登记；旧固定证据受控导入保留原 ID，不继承旧评审。使用 `manage_research_artifacts` 的 plan/apply 动作，不绕过用户修改/移动/删除保护。
- 审阅：复杂争议可用现有调查、关键命题、替代品与撤证记录，不新造账本。选择这些动作后遵守其局部前提；普通总结不自动附空审阅表，需要时显式 `include_review`。未审不是程序判假，也不是禁止交付。
- 评测维护：用 `read_knowledge`/`update_research` 的 `action=evaluation` 处理现有队列并留依据。界面纠错待 Agent 接手，不自动启动研究或付费评分；源码测试、正式安装试验与语义质量结果分开。
- 工具故障：先按返回状态区分未执行、未知结果和已完成；查询旧任务/回执不重放。完整能力与浏览器历史只在确需诊断时读，不把旧等待记录当本次登录状态。

接收待记账 pending_ledger：先查原接收单和账本；只用原身份、同版、同稿恢复，禁止换 producer 重投。多历史单或同版冲突保留现场。修订用新 version、新授权路径及 previous_version。审查对应 draft_sha256，与作者稿不符时重新审查。分别核本地、Vault、来源与新增证据；只读查询不补投。

## 平台采集结果与上游变化

- `get_capabilities` 中的 `platform_routes` 只是当前代码声明的路由，不探测账号登录或网页可用性。真实调用结果的 `platform_operations` 只描述本次操作；`unobserved` 表示本次没查，不能推成该平台整体不可用。`partial`、`empty`、`needs_interaction` 与 `unknown_outcome` 按各自回执处理；未知结果先查原回执，不重发。
- BOSS 列表网络响应只能按当前搜索上下文和精确岗位 ID 补齐已渲染岗位；关联失败保留 DOM 字段。短正文可作为已验证但覆盖有限的内容交给用户，`body_verified` 不代表完整职位要求。
- 小红书类型筛选只有在控件状态或页面刷新得到确认后才算成功；否则只返回同关键词、可见且带签名链接的卡片，并在结果里说明这是有限回退。上游 OpenCLI 搜索脚本不作为 KR 的过滤执行器。
- B站评论接续需保留固定分页大小、已见根评论和置顶评论身份；窗口内完成不代表平台全量。用户报告上游升级后异常时，先核当前锁定版本、桥接合同和小样本结果，不把“包已安装”当作兼容证明。

## 宿主缺卡或断连

用 `knowledgeradar mcp health_check kr_research get_capabilities` 精确发现一次；仍缺就说明本对话的原生工具不可用。保留已取材料，其他独立来源继续。只有宿主原生 `health_check` 和 `get_capabilities` 两份回执才能确认恢复。不要重启宿主、重写注册或新建网关。

已授权使用 KR 且可确认正式安装身份时，可以使用同一安装的 `knowledgeradar.cmd`（默认在 `%LOCALAPPDATA%/KnowledgeRadar`），明确标为命令行降级。先 `runtime status` 查内核；在途操作只查 `runtime receipt 原请求ID`，丢失编号用 `runtime receipts --limit 20` 查找。必须核对结果内容；仅 recorded 或 completed 不代表业务成功。未知结果不重发，不改动原请求。仅独立新操作可先 `capabilities --tool 工具名` 核实当前版本参数，再 `invoke --tool 工具名 --input 临时UTF8参数文件 --request-id 独立请求编号`，记下编号，使用后清理临时文件；沿用项目、任务、费用和授权边界，不复制认证、不绕开人工确认。命令行也不可用就保留缺口。
