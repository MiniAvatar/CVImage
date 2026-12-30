from audit import *
from chosen import *
from difflib import SequenceMatcher
from urllib.parse import urlsplit

cols='id venue year title task source pdf evidence index gate track origin author_count doi arxiv'
earlycols='id venue year title task source pdf declaration posted_by origin version html original_fields index gate'
extra='kind official poster slides'
def normalize(s):
    return norm(re.sub(r'</?[^>]{1,8}>|(?:\\(?:text|math)\w+)', '',s.replace('Ω','ohm').replace('ω','ohm')))
def similar(x,refs):
    t=norm(x['title']);a=names(x)
    lead=norm(x['authors'].split(',')[0])
    for r in refs.get(lead,[]):
        u=norm(r['title'])
        if min(len(t),len(u))<.65*max(len(t),len(u)):continue
        if len(a&names(r))<2 and len(a)>1:continue
        score=SequenceMatcher(None,t,u,autojunk=False).ratio()
        if score>=.82:return r['id']
    return ''
def witness(row,request):
    ax=row['arxiv']
    response=request[row['origin']]
    source=S/'public'/response['name']
    text=source.read_text('utf8')
    i=text.find('/abs/'+ax)
    if i<0:raise ValueError('metadata '+ax)
    stub=text[i:text.find('</dd>',i)]
    version=re.search('/html/'+re.escape(ax)+r'(v\d+)\b',stub)
    version=version[1]if version else ''
    label=html.unescape(re.sub('<[^>]*>',' ',stub))
    label=' '.join(label.split())
    if norm(row['title'])not in norm(label)or norm(row['announcement'][:34])not in norm(label):print('metadata text',ax,label[-235:])
    return dict(declaration=row['announcement'],posted_by=response['time'],version=version,html='https://arxiv.org/html/'+ax+version if version else '',original_fields=response['name'])
def allrows():
    q,m=picks();wanted=chosen();gates={n:r for n,v,y,t,s,r in q if n in wanted}
    for n,r in enumerate(inventory()):
        if n not in wanted:continue
        yield n,r,wanted[n],gates.get(n,''),'inventory'
    for row in rows(S/'public'/'dblp-selected.jsonl.gz'):
        if row.get('crossref')not in ('conf/ijcai/2024','conf/ijcai/2025'):continue
        y=int(row['year'])
        src=row['ee'][0];m=re.search(r'(\d+)$',src)
        if not m or int(m[1])not in ij_blocks[y]:continue
        number=int(m[1])
        task='生成与编辑'
        if number in [848,1138]:task='多模态视觉'
        if number in [849]:task='分类与识别'
        if number in [1117]:task='人体与姿态'
        if number in [1118,1119,1120,1131,1133,1137]:task='视频'
        if number==1121:task='场景文字与文档'
        row=dict(title=row['title'].rstrip('.'),venue='IJCAI',year=y,source=src,pdf='',authors=', '.join(row['author']),pages=row['pages'],origin='https://dblp.org/rec/'+row['key'],track='IJCAI',doi=src[16:]if src.startswith('https://doi.org/')else'',abstract='',alternates=[])
        yield str(number),row,task,'outside initial listing','ijcai'
    h={x['source']:x for x in rows(S.parent/'bulk'/'cvf_hints.jsonl')}
    cv_tasks='视频 图像复原 视觉基础模型 图像复原 分割 遥感 视频 多模态视觉 场景文字与文档 分割 遥感 可靠视觉 可靠视觉 检测 医学影像 可靠视觉 3D_视觉 多模态视觉 具身与驾驶 跟踪 3D_视觉 视频 具身与驾驶 遥感 场景文字与文档 3D_视觉 多模态视觉 3D_视觉 医学影像 分割 多模态视觉 视频 数据与评测'.split()
    for n,d in enumerate(tab(B/'cvf.tsv')):
        if n in [2,16]:continue
        row=h[d['source']].copy()
        if row['ax_match']!='matched':row.pop('arxiv',None)
        row.update(doi='',origin=row['source'],official=row['pdf'],track='Conference',alternates=[])
        yield str(n),row,cv_tasks[n].replace('_',' '),'CVF pending','cvf'
def run():
    docs=candidates();skip=skipped()
    sources={r['source']for r in docs.values()if r.get('source')}
    titles={normalize(r['title'])for r in docs.values()}
    doi={r['doi'].lower()for r in docs.values()if r.get('doi')}
    axes={r['arxiv'].lower()for r in docs.values()if r.get('arxiv')}
    previous={pid(r['title'])for r in tab(S/'duplicates.csv')}|{pid(r.get('title',''))for r in rows(D/'merged.jsonl')}|{pid(r.get('second',''))for r in rows(D/'merged.jsonl')}
    byname=defaultdict(list)
    for r in docs.values():byname[norm(r['authors'].split(',')[0])].append(r)
    claims={r['url']:r for r in rows(S/'requests.jsonl')if r['valid']and r['name'].startswith('arxiv')}
    events=defaultdict(list)
    for e in rows(M/'events.jsonl'):events[key(e)].append(e)
    programs={key(x):x['source']for file in ['unlisted.jsonl','cvpr26_program.jsonl']for x in rows(M/file)}
    ready=[];early=[];payload=[];notes=[];prior=set();check=[]
    variants={'cea4cea259904':'cdd058a091563','ca835852ef348':'c2c5520588c69','c2f538d762e44':'cbc9c77e035ec','c7c6ad28b94df':'cc2a3d8a2670a'}
    for n,r,task,reason,kind in allrows():
        k=pid(r['title'])
        if not r.get('source')or not r.get('authors'):raise ValueError((n,k))
        if k in docs or k in skip or k in previous or k in prior or r.get('doi','').lower()in doi or r.get('arxiv','').lower()in axes or normalize(r['title'])in titles:print('excluded',n,k,r['title'][:65]);continue
        if r['venue']!='ACM MM' and r['source']in sources:print('same url',n,r['title'][:60]);continue
        hit=similar(r,byname)
        distinct=(kind=='cvf' and n=='15' and hit=='c4d86f1bc0992' and r['title'].startswith('FVBench:'))
        if hit and not distinct:print('near',n,hit,r['title'][:65]);continue
        ev=[e for e in events.get(key(r),[]) if names(r)&names(e)]
        official=ev[0]['source']if ev else programs.get(key(r),'')
        poster=next((e['poster']for e in ev if e.get('poster')),'')
        slides=next((e['slides']for e in ev if e.get('slides')),'')
        evidence='题名与正式目录'
        if kind=='ijcai':
            evidence='DBLP 正会卷 conf/ijcai/'+str(r['year'])+'，页码 '+r['pages']+'，论文号 '+str(n)
            notes.append(dict(id=k,venue='IJCAI',year=r['year'],number=n,title=r['title'],source=r['source'],pages=r['pages'],pattern_pdf='https://ijcai.org/proceedings/'+str(r['year'])+'/'+str(n).zfill(4)+'.pdf'))
        if kind=='cvf':evidence='CVF 存档题名、作者与摘要'+('，会方活动页同题' if official else '')
        if distinct:evidence+='。FVBench 测试视频，另稿 DFBench 仅测图像，两篇题名和会年均不同。'
        if n==40742:evidence='Correction Space 是方法名，非勘误。会方原目录与论文摘要支持视觉语言模型任务。'
        if r['year']==2027:evidence='arXiv 月表录用声明，待补审查表'
        if kind=='inventory' and r.get('paper_id'):evidence+='，会方论文号 '+r['paper_id']
        item=dict(id=k,venue=r['venue'],year=r['year'],title=r['title'],task=task,source=r['source'],pdf=r.get('pdf',''),evidence=evidence,index=n,gate=reason,track=r.get('track',''),origin=r.get('origin',''),author_count=len(names(r)),doi=r.get('doi',''),arxiv=r.get('arxiv',''),kind=kind,official=official,poster=poster,slides=slides)
        if item['year']==2027:
            item.update(witness(r,claims))
            item['arxiv']=r['arxiv']
            item['authors']=r['authors']
            item['categories']=','.join(r.get('categories',[]))
            if item['version']:
                item['source']='https://arxiv.org/abs/'+item['arxiv']+item['version']
                item['pdf']='https://arxiv.org/pdf/'+item['arxiv']+item['version']
            early.append(item)
            continue
        if k in variants:
            ref=variants[k]
            a=docs.get(ref) or next(x for x in payload if pid(x['title'])==ref)
            check.append(dict(item,compare_id=ref,compare_title=a['title'],compare_source=a['source'],same_names=len(names(r)&names(a))))
            continue
        ready.append(item)
        if official:r['virtual']=official
        if poster:r['has_poster']=poster
        if slides:r['has_slides']=slides
        r.setdefault('evidence',evidence)
        r.setdefault('confidence',4)
        payload.append(r)
        prior.add(k);titles.add(normalize(r['title']))
        if r.get('arxiv'):axes.add(r['arxiv'])
        if r.get('doi'):doi.add(r['doi'].lower())
    save('recover.tsv',cols+' '+extra,ready)
    save('related.tsv',cols+' compare_id compare_title compare_source same_names',check)
    save('early.tsv',earlycols+' arxiv authors categories',early)
    save('ijcai_paths.tsv','id venue year number title source pages pattern_pdf',notes)
    with gzip.open(B/'recover.jsonl.gz','wt',encoding='utf8')as f:
        for r in payload:f.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
    print('recover',len(ready),Counter(r['kind']for r in ready),Counter(r['venue']for r in ready))
    print('reasons',Counter(r['gate']for r in ready))
    print('events',sum(bool(x['poster']or x['slides'])for x in ready),'pdf',sum(bool(x['pdf'])for x in ready))
    print('early',len(early),Counter((r['venue'],bool(r['version']))for r in early))
    print('size',sum(p.stat().st_size for p in B.iterdir()))
if __name__=='__main__':run()
