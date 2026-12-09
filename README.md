# Source-bound Scientific Schematic

一个供 Agent 调用的单案例科研绘图 Skill：从实际论文、文本、数据表或既有 SVG 建立可复核的中间表示，生成可编辑 SVG、PDF 和 200 dpi PNG，并保存来源、数据映射、修改记录及逐项检查。

## 适用边界

支持四类工作：

- `concept`：科研流程、概念关系和结构关系；
- `pathway`：带实体类型、方向及可选区室的生物机制图；
- `chart`：由源数据驱动的柱图、折线图和散点图，不做统计方法选择；
- `edit`：按元素 `id` 对既有 SVG 做来源保留编辑。

运行时不请求外部 API，不调用生成模型补造实体或数值，不根据文件名和领域标签猜内容。自动动词/表格提取是保底路径；正式使用应由 Agent 阅读原材料并审核 `graph.json`。未说明的相互作用、被动句方向、隐含层级、误差线含义、显著性和样本量均不能自行补全。

## 调用

```bash
python3 run.py --case /input/case.json --out /app/output
python3 run.py --case /input/case.json --out /app/output \
  --graph /app/work/graph.json
```

第一次调用尽早保存环境探针、材料清单、初步中间表示和诚实状态。第二次使用 Agent 审核后的 graph；正式 Skill 工作流见 `SKILL.md`。每次只处理一个 `case.json`，退出码为 0 也可能对应科学的 `blocked/incomplete/failed`，必须同时读取 `result.json`。

输入字段支持 `materials/material/sources/source_files/files/documents/inputs/data/tables` 等常见别名。材料路径相对于 case 文件解析；PDF 使用 `pdftotext` 或 pypdf，CSV/TSV 保留原始行，JSON 记录表保留字段键和记录原文。实际 `output_contract` 是输出字段的唯一依据，不能由本 Schema 替代。

## 中间表示与证据

`schema/graph.schema.json` 定义统一接口。概念图和机制图使用：

```json
{
  "kind": "concept",
  "nodes": [{"id": "a", "label": "KinaseA", "evidence": {"source": "paper", "page": 3, "quote": "KinaseA activates ProteinB."}}],
  "edges": [{"src": "a", "dst": "b", "kind": "activate", "label": "activates", "evidence": {"source": "paper", "page": 3, "quote": "KinaseA activates ProteinB."}}]
}
```

上图仅为接口片段，单独运行还需完整材料及另一个实体。合法关系为 `activate / inhibit / bind / modify / transport / contain / sequence`。边方向由原文主宾语决定。`src/dst` 始终表示语义上的作用者/受作用者；`direction=reverse` 只描述原句的被动或倒装顺序，不交换科学端点。例如 `D is activated by B and C` 生成 `B→D` 与 `C→D`。关系主语、原文动词和宾语必须来自同一命题，明确否定和跨句拼接的关系会被拒绝。合法的并列省略可共享动词，例如 `A activates B and C`，但不能把下一分句 `C activates D` 中的 `C` 错绑到前一动词。结合默认双向，抑制用 T 端，转运用粗虚线，包含与时序有独立端点编码。平行和反向关系使用独立端口。跨命题切断于独立主语/谓词，支持并列主语及第三人称、原形和被动谓词；关系代词加助动词的修饰从句不被当成新命题。受支持的名词性被动必须明确写成 `<relation-noun> of <targets> by <agents>`，例如 `Phosphorylation of ProteinB by KinaseA`；泛化的 `of/by`、否定关系以及被动施事接续到后续主动谓词的关系不会生成。自动抽取到含被动施事范围或残留连接词的主语时跳过该关系。区室成员需要未否定的包含、定位或直接区室修饰证据；可用独立 `zone_evidence`，不充分的节点进入 `Compartment not specified`。

图表使用 `series[{name,rows,evidence}]`；每个点为 `{x,y,source:{table,column,x_column,row}}`。脚本从材料补齐源行并同时校验 x、y、系列名和非通用轴标题；同一柱图系列不允许重复 X 导致柱形遮挡。误差值另需 `error_column/error_label` 和表头证据，样本量另需 `n_column` 与源行证据，误差含义显示在图例中。科学标注需 `targets`，显著性至少有两个比较对象，且对象名称出现在引文中。刻度依据数据显示坐标，数据标签保留源数值文本。修改数据后从同一 graph 重绘，图元、数值标签、坐标、图例和 `data_map.json` 一起更新。

每条引文先尝试逐字匹配，再以大小写和空白归一化匹配。节点/区室/轴或系列名称必须出现在自己的引文中。多来源同名文件或证据别名不唯一时必须使用唯一内部 ID，不静默选择第一项。证据失败、数值不在源行或非有限/下溢、关系端点不闭合或语义类型未知时，删除该元素并记录原因；相关 dangling edges 一并删除。

## 布局与节点注释

节点位置使用实际字体尺寸和区室空间计算；同一区室/层级的多节点按需分列，横向空间不足时可采用纵向层级，保持 case 画布尺寸。环中的回边仅从层级计算中排除，科学关系本身保留。跨层边先寻找自由通道；必要时使用有界直角网格寻路，图例也作为障碍。无法安全布置时保留告警和非完成状态，不删除元素、颠倒箭头或缩小到不可读文字来宣称完成。

概念/机制注释可用节点 `id` 或精确标签作为 `targets`，并以独立 SVG 图层绘制注释框、文本和无箭头引线。验证器重新解析已写入 SVG 的实际路径和节点矩形，检查语义端点、画布边界、非端点交叠和边标签遮挡；`render_info.json` 保留布局、边路径及注释几何信息供复核。

## 源保留编辑

编辑模式接收原 SVG 和 `operations`：

- `set_text`：替换可编辑 `<text>`，新文字必须出现在提供的来源引文中；
- `set_attribute`：仅修改安全白名单内的样式属性，不能修改 `d`、坐标、尺寸或数据几何；
- `move`：仅对显式 `layout_only=true` 的整个图层组按 `dx/dy` 平移；科学几何通过 graph 重建；
- `delete`：按明确操作删除目标，并在保留率中排除该目标及其全部后代 id。

输出包含修改前后哈希、元素和图层保留检查以及逐项 diff。缺失绝对宽高或宽高不可解析时，合法 `viewBox` 提供实际纵横比；显式却无效的 `viewBox` 触发受控失败。其余元素不做重排。仅对指定编辑和随附证据负责，不把靶向编辑冒充为对全部旧内容的重新科学审计。

## 输出

| 文件 | 内容 |
|---|---|
| `figure.svg` | `layer-background / layer-edges / layer-nodes / layer-labels` 或图表图层；可编辑文字、唯一 id、元素内来源描述 |
| `figure.pdf` / `figure.png` | 真实 PDF 及默认 200 dpi、可由 case 调整的 PNG 预览 |
| `figure.eps` / `figure.tiff` | 仅在 case 明确要求时生成；EPSF、TIFF 格式、DPI 与色彩模式均回读检查 |
| `brief.json` / `graph.json` | 任务约束与规范化中间表示；布局也写入 graph |
| `render_info.json` | 实际字体布局、节点尺寸、边路径、通道及注释框等几何审计信息 |
| `materials.json` | 原页文本、段落、表格、来源版本与 SHA-256 |
| `entities.json` / `relations.json` / `evidence.json` | 可复核科学元素表 |
| `data_map.json` / `annotation_check.json` | 图表的图元—表列行映射与图面标注检查 |
| `probe.json` | 当前运行时实际的库、命令及中文字体 |
| `result.json` | `case_id`、全部动态 contract 字段、状态、产物、证据、检查、修改、不确定性和缺失信息 |

`parse.status` 只描述输入读取，`parse_status` 与其一致；`case_status` 描述案例任务。动态 contract 在声明 `required/type/items` 时逐层核验，文件型字段必须指向真实、非空的输出文件；`source_map` 对非图表指向 `evidence.json`，不指向不存在的 `data_map.json`。`complete` 要求源有效内容、关键证据和结构检查、SVG、PDF、PNG 均通过；部分产物为 `incomplete`，无必需输入或无源有效图为 `blocked`，受控执行失败为 `failed`。

## 依赖与降级

核心解析仅依赖 Python 3.10+ 标准库。PIL 用于真实字体量宽、位图检查和 TIFF 导出，fontTools 可用于进一步字体诊断，pypdf 是 PDF 文本/打开检查的备选。PDF 依次尝试 CairoSVG、`rsvg-convert`、LibreOffice、PyMuPDF；PNG 依次尝试 `pdftoppm`、PyMuPDF、CairoSVG。默认 PNG 为 RGB/200 dpi；从 case 的 `export`、`constraints` 或输出约束读取 DPI、格式和色彩空间；contract 中的 JSON Schema 字段定义及其 `minimum/items` 注解不会被误当作实际导出参数。明确要求时，以 Ghostscript 转换 CMYK/灰度 PDF，以 Ghostscript `eps2write` 生成具有实际目标色彩模式的 EPS，以 PIL 生成 LZW TIFF，并独立验证 PDF 向量/图像颜色、PNG/TIFF 尺寸、DPI、模式及 EPS 页面结构和颜色。EPS 当前是按页栅格化的补充格式；可编辑矢量源始终为 SVG。PNG 元数据在降级渲染后显式规范化，避免几何尺寸达标而 DPI 元数据缺失。每次尝试写入 `verification`。字体经 fontconfig 发现并执行 CJK 回退；缺少目标导出器或转换失败会保留非完成状态，不会触发运行期联网安装。

## 示例与自检

`examples/` 是明确标注的虚构最小示例，不是正式案例。调用方式见 `examples/README.md`。

```bash
python3 check_pack.py .
```

自检覆盖根 `SKILL.md`、YAML frontmatter、60 行限制、50 文件/500 KiB/2 MiB 上限、扩展名白名单、UTF-8 无 BOM、LF 行尾、软链和 GitHub URL。机械检查不证明科学正确，仍须阅读来源和渲染预览。
