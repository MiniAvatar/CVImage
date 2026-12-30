# 2027 年论文录用声明复核

截至 2026-12-29 UTC，共核对 568 个稳定 ID。建议继续收录 552 篇，暂缓 11 篇，排除 5 篇。未改动候选清单。

| 会名 | 原有 | checked | uncertain | exclude |
| --- | ---: | ---: | ---: | ---: |
| AAAI | 402 | 389 | 9 | 4 |
| ICLR | 157 | 154 | 2 | 1 |
| KDD | 9 | 9 | 0 | 0 |
| 合计 | 568 | 552 | 11 | 5 |

`checked` 表示公开预印本已可见，作者在元数据中声明归属 2027 正会或其正式轨道，且通过视觉相关性筛查。未逐条取得主办方或已出版论文集的独立确认。全表 [early_review.tsv](early_review.tsv) 按 `id` 关联，保留作者原声明、出处、时间、版本、作者、近似题名及处理建议。复核明细中的 `pdf` 是版本化地址，本次只查元数据，未下载或验证 PDF 文件。

## 暂缓与排除

[16 条需处理记录](early/flags.tsv) 均有逐篇理由和链接。5 篇只有会议名或轨道名，缺少明确录用、定稿或论文集陈述。另 6 篇需查正文确定是否有独立视觉输入或评测任务。RallyTT 两项均存疑，计入前组。

[DramaFlow](https://arxiv.org/abs/2612.00084) 与 [Deer AI](https://arxiv.org/abs/2612.19543) 指向同期独立会议 [IAAI-27](https://aaai.org/conference/aaai/aaai-27/iaai-27-call/)。[有限迹分析](https://arxiv.org/abs/2612.33955)、[GPDNet](https://arxiv.org/abs/2612.34254) 和 [DAGL](https://arxiv.org/abs/2612.36570) 分别涉及函数像集、关节与肌电互推、大气场时间插值，按摘要所述任务排除。

保留 [AAAI AISI](https://aaai.org/conference/aaai/aaai-27/aisi-call/) 7 篇和 [KDD Datasets and Benchmarks](https://kdd2027.kdd.org/datasets-and-benchmarks-track-call-for-papers/) 3 篇。当前版作者声明中未见 Workshop、Findings、短文、演示或已撤稿表述。

## 需同步的版本

[113 条旧链接](early/pinned.tsv) 均指向早期版本。可将其中 `checked` 的 112 条同步到同号新版本，BraVista 暂缓。94 条同题，2 条仅格式变化，[17 条改题](early/title_changes.tsv) 中 16 条建议以原题为别名。另有 20 条版本间署名变化，和改题项存在交集。跨目录复核了 10 对近题或共同作者记录，现有证据均不足以合并。

- `c2222ebf11922` 的 [ObsGraph v1](https://arxiv.org/abs/2606.24068v1) 于 12 月 18 日修订为 [HiREx v2](https://arxiv.org/abs/2606.24068v2)，新增 Jonghyun Choi，注明 ICLR 2027 录用。
- `c601dc1e9c10d` 的 [Emergent Multi-View Geometry v1](https://arxiv.org/abs/2609.39227v1) 于 12 月 17 日修订为 [Poincar3 v2](https://arxiv.org/abs/2609.39227v2)，六人署名相同，注明 ICLR 2027 录用。
- `c7bdeb7d9c226` 的 [v2](https://arxiv.org/abs/2611.02780v2) 标明撤回修订，应只取 [v3](https://arxiv.org/abs/2611.02780v3)，新版注明 AAAI 2027 录用。
- `ce468e290e58a` 的 [官方作者表](https://arxiv.org/abs/2612.32104v1) 第三人为 The Quan Nguyen，候选记作 Quan Nguyen。请按完整署名同步。

## 证据与时点

原目录中 568 条题名和声明均与已留存的 arXiv 月表相符。566 个当前版本与 111 个历史版本另查 arXiv Atom，两组重点改题直接比对官方版本页。首投时间 `published` 为 2026-02-01 至 12-28，不能替代公开时间。月表抓取时间 `available_by` 证明最迟至 2026-12-29 已公开。3 条首投月份与编号月份不同，均在同一年。

当前版本更新时间均未早于所列会议的录用通知日，按 UTC 日期粗筛，参照 [AAAI](https://aaai.org/conference/aaai/aaai-27/)、[ICLR](https://iclr.cc/Conferences/2027/Dates) 与 [KDD 第一轮](https://kdd2027.kdd.org/research-track-call-for-papers/)。日期一致仅用于排查明显矛盾。可在本目录运行 `python -B early/decide.py` 从本次证据快照离线生成复核表。
