# 会议海报与报告

按会刊、年份、规范化题名和作者把论文对应到会议活动。只读取活动公开展示的完整海报和报告 PDF。每份材料保留会议页、原文件链接和 SHA-256。幻灯片按原页顺序呈现，色卡逐页提取。原图及报告的版权归各自权利人所有。

## 准备目录

在 CVImage 根目录执行。使用 Python 3.10 以上版本、curl、Pillow、NumPy 和 pypdfium2。把已获准使用的会议活动 JSON 放在 materials/lists/，文件按“会名-年份-分片序号.json”命名，分片从 0 开始。例如 CVPR-2025-0.json。已有 events.jsonl 时可直接进入下一步。

~~~sh
python materials/events.py
python materials/collect.py --papers data/pilot.jsonl --match-only
~~~

sources.json 记录活动目录的取样信息及缺页。events.jsonl 只含带公开材料的活动。unlisted.jsonl 单列本次快照里未附海报或报告的活动。活动可能包含同稿的 Oral 和 Poster，活动数不能当成论文数。只有项目已纳入的论文才参与材料匹配。

## 采集与复查

~~~sh
python materials/collect.py --papers data/pilot.jsonl --posters 40 --slides 20 --max-mib 896
python materials/inspect_media.py --sheets
python materials/inspect_media.py --deck CVPR-2024-30009-slides
python materials/collect.py --publish
python materials/inspect_media.py --verify
python materials/coverage_media.py --papers data/pilot.jsonl --prefix pilot
~~~

同一命令可续跑。每批上限按新增请求计，默认串行。遇到 401、403、429 或 451 时停止请求对应主机。临时网络错误可在稍后加 --retry 处理。成功渲染后默认只保留原链接、校验和及 WebP，--store 可保留本地输入副本。--publish 仅汇总本地 ready.jsonl，无上传操作。

复查时打开 review/ 里的联系表。一至两页 PDF、异常竖页报告和标题疑似不符的材料先列入 pending.jsonl。manual.py 保存已确认的判断。本地可在 review.json 补充封面页码或类型修正，再汇总。例如下列设置指定第 4 页作为报告封面，把另一份实际内容为海报的单页 PDF 归入海报。若同稿另有 PNG 海报，保留一个展示条目和两个来源。

~~~json
{
  "CVPR-2024-30009-slides": {"cover": 4},
  "ICCV-2025-1594-slides": {"accept": true, "kind": "poster"}
}
~~~

ready.jsonl 每行一份材料，thumb 和 pages[].path 相对于本目录，cover 从 1 开始。verified.json 汇总原始链接与 SHA-256、文件解码、尺寸、低对比度页和跨来源重复检查。coverage_pilot.csv 按论文列出已收录、待审核、未下载、只有议程链接和未匹配的材料。会方标为 Slides 的文件可能是海报，以人工核对后的 decks 和 slide_pages 统计报告数量与页数。

## 扩展

完成样本复核后，按数据目录中的 pilot.jsonl、records/、candidates.jsonl 和 art-plan.jsonl 匹配会议材料。先补齐未完成的样本和已有可发布插图的已核验论文，再按任务、会刊、年份分批选取。每一批重新读取清单。以 data/records 为输入的覆盖统计会跳过暂缓、剔除及没有可用插图的论文，至少需要一张论文图的预览和大图均存在。成品只展示与已纳入论文匹配的材料。

~~~sh
python materials/expand.py --plan-only
python materials/expand.py --verified-only --batch 32 --batches 2
python materials/inspect_media.py --sheets --compact --range 1 30
python materials/coverage_media.py --papers data/records --prefix release
~~~

release_status.json 记录检查时间、可与当时论文清单关联的材料数和未关联的原因。coverage_release.csv 保留逐篇出处和未收录的材料链接。论文清单变化后可离线重新运行最后一条命令。

--verified-only 只从已有可用插图的论文中选取。next-batch.jsonl 列出下一批请求，batches.jsonl 和 results.jsonl 记录实际处理经过。扩展过程始终串行，同一主机在前一份文件处理完成后至少间隔 11 秒。剩余磁盘空间接近 --reserve-gib 指定的下限（默认 13 GiB）时暂停 6 分钟，复查后仍不足或本目录接近约 0.9 GiB 预算时停止。扩展后运行 --publish 和 --verify 更新本地目录、核查报告和 media.sha256。excluded.jsonl 记录经核查后不纳入图库的材料。
