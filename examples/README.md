# 最小调用示例

本目录全部内容均为**示例**。名称、关系及数值是为了检查接口而虚构的最小输入，不是正式测试案例、实验数据或预先提交的答案。

从 Skill 根目录运行：

```bash
python3 run.py --case examples/case.json --graph examples/graph.json --out /tmp/sourcebound-concept-example
python3 run.py --case examples/chart_case.json --out /tmp/sourcebound-chart-example
```

每条命令只处理一个案例。示意输出包括：

- `figure.svg`：分层可编辑源文件，文字保留为 `<text>`；
- `figure.pdf`、`figure.png`：实际导出的文件和 200 dpi 预览；
- `graph.json`、`entities.json`、`relations.json`、`evidence.json`；
- 图表示例另有 `data_map.json` 与 `annotation_check.json`；
- `result.json`、`probe.json` 和字体/导出检查记录。

在本地环境中，两个示例应生成所有三个图稿文件。若运行时缺少一种导出器，`verification` 会记录实际降级路径；缺少全部 PDF/PNG 导出器时，案例保持非完成状态，而不是伪造成功。

测试数据更新时，应同时更新实际输入表和 Agent 审核后的 graph（若使用外部 graph），再重跑命令。不得只改 SVG 文本或 `data_map.json`。
