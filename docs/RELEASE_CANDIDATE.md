# 发布候选合同

本仓库的候选包只从干净的公开 checkout 生成：

```bat
python scripts\build_product_lite_package.py --candidate
python scripts\verify_release_candidate.py --candidate-dir release\candidates\v<版本>-<完整提交 SHA>
```

候选目录包含 `KnowledgeRadar.zip` 与 `candidate-receipt.json`，绑定源码提交、归档 SHA-256、包清单、SBOM 和生产 run/attempt。公开 PR 对公共运行边界变更并行打临时样本，在 checkout 外以锁定运行时启动 owner、读回固定证据、验临时双端交付和退出；只留脱敏诊断，不上传 ZIP。合并不自动制包。

确需安装时，先核 `ga626/knowledge-radar-internal-builds` 仅本人可访问，再用其 `Private KR candidate` workflow 指定已合并的当前产品 main 完整 SHA 和成功 PR run。私有 runner 制包一次；无 checkout 的消费 job 按生产制品 ID 取原包，在隔离环境复验并生成安装交接回执。消费者重试仍用原生产 attempt；不靠重打包处理传输失败。只下载同时有成功交接和匹配摘要的原包；保留本地已验原包用于回退，私有 Actions 临时留存不当长期仓库。早期私有 tag 保留历史身份，不再作日用交付入口。

内部交付不自动激活。核源码、制品 ID、生产 run/attempt、ZIP 与安装交接回执后，用现有安装器的 `maintainer-main` 渠道。安装回读、原生双摘要和受影响业务分别记录。正式公开须针对同一已验 ZIP 明确批准，公开下载后再核 SHA-256。

## 维护者交接

建 PR 前，先用项目 preflight 核本批授权、必需结果和逐文件影响。CI 保持粗组选测：公共运行边界先做秒级工作流合同检查，通过后才安排临时包消费；需要消费时，所验 SHA 的锁定运行时、owner、固定证据回读、双端交付和正常退出缺一即失败。未运行必须有明确的非必需判定。只合代码的批次到合并为止。

每批用同一个本机临时目录收交付时间线。用 `python scripts/private_candidate_delivery.py` 的三个子命令：

- `record --folder <本批目录> --source <阶段精确SHA> --stage authorized --status started --at <用户授权ISO时间>`。用同一入口记录 preflight、返工、合并、激活、宿主等待起止、原生、回退和停止／结束。可带 `--pr`、`--previous-source`、`--evidence <原回执>`；`passed` 必须有原回执，仅记录摘要，不替代原判据。按时间戳区分用户等待、机器执行、返工；用量以同窗口的对话遥测为准，不能用墙钟推算 Token。
- `observe-pr --repository <产品仓> --pr <号> --run <ID> --attempt <次数> --source <PR头SHA> --folder <本批目录>`。一次有界观察，只把状态变化、失败 job／步骤写入本地时间线；终态才回传摘要。修正确定缺陷按当前 PR 授权处理；同 SHA 的偶发故障只重跑失败组及其依赖，重新核 attempt，不自动重跑或新开 PR。
- `receive --pr <号> --run <私有run ID> --attempt <消费次数> --source <合并SHA> --folder <本批目录>`。沿同一已探测代理（当前进程 `HTTPS_PROXY` 或显式 `--proxy`），按原制品 ID 取包。下载有有界超时，只续传一次，偏移续传必须收到匹配范围的 `206`。外层大小和 GitHub 摘要核验后才改名，再重读内层 ZIP 摘要及消费回执。遇到身份／摘要／Range 冲突保留现场，不覆盖、不二次构建。取包不会激活。

用完整 Python 3.12 对同一包运行 `product_install.py plan --archive … --receipt …`，先验组件、注册所有权、数据合同和回退资格，再把保存的计划传给 `apply --prepared-plan …`。预检对正在运行的旧 owner 只读查状态，不启动它；匹配的旧 owner 或仍有效的旧就绪回执才能支持自动回退判断。旧回执过期且无活 owner 时，先告知并评估人工回退，只有经明确接受才用 `--allow-manual-rollback`；未知或改变的数据合同仍挡住激活。宿主绑定单独核验，需要刷新时先说明，`--allow-host-refresh` 不会重启 Desktop。数据、宿主或计划身份变化即停止，不沿用过期预检。

旧制品、数据目录和回滚记录保留。切回旧程序不等于恢复数据或 Desktop 绑定。激活后核真实运行身份、原生双摘要及本次一条受影响的真实业务链；原生未确认前只记已激活待确认，不重跑全部离线或大考。
