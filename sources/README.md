# CVImage 题录与正文位置

本目录维护 CVPR、ICCV 以外的论文题录。正式部署只需使用主构建生成的索引和图片。原始目录、作者摘要、抽查记录和网络缓存留在采集环境。

[题录筛查](STATUS.md) 按年和会刊汇总初筛结果。合并同文版本、核对图源后的实际收录数见[图库进度](../docs/COVERAGE.md)。运行后在本地查看 `coverage.csv`、`scope.csv`、`duplicates.csv` 与 `year2027.csv`，分别核对各年数量、范围缺口、同文版本及跨年依据。

## 记录

- `candidates.jsonl` 每行一篇候选论文。`source` 指向单篇论文页、DOI、官方议程或附有录用声明的作者预印本。`origin` 保留题录来源。若存在 `paper_id`，可在官方议程用编号和题名核对。
- `year` 是会年或卷期年。`public_year` 是跨年记录的公开年份。2027 正会记录需要年内公开的论文和明确归属，作者声明会保留原文证据。仅投稿、研讨会、竞赛、演示和未明示录用者留待核实。
- `pdf` 与 `alternates` 是待下载验证的正文位置。未定位的论文保留空串。`version_title`、`arxiv_evidence` 记录预印本的题名变化和关联依据。`open_locations` 保留 OpenAlex 提供的开放版出处。出版商入口和公开 PDF 分列。
- `confidence` 用来安排核查顺序。5 表示题名或会方方向直接指向视觉，4 表示期刊方向、具体任务、作者分类等组合证据，3 表示需要通过摘要确认。边界项单列于 `excluded.csv`，不会直接进入图片队列。
- `related` 记录归组前的同文版本和入口。相同 DOI、OpenReview、arXiv、规范化题名和人工确认的相近版本只输出一份。同作者的不同研究和明确区分的分篇文章单独保留。

## 依据

[CCF 第七版](https://www.ccf.org.cn/Academic_Evaluation/By_category/2026-03-31/870181.shtml) · [ICLR](https://proceedings.iclr.cc/) · [ICML](https://proceedings.mlr.press/) · [NeurIPS](https://proceedings.neurips.cc/) · [AAAI](https://ojs.aaai.org/index.php/AAAI/issue/archive) · [IJCAI](https://ijcai.org/proceedings/) · [ACM MM](https://2026.acmmm.org/site/technical-programme.html) · [ACL](https://aclanthology.org/) · [Crossref](https://api.crossref.org/) · [DBLP](https://dblp.org/xml/) · [arXiv](https://arxiv.org/list/cs.CV/2026-12) · [OpenAlex](https://openalex.org/)

优先使用正式论文集和会方录用目录，保留公开期刊的卷、期、DOI 与原始入口。正式会刊的会议文章按主会卷期、轨道与篇幅筛查。跨年文章另核对 [UbiComp](https://www.ubicomp.org/ubicomp-iswc-2026/imwut-papers/)、[SIGMOD](https://2026.sigmod.org/sigmod_papers.shtml)、[VLDB](https://www.vldb.org/pvldb/volumes/20/) 的出版归属。与作者预印本关联时先核对题名和署名。存在标题变化时保留同名作者数量和匹配分数，正文仍需验证出处与图框。

2027 年额外核对了 2026 年 1–12 月的 arXiv cs.CV 公开目录及 12 月的 cs.AI、cs.CL、cs.GR、cs.LG、cs.MM、cs.RO 公开目录，保留作者明示录用的记录和出处。公开时间以预印本首次提交年月标识，收录状态以保存目录时的公开声明为准。各来源的最后读取时间见 `requests.jsonl`。

[CSCW](https://cscw.acm.org/2026/blog/reviewprocess.html) 采用 PACM HCI 对应专题的卷期年，参照 [第 8 卷](https://dblp.org/db/journals/pacmhci/pacmhci8.html)、[第 9 卷](https://dblp.org/db/journals/pacmhci/pacmhci9.html)、[第 10 卷](https://dblp.org/db/journals/pacmhci/pacmhci10.html)。依据 [MobileHCI 官方议程](https://mobilehci.acm.org/2026/program/program-at-a-glance.html) 与 Crossref 题录交叉核对，第 10 卷仅取第 2、6 期，第 5 期不归入 CSCW。会议正文章节缺页码时仅接受能从主会论文集或会方演讲页确认归属的记录。各卷期的原始记录量保存在 `conference_tracks.csv`。

## 重建和增量

在 `sources/` 内执行，`SNAPSHOT` 指向已有的只读书目快照，输入相对路径和校验值保存在 `inputs.jsonl`。额外来源由 `public_inputs.jsonl` 和 `requests.jsonl` 记录。基本筛选只用 Python 标准库，公开目录解析另用 lxml，近似题名核对另用 RapidFuzz。保留 `inventory.jsonl.gz` 时可直接从筛选步骤开始。

```sh
python -B supplements.py
python -B ingest.py SNAPSHOT
python -B proceedings.py
python -B ingest.py SNAPSHOT
python -B select_cv.py
python -B nearby.py SNAPSHOT
python -B oa.py
python -B select_cv.py
python -B report.py SNAPSHOT
```

`fetch_metadata.py` 分批获取公开目录，在本地复用已成功的页面，遇到访问限制停止对应来源。`meetings` 选项读取补充会议清单。`oa.py` 不带参数时仅从缓存整理开放入口。`nearby.py` 生成相近题名清单，归组时还需核对相同作者和版本关系。

`dblp_scan.py` 单连接限速分段读取 [DBLP 2026 年 12 月快照](https://drops.dagstuhl.de/storage/artifacts/dblp/xml/2026/dblp-2026-12-01.xml.gz)，中断后可从上次保存的位置续传。缓存完整压缩包需约 1.05 GiB，每段开始前保留 15 GiB 可用空间。完整解压后记录大小和 SHA-256，保留所需题录，移除本次生成的临时压缩包。整包核验前只使用已完整读取并保存的题录。

若已有部分压缩包，`--prefix` 可离线提取其中完整的题录。`--stream` 从已保存的断点读取后续分段，只保留过滤后的结果，读取前需有 12 GiB 可用空间。中断后仍从原断点恢复。完整性核验结果见 `public/dblp-receipt.json`。

文件中的题录和预印本入口不代表论文已有图片。站内数量以主流程验题、抽图和质检后的结果为准。
