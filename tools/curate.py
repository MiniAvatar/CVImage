import argparse,gzip,collections,random,re
from shared import *
from catalogue import table,PUBLIC
from review import sheet

def stripped(f):
    return re.sub(r'(?i)^(?:extended data |supplementary )?fig(?:ure)?[. ]+\S+\s*','',f['cap']).strip()

def mention(d,f):
    s=stripped(f)[:165]
    method=f['category']=='方法主图'
    structure=bool(re.search(r'\b(?:architectur\w+|approach|design|pipeline|framework|architecture|workflow|schematic|system|flowchart|method|model|training|network|procedure|structure|propose[d]?|solution)\b',s[:116],re.I))
    clear=bool(re.search(r'(?:^|[\s(:])(?:overall (?:architecture|pipeline|framework|structure|workflow|network)|overview (?:of|and) (?:our|the proposed)|proposed (?:method|network|framework|architecture|pipeline)|system diagram|end[- ]to[- ]end (?:pipeline|framework)|our (?:proposed )?(?:framework|pipeline|architecture|network|method) (?:takes|consists|includes|comprises)|(?:framework|architecture|overview) of (?:the )?[A-Z]\S+)',s[:122],re.I))
    dubious=bool(re.search(r'compar|example|qualitative|ablation|quantitative|distribution|accuracy|performance|training curves|prior |previous|trade[- ]off|overview of the task|motivation|problem (?:statement|setup)|dataset|task (?:setup|design)|annotation|benchmark|classificat(?:ion|or) example|algorithm [123]|difference between',s[:95],re.I))
    module=bool(re.search(r'\b(?:block|module|head|adapter|loss|component|layer|variant|variants|regularizer|ablation|prior|differences?|comparison|various|training data|evaluation|strategy|example|dataset|benchmark|task definition)\b',s[:76],re.I))
    several=any(g['category']=='方法主图' and g['id']!=f['id'] for g in d['figures'])
    first=f.get('page',1)<=6 and f['num'] in ('1','2','3','4','5','6')
    negative=(2*dubious+3*module+5*(not structure)+3*int(f.get('page',1)>8)+2*several+int(f['quality']<36)-2*clear)
    positive=(4*clear+2*structure+2*bool(re.search(r'overview|overall|framework|pipeline|architecture|system diagram|approach',s[:54],re.I))+2*first-2*dubious-3*module-4*several+int(f['bg']=='白底'))
    return negative if method else positive

def category(d,f,mode):
    if mode=='weak' and f['category']=='方法主图':return mention(d,f)
    if mode=='missing' and f['category']!='方法主图':return mention(d,f)
    if mode=='gallery':return f['quality']
    if mode=='leading':
        if f['category']!='方法主图':return
        return f['quality']
    if mode=='low':
        return 100-f['quality']+int(f['w']<550)*15+int(f['h']<130)*12+int(f['w']/f['h']>4.5)*6
    if mode=='text':
        text=f['cap']
        return 8*int(len(text)<20)+5*int(len(text)>1010)+4*int(bool(re.search(r'(\d\.?\d+\s+){5}|historical locations|example of a figure in|the number of accepted papers|referred to as Figure |(?<!\d)[123] (?:Introduction|Related Work|Methods)',text,re.I)))+4*int(text.count('Figure ')>2)
    if mode=='rep' and f['category'] in ('表征可视化','检测与分割结果','生成与编辑效果','复原效果'):return f['quality']
    if mode=='random':return 1

def run(a):
    reviewed={i for i, in table('reviewed.tsv')}|{i for i,*_ in table('picks.tsv')}
    exclude=reviewed|{i for i,*_ in table('corrections.tsv')}
    skip={i for i,rule,*_ in table('papers.tsv') if rule in ('omit','hold')}
    lib=json.loads(gzip.decompress((PUBLIC/'library.json.gz').read_bytes()))
    pairs=[]
    current={p.name for p in (DATA/'records').glob('*.json')}
    for d in lib['papers']:
        if d['id'] in skip or d['id']+'.json' not in current:continue
        if a.venue and d['venue'] not in a.venue:continue
        if a.subset and d.get('subset','pdf') not in a.subset:continue
        for f in d['figures']:
            if f['id'] in exclude or a.representative and f.get('parent'):continue
            value=category(d,f,a.mode)
            if value is None or value<a.minimum:continue
            pairs.append((value,d,dict(f,method=d.get('subset','pdf'),risk=[])))
    random.Random(a.seed).shuffle(pairs)
    pairs.sort(key=lambda z:-z[0])
    print(len(pairs),collections.Counter(x for x,_,_ in pairs).most_common(14))
    shown=[(d,f) for score,d,f in pairs[:a.count]]
    if shown:sheet(shown,a.tag,a.cols,a.rows,a.width,a.height)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('tag')
    p.add_argument('--mode',choices=['weak','missing','leading','gallery','low','text','rep','random'],required=True)
    p.add_argument('--count',type=int,default=84)
    p.add_argument('--minimum',type=int,default=0)
    p.add_argument('--seed',type=int,default=261229)
    p.add_argument('--venue',nargs='*')
    p.add_argument('--subset',nargs='*')
    p.add_argument('--representative',action='store_true')
    p.add_argument('--cols',type=int,default=6)
    p.add_argument('--rows',type=int,default=7)
    p.add_argument('--width',type=int,default=201)
    p.add_argument('--height',type=int,default=114)
    args=p.parse_args()
    if not re.fullmatch('[0-9a-zA-Z_-]+',args.tag):raise SystemExit('sheet name')
    run(args)
