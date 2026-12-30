import argparse
import collections
import io
import json
import re
from pathlib import Path

from join import ROOT, db, credit, match, norm, rows, save
from read_public import AN, grab

PARQUET = 'https://huggingface.co/datasets/ghzlmc/DiagramBank-Anon/resolve/8484f2b7102d18e0f9281565c1bcf3bd018ab209/default/train/0000.parquet'
SIZE = 117014305
PACKS = {p['path']:p for p in json.loads((ROOT/'db_data.json').read_bytes())}
FIELDS = ['venue','year','title','decision','authors','url','platform_id','figure_path','figure_number','figure_caption']
SUPPORTED = {
    ('ICLR',2024): 'The Twelfth International Conference on Learning Representations',
    ('ICLR',2025): 'The Thirteenth International Conference on Learning Representations',
    ('ICML',2024): 'Forty-first International Conference on Machine Learning',
    ('ICML',2025): 'Forty-second International Conference on Machine Learning',
    ('NeurIPS',2024): 'The Thirty-eighth Annual Conference on Neural Information Processing Systems',
    ('NeurIPS',2025): 'The Thirty-ninth Annual Conference on Neural Information Processing Systems',
}
ESCAPES = {
    'textbackslash': '\\', 'textasciicircum': '^', 'textemdash': '—', 'textendash': '–',
    'textquoteright': '’', 'textquoteleft': '‘', 'textquotedblleft': '“', 'textquotedblright': '”',
    'textthreesuperior': '³', 'texttwosuperior': '²', 'textonesuperior': '¹', 'textasciitilde': '~',
    'nobreakdash':'', 'textregistered':'®', 'textdegree': '°', 'texttimes': '×', 'textellipsis':'…'
}

def citation(r):
    fields = dict(re.findall(r'^([a-z]+)=\{(.*)\},?\s*$', r.get('bibtex') or '', re.M))
    parts = (r['figure_path'] or '').split('/')
    if len(parts)!=7 or not parts[3].isdigit():
        return 'invalid_path'
    venue = parts[1]
    year = int(parts[3])
    if (venue,year) not in SUPPORTED:
        return 'excluded'
    if fields.get('year')!=str(year) or fields.get('booktitle')!=SUPPORTED[(venue,year)] or fields.get('url')!=r['url']:
        return 'citation_source'
    title = re.sub(r'\\([a-zA-Z]+)',lambda m:ESCAPES.get(m[1],m[0]),fields.get('title',''))
    if not title:
        return 'citation_title'
    if 'title' in r and (r['year']!=year or r['venue']!=venue):
        return 'citation_inconsistent'
    r['title_basis']='metadata' if 'title' in r else 'bibtex'
    r['other_title']=title if 'title' in r and norm(title)!=norm(r['title']) else ''
    r.update(venue=venue,year=year,title=r.get('title',title))
    return 'verified'

class Projected(io.RawIOBase):
    def __init__(self,parts):
        self.parts = parts
        self.pos = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self,off,whence=0):
        self.pos = (0,self.pos,SIZE)[whence] + off
        return self.pos

    def read(self,n=-1):
        off = self.pos
        for pos,data in self.parts.items():
            if pos<=off and off+n<=pos+len(data):
                self.pos += n
                return data[off-pos:off-pos+n]
        raise ValueError((off,n))

def metadata(groups=(), audit=None):
    import pyarrow.parquet as pq
    tail = (ROOT/'db3.prev').read_bytes() + (ROOT/'db3.tail').read_bytes()
    m = pq.read_metadata(io.BytesIO(tail))
    if (m.num_rows, m.num_row_groups)!=(57100,74):
        raise ValueError('unexpected metadata')
    for j in [*range(65),66]:
        group = m.row_group(j)
        spans = [((0,18),f'group{j}.part')] if (ROOT/f'group{j}.part').exists() else [((9,18),f'group{j}.cap')]
        if (ROOT/f'group{j}.head').exists() and spans[0][0][0]==9:
            spans.insert(0,((0,3),f'group{j}.head'))
        if j not in groups and not all((ROOT/key).is_file() for span,key in spans):
            continue
        parts = {SIZE-len(tail):tail}
        for (i,k),key in spans:
            a = group.column(i)
            z = group.column(k)
            start = a.dictionary_page_offset or a.data_page_offset
            end = (z.dictionary_page_offset or z.data_page_offset) + z.total_compressed_size
            parts[start] = grab(key, PARQUET, start=start, end=end)
        pf = pq.ParquetFile(Projected(parts),metadata=m,pre_buffer=False)
        columns = (FIELDS if spans[0][0][0]==0 else FIELDS[3:])+['bibtex']
        for record in pf.read_row_group(j,columns,use_threads=False).to_pylist():
            verified = citation(record)
            if audit is not None:
                audit[verified]+=1
            if verified=='verified':
                record['group']=j
                yield record

def catalog(base,groups=(),audit=None):
    output = {}
    conflicts = set()
    counter = collections.Counter() if audit is None else audit
    for r in metadata(groups,counter):
        counter['scan'] += 1
        y = r['year']
        v = r['venue']
        if y not in (2024,2025) or v not in ('ICML','NeurIPS','ICLR'):
            continue
        paper = match(base,v,y,r['title'],r['authors'])
        if not paper:
            continue
        if r['other_title']:
            alternate = match(base,v,y,r['other_title'],r['authors'])
            if alternate and alternate['id']!=paper['id']:
                counter['bibtex_conflict']+=1
                continue
            counter['bibtex_revision']+=1
        uid = r['platform_id']
        path = r['figure_path']
        fn = r['figure_number']
        if not re.fullmatch(r'[1-9]\d{0,2}',fn or ''):
            counter['non_numeric'] += 1
            continue
        prefix = 'OpenReview/'+v+'/figures/'+str(y)+'/'
        pieces = path.split('/')
        if len(pieces)!=7 or not re.fullmatch(r'[a-zA-Z0-9_-]{8,20}',uid) or r['url']!='https://openreview.net/forum?id='+uid:
            counter['source'] += 1
            continue
        section = pieces[-3]
        if path!=prefix+section+'/'+uid+'/Figure'+fn+'.png' or not re.fullmatch(r'(accept|icml_'+str(y)+r')_(poster|spotlight|spotlightposter|oral)',section):
            counter['path'] += 1
            continue
        if norm(r['decision']) != norm(section):
            counter['decision'] += 1
            continue
        archive = f'data/{v}_{y}_{section}.tar.gz'
        if archive not in PACKS or not paper['source'].startswith(('https://proceedings.neurips.cc/','https://proceedings.iclr.cc/','https://proceedings.mlr.press/','https://openreview.net/')):
            counter['archive_or_venue'] += 1
            continue
        if paper['source'].startswith('https://openreview.net/') and paper['source']!=r['url']:
            counter['openreview_mismatch'] += 1
            continue
        caption = (r.get('figure_caption') or '').strip()
        if len(caption)<30 or not re.match(r'^(?:Figure|Fig[.]?)\s*'+fn+r'(?:[.:](?!\d)|\s|$)',caption,re.I):
            counter['caption'] += 1
            continue
        item = dict(**credit(paper),number=int(fn),caption=caption,img_paper=r['url'],img_pdf='https://openreview.net/pdf?id='+uid,dataset='ghzlmc/DiagramBank-Anon',dataset_id=uid,member=path,image_url=AN+archive,archive=archive,archive_size=PACKS[archive]['size'],archive_sha256=PACKS[archive]['lfs']['oid'])
        item.update(metadata_group=r['group'],title_basis=r['title_basis'])
        if r['other_title']:
            item['bibtex_title']=r['other_title']
        key = (paper['id'],int(fn))
        if key in output and output[key]!=item:
            conflicts.add(key)
        output[key]=item
    counter['conflicting_source'] = len(conflicts)
    print('diagram source',dict(counter))
    return [r for k,r in output.items() if k not in conflicts]

def read_archive(file, callback, selection=None):
    from db_stream import run
    path = Path(file)
    if selection is None:
        source = ROOT/'diagram_queue.jsonl'
        selection = rows(source if source.exists() else ROOT/'diagram_extra.jsonl')
    return run(callback,path.name,selection=selection,source=path)['pending']

if __name__=='__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--groups', nargs='+',type=int,choices=[*range(65),66],default=[])
    args = ap.parse_args()
    selected = catalog(db(),args.groups)
    save('diagram_extra',selected)
    stats = collections.Counter(r['archive'] for r in selected)
    print('archive name, figures, bytes')
    for key,n in sorted(stats.items(), key=lambda x:PACKS[x[0]]['size']):
        print(key,n,PACKS[key]['size'])
