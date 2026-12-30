H={
1255:"VLPrompt 预印本为三人稿，期刊题名前缀变为 VLPrompt-PSG，署名增加 Qijun Chen。需要核对四人期刊稿。",
1303:"作者明确标注 NeurIPS 2022 camera-ready，9 人名单以 Weicong Liang 开头。TPAMI 2024 列 6 人，首作者为 Yuhui Yuan。不能借用会议稿。",
1382:"Any2Caption 的 11 人预印本含 Pengfei Wan、Di Zhang、Kun Gai。IJCV 2026 改题强调 Dense Caption，8 人名单未列这三位。",
1410:"自动驾驶安全基准的 9 人稿未列 Yufei Ge、Qianren Mao，TIP 2026 列 11 人。今后提取时先核定稿署名。",
1496:"Dual-Pixel Raindrop Removal 的作者明确写明 BMVC 2022 Oral。TPAMI 2024 题名和署名相同，未见公开修订至期刊版的声明。",
1501:"arXiv 版本页确认 v2 已于 2024-11-20 撤回。作者解释任务定义错误导致比较不公平。暂缓这份预印本，另核 IJCV 2025 最终稿，不能据此认定期刊也撤稿。",
1529:"图源注明 CVPR 2023，首作者 Sicheng Gao，署名 9 人。IJCV 2025 同题但首作者 Xuhui Liu，共 7 人。",
1554:"MAC 的图源标注技术报告，9 人署名中含 Shuwen Xiao 等 4 位未列入 TMM 的作者。刊稿改为 5 人并增加 MAC 前缀。",
1576:"Video Mamba Suite 固定稿明确是 2024 年技术报告，10 人署名含 Kunchang Li。IJCV 2026 仅 9 人，未列 Kunchang Li。",
1622:"预印本 CoRe² 的题名和署名与期刊有变化。TPAMI 标题明确文生图，8 人名单增加 Bo Han。先核期刊稿首页。",
1660:"预印本 ExpRDiff 聚焦短曝光引导，4 人署名。TPAMI 题名增加长曝光，另列 Lingshun Kong。这是伴随作者变化的方法范围差异。",
}
X={
1275:"固定稿明确注明 BMVC 2022，期刊题名增加低秩参数形变。相同 DOI 有公开出版版，建议换源。",
1317:"早期题名为通用点跟踪器用于动物姿态标注，期刊改为 PosePAL。作者一致，已有同 DOI 公开出版版，优先采用期刊图号。",
1425:"动物重识别稿从分析训练集规模改为组合模型，增加 Fedor Zolotarev。IJCV 2026 有同 DOI 出版版，建议换源。",
1436:"MammoDG 稿停在 2023 年，题名使用 Breaks the Limits。IJCV 2026 改为 Advances，正式 DOI 有公开出版稿。",
}
K={
1292:"虽然预印本作者字段少 Lin Zhu，作者列明 TPAMI 2024 且登记的期刊 DOI 正确。核对首页后沿用正式署名。",
1307:"标题所差的是 ViA 前缀，六位作者一致。项目页关联同一个模型，不能由此前缀判定跨稿。",
1316:"预印本 7 人，TPAMI 增列 Xinyu Zhou。没有不同录用地点或其他版本冲突信号，抽取时核作者栏。",
1383:"预印本作者以姓在前，作者给出 IJCV 和相同 DOI。保留期刊署名。",
1516:"作者明确指出 v1 和 v2 对应不同版本，固定稿已是后续 v2，并注明 TPAMI 2026 录用。",
1519:"HDI-Former 与期刊题名都指向混合动态交互的神经形态目标检测。作者一致，缺乏独立会议稿证据。",
1586:"预印本 5 人，IJCV 增列 Zhexiong Wan。无其他跨稿信号，抽取时复查正式署名。",
1673:"作者明确写明 CVPR 2023 Workshop 是之前的短版，当前版本不因该备注暂缓。",
}
C={1275,1303,1496,1529,1549}
RVS=set()
SPECIAL={1501:'withdrawal_request',1554:'technical_report',1576:'technical_report',1660:'scope_changed'}
SOURCES={}
H.update({
1707:"图源声明将修改后重投，题名为 Structure Unbiased Adversarial Model。TPAMI 增加 Intensity 和 2D 限定，新增 Ales Leonardis。说明未见被更新为刊稿。",
1712:"七人预印本 P²SDF 多列 Zhengxin Li、Zhengyu Zhang、Lina Cao，IJCV 2025 题名写全方法名，仅四人署名。",
1731:"题名从通用多模态模型改为多模态大语言模型。五人预印本缺 IJCV 2025 的 Xiaoqin Zhang、Ling Shao 和 Dacheng Tao。",
1734:"SynPO 的九人预印本含 Siming Chen、Huicheng Zheng、Jianhuang Lai。TIP 2026 仅列六人，尚需核对正式署名。",
1736:"ODAM 的两人预印本明确标注 ICLR 2023，研究目标为检测解释。期刊改题为目标指定和区分，增加 Janet H. Hsiao。",
1766:"Beyond LLaVA-HD 的预印本用 Large Multimodal Models，作者七人。TPAMI 2026 改用 Multimodal Large Language Models 并增加 Kun Wang，先核刊本。",
1836:"ExGes 的十人预印本含 Di Zhang。TVCG 2026 列十一人，删除 Di Zhang，增加 Hongyuan Zhang 和 Xuelong Li。需另核刊本。",
1894:"虽然预印本条目已附 IJCV DOI，固定稿仍注明投稿在审，署名含 Konstantinos G. Derpanis、Richard P. Wildes 共三人。期刊书目仅 Mennatullah Siam 一人，需复核首页。",
2053:"固定稿标题为 MatchNorm，明确 ECCV 2022 录用。TPAMI 2024 的方法名为 Match Normalization，缺少此版本已更新至期刊稿的说明。",
2054:"PixOOD v3 明确标注 ECCV 2024，备注只说明修正输入归一化并更新表 1、2，不能据此认为已修订为 TPAMI 2026 期刊版。",
2133:"Cross3DReg 预印本题名含 Large-scale，署名第六位为 Yifan Zuo。IJCV 2026 同位置改为 Sean Bin Yang，题名同时变化。",
2205:"作者注明由 ECCV 2022 扩展，投向 TPAMI。期刊书目为 IJCV 2025，尚缺该固定稿对应 IJCV 刊稿的声明。没有 TPAMI 录用证据。",
})
X.update({
1817:"预印本仍有 Drive&Segment 前缀，备注仅说 v2 改善图片质量。IJCV 同 DOI 有公开刊版，可直接取正式图号。",
2066:"预印本描述 Spectral Artifact，IJCV 2026 改为 Sinc Artifact 和傅里叶域。已有同 DOI 出版稿，建议替换。",
2188:"预印本是四人署名的综述投稿，IJCV 2025 改题为系统评估并增加 Paul Hahn。已有公开刊版。",
2222:"预印本题名含半监督，首作者显示 A. D. Bejarano，刊稿写 Antonio Delgado 并去掉该限定。已有正式 DOI 的公开刊版。",
})
K.update({
1510:"2023 年预印本与 2025 年卷期有时间差。题名与作者一致，未见会议版证据，另有出版稿备用。",
1547:"期刊题名与预印本有调整，作者书目明确 IJCV 2026，登记 DOI 相同。",
1805:"预印本说明是送审技术报告，题名差异仅为 Modeling 与 Modelling，作者相同。无他刊录用或会议稿信号。",
1844:"作者明确注明这是 TPAMI 的 ICCV 优秀论文特刊扩展，会议名称不能单独作为错稿依据。",
1904:"作者确认 IJCV 2025，DOI 相符，署名字段主要为中间名缩写差异。",
1957:"同题，姓名缩写差异，作者明确注明接受于 TPAMI 且为后续扩展稿。",
2027:"作者明确将固定稿描述为 HARDVS 的期刊扩展，早期 AAAI 2024 提及不构成冲突。",
2088:"统一 Deng Jingyi 的姓名顺序后，TIFS 多列 Zhengyu Zhao。无独立会议或其他版本信号，保留核查提示。",
2230:"期刊书目比预印本增加 Ziwei Liu。题名和其余九人对应，未见另一会刊声明，留待抽取时核首页。",
})
C.update({1736,2053,2054,2213})
SPECIAL.update({1707:'resubmission',1894:'journal_author_discrepancy',2205:'submitted_elsewhere'})
H.update({
2279:"AudioScenic 的预印本标题为 Audio-Driven，五人署名。IJCV 2026 改为 Audio-Guided，增加 Dong Zheng。未见这一版为六人刊稿的声明。",
2286:"Super-NeRF 的五人预印本较 TVCG 2025 少 Di Xu、Binge Zheng、Zonghong Dai 和 Changpeng Yang。没有更新至九人稿的声明。",
2358:"ShapeGPT 的 9 人预印本列 Jiayuan Fan、Taihao Li，不含 Wen Liu。TMM 2025 列 8 人，增加 Wen Liu，未列前两人。",
2364:"预印本明确是 SIGGRAPH Asia 2024 会议稿，含 Zhiyuan Yu、Qijin She 和 Yuqing Lan。TOG 2026 同题也为八人，但对应作者为 Shilong Zou、Zheng Zhou、Wenxuan Li。存在独立版本证据。",
2528:"作者明确注明 ECCV 2024，题名是 Implicit Filtering，限于有符号距离。TPAMI 2026 增加 I-Filtering 前缀并将标题推广到距离函数。",
2568:"LIPT 的八人预印本含 Yunshuai Zhou 和 Zhijun Tu，不含 Jungong Han。TIP 2025 七人名单反之，需核对刊本。",
})
X.update({
2313:"StableMamba 预印本与 IJCV 2026 的题名及方法缩写不同。作者对应，已有同 DOI 出版稿可取，另有 PMC 镜像。",
})
K.update({
2278:"作者仅说明 2023 ICCP 展示。TPAMI 的 DOI 标示 2023，作者和题名相同，可能为同届论文的期刊联系。缺少两个独立稿件的证据。",
2295:"作者明确 ICCP 2022 为 TPAMI 的计算摄影专刊。正式卷期是 2025，在线和展示较早，不调整年份。",
2326:"DyCrowd 的题名仅含 Toward 与 Towards 差异。保留候选，另有 Cardiff 接受稿元数据，但不在当前导入器允许的链接范围。",
2384:"预印本含 Tieniu Tan，TPAMI 未列。除这一处署名外未见版本冲突，抽取时核作者栏。",
2409:"多损失梯度调制工作更改了题名前半段，作者一致。KU Leuven 有同 DOI 出版稿备选，当前不直接导入该地址。",
2433:"同题且人数一致，Lv 与 Lyu、Li Shen 与 Liquan Shen 为可能的拼写或简写差异，不据此暂缓。",
2523:"备注涉及 CVPR 2025 挑战赛数据集首发，不能解释为论文录用。作者登记的 DOI 与 IJCV 一致。",
2565:"作者注明 IJCV 已接受，DOI 匹配。预印本题名前缀 ICo3D 与出版题名差异不构成跨稿。",
})
C.update({2364,2528})
H.update({
1730:"Light-VQA+ 的两个九人名单仅第三位不同。v2 为 Yunlong Dong，IJCV 2026 为 Yudong Zhang，姓氏也不同。抽取前需确认版本。",
2274:"DynSUP 两版均六人。2024 年稿第四位是 Jiajie Chen，TIP 2026 第四位为 Benjamin Busam。需核正式图源。",
2436:"五人预印本含 Haochen Zhu，未列 Shaowei Weng。TIFS 2025 的名单列 Shaowei Weng，不含 Haochen Zhu。需核正式署名。",
3211:"UniParser 预印本 4 人，TIP 2024 列 9 人。期刊新增 Yinglei Teng、Jianshu Li、Yunchao Wei、Zheng Wang 和 Shuicheng Yan。",
3226:"C-NeRF 两版均为六人。预印本含 William Wang、Yuxiang Zhang，刊本则列 Haojie Tao、Liang Wan，未列前两人。",
3265:"2022 年视频显著目标检测稿含 Wentian Ni、Weihua Gong。2025 年 TMM 同题六人名单改为 Qiuping Jiang、Dingwen Zhang。",
3339:"运动生成工作 2024 年稿五人署名，含 Zhenbo Lu。TMM 2026 六人名单未列该作者，另列 Keli Liu、Nianji Zhan。",
3395:"AI 生成图像质量评价预印本含 Fei Gao 和 Kaifan Zhang，共 6 人。TIP 2025 列 5 人，未列这两人，另列 Cheng Deng。",
3422:"ViMoE 的 9 人稿含 Zipeng Wang、Chenhui Qiang 和 Xin He，TIP 仅列 6 人，未列这三人。",
3437:"可视化解释论文的四人预印本与六人期刊名单不同。刊稿增加 Die Hu 和 Shaohua Shang，其他作者也有重排。",
3449:"Bi-Grid 预印本六人署名，第一位 Huichuan Huang，另含 Zhiqing Zhong 和 Yonghao Wan。TIP 同题论文第一位 Aimin Feng，共四人。",
3521:"2022 年稿备注投 IEEE Transactions on Cybernetics，四人署名。正式书目却在 TMM，增加 Qi Tian。不能把早期投稿当作刊稿。",
})
K.update({
2227:"arXiv 登记 DOI 末尾缺 7，但题名、作者一致，备注明确 TPAMI 2026。保留正式书目的 10.1109/TPAMI.2026.3651447。",
3043:"预印本旧备注只写投稿某会议，题名和作者相符，没有会议录用证据。保留待核提示。",
3095:"图源说明仅有 conference 字样，没有录用会名。TVCG 与可视化会议可同稿发表，不据此暂停。",
3340:"作者尾部 Ting Liu Lei Zhang 连在一个字段内，分开后与刊稿名单一致。属于元数据切分差异。",
3482:"预印本七位作者均采用姓在前的顺序，统一顺序后七人全部对应。",
3546:"预印本署名多 Xuhui Liu 和 Juan Zhang，但作者列出的期刊引用与 TMM 2025 相符。查首页署名后再判断。",
})
SPECIAL.update({2227:'doi_typo',2336:'withdrawal_request',3521:'submitted_elsewhere'})
H.update({
3505:"视觉语言指令微调预印本与 TIP 均 9 人。第六位从 Aoxue Li 变为 Zhenguo Li，需确认文件首页署名是否随刊稿更新。",
3608:"血管分割 v1 明确为送审稿，列 6 人。TIP 2025 列 8 人，另有 Shuqiang Wang 和 Hairong Zheng。",
3628:"类别增量学习预印本为 5 人，刊本 7 人，新增 Huafeng Yang、Jingqian Liu。未见早期稿随后已更新的说明。",
3712:"HERO 的七人预印本较 TMM 最终书目少 Zhe Liu 和 Rui Zhu。先核九人刊稿。",
3765:"HistRetinex 的 v1 明确说明曾被 TIP 拒绝，正在修订，五人署名。正式 TIP 2026 论文列六人，增加 Qiao Li。早期记录不能用于否认之后的正式出版。",
3774:"VidLBEval 预印本署名四人，TMM 2026 列六人，增加 Zhiyong Cheng 和 Xudong Jiang。未见刊稿说明。",
3777:"ISP 低光增强稿和 TIP 均为八人。预印本列 Yu Long、Yazhu Zhang，期刊列 Feiyang Liu、Qiuping Jiang。需核正式版本。",
3800:"语言引导异常检测的五人预印本较 TMM 2025 的七人刊稿少 Guangyu Dai 和 Mingliang Xu。建议核实正式稿。",
3833:"点云分类隐含语义工作预印本只有四人，TMM 列八人，增加 Siqi Shen、Xuesheng Bian、Yu Zang、Ping Zhong。",
3857:"Language-Assisted 3D Scene Understanding v2 明确是未出版的技术报告，四人署名。TMM 2025 的五人名单增加 Haijie Li。",
3862:"曲面重建稿中只列 Wenzhi Guo、Bing Wang 两人。正式 TIP 还列 Guangchi Fang、Mingqiang Wei 和 Jie Qin，不能直接视为相同版本。",
3891:"在线动作检测 v1 注明投稿 TPAMI，署名五人。TMM 2026 出版记录为六人，增加 Ran Song。需另核刊稿。",
3914:"HFGCN 预印本六人、刊稿八人，只有 Pengcheng Dong、Shuai Li、Jiande Sun 相同。主要署名名单不一致。",
})
K.update({
3619:"Jianmin Jinag 可能是 Jianmin Jiang 的拼写误差。TMM 另列 Lin Ma，未见其他跨稿信号，先核首页。",
3716:"同为六人，Wenhui Wu 与 Junhui Wu 的英文拼写不同，缺少进一步的跨稿证据。",
})
SPECIAL.update({3765:'rejected_draft',3857:'technical_report',3891:'submitted_elsewhere'})
H.update({
1703:"ControlFoley 预印本列 13 人，含 Yihao Meng、Zhaoyue Cui 和 Jian Luan。ACM MM 2026 书目列 10 人，未列这三人。",
1876:"Look Before Acting 的 13 人预印本列 Qiuxuan Feng、Jiale Yu 和 Shuo Gu，ACM MM 2026 书目仅 10 人，未列三者。",
2023:"虽然固定稿注明 ACM MM 2024，首作者为 Yu Xie，另列 Jielei Zhang、Huyang Sun。出版书目首作者为 Qian Qiao，增加 Shaoyao Huang、Ziqiang Cao、Zili Wang 等，需核对会议 PDF。",
2069:"Unicorn 的 11 人预印本较 ACM MM 2025 的 14 人名单少 Bu Chen、Min Li、Rui Wan。需核会议版署名。",
2447:"CDUPatch 固定稿虽注明 ACM MM 2025，但只列四人，会议书目列九人。还需确认缺少的五位作者是否已反映在正文首页。",
})
K.update({
1589:"作者注明 ACM MM 2025，预印本五位作者均为姓在前，改序后与会议名单逐一对应。",
1742:"MetaNav 与 Stop Wandering 标题变化明显，但均强调元认知导航，作者一致。无另一会刊录用信息，暂不拦截。",
2011:"预印本合并了 Chaoyang Zhao 和 Ming Tang 的姓名。拆开后仅多出一处 Zhaowen Li 的署名差异，留待首页确认。",
3654:"arXiv 的 DOI 末尾附有句点。清理标点后 DOI、TIP 2025 卷期均一致。",
})
H.update({
2819:"HPSv3++ 的八人预印本另列 Haoran Li 和 Shijia Ge，ACM MM 2026 的六人名单未列两者。确认作者栏后再抽图。",
})
K.update({
2675:"作者明确 ACM MM 2026，题名与署名集合一致。名单顺序变化，保留会议书目。",
2845:"六位作者统一姓与名的顺序后完全一致。沿用会议书目。",
})
X.update({
2336:"2608.10954v2 于 2026-08-27 撤回，作者指定合并至 2506.09557。后者 v2 于 8 月 30 日更新，明示 IJCV 录用，题名、九位作者和 DOI 与正式书目完全对应。",
1549:"ChimpBehave 的五人预印本明确列 CV4Animals 2024，IJCV 2025 同题稿增加 Jean-Marc Odobez。正式出版页开放获取，索引提供 PDF 链接。",
2213:"作者明确注明 GCPR 2023 录用。IJCV 2025 同题同作者，出版页已开放获取。换源前检查依据出版页 DOI 推得的 PDF 地址。",
2075:"HENet++ 两版都标注 IJCV，v3 改为与正式书目相同的 Perception and Planning 题名，DOI 相符。",
2102:"YOND v1 为送审稿，v2 明确更新为 TPAMI 2026 接受稿，题名、六位作者及期刊 DOI 一致。",
2367:"v2 补录 IJCV 134 卷 528 号与正式 DOI，正文 20 图另有补充 6 图。优先采用 v2 并注意正文和补充图号。",
2481:"v2 是 2024 年的项目预印本，v3 于 2026 年更新并明示 IJCV 录用，七位作者对应。",
2535:"BBoxMaskPose v2 是方法名。队列使用 arXiv v1，后续 arXiv v2 明确列出 IJCV 134 卷 506 号和正确 DOI。",
2605:"DenseStep2M 的 v2 明确给出 ACM MM 2026、正式 DOI 和 10 页正文，附录保留在 v1。优先用 v2 区分正文。",
2932:"v2 修订了摘要，注明 ACM MM 2026 并关联正式会议 DOI，作者和正式书目一致。优先取 v2。",
3287:"两版都写 13 页，与期刊页码 113–125 对应。只有 v2 明确标注 TIP 2025，优先取有卷期归属依据的版本。",
3388:"v2 明确注明 TVCG 2026，作者说明更正了图、表和参考文献。优先替换该篇图源。",
})
RVS.update({2075,2102,2367,2481,2535,2605,2932,3287,3388})
K.update({
1321:"v4 和 v5 均注明 ACM MM 2026。v4 的作者排列更接近会议书目，后续 v5 改变末三位次序，保留 v4。",
1713:"v3 与 v4 的题名、署名和摘要一致，未发现专门说明修订图表或录用版的依据。",
2092:"v2 摘要调整，作者和题名一致。两版都只给出项目页，不能仅依版本号认定 v2 是期刊终稿。",
2248:"v2 与 v3 均已注明 ACM MM 2026，v3 仅声明澄清提示点和轮廓补全说明，未发现必须替换图的理由。",
2361:"两版都注明 IJCV 2026、61 页和 6 图，摘要相同，无需切换。",
2424:"两版皆标注 TOG 与 SIGGRAPH Asia 2024，卷期 DOI 正确。保留时间更接近出版的 v1。",
2577:"两版均注明 ACM MM 2025，v2 备注增加项目页。未见证据表明 v1 错会或图需要替换。",
2728:"两版均明示 ACM MM 2026 Oral，v2 调整了代码地址。未见图源冲突。",
2798:"v1 明记 ACM MM 2026，v2 清空备注。保留有会议说明的 v1。",
2960:"两版都标记为 ACM MM 2026 最终稿。题名的 LLM 单复数在两版间没有变化，保留 v1。",
2974:"两版均注明 ACM Multimedia 2026、10 页、5 图。v2 摘要末尾增加代码地址，无换稿依据。",
3047:"RTG-SLAM 题名及七位作者符合 SIGGRAPH 2024，采用正式 DOI 10.1145/3641519.3657455。arXiv 关联的 10.1145/3658233 另指同一首作者的 X-SLAM，不要覆盖或合并。",
3498:"Atom 只给 v2。官方 v3 页面确认 2025-03-07 修订，题名及十位作者对应 TVCG 2025，保留原 v3。",
})
SPECIAL.update({1501:'withdrawn',2336:'withdrawn_with_successor',3047:'different_related_doi',3498:'version_page'})
SOURCES.update({1501:'https://arxiv.org/abs/2308.05286',1707:'https://arxiv.org/abs/2205.12857',2336:'https://arxiv.org/abs/2506.09557v2',3047:'https://arxiv.org/abs/2405.02187'})
