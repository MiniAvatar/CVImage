from pathlib import Path
import os,subprocess,datetime,json,time
from lxml import html
from urllib.parse import urljoin

V=Path(__file__).resolve().parent
entries=[
 ('difflle','https://ysz2022.github.io/','DiffLLE'),
 ('i2d','https://ferjad.github.io/','I2DFormer'),
 ('eth','https://www.research-collection.ethz.ch/entities/publication/1ee41502-3e0e-4b09-954e-7d8e958f3d88','Document Summary Attention'),
 ('author125','https://chengwei-zheng.github.io/','EditableNeRF'),
 ('author53','https://liuxinyv.github.io/HiPrompt/','HiPrompt'),
 ('sp121','https://link.springer.com/article/10.1007/s11263-025-02531-2','Six-Point Method'),
 ('sp55','https://link.springer.com/article/10.1007/s11263-024-02053-3','I2DFormer'),
 ('sp67','https://link.springer.com/article/10.1007/s11263-024-02292-4','DiffLLE'),
 ('author121','https://guanbanglei.github.io/','Six-Point Method'),
 ('author260','https://pages.cs.wisc.edu/~sharonli/publications.html','Are Vision Transformers Robust to Spurious Correlations')
]
out=V/'landing.jsonl'
for key,url,term in entries:
    if out.exists():
        if any(json.loads(z)['key']==key for z in out.read_text('utf8').splitlines()):continue
        time.sleep(max(0,7-(time.time()-out.stat().st_mtime)))
    cmd=['curl.exe' if os.name=='nt' else 'curl','--disable','--silent','--show-error','--fail','--proto','=https','--compressed','--max-time','24','--connect-timeout','12','--max-filesize','720000','--limit-rate','102K','-H','Accept: text/html','-A','CVImage/1.0 (paper version metadata)',url]
    res=subprocess.run(cmd,capture_output=True)
    rec=dict(key=key,url=url,status=res.returncode,retrieved=datetime.datetime.now(datetime.timezone.utc).isoformat(),anchors=[])
    if res.returncode:
        rec['error']=res.stderr.decode('utf8',errors='replace')[:120]
    elif b'html'in res.stdout[:1500].lower():
        page=html.fromstring(res.stdout.decode('utf8','replace'))
        if key.startswith('sp'):
            rec['metadata']={i.get('name'):i.get('content')for i in page.xpath('//meta[@name and @content]')if i.get('name','')in('citation_pdf_url','citation_title','citation_doi','citation_date','dc.rights','dc.identifier','prism.doi')}
            rec['access']='open access' in ' '.join(page.itertext()).lower()
        for a in page.xpath('//a[@href]'):
            label=' '.join(a.text_content().split())
            href=a.get('href','')
            if any(term.lower() in tag.text_content().lower()and len(tag.text_content())<1300 for tag in a.iterancestors())or term.lower()in label.lower() or key=='eth'and ('bitstream'in href or '.pdf'in href)or key.startswith('sp')and 'download pdf'in label.lower()or key=='author53'and ('arxiv'in href or '.pdf'in href):
                rec['anchors'].append((label[:130],urljoin(url,href)[:350]))
        if key in ('author125','author121','author260'):
            rec['rows']=[' '.join(el.text_content().split())[:470]for el in page.xpath('//div|//li|//article|//table//tr')if term in el.text_content()and len(el.text_content())<520][:4]
        rec['anchors']=rec['anchors'][:12]
    print(key,rec['status'],rec['anchors'][:7],rec.get('error',''),flush=True)
    with out.open('a',encoding='utf8')as f:f.write(json.dumps(rec,ensure_ascii=False)+'\n')
