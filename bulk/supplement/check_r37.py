import collections
import gzip
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path
from urllib.parse import unquote

from PIL import Image

ROOT=Path(__file__).resolve().parent
BULK=ROOT.parent
DATA=BULK.parent/'data'
STAGE=BULK/'pack-stage/library'
INDEX=BULK/'pack-index'
TAIL_PIN='1078f5ce994fee9777939e8e4c9270b0318033c3ab82f00124131d72055f9cd4'
MISSING='embedded mismatch Conference,Source,PDF,Figure,Page,Title,Caption'
OCR='embedded mismatch Caption'
CHECKED={
    '06b8d05cb608':('1a55f06e2b063947a6e2cf4460ba2d26f40404f83a036f0b7c589d2c32edbdf9',815),
    '40de2847a874':('fd70cb3dbfacfd7ca577719d707ca613fe71528099651c676f382333ec953234',703),
    '6e34b9378250':('706a3a79ac55b0fa2539c5b96790dddefdf2be0af659315ee6aca074996f91bb',843),
    '8d178d114f92':('554e445865580d6aca315b441ff4563b5698f42882f208bb9005e732be1979b7',421),
    'be0f9c5a524e':('dfcd39119f41d6372b0bd78af002b49ad90f0b0e037acddd8afaaada46c69890',782),
}

def lines(p):
    with p.open(encoding='utf8') as fp:
        for line in fp:
            if line.endswith('\n'):
                yield json.loads(line)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def verify(r,pid,paper,geo,event,directory,blob):
    k=r['sha256']
    pin,edge=CHECKED[k[:12]]
    if digest(blob)!=k or digest(json.dumps([pid,r,geo],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())!=pin:
        raise ValueError('reviewed_image_or_record_changed')
    if any(r[name]!=paper[name] for name in ('title','authors','source','venue','year')) or r['source']!=r['img_paper']:
        raise ValueError('source_mismatch')
    if r['img_pdf'] not in [paper.get('pdf'),paper.get('official'),*paper.get('links',[]),*paper.get('alternates',[])]:
        raise ValueError('pdf_mismatch')
    if not re.fullmatch(r'[a-f0-9]{64}',geo['pdf_sha256']) or geo.get('caption_merge_uncertain') or r['risk']:
        raise ValueError('caption_risk')
    if any(str(geo[name])!=str(r[name])for name in ('number','page','dataset_id')):
        raise ValueError('geometry_identity')
    member='gallery/images/'+unquote(r['image_url'].split('/images/',1)[1])
    info=directory[member]
    if info.file_size!=len(blob) or info.CRC!=zipfile.crc32(blob) or event['pack']!=1:
        raise ValueError('zip_directory')
    with Image.open(io.BytesIO(blob))as im:
        if im.format!='PNG' or im.width*im.height>35000000 or min(im.size)<75:
            raise ValueError('png_dimensions')
        im.verify()
    with Image.open(io.BytesIO(blob))as im:
        im.load()
        _,top,_,bottom=geo['crop_bbox']
        if round((geo['bbox'][1]-top)*im.height/(bottom-top))!=edge:
            raise ValueError('caption_position')
        if k.startswith('6e34b9378250'):
            expected={'Title':r['title'],'Conference':r['venue']+str(r['year']),'Source':r['img_paper'],'PDF':r['img_pdf'],'Figure':str(r['number']),'Page':str(r['page'])}
            if event['error']!=OCR or any(im.text.get(k)!=v for k,v in expected.items()) or 'RapidOCR' not in im.text.get('CaptionSource',''):
                raise ValueError('ocr_identity')
            basis='printed_caption_over_old_ocr'
        else:
            if event['error']!=MISSING or im.text or set(im.info)!={'dpi'}:
                raise ValueError('unexpected_embedded_text')
            basis='printed_caption_missing_text_chunks'
    result=dict(r,pid=pid,caption_y=edge,review_basis=basis)
    result.update({k:geo[k]for k in ('bbox','crop_bbox','font_size','pdf_sha256','caption_merge_uncertain')})
    return result

def audit():
    events=list(lines(STAGE/'progress.jsonl'))
    rejected={e['sha256']:e for e in events if e.get('event')=='reject'}
    done={e['sha256']for e in events if e.get('event')=='done'}
    pids={k:pid for pid,kind,k in lines(DATA/'art-plan.jsonl')if kind=='r37' and k in rejected}
    wanted=set(pids.values())
    papers={r['id']:r for r in lines(DATA/'candidates.jsonl')if r['id'] in wanted}
    with gzip.open(BULK/'r37_matches.jsonl.gz','rt',encoding='utf8')as fp:
        rows={r['sha256']:r for r in map(json.loads,fp)if r['sha256']in rejected}
    coords={}
    for f in STAGE.glob('meta-*.json.gz'):
        with gzip.open(f,'rt',encoding='utf8')as fp:
            coords.update({k:v for k,v in json.load(fp).items()if k in rejected})
    index=(INDEX/'directories.json').read_bytes()
    tail=(INDEX/'001.tail').read_bytes()
    if digest(index)!=TAIL_PIN or digest(tail)!=json.loads(index)['1']['digest']:
        raise ValueError('untrusted cached directory')
    with zipfile.ZipFile(io.BytesIO(tail))as z:
        directory={f.filename:f for f in z.infolist()}
    for k,e in rejected.items():
        r=rows.get(k,{})
        pid=pids.get(k,'')
        status=dict(sha256=k,pid=pid,pack=e['pack'],error=e['error'],title=r.get('title'),number=r.get('number'),source=r.get('source'))
        payload=None
        raw=None
        if k in done:
            decision='already_done'
        elif k.startswith('5e4c864fe593'):
            decision='hold_top_caption_and_symbol_conflict'
        elif k[:12] not in CHECKED:
            decision='hold_unreviewed'
        else:
            try:
                raw=(ROOT/f'reject-{k[:12]}.png').read_bytes()
                checked=verify(r,pid,papers[pid],coords[k],e,directory,raw)
                fid=pid+'-'+str(r['number'])
                paper_path=DATA/'records'/(pid+'.json')
                previous=json.loads(paper_path.read_bytes()).get('figures',[])if paper_path.exists() else []
                if (DATA/'art'/pid[1:3]/(fid+'.json')).exists() or any(f['id']==fid for f in previous):
                    decision='already_present'
                else:
                    decision='reviewed'
                    payload=checked
                    status.update(basis=checked['review_basis'],caption_y=checked['caption_y'],existing_paper=bool(previous))
            except (KeyError,OSError,ValueError,SyntaxError,IndexError) as exc:
                decision='hold_'+str(exc)[:95]
        yield dict(status,decision=decision),payload,raw

def recoverable():
    for status,row,blob in audit():
        if status['decision']=='reviewed':
            yield row,blob

if __name__=='__main__':
    outcomes=[status for status,row,blob in audit()]
    print(json.dumps({'rejected':len(outcomes),'errors':collections.Counter(r['error'] for r in outcomes),'decisions':collections.Counter(r['decision']for r in outcomes),'cases':outcomes},ensure_ascii=False,indent=1))
