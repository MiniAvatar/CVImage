import re

prefix=re.compile(r'^(?:(?:extended data|supplementary|supplemental|appendix) )?fig(?:ure)?[. ]+\S+\s*',re.I)
representation=re.compile(r'\b(?:t[- ]?sne|umap|pca (?:projection|visualization)|grad[- ]?cam|(?:attention|activation|saliency|similarity|relevance|correspondence|attribution|feature|affinity|uncertainty|confidence) (?:heat[- ]?)?(?:maps?|matrices|weights?|visualizations?)|heat[- ]?maps?|embedding (?:space|visualization|distribution)|visualizations? of (?:the |learned |our |class |image |latent |spatial |visual |cross[- ]|self[- ])*(?:attention|activations?|embeddings?|features?|representations?|saliency|correspondences?))\b')
metric=re.compile(r'\b(?:computational costs?|accuracy|(?:accuracy|speed|quality|efficiency|time|memory|performance)[- /](?:throughput|accuracy|speed|quality|efficiency|time|memory|performance)|(?:wall[- ]clock |inference |running |training )time|runtime|latency|speed[- ]?up|throughput|peak memory|memory (?:footprint|usage|cost|consumption|overhead)|resource consumption|trade[- ]?offs?|rate[- ]distortion|scaling (?:law|curves?|behavior)|quantitative (?:evaluation|results|comparisons?|analysis)|roc (?:curves?|plot)|precision[- ]recall|precision (?:and|vs) recall|average precision|radar (?:plot|chart|diagram)|pareto (?:front|curve)|performance (?:gains?|of|comparison|on|as|vs|against|under|across)|(?:compression|efficiency|speed|performance|accuracy) comparisons?|user preference scores?)\b')
trend=re.compile(r'\b(?:training (?:progress|loss|steps?|dynamics|curve|iterations?|stability|process)|optimization (?:curves?|trajectory|dynamics)|pre[- ]training (?:steps?|iterations?)|loss landscapes?|learning curves?|convergence (?:speed|curves?|analysis|behavior)|versus epochs?|as (?:the )?training progresses)\b')
ablation=re.compile(r'\b(?:ablat\w*|hyper[- ]?parameters?|sensitivity (?:study|analysis|to)|parameter analysis|effect(?:s)? of (?:different|varying|changing|removing|the number|the choice|adding|using)|impact of (?:different|the number|varying|removing|the choice)|number of (?:layers|heads|blocks|tokens) on)\b')
temporal=re.compile(r'\b(?:videos?|video clips?|frames?|keyframes?|framewise|frame-by-frame|frame interpolation|optical flow|temporal consistency|motion (?:transfer|sequences?|estimation|prediction|capture))\b')
spatial=re.compile(r'\b(?:[34][ -]?d(?:gs)?|novel views?|view (?:synthesis|interpolation)|gaussian splatting|(?:rendered|rendering) (?:views?|quality|results?|comparisons?|images?)|point clouds?|radiance fields?|depth (?:maps?|estimation|completion)|mesh(?:es)?|multi[- ]view|surface reconstruction)\b')
restoration=re.compile(r'\b(?:denois(?:ed|ing)|super[- ]resolution|deblur(?:red|ring)?|derain(?:ing)?|dehaz(?:ed|ing)|demosaic\w*|low[- ]light|restored|image (?:restoration|enhancement|recovery|reconstruction|deraining|degradation)|(?:recovered|reconstructed|enhanced|degraded|noisy) images?|reconstruction (?:error|quality|results?))\b')
synthesis=re.compile(r'\b(?:text[- ]to[- ]image|image[- ]to[- ]image|(?:image|face|sample|layout) (?:generation|editing|translation|synthesis|inpainting)|(?:generated|synthesized|translated|edited|synthetic) (?:faces?|samples?|images?|examples?)|(?:editing|generation|stylization|inpainting|synthesis|style transfer) (?:results?|examples?)|images? (?:generated|synthesized|edited)|generative results|diffusion (?:outputs?|samples?))\b')
detection=re.compile(r'\b(?:(?:object |instance |semantic |part |panoptic )?(?:segmentation|tracking|detection|grounding|localization|saliency detection) (?:results?|performance|examples?|masks?|visualization|maps?|comparisons?|outputs?|prediction)|(?:predicted|segmentation|binary|ground truth|instance) masks?|detected (?:targets?|objects?|regions?)|bounding boxes|mask predictions?|segmented (?:regions?|objects?|images?))\b')
dialog=re.compile(r'\b(?:dialog(?:ue)?s?|(?:question|prompt|instruction|reasoning|answer) examples?|examples? of (?:the |our |different |model |generated |multi[- ]turn )*(?:prompts?|instructions?|questions?|conversations?|responses?)|(?:user|input) (?:prompts?|queries)|prompt (?:used|format|design|template|for)|(?:system|evaluation|judge) prompt|responses? of (?:the |different )?(?:vlms?|mllms?|llms?)|question[- ]answer pairs?|conversation with|multi[- ]turn conversation)\b')
qualitative=re.compile(r'\b(?:qualitative (?:results?|evaluation|examples?|comparison|analysis)|visual (?:comparison|results?|quality comparisons?)|comparison of visual|visually compare|visualizations? of (?:the |our )?(?:prediction|output|result)s?|comparison with (?:other|recent|state[- ]of[- ]the[- ]art|sota|existing|previous)|additional comparisons?|visual (?:examples?|illustrations?) of)\b')
benchmark=re.compile(r'\b(?:dataset|data set|data (?:curation|collection|annotation|generation|synthesis|construction|preparation)|annotation|benchmark|evaluation|testing|sampling) (?:pipeline|flow|structure|statistics|overview|procedure|process|workflow|protocol|setup|framework|scheme|distribution|design|construction|generation|curation)\b|\boverview of (?:our |the |the proposed )?[\w-]*bench(?:mark)?\b|\b(?:dataset statistics|sample distribution|data statistics|class distribution|annotation interface|annotation instructions|samples? from (?:our |the )?(?:proposed |[a-z0-9-]+ )?dataset)\b')
failure=re.compile(r'\b(?:failures?|failure (?:cases?|examples?|modes?)|failed (?:cases?|examples?)|typical errors?|error (?:analysis|examples?|cases?)|negative examples?|limitation(?:s)? of (?:our|the proposed)|incorrect (?:predictions?|answers?|responses?)|counterexamples?|unsuccessful (?:cases?|examples?))\b')
component=re.compile(r'^(?:(?:the |our |proposed |detailed |an? )|(?:illustration|diagram|design|structure|architecture|details?|overview|schematic) (?:of |for )){1,5}(?:[\w-]+ ){0,3}(?:block|layer|adapter|module|head|regularizer|objective|loss|encoder|decoder|tokenizer|attention mechanism)\b')
main=re.compile(r'^(?:(?:the |our |proposed |overall |system |model |network |method |high-level |end-to-end )*(?:architectur[e]|pipeline|framework|workflow|method overview|flowchart)\b|(?:overview|illustration|schematic|diagram) of (?:the |our |proposed |entire |overall |model |network |training |method |new ){1,5}(?:framework|architecture|pipeline|method|approach|model|network|system|workflow)\b|overall (?:scheme|diagram|structure|design) of )')
exclusion=re.compile(r'\b(?:alternative|baseline|existing|different|comparison|comparative|previous|ablation|example|data collection|prior (?:work|methods?|models?)|variations?|benchmark|datasets?|task definition|three types|various|survey|comparison|problem setting|related work|notation)\b')

def refine(f,lead,tasks):
    s=lead.lower().replace('–','-').replace('−','-').replace('‐','-')
    first=s[:95]
    label=f['category']
    paper=set(tasks)
    white=f['bg']=='白底'
    if benchmark.search(s[:65]) and not re.search(r'(?:architecture|framework|training and inference|overview) of (?:our|the proposed) (?:method|model|approach|framework|network)',first):return '数据与标注'
    if component.match(first) and not re.search(r'\b(?:entire|overall|framework|pipeline)\b',s[:54]):return '模块细节'
    if label=='方法主图':return label
    if main.match(first) and not exclusion.search(s[:58]) and f.get('page',1)<=7 and not re.search(r'\b(?:figure|representation|ablation|overview) of (?:different|three|four)|\b(?:loss|layers?|blocks?|adapters?|modules?|heads?|caters|versus)\b',s[:45]):
        if label not in ('消融与参数','数据与标注','局限与失败案例','模块细节') or re.search(r'\boverall\b|^overview of our |^the proposed (?:framework|architecture)',first):return '方法主图'
    if failure.search(first) and not re.search(r'\b(?:failure rate|failure probability)\b',first):return '局限与失败案例'
    if label=='局限与失败案例':return label
    if dialog.search(first) and not re.search(r'\b(?:attentions?|prompt tuning|attention maps?|ablation|embedding|feature space)\b',first):return '提示与问答'
    if representation.search(s) and not benchmark.search(first):return '表征可视化'
    if ablation.search(first):return '消融与参数'
    visual=bool(qualitative.search(s))
    if white and not visual:
        if trend.search(first) and not metric.search(s[:40]):return '训练与收敛'
        if metric.search(first) and label not in ('提示与问答','消融与参数','训练与收敛'):return '性能与效率'
        if re.search(r'\b(?:scaling curves?|error rate|accuracy score|[a-z]+ score vs|performance under|performance for)\b',first):return '性能与效率'
        if re.search(r'\b(?:inference|attention|loss|training|network|model|transformer|decoder|tokenizer|encoder|alignment|fusion) (?:framework|mechanism|architecture|diagram|schematic|module|process|block|pipeline)\b',first):return '模块细节'
    if re.search(r'\b(?:3d|geometric|geometry|mesh|surface|volumetric|3-d) reconstruction\b',s):return '三维效果'
    if re.search(r'\b(?:attention of (?:clip|the|our)|location embeddings|activation patching|attribution maps?)\b',s):return '表征可视化'
    if label in ('提示与问答','消融与参数','训练与收敛','表征可视化'):return label
    if detection.search(s) and not re.search(r'\b(?:metric|efficiency|accuracy|curve|protocol)\b',first):return '检测与分割结果'
    if visual or label in ('定性对比','样例与预测','三维效果','生成与编辑效果','视频与运动','复原效果') or not white:
        if restoration.search(s) and ('图像复原' in paper or not spatial.search(s) and not temporal.search(s) and not re.search(r'sampling|diffusion step|generat|network|latent|timestep|representations?|training dynamics?|geometry|activation|sensor signal|motion',s)):return '复原效果'
        if temporal.search(s) and ('视频' in paper or re.search(r'\b(?:video frames?|frame sequences?|video generation|optical flow|motion sequences?|temporal consistency)\b',s)):return '视频与运动'
        if spatial.search(s) and ('3D 视觉' in paper or not white):return '三维效果'
        if synthesis.search(s) and not re.search(r'\b(?:metrics|efficiency|training data|dataset construction)\b',first):return '生成与编辑效果'
        if visual or not white:
            for task,kind in (('图像复原','复原效果'),('分割','检测与分割结果'),('跟踪','检测与分割结果'),('视频','视频与运动'),('3D 视觉','三维效果'),('生成与编辑','生成与编辑效果')):
                if task in paper and (visual or label=='样例与预测' and re.search(r'\b(?:results?|outputs?|samples?|qualitative|ours|ground truth)\b',s)):return kind
        if visual and label not in ('检测与分割结果','复原效果','生成与编辑效果','三维效果'):return '定性对比'
    if label=='视频与运动' and not temporal.search(s) and '视频' not in paper:
        if re.search(r'\b(?:comparison|vs|existing|versus|compared|baselines?)\b',s):return '定性对比'
        if re.search(r'\b(?:architecture|layer|block|encoder|decoder|framework|module|tokenizer)\b',first):return '模块细节'
        return '问题与动机' if f.get('page',1)==1 else '样例与预测'
    if label=='三维效果' and not spatial.search(s) and '3D 视觉' not in paper:
        if '图像复原' in paper or '成像与压缩' in paper:return '复原效果'
        if '视频' in paper:return '视频与运动'
        if '生成与编辑' in paper:return '生成与编辑效果'
        return '定性对比' if visual else '样例与预测'
    return label
