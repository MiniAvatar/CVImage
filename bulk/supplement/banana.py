import io
import json
import re
import struct
import zipfile
import zlib

from join import ROOT, db, credit, norm, rows, save
from read_public import PB,grab

SIZE = 265846711
URL = PB+'PaperBananaBench.zip'
FOLDER = 'PaperBananaBench/diagram/'
TAIL = (ROOT/'pb.tail').read_bytes()
INDEX = zipfile.ZipFile(io.BytesIO(TAIL))

def info(filename):
    member = INDEX.getinfo(FOLDER+filename)
    if member.is_dir() or member.flag_bits&1 or member.file_size>12000000 or member.compress_size>4500000:
        raise ValueError('unsupported ZIP member')
    return member,member.header_offset+SIZE-len(TAIL)

def extract(member,blob):
    n,x = struct.unpack_from('<HH',blob,26)
    encoded = blob[30:30+n].decode('utf8' if member.flag_bits&2048 else 'cp437')
    if encoded!=member.filename or blob[:4]!=b'PK\x03\x04':
        raise ValueError('ZIP filename')
    raw = blob[30+n+x:30+n+x+member.compress_size]
    if member.compress_type==zipfile.ZIP_DEFLATED:
        raw=zlib.decompressobj(-15).decompress(raw, member.file_size+1)
    elif member.compress_type!=zipfile.ZIP_STORED:
        raise ValueError('ZIP compression')
    if len(raw)!=member.file_size or zlib.crc32(raw)!=member.CRC:
        raise ValueError('ZIP CRC')
    return raw

def cap(s):
    return norm(re.sub(r'\\[a-zA-Z]+','',s))

def parse(name):
    mem,offset = info(name+'.json')
    path = ROOT/('pb.'+name+'.bin')
    if path.is_file():
        yield from json.loads(extract(mem,path.read_bytes()))

def select(base):
    verified = {(norm(r['title']),r['number']):r for r in rows(ROOT/'diagram_extra.jsonl') if r['venue']=='NeurIPS' and r['year']==2025}
    matched,pending=[],[]
    for r in [*parse('test'),*parse('ref')]:
        props = r['additional_info']
        title = props['file_name'].removesuffix('.pdf')
        paper = base.get(('neurips',2025,norm(title)))
        if not paper:
            continue
        caption = r['visual_intent'].strip()
        f = re.match(r'^(?:Figure|Fig[.]?)\s*([1-9]\d{0,2})[.:\s]',caption,re.I)
        num = int(f[1]) if f else None
        peer = verified.get((norm(title),num))
        if not peer or peer['pid']!=paper['id'] or cap(peer['caption'])!=cap(caption):
            pending.append(dict(**credit(paper),dataset_id=r['id'],reason='missing_independent_credit' if not peer else 'caption_diff'))
            continue
        if not re.fullmatch(r'images/[^/\\]+[.]jpg',r['path_to_gt_image']):
            continue
        mem,off = info(r['path_to_gt_image'])
        d = dict(**credit(paper),dataset_id=r['id'],dataset='dwzhu/PaperBananaBench', number=num, caption=caption, reported_page=props['diagram_page_num'],img_paper=peer['img_paper'],img_pdf=peer['img_pdf'],verified_via=peer['member'],image_url=URL,member=mem.filename,offset=off,compressed_bytes=mem.compress_size,crc32=mem.CRC)
        if r['id']=='test_1':
            d['risk']=['edge_text']
        matched.append(d)
    save('banana_extra',matched)
    save('banana_pending',pending)

def read_one(row):
    from PIL import Image
    key = row['dataset_id']
    if not re.fullmatch('(test|ref)_[0-9]+',key):
        raise ValueError('invalid key')
    mem,off = info(row['member'].removeprefix(FOLDER))
    if row['offset']!=off or mem.CRC!=row['crc32'] or mem.compress_size!=row['compressed_bytes']:
        raise ValueError('ZIP metadata')
    if key=='test_1' and (ROOT/'pb_one.part').is_file():
        blob=(ROOT/'pb_one.part').read_bytes()
    else:
        blob=grab('image_'+key+'.part',URL,start=off,end=min(SIZE,off+mem.compress_size+512))
    raw = extract(mem,blob)
    with Image.open(io.BytesIO(raw))as im:
        if im.format!='JPEG' or im.width*im.height>35000000 or im.width<230 or im.height<75:
            raise ValueError('size or format')
        im.verify()
    return raw

if __name__=='__main__':
    select(db())
