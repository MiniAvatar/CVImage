from collections import Counter
import csv
import re

from metadata import BASE, HERE, lines, digest

EXCLUDE={
    '2612.00084':'DramaFlow 题名属于视频制作，作者括注明确录用在独立会议 IAAI-27',
    '2612.19543':'Deer AI 涉及航拍检测，作者明确写明 IAAI Emerging Applications 分会',
    '2612.33955':'image-capped 指有限迹映射的像集上界，摘要研究脉冲网络表达能力，未呈现视觉任务',
    '2612.36570':'ERA5 多变量大气场的时间插值与预报误差评估，未涉及图像或遥感观测反演',
    '2612.34254':'GPDNet 在关节位置或角度与表面肌电之间互推，摘要所述任务不涉及视觉感知或图像生成'
}

WEAK={
    '2612.03099':'视频与几何建模相关，但只有 Journal-ref 写 AAAI 2027，未写录用或论文集',
    '2612.07663':'HDR 视频质量评估相关，Journal-ref 仅列会议全称与年份，备注只写类型和页数',
    '2612.14158':'仅标 AAAI 2027 main conference，缺录用措辞，任务为动作捕捉与机器人控制，影像用途也待核',
    '2612.29448':'视频流模型相关，备注仅列 AAAI’27 Main Conference，缺录用或论文集陈述',
    '2612.32703':'平面图几何重建相关，备注仅列页数、会名及主技术轨道，缺录用或论文集陈述'
}

RELEVANCE={
    '2610.09355':'BraVista 将脑电转为结构图供 VLM 解码，目标仍为脑电任务，需核实独立的视觉评测',
    '2612.41799':'FieldDrive 在 NAVSIM 评测轨迹规划，摘要未说明视觉输入或视觉感知模块',
    '2612.17065':'CurlScore 研究扩散模型分布外检测，摘要未注明评测数据模态，需核实图像基准',
    '2612.01889':'OriginTrace 用于多模态模型版权归属追踪，摘要未说明触发器模态或视觉评测',
    '2612.16686':'DirectCrowd 的输入和目标均为人群密度图，摘要未说明来自视频观测还是非视觉统计场',
    '2612.21419':'FOCUS 为多模态眼科诊断，摘要未明确列出成像模态与数据集，需核实具体影像输入'
}

VISUAL={
    '2604.09712':'以多模态大模型的空间推理为任务',
    '2608.02300':'用视觉语言模型指导星系形态识别',
    '2608.06404':'多角度无人机影像的作物三维重建基准',
    '2611.24098':'以视觉语言模型执行视频粗剪，语音用于辅助评测',
    '2611.41055':'面向聚类的图像语义与关系表征学习',
    '2612.30010':'多场景离岸流检测数据集及检测任务',
    '2612.35743':'地球观测基础模型的农业遥感跨地域评测',
    '2612.43188':'含 SLAKE、VQA-RAD 医学视觉问答与胸片报告生成',
    '2612.03261':'事件流表示用于实例分割',
    '2612.04581':'以生成图像为条件构建桌面物体空间布局',
    '2612.07106':'安全评估对象为大型视觉语言模型的感知与决策',
    '2612.07252':'跨模态生成质量评测明确包含图像',
    '2612.07450':'面向视觉语言动作策略的多模态 token 路由',
    '2612.12857':'社交媒体图片隐私感知数据集，作者提醒含医学及血液影像',
    '2612.14640':'直接评测视觉语言模型的判别式幻觉',
    '2612.17955':'Bench2Drive 同时评测 SimLingo 视觉语言动作策略与 TFv5 视觉动作策略',
    '2612.18117':'多模态智能体记忆基准明确覆盖图像与视频',
    '2612.18343':'从真实采集数据重建可交互三维场景',
    '2612.18503':'手语翻译结合细粒度视觉动作描述',
    '2612.18712':'联邦微调的对象为视觉语言模型',
    '2612.20859':'视觉智能体进行三维空间推理',
    '2612.21852':'对多模态文档的视觉内容进行检索、阅读与推理',
    '2612.22157':'评估多模态长文本生成偏离视觉证据的问题',
    '2612.22279':'主动无人机视觉语言导航基准及方法',
    '2612.22331':'长时程视觉规划世界模型',
    '2612.23745':'四足机器人融合视觉感知与本体感觉',
    '2612.24081':'面向人物的音视频联合生成评测',
    '2612.24386':'视频观测用于注意力游离检测',
    '2612.28670':'医学多模态模型测试显式比较图像与报告配对',
    '2612.30171':'多声源环境中的视听联合导航',
    '2612.31699':'三维说话人头部的表情与发音动作生成',
    '2612.31885':'视觉丰富的文档问答任务',
    '2612.32110':'以目标图像为条件的视觉导航',
    '2612.33002':'视觉语言模型的安全性与意图识别评估',
    '2612.34384':'视觉语言动作策略使用物体定位注意力',
    '2612.36646':'长程语言导航中的视觉证据定位',
    '2612.39390':'在 HM3D 和 MP3D 的空间场景中评测目标物体导航',
    '2612.41283':'长上下文视觉语言模型的多模态注意力',
    '2612.41969':'HumanML3D 与 KIT-ML 的文本驱动三维人体动作生成',
    '2612.10599':'遥感灾害场景证据与响应决策',
    '2612.21756':'多分辨率卫星数据的土地利用与覆盖制图',
    '2612.22723':'文本生成图像模型的社会经济偏差',
    '2612.24339':'显微形态学辅助评估与图像标注分歧',
    '2612.33987':'视觉语言模型描述对文本标签的依赖性评测',
    '2604.12273':'包含 ImageNet 生成实验',
    '2609.26092':'在 DETR 检测器中进行单目标匹配与多查询协作',
    '2610.17986':'ILIAS 检索基准包含大规模干扰图像',
    '2610.25533':'统一生成模型明确涉及文本、图像与音频转换',
    '2611.36444':'从脑信号解码预训练视觉模型的视觉表征',
    '2612.03213':'在 EgoExoLearn 和 EgoExo-Fitness 比较多视角视频技能',
    '2612.07968':'使用 BraTS MRI 和 SEN12MS-CR 雷达与光学数据',
    '2612.08791':'RGB 与热红外双模态目标跟踪',
    '2612.14609':'跨域行人重识别与源域样本加权',
    '2612.16255':'视频时间片段的语言定位',
    '2612.19907':'分辨率自适应卷积用于图像分类',
    '2612.19935':'以音频为条件定位并分割发声物体',
    '2612.21097':'激光雷达与雷达融合的三维目标检测',
    '2612.24030':'文本驱动视听联合生成的细粒度评测',
    '2612.24503':'在二维和三维环境中评估多模态智能体的感知动作匹配',
    '2612.26257':'最远点采样在 S3DIS 与 ScanNet 点云任务上评测',
    '2612.26562':'花样滑冰视频的细粒度动作评分',
    '2612.30310':'病理切片形态学表征学习',
    '2612.34784':'多视角雷达语义分割',
    '2612.39810':'文本引导的多人动作编辑',
    '2612.40753':'覆盖 VizWiz 与 POPE 视觉问答评测',
    '2612.44510':'研究语言模型到视觉语言模型的跨模态推理蒸馏'
}

SPECIAL={
    '2606.24068':'同号 v1 为 ObsGraph，v2 改为 HiREx 并新增 Jonghyun Choi，v2 明示 ICLR 2027 录用',
    '2609.39227':'同号 v1 为 Emergent Multi-View Geometry Through Self-Distillation，v2 改为 Poincar3，六人署名一致，v2 明示 ICLR 2027 录用',
    '2611.02780':'v2 注明撤回修订，v3 已重新提交并明示 AAAI 2027 录用，只采 v3',
    '2610.15922':'作者说明旧题为 Frequency-Step Cache，v2 同时订正第一作者为 Kairong Xu',
    '2612.32104':'官方 Atom 署名第三位为 The Quan Nguyen，原候选为 Quan Nguyen，需同步全名',
    '2612.06846':'作者用简写 Accept by AAAI 2027 表达录用',
    '2612.33250':'作者用 ICLR 2027 Accept 表达录用',
    '2608.29160':'标为 AAAI 2027 主技术轨道定稿版',
    '2611.30320':'作者标为 ICLR 2027 定稿版',
    '2612.07968':'作者明确归入 AAAI 2027 论文集，尚待出版目录印证',
    '2612.32616':'作者将扩展版与 AAAI-27 论文集同题文章对应，按一篇处理'
}

NEAR={
    '2612.07663':'同团队另有 HDR 视频压缩工作，此篇目标为质量评估，分列',
    '2609.35530':'AutoRef 研究生成流程优化，MultiBanana 为评测集，分列',
    '2605.29891':'DVSM 研究视图合成模型，TTB 侧重测试期渲染加速，分列',
    '2612.38659':'TRPQuant 研究重排与通道剪枝，近题工作侧重模态异质性，分列',
    '2612.13264':'高度感知世界模型与在线导航的测试期自适应目标有别，分列',
    '2608.02191':'DerainSplat 去雨，SRSplat 超分辨率，分列',
    '2612.12699':'同团队 SCUN 以显著性约束展开求解，CoGate 以反事实门控融合，分列',
    '2612.12683':'同团队 CoGate 以反事实门控融合，SCUN 以显著性约束展开求解，分列',
    '2612.41914':'数值边缘解码与子空间熵对比解码方法有别，分列',
    '2603.24584':'TAG 在图像中消除目标得到参照，近题 ACL 文章为语言引导且 arXiv 编号不同，分列',
    '2612.32463':'本文 PRISM 校准文本先验，TMM 的 VIBSeg 过滤无关文本，暂按不同方法分列'
}

OFFICIAL={
    'AAAI':'https://aaai.org/conference/aaai/aaai-27/',
    'AAAI-AISI':'https://aaai.org/conference/aaai/aaai-27/aisi-call/',
    'IAAI':'https://aaai.org/conference/aaai/aaai-27/iaai-27-call/',
    'ICLR':'https://iclr.cc/Conferences/2027/Dates',
    'KDD':'https://kdd2027.kdd.org/research-track-call-for-papers/',
    'KDD-DB':'https://kdd2027.kdd.org/datasets-and-benchmarks-track-call-for-papers/'
}

def write(path,rows):
    with path.open('w',encoding='utf-8',newline='')as stream:
        writer=csv.DictWriter(stream,list(rows[0]),delimiter='\t',lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)

def review(p,pair):
    k=p['arxiv']
    e=p['evidence']
    v=p['venue']
    track=v
    decision='checked'
    flags=[]
    reasons=[]
    action=[]
    if k in EXCLUDE:
        decision='exclude'
        reasons.append(EXCLUDE[k])
        action.append('exclude')
    elif k in WEAK or k in RELEVANCE:
        decision='uncertain'
        action.append('hold')
        if k in WEAK:
            reasons.append(WEAK[k])
            flags.append('venue_only')
        else:
            reasons.append(RELEVANCE[k])
    if k in RELEVANCE or k=='2612.14158':
        flags.append('vision_unconfirmed')
    if re.search(r'\bIAAI\b',e,re.I):
        track='IAAI'
        flags.append('separate_conference')
    elif re.search(r'\b(?:AISI|AI for Social Impact)\b',e,re.I):
        track='AAAI-AISI'
        flags.append('special_track')
        reasons.append('AAAI 官方 AI for Social Impact 特别轨道')
    elif re.search(r'Datasets and Benchmarks',e,re.I):
        track='KDD-DB'
        flags.append('datasets_benchmarks')
        reasons.append('KDD 官方 Datasets and Benchmarks 轨道')
    elif k in EXCLUDE:
        flags.append('nonvisual')
    if 'cs.CV'not in p['categories']:
        flags.append('outside_cs_cv')
        if k not in VISUAL and k not in EXCLUDE and k not in RELEVANCE:
            raise ValueError('Missing scope check '+k)
    if k in VISUAL:
        reasons.append(VISUAL[k])
    if pair:
        flags.append('related_work')
        reasons.append(NEAR[k])
    if k in SPECIAL:
        reasons.append(SPECIAL[k])
    if k in WEAK:
        attribution='venue_only'
    elif re.search(r'\baccepted\b',e,re.I):
        attribution='accepted'
    elif re.search(r'\baccept\b',e,re.I):
        attribution='accept'
    elif re.search(r'will appear|to appear',e,re.I):
        attribution='to_appear'
    elif re.search(r'published',e,re.I):
        attribution='published_claim'
    elif re.search(r'camera[- ]ready',e,re.I):
        attribution='camera_ready'
    elif re.search(r'proceedings',e,re.I):
        attribution='proceedings'
    else:
        raise ValueError('Unexpected statement '+e)
    if attribution not in ('accepted','venue_only'):
        flags.append(attribution)
    if not reasons:
        reasons.append('作者声明与会名及年份相符，视觉主题通过题名或摘要筛查')
    if p['author_correction']:
        flags.append('correct_name')
        action.append('verify_author')
    if p['published'][:7]!='20'+k[:2]+'-'+k[2:4]:
        flags.append('month_mismatch')
        reasons.append('首投 UTC 月份与 arXiv 编号月份不同，均在 2026 年')
    if p['archive_version']:
        flags.append('old_pdf')
        if p['archive_version']>=p['version']:
            raise ValueError(k)
        if decision=='checked':
            action.append('use_current')
        if p['title_change']in ('changed','formatting'):
            flags.append('retitled' if p['title_change']=='changed' else 'title_formatting')
            if decision=='checked':
                action.append('alias')
        if p['author_change']:
            flags.append('authors_changed')
        if 'withdraw' in p['archive_comment'].lower():
            flags.append('withdrawn_old_revision')
        if k not in ('2606.24068','2609.39227','2610.15922','2611.02780'):
            text='原链接固定为 v{}，改用 v{}'.format(p['archive_version'],p['version'])
            if p['title_change']=='changed':
                text+='，旧题只作别名'
            if p['author_change']:
                text+='，作者表有调整'
            if decision!='checked':
                text=text.replace('改用','若恢复请使用')
            reasons.append(text)
    if not ('2024'<=p['published'][:4]<='2026' and p['notification_date']<=p['updated'][:10]<=p['available_by'][:10]<='2026-12-31'):
        raise ValueError('Date '+k)
    if re.search(r'\b(?:withdraw\w*|findings|workshops?|companion|demo|short paper|rejected|submitted|under review)\b',p['comment']+' '+p['ref'],re.I):
        raise ValueError('Unexpected current track '+k)
    if '27' not in p['comment']+p['ref'] or (v.lower() not in (p['comment']+p['ref']).lower() and 'Conference on Artificial Intelligence' not in (p['comment']+p['ref'])):
        raise ValueError('Attribution '+k)
    return dict(id=p['id'],title=p['title'],decision=decision,reason='。'.join(reasons)+'。',source=p['source'],venue=v,year=p['year'],arxiv=k,version=p['version'],pdf=p['pdf'],action=','.join(action)or 'retain',flags=','.join(flags),track=track,attribution=attribution,evidence=e,published=p['published'],updated=p['updated'],available_by=p['available_by'],notification_date=p['notification_date']if track!='IAAI'else '',track_url=OFFICIAL[track],categories=','.join(p['categories']),authors=p['authors'],origin=p['origin'],queue_pdf=p['queue_pdf'],archive_version=p['archive_version'],archive_title=p['archive_title'],archive_source=p['archive_source'],archive_updated=p['archive_updated'],archive_authors=p['archive_authors'],archive_comment=p['archive_comment'],title_change=p['title_change'],author_change=int(p['author_change']),near_id=pair.get('id',''),near_source=pair.get('source',''),near_title=pair.get('title',''))

def main():
    if digest(BASE/'candidates.jsonl').lower()!='43345b7a01171a5e735df20dbad127a3e695cdc32e42f8e2128431968e7f8fe0':
        raise ValueError('Frozen file has changed')
    pairs={p['arxiv']:p for p in lines(HERE/'pairs.jsonl')}
    rows=[review(p,pairs.get(p['arxiv'],{}))for p in lines(HERE/'checks.jsonl')]
    keys={r['arxiv']for r in rows}
    if len(rows)!=568 or len(keys)!=568 or len({r['id']for r in rows})!=568:
        raise ValueError('IDs')
    if (set(SPECIAL)|set(VISUAL)|set(NEAR)|set(WEAK)|set(RELEVANCE)|set(EXCLUDE))-keys or set(NEAR)!=set(pairs):
        raise ValueError('Review index')
    write(BASE/'early_review.tsv',rows)
    write(HERE/'flags.tsv',[r for r in rows if r['decision']!='checked'])
    write(HERE/'pinned.tsv',[r for r in rows if r['archive_version']])
    write(HERE/'title_changes.tsv',[r for r in rows if r['title_change']=='changed'])
    for col in ['decision','attribution','track','action','title_change']:
        print(col,dict(Counter(r[col]for r in rows)))
    for v in OFFICIAL:
        group=[r for r in rows if r['venue']==v]
        if group:
            print(v,len(group),dict(Counter(r['decision']for r in group)),len([r for r in group if r['archive_version']]))
    for r in rows:
        if r['decision']!='checked':
            print(r['id'],r['decision'],r['arxiv'],r['title'][:26],r['flags'])

if __name__=='__main__':
    main()
