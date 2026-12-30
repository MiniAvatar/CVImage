import argparse,csv,io,gzip,datetime,collections,urllib.parse
from shared import *
from catalogue import table,PUBLIC
from status import safe
from unify import ORDER
from fetch import allow

DOCS=ROOT/'docs'
DOCS.mkdir(exist_ok=True)

def write_csv(output,columns,values):
    stream=io.StringIO(newline='')
    out=csv.writer(stream,lineterminator='\n')
    out.writerow(columns.split())
    for row in values:
        out.writerow(["'"+s if isinstance(s,str) and s.startswith(('=','+','-','@','\t','\r')) else s for s in row])
    data=stream.getvalue().encode('utf-8-sig')
    if output.suffix=='.gz':data=gzip.compress(data,compresslevel=7,mtime=0)
    atomic(output,data)

def venue_rank(x):
    return ORDER.index(x) if x in ORDER else len(ORDER)

def assess(library,candidates):
    published={p['id']:p for p in library['papers']}
    figs={f['id']:f for p in published.values() for f in p['figures']}
    if len(published)!=len(library['papers']) or len(figs)!=sum(len(p['figures']) for p in published.values()):raise ValueError('duplicate keys')
    for key in ('title','doi','digest','arxiv'):
        by=collections.defaultdict(list)
        for p in published.values():
            if p.get(key):by[norm(p['title']) if key=='title' else p[key].casefold()].append(p['id'])
        repeated={k:v for k,v in by.items() if len(v)>1}
        if repeated:raise ValueError((key,list(repeated.items())[:3]))
    for p in published.values():
        if p['id'] not in candidates:raise ValueError('paper outside candidate list '+p['id'])
        if not all(p.get(k) for k in ('authors','source','title','venue','year','tasks','pdf','figures')):raise ValueError(p['id'])
        if p['year']==2027 and not (p.get('public_year') in (2024,2025,2026) and p.get('announcement') and p.get('accepted_by')):raise ValueError('early date '+p['id'])
        if p['year'] not in range(2024,2028):raise ValueError(p['year'])
        for f in p['figures']:
            if not all(f.get(k) for k in ('cap','w','h','full','thumb','kind','category')):raise ValueError(f['id'])
            if not f['id'].startswith(p['id']+'-'):raise ValueError(f['id'])
            if f.get('parent') and (f['parent'] not in figs or not f['parent'].startswith(p['id']+'-') or figs[f['parent']].get('parent')):raise ValueError(f['id'])
            if p.get('subset')=='pdf-figure':
                if f.get('credit')!=pdf_credit(p['pdf']):raise ValueError('PDF credit '+f['id'])
                if not all(f.get(k)for k in ('source_hash','source_id','page','box','credit'))or f['source_hash']!=p.get('digest')or f['source_id']!=p['pdf']+'#page='+str(f['page']):raise ValueError('missing PDF evidence '+f['id'])
            elif p.get('subset') and not all(f.get(k) for k in ('source_id','source_hash','credit','origin')):raise ValueError('missing evidence '+f['id'])
            if not p.get('subset') and not (p.get('digest') and f.get('page') and (f.get('box') or f.get('regions'))):raise ValueError('missing PDF location '+f['id'])
            if f.get('regions'):
                pages=[region[0]for region in f['regions']]
                if len(set(pages))<2 or pages!=sorted(pages)or f.get('box')or f['page']!=pages[0]or f.get('caption_page')!=pages[-1]:raise ValueError('invalid page set '+f['id'])
        for a in p['assets']:
            if not a.get('source') or not a.get('url') or not 1<=a['cover']<=len(a['frames']):raise ValueError(a['id'])
    if len(set(library['picks']))!=len(library['picks']) or not all(figs[i].get('direction') and not figs[i].get('parent') for i in library['picks']):raise ValueError('curation')
    return published,figs

def build(a):
    lib=json.loads(gzip.decompress((PUBLIC/'library.json.gz').read_bytes()))
    if a.final and not 40<=len(lib['picks'])<=50:raise ValueError('homepage size')
    cands={r['id']:r for r in rows(DATA/'candidates.jsonl')}
    raw_count=len(cands)
    excluded={i for i,rule,*_ in table('papers.tsv') if rule in ('omit','hold')}
    for pid in excluded:cands.pop(pid,None)
    published,figs=assess(lib,cands)
    supplements={d['id']:d for d in lib.get('supplements',[])}
    if set(supplements)&set(published) or not set(supplements)<=set(cands) or len(supplements)!=len(lib.get('supplements',[])):raise ValueError('media-only admission')
    separate=[]
    active={r['id'] for r in rows(DATA/'pilot.jsonl')}
    selected=[p for p in published.values() if p['id'] in active]
    snapshot=read(CACHE/'versions-pilot.manifest.json') if (CACHE/'versions-pilot.manifest.json').exists() else {}
    preview=a.site.replace('/','-')
    manifest=read(CACHE/(preview+'.manifest.json'))
    n=manifest['counts']
    if n['papers']!=len(published) or n['figures']!=len(figs):raise ValueError('Please build '+a.site+' for this catalogue first')
    if manifest.get('catalog_sha256') and manifest['catalog_sha256']!=hashlib.sha256((PUBLIC/'library.json.gz').read_bytes()).hexdigest():raise ValueError('build versus library')
    now=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    by=collections.defaultdict(collections.Counter)
    tasks=collections.defaultdict(collections.Counter)
    groups=collections.Counter()
    reviews=collections.Counter()
    coverage=[]
    digest_evidence=[]
    year27=[]
    pending=[]
    accepted=[]
    held={pid for pid,*rest in table('editions.tsv')}
    held.update(fid.split('-')[0] for fid,*_ in table('unusable.tsv'))
    for j in sorted(LOG.glob('*-paper.jsonl'),key=lambda p:p.stat().st_mtime):
        for event in safe(j):
            if event['event'] in ('empty','verify','missing','error','unavailable'):held.add(event['id'])
    for q in (LOG/'verify').glob('*.json'):held.add(q.stem)
    trimmed={p.stem for p in (DATA/'trimmed').glob('*.json')}
    printed_numbers={fid for fid,*_ in table('printed-numbers.tsv')}
    reviewed={i for i,rule,*v in table('corrections.tsv') if rule=='box'}
    topic_review={i for i,*v in table('relevance.tsv')}|{i for i,*v in table('papers.tsv')}
    events={}
    for r in safe(ROOT/'materials/ready.jsonl'):
        events[r['venue'],r['year'],norm(r['title']),r['kind']]=r.get('digest','')
    screened=set()
    for row in table('reviewed.tsv'):
        if len(row)==1:screened.add(row[0])
    for pid,d in sorted(cands.items(),key=lambda e:(venue_rank(e[1]['venue']),e[1]['venue'],e[1]['year'],e[0])):
        k=(d['venue'],d['year'])
        counter=by[k]
        counter['candidates']+=1
        locations=[d.get('pdf'),d.get('official')]+list(d.get('links',[]))+list(d.get('alternates',[]))
        links=[u for u in locations if u and u.startswith('https://')]
        if links:counter['located']+=1
        if pid not in published:
            if pid in supplements:
                paper=supplements[pid]
                if paper.get('figures') or not paper.get('assets') or (paper['venue'],paper['year'],paper['title'])!=(d['venue'],d['year'],d['title']):raise ValueError('media-only title '+pid)
                for asset in paper['assets']:
                    typ=asset['type']
                    sha=events[paper['venue'],paper['year'],norm(paper['title']),typ]
                    if not re.fullmatch('[a-f0-9]{64}',sha) or typ not in ('poster','slides') or len(asset['frames'])<1:raise ValueError('meeting proof '+pid)
                    record=collections.Counter({typ:1,typ+'_links':1})
                    if typ=='slides':record['pages']=len(asset['frames'])
                    counter.update(record)
                    for task in paper['tasks']:tasks[task].update(record)
                    separate.append([pid,d['venue'],d['year'],d['title'],d['authors'],typ,asset['source'],asset['url'],sha])
            if pid in held or (DATA/'records'/(pid+'.json')).is_file():why='retry_or_review'
            elif d.get('art'):why='image_queue'
            elif not links:why='no_known_pdf'
            elif not any(allow(u) and urllib.parse.urlsplit(u).netloc!='openreview.net' for u in links):why='source_access'
            else:why='pdf_queue'
            counter['remaining']+=1
            groups[why]+=1
            pending.append((pid,d['venue'],d['year'],why,d['title'],d['source']))
            continue
        p=published[pid]
        if d['venue']!=p['venue'] or d['year']!=p['year']:raise ValueError('venue mismatch '+pid)
        row=collections.Counter()
        row['published']=1
        row['pdf_papers' if not p.get('subset') else 'selected_papers']=1
        row['figures']=len(p['figures'])
        row['methods']=sum(f['category']=='方法主图' for f in p['figures'])
        row['collapsed']=sum(bool(f.get('parent')) for f in p['figures'])
        row['poster']=sum(a['type']=='poster' for a in p['assets'])
        row['slides']=sum(a['type']=='slides' for a in p['assets'])
        row['pages']=sum(len(a['frames']) for a in p['assets'] if a['type']=='slides')
        row['poster_links']=int(bool(p.get('official_poster') or row['poster']))
        row['slides_links']=int(bool(p.get('official_slides') or row['slides']))
        counter.update(row)
        for task in p['tasks']:tasks[task].update(row)
        accepted.append([pid,p['venue'],p['year'],p['title'],p['authors'],' | '.join(p['tasks']),p.get('subset','pdf'),row['figures'],row['methods'],row['poster'],row['slides'],p['source'],p['pdf'],p.get('arxiv',''),p.get('digest','')])
        if p['year']==2027:
            if p.get('reviewed_version') and p['pdf']!='https://arxiv.org/pdf/'+p['reviewed_version']:raise ValueError('previous version '+pid)
            year27.append([pid,p['venue'],p['year'],p['public_year'],p.get('public_month',''),p.get('public_by',''),p['title'],p['announcement'],p['source'],p['pdf'],p.get('previous_title','')])
        r=read(DATA/'records'/(pid+'.json'))
        proof=r['validation']
        if not proof.get('verified'):raise ValueError('unverified '+pid)
        manual=reviewed|{f['id'] for f in r['figures'] if f.get('method')=='review'}
        reviews['manual_box']+=sum(f['id'] in trimmed or f['id'] in manual for f in p['figures'])
        reviews['topic_review']+=pid in topic_review
        reviews['screened']+=sum(f['id'] in screened for f in p['figures'])
        reviews['pages_known']+=sum(bool(f.get('page')) for f in p['figures'])
        evidence=dict(paper=pid,method=p.get('subset','pdf'),verification=proof,figures=len(p['figures']),source=p['source'],pdf=p['pdf'])
        if p.get('edition_source'):evidence['edition_source']=p['edition_source']
        notes={f['id']:f['caption_source'] for f in p['figures'] if f.get('caption_source')}
        if notes:
            evidence['caption_sources']=notes
            reviews['caption_sources']+=len(notes)
        regions={f['id']:f['regions']for f in p['figures'] if f.get('regions')}
        if regions:
            evidence['page_regions']=regions
            reviews['multipage']+=len(regions)
        corners={f['id']:f['outside']for f in p['figures']if f.get('outside')}
        if corners:evidence['excluded_page_corners']=corners
        recovered=DATA/'continuations'/(pid+'.json')
        if recovered.is_file():
            updated=read(recovered)
            if updated['digest']==p.get('digest'):
                found=[g['id'] for g in p['figures'] if updated['figures'].get(g['id'],{}).get('cap')==g['cap']]
                if found:
                    evidence['completed_captions']=found
                    reviews['completed_captions']+=len(found)
        if p.get('digest'):evidence['pdf_sha256']=p['digest']
        if p.get('arxiv'):evidence['arxiv']=p['arxiv']
        evidence['reviewed_figures']=[f['id'] for f in p['figures'] if f['id'] in screened]
        evidence['manual_crops']=[f['id'] for f in p['figures'] if f['id'] in trimmed or f['id'] in manual]
        if p.get('subset'):
            evidence['images']=[dict(id=f['id'],dataset=f['credit'],source_id=f['source_id'],sha256=f['source_hash'],**({'page':f['page'],'box':f['box'],'hash_of':'pdf'}if p.get('subset')=='pdf-figure'else {})) for f in p['figures']]
        projects={f['id']:dict(project=f['project'],asset=f.get('pdf') if f.get('source_title') else f['origin'],source_title=f.get('source_title',''),sha256=f['source_hash'],prior=f['prior'],prior_origin=f['prior_origin'],prior_hash=f['prior_hash']) for f in p['figures'] if f.get('project')}
        if projects:evidence['author_images']=projects
        printed={f['id']:f['num'] for f in p['figures'] if f['id'] in printed_numbers}
        if printed:evidence['printed_numbers']=printed
        if p['assets']:
            evidence['materials']=[dict(type=x['type'],source=x['source'],url=x['url'],sha256=events[(p['venue'],p['year'],norm(p['title']),x['type'])],pages=len(x['frames'])) for x in p['assets']]
        digest_evidence.append(evidence)
    fields='candidates located published pdf_papers selected_papers remaining figures methods collapsed poster slides pages poster_links slides_links'
    totals=collections.Counter()
    venue=collections.defaultdict(collections.Counter)
    year=collections.defaultdict(collections.Counter)
    for (v,y),s in by.items():
        if s['candidates']!=s['published']+s['remaining'] or s['published']!=s['pdf_papers']+s['selected_papers']:raise ValueError((v,y))
        coverage.append([v,y]+[s[k] for k in fields.split()])
        venue[v].update(s)
        year[y].update(s)
        totals.update(s)
    for k,field in [('figures','figures'),('published','papers'),('methods','methods'),('collapsed','series'),('poster','posters'),('slides','slides'),('pages','pages')]:
        if totals[k]!=n.get(field,0):raise ValueError(k)
    if len(cands)!=totals['published']+len(pending):raise ValueError('unbalanced')
    write_csv(DOCS/'coverage.csv','venue year '+fields,coverage)
    write_csv(DOCS/'tasks.csv','task papers figures methods posters slides',[[task,s['published'],s['figures'],s['methods'],s['poster'],s['slides']] for task,s in sorted(tasks.items(),key=lambda e:-e[1]['published'])])
    write_csv(PUBLIC/'papers.csv.gz','id venue year title authors tasks source_kind figures methods posters slides source pdf arxiv pdf_sha256',accepted)
    write_csv(PUBLIC/'early-2027.csv','id venue venue_year public_year public_month available_by title evidence source pdf previous_title',year27)
    write_csv(PUBLIC/'queue.csv.gz','id venue year status title source',pending)
    write_csv(PUBLIC/'materials-only.csv','id venue year title authors type source url sha256',separate)
    atomic(PUBLIC/'evidence.jsonl.gz',gzip.compress(''.join(pack(e)+'\n' for e in digest_evidence).encode(),compresslevel=6,mtime=0))
    version=manifest['version']
    summary=dict(version=version,as_of=now,counts=n,covered=dict(totals),stages=dict(groups),quality=dict(reviews),year={y:dict(s) for y,s in sorted(year.items())},sources=dict(collections.Counter(e['method'] for e in digest_evidence)),pilot=len(selected),pilot_first=snapshot.get('counts'),excluded=raw_count-len(cands))
    save(PUBLIC/'coverage.json',summary)
    def num(i):return f'{i:,}'
    def line(label,s):
        return '| '+str(label)+' | '+' | '.join(num(s[k]) for k in ('candidates','published','pdf_papers','selected_papers','remaining','figures','methods','poster','slides'))+' |'
    def tab(label,groups):
        return '\n'.join(['| '+label+' | 候选 | 入库 | 全文抽图 | 指定图 | 待处理 | 论文图 | 方法主图 | Poster | PPT |','|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']+[line(label,s) for label,s in groups]+[line('合计',totals)])
    rest=sum((s for key,s in venue.items() if key not in ORDER),collections.Counter())
    sources=[(v,venue[v]) for v in ORDER]+[('其他会刊',rest)]
    report=f"""# CVImage 收录进度

{now} · 版本 `{version}`

共 **{num(n['papers'])} 篇、{num(n['figures'])} 张论文图**，其中 {num(n['methods'])} 张方法主图。另有 {num(n['posters'])} 张海报和 {num(n['slides'])} 份 PPT，共 {num(n['pages'])} 页。首页精选 {n['picks']} 张。默认合并展示了 {num(n['series'])} 张同篇系列图，频次与原始图数均保留它们。

{tab('会刊',sources)}

{tab('出版或会议年',sorted(year.items()))}

候选来自目前已核对的公开目录，扣除了已合并的版本及人工暂缓的记录。这个分母会随目录补齐而更新。全文抽图统计经标题、作者和文件校验后从整份 PDF 提取到至少一张图的论文。指定图统计仅核验到一张或多张公开图的论文，包括从 PDF 重取单图或择取方法图的记录。两列互斥。另有 [仅会议材料](../catalog/materials-only.csv) {num(len(supplements))} 篇计入相应的 Poster 或 PPT 栏，仍在论文图待处理队列中。

## 还缺什么

当前候选中有 {num(len(pending))} 篇尚未入库。其中 {num(groups['no_known_pdf'])} 篇未定位公开 PDF，{num(groups['source_access'])} 篇只有当前自动获取受限或暂不支持的入口，{num(groups['retry_or_review'])} 篇需重试或人工复核，{num(groups['image_queue'])} 篇待核验指定图，{num(groups['pdf_queue'])} 篇待抽取 PDF。部分已入库论文仍可补图。另有 {num(totals['poster_links']-n['posters'])} 条海报链接和 {num(totals['slides_links']-n['slides'])} 条报告栏附件链接尚未转成站内预览。会议报告栏也可能上传的是海报，分类以实际核对的内容为准。

2027 年的 {num(len(year27))} 篇均在 2024–2026 年间公开，按正会年份归档。[逐篇证据](../catalog/early-2027.csv)记录作者的录用声明、公开时间证据和已核对的预印本版本。尚未逐条取得会议正式名单的独立确认。

本版有 {num(reviews['screened'])} 张图留有人工看图记录，{num(reviews['manual_box'])} 张图修正了裁切框，其中 {num(reviews['multipage'])} 张跨页图按原文顺序合并展示。{num(reviews['completed_captions'])} 条图注从同版原文补全，{num(reviews['caption_sources'])} 条另附核对来源。{num(n['figures']-reviews['pages_known'])} 张图没有可靠 PDF 页码，保留公开原图和原文链接。

[会刊与年份明细](coverage.csv) · [任务分布](tasks.csv) · [逐篇记录](../catalog/papers.csv.gz) · [核验证据](../catalog/evidence.jsonl.gz) · [待处理清单](../catalog/queue.csv.gz) · [收录方法](METHODS.md)
"""
    atomic(DOCS/'COVERAGE.md',(report.strip()+'\n').encode())
    print(version,totals,groups,'2027',len(year27),'QA',reviews,'tasks',len(tasks))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--site',default='dist')
    parser.add_argument('--final',action='store_true')
    build(parser.parse_args())
