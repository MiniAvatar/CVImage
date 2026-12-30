import csv
import html
from pathlib import Path
import re
import sys
from collections import Counter

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from ingest import BASE, author_names, lines, norm

RECON=BASE.parent/'cache/recon'
FIELDS=['id','title','decision','reason','source','tasks','venue','year','evidence','evidence_url','additional_url','arxiv','candidate_pdf','note','replacement_id','common_authors']
CODES={'local_abstract':'本地来源摘要','indexed_abstract':'DOI 与题名一致的索引摘要','title':'会议摘要'}
EXTRA={
    'c0a6939f56402':('2409.00343','预印本把 Real-time 写作 Online，前两位作者顺序有变化。'),
    'c69f73b4edab1':('2308.02935','预印本与期刊题名相同，作者相符。'),
    'c92756ebe0307':('2504.15609','预印本题名省略 Underwater，作者和 SonarT165 数据集相符。'),
    'cd71c98a8cfac':('2310.07414','核对的是 MarMot 同题名预印本，期刊可能包含扩展实验。')
}
MORE={
    'cd63a803c09d2':'https://conf.researchr.org/details/icse-2026/icse-2026-research-track/210/DeFT-Maintaining-Determinism-and-Extracting-Unit-Tests-for-Autonomous-Driving-Planni',
    'c0a6939f56402':'https://handiyin.github.io/EgoHDM/',
    'c92756ebe0307':'https://github.com/LiYunfengLYF/SonarT165',
    'cd71c98a8cfac':'https://www.academia.edu/129066599/Metamorphic_Runtime_Monitoring_of_Autonomous_Driving_Systems',
    'cb0c4a89904fb':'https://pubmed.ncbi.nlm.nih.gov/41911113/'
}
CLIPPING={
    'c0f0b4838e44a':'PPO 策略优化中的裁剪目标及收敛性质。',
    'c6dd0b9194878':'随机梯度下降中的梯度裁剪与高维动力学。',
    'cac57f82294e7':'裁剪梯度差以提高分布式优化的容错能力。',
    'cd8ddd7dc890d':'Clip-and-Verify 处理神经网络验证中的约束域裁剪。',
    'cdf19f3dad1af':'PPO-Clip 的驻点收敛分析。',
    'cf33c61643544':'去中心化优化中的聚合裁剪与容错。'
}

def titlekey(title):
    value=re.sub(r'<[^<>]*>','',html.unescape(title))
    return norm(re.sub(r'\\(?:mathrm|mathbf|mathcal|operatorname|text|textbf|rm)\s*(?=\{)','',value))

def save(name,rows):
    target=BASE/name
    tmp=target.with_suffix('.tsv.part')
    with tmp.open('w',encoding='utf-8',newline='')as out:
        writer=csv.DictWriter(out,FIELDS,delimiter='\t',lineterminator='\n',extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow({k:' '.join(str(row.get(k) or '').split())for k in FIELDS})
    tmp.replace(target)
    print(name,len(rows),dict(Counter(p['decision']for p in rows)))

def reconcile():
    with (ROOT/'rulings.tsv').open(encoding='utf-8-sig') as stream:
        rulings={r['id']:r for r in csv.DictReader(stream,delimiter='\t')}
    review={}
    for item in lines(ROOT/'evidence.jsonl'):
        key=item['id']
        ruling=rulings[key]
        row={**item,**ruling,'evidence':CODES[item['type']]}
        if key in MORE:
            if key=='cd63a803c09d2':
                row['evidence_url']=MORE[key]
            else:
                row['additional_url']=MORE[key]
        if key=='cb0c4a89904fb':
            row['note']='2026 同作者后作另有 DOI，采用运动与卷积网络驱动的显著性模型。此处为 2025 方法。'
        if key in EXTRA:
            row['arxiv'],row['note']=EXTRA[key]
        if row.get('arxiv'):
            row['candidate_pdf']='https://arxiv.org/pdf/'+row['arxiv']
            if key in EXTRA and not row.get('additional_url'):
                row['additional_url']='https://arxiv.org/abs/'+row['arxiv']
        if key=='cfdab34bb6758':
            row['candidate_pdf']='https://ojs.aaai.org/index.php/AAAI/article/download/30072/31887'
        review[key]=row
    retired={x['id']:x for x in lines(RECON/'retired.jsonl')}
    titlemap={titlekey(x['title']):key for key,x in retired.items()}
    doimap={x['doi'].lower():key for key,x in retired.items() if x.get('doi')}
    arxivmap={x.get('arxiv')or EXTRA.get(key,('',))[0]:key for key,x in retired.items() if x.get('arxiv') or key in EXTRA}
    replacement={}
    active=set()
    for x in lines(RECON/'candidates.jsonl'):
        active.add(x['id'])
        slug=titlekey(x['title'])
        doi=doimap.get((x.get('doi')or '').lower())
        arxiv=arxivmap.get(x.get('arxiv'))
        key=doi or arxiv or titlemap.get(slug)
        if not key:
            continue
        original=retired[key]
        shared=len(author_names(x.get('authors',''))&author_names(original.get('authors','')))
        if doi or arxiv or shared>=2 and x['venue']==original['venue'] and x['year']==original['year']:
            method='DOI 一致' if doi else '预印本编号一致' if arxiv else '去掉上下标标记后题名一致'
            replacement[key]=dict(replacement_id=x['id'],common_authors=shared,decision='replaced',reason=f'{method}，署名重合 {shared} 人，沿用新 ID。',evidence='两份本地记录对照',evidence_url=x['source'],note=x['title'],tasks=','.join(x.get('tasks',[])))
    decisions=[]
    for key,item in retired.items():
        doc={k:item.get(k)or '' for k in ('id','year','title','source','venue')}
        if key in replacement:
            doc.update(replacement[key])
        elif key in review:
            if titlekey(doc['title'])!=titlekey(review[key]['title']):
                raise ValueError('inconsistent title '+key)
            doc.update(review[key])
        elif key in CLIPPING:
            doc.update(decision='exclude',reason=CLIPPING[key],evidence='论文题名与会议记录',evidence_url=item['source'])
        else:
            raise ValueError('unreviewed paper '+key)
        decisions.append(doc)
    for key in set(review)-set(retired):
        if key in active:
            review[key]['note']='新清单保留原 ID，无需恢复。'
    if len(retired)!=145 or len(review)!=136 or set(retired)&active or set(rulings)!=set(review):
        raise ValueError('collection changed, check the reconstruction snapshot')
    save('boundary_review.tsv',list(review.values()))
    save('retired_review.tsv',decisions)
    save('restore.tsv',[x for x in decisions if x['decision']=='keep'])
    save('restore_uncertain.tsv',[x for x in decisions if x['decision']=='uncertain'])

if __name__=='__main__':
    reconcile()
