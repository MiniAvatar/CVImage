from probe import *
from judgment import HOLD, REPLACE, KEEP, SUPPORT
from ingest import norm,author_names
from collections import defaultdict
from difflib import SequenceMatcher

Y={i:r for i,r in enumerate(lines(V/'input.jsonl'),1)}
ids={r['id']:i for i,r in Y.items()}
current=snapshots()
near_by_id={i:n for i,n in enumerate(N,1)}
landings={r['key']:r for r in lines(V/'landing.jsonl')}

def oa_data():
    out={}
    lookup={r['doi'].casefold():i for i,r in Y.items()if r['doi']}
    for f in (BASE/'public').glob('oa-*.json'):
        for x in json.loads(f.read_text('utf8')).get('results',[]):
            d=(x.get('doi')or'').casefold().split('doi.org/')[-1]
            if d in lookup:
                out[lookup[d]]=dict(x,cache=f.name)
    return out

def save(name,items):
    if not items:
        return
    path=V/name
    with path.open('w',encoding='utf-8',newline='')as f:
        w=csv.DictWriter(f,list(items[0]),delimiter='\t',lineterminator='\n')
        w.writeheader()
        w.writerows(items)
    with path.open('r',encoding='utf-8')as f:
        back=list(csv.DictReader(f,delimiter='\t'))
    if len(back)!=len(items)or any(None in p for p in back):
        raise ValueError(name)
    print(name,len(items),dict(Counter(r.get('decision','')for r in back)))

def date_diff(when,year):
    if not when:return ''
    return year-int(when[:4])

def main():
    oa=oa_data()
    direct={}
    locations=[]
    for i,x in sorted(oa.items()):
        for z in x['locations']:
            key=z.get('version')
            url=z.get('pdf_url')or''
            if key not in ('acceptedVersion','publishedVersion')or not url:continue
            if not z.get('is_oa')and i!=357:continue
            if 'arxiv.org/'in url:continue
            r=Y[i]
            locations.append(dict(id=r['id'],queue=r['queue'],venue=r['venue'],year=r['year'],title=r['title'],doi=r['doi'],edition=key,pdf=url,metadata=x['id'],source=r['source'],evidence=SUPPORT.get(i)or z.get('landing_page_url')or'',is_oa=z.get('is_oa'),license=z.get('license')or'',snapshot=x['cache']))
            if i not in direct or key=='publishedVersion':direct[i]=(url,key)
    direct[125]=next((url,'author_journal')for _,url in landings['author125']['anchors']if 'TPAMI.pdf'in url)
    direct[433]=next((url,'proceedings')for url in P[Y[433]['id']]['links']if 'proceedings.neurips.cc/'in url)
    direct[121]=('https://link.springer.com/content/pdf/10.1007/s11263-025-02531-2.pdf','inferred_from_open_article')
    save('locations.tsv',locations)
    actual={p.stem for p in R.glob('*.json')}
    records={}
    current_targets={}
    full=defaultdict(list)
    captions=defaultdict(list)
    for pid in sorted(actual):
        if pid not in P:continue
        p=local(pid)
        if pid in ids:records[pid]=p
        if p.get('digest'):full[p['digest']].append(pid)
        for f in p.get('figures',[]):
            text=re.sub(r'^(?:figure|fig)\s*\.?\s*\w+\s*[.:\-]?\s*','',f['cap'],flags=re.I)
            if len(text)>75:
                captions[norm(text)].append((pid,f['id']))
        if P[pid].get('track')=='Journal' or pid in I:current_targets[pid]=p
    extensions={}
    for key,cats in captions.items():
        if len(set(x[0]for x in cats))<2:continue
        if not any(k in current_targets for k,fid in cats):continue
        extensions[key]=cats
    overlap=[dict(normalized_caption=k[:150],figures=','.join(fid for pid,fid in c),pids=','.join(sorted(set(pid for pid,fid in c))))for k,c in extensions.items()]
    save('caption_overlap.tsv',overlap)
    duplicates=[(d,keys)for d,keys in full.items()if len(keys)>1 and set(keys)&current_targets.keys()]
    rows=[]
    partial=[]
    for i,r in Y.items():
        pid=r['id']
        if pid not in P or P[pid]['title']!=r['title']:raise ValueError(pid)
        rec=records.get(pid,{})
        url=rec.get('pdf')or r['pdf']
        aid,pin=arx(url)
        linked=r['arxiv']
        newest=current.get(aid or linked,{})
        chosen=newest if not pin or newest.get('version')==pin else current.get(aid+'v'+str(pin),{})
        if aid and (not chosen or linked!=aid):raise ValueError((i,aid,pin))
        title=chosen.get('title','')
        authors=', '.join(chosen.get('authors',[]))
        oldsource='https://arxiv.org/abs/'+chosen['arxiv']+'v'+str(chosen['version'])if chosen else ''
        delta=author_names(r['authors'])-author_names(authors)if authors else set()
        conf=chosen.get('comment','')
        ref=chosen.get('ref','')
        reason=''
        flags=[]
        if i in HOLD:decision,reason='hold',HOLD[i]
        elif i in REPLACE:decision,reason='replace',REPLACE[i]
        elif i in KEEP:decision,reason='keep',KEEP[i]
        elif not url:decision='no_pdf'
        elif not aid:decision='source_only'
        elif not title:decision='unverified'
        else:decision='screened'
        if title and norm(r['title'])!=norm(title):flags.append('title')
        if authors and len(r['authors'].split(', '))!=len(chosen['authors']):flags.append('author_count')
        if delta:flags.append('name_variants')
        if pin and newest and pin!=newest['version']:flags.append('later_revision')
        if r['near']:flags.append('near_pair')
        if r['journal']and re.search(r'CVPR|ICCV|ECCV|NeurIPS|ICML|AAAI|ICLR|BMVC|SIGGRAPH|IEEE VIS|IJCAI|ICME|ACM MM|WACV|conference',conf+' '+ref,re.I):flags.append('conference_mention')
        if r['journal']and re.search('withdraw|remov(ed|al)',conf,re.I):flags.append('withdrawal_mention')
        if chosen and date_diff(chosen.get('updated'),r['year'])>=2:flags.append('older_year')
        m=re.fullmatch(r'([0-9]+)[-–]([0-9]+)',r['pages'])
        pp=int(m[2])-int(m[1])+1 if m else None
        pc=rec.get('validation',{}).get('pages')
        if pp and pc and abs(pp-pc)>2:flags.append('page_gap')
        target,kind=direct.get(i,('',''))
        new_url=SUPPORT.get(i)or(oa.get(i)or{}).get('id','')
        if i==433:new_url=r['source']
        if i==121:flags.append('pdf_template_only')
        if i==260:flags.append('workshop_possible')
        if i==357:flags.append('repo_cover_page')
        if i==67:flags.append('author_links_v1')
        if aid and pin and newest.get('version')!=pin:flags.append('check_editions')
        if aid and not pin:flags.append('no_version_pin')
        if i in (55,121,125,280,331,433):flags.append('venue_conflict')
        if not aid and linked:flags.append('arxiv_is_auxiliary')
        if pid in current_targets and not rec:partial.append(pid)
        z=dict(id=pid,decision=decision,reason=reason,venue=r['venue'],year=r['year'],title=r['title'],source=r['source'],doi=r['doi'],in_records=int(bool(rec)),figures=len(rec.get('figures',[])),queue=r['queue'],case=i,near=','.join(map(str,r['near'])),actual_or_queued=url,alternate_source=oldsource,arxiv_id=linked,actual_arxiv_id=aid,actual_pin=pin or'',latest_version=newest.get('version',''),new_pdf=target,edition=kind,verification=new_url,flags=','.join(flags),authors=r['authors'],arxiv_title=title,arxiv_authors=authors,first_submitted=chosen.get('published',''),revision=chosen.get('updated',''),comments=conf,journal_ref=ref,published_pages=r['pages'],pdf_pages=pc or'',caption_sample=' | '.join(f['cap'][:104]for f in rec.get('figures',[])[:2]),journal=int(r['journal']),record_at_start=int(r['record']))
        rows.append(z)
    if len({r['id']for r in rows})!=len(rows):raise ValueError('duplicate ID')
    save('audit.tsv',rows)
    review=[r for r in rows if r['decision']in ('hold','replace','keep')]
    review.sort(key=lambda r:(r['decision']=='keep','venue_conflict'not in r['flags'],-r['in_records'],r['case']))
    save('recommend.tsv',review)
    save('changes.tsv',[r for r in review if r['decision']!='keep'])
    pairs=[]
    for i,x in enumerate(N,1):
        a,b=[byurl[x[f]]for f in ('source_a','source_b')]
        pa,pb=[rows[ids[k]-1]for k in (a,b)]
        j=pa['journal']or pb['journal']
        same_arxiv=pa['arxiv_id']and pa['arxiv_id']==pb['arxiv_id']
        same_doi=pa['doi']and pa['doi'].lower()==pb['doi'].lower()
        both=pa['in_records']and pb['in_records']
        url1,url2=pa['alternate_source'],pb['alternate_source']
        if i==20:
            decision='retain_versions'
            reason='两份图 1 为相同球面和笛卡尔空间示意，图 2 的方法结构和输出不同，V2 多出相机射线及不确定度。保留各自来源，图 1 可合并为一个展示项。'
        elif i==30:
            decision='hold_journal'
            reason=HOLD[331]
        elif i==3:
            decision='replace_conference'
            reason=REPLACE[433]
        elif same_arxiv or same_doi:
            decision='check_id'
            reason='存在相同 DOI 或 arXiv 编号，需要先核对出处。'
        elif 'hold'in (pa['decision'],pb['decision']):
            decision='hold_source'
            reason=next(q['reason']for q in (pa,pb)if q['decision']=='hold')
        elif 'no_pdf'in (pa['decision'],pb['decision']):
            decision='partial'
            reason='至少一方无候选 PDF，不能据共同作者和近似题名复用对方图源。'
        else:
            decision='separate_sources'
            reason='本次检查未发现相同编号。保留各自出处，尚不能据此判断全文重复程度。'
        pairs.append(dict(pair=i,decision=decision,both_in_records=int(both),journal_pair=int(j),reason=reason,shared_authors=x['authors'],similarity=x['similarity'],id_a=a,venue_a=pa['venue'],year_a=pa['year'],title_a=pa['title'],source_a=pa['source'],arxiv_a=url1,record_a=pa['in_records'],id_b=b,venue_b=pb['venue'],year_b=pb['year'],title_b=pb['title'],source_b=pb['source'],arxiv_b=url2,record_b=pb['in_records']))
    save('near.tsv',pairs)
    snapshot=dict(as_of=datetime.datetime.now(datetime.timezone.utc).isoformat(),queue=len(J),sampled=320,candidates=len(P),records=len(actual),scope=len(rows),scope_records=len(records),journal_records=sum(r['journal']and r['in_records']for r in rows),scope_journals=sum(r['journal']for r in rows),journal_first320=sum(r['journal']for r in rows[:320]),records_first320=sum(r['in_records']for r in rows[:320]),review_by_location={str(t):dict(Counter(r['decision']for r in review if r['in_records']==t))for t in (0,1)},near=len(pairs),near_with_journal=sum(r['journal_pair']for r in pairs),near_both=sum(r['both_in_records']for r in pairs),arxiv_records=sum(r['actual_arxiv_id']!=''for r in rows),official_ids=sum('v'not in k for k in current),archive_ids=sum('v'in k for k in current),unmatched_pins=[r['id']for r in rows if r['actual_pin']and not r['arxiv_title']],active_out_of_scope=sorted(current_targets.keys()-ids.keys()),duplicate_digests=duplicates,duplicate_captions=len(overlap),scope_figures=sum(r['figures']for r in rows))
    late=[]
    for pid in snapshot['active_out_of_scope']:
        p=P[pid]
        q=current_targets[pid]
        text='本轮版本采样后新增，未纳入按编号逐篇查询，不据此更改。'
        decision='late'
        extra=''
        if pid=='c5c1806ef5d64'and arx(q['pdf'])==('2407.18512',1):
            text='SPOLRE 的 arXiv v1 为 2024-07-26 七人预印本，和 TOSEM 2026 七人题名及署名相符，无其他会议录用说明。仅按预印本保留，未核定刊版图号。'
            decision='keep'
            extra='https://arxiv.org/abs/2407.18512'
        late.append(dict(id=pid,decision=decision,reason=text,title=p['title'],venue=p['venue'],year=p['year'],doi=p.get('doi',''),source=p['source'],record_pdf=q['pdf'],additional_source=extra))
    if late:save('late.tsv',late)
    (V/'summary.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(str(snapshot)[:960])
    print('priority',[(r['case'],r['id'],r['figures'])for r in review if r['decision']!='keep'and r['in_records']])
    print('template',[(r['case'],r['new_pdf'][-70:])for r in review if r['decision']=='replace'])
    print('thumb',sum(r['figures']for r in rows if r['journal']))

if __name__=='__main__':
    main()
