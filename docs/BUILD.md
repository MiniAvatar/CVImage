# 构建与发布 · Build and deployment

## 先看成品

完整离线版直接打开 `publish/offline/index.html`。也可以在项目根目录运行以下命令。预览服务默认只绑定本机。指定端口被占用时用 `--port` 另选空闲端口。

```sh
python preview.py --site publish/offline --port 18943
```

浏览器访问 [本地预览](http://127.0.0.1:18943/)。发布版通过 HTTP 读取部分合并图像，需要同源静态文件服务。服务支持字节范围请求时只取目标图片，返回整包时浏览器按偏移取图。离线版的每幅图均为独立 WebP。

## 交付文件

| 目录或文件 | 用途 |
|---|---|
| `publish/offline/` | 全部图片、海报、报告页面和索引，直接打开 `index.html` |
| `publish/pages/` | 网站根目录，适用于静态托管 |
| `publish/CVImage-source-VERSION.zip` | 对应版本的开源代码、题录、核验清单、预览图及双语说明 |
| `publish/CVImage-pages-VERSION.zip` | 解压后得到可直接部署的站点根目录 |
| `publish/CVImage-offline-OFFLINE-NNofMM.zip` | 完整离线版的独立压缩包，按同一组 `OFFLINE` 版本号取齐 `MM` 份 |

三类压缩包均附 SHA-256。在线版和离线版各有 16 位版本号，二者共用 `catalog_sha256`。把全部离线包分别解压到同一个空目录，合并其中的 `offline/`，不用拼接 ZIP 文件。目录旁的 `offline.sha256` 和 `offline.manifest.json` 供迁移、回读和重建使用。

每份离线 ZIP 均小于 1,800 MiB，适合按 [GitHub Releases 的单附件大小限制](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases) 分发。完整 Pages ZIP 供本地验收和解压部署。要把重建所需文件一起提供给读者，可另附 `metadata/` 下对应版本的 JSON、索引 ZIP 和 SHA-256 清单。

## 取出静态发布包

`publish/metadata/` 下的 JSON 记录紧凑版的版本号、完整 ZIP 文件名、字节数和 SHA-256。下面命令中的 `VERSION` 替换为该 JSON 文件名中的 16 位版本号。

### 从离线版构建

将离线版放在同版源码的 `publish/` 下。下列命令以全新目标目录为例。第一条核对离线版，第二条按真实文件大小选择分组，第三条创建网站、完整静态 ZIP、索引和相应校验清单。最后一条按需创建可迁移的离线包。

```sh
python tools/release.py check publish/offline --catalog
python build.py --media publish/offline --compact --plan
python tools/physical.py --offline publish/offline --site publish/pages
python tools/offline_parts.py --offline publish/offline
```

`physical.py` 要求输入与输出所在文件系统支持硬链接，发布目录必须为空。若文件系统不支持硬链接，按下方“构建”一节用 `build.py` 生成独立副本。代码仓库的两份 README 由 [tools/readme.py](../tools/readme.py) 维护，可用 `python tools/readme.py` 同步网站和仓库入口。

### 确认两版一致

比对 `offline.manifest.json` 和 `pages.manifest.json` 的 `counts` 与 `catalog_sha256`。前者给出原始图数、篇数、折叠项和报告页数，后者是 `catalog/library.json.gz` 的 SHA-256。每个版本号取自对应 `index.html` 的 SHA-256 前 16 位。离线版与网站使用不同的媒体路径，因此版本号不同。

在包含 `.git` 的项目目录中，运行 `python tools/source_archive.py VERSION` 打包配套源码，`VERSION` 使用网站版本号。脚本核对题录、论文图、材料、待处理清单和覆盖汇总，再按 Git 的跟踪文件和未忽略的新文件生成源码 ZIP，不包含采集缓存和整套媒体。源码工作树另存时，可在构建目录运行同一命令并加 `--source 工作树路径`，脚本会再核对两个目录中文件的内容。

### 从已保存的索引导出

保留 `publish/metadata/`、配套的 `offline/` 目录和同级的 `offline.manifest.json`。脚本会按目录摘要查找对应版本。第一条命令逐段验证完整的 ZIP，不另存文件。第二条把 ZIP 导出到已有的空闲目录，将 `OUTPUT_DIRECTORY` 替换为目录路径。

```sh
python tools/export_pages.py VERSION
python tools/export_pages.py VERSION --to OUTPUT_DIRECTORY
```

导出时用临时文件并回读校验，已有同名文件会中止导出。目标盘需能容纳整个 ZIP，另留 1 GiB，可执行脚本所在卷另留 6 GiB。

### 本机下载

如离线版另存于 `publish/离线版本号/offline`，同时调整 `--site`。

```sh
python preview.py --site publish/offline --port 19144 --bundle VERSION --zip-download
```

浏览器地址栏打开终端显示的本机 ZIP 地址，保存到空间充足的盘。校验 `publish/CVImage-pages-VERSION.zip.sha256` 后，解压得到含 `index.html`、`_headers` 和 `404.html` 的独立静态站点。可将解压目录放在项目内的 `publish/pages`，把上面的 `--site` 改为 `publish/pages`，省略 `--bundle` 与 `--zip-download` 即可预览。整包用 HTTP 预览，离线版支持直接双击。

下载服务从已冻结的 WebP 和发布索引逐段读取，支持断点续传。`metadata` 下的小型 ZIP 只含索引和文件映射，不能单独部署。核查下载时可在另一终端运行 `python tools/delivery.py VERSION --port 19144`，该命令完整读回一次，校验首尾区间和 SHA-256，不在本机另存一整份图像。

缺少发布索引时，在匹配的源码和离线版上运行以下命令生成并验证新版本。发布索引、校验清单和检查日志保存在站点目录外。

```sh
python preview.py --site publish/offline --port 19144 --compact-memory --zip-download --save-bundle
```

## 构建

Python 3.11+ 标准库即可构建和预览。需要同一版的 `catalog/library.json.gz`、`site/` 和完整离线版的 `m/` 文件夹。源码仓库的题录和预览示例不含整套论文图片。以已有图像重建时，`--media` 指向包含 `m/` 的目录。保留当前发布版，选择新的空目录构建。

```sh
python build.py --media publish/offline --out qa/rebuilt --precompress --verify
python tools/release.py check qa/rebuilt --catalog
python build.py --media publish/offline --compact --plan
python build.py --media publish/offline --out publish/next --compact --verify
python tools/release.py check publish/next --catalog --sums
```

`--plan` 估算文件数和分包占用。默认上限为 19,332 个文件（含 32 个搜索分片），单文件小于或等于 25 MiB。精选图和四个列表的首批缩略图保持独立。详细记录按最多 24 篇一组，图注词索引按词分片。`--verify` 检查图像内容散列。`release.py` 复查资源引用、切片、清单、图数、折叠关系和逐页记录。`--sums` 在发布目录外生成完整 SHA-256 清单与构建记录。完整本地工作区还可使用 `--hardlinks` 避免同一卷上重复存储。所有静态资源应视为只读。

## 从采集目录更新

此步骤仅用于保留采集缓存的工作区。采集和抽图工具使用 [Python 依赖](../requirements-collection.txt) 和 curl。来源核对见[收录方法](METHODS.md)，各批次和补采队列保留各自的完成日志。先完成一个批次，接着按顺序执行，构建期间勿改目录。纯静态发布无需采集工具。

```sh
python tools/art.py merge
python tools/repair.py
python tools/panels.py
python tools/author_images.py
python tools/material_guides.py
python tools/catalogue.py
python tools/previews.py
python tools/readme.py
python build.py --precompress --hardlinks --verify
python tools/report.py --final
python tools/release.py freeze dist --catalog --sums
python tools/release.py freeze dist --to publish/offline --catalog --sums
python build.py --compact --plan
python tools/physical.py --offline publish/offline --site publish/pages
python tools/traffic.py --site publish/pages
```

`material_guides.py` 按页估计海报和幻灯片的底色、留白及局部色块分布。绘图提示中把这些估计值作为需要对照原图核实的线索。原始采集缓存、网页存档和批次日志保留在采集工作区。`tools/unify.py` 在开始合并前核对所需输入，`tools/augment.py --metadata-only` 从本地审计快照导出不含论文摘要的增补题录。

首次构建使用上面的空目录。再次发布时，将命令中的 `publish/offline`、`publish/pages` 分别改为 `publish/版本号/offline` 和 `publish/版本号/pages`，核验通过后再切换。版本号见 `cache/dist.manifest.json`。可给 `build.py` 追加 `--write-limit-mib` 和 `--reserve-gib`，限制预估增量写入和最低剩余空间。预算包含分包、索引和硬链接目录开销的估计值。文件系统的实际分配可能不同。若构建因此中断，保留原上线版本，另选空目录重建紧凑包。

冻结和恢复命令使用同卷硬链接。`dist/` 可留有旧版内容寻址资源，以供已打开的标签页继续访问。冻结只包含清单内的文件。跨机拷贝时将 `offline.manifest.json` 与 `offline.sha256` 放在 `offline/` 旁，配套源码可用 `python tools/release.py check publish/offline --catalog` 重验。恢复本地预览时，运行 `python tools/release.py restore versions/版本号`。工具会先验证和冻结现有预览，最后切换首页。恢复只影响静态站点，采集记录和当前题录不会回滚。

## 静态资源

精选图按屏宽预加载首屏图组。方法主图、图库、Poster 和 PPT 的缩略图优先按各自的列表顺序分包。`python tools/traffic.py --site publish/pages` 对每个列表以 9 张为一组估算整包响应开销。需要核对浏览器收到完整图包时的行为，可用 `python preview.py --site publish/pages --port 19145 --measure --whole-packs` 启动本机预览，再为 `traffic.py` 加上 `--port 19145`，读回并校验各列表第 49–57 张图所在的资源。[测量记录](BROWSING.md)列出测试环境和实测数据。

## 对外发布

验收 `publish/pages/` 后，可以直接发布它，也可以使用下方的首屏优化版。保留 `_headers` 和 `404.html`。默认构建每次访问重新验证入口 HTML，带版本的索引、WebP 和图包缓存一年。切版后老标签页若无法读取旧版分片，刷新网页即可加载当前版本。发布前核对[免费方案限制](https://developers.cloudflare.com/pages/platform/limits/)、目标仓库、域名、材料的使用条件和旧版回退点。无需服务端函数、数据库或对象存储。新版本上线后保留前一个已验证的部署，以便切回。

## 手机首屏

先核验 `publish/pages/`，再运行以下命令。首页会带上交互脚本和前三张精选图，宽屏需要的其他缩略图并行加载。

```sh
python tools/pages_entry.py publish/pages publish/deploy
python preview.py --site publish/deploy --port 18943
```

预览后只发布 `publish/deploy/`。在同一磁盘上使用新目录，原版和部署版通过硬链接共用静态资源。只有 `index.html` 和 `_headers` 独立生成，请一起发布并保留脚本哈希。离线包仍使用原版。

浏览器可直接复用首页 5 分钟。接下来 1 小时内再次访问时，可先显示缓存页面并在后台检查更新。切换版本时保留上版的索引和脚本。

## English

Open `publish/offline/index.html` locally or serve the extracted static release over HTTP. Python 3.11+ and its standard library are enough to rebuild the site from the matching catalog and complete offline media. The code repository includes examples and metadata. The full collection is separate.

Extract every `CVImage-offline-OFFLINE-NNofMM.zip` of the same version into one empty directory. The files form one `offline/` tree. Keep the SHA-256 list and manifest next to this tree. Under the matching source directory, place all three in `publish/` and run the commands in the section “从离线版构建” above. The build uses hard links on the same volume. For a file system without hard links, use the copy commands in “构建”. Both editions have the same catalog digest.

If the saved release index is available, `python tools/export_pages.py VERSION --to OUTPUT_DIRECTORY` recreates the complete site ZIP. The `--bundle` command serves it on the loopback interface. Verify the checksum before extraction. The small ZIP under `publish/metadata/` requires the matching offline media. To update both project introductions, edit `tools/readme.py` and run `python tools/readme.py`.

Match `counts` and `catalog_sha256` in both manifests. Each edition uses the first 16 hex digits of its own `index.html` SHA-256 as its version. To package the matching source from a Git working tree, run `python tools/source_archive.py VERSION` with the compact site version.

Use the build commands above with a fresh output directory. The compact build prioritizes standalone WebP covers and bundles the remaining images. The client accepts byte ranges and complete file responses. Verify the catalog, references, frame order, image slices and checksums before deployment.

Publish only the verified site root with `_headers` and `404.html`. Keep the previous deployment available. To switch the local preview, run `python tools/release.py restore versions/VERSION`. This saves the current preview first and leaves the working catalog and source evidence intact.

For a faster mobile start, run `python tools/pages_entry.py publish/pages publish/deploy` after verification. Preview the new directory and deploy `publish/deploy/` with its updated HTML and CSP headers together. Use a fresh directory on the same volume. Both copies share unchanged files through hard links.

Browsers can reuse the entry page for five minutes, then show it while checking for updates for up to an hour. Keep the previous scripts and indexes available during deployment.
