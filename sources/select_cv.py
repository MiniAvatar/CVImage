import collections
import csv
import gzip
import json
import re
from urllib.parse import urlsplit

from ingest import BASE, export, norm, lines
from curation import VERSION_GROUPS

def rule(text):
    return re.compile(r'\b(?:'+text+r')\b',re.I)

REJECT = re.compile(r'(?:\bwithdrawn\b|\bretract(?:ion|ed)\b|\berratum\b|^(?:(?:author|publisher|editorial) )?(?:addendum|obituary|corrections?|corrigendum|editorial|guest editors?|preface|front matter|call for papers|editor.in.chief|introduction to the special issue|reviewers? for|index of|table of contents|proceedings of the|in memoriam)\b)',re.I)
EXCLUDE = rule(r'computer vision syndrome|vision statements?|a vision (?:of|for)|(?:our|future) vision|vision paper|social segmentation|time series segmentation|dialogue segmentation|speech segmentation|network segmentation|market segmentation|document image of the year|disk images?|container images?|satellite networks?|codec selection|segmentation of text|protein folding|3d genom\w*|3d molecul\w*|3d rna|3d protein\w*|3d chip\w*|3d (?:integrated circuits?|ics?|transistors?|drams?|nand|memory|packing)|3d printing|graph visualization|visual analytics|visual programming|visual (?:analysis|exploration) of|visual (?:interface|tool|framework) for|vision impairment|visual impairments?|visually impaired|video conferencing|video streaming|streaming video|video codecs?|visual studio|video lectures?|adaptive bitrate|http adaptive streaming|video traffic|quality of experience|video games?')
CORE = rule(r'images?|imagery|imaging|vision|videos?|object detections?|object discovery|object counting|object reidentification|visual(?:ly)?|multi view stereo|stereo matching|stereo vision|stereo depth|depth estimat\w*|depth maps?|depth complet\w*|optical flow|scene flow|scene understanding|scene parsing|scene reconstruction|scene representations?|scene graphs?|scene (?:synthesis|generat\w*|editing)|novel view|view synthesis|view interpolation|view generation|multi view reconstruction|multi view geometry|structure from motion|shape from shading|photometric stereo|radiance fields?|nerfs?|gaussian splatt\w*|[34]dgs|3d gaussians?|[34]d (?:generat\w*|objects?|avatar\w*|humans?|shape\w*|scenes?|geometry|understanding|reconstruction|representations?|models?|semantic\w*|detection|editing|motion|perception|content|assets?|mesh\w*|tracking|faces?|point\w*|grounding|rendering|segmentation|spatial|synthesis|animation|aware|human\w*|scans?|localization|pose)|(?:text|single view|sketch) to [34]d|point clouds?|lidar|monocular|object tracking|target tracking|face (?:recognition|verification|forgery|swapping|detection|restoration|generation|synthesis|anti spoofing|liveness|editing|alignment|parsing|aging|de identification|reenactment|frontalization|anonymiz\w*)|facial (?:action\w*|expressions?|recognition|landmarks?|motion|animation|attributes?|manipulation|forgery|editing|reconstruction|reenactment)|deep ?fakes?|person re (?:id|identification)|person search|gait recognition|pedestrian\w*|pose (?:estimat\w*|tracking|recovery|detection|forecasting)|action (?:detection|recognition|localization|segmentation|anticipation)|human object interaction\w*|human meshes?|human motion\w*|motion capture|motion (?:synthesis|generation|editing)|motion blur|handwritten|handwriting|scene text|text spotting|text recognition|optical character recognition|ocr|document (?:understanding|layout|parsing|analysis)|screen understanding|lane detection|autonomous driving|bird s eye view|bev perception|occupancy prediction|camera\w*|remote sensing|hyperspectral|satellite (?:photo\w*|observations?)|segmen\w* anything|(?:instance|semantic|panoptic|camouflaged object|salient object|medical|tumor|lesion|organ|nuclei|polyp|anomaly|cell|vessel|brain|skin|lung|retinal|defect) segmentation|salient object\w*|camouflaged object\w*|keypoint\w*|saliency detection|fine grained recognition|low light|dehazing|deraining|deblurring|demosaicking|inpainting|outpainting|neural rendering|inverse rendering|differentiable rendering|photorealistic|text to [23]d|pixel\w*|photographs?|photo editing|photo retouching|photography|style transfer|vqa|vlms?|mllms?|multimodal large language models?|large multimodal models?|text guided diffusion|text to motion|stable diffusion|diffusion transformers?|clip(?: based| models?)?|dino[v0-9]*|vit[s]?|imagenet|coco dataset|resnet\w*|swin transformers?|convolutional (?:neural )?networks? for (?:image|object|segmentation)|whole slide|computer aided diagnosis|histopatholog\w*|retinal fundus|x ray|computerized tomography|computed tomography|magnetic resonance imaging|pathology slides?|visual grounding|referring expression\w*|multimodal grounding|talking head\w*|talking face\w*|human avatars?|human body reconstruction|virtual try on|fashion retrieval|visual question answering')
HARD = rule(r'images?|videos?|computer vision|vision language|visual question answering|visual grounding|visual representations?|visual features?|visual tokens?|visual reasoning|visual perception|visual understanding|visual recognition|vision transformers?|visual instruction|visual navigation|image captioning|vision models?|visual generation|visual hallucinations?|point clouds?|object detection|image generation|camera calibration|medical imaging|visual object tracking|monocular depth|visual odometry|computer vision models?|visual encoders?|visual prompts?|visual inputs?|visual tasks?|vision tasks?|vision encoders?|visual concepts?|visual domains?|visual fidelity|3d scenes?|3d objects?|vlms?|text to image|text to video|large vision|visual language|pixels?|mri reconstruction|human pose|optical flow|view synthesis|scene graph\w*|gaussian splatting|salient objects?|semantic segmentation|instance segmentation|remote sensing|person re identification|semantic masks?|neural rendering|diffusion based image|multimodal perception|vision and language|video understanding')
WEAK = rule(r'multi ?modal\w*|cross modal|grounding|visualiz\w*|3d|4d|rendering|depth|motion|trajectory|localization|tracking|scene\w*|recognition|restoration|saliency|detection|anomaly|segmentation|reconstruction|representation|diffusion|generative|avatar\w*|denoising|classification|transformers?|photometric|perception|resolution|rgb|mri|ct|ultrasound|editing|registration|super resolution|vton|vla\w*|robot\w*|drones?|driving|uav\w*|contrastive learning|style transfer|distillation|zero shot|few shot|adversarial examples?|distillation|continual learning|test time adaptation|self supervised learning|masked autoencoders?|optical|convolutional|object\w*|captions?|perceptual|radiolog\w*')
DIRECT = rule(r'object detection|instance segmentation|semantic segmentation|face recognition|image to image|image generation|text to image|video generation|text to video|image segmentation|vision language|image reconstruction|image restoration|medical imaging|images?|computer vision|object tracking|visual question answering|image classification|image super resolution|image editing|video understanding|image processing|image denoising|vision transformers?|point clouds?|vision models?|radiance fields?|monocular depth|optical flow|camera pose|3d reconstruction|gaussian splatting|visual object tracking|image retrieval|text to 3d|vision and language')
EDGE = rule(r'adversarial|instruction|alignment|model\w*|clip|medic\w*|vlms?|vqa|mllms?|grounding|generat\w*|retrieval|reasoning|understanding|hallucination\w*|spatial|navigation|perception|learning|vision|recognition|transformer\w*|diffusion|localiz\w*|editing|representation\w*|understanding|camera\w*|classif\w*|synthesis|segmentation|detection|dehazing|restoration|representation\w*')
FIELDS = {'IJCV','TIP','TPAMI','TMM','ACM MM','TOG','TVCG','SIGGRAPH'}
PROTECT = rule(r'images?|videos?|object detection|image editing|computer vision|segmentation|vision language|object tracking|optical flow|gaussian splatting|point cloud\w*|visual (?:question|understanding|perception|reasoning|features?|recognition|grounding|navigation|generation|representation|token\w*)|vision transformer\w*|depth estimation|visual language')
NONVISUAL = rule(r'nlp|time series|text classification|user behavior|symbolic music|audio|music|speech|acoustic|sound|stock\w*|epidemic\w*|rainfall|financial|spatiotemporal forecasting|drug\w*|peptid\w*|molecul\w*|genome\w*|dna|proteins?|molecules?|rna|chemic\w*|graph classification|traffic forecasting|eeg|ecg|piano|tabular|quantum|speech enhancement|noise cancellation|signal demodulation|speaker\w*|wireless|network traffic|radar tracking|opinion mining|question generation|recommender systems?|sequential recommendation|social network\w*|text to speech|speech recognition|text style transfer|point processes?|molecular design|knowledge graph\w*|forecast\w*|llm agents?|textual reasoning|language translation|machine translation|e commerce|clinical notes?|power (?:systems?|grids?)|methylation|music generation|poetry|theoretical analysis|brain signals?|token pruning for llms|dataset distillation for llms|visual cortex|image of god')
WEAK_TERM = rule(r'vision|visual|visually|clip|vits?|dino[v0-9]*|stable diffusion|diffusion transformers?|resnet\w*|pixel\w*|mllms?|multimodal large language models?|large multimodal models?|text recognition|visual|camera\w*|action recognition|style transfer|target tracking|motion capture|mri|deep ?fakes?|imaging|document analysis')
CV_ONLY = rule(r'medical image|video|motion|photometric|segmentation|deblurring|pose|reconstruction|recognition|depth|scene|faces?|object|deformable|tracking|image|pixel|rendering|generation|stereo|shape|photographs?|detection|features?|alignment|classification|editing|multimodal|graph matching|point|registration|neural architecture|super resolution|diffusion|attention|domain adaptation|contrastive|open vocabulary|self supervised|keypoint\w*|transformer\w*|cross modal|data augmentation|deformable|denoising|gaze|light fields?|photographic|illumination|contrast enhancement|voxel\w*|optical|shadow|geometry|3d|4d|texture\w*|inpainting|neural fields?|distill\w*|saliency|multi view|aerial|lidar|few shot|zero shot|metric learning|incremental learning|continual learning|representation learning|domain generalization|robustness|re identification|shapes?|depth|sketch\w*|surface\w*|diffusion|human|body|person|dynamics|context|reflection|matting')
SPECIALIZED = rule(r'video (?:coding|compression)|video service|streaming|video delivery|video quality of experience|image coding|image compression|visual impair\w*|optical sensors?|image sensors?|image resizing|human vision|visual attention|visual stimuli|vision science|visual search|visual cortical|visual system|visual working memory|vision disorders?|visual perception|visual complexity|visual design|human visual|visual cues|visual media|visual arts?|visual communication|visual narratives?|visual literacy')

def token(text):
    return ' '.join(re.sub(r'[^a-z0-9]+',' ',text.lower()).split())

PRIMARY=FIELDS|{'ICLR','ICML','NeurIPS','AAAI','IJCAI','ACL','JMLR','VR','TIFS','TDSC','SIGIR','KDD','WWW','AI'}
NARROW=rule(r'image (?:recognition|classification|understanding|quality|restoration|editing|generation|segmentation|synthesis|enhancement|reconstruction|retrieval|forgery|analysis|caption\w*|matching|translation|compression|detection|localization|inpainting|deblurring)|text to image|video (?:classification|recognition|object|anomaly|grounding|retrieval|understanding|generation|segmentation|synthesis|caption\w*|editing|analysis|summarization|question answering|action|retrieval|temporal|object detection)|object (?:detection|recognition|tracking|segmentation|counting)|(?:image based|open vocabulary|instance|semantic|panoptic|medical|lesion|cell|tumor|polyp|retinal) segmentation|optical flow|hand pose|body pose|human pose|pose estimation|face (?:recognition|detection|synthesis|generation|anti spoofing|verification|swapping)|face forgery|deep ?fakes?|visual (?:recognition|question answering|reasoning|tracking|localization|grounding|understanding|navigation|search|data extraction|odometry)|gaussian splatting|novel view|3d (?:reconstruction|generation|segmentation|objects?|scenes?)|radiance fields?|vision language|vision transformer\w*|medical image|microscopy images?|microscopic images?|camera pose|depth estimation|vision based|point clouds?|vlms?|mllms?|text to video|person re identification|autonomous driving|video to text|segmen\w* anything|vision models?|visual representation\w*|vision encoders?|detection in images|remote sensing (?:image|imagery)|monocular|image to text|optical character recognition|event camera\w*|visual prompting|image recognition|object tracking')
FOCUS=rule(r'visual (?:tracking|anomaly detection|object|grounding|recognition|trajectory|question answering|retrieval|reasoning|perception|place recognition|localization|action|feature\w*|prompt\w*|token\w*|representation\w*|knowledge|understanding|instruction|navigation|reconstruction|hallucination\w*|backbone\w*|foundation model\w*|language model\w*|relation\w*|odometry)|vision (?:based|language|transformer\w*|foundation model\w*|encoder\w*|model\w*|and language|text|action)|image and video|streaming video (?:understanding|generation|analysis|question answering|captioning|reasoning|retrieval|grounding)|pansharpening|person reidentification|sign language (?:recognition|generation|translation)|gaze estimation|human activity recognition via video|hand mesh\w*|3d (?:semantic|occupancy|pose|scene|geometry|shapes?|panoptic|reconstruction|hand|representation|affordance|generation|content|synthesis|objects?|faces?|facial|human|point\w*|shape\w*|understanding|geometric|avatar\w*|mesh\w*)|mri (?:reconstruction|segmentation)|ct (?:reconstruction|segmentation)|super resolution|human motion|hdr (?:imaging|reconstruction)|video (?:compression|representation\w*|understanding|captioning|coding|restoration|temporal|encoding|object tracking|generation|editing|synthesis|localization|retrieval|action|anomaly|question answering|multimodal)|resolution enhancement|image (?:quality|compression|coding)|panoramic (?:images?|videos?)|open vocabulary (?:segmentation|detection)|sam [23]|camouflage detection|shade removal|shadow removal|segment anything|open world object|lane (?:marking|detection)|medical (?:volume\w*|segmentation)|handwritten (?:detection|recognition)|object re identification|gaze following|facial privacy|document layout|visual encoders?|spatial grounding|synthetic aperture radar image\w*|stereo matching|view synthesis|radiance fields?|gaussian splatting|3dgs|motion deblurring|detection in videos?|zero shot (?:object|image)|object hallucinations?|white balance|neural rendering|vision only|multiview reconstruction|video analytics|medical report generation|radiology report generation|whole slide|camouflaged objects?|counting objects?|simultaneous localization and mapping|texture synthesis|sketch generation')
OFF=rule(r'time series|time series forecasting|software architecture|software testing|time series classification|eeg classification|wifi based|packet loss|data delivery|edge assisted|cpu gpu|storage system|visual studio|wireless radiance|radio frequency data|satellite communication\w*|beamform\w*|political|cybersickness|online learning platform\w*|transmission (?:rates?|allocation|scheduling)|image transmission|semantic communications?|optical wireless|communication for video|mobile video streaming|immersive video streaming|video streaming optimization|social media (?:platforms?|campaigns?)|symbolic full song|video to music|image to music|time series prediction|satellite network\w*|traffic prediction|stock forecasting|video games?|online education|voting|speaker recognition from audio|gait recognition using wifi|vision for|vision of|visions of|a vision|visual analytics|physiological signals?|eeg based|wifi sensing|mmwave radar|acoustic sensing|rfid|graph visualization|image viewer|code editors?|3d printer\w*|citation analysis|visual narrative\w*|pedestrian road crossing|indoor positioning|gaze interfaces?|eye tracking study|mixed methods study|interview study|perceptions of|application of gamification|lecture videos?|web videos? for|blockchain based|social networks?|visual impairments?|image sharing|image storage|capturing csi|multicast|traffic engineering|video ads?|content moderation on|time series to images|time series to image|signal demodulation|music composition|video consumption|edge offloading|computation offloading|content caching|video on demand|quantum key|biological vision|visual cortex|visual neuroscience|vision problems in|drug discovery|3d molecules?|recommender system\w*|vision for future|molecular generation')
MISC=rule(r'theory|generalization bounds?|memorization capacity|attention complexity|quantum|language model pretraining|time series|graph learning|molecular|brain signals?|text only|text diffusion|diffusion for text|adversarial text|causal inference|speech|transformers? for (?:text|graphs?|tabular)|continuous optimization|offline reinforcement learning|graph imaging|stochastic optimization|mechanistic interpretability of large language models|compressing large language models|graph classification|language modeling|tokenization of text')
DEC_2027=set('12306 21419 02370 10468 10987 11311 14733 17201 17984 18211 18338 18674 21914 23209 24339 32703 33088 34107 34281 34654 40753 43016 43352 18177 44510 01702 01731 02439 03213 05508 05520 06766 07476 07516 07968 08723 10175 10305 10632 11223 12422 12513 12581 14158 14178 14380 14691 15437 16092 16255 16686 17838 18304 19564 19907 20632 21156 21353 21705 21756 23555 24100 24290 24425 25006 26002 26257 26562 27171 28023 28135 28162 29882 29959 30010 32010 33069 33114 33503 34061 34254 34863 35468 36204 36278 36310 36641 37311 37383 38162 38173 38729 39032 39371 39466 40301 41484 41753 42019 42526 42631 42877 43136 43825 44491 44574 05248 10577 18237 30178 30646 32616 35743 37560 43639'.split())

UX_DOMAINS={'TVCG','IEEE VIS','CHI','VR','UIST','TOCHI','CSCW','IJHCS','UbiComp'}
UX=rule(r'accessibility|user (?:study|interface|experienc\w*|research)|profiles?|judg\w*|embodied|behavior|selection|assistive|spatial interaction|object manipulat\w*|awareness|cognitive|gaze contingent|distance (?:judgment|perception)|visually|visualiz\w*|auditory|understanding how|effects?|impact|learning to|elicitation|empirical evaluation|visual|perception|eye tracking|social presence|3d object\w*|object transition\w*|human factors|human performance|reality|perce\w*|sensitiv\w*|reading|vortex|blendshape|ar (?:targets?|devices?)|eyes?|ethic\w*|low vision|congruen\w*|exploratory analysis|deaf|disability|head gaze|color vision|surface offsetting')
UX_KEEP=rule(r'gaze aware|scene interpretation|depth completion|3d perception|task type recognition|large multimodal models?|visual gait|human motion|camera\w*|vision models?|semantic editing|live shared view|scene generation|3d object (?:reconstruction|retrieval)|model generation|chart question answering|multimodal semantic|foveated rendering|hand tracking|generative model\w*|multimodal large language models?|multimodal (?:learning|classification|retrieval)|cross modal retrieval|computer vision|vision language|visual object|visual (?:recognition|search models?|tracking|odometry|understanding|features?|localization|prompt learning|question answering|grounding|semantic|caption\w*|hallucinations?)|neural rendering|visual slam|clouds?|gaussian splatting|gaussians?|3dgs|3d generation|3d (?:reconstruction|human|face|point|pose|mesh)|face recognition|novel view\w*|radiance fields?|text to (?:image|video|3d)|detection network\w*|monocular|depth estimat\w*|photorealistic|image\w*|videos?|eye movement prediction|object (?:tracking|detection|classification|recognition|grounding)|re identifi\w*|motion capture|motion generation|mesh reconstruction|facial (?:animation|motion|expressions?)|pose estimation|occupancy prediction|deepfake\w*|machine learning for|lidar|slam|(?:self )?supervised (?:tracking|gaze)|ai driven gaze tracking|eye tracking (?:model\w*|estimation)|gaze (?:prediction|estimation|redirection)|visual field attention|optical flow|autonomous driving|virtual try on|view synthesis|medical imaging|shape (?:generation|understanding)|generative (?:ai|3d)|neural networks?|vlms?|mllms?|face synthesis|text to motion')
def ux_check(p):
    title=token(p['title'])
    if p['venue'] in UX_DOMAINS and re.search(r'\b(?:thematic analysis|audit study|scenario based role play|barriers and opportunities|human dependence|social attitudes|user need for explanations|investigating trust|qualitative study of|trust in automation|evidence accumulation models|journalists behavior)\b',title):
        return True
    return p['venue'] in UX_DOMAINS and UX.search(title) and not UX_KEEP.search(title)

def relevant(p):
    title=token(p['title'])
    venue=p['venue']
    if re.search(r'\bclip\b',title) and re.search(r'\b(?:ppo clip|remove then clip|clip and verify|clip gradients?|clipping|clipped gradients?|byzantine robust\w*|clip aggregation)\b',title) and not re.search(r'\b(?:vision|visual|images?|videos?|vlms?|multimodal|contrastive language image|pixels?|[34]d generation)\b',title):
        return 0,'optimization or domain clipping, unrelated to visual CLIP'
    if p.get('arxiv') in {'2612.13080','2612.11081'} or 'asp dac' in token(p.get('announcement','')):
        return 0,'nonvisual or wrong meeting'
    if REJECT.search(p['title']) or re.match(r'^(?:guest editorial|editor s note|note from the editor|introduction to (the )?special|in appreciation|call for|special issue on|special section on|letter from the|reply to |comment on|comments on|a response to|correction to|tribute to|foreword|authors? reply)\b',title) or not p['source'] or not p['authors']:
        return 0,'invalid record'
    cv='Computer Vision' in p.get('topic','') or 'Computer Vision' in p.get('track','')
    match=CORE.search(title)
    if venue=='IJCV':
        return 5 if match else 4,'vision journal'
    if venue in {'ICSE','ISSTA','ASE','OOPSLA','TSE','TOSEM','PLDI','FSE','POPL'}:
        if 'semantic segmentation for vulnerability detection' in title:
            return 0,'software analysis without visual input'
        if 'autonomous driving' in title and not re.search(r'\b(?:visual|vision|images?|videos?|optical|cameras?|object detection|lidar|point clouds?|perception|detection models?|multimodal|multi modal|sensor fusion|segmentation|lane detection|pedestrian detection|synthetic scenes?|depth maps?)\b',title):
            return 1,'software testing without clear visual modality'
    if re.search(r'\b(?:mmwave|wifi|wi fi|bluetooth|rf radiance|radio experts|radio wave|radio frequency|uwb|acoustic|imu|inertial|radar based heartbeat|heart rate sensing)\b',title) and not re.search(r'\b(?:images?|videos?|vision|visual|lidar|cameras?|multimodal|fusion|cross modal\w*|rgb|optical|slam|satellite|sar|remote sensing|synthetic aperture|point clouds?|3d object detection|3d reconstruction|radiology|ultrasound|medical imaging)\b',title):
        return (1,'signals without clear visual modality') if match or cv else (0,'outside vision')
    if ux_check(p):
        return (1,'human perception or interaction boundary') if match or WEAK.search(title) or CV_ONLY.search(title) else (0,'outside vision')
    if re.search(r'\b(?:time series|network traffic|communication systems?|eeg classification|stock forecasting|speech recognition|beamforming|spam detection|epileptic seizure|wearable sensors?|wireless signals?|stock prediction|user behavior|wifi sensing|digital twin networks?|predicting network demand|electrocardiograms?|arrhythmia detection|text embeddings?|drug target|anomaly detection for (?:industrial )?(?:networks?|sensors?)|rul prediction|recommender systems?|power grids?|cryptography|protein folding|3d protein|3d molecular|rna geometry|graph diffusion for molecules?|stock market|electricity forecasting|traffic flow forecasting|rainfall forecasting)\b',title) and not NARROW.search(title):
        return 0,'other field'
    if p.get('arxiv','').startswith('2612.') and p['arxiv'][5:] in DEC_2027 and 'cs.CV' in p.get('categories',[]):
        return 4,'author category and reviewed vision title'
    if OFF.search(title) and not re.search(r'\b(?:text to image|object detection|object tracking|face recognition|image segmentation)\b',title):
        return 1,'neighboring domain'
    if venue not in PRIMARY and not NARROW.search(title):
        return (1,'other venue boundary') if match else (0,'nontarget')
    if EXTRA.search(title) and not re.search(r'\b(?:satellite communications?|channel model|music generation|signals?|for text only|language modeling|non visual|speech recognition|biological systems?|gene expression)\b',title):
        return 4,'visual task or model '+EXTRA.search(title)[0]
    if venue in FIELDS and FIELD_ONLY.search(title) and not NONVISUAL.search(title):
        return 4,'field venue and visual task'
    if FOCUS.search(title) and not re.search(r'\b(?:3d printing|protein|graphs? for|dna|turbulence|quantum|astronomical|instrumentation|software engineering|semantic communications|wireless communication|farming simulator)\b',title):
        return 5,'title '+FOCUS.search(title)[0]
    if venue in {'AAAI','IJCAI','ICLR','ICML','NeurIPS','ACL','KDD','WWW','AI','JMLR'} and MISC.search(title) and not NARROW.search(title):
        return (1,'generic model or application') if match or cv else (0,'nontarget')
    if 'cs.CV' in p.get('categories',[]) and re.search(r'\b(?:multimodal|3d|4d|image\w*|vision|visual|camera|editing|segmentation|generation|detection|retrieval|video\w*|[a-z]+vlm|sam\d?)\b',title):
        return 4,'cs.CV category and visual task'
    if EXCLUDE.search(title) and not (DIRECT.search(title) and not re.search(r'\b(?:container image|disk image|video streaming|video traffic|vision syndrome|text segmentation|visual analytics)',title)):
        return 1,'ambiguous field'
    if NONVISUAL.search(title) and not PROTECT.search(title):
        return (1,'neighboring domain') if match or cv else (0,'nontarget')
    if match and not WEAK_TERM.fullmatch(match[0]) and not SPECIALIZED.search(title):
        return 5,'title '+match[0]
    if cv:
        return 5,'official computer vision track'
    if match and PROTECT.search(title) and not SPECIALIZED.search(title):
        return 5,'title '+match[0]
    if match and venue in FIELDS and (CV_ONLY.search(title) or match[0] in ['mllm','mllms','deepfake','deepfakes','camera','cameras','style transfer']):
        return 4,'visual task in field venue'
    if venue in ('TPAMI','TIP','ACM MM','TMM','TOG','TVCG','SIGGRAPH') and re.search(r'\b(?:segmentation|demosaicking|image (?:coding|compression)|matting|super resolution|shape (?:completion|generation)|face (?:recognition|synthesis)|exposure fusion|shadow removal|multi view stereo|multi view reconstruction|hdr reconstruction|rendering|semantic correspondence|texture synthesis|point cloud|event based|camera pose|depth prediction|keypoint\w*|texture map\w*|texture transfer|head pose|action prediction|gaze estimation|sketch recognition|underwater enhancement|stereo matching|re identification|person retrieval|tracking by detection|3d (?:registration|vision|reconstruction|occupancy))\b',title):
        return 4,'specific visual task'
    if match and EDGE.search(title) and not SPECIALIZED.search(title) and match[0] not in ('motion capture','target tracking','text recognition','diffusion transformers','style transfer'):
        return 4,'visual model or task'
    if match or WEAK.search(title):
        abstract=token(p.get('abstract',''))
        if abstract:
            terms=set(HARD.findall(abstract))
            if len(terms)>=2 and DIRECT.search(abstract[:630]) and (EDGE.search(title) or match):
                return 3,'abstract and task'
            if len(terms)>=3 and DIRECT.search(abstract):
                return 3,'abstract and multiple visual terms'
            if match or DIRECT.search(abstract):
                return 1,'abstract boundary'
        if match or venue in FIELDS and CV_ONLY.search(title):
            return 1,'title boundary'
    return 0,'weak or no evidence'

EXTRA=rule(r'videoqa|video llms?|t2i|t2v|i2v|text2image|text2video|video2text|llava|qwen (?:vl|vl2)|clip (?:model\w*|for|pretraining|adapter\w*|adaptation|features?|prompts?)|(?:adapting|fine tuning|training|prompting|improving|distilling|rethinking|enhancing|understanding) clip|dinov[23]|dino v[23]|tuning vision|vla (?:model\w*|polic\w*|learning)|multimodal (?:llms?|large language models?|foundation models?|understanding|visual|hallucination\w*)|document question answering|visual speech|audio visual (?:event|segmentation|localization|correspondence|understanding|grounding|learning|synchronization|navigation|emotion|representation)|diagram question answering|chart (?:reasoning|understanding|question answering)|3d (?:cross modal|domain generalization|action|perception|semantic|point|pointcloud|registration|avatar|human body|human pose|graphics|rendering|embodied|localization|remote sensing|anomaly|instance|face|scenes?|generation|multi object|spatial|panoptic|hoi|semantic segmentation|stereo|dance|multimodal|grasping|instance segmentation)|rgb d|rgb t|monocular depth|scene geometry|place recognition|bev|homography estimation|gaze (?:tracking|following|prediction)|light field synthesis|optical character|brain mri|object hallucination|vqa|hoi detection|cross view geo localization|aerial object|person retrieval|object grounding|pedestrian detection|text driven (?:avatar|motion|editing)|photorealistic rendering|few shot object|facial (?:emotion|landmarks?|attributes?|reenactment|analy\w*|synthesis)|in the wild face|avatar generation|animating portraits?|event based (?:scene|stereo|optical flow|recognition|action|tracking|semantic)|dense prediction|spatiotemporal action|crowd counting|monocular 3d|aerial tracking|human parsing|deformable registration|cross view matching|body shape reconstruction|foveated rendering|visual odometry|spatially grounded|image based rendering|face swapping|visual explanation\w*|visual (?:prompt\w*|understanding|classification|encoder\w*|decoding|modality|ground\w*|semantic\w*|instruction|cues?|representation\w*|summarization|retrieval|world models?|scene\w*|embeddings?|perception|reasoning|anomaly|concepts?)|self supervised visual|human re identification|point cloud\w*|large vision language models?|dense pose|event cameras?|optical flow|change detection in remote sensing')
FIELD_ONLY=rule(r'change detection|open set recognition|domain adaptive (?:object|semantic|segmentation)|generalized category discovery|class incremental learning|test time adaptation|dense retrieval for multimodal|multi modal (?:segmentation|retrieval|question answering)|vqa|aesthetic assessment|mri|semantic correspondence|cross modal (?:hashing|retrieval|alignment|grounding)|cross view (?:matching|understanding|retrieval)|sketch\w* based|semantic boundary|surface reconstruction|neural implicit|shadow removal|scene representation|visible infrared|infrared visible|contrastive learning for (?:fine grained|zero shot)|fine grained classification|low light|event stereo|panoramic|point sampling|superpixel\w*|anomaly segmentation|head pose|face attribute|vit|vits|transformer backbone\w*|feature matching|category discovery|open vocabulary|dense detection|open world detection|surface normal\w*|floorplan|optical character|denois\w*|pansharpen\w*|re identification|brightness enhancement|multi exposure|occlusion reasoning|pedestrian detection|compression artifact\w*|transmission map|semantic scene|action quality assessment|paintings?|colorization|self supervised depth|dimensional shape|haze removal|saliency|matting|instance recognition|contour detection|point representation|stereo (?:super resolution|reconstruction)|boundary detection|temporal grounding|embodied question answering')

def records():
    with gzip.open(BASE/'inventory.jsonl.gz','rt',encoding='utf8') as stream:
        for line in stream:
            yield json.loads(line)

def csvfile(path,fields,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as out:
        writer=csv.writer(out)
        writer.writerow(fields)
        writer.writerows(rows)

def resolve_links(papers):
    aliases={norm(variant):norm(title)for title,variant in VERSION_GROUPS}
    if (BASE/'grouped_versions.jsonl').exists():
        for row in lines(BASE/'grouped_versions.jsonl'):
            if row.get('decision')=='group':
                aliases[norm(row['variant'])]=norm(row['title'])
    exact={p['arxiv']:norm(p['title']) for p in papers if p.get('arxiv')}
    external=collections.defaultdict(list)
    if (BASE/'oa_links.jsonl').exists():
        for row in lines(BASE/'oa_links.jsonl'):
            external[row['doi'].lower()].append(row)
    near=collections.defaultdict(list)
    if (BASE/'arxiv_near.jsonl').exists():
        for i in lines(BASE/'arxiv_near.jsonl'):
            if i['confidence']>=96 and i['author_count']>=2:
                near[norm(i['title'])].append(i)
    if (BASE/'verified_matches.jsonl').exists():
        for i in lines(BASE/'verified_matches.jsonl'):
            near[norm(i['title'])]=[i]
    for p in papers:
        slug=norm(p['title'])
        for ext in sorted(external.get(p['doi'].lower(),[]),key=lambda x:'arxiv.org' not in x['url']):
            pdf=ext['url']
            if norm(ext['title'])!=slug:
                continue
            m=re.fullmatch(r'https://arxiv.org/pdf/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?',pdf)
            if m:
                ax=m[1]
                if not ax.startswith(('20','21','22','23','24','25','26')) or p.get('arxiv') not in (None,ax):
                    continue
                if ax in exact and exact[ax]!=aliases.get(slug,slug) and exact[ax]!=slug:
                    continue
                p.update(arxiv=ax,arxiv_evidence='OpenAlex open location for exact title and DOI')
                pdf='https://arxiv.org/pdf/'+ax
            if not p['pdf']:
                p['pdf']=pdf
            elif p['pdf']!=pdf and pdf not in p['alternates']:
                p['alternates'].append(pdf)
            p.setdefault('open_locations',[]).append({k:ext[k]for k in ('url','openalex','version','license')})
        if not p.get('arxiv') and len(near[slug])==1:
            info=near[slug][0]
            ax=info['arxiv']
            if ax not in exact or exact[ax]==aliases.get(slug,slug):
                pdf='https://arxiv.org/pdf/'+ax
                if p['pdf'] and p['pdf']!=pdf and pdf not in p['alternates']:
                    p['alternates'].append(pdf)
                elif not p['pdf']:
                    p['pdf']=pdf
                p.update(arxiv=ax,version_title=info['version_title'],arxiv_evidence='title match %.1f/100, %d shared author names'%(info['confidence'],info['author_count']))
    return aliases

def main():
    decisions={}
    if (BASE/'decisions.csv').exists():
        with (BASE/'decisions.csv').open(encoding='utf-8-sig') as stream:
            for row in csv.DictReader(stream):
                decisions[norm(row['title'])]=row
    counter=collections.defaultdict(collections.Counter)
    accepted=[]
    audit=[]
    for p in records():
        key=(p['venue'],p['year'])
        c=counter[key]
        c['processed']+=1
        level,label=relevant(p)
        manual=decisions.get(norm(p['title']))
        if manual:
            level,label=int(manual['level']),manual['reason']
        if level>=3:
            p.update(evidence=label,confidence=level)
            accepted.append(p)
        else:
            c['review' if level else 'out']+=1
            audit.append((p['venue'],p['year'],level,label,p['title'],p['source']))
    keep={}
    ids={}
    duplicates=[]
    aliases=resolve_links(accepted)
    for p in sorted(accepted,key=lambda p:(not p['pdf'],p['year'],p['venue'] not in ('NeurIPS','ICLR','ICML','AAAI','IJCAI','ACM MM'),-p['confidence'],p['title'])):
        slug=norm(p['title'])
        keys=['title:'+aliases.get(slug,slug)]
        for f in ('doi','arxiv','forum'):
            if p.get(f):
                keys.append(f+':'+p[f])
        existing=next((ids[k] for k in keys if k in ids),None)
        if existing:
            q=keep[existing]
            counter[p['venue'],p['year']]['duplicates']+=1
            duplicates.append((q['venue'],q['year'],q['title'],q['source'],p['venue'],p['year'],p['title'],p['source']))
            q.setdefault('related',[]).append({k:p[k] for k in ('title','venue','year','source','pdf','doi','alternates')})
            for k in keys:
                ids[k]=existing
            continue
        keep[slug]=p
        ids.update({k:slug for k in keys})
        c=counter[p['venue'],p['year']]
        c['selected']+=1
        c['with_pdf']+=bool(p['pdf'])
        c['with_arxiv']+=bool(p.get('arxiv'))
        c['pending_pdf']+=not p['pdf']
        c['direct_evidence']+=p['confidence']==5
    export(BASE/'candidates.jsonl',sorted(keep.values(),key=lambda p:(-p['confidence'],not p['pdf'],p['venue'],p['year'],p['title'])))
    csvfile(BASE/'excluded.csv',['venue','year','level','reason','title','source'],audit)
    csvfile(BASE/'duplicates.csv',['venue','year','title','source','other_venue','other_year','other_title','other_source'],duplicates)
    fields=['processed','out','review','duplicates','selected','direct_evidence','with_pdf','with_arxiv','pending_pdf']
    csvfile(BASE/'coverage.csv',['venue','year']+fields,([v,y]+[counter[v,y][k] for k in fields] for v,y in sorted(counter)))
    print(sum(counter.values(),collections.Counter()))
    print(collections.Counter(p['venue'] for p in keep.values()))
    print(collections.Counter(urlsplit(p['pdf']).netloc for p in keep.values()))

if __name__=='__main__':
    main()
