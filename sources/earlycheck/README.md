# 2027 正会归属离线复核

2026-12-29 UTC，审计 [early-2027.csv](../../catalog/early-2027.csv) 的 263 个稳定 ID，覆盖 AAAI 130、ICLR 124、KDD 9。快照 SHA-256 为 `7ba2d11645e77d2da905de48a888bfa64f82b4d00b7477af1cb0da2faeb3ba8c`。审计时的 7,487 篇中，2027 年 ID 与该表完全相同。各年最新图数和待处理量见[收录进度](../../docs/COVERAGE.md)。

## 可确认问题

**0 条需撤下、改年份或改题。** 本地当前版本未发现撤回、另投、Workshop、Findings、IAAI 等归属冲突。题名、声明、年份及版本化 PDF 均与现有证据相符。不能由此推断所有论文都已有主办方独立确认，或采集后未发生变化。

## 保留待查

| ID | 证据及判断 | 后续复核 |
| --- | --- | --- |
| `c6bb7e45be7b8` | [Fidelity Where You Look，2612.30178v1](https://arxiv.org/abs/2612.30178v1) 于 12 月 18 日提交。作者明确称 ICLR 2027 正会录用，同时说明定稿稍后上传。现用 v1 标题、五名作者均与验证记录吻合。 | 继续保留作者预印本。出现定稿后再对比图号与链接，勿将当前 v1 标为定稿。 |
| `ca69d60f6b385` | [Accuracy Is Not Evidence，2611.30320v2](https://arxiv.org/abs/2611.30320v2) 于 12 月 19 日更新。作者以 “ICLR 2027 camera-ready version” 表明归属，未写明 accepted 或 conference paper。 | 暂按作者定稿声明保留。若要独立确认正会身份，可用题名与作者核对后续正式名录。 |

另有 8 条作者使用 Published 表述（ICLR 7、AAAI 1），现有证据仅支持记录作者归属声明，不足以推出论文集已于 2026 年正式出版。可在 [早期审核表](../early_review.tsv) 中按本快照 ID 与 `attribution=published_claim` 联查。

## 时间与轨道

- 62 篇首投早于对应通知日（ICLR 34、AAAI 25、KDD 3），均已取修订版。当前版本更新时间均晚于本地留存的 [ICLR](https://iclr.cc/Conferences/2027/Dates)、[AAAI](https://aaai.org/conference/aaai/aaai-27/) 或 [KDD 第一轮](https://kdd2027.kdd.org/research-track-call-for-papers/) 通知日。公开年月与 arXiv 编号、首投年月一致。首投月份不能当作录用声明首次披露月份。`available_by` 是月表获取时刻，全部在 12 月 29 日 UTC 16:56 至 17:34，证明当时声明已公开。
- 3 篇 [AAAI AI for Social Impact](https://aaai.org/conference/aaai/aaai-27/aisi-call/) 和 3 篇 [KDD Datasets and Benchmarks](https://kdd2027.kdd.org/datasets-and-benchmarks-track-call-for-papers/) 属大会正式轨道。可保留大会名，勿额外标为主技术或研究轨道。
- 核对 46 份月表文件清单、本地哈希和获取时间。263 篇逐条核对同页同条目的 arXiv 编号、题名、声明，256 条直接含 HTML 版本号。另有 261 条当前版本对应本地 Atom 存档。其余两条改题记录的当前版本由月表 HTML 链接和本地题名、作者、图注交叉支持，精确首投与更新时间沿用[审核表](../early_review.tsv)。9 条旧题均与留存的历史题名一致。本次仅核对已有证据，原始网页和请求日志仅保留在本地采集目录。
