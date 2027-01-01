# 官方搜索结果与可见页面交回

保存宿主搜索结果或检查项目归档授权时读；官方搜索可以直接开始。

当前调研用宿主实际开始时间和本地时区偏移，笔记日期与之对齐，避免跨午夜时把 UTC 日期当本地日期；历史材料保留原日期及时区。项目未确定先保留本地笔记，不猜项目。`waiting_project` 表示本机收妥、投递未完成：按 `next_action` 区分待授权与已配置等待投递；用原 `project_id`、`producer`、`source_task_id` 和 `version` 查 `research_intake_status`，不要另建任务。

用 `record_research_candidates_tool` 一次性交回真实 `host_reference`、实际 `query` 和工具名；无可用载荷用 `unavailable`，确认零命中才用 `no_results`。宿主声明不是 KR 原生取证，不编造引用或工具返回。

已打开页面的实际可见文字可附 `visible_text`、`visible_scope`（`excerpt`/`page_text`）、`truncated` 与带时区 `retrieved_at`，保存为可回读快照；摘要和截断内容不称全文。

保留实际 `observed_url`、`observed_reference`；请求特定页时另附 `requested_url`。`url` 对应实际页面，重定向仅附实际观察到的 `redirect_chain`。URL/ref 错配停止挂接，身份缺失标未核验，不把错页正文挂到目标来源。KR 不能替宿主证明引用真实性；精确字段组合看工具合同。

混用不同工具时按任务汇总。已建 KR 任务由主研一次 finalize_research_task；超过 100 条或来源正文总计超过 2 MiB，先用 manage_research_artifacts 的 stage_research_sources，传 project_id、research_task_id、version、从 1 开始的 number、total 和 sources。每批最多 100 条和 2 MiB，按序把返回的 batch_id 放入 delivery.batch_ids。缺批补原批，不改批号，单条超限分段标明原文位置和范围。单份报告超过 2 MiB 保留本地原稿，明确标记另交的是摘要。

## 外部成果交接

尚未建立 KR 任务且由官方搜索或第三方插件主导时，用 `manage_research_artifacts(action=receive_research)`。传所属项目、实际来源类别 `codex_official` 或 `external_plugin`、工具名 `producer`、来源侧稳定的单项研究编号 `source_task_id`、带原时区的开始时间 `occurred_at`、标题和最终文本 `content`。混合研究只交一份总报告，在 `tools` 列出参与工具；若已有 KR 任务，改走 `finalize_research_task` 的 `delivery`，不要再以其他身份建单。同一聊天中的不同研究各用独立任务编号。结果可以是部分、取消或无结果，按实情写简短说明。异步任务先用 `result_state=awaiting_summary` 留空正文，收到最终稿后用同一身份和版本补交。把可留存的来源逐项放入 `sources`，包括未引用材料。保留标题、来源引用和可公开的 URL，按实际取得内容选择 `link_only`、`excerpt` 或 `document_text`，后两项附交回的原文字节所对应的文本。已有固定版本可用 `attach_evidence` 关联同一任务。状态查询用 `research_intake_status`。`durably_received` 表示本机收妥，只有投递回执确认目标文件和来源完成时才报告入库。

不能直调 KR 的来源可向已启用的项目交付目录发布相同 JSON，先写临时文件，再原子改名为唯一的 `*.ready.json`。启动及运行中会核对积压。普通聊天回合或只有链接的任务不自动产生全文；未接入此交接的宿主或工具需要显式提交。缺目标或冲突须告知，不覆盖用户修改或重建用户删除。

## 项目绑定与授权

归档先从宿主项目列表或用户明确的绑定取得稳定 `project_id`，不要拿显示名、当前目录或线程 ID 代替。`manage_research_artifacts(action=list_targets, project_id=...)` 只检查项目默认目标，不列举其他项目或返回授权句柄。旧版未声明此动作时不试调。缺目标不要翻数据库、源码或在 Vault 根目录另写副本。未获授权时保留本地成果和原回执，明确缺哪一端；补配前核对同项目待交付范围，补配后沿原回执查状态，不重交。项目已有本地和 Vault 授权时，可用 `manage_research_artifacts(action=configure_research_archive)` 配置默认目标，保留两个授权句柄及库内项目目录。用户要求单项仅留本机时，KR 任务首次登记用 `archive_local_only=true`，外部交接用 `local_only=true`。已有单项绑定沿用它的目标。


本版收件：收到文字后，`local_index.status=readable` 表示可按 `version_id` 通过 `read_knowledge(fetch)` 回读，`waiting_project` 仍表示未向目标目录交付。配置 `configure_research_archive` 只设本地时省略 Vault 两项，双端需同时提供；新配置不自动投递旧记录。先用同样的目标和 `preview=true` 查看未绑定回执；仅在明确选定后把 `receipt_id` 放入 `include_receipts` 提交。原任务本地限制和已有目标不随默认值变化。旧版无预览参数不得套用此行为。

## 原生任务交付

用宿主稳定 `project_id` 查 `list_targets`（仅在已声明时），不用目录、显示名或线程号代替。缺授权时保留本地成果和原回执，不重交；有授权才用 `configure_research_archive`。单项仅本机：首次登记 `archive_local_only=true`，外部交接 `local_only=true`。

KR 原生调研完成时，用 `finalize_research_task` 提交已授权目录内最终 Markdown 的确切 `report_path`，或用 `summary_text` 交回作者的实际结论。有作者总结时，在 `delivery.result_state` 明确 completed、partial、cancelled 或 no_result；参与工具填 tools，获准来源填 sources。无总结仅记录研究进展。审查意见可放 findings（区分原话、出处、主研决定和理由）；自报不等于独立验证。手工绑定、`submit_report` 和固定来源仍然可用。分别读取报告与来源回执；有效取得的转译材料（含未引用与反证）一并保留。

核 storage.receipt、index、delivery。未收件先解决身份或路径；本机已收且可读无需等外部目录。冲突保留人改。不要将投递、索引、模型可读混为一谈。
