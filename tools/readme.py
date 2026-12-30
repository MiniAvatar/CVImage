from shared import ROOT,atomic

WEBSITE='https://cvimage.miniavatar.top/'
REPO='https://github.com/MiniAvatar/CVImage'

zh=f"""# CVImage

[浏览 CVImage]({WEBSITE}) · [下载离线版]({REPO}/releases/latest) · [English](README.en.md) · [收录进度](docs/COVERAGE.md) · [构建与发布](docs/BUILD.md)

按任务、会刊和年份浏览计算机视觉论文中的方法主图、实验图、Poster 和 PPT。搜索论文、作者、模型、数据集或图注，点开图片可放大、取色并与另一张图对比。

| 方法主图 · [DIIN，IJCAI 2025，图 2](https://ijcai.org/proceedings/2025/0096.pdf#page=3) | PPT · [VideoPrism，ICML 2024，第 6 页](https://icml.cc/media/icml-2024/Slides/33093.pdf#page=6) |
|:---:|:---:|
| ![DIIN 的扩散迭代网络与子模块](docs/previews/diin.webp) | ![VideoPrism 用帧序列讲解不同视频任务](docs/previews/videoprism.webp) |
| **Poster · [MIM-Refiner，ICLR 2025](https://iclr.cc/media/PosterPDFs/ICLR%202025/31256.png)** | **表征可视化 · [PMCE，IJCAI 2026，图 5](https://ijcai.org/proceedings/2026/0206.pdf#page=7)** |
| ![MIM-Refiner 海报](docs/previews/mim-refiner.webp) | ![支持图像、查询图像及两组 Grad-CAM 热图](docs/previews/pmce.webp) |

点 **同篇 +N** 可展开相近的系列图。频次按出现该图类、构图或任务的不同论文数排序，图数包含折叠项。

选 **复制绘图 Prompt**，把提示词和自己的方法、样本或实验数据一起发给 Codex，参考这张图的布局、配色、字体和标注重新绘制。

离线浏览时，下载所有 `CVImage-offline-*.zip` 分包，解压到同一个目录，再打开 `offline/index.html`。

代码沿用 [TSImage](https://github.com/MiniAvatar/TSImage) 的 [MIT 许可](LICENSE)与署名。论文图、海报和报告的权利归原权利人。复用前请查阅[出处与使用条件](docs/METHODS.md)。
"""
en=f"""# CVImage

[Browse CVImage]({WEBSITE}) · [Download offline]({REPO}/releases/latest) · [中文](README.md) · [Coverage](docs/COVERAGE.md) · [Build and deployment](docs/BUILD.md)

Browse computer vision papers by task, venue and year. Search titles, authors, models, datasets or captions. Open a figure to zoom in, sample colors or compare two images.

| Method · [DIIN, IJCAI 2025, Fig. 2](https://ijcai.org/proceedings/2025/0096.pdf#page=3) | Slides · [VideoPrism, ICML 2024, p. 6](https://icml.cc/media/icml-2024/Slides/33093.pdf#page=6) |
|:---:|:---:|
| ![DIIN diffusion network and component diagrams](docs/previews/diin.webp) | ![VideoPrism illustrates video tasks with frame sequences](docs/previews/videoprism.webp) |
| **Poster · [MIM-Refiner, ICLR 2025](https://iclr.cc/media/PosterPDFs/ICLR%202025/31256.png)** | **Representations · [PMCE, IJCAI 2026, Fig. 5](https://ijcai.org/proceedings/2026/0206.pdf#page=7)** |
| ![MIM-Refiner conference poster](docs/previews/mim-refiner.webp) | ![Support and query images with two sets of Grad-CAM maps](docs/previews/pmce.webp) |

Select **同篇 +N** to expand related figures from the same paper. Frequency ranks categories, layouts or tasks by distinct paper count. Figure totals include all collapsed items.

Select **复制绘图 Prompt** and give Codex the prompt along with your own method, examples or data. It describes the reference layout, palette, typography and annotations.

For offline browsing, download all the `CVImage-offline-*.zip` files. Extract them into the same folder and open `offline/index.html`.

Code follows the [MIT license](LICENSE) and credits [TSImage](https://github.com/MiniAvatar/TSImage) by MiniAvatar. The original rights holders retain rights to figures, posters and slides. See [sources and terms](docs/METHODS.md).
"""

def write():
    for file,body in [('README.md',zh),('README.en.md',en)]:
        output=ROOT/file
        if output.is_symlink():raise ValueError('path')
        if not output.exists() or output.read_text('utf8')!=body:atomic(output,body.encode())
        if WEBSITE not in body or REPO not in body or output.read_text('utf8')!=body:raise ValueError('README '+file)

if __name__=='__main__':write()
