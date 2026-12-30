import re

RULES=[
    ('跟踪',r'\btrack(?:er|ers|ing)\b|trajectory (?:prediction|forecasting)'),
    ('视觉检索',r'\bre[- ]?identification\b|\bre[- ]?id\b|(?:visual|image|video|person|vehicle|fashion|object|scene|sketch|text[- ]to[- ]image|cross[- ]modal|multimodal|multi[- ]modal|fine[- ]grained|moment|instance|shape|place|photo)(?:[- ]text|[- ]image|[- ]based|[- ]video|[- ]language)? (?:retrieval|search)\b|visual place recognition|\bretrieving (?:image|video)s?\b'),
    ('图像匹配',r'\b(?:local feature|feature|image|patch|keypoint|point cloud|semantic|stereo|cross[- ]view|template|graphical) matching\b|\b(?:image|point cloud|multi[- ]modal|medical|scan|deformable|rigid) registration\b|(?:dense|pixel|semantic|image|point|visual|geometric|feature) correspondences?\b|\b(?:keypoint|interest point) (?:descriptor|detection|matching)|homography estimation'),
    ('图像复原',r'denois|deblur|dehaz|rain removal|derain|restoration|super[- ]?resolution|low[- ]light|desnow|demosaic|image enhancement|raw[- ]to[- ]rgb'),
    ('分割',r'segment|matting|mask generation|panoptic|salien(?:cy|t) (?:object|detect)|segment anything'),
    ('检测',r'detect|(?:visual|phrase|object|temporal|3d|video|image)[- ]grounding|localiz|counting|object discovery|region proposal|text spotting'),
    ('3D 视觉',r'\b[34]d(?:gs)?\b|gaussian splat|nerf\b|neural radiance|point cloud|novel view|(?:human|object|scene|surface|face|geometry|mesh) reconstruc|depth (?:estimation|completion|prediction)|multi[- ]view|structure[- ]from|stereo|mesh\b|lidar|photogram|slam\b|\bpose estimation|visual geometry|view synthesis'),
    ('视频',r'video|action recognition|action anticipation|motion (?:synthesis|predict|generation)|frame interpolation|optical flow|temporal action'),
    ('生成与编辑',r'synthesis|generati(?:on|ve|ng)|diffusion|inpaint|editing|stylization|text[- ]to[- ]image|image[- ]to[- ]image|style transfer|\bgan[s]?\b|controllable generation'),
    ('多模态视觉',r'vision[- ](?:and[- ])?language|language (?:and )?vision|language[- ]conditioned|\bv[ql]m|multimodal|multi-modal|mllm|visual question|visual (?:reasoning|instruction|language|dialog)|\bvqa\b|caption|image[- ]text|vision[- ]text|(?:text|language)[- ]guided|visual prompt|cross[- ]modal|llava|image[- ]grounded|vision[- ]and[- ]text|visual token pruning|image question|audio[- ]visual'),
    ('视觉基础模型',r'foundation model|\bclip\b|vision transformer|visual pre[- ]?train|vision model|dinov[23]|vision (?:encoder|backbone)|large vision|visual mamba|visual token pruning|segment anything|visual backbone|vision mamba|vision tasks|\bvit\b'),
    ('分类与识别',r'recogni|classifi|few[- ]shot (?:image |visual )?(?:learning|adaptation)|fine[- ]grained (?:learning|categories)|identification|categorization|biometric|face verification'),
    ('场景文字与文档',r'\bocr\b|scene text|text (?:spotting|recognition|detection|removal)|handwrit|chart (?:reasoning|analysis|understand|question)|document (?:layout|parsing|understand|question|analysis)|visual document|document image|table (?:extraction|recognition|understanding)'),
    ('医学影像',r'medical imag|ct scan|mri\b|sonogra|ultrasound|histo[- ]?path|retinal|endoscop|disease grading|whole[- ]slide|fundus|pathology|polyp|radiolog|pathological image|x[- ]?ray|tumou?r|colonoscopy|surgical video|gland segmentation|dermoscop'),
    ('遥感',r'remote[- ]sensing|satellite (?:data|image|scene)|earth[- ]observation|aerial (?:image|object|view|photo)|hyperspectral (?:image|remote)|synthetic aperture radar'),
    ('视觉表征',r'representation|self[- ]supervi|feature|contrastive|pre[- ]train|embedding|distillation|transfer learning|tokeniz|backbone|domain (?:adapt|generali)|adaptation|continual learning'),
    ('具身与驾驶',r'driving|vehicle|embodied|robot|navigation|grasp|manipulat|autonomous|egocentric'),
    ('成像与压缩',r'imaging|camera|photograph|(?:image|video|neural|feature) compression|image quality|watermark|image coding|image processing|image signal process|image fusion|sensor|event[- ]based|color constancy|illumination|optical (?:imaging|design)|hologra|exposure fusion|image hiding'),
    ('人体与姿态',r'\bhuman[- ](?:body|motion|action|pose|face|part|shape|mesh|reconstruction|parsing|video|object|detection|activity)|\bhand[- ]|facial|\bpose\b|gaze|avatar|\bbody\b|gesture|skeleton|emotion|facial expression|micro[- ]expression|face (?:recognition|detection|generation|restoration|swapping|alignment|synthesis|animation)|talking head'),
    ('数据与评测',r'benchmark|dataset|data set|evaluation|evaluating|survey|data curation'),
    ('可靠视觉',r'robustness|adversarial (?:example|perturbation|defen|attack|robust)|out[- ]of[- ]distribution|anomaly|backdoor|attack|privacy|explainab|fairness|uncertainty|trustworth|poison|interpretability|hallucination|forgery|deepfake')
]
RX=[(name,re.compile(pattern,re.I)) for name,pattern in RULES]

def tasks(title,abstract=''):
    hits=[name for name,rx in RX if rx.search(title)]
    if re.search('visual geometry|geometric 3d|scene geometry',title,re.I) and '3D 视觉' not in hits:
        hits.insert(0,'3D 视觉')
    if not hits:
        hits=[name for name,rx in RX if rx.search(abstract[:650])]
    return hits[:4] or ['视觉学习']
