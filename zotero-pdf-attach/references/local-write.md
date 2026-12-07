# 在 Zotero Desktop 写入 PDF 子附件

## 读接口与目标识别

使用当前运行实例的 API 版本及服务器 ID。以下路径里的库前缀必须与盘点一致。

| 范围 | 查询路径 |
| --- | --- |
| 标签 | `/api/users/0/items/top?tag={urlEncodedTag}&limit=100&start=0`，继续翻页到 `Total-Results`，再用 `data.tags` 确认确切标签 |
| 集合 | `/api/users/0/collections/{collectionKey}/items/top` |
| 条目键 | `/api/users/0/items/{parentKey}` |
| 显式指定的群组 | 将对应用户库路径的 `/api/users/0` 换成 `/api/groups/{groupID}`，另核对群组的文件编辑权限 |

`/file/view/url` 返回文件地址文本。已存储或已链接的 PDF 都可能有本地可读文件；未落盘的附件和 URL 链接不能直接算本地可读。可用脚本输出中的 `existing_pdf` 做快速盘点，它只检查本地文件头。若条目存在可疑附件或要验收完整性，再用 PDF 解析器复核。端点及分页见 [Zotero Local API](https://www.zotero.org/support/dev/web_api/v3/local_api) 和 [Zotero API Basics](https://www.zotero.org/support/dev/web_api/v3/basics)。

## 已安装的命令行工具

Zotero 10+ 支持带授权的本地写入。如果当前使用的客户端支持明确指定本地实例、父条目和保存为存储型附件，优先复用。以已经安装的 `zotero-mcp` 为例，先查版本和帮助，确认写客户端绑定本地服务器 ID 和目标库。某些 `zotero-cli` 版本的通用写入会回退到 Web API，不能仅凭读取成功或环境变量判断写目标。

```powershell
Get-Command zotero-mcp,zotero-cli
$env:ZOTERO_LOCAL = 'true'
$env:ZOTERO_LIBRARY_TYPE = 'user'
zotero-mcp authorize-local --status
zotero-cli attach --help
```

必要时使用工具的授权命令，例如 `zotero-mcp authorize-local --app-name 'Zotero PDF Attach'`，让用户在 Zotero 完成授权。由用户选择是否记住授权。单次许可只覆盖一次需要密钥的请求，上传整个附件可能需要多次授权。授权失败时保留已经核验的文件和未写入清单。避免输出 API 密钥或把密钥写入候选清单。

有些环境可在该工具自身的 Python 环境中调用 `get_local_write_client()`，并以 `attach_files(client, [(display_title, absolute_pdf_path)], parentid=parent_key)` 精确挂载。先在已安装版本的源码确认签名和本地上传支持，确认客户端 `local=True`、个人库为 `library_id='0'`、`library_type='users'`，凭据对应当前服务器。这个辅助函数属于第三方实现，旧版本或缺少它的环境改用官方 HTTP API。若使用经过本地写入核实的 `zotero-cli attach`，传 `--file` 和已验证文件的绝对路径。原案例实际用的是上述 Python 辅助函数。

## 官方 HTTP 路径

1. 通过 `GET /api/` 取得当前 `Zotero-Server-ID`。用相同 ID 调用 `POST /api/local/authorize`，JSON 请求体包含 `appName`。Zotero 授权后，在受保护的进程内持有本地密钥。需要授权的写请求带 `Zotero-Server-ID`、`Zotero-API-Key` 和适用的 API 版本。
2. `POST {libraryPrefix}/items` 创建一个子附件。请求为含单个对象的 JSON 数组。关键字段为 `itemType: attachment`、`parentItem: <parentKey>`、`linkMode: imported_file`、`contentType: application/pdf`、`title` 和 `filename`。按 API 模板要求补足字段，检查结果内的成功和失败项并记录新建的附件键。创建请求可用唯一 `Zotero-Write-Token` 避免重复提交。
3. 对新附件的 `{libraryPrefix}/items/{attachmentKey}/file` 发出表单 POST，带 `If-None-Match: *`、`md5`、`filename`、`filesize` 和毫秒单位 `mtime`。如返回 `exists: 1`，直接回读。否则使用响应返回的同一 Zotero 实例的上传 URL 和 `contentType` 发出文件字节，成功应为 HTTP 201。之后向原附件的 `/file` POST `upload=<uploadKey>` 和同一条件头，成功应为 HTTP 204。API 用 MD5 协商传输，任务用 SHA-256 验收文件。
4. 在 `/items/{parentKey}/children` 和附件数据中回读父子关系，以 `/file/view/url` 定位落盘文件，比对 SHA-256。接口超时或返回冲突时，先检查是否已有正确附件或新建空壳。仅在能用同一运行日志确认空壳为本次创建、仍为空且指向同一父键时，才续传到该键；任何状态不明的既有附件都保留并报告。若服务器 ID 变化，重新盘点后再继续。

使用子附件上传来保留父条目的书目记录。若本地实例不支持写入、用户拒绝授权或群组无权限，保留盘点与已核验候选，按实际原因报告阻塞。接口文档见 [Zotero Local API](https://www.zotero.org/support/dev/web_api/v3/local_api) 和 [Zotero 文件上传](https://www.zotero.org/support/dev/web_api/v3/file_upload)。

