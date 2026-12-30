# CVImage 离线覆盖审计

2026 年 12 月 29 日 UTC 的独立快照。核对了本地目录、排除记录、正式来源页面地址、活动与主流程脚本。未联网、下载或改写主目录。所有增补均为候选，图源与论文仍需走原有校验。抽查集中于高证据题名和轨道，本次数量不代表全部漏收。

## 可合并清单

| 文件 | 篇数 | 如何使用 |
|---|---:|---|
| [recover.tsv](recover.tsv) 与 [recover-index.jsonl.gz](recover-index.jsonl.gz) | 368 | 前者含稳定 ID、建议任务、出处和原筛选原因。后者保留题录和初始任务，去除摘要。2024 年 97 篇、2025 年 116 篇、2026 年 155 篇。 |
| [early.tsv](early.tsv) 与 [early-index.jsonl.gz](early-index.jsonl.gz) | 19 | 独立补审 2027 正会年份。每条含会名、录用声明、月表和版本证据，单列处理。 |
| [related.tsv](related.tsv) | 4 | 同作者近题，待判断是否属于同一工作，不在 368 篇中。 |
| [material_links.tsv](material_links.tsv) | 74 | 为现有候选补会方活动和材料地址，海报 72 篇、报告 8 篇，其中 6 篇两者都有。 |
| [aliases.tsv](aliases.tsv) | 3 | 保留原 ID，并补短题名、标题后缀或别名。 |
| [tasks.tsv](tasks.tsv) | 134 | 在原始任务只有“视觉学习”且未有主流程任务规则的候选中，按明确题名给出更具体的任务。 |
| [coverage.tsv](coverage.tsv) | 按会刊与年份 | 原始筛查、候选、暂缓或排除、PDF 字段、抽图记录、增补和材料分列。 |

368 篇中有 265 个既有 PDF 入口，103 篇只有题录入口。73 篇另有匹配的会方材料，含 68 个海报和 23 个幻灯片链接。这些是本地存档地址，未验证当下可访问性。恢复清单以十六进制 SHA-256 前 12 位加前缀 c 计算 ID，采用 tools/shared.py 的规范化题名，与现有 DOI、arXiv 编号、题名和排除 ID 比对。恢复时继续采用主流程验题与验图。

## 系统漏收

1. **IJCAI 可补 53 篇**。本地 DBLP 的 conf/ijcai/2024 编号 840–865 和 conf/ijcai/2025 编号 1115–1139 共 51 条，均为 8 或 9 页，整段未进 inventory。按题名选出其中 24 篇，其他音乐、文本和无法判定的题名不计。例见 [DP-Font](https://www.ijcai.org/proceedings/2024/863)、[MagicTailor](https://doi.org/10.24963/ijcai.2025/1136)。另有 29 篇已在 inventory 但被视觉词表挡下，如 [ScreenAI](https://ijcai.org/proceedings/2024/339)、[HVOFusion](https://ijcai.org/proceedings/2024/757)、[DenseSAM](https://ijcai.org/proceedings/2025/889)。按会年新增 24、24、5 篇，均按 IJCAI 原口径处理。原始标题轨道信息在 DBLP 快照不全，只能确证同卷与缺号区间。建议检查 ingest.py 的 TRACKS 是否遗漏艺术类专题。当前 650 个 IJCAI 候选的 PDF 地址都符合编号补四位的路径规则，[ijcai_paths.tsv](ijcai_paths.tsv) 将 24 个推导路径隔离，未将其写入已录得的 PDF 字段。
2. **CVF 可补 31 篇**。seed.py 以 DBLP 为主表，unify.py 仅给被命中的主表项补充 CVF 元数据。33 条 CVF pending 中，DAViD 和 VGGT-Ω 已有同稿，其余 31 条都有 CVF 论文页、PDF 地址及本地摘要，16 条还在活动或视频表同名出现。来自 CVPR 2024 的 1 篇、ICCV 2025 的 2 篇及 CVPR 2026 的 28 篇，存档来源见 bulk/cvf_sources.json。对没有额外会方活动的 15 条，需按标准流程核实 PDF。
3. **筛选词与优先级**。原筛选表在多个会刊漏过明确的人体动作、视听融合、医学成像、VLA 和空间感知任务。恢复建议中人体与姿态 97 篇，多模态视觉 60 篇，医学影像 41 篇。对数值或音频输入但输出三维姿态、网格、动画者保留，含脑电的论文须有明确影像或视觉任务。部分原始排除原因仅为 neighboring domain 或 weak or no evidence。建议在泛化领域词之前核对完整视觉短语与官方方向。两项精确例外是 [Correction Space Steering](https://neurips.cc/virtual/2026/poster/150994) 和 [RetractBench](https://arxiv.org/abs/2612.12398v1)，前者方法名以 Correction 开头，后者讨论模型撤回答案，均误中 REJECT。
4. **避免误并**。[FVBench](https://openaccess.thecvf.com/content/CVPR2026/html/Wang_FVBench_Benchmarking_Deepfake_Video_Detection_Capability_of_Large_Multimodal_Models_CVPR_2026_paper.html) 为视频基准，已有 [DFBench](https://doi.org/10.1145/3746027.3758204) 为图像基准。c01c0606bb145 与 c4d86f1bc0992 的题名相似度 0.946，四位同名作者，首作者相同。主流程按跨会稿相似度 0.93 归并时须对这一对保留两个 ID，避免覆盖已入库稿件。其余四对近题已隔离。
5. **已有候选的可见性**。对行人检索、两视图匹配、光场、动作质量、虚拟试穿、医学影像等题名补充具体标签。YOLOE 题名末尾 Anythi 应为 Anything，DAViD 长标题中含解释命名的脚注，VGGT-ohm 与 VGGT-Ω 共用一页。对材料按会年、署名交集和题名复核。仅在 materials/coverage_all_sources.csv 中标为 not_matched 的 73 篇及 1 篇口头报告页无材料但海报页有材料的条目进入补链表，已剔除现有 pending 和 ready。按会刊分为 ICCV 32、CVPR 19、ICML 15、NeurIPS 8。材料采集应沿用实际活动页标题作为别名，并按 ID 查找，避免反复以原题名精确匹配。

## 2027 正会年份

新查到 ICLR 10 篇、AAAI 8 篇、KDD 1 篇。例见 [SonoArena](https://arxiv.org/abs/2612.30897v1)、[RetractBench](https://arxiv.org/abs/2612.12398v1) 和 [More Genes, Faster Inference](https://arxiv.org/abs/2611.17899v2)。逐条核对本地 arXiv 月表的同号条目、作者声明、HTML 版本标记及 requests.jsonl 的成功时间。19 条最迟在 2026-12-29 已公开，保留 2027 会年。posted_by 是已公开时间上界，首投与最后修订的精确时间未另取。只写会议名称、投稿、未定轨道或仅疑似录用者均未计入。作者声明没有替代会方最终名单的效力。

主流程 tools/early.py 把原有 568 条 early_review.tsv 当作完整清单，新增 19 条须先补全审查信息才能运行 sync。请按稳定 ID 补充版本映射，并保留缺失的时间字段为空。原 568 条的排除及暂缓意见全部沿用。本次未得到新增 IJCAI 2027 正会声明。

## 现有覆盖口径

本轮候选快照为 38,623 个 ID。papers.tsv 与 relevance.tsv 中有 98 个候选被暂缓或排除。其余候选有 7,312 个 data/records 文件，28,152 个非空 PDF 字段。数据随主流程变化，以上不代表已上线数量。下载回执或抽图记录存在不能替代图片质检。

- coverage.tsv 的 screened 取自 sources/coverage.csv 及 data/cvf.jsonl，candidate 包含全部现有 ID，skip 单列。pdf、record、generic 均已剔除 skip。record 只按文件名计数。proposed、early、materials、task_fixes 不计入 candidate。
- TMM、TIP、ACM MM 的候选数为 2,174、1,496、2,648，剔除暂缓后有非空 PDF 字段的分别为 498、411、1,344，抽图记录为 5、9、83。不能把抽图少全部归因于题录漏收。
- transfer 会把 CVF 和 OpenReview 入口留在 links，部分未列为优先 PDF。剔除暂缓后仍有 3,423 个 CVF 和 650 个 NeurIPS 2026 候选属于该情形。它们已有正文线索，不能简单按空 PDF 字段判定缺失。继续遵守主流程现有访问限制。

## 离线复现

脚本仅在本目录写入。用 python -B 依次运行 audit.py、material.py、deliver.py、alerts.py、counts.py、aliases.py。chosen.py 保存本次按冻结 inventory.jsonl.gz 行号选择的题名与任务。index 在 inventory 类为从 0 起的原始行号，ijcai 类为论文号，cvf 类为从 0 起的 cvf.tsv 行号。目录快照变化后应按稳定 ID 比对，避免复用失效行号。queue.gz、material.tsv 和 cvf.tsv 是复核中间项，不能直接导入。
