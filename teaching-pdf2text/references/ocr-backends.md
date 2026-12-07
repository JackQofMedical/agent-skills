# OCR 后端边界

使用前先读取对应后端的官方文档；不要把 OCR 输出直接视为最终题面或可编辑公式。OCR 是候选来源，不是唯一识别手段：渲染后的原始页面可由大模型逐页直接视觉转写，即使 OCR 失败也继续该路径。

| 后端 | 适用范围 | 边界 | 官方文档 |
| --- | --- | --- | --- |
| PyMuPDF | 原生文字层提取、页面渲染与 PDF point 坐标 | 不执行 OCR；空文字层不代表页面为空 | [PyMuPDF documentation](https://pymupdf.readthedocs.io/) |
| Tesseract | 本地 OCR；可指定 `chi_sim+eng`、语言数据和 PSM | 结果需人工校对；数学公式不会变成 Word OMML | [Tesseract documentation](https://tesseract-ocr.github.io/tessdoc/) |
| PaddleOCR 3.x | `PaddleOCR(...).predict(...)` 的版面文字识别 | 结果对象与模型配置可能变化；需人工校对，不能保证公式 OMML | [PaddleOCR documentation](https://www.paddleocr.ai/latest/en/) |
| OCRmyPDF | 生成不修改源文件的可搜索 PDF 预处理副本 | 不生成 DOCX/OMML；语言包和 OCR 引擎另行配置 | [OCRmyPDF documentation](https://ocrmypdf.readthedocs.io/) |

使用 `scripts/render_pdf_pages.py` 以默认 **300 dpi** 导出逐页 PNG 和 manifest JSON；可用 `--annots include|exclude` 控制是否保留标注。按 **native/OCR 候选 → 大模型逐页视觉识别 → 对照合并 → 原页复核** 处理。对低置信度文字、公式、图形标签、跨页题目及阅读顺序必须视觉检查。

脚本 JSON 的 OCR bbox 一律为 **PDF point**；从渲染像素得到的坐标按 `像素 × 72 / dpi` 换算。
