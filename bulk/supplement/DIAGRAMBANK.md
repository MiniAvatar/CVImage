# DiagramBank 取图交接

## 覆盖与成本

`diagram_budget.csv` 按每十亿下载字节可覆盖的论文数排序，`diagram_summary.json` 保留更新时间、各会刊来源数、匹配排除项和分档预算下的最优组合。题录和图注通过核对的候选在 `diagram_queue.jsonl`。未核对原图之前不能把候选数量计为网站已收录数量。下载成本使用十进制 MB 和 GB，工具参数使用二进制 MiB。

论文排序前排除主流程的 `art-plan`、`art-candidates`、`pilot`、已写记录或图片，以及题名、arXiv ID 或 DOI 与上述论文相同的项。跨包具有相同论文 ID、题名、arXiv ID 或 DOI 且归属冲突的项留待核查。统计 `in_pdf_plan` 和 `outside_pdf_plan`，区分已经安排 PDF 抽取和原计划以外的论文。`prior_pdf_issue` 只表示主流程最近一次采集该篇返回 missing 或 empty。`direct_r37` 为仍可从 r37 单图补充的交集。是否真的已从 r37 获取，以主流程实际写入的记录为准。

图号仅纳入 1 至 999 的正整数。要求题名规范化后与正式出处同年、同会、唯一匹配，并核对作者姓名。核对相应的 OpenReview ID、BibTeX 会名与年份、正式论文集域名和年份或卷号、录用类型、成员名和图注前缀。排除空图注、过短文字、编号不一致及补充材料字母编号。发现 OpenReview 旧 BibTeX 题名变动时，保留 `bibtex_title`，以当前题名匹配正式论文集，若旧题名指向另一篇候选则暂停该条。没有可靠的 PDF 页码或坐标，不能填入默认第 1 页。

元数据来自 [固定版本 Parquet](https://huggingface.co/datasets/ghzlmc/DiagramBank-Anon/tree/8484f2b7102d18e0f9281565c1bcf3bd018ab209/default/train)，压缩包路径和 SHA-256 用 [原始数据目录](https://huggingface.co/datasets/ghzlmc/DiagramBank-Anon/tree/f2219ed0945c53f7fd4ebfd3ba6797e8d7d1a190/data) 与同一仓库的归档清单双重核对。上游提取的是论文中的示意图。录用类别中的 poster 指论文的展示类别，不能将其中的图当作整张会议海报。每张图沿用原论文权利信息，注明原文、OpenReview 和 DiagramBank。代码授权不转移图像版权。

## 本地重算

在本目录运行 `python -B rank.py`。需要 PyArrow 和 Pillow。只读当前主流程文件和本地缓存，更新本目录下的三个输出。收集元数据过程中如需查看部分结果，运行 `python -B rank.py --partial`，只产生 `partial_budget.csv` 和 `partial_summary.json`。

`python -B columns.py` 与 `python -B columns.py --titles` 顺序执行，仅取缺失的元数据列。会跳过旧缓存和已完成的分段，按 Content-Range、大小、SHA-256 核实，暂停与进度写在 `columns-pending.json` 和 `columns.jsonl`。不允许多个下载进程并发运行。出现 403、429、401 或 451 后停止，禁止自动重试。放置 `pause` 文件可在下一阶段前暂停。

## 回调

```python
from db_stream import run

result = run(callback, 'NeurIPS_2025_accept_oral',
             allowed=paper_ids, source=archive_path, state='cvimage')
```

`archive` 可填 CSV 里的文件路径或不带目录和扩展名的包名。`allowed` 是论文 ID 集合，省略则读取该包队列中的所有候选。`selection` 可传入已筛选的候选行。默认首次运行会为该包和 `state` 保存队列快照，恢复时沿用，以免漏掉只完成了部分图的论文。启动新批次前先重算，使用新的 `state`，或通过 `allowed` 排除主流程已处理的论文。只读取已有本地包时不发起任何网络请求，也不会清理调用方提供的文件。

明确决定下载某个包后，省略 `source`，显式传入 `download=True`。默认单连接、384 KiB/s、8 MiB 一段、每段完成后间隔 4.5 秒，至少预留 1 GiB 磁盘，压缩缓存上限 128 MiB。可用 `rate_kib`、`window_mib`、`reserve_mib`、`cache_mib` 调整。缓存需要容纳一个完整的压缩包，不需要解压目录。每段校验范围后写入并同步，重启时从已有文件长度继续，HTTP 拒绝和限流会停止。成功处理且无待补项后仅清理由工具自行下载的包，`keep=True` 时保留。若整包 SHA-256 不符，立即停止并保留现场，不调用回调。

先验证整包长度和 SHA-256，再用单次顺序 gzip 读取。只读取和原始路径完全相同的常规文件，不跟随链接，不解包到文件系统。按 PNG 边界、尺寸、像素量、CRC 和解码结果把关。原始 PNG 仍可能有正文混入、分图缺角或画面重复，需经主流程筛查。

以 `callback(row, raw_png_bytes)` 同步交付。`row` 含 `pid`、`source`、`number`、`caption`、`img_paper`、`img_pdf`、`dataset_id`、`archive`、`archive_sha256`、`member`、`sha256`、`source_size`、`tar_offset`、`archive_verified`。`image_url` 指向整个包，不可直接作为网页图片链接。`tar_offset` 属于解压后的 tar，不能直接用于压缩包 HTTP Range。网页应优先展示正式出处及 OpenReview 链接，在原图来源里保留包名、成员路径和校验值。

落盘成功返回 None 或 True。返回 False 时记为暂缓，下一次仍可处理。异常中断时保留日志、缓存和已完成回调。相同 `state` 只跳过经日志确认成功且题名、出处、图号、图注和来源没有变化的项。回调应能识别已落盘图片，避免在落盘和写日志之间意外中断时重复处理。返回值的 `done`、`rejected`、`deferred` 为数量，`missing`、`pending` 为成员路径列表。gzip 无法从任意偏移重新解压，处理中断后会从包头顺序扫描，按日志跳过已交付项。

## 证据边界

`db_stream.openhoi(callback)` 用已缓存的 155,648 字节前缀，沿用正式读取器的成员选择与 PNG 校验并对照独立样本。回调收到 [OpenHOI 图 1](https://openreview.net/forum?id=0biUwyjKkm)，829 × 411，134,375 字节，记录在 `openhoi-inspection.json`。样本明确标为 `archive_verified=False`，不会写入正式处理成功日志。尚未下载完整图包，整包摘要、跨进程断点和释放缓存未在真实整包上实测。
