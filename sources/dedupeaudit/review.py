from compare import *

decisions={
3:'LoD-Loc 用三维线框配准，v2 摘要明确回顾前作并改为低细节城市轮廓配准。图1任务背景接近，两个预印本编号不同。',
4:'VideoMaMa 用生成先验把粗掩码转为透明度图，VideoMaMa++ 另提保留与细化词元以改善长序列时序一致性。两条有不同的预印本。',
5:'相同作者团队研究同一少样本任务。第一篇分析视觉分支捷径，第二篇恢复文本编码器中被忽略的层，预印本编号不同。',
6:'第一篇按类别分布构建 SBE 边界探索模块，第二篇用高低频亲和度和 HFAR 校正边界。共享弱监督分割任务。',
7:'图1和图2的文字相近，但 UniDepthV2 图2新增深度不确定性监督，图4至6另测图像形状、分辨率和边缘。作者与预印本也有变化。',
9:'同一团队的两项研究，题名和摘要分别关注注意力集中与图像词元连续性，独立预印本。',
10:'第一篇用 Mono-HDR-3D 进行 HDR 和 LDR 闭环转换，第二篇用 HDR-4DGS 及动态色调映射合成动态场景新视角。',
13:'第一篇引入视觉基础模型参与专家、教师、学生协同学习，第二篇围绕日夜迁移的去偏教师和伪标签校正。',
14:'同一作者组分别提出 LARC 和 VaLR。前者在连续隐状态推理，后者在思维链前生成视觉对齐的隐词元。',
18:'期刊图3回顾原 CorrCLIP 架构，图2单独比较两代模型，图6、7新增无标签图像的离线特征库与推理检索。',
20:'同年同会同一署名组，图2分别给出 CoGate 候选支持图门控和 SCUN 特征域展开，预印本编号不同。',
21:'去掉 SPWOOD 前缀后题名接近。两篇图2分别处理稀疏弱标注与部分弱标注，学生模型不同，第一作者和预印本编号也不同。',
28:'第一篇提出 AgScore 衡量候选像素与集合的一致性，第二篇用证据学习显式估计预测不确定性，再选择伪标签。',
35:'FloNa 图1为带目标点的平面图导航，FloVerse 统一三种导航目标并新增 FloVerse-1.6K 和 ThreeDiff。',
41:'两条图1句式近似，含义不同。一篇从干扰视频迁移语义知识，另一篇用生成的目标视频衡量任务进度并提供奖励。',
43:'同名 ReasonEdit，第一篇修正视觉语言模型知识错误，第二篇做推理增强图像编辑，没有同名作者。',
48:'两篇同为逆色调映射。第一篇图1、2从 SDR 与增益图重建 HDR，FastGaMer 图1明确针对单通道增益图的限制改做彩色增益图。',
68:'同一署名组，前作以通用任务图识别过程错误，后作引入动作执行图和视觉语言模型，加入错误解释。',
107:'同一第一视角姿态任务。E-3DPSM 采用事件相机状态机，另一篇使用后置相机。',
113:'图注共同列出 VFHQ、HDTF 等评测集，方法分别是可动画高斯头部化身与 GPAvatar，题名和作者组合不同。',
138:'第一篇图1是 DP-FETA 的分阶段训练方法，第二篇图1为 DPImageBench 评测框架。共用差分隐私图像合成任务。',
237:'两篇图2的数据构建图注明确给出不同数据集，分别为 Refine-Perception-20K 与 EPAIQA-15K。',
272:'方法名前缀相同且十位同名作者。TUNA 级联 VAE 与表征编码器，Tuna-2 改用像素嵌入，两个预印本各自独立。',
276:'同作者组，ReBlurED 以重新模糊方式扩展监督，EMP 直接研究不配对的模糊与清晰数据。',
360:'题名相近但没有同名作者。第一篇为 Kosmos-2 及网络图文定位数据，第二篇面向图形用户界面的控件定位。',
445:'同题方向，前者提出 ED-VTG，后者 TimeLens 侧重评测及基线。无同名作者，预印本编号不同。',
676:'两条候选摘要高度重合，第一篇摘要甚至写 SpatialScore。但图2、3明确是风格样本与 StyleScore，第二篇图3、4为 SpatialReward 和 SpatialScore。论文分开，待核第一篇摘要。',
945:'两篇图4都用一句通用的数据构成说明。DeepSVU 图1、2用 UPRM 推断威胁原因，Sherlock 图1、2做异常事件抽取和定位。',
979:'图4复用音乐片段对比的描述。DanceEditor 以自然语言编辑动作，FreeDance 生成可变舞者人数的群舞，图1、2方法不同。',
1825:'相同的短图注仅描述余弦相似度分布。IDEA 图1为多模态身份重识别，Flow-ReID 图1、2处理空地跨视角检索。',
1974:'方法词干相同。LAST 用 Gromov-Wasserstein 对齐，LaST0 采用隐式时空推理链。两篇仅一位同名作者且预印本不同。',
}
headers='decision id_a id_b evidence venue_a year_a title_a source_a pdf_a venue_b year_b title_b source_b pdf_b common_authors title_score methods'
def build():
    docs,ex=load()
    arr=short()
    if len(docs)!=7293 or arr[7]['i']!='c66694d45325e'or arr[676]['i']!='c8b1b106d155f':raise ValueError('展示快照或排序已变，需重新关联审阅记录')
    keep=[]
    for i,ev in decisions.items():
        r=arr[i]
        a,b=(docs[r[x]]for x in ('i','j'))
        row=dict(decision='keep_both',evidence=ev,common_authors=r['authors'],title_score=r['title'],methods=r['methods'])
        for suffix,p in [('a',a),('b',b)]:
            row.update({key+'_'+suffix:p[key]for key in ('id','venue','year','title','source','pdf')})
        keep.append(row)
    save('retain.tsv',headers,keep)
    save('duplicates.tsv',headers,[])
    save('uncertain.tsv',headers,[])
    seen={}
    flags=[]
    for i,p in docs.items():
        for f in p['figures']:
            ref=seen.setdefault(f['full'],f)
            ev='';category='';other=''
            if ref['id']!=f['id'] and ref['thumb']==f['thumb']:
                if ref['id'].split('-')[0]!=i:raise ValueError(i)
                category='within_paper'
                other=ref['id']
                ev='原图与缩略图摘要均相同，页码和图注不同。核对 PDF 第 '+str(ref.get('page'))+'、'+str(f.get('page'))+' 页后处理图号，不据此删除论文。'
            elif 'Sample figure caption. Explain what the figure shows' in f['cap']:
                category='placeholder'
                ev='图注是样例说明，三篇论文的原图、缩略图及上游源图摘要各不相同。核实原图注前宜隐藏占位文字。'
            if category:
                flags.append(dict(issue=category,id=i,figure=f['id'],other=other,full=f['full'],thumb=f['thumb'],title=p['title'],source=p['source'],pdf=p['pdf'],evidence=ev,caption=f['cap'],other_caption=ref['cap']if other else''))
    a,b=docs[arr[676]['i']],docs[arr[676]['j']]
    flags.append(dict(issue='abstract',id=a['id'],other=b['id'],title=a['title'],source=a['source'],pdf=a['pdf'],evidence=decisions[676]))
    save('metadata.tsv','issue id figure other full thumb title source pdf evidence caption other_caption',flags)
    print('pairs',len(keep),'flags',len(flags),Counter(x['issue']for x in flags))
    print('scope',len(docs),sum(len(x['figures'])for x in docs.values()),sum(x.stat().st_size for x in B.iterdir()))
if __name__=='__main__':build()
