# 客户声音与竞争解释

官网回答厂商宣称、功能和定价边界；客户记录回答具体人在什么工作中用哪个版本、结果如何。查到一个产品后，追同对象的实际部署、正反体验和替代做法，不把营销帖或案例库当独立客户群体。

区分线索、个案与模式。具备时间、场景、细节和可核对结果的个案值得深读；多个独立对象反复出现同机制才增强模式判断。转载、翻译、同一公关稿和共同激励不构成独立互证；匿名也不等于无价值。程序可以记录关系，不能替你判可信。

需要因果判断时保留有意义的其他解释，再找能区别它们的材料。例如“客户放弃”可能源于体验、数据授权、预算或客户自身变化，不能仅凭停更公告选一个原因。反证要真的改变结论、范围或置信，标注未核实不等于完成降级。

“前三痛点”需要相应总体与研究口径，否则写成优先验证的假设。建议比较同一客户任务的购买、集成、自研、人工增强或暂缓，按决策用途选择，不强制所有事实做替代品表。

## 目录发现与深入阅读

`search_public_catalog` 按需补查匿名目录。hn 最新/热门/招聘、搜索→detail→replies/author；stackoverflow 搜索或最新→detail/answers/replies/history；reddit 社区→主题/回复；npm 搜索→包名 detail/history；github 仓库 owner/repo 的 releases/history、compare（query 两个完整 SHA 以 ... 相隔）和 replies（query 议题号）；openalex W 编号 citations/references；apple_podcasts 搜索/热门→episodes；wayback history 给无参数网址和日期；sec history 给 CIK，旧分段或 detail 的申报号/文件名放 query。B站 popular/author/series/replies、V2EX author/replies、YouTube 明确使用已配密钥时 author→playlist 或 series→playlist。小红书 listing 选 latest/feed/author；卡片类型与站内筛选分别核，site_filter_confirmed 不为真时仅说明可见卡片，最新排序另看 sort_confirmed；BOSS 站内 boss_filters 未证实生效时逐岗核对。牛客、LinkedIn、抖音、小宇宙的 browse/search/detail 仅尝试公开可见页面；无正文、需要登录、跳转、没有后页证据时保留缺口。列表、简介、下载地址、快照目录不冒充正文。取得版本要继续读。站内搜索与外部线索分开。没有实际返回不能宣称接通。抖音话题卡可接详情，文案不当原声。抖音动态空壳可在隔离浏览器内渲染一次，搜索页链接不证明相关或读过详情。遇验证、跳转或仍无内容时，保留 page_url 供人工查看；不自动重试，不把登录后的页面当成匿名浏览器已恢复。牛客职位 browse 取推荐窗口，search 在可见搜索框尝试一次，只有列表变化且标题匹配才算局部站内命中；遇服务异常时另标推荐窗口字面线索，遇验证停止。两者都不算全站搜；小宇宙 author 用节目 ID，detail 用单集 ID，介绍不等于节目原话。导航映射的 kind、coverage、derived 可选；报告、派生记录和同源不同版不增加独立信源数。

## 名单、分母与上下界

有限总体先冻结名单，逐 ID 分已读、重复、不可读、待判与分类；`read_knowledge(cohort)` 传原 ids、duplicates、labels，后续保留已判标签，带回 roster_sha256 核变化，原样使用 next_offset（去重后名单位置，非未判项序号）；改名单或重审前页要从头核。只有已确认的重复从分母扣除；最坏界限是所有未知均不成立或均成立。开放归纳保留低频异议。严禁用排名前几条估算总体。
