from catalogue import *
from decisions import HOLD,KEEP,REPLACE
from xml.etree import ElementTree

REVISED={435,511,546,1007,1121,1194}
MISMATCH={395,581,723,734,940,968,982,995,1016}
SUBMITTED={421,431}
METHOD={559,1015,1101}
OTHER={395:'https://wyhsirius.github.io/',968:'https://geometrylearning.com/neudf/',939:'https://yukangcao.github.io/CrowdMoGen/'}
EXTRA_NOTES={'c3722fc816dc3':'Möller 与 Moeller 为同一姓名的拼写变体。','c4a7ee5d5d3cd':'Vikram Adve 差中间名首字母。','c5cbba6c8b5bf':'Mallikarjun 的首字母与姓名顺序不同，Elgharib 差中间名首字母。','c762dc9a8474c':'Nepovinnykh 差中间名首字母，Ilja 与 Ilia 拼写不同。','c9165704874ef':'David Umulis 差中间名首字母。'}
PREV={int(x['case']):x for x in readcsv(M/'related.tsv')}
for i,q in PREV.items():OTHER.setdefault(i,q['other_source'])
OTHER[424]='https://doi.org/10.1145/3767308.3836169'

def update_html():
    A['2308.13678']=dict(arxiv='2308.13678',version=2,published='2023-08-25T21:35:14Z',updated='2024-05-29T16:41:34Z',title='Textureless Deformable Surface Reconstruction with Invisible Markers',authors=['Xinyuan Li','Yu Guo','Yubei Tu','Yu Ji','Yanchen Liu','Jinwei Ye','Changxi Zheng'],comment='',ref='')
    A['2406.16601']=dict(arxiv='2406.16601',version=1,published='2024-06-24T12:41:51Z',updated='2024-06-24T12:41:51Z',title='Do As I Do: Pose Guided Human Motion Copy',authors=['Sifan Wu','Zhenguang Liu','Beibei Zhang','Roger Zimmermann','Zhongjie Ba','Xiaosong Zhang','Kui Ren'],comment='',ref='')
    A['2505.06860']=dict(arxiv='2505.06860',version=1,published='2025-05-11T06:11:10Z',updated='2025-05-11T06:11:10Z',title='DP-TRAE: A Dual-Phase Merging Transferable Reversible Adversarial Example for Image Privacy Protection',authors=['Xia Du','Jiajie Zhu','Jizhe Zhou','Chi-man Pun','Zheng Lin','Cong Wu','Zhe Chen','Jun Luo'],comment='12 pages, 5 figures',ref='')

def official():
    out={}
    for path in list(M.glob('*.xml.gz'))+list(V.glob('*.xml.gz'))+[BASE/'scope'/'supplement.xml.gz']:
        if not path.exists():continue
        with gzip.open(path,'rb')as stream:doc=ElementTree.fromstring(stream.read())
        for e in doc.findall('{*}entry'):
            key=e.findtext('{*}id','').split('/')[-1]
            d=e.findtext('{*}doi','').strip().lower()
            if d:out[key]=d
    return out

def locate():
    alternate=[]
    ignored=[]
    def add(i,v,url,evidence,metadata,lic='',public='',snapshot=''):
        r=Y[i]
        z=dict(id=r['id'],queue=i,venue=r['venue'],year=r['year'],title=r['title'],doi=r['doi'],edition=v,pdf=url,metadata=metadata,source=r['source'],evidence=evidence,is_oa=public,license=lic,snapshot=snapshot)
        if i==808:
            z['warning']='同 DOI 的接受稿路径包含 CVPR23_Messikommer，不能据此认定是 2025 年期刊版，改用原 v4。'
            ignored.append(z)
        else:alternate.append(z)
    for i,x in sorted(alternatives().items()):
        for p in x['locations']:
            if p.get('version')in('acceptedVersion','publishedVersion')and p.get('pdf_url'):
                add(i,p['version'],p['pdf_url'],p['landing_page_url'],x['id'],p.get('license'),p.get('is_oa'),x['cache'])
    for i in sorted(REVISED):
        r=Y[i];p,q=versions(r)
        key=r['aid']+'v'+str(q['version'])
        url='https://arxiv.org/abs/'+key
        v='arxiv_revision'if i==1007 else'acceptedVersion'if i in {546,1194}else'arxiv_accepted'
        add(i,v,'https://arxiv.org/pdf/'+key,url,url,public=True)
    for i in (734,982):
        d=Y[i]['doi']
        url='https://link.springer.com/article/'+d
        add(i,'inferred_from_open_article','https://link.springer.com/content/pdf/'+d+'.pdf',url,url,'cc-by'if i==734 else'',True)
    add(581,'author_journal_candidate','https://www.jdl.link/doc/2011/20251215_DiffAct_Diffusion_Action_Segmentation.pdf','https://pubmed.ncbi.nlm.nih.gov/40030562/','https://research-repository.uwa.edu.au/en/publications/diffact-diffusion-action-segmentation/')
    alternate.sort(key=lambda z:(z['queue'],'link.springer.com'not in z['pdf']))
    save('locations.tsv',alternate)
    save('rejected_location.tsv',ignored)
    chosen={}
    for z in alternate:chosen.setdefault(z['queue'],z)
    return chosen

def edition(i,r):
    if i in MISMATCH:return 'conference_or_workshop'
    if i in SUBMITTED:return 'venue_submission'
    if i in REVISED:return 'revision'
    if i in REPLACE:return 'publisher_or_repository'
    if i in METHOD:return 'title_authors'
    if i in HOLD:return 'signature_change'
    if i in KEEP:return 'reviewed'
    return 'screened'

def describe(r,k,reason,p,q,rec,z,ev,flags):
    pid=r['id']
    urls=rec.get('pdf')or r.get('pdf','')
    aid=r.get('aid','')
    pin=r.get('pin',0)
    source=('https://arxiv.org/abs/'+aid+('v'+str(pin)if pin else''))if aid else rec.get('validation',{}).get('article','')
    figs=rec.get('figures',[])
    row=dict(id=pid,decision=k,reason=reason,venue=r['venue'],year=r['year'],title=r['title'],source=r['source'],doi=r.get('doi',''),in_records=int(bool(rec)),figures=len(figs),queue=r.get('queue',''),case=r['case'],near=r.get('near',''),actual_or_queued=urls,alternate_source=source,arxiv_id=r.get('arxiv',''),actual_arxiv_id=aid,actual_pin=pin or '',latest_version=q.get('version',''),new_pdf=z.get('pdf',''),edition=z.get('edition',''),verification=ev,flags=','.join(sorted(flags)),authors=r['authors'],arxiv_title=p.get('title',''),arxiv_authors=', '.join(p.get('authors',[])),first_submitted=p.get('published',''),revision=p.get('updated',''),comments=p.get('comment',''),journal_ref=p.get('ref',''),published_pages=r.get('pages',''),pdf_pages=rec.get('validation',{}).get('pages',''),caption_sample=' | '.join(' '.join(f.get('cap','').split())[:96]for f in figs[:2]),journal=int(r['journal']),record_at_start=int(r['in_records']))
    if list(row)!=list(OLD[0]):raise ValueError('Schema mismatch')
    return row

def inspect_queue(choices,dois):
    out=[]
    skipped=[]
    updates=[]
    evlist=[]
    for i,r in Y.items():
        if r['skip']:
            skipped.append(dict(id=r['id'],queue=i,venue=r['venue'],year=r['year'],title=r['title'],source=r['source'],reason='retired'if r['retired']else'previous_change'))
            continue
        p,q=versions(r)
        if not p or p['version']!=r['pin']:raise ValueError((i,'version mismatch'))
        entry=local(r['id'])
        if entry and entry['pdf']!=r['pdf']:raise ValueError((i,'source changed'))
        action='replace'if i in REPLACE else'hold'if i in HOLD else'keep'if i in KEEP else'screened'
        reason=REPLACE.get(i)or HOLD.get(i)or KEEP.get(i,'')
        z=choices[i]if i in REPLACE else{}
        ev=OTHER.get(i,'')or z.get('metadata','')or P[r['id']].get('origin','')
        flags=diff(r,p)
        if r.get('near'):flags.add('near_pair')
        if i in PREV:flags.add('related')
        if i in MISMATCH:flags.add('venue_conflict')
        if i==409:flags.add('version_page')
        key=r['aid']+'v'+str(p['version'])
        key2=r['aid']+'v'+str(q['version'])
        d=dois.get(key,'')
        d2=dois.get(key2,'')
        if d:flags.add(('doi_match'if d==r['doi'].lower()else'doi_mismatch')if r['doi']else'doi_supplement')
        row=describe(r,action,reason,p,q,entry,z,ev,flags)
        out.append(row)
        evlist.append(dict(id=r['id'],queue=i,decision=action,category=edition(i,r),doi=r['doi'],arxiv_doi=d,latest_arxiv_doi=d2,arxiv=row['alternate_source'],venue=r['venue'],year=r['year'],source=r['source'],venue_record=P[r['id']].get('origin',''),linked=ev,reason=reason))
        if p['version']!=q['version']:
            updates.append(dict(id=r['id'],queue=i,venue=r['venue'],year=r['year'],decision=action,reason=reason,source=r['source'],fixed=row['alternate_source'],old_title=p['title'],old_authors=row['arxiv_authors'],old_comment=p['comment'],updated='https://arxiv.org/abs/'+key2,current_title=q['title'],current_authors=', '.join(q['authors']),current_comment=q['comment'],current_ref=q['ref'],current_doi=d2))
    save('evidence.tsv',evlist)
    save('revisions.tsv',updates)
    save('skipped.tsv',skipped)
    return out,evlist

def latest():
    live={f.stem for f in R.glob('*.json')}
    keys=sorted(k for k in live if k not in known and k not in byid and k in P and P[k].get('track')=='Journal')
    out=[];rows=[]
    for i,k in enumerate(keys,max(Y)+1):
        rec=local(k);x=P[k]
        val=rec['validation']
        aid,pin=arx(rec.get('pdf',''))
        r=dict(x,aid=aid,pin=pin,journal=True,in_records=False,case=i,queue=I.get(k,''))
        p,q=versions(r)
        flags=set()
        if any(x.get(t)!=rec.get(t)for t in ['title','venue','year','doi'])or not val.get('verified'):flags.add('record_shift')
        if x['authors']!=rec['authors']and(k not in EXTRA_NOTES or rec.get('confirmed_authors')!=rec['authors']):flags.add('author_shift')
        if val.get('source')=='springer':
            ev=val['article']
            if x['doi']not in ev or x['doi']not in rec['pdf']or val['volume']!=str(x['volume']):flags.add('publisher_mismatch')
            if rec.get('confirmed_authors')!=x['authors']and k not in EXTRA_NOTES:flags.add('unknown_names')
            note='Springer 出版页 DOI、卷号、署名和本地图注可对照。'+EXTRA_NOTES.get(k,'')
            if val.get('online','')[:4]!=str(x['year']):
                flags.add('online_earlier')
                note+='在线早于卷期，保留卷期年。'
        elif k=='c775ef8446f57':
            ev='https://arxiv.org/abs/2406.16601v1'
            if not p or diff(r,p)or val.get('author_hits')!=7:flags.add('metadata_mismatch')
            note='TDSC 2024 与 v1 的题名和七位作者一致。本地 16 页，首图是姿态引导视频生成。未见单独会议稿声明。'
        elif k=='c8cfd6a9893d3':
            ev='https://arxiv.org/abs/2505.06860v1'
            if not p or diff(r,p)or val.get('author_hits')!=8 or val.get('pages')!=12:flags.add('metadata_mismatch')
            note='TDSC 2025 与 v1 的题名、八位作者对应，Ji-Zhe 与 Jizhe 仅连字符不同。作者声明的 12 页与本地页数一致。'
        else:
            ev=rec.get('pdf','');note='尚需核对。';flags.add('pending')
        action='keep'if not flags-{'online_earlier'}else'pending'
        out.append(describe(r,action,note,p,q,rec,{},ev,flags))
        rows.append(dict(id=k,venue=x['venue'],year=x['year'],volume=x.get('volume',''),online=val.get('online',''),decision=action,source=x['source'],evidence=ev,validation=val.get('match',''),authors=x['authors'],observed=rec.get('confirmed_authors',', '.join(p.get('authors',[]))),figures=len(rec['figures']),reason=note))
    save('late_evidence.tsv',rows)
    save('late.tsv',out)
    return out

def run():
    update_html()
    choices=locate()
    out,ev=inspect_queue(choices,official())
    late=latest()
    changes=[x for x in out if x['decision']in ('hold','replace')]
    changes.sort(key=lambda x:(-x['in_records'],x['case']not in MISMATCH,x['decision']!='replace',x['case']))
    if len(set(x['id']for x in out+late))!=len(out+late)or set(x['id']for x in changes)&processed:raise ValueError('Duplicate')
    if set(x['case']for x in changes)!=set(HOLD)|set(REPLACE):raise ValueError('Coverage')
    save('audit.tsv',out+late)
    save('changes.tsv',changes)
    save('recommend.tsv',[x for x in out if x['decision']!='screened'])
    summary=dict(utc=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),queue=[321,1250],queue_checked=len(out),queue_journals=sum(r['journal']for r in out),queue_already_extracted=sum(r['in_records']for r in out),by_decision=Counter(x['decision']for x in out),by_category=Counter(x['category']for x in ev),late=len(late),late_figures=sum(x['figures']for x in late),late_venues=Counter(x['venue']for x in late),late_online_earlier=sum('online_earlier'in x['flags']for x in late),late_pending=[x['id']for x in late if x['decision']=='pending'],unique=len(out)+len(late),overlap=sum(x['prev']and not x['skip']for x in Y.values()),doi=Counter(x for z in out for x in z['flags'].split(',')if x.startswith('doi_')),changes=len(changes),change_journals=sum(x['journal']for x in changes),change_in_records=sum(x['in_records']for x in changes))
    print(json.dumps(summary,ensure_ascii=False))
    (M/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('bytes',sum(p.stat().st_size for p in M.iterdir()if p.is_file()))

if __name__=='__main__':run()
