from audit import *
def patch():
    rows0=tab(B/'cvf.tsv')
    for r in rows0:
        if r['title'].startswith(('FVBench:', 'Evaluating Generative Models via One-Dimensional')):
            r.update(matched='',matches='0',ratio='0',current='',current_source='')
    save('cvf.tsv','id venue year title source pdf matched matches ratio current current_source',rows0)
    refs={'c7776b7bd09a2':'DBLP 标题夹有作者关于 DAViD 名称含义的脚注，CVF 与会方活动采用短题名。','cdf1fd8ad734f':'VGGT-Ω 与 VGGT-ohm 有相同图源页和十位同名作者。','c6e86978a137a':'DBLP 题名结尾 Anythi 缺少 ng，CVF 和会方活动均为 Anything。'}
    docs=candidates()
    candidates_byid={r['matched']:r for r in rows0 if r['matched']in refs}
    correction=[]
    events={key(r):r for filename in ('events.jsonl','unlisted.jsonl')for r in rows(M/filename)}
    for h in rows(S.parent/'bulk'/'cvf_hints.jsonl'):
        for k,prefix in [('c7776b7bd09a2','DAViD: Data-efficient'),('cdf1fd8ad734f','VGGT-ohm'),('c6e86978a137a','YOLOE: Real-Time Seeing Anything')]:
            if not h['title'].startswith(prefix):continue
            d=docs[k];ev=events.get(key(h),{})
            correction.append(dict(id=k,venue=d['venue'],year=d['year'],title=d['title'],display_title=h['title']if k!='cdf1fd8ad734f'else d['title'],alias=h['title'],source=h['source'],pdf=h['pdf'],official=ev.get('source',''),matches=len(names(h)&names(d)),evidence=refs[k]))
    save('aliases.tsv','id venue year title display_title alias source pdf official matches evidence',correction)
    print([(x['id'],x['display_title'],x['matches'],x['official'])for x in correction])
    print('sources for empty pdf',Counter((r['venue'],r['year'],bool(r.get('links')))for k,r in docs.items()if not r.get('pdf') and r['venue']in ('CVPR','ICCV','NeurIPS') and k not in skipped_set))
if __name__=='__main__':
    skipped_set=skipped()
    patch()
