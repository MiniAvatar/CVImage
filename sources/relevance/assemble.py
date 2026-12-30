from review import B, D, R, S, clean, csv, json, load, read, risk, tab
from collections import Counter

seen='''1:1,2 2:2 5:1 7:2 9:1 15:1,2 16:1,2 18:2 20:2 24:1,2 27:3 31:1,2 34:1 36:3 41:1,2 42:1 45:1,2 52:2 54:2 62:1 64:1 65:1 67:1,2 68:2 70:2 71:1 72:2 77:1 78:1 83:1 84:2 89:2 90:1 94:3 95:2 96:2 98:1 99:1,2 102:1,3 103:1 106:3 107:1 108:2 109:2 111:1 112:1,2 117:2 120:2 126:1 139:4 143:1 148:1 149:2 150:3 151:2 153:1 154:1,2 155:1 160:1 164:1 165:2 177:1,3 186:6 190:1,2 191:2 192:2 193:1,3 199:3 225:2 245:2 246:1,3,4 247:1 257:1 289:6 296:2,3 299:1 325:2,4 331:1 333:2,3,8 344:2 374:2 383:1,3,6'''
viewed={int(k):v for k,v in (s.split(':')for s in seen.split())}
labels={'B':'uncertain','X':'omit','K':'keep'}
fields='id decision tasks evidence source additional_source venue year title current_tasks sample_no selection risk_signals inspected_local_figures abstract_origin pdf in_records new_rule abstract caption_1 caption_2 caption_3 caption_4 extra_caption'.split()

def supplement(key):
    x=json.loads((R/(key+'.json')).read_text('utf8'))
    caps=[(str(z['num']),clean(z['cap']))for z in x['figures'][:4]]
    extra=next(z['cap'] for z in x['figures'] if str(z['num'])=='6')
    return risk(dict(id=key,venue=x['venue'],year=x['year'],title=x['title'],source=x['source'],pdf=x['pdf'],arxiv='',tasks=x['tasks'],abstract=clean(x.get('abstract','')),origin='',caps=caps,extra=extra))

def write(filename,keys,rows):
    with (B/filename).open('w',encoding='utf8',newline='')as f:
        writer=csv.DictWriter(f,keys,delimiter='\t',lineterminator='\n',extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)

def assemble():
    pool=load()
    pool.append(supplement('c19606e617cd6'))
    papers=sorted((int(i),d,e)for f in sorted(B.glob('review_*.tsv'))for i,d,e in tab(f))
    ruled={x[0]for name in ('papers.tsv','relevance.tsv')for x in tab(D/name)}
    selected={pool[i-1]['id'] for i,d,e in papers}
    cand={p['id']:p for p in read(D/'candidates.jsonl')if p['id']in selected}
    if len(papers)!=len(selected) or set(cand)!=selected:raise ValueError('候选目录有变化')
    rows=[]
    issues=[]
    for i,d,e in papers:
        r=pool[i-1]
        k=r['id']
        current=cand[k]
        if current['title']!=r['title'] or current['source']!=r['source']:raise ValueError(k)
        f=R/(k+'.json')
        exists=f.exists()
        seenfigs=viewed.get(i,'')
        if exists:
            record=json.loads(f.read_text('utf8'))
            if record.get('pdf')!=r['pdf']:raise ValueError('抽图来源已变更 '+k)
            nums={str(z['num'])for z in record['figures']}
            if seenfigs and set(seenfigs.split(','))-nums:raise ValueError((i,k,nums,seenfigs))
        source=r['source']
        link=r['pdf']
        item=dict(id=k,decision=labels[d],tasks='',evidence=e,source=source,additional_source=link if link!=source else '',venue=r['venue'],year=r['year'],title=r['title'],current_tasks=','.join(current.get('tasks',[])),sample_no=i,selection='manual' if i==383 else 'topic' if i>310 else 'risk',risk_signals=','.join(r['tags']),inspected_local_figures=seenfigs,abstract_origin=r['origin'],pdf=link,in_records=int(exists),new_rule=int(k in ruled),abstract=r['abstract'],extra_caption=r.get('extra',''))
        for j,c in enumerate(r['caps'],1):item['caption_'+str(j)]=c[1]
        rows.append(item)
        if i in (150,344):
            num,heading={150:('3','4.2. The SRL4Humanoid Framework'),344:('2','4.3. Mapping, Projection and Render Module')}[i]
            issues.append(dict(item,figure=k+'-'+num,issue='缩略图上方夹带小节标题 '+heading))
    write('review.tsv',fields,rows)
    write('boundary.tsv',fields,[r for r in rows if r['decision']=='uncertain'])
    write('omit.tsv',fields[:6],[r for r in rows if r['decision']=='omit' and r['in_records'] and not r['new_rule']])
    write('quality.tsv','id figure title decision issue source pdf'.split(),issues)
    print(Counter(r['decision'] for r in rows))
    print('published',Counter(r['year'] for r in rows))
    print('venues',Counter(r['venue'] for r in rows))
    print('abstract',sum(bool(r['abstract']) for r in rows),'captions',sum(bool(r.get('caption_1')) for r in rows),'seen',len(viewed),sum(len(s.split(',')) for s in viewed.values()))
    print('missing or ruled',[r['id']for r in rows if not r['in_records'] or r['new_rule']])
    print('omitted',[(r['sample_no'],r['id'],r['venue'])for r in rows if r['decision']=='omit'])
    print('boundary',[(r['sample_no'],r['venue'])for r in rows if r['decision']=='uncertain'])
    print('size',sum(p.stat().st_size for p in B.iterdir()))
if __name__=='__main__':assemble()
