import argparse
import collections
import csv
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from ingest import BASE, CCF, digest, lines, read, norm
from select_cv import csvfile

ORDER=['NeurIPS','ICML','ICLR','AAAI','IJCAI','ACM MM','TPAMI','IJCV','TMM','TIP','TVCG','SIGGRAPH','VR','ACL','JMLR','KDD','WWW','SIGIR','TIFS','TOG']
ALIASES={'ACM SIGOPS ATC（原 USENIX ATC）':'ATC','SIGKDD':'KDD','Proc. IEEE':'PIEEE','TON':'ToN','':'JoC'}

def build(root):
    records=list(lines(BASE/'candidates.jsonl'))
    with (BASE/'coverage.csv').open(encoding='utf-8-sig') as stream:
        parts=list(csv.DictReader(stream))
    summary=collections.defaultdict(collections.Counter)
    total=collections.Counter()
    year=collections.defaultdict(collections.Counter)
    yearvenue={}
    for row in parts:
        c=collections.Counter({k:int(v) for k,v in row.items() if k not in ('venue','year')})
        year[int(row['year'])].update(c)
        yearvenue[row['venue'],int(row['year'])]=c
        summary[row['venue']].update(c)
        total.update(c)
    checks=[]
    selected=collections.Counter((p['venue'],int(p['year']))for p in records)
    for (v,y),c in yearvenue.items():
        if c['processed']!=sum(c[k] for k in ['out','review','duplicates','selected']) or c['selected']!=c['pending_pdf']+c['with_pdf'] or c['selected']!=selected[v,y]:
            checks.append('count mismatch '+v+str(y))
    for field in ('title','doi','arxiv','forum'):
        count=collections.Counter(norm(p[field]) if field=='title' else p[field] for p in records if p.get(field))
        if any(n>1 for n in count.values()):
            checks.append('duplicate '+field)
    destinations=collections.Counter()
    for p in records:
        if not p.get('source') or not p.get('authors') or not p.get('title') or p['year'] not in (2024,2025,2026,2027):
            checks.append('missing required fields '+p['title'])
        if p['year']==2027 and (p.get('public_year') not in (2024,2025,2026) or not(p.get('announcement') or p.get('program') or p.get('volume')=='20')):
            checks.append('year lacks evidence '+p['title'])
        for link in [p.get('source'),p.get('pdf')]+p.get('alternates',[]):
            if link and (not link.startswith('https://') or not urlsplit(link).netloc or re.search(r'\s',link)):
                checks.append('bad link '+str(link))
        if p['pdf']:
            destinations[urlsplit(p['pdf']).netloc]+=1
    print('Reference checks',len(checks),checks[:5])
    if checks:
        (BASE/'problems.json').write_text(json.dumps(checks,ensure_ascii=False,indent=1),encoding='utf8')
        raise ValueError('checks require resolution')
    sources=read(root/'ccf/rank.json')['domains']
    scope=[]
    for section in sources:
        for kind in ('journals','conferences'):
            for i in section[kind]['A']:
                v=ALIASES.get(i['abbr'],i['abbr'])
                scope.append((kind,section['name'],v,i['full_name']))
    scope.append(('conferences','人工智能','IJCAI','International Joint Conference on Artificial Intelligence'))
    out=[]
    for kind,section,v,name in scope:
        values=summary.get(v,collections.Counter())
        msg='separate CVF pipeline' if v in {'CVPR','ICCV'} else 'metadata' if any(yearvenue.get((v,y)) for y in [2024,2025,2026]) else 'missing directory'
        out.append([kind,section,v,name,msg,*[yearvenue.get((v,y),{}).get('processed',0)for y in range(2024,2028)],values['selected'],values['with_pdf'],values['pending_pdf']])
    csvfile(BASE/'scope.csv',['kind','field','venue','publication','state','screened_2024','screened_2025','screened_2026','screened_2027','selected','with_pdf','pending_pdf'],out)
    missing=[i[2] for i in out if i[4]=='missing directory']
    no_meeting={'FM':[2025]}
    incomplete=[i[2] for i in out if i[4]=='metadata' and any(i[5+y-2024]==0 for y in range(2024,2027)if y not in no_meeting.get(i[2],[]))]
    path=BASE/'candidates.jsonl'
    dateinfo={'sha256':digest(path),'total':dict(total),'by_year':dict(year),'by_venue':dict(summary),'pdf_hosts':dict(destinations),'records_with_alternates':sum(bool(i['alternates'])for i in records),'missing_directories':missing,'some_years_missing':incomplete,'screened_scope_count':sum(i[4]=='metadata' for i in out),'scope_count':len(out)-2,'has_dblp_receipt':(BASE/'public/dblp-receipt.json').exists()}
    review=[]
    reviewed=BASE/'title_sample.jsonl'
    if reviewed.exists():
        selected_titles={norm(i['title']) for i in records}
        for i in lines(reviewed):
            review.append([i['venue'],i['year'],i['title'],i['source'],i['confidence'],i['evidence'],'candidate' if norm(i['title'])in selected_titles else 'deferred'])
        csvfile(BASE/'review.csv',['venue','year','title','source','initial_confidence','initial_evidence','outcome'],review)
    dateinfo.update(title_review={'inspected':len(review),'deferred':sum(i[-1]=='deferred' for i in review)})
    dates=collections.Counter(i['venue']for i in records if i["year"]==2027 and i.get("accepted_by")=="author declaration")
    dateinfo.update(public_2027_author_declarations=dict(dates))
    dateinfo.update(no_meeting=no_meeting)
    (BASE/'summary.json').write_text(json.dumps(dateinfo,ensure_ascii=False,indent=1),encoding='utf8')
    notes=['# CVImage 非 CVF 题录核对','',f'已筛查 {total["processed"]:,} 条目录记录，保留 {total["selected"]:,} 篇候选。其中 {total["with_pdf"]:,} 篇有 PDF 候选链接，{total["pending_pdf"]:,} 篇尚缺公开正文。站内实际论文和图数以下载、验题、抽图及质检通过的记录为准。','','| 年份 | 目录记录 | 候选论文 | 有 PDF 链接 | 缺 PDF |','|---|---:|---:|---:|---:|']
    for y,c in sorted(year.items()):
        notes.append('| %s | %s | %s | %s | %s |'%(y,*[format(c[f],',') for f in ('processed','selected','with_pdf','pending_pdf')]))
    notes.extend(['','| 会刊 | 2024 | 2025 | 2026 | 2027 | 候选论文 | 有 PDF 链接 |','|---|---:|---:|---:|---:|---:|---:|'])
    for v in ORDER:
        if v in summary:
            numbers=[selected[v,y]for y in range(2024,2028)]+[summary[v]['selected'],summary[v]['with_pdf']]
            notes.append('| '+v+' | '+' | '.join(format(x,',')for x in numbers)+' |')
    notes.extend(['','## 范围与缺口','',f'除 CVPR 和 ICCV 独立流水线外，目标 {len(out)-2} 个会刊中有 {dateinfo["screened_scope_count"]} 个有至少一年可筛查的题录。收录范围依据 [CCF 第七版]({CCF}) 和项目指定清单。此处仅记录已处理的卷期和清单，不能推算全部计算机视觉论文的召回率。',''])
    if missing:
        notes.append('尚缺可筛查目录的来源有 '+'、'.join(missing)+'。')
    if incomplete:
        notes.append('仅取得部分年份目录的来源有 '+'、'.join(incomplete)+'。')
    notes.extend(['','[FM 历届会议](https://fmeurope.org/symposia/)显示 2024 与 2026 为连续两届。2025 年未举办，不计作缺失。'])
    if dates:
        notes.extend(['','2027 年候选中，已公开论文按作者录用声明确认归属的有 '+'、'.join(f'{v} {n} 篇'for v,n in dates.most_common())+'。尚未取得这些会议的完整终稿清单。'])
    if review:
        notes.extend(['',f'按会刊和判定依据分层抽看了首轮 {len(review)} 个题名，其中 {dateinfo["title_review"]["deferred"]} 条留待复核。抽样结果保存在本地 `review.csv`，仅用于调整筛选条件。'])
    notes.extend(['','每年公开目录的覆盖程度不同。会议以官方议程、公开论文集或对应卷期为准，另剔除明确的撤回、勘误及非论文条目。工作坊、演示和缺乏主会依据的短文未纳入。'])
    notes.extend(['',
        f'共 {total["review"]:,} 条边界记录暂缓进入图库，{total["duplicates"]:,} 条相近版本已归组。论文题名、正式轨、摘要和作者公开声明分别保留，2027 年记录另存公开年份。','',
        '[题录来源与重建方法](README.md)','',
        '完整性核对已检查各分组计数平衡、重复题名和标识、必填字段、链接格式及跨年记录依据。链接可下载性和图像质量由后续处理记录。',''])
    (BASE/'STATUS.md').write_text('\n'.join(notes),encoding='utf8')
    print(json.dumps({k:dateinfo[k]for k in ('total','pdf_hosts','scope_count','screened_scope_count','some_years_missing')}))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('snapshot',type=Path)
    build(parser.parse_args().snapshot)
