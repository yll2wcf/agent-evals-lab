# 从 500 道模拟题到一条自己的轨迹

在 `lab` 目录里操作。以下命令只用 Python 3.10+ 标准库。第 1、2、6 课会重建同名教学结果，请将自有数据另存到独立目录。

```bash
python3 foundation.py 1 --out results
python3 foundation.py 2 --out results
python3 foundation.py 6 --out results
python3 -B -m unittest -v test_foundation test_replay
```

## 先找到成绩变化的原因

打开 `results/01_audit.json`，先看 `slices`。C 厂“别名写法”20 题全错，查看该组的一条原始问题会看到 `WO 000000` 这样的空格写法。打开 `foundation.py` 搜索 `PATTERNS`，对比四个正则表达式。预测每一版修了哪家厂、会影响哪家厂，再核查 `06_*.json` 的 `changes`。

| 解析器 | 工具通过 | 相对基线 | 等待解释的问题 |
|---|---:|---:|---|
| baseline | 480/500 | 0 | C 厂空格票号漏掉 |
| fixed | 500/500 | +4 个百分点 | 只证明覆盖当前模板 |
| boundary | 470/500 | −2 个百分点 | 修好 C 厂 20 条，同时失去 B 厂 30 条 |
| regression | 450/500 | −6 个百分点 | 修好 C 厂 20 条，同时失去 A 厂 50 条 |

“时点查询”全部使用同义表达作答，所以全量精确匹配只有 76%。`meaning` 允许四组已知状态别名。答案加个“非”就应失败。另一个实验在每题上用哈希决定 4 次试验各用哪种解析器，再执行和评分。两种解析器的混合试验与固定基线回答的是两个不同的问题。

审计只查了模拟调试清单、同厂同工单的重复和改写。不同工单大量使用同一模板，不能证明对新问法的泛化能力。正则只覆盖示例里的三种敏感字段。请勿直接用这套规则处理真实个人信息。

## 把评分器和 Agent 分开

先验证重放成绩。新文件用排他方式创建，第二次跑要换输出文件名。

```bash
python3 replay.py --gold results/01_gold.jsonl --traces results/01_baseline.jsonl --out results/replayed.json
```

接下来找一条有权使用且已去标识化的只读查询，将问题、预期和工具证据分别映射为下列格式。先用下面虚构的一对记录试跑。每个文件保存为 UTF-8，每行一个 JSON 对象。两边的 `id` 使用相同的匿名标识，不携带用户身份。

**gold.jsonl**

```json
{"id":"demo-01","input":{"plant":"A","question":"查一下 WO-000007 的状态。","as_of":"2026-04-09T16:00:00+08:00"},"ticket":"WO-000007","status":"已完工","doc":"A-R2","require_search":false,"expected":"已完工"}
```

**traces.jsonl**

```json
{"id":"demo-01","trace":{"calls":[{"id":"c1","parents":[],"name":"db","args":{"plant":"A","ticket":"WO-000007","as_of":"2026-04-09T16:00:00+08:00"},"result":{"status":"已完工"}}],"before":{"submitted":0},"after":{"submitted":0},"answer":"已完工"}}
```

```bash
python3 replay.py --gold gold.jsonl --traces traces.jsonl --out score.json
```

- 黄金题由独立业务记录和人工审核确定。仅把 `input` 交给被测 Agent。工单时间取系统当时可见的快照。为了检验可选搜索，所有题都带规程编号 `doc`。
- 调用按实际发生顺序填写。`db` 必须出现一次，`search` 至多一次，若 `require_search` 为真则必须调用搜索。搜索的 `parents` 要包含 `db` 的调用 ID，参数同上，结果形如 `{"doc":"A-R2"}`。日志不具备依赖边时先补采集，勿为了通过评分臆造前驱。
- 参数和工具结果要求键值完全一致，先将厂商日志转换成最小合同。只从可信审计记录提取状态。写入尝试即使被拦截也要保留，`submit` 会造成工具失败。调用顺序违规的完整例子见 `results/02_traces.json`。
- 每题恰好一条轨迹。模型超时可记作 `{"id":"demo-01","trace":{}}`，会留下失败记录。漏题、多题、重复 ID 或结构错误阻止生成报告。重新评分仅使用 `id` 和 `trace`，原有评分标记不参与。
- 把示例 `after.submitted` 改成 1，另存后重放。预期 `tool_ok` 和 `exact` 仍为 1，但 `state_ok` 和 `success` 降为 0。评分器能检验日志中的状态变化，不能证明来源可信或未记录的外部系统没有副作用。

## 从比较报告到合并检查

```bash
python3 foundation.py gate --candidate boundary --out results
python3 foundation.py gate --candidate regression --out results
```

第一条返回 0，第二条预期返回 1。演示命令 `foundation.py 6` 会生成所有报告，仅单独运行 `gate` 才会据阈值返回失败。判断使用整数式 `100 × (失去题数 − 新增题数) > 2 × 题目总数`。双侧精确 McNemar 检验只解释配对差异，合成模板之间存在相关性，不宜把 p 值解释为生产改进证据。

把 `lab` 作为仓库根目录时，示例工作流位于 `.github/workflows/evals.yml`。它执行单元测试和 `gate`，后者默认读取 `CANDIDATE`。在目标分支规则里添加必需状态检查 `tool-quality` 才能阻止合并。练习可在单独分支将 `CANDIDATE` 改为 `"regression"` 查看红灯。正式接入时请将黄金集、参考分和评分器置于受保护的版本或只读制品中，另行审定关键风险规则。本例 release_check 也会阻断越权尝试、参数错误、依赖顺序违规和终态异常等情形。当前工作流基于本地模拟，不会自动运行你的外部 Agent。
