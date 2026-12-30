import re
from lxml import html
from urllib.parse import urljoin
from fetch_metadata import MEETINGS
from ingest import BASE, base, clean, norm

NAMES={'sc':'SC','atc':'ATC','ccs':'CCS','ase':'ASE','mobicom':'MobiCom','rtss':'RTSS','focs':'FOCS'}
NAMES.update(micro='MICRO',issta='ISSTA',oopsla='OOPSLA')
def authors(raw):
    value=clean(raw)
    value=re.sub(r'^Authors?\s*:\s*','',value,flags=re.I)
    for n in range(4):
        value=re.sub(r'\s*\([^()]+\)','',value)
    value=re.sub(r'\s*[,;]?\s+and\s+',', ',value)
    value=re.sub(r'[\s,;]*[,;][\s,;]*',', ',value)
    return value.strip(' ,;')

def documents(code,tree,url):
    venue=NAMES[code]
    def item(title,names,source=url,doi='',track='Accepted papers',pdf=''):
        title=clean(title).strip(' *')
        if not isinstance(names,list):
            names=authors(names)
        p=base(title,venue,2026,names,source,pdf,doi,url,track)
        if pdf.startswith('https://arxiv.org/pdf/'):
            p.update(arxiv=pdf.rsplit('/',1)[1],arxiv_evidence='conference program')
        return p
    if code=='atc':
        for n in tree.xpath('//li[strong][em][normalize-space(preceding::h3[1])="All Accepted Papers"]'):
            yield item(n.find('strong').text_content(),n.find('em').text_content())
    if code=='sc':
        for n in tree.xpath('//li[a/span[@class="var-sub_title"]]'):
            yield item(n.find('a').text_content(),n.find('i').text_content(),urljoin(url,n.find('a').get('href')),track='Technical Papers')
    if code=='mobicom':
        for n in tree.xpath('//li[b][div[@class="pauthors"]]'):
            yield item(n.find('b').text_content(),n.find('div').text_content())
    if code=='ccs':
        for n in tree.xpath('//tr[count(td)=2]'):
            parts=[clean(u)for u in n[1].itertext() if clean(u)]
            yield item(n[0].text_content(),'; '.join(parts))
    if code=='focs':
        for n in tree.xpath('//td[span[@class="paper-title"]][span[@class="paper-authors"]]'):
            yield item(n[0].text_content(),n[1].text_content())
    if code=='micro':
        for n in tree.xpath('//div[@class="paper"]'):
            session=clean(n.xpath('preceding::h4[1]')[0].text_content())
            if not re.match(r'^Session [1-9][A-D]:',session):
                continue
            title=n.xpath('./div[@class="paper-title"]')[0].text_content()
            names=n.xpath('./div[@class="paper-authors"]')[0].text_content()
            yield item(title,names,track=session)
    if code in {'ase','oopsla','issta'}:
        for n in tree.xpath('//tr[.//div[@class="prog-track"]][.//div[@class="performers"]]'):
            track=clean(n.xpath('.//div[@class="prog-track"]')[0].text_content())
            if track.lower()!=('oopsla' if code=='oopsla' else 'research papers'):
                continue
            link=next((u for u in n.xpath('.//a/@href') if re.fullmatch(r'https://doi.org/10\.1145/(?:3832783\.)?\d+',u)),'')
            heading=n.xpath('.//a[@data-event-modal]')
            if not heading:
                continue
            title=clean(' '.join(heading[0].xpath('./text()')))
            if re.search(r'(?i)\b(?:welcome|opening remarks|closing remarks|panel discussion|keynote|session chair|workshop|conference report|withdrawn|retracted)\b',title):
                continue
            names=[a.text_content()for a in n.xpath('.//div[@class="performers"]//a[contains(@href,"/profile/")]')]
            pdf=''
            for other in n.xpath('.//a/@href'):
                ax=re.fullmatch(r'https://(?:doi\.org/10\.48550/arxiv\.|arxiv\.org/(?:abs|pdf)/)(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?',other,re.I)
                if ax:
                    pdf='https://arxiv.org/pdf/'+ax[1]
            p=item(title,names,link or url,link[16:],track,pdf)
            p.update(paper_id=heading[0].get('data-event-modal'))
            yield p
    if code=='rtss':
        for n in tree.xpath('//li[@class="mb-2 ps-3"]'):
            session=clean(n.xpath('preceding::h5[1]')[0].text_content())
            if not re.match(r'^(?:Session \d[A-B]:|Outstanding Papers)',session):
                continue
            names=n.xpath('./small[contains(@class,"text-muted")]')
            if not names:
                continue
            yield item(' '.join(n.xpath('./text()')),names[-1].text_content(),track=session)

def annual():
    seen=set()
    for code,url in MEETINGS.items():
        path=BASE/'public'/(code+'-2026.html')
        if not path.is_file():
            continue
        for p in documents(code,html.fromstring(path.read_text('utf8')),url):
            key=(code,norm(p['title']))
            if key in seen or not p['authors'] or not p['title'] or not p['source']:
                continue
            seen.add(key)
            yield p
