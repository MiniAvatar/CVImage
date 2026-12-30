import argparse
import collections
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import time
import unicodedata
import zipfile
from pathlib import Path
from urllib.parse import unquote

from PIL import Image

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / 'pack-index'
STAGING = ROOT / 'pack-stage'
REV = '9be8f962efc26a069cb19ae6d7563e08e82bf61b'
BASE = f'https://huggingface.co/datasets/CIawevy/paper-figure-library/resolve/{REV}/'
RELEASE = BASE + 'releases/r37-v1/'
PIN = '2e2a313d982868855317e548cbc6bffbe6c85d662e02796c560d25a36262abba'
TAIL_PIN = '1078f5ce994fee9777939e8e4c9270b0318033c3ab82f00124131d72055f9cd4'
MIB = 1024 ** 2
TAIL = 256 * 1024
CURL = 'curl.exe' if os.name == 'nt' else 'curl'
_next = 0.0

def sha(path):
    with path.open('rb') as fp:
        digest = hashlib.sha256()
        for block in iter(lambda: fp.read(MIB), b''):
            digest.update(block)
        return digest.hexdigest()

def packages():
    manifest = INDEX / 'release.json'
    if sha(manifest) != PIN:
        raise ValueError('release index checksum mismatch')
    spec = json.loads(manifest.read_bytes())
    result = {}
    for i in range(1,15):
        name = f'gallery-r37-images-{i:03d}.zip'
        item = next(p for p in spec['packages'] if p['path'] == name)
        result[i] = dict(item, url=RELEASE+name, number=i)
    return result

def transfer(item, start, stop, dst, rate='2M', attempts=3):
    global _next
    if not 0 <= start < stop <= item['bytes'] or not re.fullmatch(r'[1-9][0-9]*[kKmM]?',str(rate)):
        raise ValueError((start,stop,rate))
    partial = dst.with_suffix(dst.suffix+'.part')
    scratch = dst.with_suffix(dst.suffix+'.request')
    if dst.is_file():
        if dst.stat().st_size != stop-start:
            raise ValueError(f'extent length mismatch {dst.name}')
        return
    for attempt in range(attempts):
        begin = start + (partial.stat().st_size if partial.exists() else 0)
        if begin > stop:
            raise ValueError(f'partial extent length mismatch {partial.name}')
        if begin == stop:
            break
        time.sleep(max(0, _next - time.monotonic()))
        _next = time.monotonic() + 2.0
        args = [CURL, '--disable', '--proto', '=https', '--proto-redir', '=https', '-fsSL', '--connect-timeout', '18', '--max-time', '600', '--speed-time', '75', '--speed-limit', '4096', '--limit-rate', str(rate), '--max-filesize', str(stop-begin), '--range', f'{begin}-{stop-1}', '-A', 'CVImage/1.0 (academic paper figure catalog)', '-D', '-', '-o', str(scratch), item['url']]
        if scratch.exists():
            scratch.unlink()
        rsp = subprocess.run(args, capture_output=True, timeout=615)
        code = re.findall(rb'^HTTP/\S+\s+(\d{3})',rsp.stdout,re.M)
        status = int(code[-1]) if code else 0
        ranges = re.findall(rb'^content-range:\s*bytes (\d+)-(\d+)/(\d+)',rsp.stdout,re.I|re.M)
        if status in {401,403,404,429,451}:
            raise RuntimeError(f'HTTP {status} for {item["path"]}, request paused')
        if status == 206 and ranges and tuple(map(int,ranges[-1])) == (begin,stop-1,item['bytes']):
            size = scratch.stat().st_size if scratch.exists() else 0
            if size > stop-begin:
                raise ValueError('overlong range')
            if size:
                if begin == start:
                    scratch.replace(partial)
                else:
                    with partial.open('ab') as out, scratch.open('rb') as src:
                        shutil.copyfileobj(src,out,MIB)
                    scratch.unlink()
            if size == stop-begin:
                break
        elif status and status not in {301,302,303,307,308,408,425,500,502,503,504}:
            raise RuntimeError(f'range mismatch for {item["path"]} HTTP {status}')
        if attempt+1 == attempts:
            raise RuntimeError(f'incomplete {item["path"]} @ {begin}, HTTP {status}, curl {rsp.returncode}')
        time.sleep(5*(2**attempt))
    if partial.stat().st_size != stop-start:
        raise ValueError('truncated extent')
    partial.replace(dst)

def directory(item, fetch=False):
    index = item['number']
    size = item['bytes']
    dst = INDEX/f'{index:03d}.tail'
    if fetch:
        transfer(item,size-TAIL,size,dst)
    data = dst.read_bytes()
    digests = (INDEX/'directories.json').read_bytes()
    if hashlib.sha256(digests).hexdigest() != TAIL_PIN or hashlib.sha256(data).hexdigest() != json.loads(digests)[str(index)]['digest']:
        raise ValueError(f'ZIP directory changed {index}')
    tag,disk,root,n,count,length,pos,extra = struct.unpack('<4s4H2LH',data[-22:])
    if tag != b'PK\x05\x06' or disk or root or n!=count or extra or pos+length+22 != size or length+22 > len(data):
        raise ValueError(f'invalid central directory {index}')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        records = sorted(archive.infolist(),key=lambda f:f.header_offset)
    if count != len(records):
        raise ValueError('ZIP entry count mismatch')
    for record in records:
        record.header_offset += size-len(data)
    if records[0].header_offset != 0:
        raise ValueError('unexpected ZIP prefix')
    return [(r,records[i+1].header_offset if i+1 < count else pos) for i,r in enumerate(records)]

def rows():
    with gzip.open(ROOT/'r37_matches.jsonl.gz','rt',encoding='utf8') as fp:
        for record in map(json.loads,fp):
            url = record['image_url']
            if not url.startswith(BASE+'partial_batches/'):
                raise ValueError('unexpected image url')
            member = 'gallery/images/' + unquote(url.split('/images/',1)[1])
            yield member,record

def audit(fetch=False):
    lookup = dict(rows())
    archive_names = set()
    counts = collections.Counter()
    total = 0
    matched = 0
    for index,item in packages().items():
        records = directory(item,fetch=fetch)
        hist = collections.Counter()
        for info,end in records:
            name = info.filename
            if name in archive_names:
                raise ValueError(f'duplicate member {name}')
            archive_names.add(name)
            if name in lookup:
                row = lookup[name]
                hist[row['venue']] += 1
                counts[(info.compress_type,info.flag_bits)] += 1
                total += info.file_size
                matched += 1
        print(index,len(records),sum(hist.values()),dict(hist),flush=True)
    print('entries',len(archive_names),'matched',matched,'bytes',total,'formats',counts)
    print('missing',len(lookup.keys()-archive_names),sorted(lookup.keys()-archive_names)[:3])


def normalize(value):
    return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFKD', str(value)).lower())

def verify(row, raw):
    if hashlib.sha256(raw).hexdigest() != row['sha256']:
        raise ValueError('image SHA-256 mismatch')
    keys = {'Conference': row['venue'] + str(row['year']), 'Source': row['img_paper'], 'PDF': row['img_pdf'], 'Figure': str(row['number']), 'Page': str(row['page'])}
    with Image.open(io.BytesIO(raw)) as im:
        if im.format != 'PNG' or min(im.size)<70 or im.width * im.height > 60_000_000:
            raise ValueError('unexpected image size or format')
        im.verify()
        bad = [k for k,v in keys.items() if im.info.get(k) != v]
        for key in ['Title','Caption']:
            if not im.info.get(key) or normalize(im.info[key]) != normalize(row[key.lower()]):
                bad.append(key)
        if bad:
            raise ValueError('embedded mismatch ' + ','.join(bad))
        return im.size

def image_bytes(block, start, info, end):
    with block.open('rb') as src:
        src.seek(info.header_offset-start)
        header = src.read(30)
        if len(header)!=30:
            raise ValueError('truncated ZIP local header')
        sig,version,flags,method,tm,day,checksum,compressed,size,namelen,extra = struct.unpack('<4s5H3I2H',header)
        if sig != b'PK\x03\x04' or flags not in (0, 2048) or method != zipfile.ZIP_STORED:
            raise ValueError('unsupported ZIP flags or encoding')
        if flags != info.flag_bits or compressed != size or size != info.file_size or checksum != info.CRC:
            raise ValueError('ZIP local header mismatch')
        if size > 32*MIB or namelen > 2048 or extra > 2048 or info.header_offset+30+namelen+extra+size != end:
            raise ValueError('unexpected entry bounds')
        if src.read(namelen).decode('utf8' if flags else 'cp437') != info.filename:
            raise ValueError('ZIP member name mismatch')
        src.seek(extra,1)
        raw = src.read(size)
    if len(raw) != size or zipfile.crc32(raw) != checksum:
        raise ValueError('ZIP member CRC mismatch')
    return raw

def segments(records, lookup, size, window, sparse):
    chosen = [(rec,end,lookup[rec.filename]) for rec,end in records if rec.filename in lookup]
    if not chosen:
        return
    used = sum(end-rec.header_offset for rec,end,row in chosen)
    dense = not sparse or used >= size*.65
    batch = []
    start = 0 if dense else chosen[0][0].header_offset
    stop = start
    for rec,end,row in chosen:
        if batch and (end-start>window or (not dense and rec.header_offset-stop>MIB)):
            yield start,stop,batch
            start = stop if dense else rec.header_offset
            batch = []
        if dense and rec.header_offset-start > window:
            start = rec.header_offset
        batch.append((rec,end,row))
        stop = end
    if batch:
        yield start,(size if dense and size-stop<MIB else stop),batch

def metadata_records():
    index = json.loads((INDEX/'release.json').read_bytes())
    meta = dict(next(v for v in index['packages'] if v['path']=='gallery-r37-index.zip'))
    meta['url'] = RELEASE+meta['path']
    data = (INDEX/'metadata.directory').read_bytes()+(INDEX/'metadata.tail').read_bytes()
    if hashlib.sha256(data).hexdigest() != '5e824c06931734c4c6e8988c0cd3f1804816d3d5133d3c4953792c13c0ad1ca2':
        raise ValueError('metadata ZIP directory checksum mismatch')
    with zipfile.ZipFile(io.BytesIO(data)) as arc:
        entries = sorted(arc.infolist(),key=lambda rec:rec.header_offset)
    for rec in entries:
        rec.header_offset += meta['bytes']-len(data)
    table = [(a.filename[len('gallery/records/'):-5],a,b.header_offset) for a,b in zip(entries,entries[1:]) if a.filename.startswith('gallery/records/') and a.filename.endswith('.json')]
    return meta,table

def read_geometry(block, start, records):
    out = {}
    for ident,entry,end in records:
        data = json.loads(image_bytes(block,start,entry,end))
        if data.get('paper_id') != ident:
            continue
        for spec in data.get('figures') or []:
            key = spec.get('image_sha256')
            if not key:
                continue
            out[key] = dict(dataset_id=ident,number=str(spec.get('number')),page=str(spec.get('page')),bbox=spec.get('bbox'),crop_bbox=spec.get('crop_bbox'),font_size=spec.get('font_size'),pdf_sha256=spec.get('pdf_sha256') or '',caption_merge_uncertain=bool(spec.get('caption_merge_uncertain')))
    return out

def metadata_spans(table,wanted):
    tiny = len(wanted)<=5
    group = []
    for record in table:
        ident,info,end = record
        if tiny:
            if ident in wanted:
                yield [record]
            continue
        if group and end-group[0][1].header_offset > 8*MIB:
            if any(name in wanted for name,r,e in group):
                yield group
            group = []
        group.append(record)
    if group and any(name in wanted for name,r,e in group):
        yield group

def geometry_map(needed, stage, rate, min_free_mb):
    wanted = {r['dataset_id'] for r in needed}
    if not wanted:
        return {}
    meta,table = metadata_records()
    result = {}
    for cache in stage.glob('meta-*.json.gz'):
        with gzip.open(cache,'rt',encoding='utf8') as fp:
            result.update(json.load(fp))
    wanted = {r['dataset_id'] for r in needed if r['sha256'] not in result}
    groups = list(metadata_spans(table,wanted))
    for n,group in enumerate(groups,1):
        start,stop = group[0][1].header_offset,group[-1][2]
        block = stage/f'meta-{start}-{stop}.block'
        cache = block.with_suffix('.json.gz')
        if not cache.exists():
            if shutil.disk_usage(stage).free<min_free_mb*MIB+2*(stop-start):
                raise OSError('low disk space while loading coordinates')
            sample = INDEX/'metadata.sample'
            sample_match = (start,stop)==(235951738,235958181) and sample.is_file()
            if not sample_match:
                print(f'ZIP index {n}/{len(groups)} | {start}-{stop}',flush=True)
                transfer(meta,start,stop,block,rate)
            payload = read_geometry(sample if sample_match else block,start,group)
            tmp = cache.with_suffix('.tmp')
            with gzip.open(tmp,'wt',encoding='utf8',compresslevel=4) as fp:
                json.dump(payload,fp,separators=(',',':'))
            tmp.replace(cache)
            if not sample_match:
                block.unlink()
        else:
            with gzip.open(cache,'rt',encoding='utf8') as fp:
                payload = json.load(fp)
        result.update(payload)
    return result

def locate(row, coordinates, dimensions):
    enriched = dict(row,caption_y=None)
    if not coordinates:
        return enriched
    if any(str(row[k])!=str(coordinates[k]) for k in ('dataset_id','number','page')):
        raise ValueError('figure or page mismatch in ZIP record')
    enriched.update({k:coordinates.get(k) for k in ('bbox','crop_bbox','font_size','pdf_sha256','caption_merge_uncertain')})
    try:
        x,y,u,v = map(float,coordinates['bbox'])
        left,top,right,bottom = map(float,coordinates['crop_bbox'])
        width,height = dimensions
        sx,sy = width/(right-left),height/(bottom-top)
        if (sx>0 and sy>0 and abs(sx/sy-1)<.02 and left-4<=x<u<=right+4 and top<y<v<=bottom+5 and bottom-v<=max(20,.12*(bottom-top)) and (y-top)*sy>max(60,.2*height)):
            enriched['caption_y'] = round((y-top)*sy)
    except (ValueError,KeyError,TypeError,ZeroDivisionError,OverflowError):
        pass
    return enriched

def read_commits(path):
    committed = set()
    if path.is_file():
        with path.open(encoding='utf8') as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.get('event') == 'done' or event.get('event')=='reject' and event.get('error','').startswith('embedded mismatch'):
                    committed.add(event['sha256'])
    return committed

def log(path, event, **data):
    with path.open('a',encoding='utf8',newline='\n') as fp:
        fp.write(json.dumps(dict(time=int(time.time()),event=event,**data),ensure_ascii=False,separators=(',',':'))+'\n')

def batches(allowed,only):
    selected = {str(value).lower() for value in allowed}
    if any(not re.fullmatch('[0-9a-f]{64}',v) for v in selected):
        raise ValueError('allowed must contain full SHA-256 hex strings')
    items = packages()
    todo = list(items) if only is None else list(dict.fromkeys(only))
    if any(i not in items for i in todo):
        raise ValueError('archive number must be 1 through 14')
    lookup = {name:r for name,r in rows() if r['sha256'] in selected}
    return lookup,[items[i] for i in todo]

def plan(allowed, *, only=None, window_mb=16, sparse=True):
    lookup,items = batches(allowed,only)
    for item in items:
        spans = list(segments(directory(item),lookup,item['bytes'],int(window_mb*MIB),sparse))
        yield dict(pack=item['number'], matches=sum(len(b) for s,e,b in spans), requests=len(spans), bytes=sum(e-s for s,e,b in spans), largest=max([e-s for s,e,b in spans] or [0]))

def run(callback, allowed, *, only=None, state='main', rate='2M', window_mb=16, min_free_mb=512, sparse=True, coordinates=True):
    if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,59}',state):
        raise ValueError('invalid state label')
    if not 1<=window_mb<=32 or min_free_mb<0:
        raise ValueError('invalid window or disk threshold')
    lookup, items = batches(allowed,only)
    stage = STAGING / state
    stage.mkdir(exist_ok=True,parents=True)
    if stage.resolve().parent != STAGING.resolve() or stage.resolve().parent.parent != ROOT:
        raise ValueError('invalid stage path')
    journal = stage/'progress.jsonl'
    if journal.is_file() and journal.stat().st_size:
        with journal.open('rb+') as fp:
            fp.seek(-1,2)
            if fp.read(1) != b'\n':
                fp.write(b'\n')
    done = read_commits(journal)
    counts = collections.Counter()
    locations = {}
    if coordinates:
        selected = {f.filename for item in items for f,end in directory(item)}
        needed = [row for name,row in lookup.items() if name in selected and row['sha256'] not in done]
        locations = geometry_map(needed,stage,rate,min_free_mb)
    for item in items:
        index = item['number']
        entries = directory(item)
        ranges = list(segments(entries,lookup,item['bytes'],int(window_mb*MIB),sparse))
        if not ranges:
            continue
        digest = hashlib.sha256()
        cursor = 0
        print(f'ZIP {index:03d} | {len(ranges)} spans | {sum(len(batch) for a,b,batch in ranges)} candidates',flush=True)
        for first,last,batch in ranges:
            block = stage/f'{index:03d}-{first}-{last}.block'
            pending = [t for t in batch if t[2]['sha256'] not in done]
            counts['cached'] += len(batch)-len(pending)
            if not pending:
                if block.is_file():
                    block.unlink()
                continue
            if shutil.disk_usage(stage).free < min_free_mb*MIB + (last-first)*2:
                raise OSError('low disk space, progress saved')
            begin = time.monotonic()
            transfer(item,first,last,block,rate)
            elapsed = round(time.monotonic()-begin,2)
            if cursor==first:
                with block.open('rb') as part:
                    for chunk in iter(lambda: part.read(MIB), b''):
                        digest.update(chunk)
                cursor = last
            counts['span_bytes'] += last-first
            log(journal,'span',pack=index,start=first,end=last,seconds=elapsed)
            for info,end,row in pending:
                key = row['sha256']
                try:
                    raw = image_bytes(block,first,info,end)
                    size = verify(row,raw)
                    payload = locate(row,locations.get(key),size)
                except (ValueError,OSError,SyntaxError,Image.DecompressionBombError) as exc:
                    log(journal,'reject',pack=index,sha256=key,error=str(exc)[:180])
                    counts['rejected'] += 1
                    continue
                if payload['caption_y'] is not None:
                    counts['positioned'] += 1
                if callback(payload,raw) is False:
                    counts['skipped'] += 1
                    log(journal,'skip',pack=index,sha256=key)
                else:
                    log(journal,'done',pack=index,sha256=key)
                    done.add(key)
                    counts['delivered'] += 1
                del raw
            block.unlink()
            print(f'ZIP {index:03d} | {first}-{last} in {elapsed}s | {dict(counts)}',flush=True)
        if cursor==item['bytes']:
            if digest.hexdigest()!=item['sha256']:
                log(journal,'archive_mismatch',pack=index)
                raise ValueError(f'archive SHA-256 mismatch {index}')
            counts['whole_verified'] += 1
            log(journal,'archive_verified',pack=index,sha256=item['sha256'])
    return dict(counts)

if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--fetch-index',action='store_true')
    options = cli.parse_args()
    audit(fetch=options.fetch_index)
