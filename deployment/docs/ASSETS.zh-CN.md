[English](ASSETS.md) | [简体中文](ASSETS.zh-CN.md)

<a id="runtime-assets-and-provenance"></a>

# 运行时资源和溯源

必需挂载的布局（路径可能被覆盖）：

```text
data/
├── vectordb/
│   ├── papers_abstracts/{config.json,meta.parquet,index.faiss}
│   └── papers_fulltext_384/{config.json,meta.parquet,index.faiss}
├── processed/papers_meta.parquet
└── papers.jsonl.gz
```

最后一个文件是用于溯源/重建的原始语料库，不会被查询路径读取。即使关闭了摘要稠密检索，也需要摘要元数据，因为方法定位和词汇召回会使用它。摘要FAISS索引仅在启用摘要稠密检索时读取。元数据提供作者、发表日期和原始链接。全文元数据提供`paper_id`、`chunk_id`、标题、章节和精确证据文本。

接受的A/B运行使用了原始data-v2 10,679-论文语料库和**419,133**全文向量，包含`section-384-hdremb`、BGE-base-en-v1.5, 768维度，标题+正文嵌入，正文证据，48-token长段落重叠。它没有使用后来的标题修正语料库。[预期设置](../configs/assets.json)标识了基线；预检脚本验证实际资源并可以记录其SHA256校验和。在每次云部署时保留生成的清单。

原始发布是 [data-v2](https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v2)。其默认全文索引是较旧的 192 版本：**不要将其重命名为 384**。使用现有单独构建的 384 资源以实现精确的Group A复现。它们不会被复制到代码文件夹，也不会自动重建或上传，这在此次重组过程中。

现有的[标题修正LFS资源](../../data/releases/data-v2-titlefix-1606-09375-v1/manifest.json)仍位于其原始路径，带有其校验和清单。它们是不同的资源版本。使用它们需要明确记录该版本及其接受情况；历史A/B百分比不能简单地分配给该语料库版本。

无法通过自动下载脚本选择精确的原始384发布URL，因为此处尚未建立此类发布的URL。转移现有的原始384索引，将其与摘要和元数据匹配到云上，然后运行`scripts/check_assets.py --hashes --output /path/to/asset-manifest.json`。此操作会将文件与原始A/B资源哈希进行比对，而不会修改文件或启动推理。输出清单必须是一个新文件；不匹配的资源会明确失败。
