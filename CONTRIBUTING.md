# 如何参与

优先提交能复现的错误。请写清环境、调用命令、预期结果、实际结果和最小合成输入。修改评分器时同时保留一条应通过和一条应失败的轨迹，说明变化影响哪些分子与分母。

请勿在提交、Issue 或截图中包含个人信息、真实公司工单、内部地址、访问凭据或模型密钥。仅使用有权公开的合成材料。默认单测和 CI 必须能离线运行。

## 本地检查

在仓库根目录执行以下命令。

```bash
cd lab
python3 -B -m unittest discover -v
python3 -B foundation.py gate --out out
python3 -B run.py all --out results
diff -qr ../示例结果 results
```

如果结果有变化，先检查失败样本。修正题目、口径或样例时，请在 PR 中列明原因、逐题差异和预期指标变化。经核实后有意更新基准，勿用重写哈希来绕过错误。运行结果目录、真实评审记录和本地模型配置不用提交。

## 修改教程

分章源稿在 `chapters/`。用 UTF-8 保存，从仓库根目录运行 `python3 tools/reader/build.py` 即可更新网页、合订 Markdown、目录和资料索引。重建阅读页需要 Pandoc 和 Python 的 beautifulsoup4，首版使用 Pandoc 3.9.0.2 与 Beautiful Soup 4.14.3。常规实验无需这两项依赖。

若分页改变，用 Chromium 将网页按 A4 打印成 PDF，核对每章起始页，更新 `tools/reader/pages.txt` 后重建阅读页并再次打印。检查封面目录、中文字体、代码、表格和图形。上游 PocketFlow 文件需保持发行包原始字节和 MIT 许可，换版时要复核来源与行为变化。
