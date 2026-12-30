from links import *
from judgments import H,X,K,C,RVS,SPECIAL,SOURCES

def category(i):
    if i in SPECIAL:return SPECIAL[i]
    if i in C:return 'conference_or_workshop'
    if i in RVS:return 'new_revision'
    if i in X:return 'published_version'
    if i in H:return 'author_and_title'
    if i in K:return 'reviewed'
    return 'screened'

def export():
    room(7500000)
    locations_by_case=locations()
    related={int(x['case']):x for x in readcsv(B/'related.tsv')}if (B/'related.tsv').exists()else{}
    changes=[];audit=[];recs=[];proof=[];skip=[];pending=[];newer=[]
    for i,r in Y.items():
        k=r['id']
        if r['skip']or k not in P or k in rules:
            skip.append(dict(id=k,queue=i,venue=r['venue'],year=r['year'],title=r['title'],source=r['source'],reason=r['skip']or('removed'if k not in P else'already_ruled')))
            continue
        p,q=versions(r)
        if not p:
            pending.append(dict(id=k,queue=i,venue=r['venue'],year=r['year'],title=r['title'],source=r['source'],arxiv=r['aid'],version=r['pin'],latest=q.get('version','')))
            continue
        current=P[k]
        if k in seen or p['version']!=r['pin']or any(r[t]!=current[t]for t in ('title','year','venue','pdf')):raise ValueError((i,'source changed'))
        flags=evidence(i,r,p,diff(r,p))
        rec=local(k)
        if rec and rec['pdf']!=r['pdf']:raise ValueError((i,'record changed'))
        if i in related:flags.add('related')
        if i in C:flags.add('venue_conflict')
        if i in SPECIAL:flags.add(SPECIAL[i])
        if i in RVS:flags.add('new_revision')
        if i in X and i not in RVS and i!=2336:flags.add('published_version')
        if i==2336:flags.add('arxiv_successor')
        if i==2227:flags.discard('doi_conflict')
        if 'withdrawn'in flags and i not in {1501,2336}:flags.discard('withdrawn')
        if i==3765:flags.discard('retracted')
        action='hold'if i in H else'replace'if i in X else'keep'if i in K else'screened'
        reason=H.get(i)or X.get(i)or K.get(i,'')
        loc=locations_by_case[i]if i in X else{}
        oldkey=r['aid']+'v'+str(p['version'])
        newkey=r['aid']+'v'+str(q['version'])
        url='https://arxiv.org/abs/'+oldkey
        verify=SOURCES.get(i)or loc.get('metadata')or url
        figs=rec.get('figures',[])
        a=dict(id=k,decision=action,reason=reason,venue=r['venue'],year=r['year'],title=r['title'],source=r['source'],doi=r.get('doi',''),in_records=int(bool(rec)),figures=len(figs),queue=i,case=i,near='',actual_or_queued=r['pdf'],alternate_source=url,arxiv_id=r['arxiv'],actual_arxiv_id=r['aid'],actual_pin=r['pin'],latest_version=q['version'],new_pdf=loc.get('pdf',''),edition=loc.get('edition',''),verification=verify,flags=','.join(sorted(flags)),authors=r['authors'],arxiv_title=p['title'],arxiv_authors=', '.join(p['authors']),first_submitted=p['published'],revision=p['updated'],comments=p['comment'],journal_ref=p['ref'],published_pages=r['pages'],pdf_pages=rec.get('validation',{}).get('pages',''),caption_sample=' | '.join(' '.join(f.get('cap','').split())[:96]for f in figs[:2]),journal=int(r['journal']),record_at_start=int(r['in_records']))
        if list(a)!=list(OLD[0]):raise ValueError('header')
        if a['decision']=='replace'and(not importable(a['new_pdf'])or arx(a['new_pdf'])==(r['aid'],r['pin'])):raise ValueError((i,'url'))
        audit.append(a)
        if action in ('hold','replace'):changes.append(a)
        if action!='screened':recs.append(a)
        proof.append(dict(id=k,queue=i,decision=action,reason=reason,category=category(i),venue=r['venue'],year=r['year'],journal=int(r['journal']),doi=r['doi'],arxiv_doi=O.get(oldkey,''),latest_doi=O.get(newkey,''),source=r['source'],record=current.get('origin',''),arxiv=url,verification=verify,related=related.get(i,{}).get('other_source','')))
        if p['version']!=q['version']:
            newer.append(dict(id=k,queue=i,venue=r['venue'],year=r['year'],decision=action,reason=reason,source=r['source'],fixed=url,old_title=p['title'],old_authors=a['arxiv_authors'],old_comment=p['comment'],old_ref=p['ref'],updated='https://arxiv.org/abs/'+newkey,current_title=q['title'],current_authors=', '.join(q['authors']),current_comment=q['comment'],current_ref=q['ref'],current_doi=O.get(newkey,'')))
    if not changes or len({x['id']for x in audit})!=len(audit):raise ValueError('Duplicate or empty')
    if (set(H)&(set(X)|set(K)))or(set(X)&set(K)):raise ValueError('Conflicting decisions')
    if not pending and set(H)|set(X)!={x['case']for x in changes}:raise ValueError('Coverage mismatch')
    changes.sort(key=lambda x:(x['case']not in {1501,2336,3765,1707},x['case']not in C,x['decision']!='replace',x['case']))
    table('changes.tsv',changes)
    table('audit.tsv',audit)
    table('recommend.tsv',recs)
    table('evidence.tsv',proof)
    table('skipped.tsv',skip)
    if newer:table('revisions.tsv',newer)
    if pending:print('await',len(pending))
    info=dict(utc=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),queue_total=len(J),previously_checked_or_skipped=len(J)-len(Y),queue_remaining=len(Y),skip=Counter(x['reason']for x in skip),pending=len(pending),checked=len(audit),venue=Counter(x['venue']for x in audit),decisions=Counter(x['decision']for x in audit),category=Counter(x['category']for x in proof),journal=sum(x['journal']for x in audit),journal_changes=Counter(x['decision']for x in changes if x['journal']),meeting_changes=Counter(x['decision']for x in changes if not x['journal']),changed=len(changes),changed_in_records=sum(x['in_records']for x in changes),latest=len(newer),doi_matches=sum('doi_match'in x['flags']for x in audit),doi_conflicts=sum('doi_conflict'in x['flags']for x in audit),edition=Counter(x['edition']for x in changes if x['decision']=='replace'))
    print(json.dumps(info,ensure_ascii=False))
    room(10000)
    (B/'summary.json').write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('output bytes',sum(x.stat().st_size for x in B.iterdir()if x.is_file()),'free GiB',round(shutil.disk_usage(B).free/2**30,2))

if __name__=='__main__':export()
