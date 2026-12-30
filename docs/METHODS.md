# 收录与核验

## 目录范围

以 [CCF 推荐目录](https://www.ccf.org.cn/Academic_Evaluation/By_category/2026-03-31/870181.shtml) 及项目会刊清单为范围。核对 2024–2026 年会议论文集、期刊卷期和正式录用记录。已公开且作者明确注明被 2027 正会录用的文章按 2027 年展示，另存公开年、月和[声明原文](../catalog/early-2027.csv)。不据投稿年份推断录用。明确撤回、非论文条目、仅有投稿信息或缺乏主会依据的材料不入库。

[CVF Open Access](https://openaccess.thecvf.com/)、[OpenReview](https://openreview.net/)、[NeurIPS](https://proceedings.neurips.cc/)、[PMLR](https://proceedings.mlr.press/)、[ICLR](https://proceedings.iclr.cc/)、[AAAI](https://ojs.aaai.org/index.php/AAAI)、[IJCAI](https://www.ijcai.org/proceedings/)、[DBLP](https://dblp.org/) 与出版方页面提供题录证据。公开版本还可来自 [arXiv](https://arxiv.org/) 和 [arXiv 公共存档](https://info.arxiv.org/help/bulk_data.html)。会刊信息以正式记录为准，图号和页码跟随实际使用的 PDF 版本。

对标题做 Unicode 归一化，结合 DOI、arXiv 标识和作者核对。相同稿件保留一条。对作者重合、标题接近但无法确定等价的记录单独复核。遇到期刊扩展版、题名变更或撤回后合并的稿件，核对正式条目、作者序列和预印本版本，保留[换源与暂缓记录](../data/editions.tsv)。论文可以属于多个任务，同一任务中的一篇论文只计一次。跨任务的计数可以重叠。

## 从原文到缩略图

1. 对公开 PDF 记录来源、版本、文件长度和 SHA-256。核对首页标题、作者与页数。存档提供 MD5 时同时比对。按版面、图注、浮动体锚点、内嵌位图和页面空白确定图框。保留连续图号和附录图的独立位置。
2. 对已有图像逐条关联会议、年份、题名和作者。[Paper Figure Library r37](https://huggingface.co/datasets/CIawevy/paper-figure-library/tree/9be8f962efc26a069cb19ae6d7563e08e82bf61b) 的图片核对 SHA-256、图号、页面、出处与图注。从 ZIP 取图时另核对成员路径与 CRC。内嵌文字缺失或 OCR 不符的图片先暂缓，逐项核对印刷图注、来源记录与文件摘要后方可恢复，保留核验方式和裁切记录。[Fig1 Atlas](https://huggingface.co/datasets/fredzzp/fig1-atlas/tree/6074a53c0c25a7ff0ffc4a3922599aca3198a45f) 提供首图与署名许可信息，缺可靠页码时仅链接原图和论文。
3. [IJCV 的开放文章](https://link.springer.com/journal/11263)另按正文核对标题、作者、DOI、卷期、CC BY 4.0 许可和原图号。逐图匹配出版方在正文列出的媒体链接，核验原图摘要。未取得完整图、存在第三方使用条件疑问或已撤销开放状态的条目暂缓。
4. 用图注识别图类和构图。对图框顶端、跨栏、正文或表格混入、异常长宽比、同篇重复样式做检查。人工回看抽样和疑似异常项，必要时从原页重裁。对上置图注、旋转页面和并排的表格分别核对图框与页码。精选图逐张查看并单独写绘图提示。网页使用缩放、裁切与 WebP 转码的预览。
5. 同篇相近图结合图注、画幅、缩略图结构和人工复核分组，代表图优先考虑完整性、清晰度和版面。分组只影响列表。展开系列或点论文标题可查看其他原图和来源。频次按筛选后的不同论文数计算。图数按所有入库图计算。
6. 海报和 PPT 依据会议活动页与公开附件匹配。海报保留整幅，PPT 按原页顺序浏览。统计将一套报告与其页数分开，未转为站内预览的链接不会增加海报或报告数。会议把同一份海报挂在两栏时只展示一次。存在其他格式的原件时另保留该链接。对[仅收会议材料的论文](../catalog/materials-only.csv)，逐项核对题名、作者序列、正式活动、附件地址和 SHA-256。它们计入相应的材料视图，取得论文图后才计入图库的论文数。

缺标题、子图或关键标记的首图，优先从已核对的原始 PDF 重取。补采方法主图时，在内存中检查整篇 PDF，根据方法描述、图框和清晰度保留一个代表。两种操作均记为 `pdf-figure`，计入指定图，保留原编号、页码、PDF 版本、SHA-256 和裁切坐标。详情见[2027 年录用证据抽查](../sources/earlycheck/README.md)和[公开题录增补](../sources/coverageaudit/README.md)。

跨页且仅有一个图注的图按原文顺序合并展示，每张只计一次。在[裁切记录](../data/panels.tsv)中按页保留原坐标，查看器分别链接图起始页与图注页。附录重新编号或逐页标注续图时保留原图号，并给同号图片标出页码。例如 [STARC-9 图 18](https://proceedings.neurips.cc/paper_files/paper/2025/file/f90cd97544e17dfd76af5c4f1b698a50-Paper-Datasets_and_Benchmarks_Track.pdf#page=43) 的曲线和附录 Q 均指向 ROC，印刷图注写作“Confusion matrices”。图库保留原文图注，图类按图中内容记录。

[会刊覆盖明细](coverage.csv)、[逐篇索引](../catalog/papers.csv.gz) 和 [来源校验记录](../catalog/evidence.jsonl.gz) 对应同一版目录。未完成的题录见[处理队列](../catalog/queue.csv.gz)。`pdf_queue` 为有可用候选地址的待处理文献，`image_queue` 为待核验的指定图，`source_access` 为已知入口获取受限或暂不支持，`no_known_pdf` 为尚无公开全文地址，`retry_or_review` 为需重试、未通过身份核对或尚未取到可靠图框的记录。

## 署名与图号校正

会议论文保留正式题名。遇到公开图缺边时，按[来源清单](../data/author-images.tsv)核对作者项目、原文件和 SHA-256。[IKDDiT](https://rossi-laboratory.github.io/IKDDiT/) 图 1、2 使用项目页提供的原图。[MultiModal Action Conditioned Video Simulation](https://antheali.github.io/projects/multimodalvideo/) 的作者项目稿题名以 Generation 结尾，图 9 的图注、页码、作者与图框均已比对，保留两种题名和项目稿 PDF。

一条公开图像误将图 3 残片、正文和完整图 6 连在一起。按[原图印刷编号](../data/printed-numbers.tsv)只截取可完整复核的图 6，保留记录 ID 以便追溯。展示编号、页码和图注均以所选图为准，拆出的残片不计入统计。

同篇中有一对像素相同的原图。[UrbanVideo-Bench 第 15、16 页](https://aclanthology.org/2025.acl-long.1558.pdf#page=15)分别印有图 7 和图 8，题注各异。按原页重新渲染同一范围得到相同图像，两条记录共用一份 WebP，默认归在同一组。保留两个原始图号和页码，论文频次只计一次。

## 权利与来源

代码按 [MIT](../LICENSE) 发布，保留 MiniAvatar 的署名。图像、图注、海报和报告的版权归作者或其他原权利人。MIT 仅适用于代码。图库链接至原文和可用的原图、会议附件与许可。再次使用图像时请遵守对应来源的许可和署名要求。

The code retains MiniAvatar’s MIT notice. Figures, captions, posters and slides remain subject to the rights and terms of their respective sources. Previews may be cropped, resized or transcoded. Each paper links to its source, with page numbers, original assets and license links where available.
