# 全文检索与候选判定

## 快速覆盖

| 入口 | 用法 | 核对点 |
| --- | --- | --- |
| 本地材料 | 对用户指定目录内的 PDF 试匹配题名和 DOI | 核对首页。文件名、已有目录组织和下载前的标签只作线索。 |
| DOI 与出版社 | 解析 DOI，读取落地页给出的 PDF 下载入口，例如 `citation_pdf_url`，并记录重定向后的 URL | 同刊可归纳一种经抽样核实的 PDF 链接结构。每篇仍要验证正文，特别是会议摘要和提前在线版本。 |
| 开放索引 | 按 DOI 或 PMID 查 Europe PMC、OpenAlex 或 Semantic Scholar。从准确匹配的记录读取 PDF 链接和全文入口 | 索引返回的 OA 标记和 PDF 地址只是候选。正式版和作者版本可能同时存在。使用当前可用接口和速率限制。 |
| PMC | 用 ID Converter 将 DOI 或 PMID 转成 PMCID。批量下载走 NLM 的 PMC Cloud Service。按 PMCID 列出版本前缀，读取版本 JSON 中的标识、`is_manuscript`、许可和主 PDF 字段 | 版本号大小不能判断是作者稿还是发表版。主 PDF 缺失时，补查其他来源。补充材料 PDF 与 XML/TXT 都不算目标 PDF。 |
| 仓储及定向检索 | 搜索完整题名加作者、DOI 或 `filetype:pdf`，优先机构仓储、期刊镜像、研究团队公开页面和可授权访问的出版社 | 核对落地页与首页的对应关系，记录版本。对订阅、403、验证码或限流，使用用户已有授权的访问路径、公开替代来源或记录失败；尊重 `Retry-After`。 |

接口文档见 [PMC ID Converter API](https://pmc.ncbi.nlm.nih.gov/tools/id-converter-api/)、[PMC Cloud Service](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/)、[Europe PMC REST](https://dev.europepmc.org/RestfulWebService)、[Semantic Scholar Academic Graph](https://api.semanticscholar.org/api-docs/)和 [OpenAlex 全文位置](https://help.openalex.org/data/locations/)。

## 待挂载清单

用可恢复的 JSONL 或 CSV 保留结果。以下字段用于跨轮次合并，合并键始终包含库标识和父键。优先保留已经通过验证的记录。后来的失败尝试不能覆盖先前已验证的文件。

| 字段 | 内容 |
| --- | --- |
| `library`、`parent_key` | 库路径、适用的服务器 ID、父条目键 |
| `title`、`doi`、`pmid` | 来自 Zotero 和后续经核实的映射 |
| `path`、`size`、`sha256` | 临时 PDF 绝对路径、字节数、SHA-256 |
| `source`、`version`、`match_evidence` | 最终文件 URL 或本地来源、正式版/作者接受稿/预印本、首页或仓储匹配证据 |
| `status`、`reason` | 已确认可挂载、待复核或无法获取及具体原因 |

视项目对出版版本的要求决定是否采用作者接受稿或预印本。使用后者时，仓储必须能确认它与目标文章的关系，并在附件展示名或文件名与清单中注明版本。候选首页含有一篇同研究或同会议的文章，仍须核对篇名和目标文献类型。

