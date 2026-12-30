import csv,gzip,json,html,re,hashlib,unicodedata
from pathlib import Path
from collections import Counter,defaultdict
B=Path(__file__).resolve().parent
S=B.parent
D=S.parent/'data'
M=S.parent/'materials'
T=S.parent/'tools'
CORE='AAAI IJCAI ACL ICLR ICML NeurIPS IJCV TPAMI TMM TIP TVCG KDD WWW'.split()+['ACM MM','SIGGRAPH','TIFS','SIGIR','JMLR','TOG']
def rows(p):
    with (gzip.open(p,'rt',encoding='utf8')if p.suffix=='.gz'else p.open(encoding='utf-8-sig')) as f:
        for line in f:
            if line.strip():yield json.loads(line)
def tab(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f,delimiter=','if p.suffix=='.csv'else'\t'))
def save(p,fields,rows):
    names=fields.split()
    with (B/p).open('w',encoding='utf8',newline='')as f:
        w=csv.DictWriter(f,fieldnames=names,delimiter='\t',lineterminator='\n',extrasaction='ignore')
        w.writeheader();w.writerows(rows)
def norm(t):
    return re.sub('[^a-z0-9]','',unicodedata.normalize('NFKD',html.unescape(t or '')).casefold())
def pid(t):
    return 'c'+hashlib.sha256(norm(t).encode('utf8')).hexdigest()[:12]
def key(r):
    return (r['venue'],int(r['year']),norm(r['title']))
def names(r):
    a=r['authors']
    return {norm(x)for x in (a if isinstance(a,list)else a.split(',')) if len(norm(x))>=4}
def candidates():
    return {r['id']:r for r in rows(D/'candidates.jsonl')}
def skipped():
    with (D/'papers.tsv').open(encoding='utf-8-sig') as f:
        return {r[0]for r in csv.reader(f,delimiter='\t')if len(r)>1 and r[1]in ('omit','hold')}|{r['id']for r in tab(D/'relevance.tsv')if r['decision']in ('omit','hold')}
def inventory():
    return rows(S/'inventory.jsonl.gz')
def parse_tags(title,body):
    first=re.sub(r'[\W_]+',' ',title.casefold()).strip()
    tags=[]
    if direct.search(first):tags.append('title')
    if focus.search(first):tags.append('visual')
    if body:
        src=body.casefold()
        if empirical.search(src) and subject.search(src):tags.append('abstract')
        elif strict.search(src)and general.search(first):tags.append('plain')
    return ','.join(tags)
direct=re.compile(r'\b(?:images?|videos?|visual(?:ly)?|vision|vlms?|vlm\w*|mllms?|llava|clinip|qwen\w? vl|medvl|dit|2d to 3d|3dgs|3d|4d|point clouds?|pointclouds?|photographs?|photorealistic|photometric|pixels?|radiance field|camera|nerf|gaussian splatt?ing|neural rendering|demosaicing|stereo|tomography|magnetic resonance|mammograph\w*|histopatholog\w*|pathology|radiograph\w*|segmentation|pose estimation|action recognition|gaze estimation|super resolution|object detection|ocr|vqa|videoqa|mnist|cifar|imagenet|dinov\d+|scene understanding|lidar|computer vision|visual recognition|steganograph\w*|optical flow|motion capture|depth estimation|image\w*net|multi view|face recognition|deblurring|dehazing|deraining|saliency|salient object|image captioning|motion generation|medical imaging|mri|x ray|ultrasound|chest x|retinal|photos?|zero shot object|hyperspectral|remote sensing|satellite imagery|style transfer|rendering|mesh(?:es)?|surface reconstruction|photography|shape completion|color constancy|retinex|rgb d|pedestrian|object recognition|keypoint\w*|diffusion transformers?|coco|scene flow|detection transformer|semantic occupancy)\b')
focus=re.compile(r'\b(?:classification|contrastive|recognition|self supervised|object\w*|motion\w*|tracking|clip|sam\s?\d?|dino|vit|autonomous driving|gait|radiology|pathology|diffusion|generative|flow match\w*|avatars?|wavelet|lsun|kitti|coco|vision|render\w*|editing|perceptual|sketch|denois\w*|chart\w*|document\w*|aerial|splat\w*|nerf\w*|human action|scene\w*|photograph\w*|style|optical|multimodal|multi modal|reasoning|painting|illumination|tracking|fine grained|spatial|facial|texture|foveated|cross modal|landmark\w*|deepfake\w*|pose|distortions?|blurr?\w*|iqa|color|salient|light fields?|trajectory|hologra\w*|diagram\w*|handwrit\w*|sensing|grasping|localization|retrieval|gesture\w*|cross view|gaze|robotic\w*|dense prediction|panorama|panoramic)\b')
empirical=re.compile(r'\b(?:imagenet[- 1k]*|cifar[- ]?\d+|ms[- ]?coco|coco[- ]?(?:17|2017)?|ffhq|lsun|clip|dinov[23]?|stable[- ]?diffusion|swin[- ]?transformer|vit[- /]?[blhsg]|vit[s]?|nuscenes|kitti|imagenet|flickr30k|mmmu|clip[- ]?vit|sam[- ]?2|llava|vlms?|vqav2|kinetics|pascal|cityscapes|ade20k|oxford[- ]pets|imagenet1k)\b')
subject=re.compile(r'\b(?:image[s]?[- ](?:categorization|generation|recognition|classification|segmentation|synthesis|understanding|representation|encoding|editing|compression|encoder|retrieval|inpainting|reconstruction|tasks?|datasets?)|computer vision|visual (?:recognition|reasoning|perception|representation|question|generation|understanding|classification|tasks?|encoding|encoder|instruction)|vision[- ](?:language|transformer[s]?|encoder|model[s]?|task[s]?)|(?:video|object|scene) (?:recognition|classification|detection|segmentation|generation|retrieval)|semantic segmentation|text[- ]to[- ]image|multimodal (?:models?|large language models?)|image[- ](?:text|based))\b')
general=re.compile(r'\b(?:generat\w*|learning|classifi\w*|quantization|diffusion|gradient\w*|supervis\w*|augment\w*|robustness|prediction|adversarial|vision|distill\w*|retriev\w*|adaptation|detector\w*|model\w*|multimodal|reconstruct\w*)\b')
strict=re.compile(r'\b(?:imagenet|cifar[- ]?\d+|ms[- ]?coco|stable[- ]?diffusion|ffhq|kinetics|pascal voc|nuscenes|kitti|cityscapes|ade20k|llava)\b')
def extract():
    docs=candidates()
    titles={norm(r['title'])for r in docs.values()}
    doi={r['doi'].lower()for r in docs.values()if r.get('doi')}
    ax={r['arxiv']for r in docs.values()if r.get('arxiv')}
    skip=skipped()
    reasons={key(r):r['reason']for r in tab(S/'excluded.csv')}
    allij={};target=[];miss=[];tally=Counter()
    for n,r in enumerate(inventory()):
        k=key(r);v,y,t=k
        if v=='IJCAI':allij[y,int(r['source'].strip('/').split('/')[-1])]=r
        if t in titles or r.get('doi','').lower()in doi or r.get('arxiv','')in ax or pid(t)in skip:continue
        tags=parse_tags(r['title'],r.get('abstract',''))
        if v=='IJCAI':tags+=',ij'
        if y==2027:tags+=',early'
        if 'Computer Vision' in r.get('track','')+r.get('topic',''):tags+=',track'
        if not tags:continue
        reason=reasons.get(k,'')
        if tags=='visual' and v not in CORE:continue
        if tags=='visual'and not reason:continue
        if 'title'not in tags and 'abstract'not in tags and 'plain'not in tags and 'early'not in tags and 'track'not in tags and 'visual'not in tags:continue
        target.append([n,v,y,r['title'],tags,reason])
        tally[v]+=1
    for r in rows(S/'public'/'dblp-selected.jsonl.gz'):
        if r.get('crossref')not in ('conf/ijcai/2024','conf/ijcai/2025','conf/ijcai/2026'):continue
        y=int(r['year']);m=re.search(r'(\d+)-(\d+)',r.get('pages',''))
        size=int(m[2])-int(m[1])+1 if m else 0
        entry=(r.get('ee') or [''])[0]
        idm=re.search(r'(\d+)$',entry)
        if not idm:continue
        if (y,int(idm[1]))not in allij:miss.append([y,size,r['title'],entry])
    with gzip.open(B/'queue.gz','wt',encoding='utf8')as f:json.dump([target,miss],f,ensure_ascii=False,separators=(',',':'))
    print(len(target),tally,'ij',len(allij),len(miss),Counter((y,size>=8)for y,size,t,u in miss), (B/'queue.gz').stat().st_size)
def picks():
    with gzip.open(B/'queue.gz','rt',encoding='utf8')as f:return json.load(f)
if __name__=='__main__':extract()
