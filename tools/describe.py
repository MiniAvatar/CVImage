import math,re
import numpy as np
from palette import sample
from frames import gaps

CATEGORIES=[
 ('表征可视化',r't[ -]?sne|umap|pca (?:projection|visualization)|grad[ -]?cam|class activat|attention (?:maps?|weights?|visual|distrib)|activation maps?|feature (?:visuali|maps?|space|distribution|responses?)|embed(?:ding|dings) (?:space|visualization)|saliency maps?|heat[ -]?maps?|visua\w+ (?:of |the )?(?:learned |latent |visual |semantic |image )?(?:attention|features?|embeddings?|representation)|similarity map|feature correspondence'),
 ('消融与参数',r'ablat|effects? of|impact of|influence of|sensitivity|hyper[- ]?param|varying the|component analysis|parameter analysis|different values'),
 ('性能与效率',r'accuracy|speedup|[ -]fps\b|flops|latency|trade[- ]?off|time cost|efficien|pareto|scaling (?:up |law|behavior|curv)|[ -]psnr\b|performance (?:against|vs|as a function|comparison|on)|precision[- ]recall|quantitative|inference time'),
 ('训练与收敛',r'convergence|training (?:loss|curves?|dynamic|stability|trajectory)|optimization trajectories|loss (?:landscape|curve)|epoch[s ]|iteration[s ]'),
 ('局限与失败案例',r'failure|limitation|challenging cases|error analysis|incorrect (?:prediction|results)|negative example'),
 ('提示与问答',r'instruction (?:data|format|tuning example)|prompt (?:template|of|used|for)|dialog(?:ue)?s?|conversation|user queries|examples? of (?:question|prompt)|question.answer'),
 ('数据与标注',r'dataset|data set|statistic|distribution of|data distribution|histogram|annotat(?:ions?|ing|or)|labeling|taxonom|data collection|benchmark overview'),
 ('检测与分割结果',r'bounding boxes|detected objects|detection (?:result|output|visualization)|segmentation (?:maps?|results?|outputs?|mask)|segmented (?:regions?|objects?)|predicted masks?|panoptic|tracking results?'),
 ('三维效果',r'novel view|\b[34]d\b|render(?:ed|ing)|reconstruct|depth (?:map|predic)|gaussian splat|point clouds?|meshes|radiance field|view synthesis'),
 ('视频与运动',r'\b(?:videos?|video clips?|frames?|tracking|motion (?:sequence|transfer)|trajectory|optical flow|temporal consistency)\b'),
 ('生成与编辑效果',r'generated|image synthesis|generation results?|image editing|edited images?|text[- ]to[- ]image|inpainting|image translation|stylization|guided sampling'),
 ('复原效果',r'super[- ]resolution|deblur|derain|denois|restored|degrada|restoration|low.light|noisy images?'),
 ('定性对比',r'qualitative|visual (?:compar|results?)|comparison|compared|comparisons?|compares|versus|\bvs\.|baselines?|other methods?|existing methods?|competitors?|state[- ]of[- ]the[- ]art|sota|visualized result'),
 ('模块细节',r'module|layer |mechanism|encoder|decoder|transformer block|attention block|illustration of|architecture|pipeline|block diagram|schematic|framework|workflow|design of|overview of (?:the|our) (?:proposed |training |inference )?process'),
 ('样例与预测',r'results?|prediction|examples?|visua[liz]+|samples?|retrieval|our outputs?|outputs? of'),
 ('问题与动机',r'motivat|intuition|concept|overview|idealized|task |problem|challenge|difference between')
]
PATTERNS=[(n,re.compile(r,re.I)) for n,r in CATEGORIES]
DATASETS='COCO|ImageNet|Cityscapes|ADE20K|LAION|PASCAL VOC|LVIS|CIFAR(?:-?10|100)|KITTI|ScanNet|Matterport3D|nuScenes|DAVIS|BDD100K|DOTA|CelebA|Sora|Kinetics|ActivityNet|VQAv2|GQA|MSRVTT|MOT17|MOT20|UCF101|MVTec|SA-1B|FFHQ|3D-FRONT|Objaverse|Flickr30K|Visual Genome|Open Images|WIDER FACE|ShapeNet|MiniImageNet|SUN RGB-D|Market-1501|CUB-200|Fashion-MNIST|DIV2K|RealEstate10K|DTU|Blender|SPair-71k|DAVIS17|MMBench|MMMU|LoRA|ViT|SAM 2|CLIP|NeRF|DINOv2|ResNet|YOLO|Diffusion|VLM|MLLM|LLaVA|Stable Diffusion|Transformer|ControlNet|U-Net|VGG|MAE|GAN|PCA|t-SNE|UMAP|Grad-CAM|3DGS|mAP|SSIM|PSNR|IoU|FID|Recall|FLOPs|LPIPS|MOS|F1|AUC'
KEYS=re.compile(r'(?<!\w)(?:'+DATASETS+r')(?!\w)',re.I)
ARCH=re.compile(r'\b(?:architectur\w*|framework|pipelines?|workflow|flowchart|schematic diagram|system design|model design|network structure|network design|overview (?:of|and)|method overview|overall structure|training and inference|proposed (?:method|model|system|network)|our (?:approach|method|proposed model|model|network) (?:consists|comprises|contains|takes)|training paradigm)\b',re.I)

def signature(im):
    px=np.asarray(im.resize((46,38))).astype('f')
    return (255-px.mean(axis=2)).astype('float32')

def layout(im):
    data=np.asarray(im)
    g=data.mean(axis=2)
    white=float(np.mean(g>246))
    color=float(np.mean((data.max(axis=2)-data.min(axis=2))>36))
    ink=g<228
    def count(g,length):
        pts=[int((a+b)/2) for a,b in g if b-a>=max(2,length*.008) and a>length*.1 and b<length*.9]
        last=0
        res=1
        for x in pts:
            if x-last>length*.12:
                res+=1
                last=x
        return res
    nx=count(gaps(ink.mean(axis=0)<.006),im.width)
    ny=count(gaps(ink.mean(axis=1)<.006),im.height)
    return white,color,nx,ny,float(g.std())

def describe(d,f,im):
    txt=re.sub(r'^(?:Supplementary )?Fig(?:ure)?[. ]+\S+[.:]?\s*','',f['cap'],flags=re.I)
    first=txt[:165]
    lead=txt[:85]
    white,color,nx,ny,contrast=layout(im)
    if contrast<6:return None
    ratio=im.width/im.height
    category=next((n for n,rx in PATTERNS if rx.search(first)),'问题与动机' if f['page']==1 else '样例与预测')
    arch=bool(ARCH.search(first))
    strength=0
    if arch:
        strength=3+2*bool(ARCH.search(lead))+2*bool(re.search(r'overall|overview|end[- ]to[- ]end|proposed (?:method|model|network|framework)|architecture of (?:our|the proposed)|framework of (?:our|the proposed)',first,re.I))
        strength+=int(f['page']<=6)+int(white>.3)+int(1.42<ratio<4.8)
        if re.search(r'dataset|benchmark|task overview|overview of the task|ablation|compar|quantitative|experiments?|data collection|qualitative|performance|example|limitation|existing|previous|visualization of (?:the |our )?results?|generated by|results? (?:of|on|for)|different (?:methods|models)',lead,re.I):strength-=5
        if re.search(r'\b(?:module|block|layer|encoder|decoder|detail(?:s|ed)?|component)\b',lead,re.I) and not re.search(r'overall|overview of our (?:approach|framework|model)',lead,re.I):strength-=3
        if f['page']>10:strength-=2
    if re.match(r'(?:the )?(?:overall |proposed )?(?:architecture|framework|pipeline|network|design of our|overview of (?:the |our )?(?:architecture|proposed|framework|model|method|network|pipeline))\b',txt,re.I) and not re.search(r'compar|alternative|ablation|variant|module|encoder|decoder|baseline|design choices|prior work',txt[:45],re.I) and f['page']<=7:
        strength=max(strength,8)
    if re.search(r'\b(?:dataset|benchmark|taxonomy|task definition|overview of (?:our |the )?task|data (?:collection|construction|curation|generation) pipeline|label distribution|annotation process|[- ]bench\b)',lead,re.I):
        strength=0
        category='数据与标注'
    elif re.search(r'\b(?:overview of (?:our |the )?(?:iterative|sampling|masking)|prior .*architectures|architecture of .*blocks?|overview of .*characteristics|strategy|pipeline comparison|different (?:architectures|pipelines))\b',lead,re.I):
        strength=0
        category='模块细节'
    elif (not re.search(r'pipeline|diagram|overall (?:architecture|framework)|architecture of|workflow|proposed .*architecture|overview of (?:our|the proposed)',lead,re.I) and
          ((white<.12 and f['page']<=2) or re.search(r'^we (?:present|introduce|propose)|^our (?:results?|method (?:can|is able))',lead,re.I))):
        strength=min(strength,4)
    if f['method']=='panel' and re.search(r'question|prompt|example|dialog|instruction|response|answer|conversation|reasoning',txt,re.I):
        strength=0
        category='提示与问答'
    if strength>=6:category='方法主图'
    if not arch and re.match(r'(?:a |more |additional )?(qualitative|visual comparisons?|visual results?|comparisons? (?:on|with|between|of)|results? on )',lead,re.I) and category in ('数据与标注','性能与效率','问题与动机'):category='定性对比'
    if category=='方法主图':
        if re.search(r'(?:training|train[- ]time).{0,50}(?:inference|test[- ]time)|inference.{0,50}training',txt,re.I):kind='训练与推理'
        elif re.search(r'two[- ](?:stage|phase|step)|first stage|second stage|stages|multi[- ]stage',txt,re.I):kind='分阶段流程'
        elif re.search(r'encoder.{0,80}decoder|decoder.{0,80}encoder|u[- ]net',txt,re.I):kind='编码器与解码器'
        elif re.search(r'two[- ](?:stream|branch)|branches|dual[- ]|parallel|teacher|student',txt,re.I):kind='多分支网络'
        elif ny>=2 or ratio<1.38:kind='分区架构'
        else:kind='横向流程'
    else:kind=category
    orientation='横幅' if ratio>2.35 else '横向' if ratio>1.22 else '纵向' if ratio<.84 else '近方形'
    bg='白底' if white>.35 else '深色底' if np.asarray(im.convert('L')).mean()<104 else '满幅图像'
    colors=sample(im)
    quality=round(25*min(color/.16,1)+16*min(contrast/62,1)+13*min(len(colors)/5,1)+14*(1.12<ratio<3.4)+10*(.22<white<.86)+12*(f['method']=='anchor')+6*(f['page']<7)-16*len(f['risk']))
    f.update(category=category,kind=kind,orientation=orientation,bg=bg,cols=nx,rows=ny,palette=colors,quality=quality,rank=strength,keywords=sorted(set(KEYS.findall(f['cap'])))[:18])
    return signature(im)

def finish(figs):
    cand=sorted([f for f in figs if f['category']=='方法主图'],key=lambda f:(-f['rank'],f['page'],-f['quality']))
    for f in cand[1:]:
        if f['rank']<8 or f['page']>8 or f['rank']<cand[0]['rank']-1:
            f.update(category='模块细节',kind='模块细节')
