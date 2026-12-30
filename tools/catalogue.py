from collections import defaultdict,Counter
import csv, gzip, os, sys
import taxonomy
from shared import *

PUBLIC=ROOT/'catalog'
PUBLIC.mkdir(exist_ok=True)
RECORDS=DATA/'records'

def table(name):
    path=DATA/name
    if path.exists():
        for line in path.read_text('utf-8-sig').splitlines():
            if line.strip():yield line.strip().split('\t')

def https(url):
    if not url:return ''
    if not re.match(r'^https?://[^\s\\]+$',url,re.I) or re.search('(?i)localhost|token=|secret=|signature=|/users/l/',url):raise ValueError(url)
    return url

def digest_media(file):
    if not file.is_relative_to(ROOT/'materials') or file.suffix!='.webp' or not file.is_file():raise ValueError(file)
    with file.open('rb') as stream:
        raw=stream.read()
        if raw[:4]!=b'RIFF' or raw[8:12]!=b'WEBP':raise ValueError(file)
    return hashlib.sha256(raw).hexdigest()[:16]

def topic_names(d):
    evidence=(d.get('abstract') or '')+' '+' '.join(f['cap'][:135] for f in d['figures'][:4])
    names=tasks(d['title'],evidence)
    if names==['视觉学习']:
        names=tasks(d['title'],' '.join(f['cap'][:190] for f in d['figures'][:3]))
    return names

def refine(f,subject=()):
    lead=taxonomy.prefix.sub('',f['cap'])[:165]
    if f['category']=='方法主图':
        if re.search(r'(?i)\b(?:data (?:synthesis|generation|construction|annotation|preparation|filtering|processing|augmentation) (?:pipeline|workflow)|(?:annotation|benchmark|dataset|data collection|collection|curation|labeling|construction|dataset creation) (?:process|pipeline|framework)|data engine|construction of (?:our|the) (?:data|bench)|examples from|(?:data|image) collection and |[A-Za-z-]+bench (?:construction|generation|pipeline|overview)|dataset generation|task (?:pipeline|definition|setting))\b',lead):
            f.update(category='数据与标注',kind='数据与标注')
        elif re.search(r'(?i)^.{0,24}(?:architecture|design|structure) of (?:our |the |an? )?(?:gating |projection |fusion |attention |visual |image |text )?(?:module|adapter|encoder|decoder|block|layer|head|mechanism)\b',lead):
            f.update(category='模块细节',kind='模块细节')
        elif re.search(r'(?i)\b(?:overview of (?:the |our )?(?:proposed )?(?:[A-Za-z-]+ ){0,3}(?:task|problem|challenge|dataset|benchmark)(?:\.|,|\s+setting)|example of .*?(?:model|pipeline)|prior pipelines|comparisons? (?:of|between|with) (?:the )?(?:recent |previous |different )?(?:network|model|architectures?|methods?|frameworks?|pipelines?))\b',lead):
            f.update(category='问题与动机',kind='问题与动机')
    elif re.match(r'(?i)^(?:qualitative|visual) (?:comparisons?|results?|evaluations?)\b',lead) and f['category'] in ('数据与标注','样例与预测','问题与动机','模块细节'):
        f.update(category='定性对比',kind='定性对比')
    category=taxonomy.refine(f,lead,subject)
    if category!=f['category']:
        kind=category
        if category=='方法主图':
            if re.search(r'(?i)\b(?:stages|two[- ]stage|multi[- ]stage|first stage|stage 1)\b',lead):kind='分阶段流程'
            elif re.search(r'(?i)\b(?:branches|two[- ]stream|parallel|teacher|student)\b',lead):kind='多分支网络'
            else:kind='分区架构' if f.get('rows',1)>1 or f['w']<f['h']*1.38 else '横向流程'
        f.update(category=category,kind=kind)
    return f

def assemble():
    docs=[]
    editions={pid:url for pid,url,*_ in table('editions.tsv')}
    captions={fid:(https(url),cap) for fid,url,cap in table('captions.tsv')}
    continuations={p.stem:read(p) for p in (DATA/'continuations').glob('*.json')}
    excluded_images={fid:token for fid,token,_ in table('unusable.tsv')}
    incomplete={fid:token for fid,token,_ in table('incomplete.tsv')}
    subjects={pid:ts for pid,rule,*ts in table('papers.tsv') if rule=='tasks'}
    hints=dict(table('topic-hints.tsv'))
    events={pid:links for pid,*links in table('event-links.tsv')}
    aliases={pid:names for pid,*names in table('aliases.tsv')}
    trimmed={p.stem:read(p) for p in (DATA/'trimmed').glob('*.json')}
    authors={fid:(token,sha,home,url) for fid,token,sha,home,url,*_ in table('author-images.tsv')}
    renumber={fid:(sha,int(pg),num) for fid,sha,pg,num in table('printed-numbers.tsv')}
    by_title={}
    media={}
    evidence={}
    standalone={key:(pid,digest,tasks)for pid,key,digest,*tasks in table('media-only.tsv')}
    active={file.stem for file in RECORDS.glob('*.json')}|{item[0]for item in standalone.values()}
    for candidate in rows(DATA/'candidates.jsonl'):
        if candidate['id'] in active:evidence[candidate['id']]=candidate
    for file in sorted(RECORDS.glob('*.json')):
        d=read(file)
        if not d.get('figures'):continue
        pid=d['id']
        if not re.fullmatch('c[0-9a-f]{12}',pid):raise ValueError(pid)
        if not d.get('validation',{}).get('verified') and not d.get('checked'):continue
        known=evidence.get(pid)
        if known is None:continue
        if pid in editions and d.get('pdf')!=editions[pid]:continue
        if known.get('reviewed_version') and d.get('pdf')!=known['pdf']:continue
        if known['venue']!=d['venue'] or known['year']!=d['year'] or norm(known['title'])!=norm(d['title']):
            print('metadata conflict',pid)
            continue
        for field in ('doi','arxiv'):
            if field=='arxiv' and pid in editions and d.get('previous_arxiv')==known.get('arxiv') and re.fullmatch(r'https://arxiv.org/pdf/'+re.escape(d.get('arxiv') or '')+r'v\d+',editions[pid]):continue
            if known.get(field) and d.get(field) and known[field].casefold()!=d[field].casefold():raise ValueError('conflicting '+field+' '+pid)
        d={**known,**d,**{k:v for k,v in known.items() if v and k in ('source','doi','title','authors','abstract','virtual','has_poster','has_slides','accepted_by','announcement','arxiv','dblp')}}
        if d.get('confirmed_authors'):d['authors']=d['confirmed_authors']
        if pid in editions:
            d.pop('arxiv',None)
            d.pop('arxiv_license',None)
            new_id=re.fullmatch(r'https://arxiv.org/pdf/(\d{4}\.\d{4,5})v\d+',d['pdf'])
            if new_id:d['arxiv']=new_id[1]
        if pid=='c8b1b106d155f' and 'spatialscore' in norm(d.get('abstract','')):d.pop('abstract',None)
        d['tasks']=subjects.get(pid) or topic_names(d)
        if pid in hints and pid not in subjects and not (hints[pid]=='跟踪' and '视觉检索' in d['tasks'] and '跟踪' not in d['tasks']):
            d['tasks']=list(dict.fromkeys([hints[pid]]+[x for x in d['tasks']if x!='视觉学习']))
        if pid in events:
            event,poster,slides=events[pid]
            if not d.get('virtual'):d['virtual']=https(event)
            for kind,url in (('has_poster',poster),('has_slides',slides)):
                if url!='-' and not d.get(kind):d[kind]=https(url)
        pub={k:d[k] for k in ('id','title','venue','year','authors','tasks','doi','keywords','digest','public_year','public_month','public_by','reviewed_version','previous_title','subset','arxiv','accepted_by') if d.get(k)}
        if d.get('announcement'):pub['announcement']=d['announcement']
        if pid in aliases:
            name,alias,source=aliases[pid]
            pub.update(display_title=name,alias=alias,title_source=https(source))
        for k in ('source','pdf','virtual','dblp','license','origin','edition_source'):
            if d.get(k):pub[k]=https(d[k])
        original=known.get('official','')
        if original and original!=pub.get('pdf') and re.fullmatch(r'https://openaccess\.thecvf\.com/content/[^?#]+\.pdf',original):
            pub['official_pdf']=https(original)
        if d.get('pdf','').startswith('https://arxiv.org/pdf/') and d.get('arxiv_license','').startswith(('https://creativecommons.org/','https://arxiv.org/licenses/')):pub['license']=https(d['arxiv_license'])
        for k in ('poster','slides'):
            if d.get('has_'+k):pub['official_'+k]=https(d['has_'+k])
        pub['figures']=[]
        pub['assets']=[]
        restored=continuations.get(pid,{})
        extended=restored.get('figures',{}) if restored.get('digest')==d.get('digest') else {}
        for fig in d['figures']:
            fid=fig['id']
            if not re.fullmatch(pid+r'-[A-Za-z0-9_]+',fid):raise ValueError(fid)
            base='cache/'
            if fid in trimmed:
                if trimmed[fid]['trimmed_from']!=fig['full']:raise ValueError('stale manual crop '+fid)
                if trimmed[fid].get('regions') and trimmed[fid].get('source_digest')!=d.get('digest'):raise ValueError('stale page set '+fid)
                fig=trimmed[fid]
                base='cache/trim/'
            if fid in authors:
                token,sha,home,url=authors[fid]
                replacement=read(DATA/'authors'/(fid+'.json'))
                if (replacement['id'],replacement['prior'],replacement['source_hash'],replacement['project'])!=(fid,token,sha,home) or token!=fig['full'] or url not in (replacement['origin'],replacement.get('pdf')):raise ValueError('unverified author figure '+fid)
                fig=dict(replacement,prior_origin=https(fig['origin']),prior_hash=fig['source_hash'])
                base='cache/authors/'
            if excluded_images.get(fid)==fig['full']:continue
            obj={k:fig[k] for k in ('id','num','page','caption_page','category','kind','w','h','quality','parent','cap','keywords','orientation','bg','rows','cols','palette','thumb','full','box','regions','outside','license','credit','origin','pdf','source_hash','source_id','source_size','pixel_crop','rotation') if k in fig}
            if fig.get('project'):
                obj.update(project=https(fig['project']),source_title=fig.get('source_title',''),prior=fig['prior'],prior_origin=fig['prior_origin'],prior_hash=fig['prior_hash'])
            if fid in renumber:
                sha,pg,num=renumber[fid]
                if obj['source_hash']!=sha or obj['page']!=pg or fid not in trimmed or fid not in captions:raise ValueError('unverified printed number '+fid)
                obj['num']=num
            if fid in captions:
                obj['caption_source'],obj['cap']=captions[fid]
                obj['keywords']=[]
            elif fid in extended:
                change=extended[fid]
                if change['page']==obj.get('page') and change['number']==obj['num'] and change['previous']==key(obj['cap']) and change['cap'].startswith(obj['cap'].rstrip('-')):
                    obj['cap']=change['cap']
            elif re.search(r'(?i)historical locations and number of accepted papers|ICML 1993.{1,8}ICML 2008|example of a (?:figure|caption) in the template|\bsample figure caption\.?\s+explain what the figure shows',obj['cap']):
                continue
            if incomplete.get(fid)==fig['full'] and fid not in captions:
                complete=obj['cap'].rsplit('. ',1)[0]
                if len(complete)>22 and complete!=obj['cap']:obj['cap']=complete+'. …'
            for k in ('origin','pdf','license'):
                if obj.get(k):https(obj[k])
            for kind in ('thumb','full'):
                media[obj[kind]]=[kind,base+kind+'/'+pid[1:3]+'/'+fid+'.webp']
            pub['figures'].append(refine(obj,pub['tasks']))
        by_title[(d['venue'],d['year'],norm(d['title']))]=pub
        docs.append(pub)
    layout_file=CACHE/'material-layout.json.gz'
    hints_media=json.loads(gzip.decompress(layout_file.read_bytes())) if layout_file.is_file() else {}
    page_notes={key:(digest,numbers,note) for key,digest,numbers,note in table('media-pages.tsv')}
    for row in rows(ROOT/'materials/ready.jsonl'):
        d=by_title.get((row['venue'],row['year'],norm(row['title'])))
        if d is None and row['id'] in standalone:
            pid,digest,tasks=standalone[row['id']]
            source=evidence[pid]
            if not re.fullmatch('c[0-9a-f]{12}',pid)or not tasks or not re.fullmatch('[0-9a-f]{64}',digest)or not re.fullmatch('[A-Za-z0-9_-]+',row['id']):raise ValueError(pid)
            record=read(ROOT/'materials/records'/(row['id']+'.json'))
            if any(source[k]!=row[k] or row[k]!=record[k]for k in ('venue','year','title','source')):raise ValueError('event '+pid)
            if record['digest']!=digest or row['digest']!=digest or row['url']!=record['url']or row['url']not in (source.get('has_poster'),source.get('has_slides')):raise ValueError('media '+pid)
            if norm(record['event_title'])!=norm(row['title']) or norm(source['authors'])!=norm(' '.join(record['event_authors'])):raise ValueError('byline '+pid)
            link=source['forum'].replace('/forum?','/pdf?')
            if not re.fullmatch(r'https://openreview\.net/pdf\?id=[A-Za-z0-9_-]+',link)or link not in source['links']:raise ValueError('forum '+pid)
            d={k:source[k] for k in ('id','title','venue','year','authors')}
            d.update(source=https(row['source']),pdf=https(link),tasks=tasks,figures=[],assets=[],subset='media-only')
            by_title[(row['venue'],row['year'],norm(row['title']))]=d
            docs.append(d)
        if not d:continue
        typ=row['kind']
        if typ not in ('slides','poster') or not 1<=row['cover']<=len(row['pages']):raise ValueError(row['id'])
        if any(x['type']==typ for x in d['assets']):continue
        obj=dict(id=d['id']+'-'+typ,type=typ,url=https(row['url']),source=https(row['source']),cover=row['cover'],frames=[])
        def asset(path,kind):
            file=(ROOT/'materials'/path).resolve()
            code=digest_media(file)
            media[code]=[kind,file.relative_to(ROOT).as_posix()]
            return code
        obj['thumb']=asset(row['thumb'],'thumb')
        for frame in row['pages']:
            obj['frames'].append([asset(frame['path'],typ),frame['w'],frame['h'],frame['palette']])
        guides={str(i):hints_media[f[0]] for i,f in enumerate(obj['frames'],1) if hints_media.get(f[0])}
        if guides:obj['guides']=guides
        if row['id']in page_notes:
            digest,numbers,note=page_notes[row['id']]
            pages=numbers.split(',')
            if digest!=row['digest']or typ!='slides'or any(not 1<=int(page)<=len(obj['frames']) for page in pages):raise ValueError(row['id'])
            obj['notes']={page:note for page in pages}
        if row.get('alternate') and isinstance(row['alternate'],str):obj['alternate']=https(row['alternate'])
        d['assets'].append(obj)
        d.pop('official_'+typ,None)
        for original in ('official_poster','official_slides'):
            if d.get(original) and d[original] in (obj['url'],obj.get('alternate')):d.pop(original)
    return docs,media

def finalize(docs,media):
    figures={g['id']:g for p in docs for g in p['figures']}
    edits={i:rest for i,*rest in table('corrections.tsv') if rest[0] in ('type','omit')}
    omit=set()
    directions={i:line for i,line in table('picks.tsv') if i in figures}
    extra={}
    for pid,*values in table('papers.tsv'):
        extra[pid]=values
    for p in docs:
        if p['id'] in extra:
            q=extra[p['id']]
            if q[0] in ('omit','hold'):
                omit.update(r['id'] for r in p['figures'])
            elif q[0]=='tasks':p['tasks']=q[1:]
        for f in p['figures']:
            a=edits.get(f['id'],[])
            if not a:continue
            if a[0]=='type':f.update(category=a[1],kind=a[-1])
            if a[0]=='omit':omit.add(f['id'])
    groups={}
    for group in table('series.tsv'):
        ids=[i for i in group if i in figures and i not in omit]
        if len({i.split('-')[0] for i in ids})>1:raise ValueError(ids)
        if not ids:continue
        groups.update({i:ids[0] for i in ids})
    for p in docs:
        p['figures']=[g for g in p['figures'] if g['id'] not in omit]
        good={r['id'] for r in p['figures']}
        for f in p['figures']:
            i=f['id']
            g=groups.get(i,f.get('parent',''))
            if i in directions or i==g or g not in good or f['category']=='方法主图':f.pop('parent',None)
            else:f['parent']=groups.get(g,g)
            if i in directions:f['direction']=directions[i]
        for f in p['figures']:
            if f.get('parent') and (f['parent']==f['id'] or figures[f['parent']].get('parent') or figures[f['parent']]['category']!=f['category']):f.pop('parent',None)
    standalone=[p for p in docs if p.get('subset')=='media-only' and p['assets']and extra.get(p['id'],[''])[0]not in ('hold','omit')]
    docs=[p for p in docs if p['figures']]
    if not docs:raise SystemExit('No verified figures')
    if len({norm(p['title']) for p in docs+standalone})!=len(docs)+len(standalone):raise ValueError('duplicate titles')
    picks=[i for i in directions if i not in omit]
    picks.sort(key=lambda i:figures[i]['category']!='方法主图')
    manifest=dict(version=1,picks=picks,papers=docs,supplements=standalone)
    used=set()
    for p in docs+standalone:
        for g in p['figures']:used.update([g['thumb'],g['full']])
        for x in p['assets']:
            used.add(x['thumb'])
            used.update(s[0] for s in x['frames'])
    media={k:v for k,v in media.items() if k in used}
    atomic(PUBLIC/'library.json.gz',gzip.compress(pack(manifest).encode(),compresslevel=6,mtime=0))
    save(CACHE/'media.json',media)
    print('papers',len(docs),'picks',len(picks),'figures',sum(len(p['figures']) for p in docs),'media',len(media))
    print(Counter(x['type'] for p in docs+standalone for x in p['assets']))
    print('venues',dict(Counter(p['venue'] for p in docs)))

if __name__=='__main__':
    finalize(*assemble())
