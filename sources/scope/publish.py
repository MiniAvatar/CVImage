import csv
from collections import Counter
import json
import re
from probe import A, BASE, D, HERE, P, recent, lines
from judgments import ADDITIONAL, CONFIRMED, CORRECT, EARLY, HOLD, OMIT

def save(file,rows):
    path=HERE/file
    if not rows:
        raise ValueError(file)
    with path.open('w',encoding='utf8',newline='')as f:
        out=csv.DictWriter(f,list(rows[0]),delimiter='\t',lineterminator='\n')
        out.writeheader()
        out.writerows(rows)
    with path.open(encoding='utf8')as f:
        check=list(csv.DictReader(f,delimiter='\t'))
    if len(check)!=len(rows)or len({x['id']for x in check})!=len(check)or any(None in x or not x['source'].startswith('https://')for x in check):
        raise ValueError(file)
    print(file,len(rows),dict(Counter(x['decision']for x in check)),dict(Counter(x['in_records']for x in check)))

def row(p,decision,reason,tasks='',alt='',key='',group='',level='',sampled=''):
    pid=p['id']
    return dict(id=pid,decision=decision,tasks=tasks,evidence=reason,source=p['source'],additional_source=alt,venue=p['venue'],year=p['year'],title=p['title'],current_tasks=','.join(p.get('tasks',[])),evidence_type=level,in_records=int((D/'records'/(pid+'.json')).is_file()),at_sampling=sampled,sample=key,topic=group)

def main():
    frozen={r['arxiv']:r for r in lines(BASE/'early/checks.jsonl')}
    skip={r.split('\t',1)[0]for f in ('relevance.tsv','papers.tsv')for r in (D/f).read_text('utf-8-sig').splitlines()}
    early=[]
    for k,(decision,tasks,reason)in EARLY.items():
        t=frozen[k]
        p=P[t['id']]
        alt=t['source'].replace('/abs/','/html/')
        if k=='2612.41799':
            alt=t['source']
        item=row(p,decision,reason,tasks,alt,level='existing_review'if k=='2612.41799'else 'arxiv_html')
        item.update(pdf=t['pdf'],version=t['version'],in_prior_review=int(p['id']in skip))
        early.append(item)
    save('early_vision.tsv',early)
    selection=list(csv.reader((HERE/'preselect.tsv').open(encoding='utf8'),delimiter='\t'))
    extra=recent()
    reviewed=[]
    skipped=[]
    if (set(OMIT)&set(HOLD))or (set(CORRECT)&set(HOLD))or (set(OMIT)&set(CORRECT))or (set(CONFIRMED)&(set(OMIT)|set(CORRECT)|set(HOLD))):
        raise ValueError('Conflicting decisions')
    for i,p in A.items():
        if p['id']in skip:
            skipped.append((i,p['id']))
            continue
        if p['year']not in (2024,2025,2026)or p['venue']in ('CVPR','ICCV','IJCV','TPAMI','TIP'):
            raise ValueError(i)
        alt=ADDITIONAL.get(i,'')
        if not alt and i in extra:
            z=extra[i]
            alt='https://arxiv.org/abs/'+z['arxiv']+'v'+str(z['version'])
        tasks=''
        if i in OMIT:
            decision,reason='omit',OMIT[i]
        elif i in HOLD:
            decision,reason='hold',HOLD[i]
        elif i in CORRECT:
            decision='tasks'
            tasks,reason=CORRECT[i]
        elif i in CONFIRMED:
            decision,reason='keep',CONFIRMED[i]
        else:
            decision,reason='screened',''
        _,pid,group,local=selection[i-1]
        if p['id']!=pid:
            raise ValueError(pid)
        if decision=='screened':
            level='title_screen'
        elif i in (5,70,71):
            level='viewed_figure_and_text'
        elif i in (137,139,140,154,185,191):
            level='indexed_paper_excerpt'
        elif i==205:
            level='secondary_abstract'
        elif alt and '/html/'in alt:
            level='arxiv_html'
        elif alt and i in extra:
            level='arxiv_abstract'
        elif i in (7,115,134,138,174,196,198,217):
            level='public_article'
        elif local=='1'and '图'in reason:
            level='caption_title'
        else:
            level='abstract_title' if p.get('abstract')else 'title'
        reviewed.append(row(p,decision,reason,tasks,alt,i,group,level,local))
    print('Skipped since sample',skipped)
    save('sample.tsv',reviewed)
    actionable=[r for r in reviewed if r['decision']in ('omit','hold','tasks')]
    actionable.sort(key=lambda r:(-r['in_records'],('omit','hold','tasks').index(r['decision']),r['sample']))
    save('review.tsv',actionable)
    print('By record status',Counter((r['decision'],r['in_records'])for r in reviewed))
    print('By evidence',Counter(r['evidence_type']for r in actionable))
    print('sample snapshot',Counter(r['at_sampling']for r in reviewed))
    print('flagged in records',[(r['id'],r['title'][:30])for r in actionable if r['in_records']and r['decision']!='tasks'])
    print('unexpected weak',[(r['sample'],r['title'][:30])for r in actionable if r['evidence_type']=='title'])
    print('unchanged',[(r['sample'],r['title'][:30])for r in actionable if r['current_tasks']==r['tasks']])
    print('early',[(r['id'],r['decision'],r['in_prior_review'])for r in early])
    if 21 in [r['sample']for r in reviewed]:
        p=A[21]
        local=json.loads((D/'records'/(p['id']+'.json')).read_text(encoding='utf8'))
        rows=[]
        for f in local['figures']:
            if 'Historical locations and number of accepted' in f['cap']:
                q=row(p,'correct_caption','已目视核对本地缩略图。图中有通用与独立子空间、两种学习器和再校准机制，和作者图 1 相符。ICML 会址与录用量是无关的模板图注，保留图片，更正说明。',alt=ADDITIONAL[21],key=21,level='viewed_figure_and_text')
                q.update(figure=f['id'],caption=f['cap'],suggested_caption='Figure 1. LoDA learns in separate general and isolated subspaces, then recalibrates the two updates to preserve performance on earlier tasks while learning the new task.',suggested_category='方法主图')
                rows.append(q)
        if rows:
            save('figure_check.tsv',rows)

if __name__=='__main__':
    main()
