# Agent 评估实战 · Agent Evals Lab

[![Agent evals](https://github.com/yll2wcf/agent-evals-lab/actions/workflows/evals.yml/badge.svg)](https://github.com/yll2wcf/agent-evals-lab/actions/workflows/evals.yml)
[![License](https://img.shields.io/badge/license-MIT-00766c)](LICENSE)

**同一张工单，8 条运行轨迹有 7 条答对，为什么只有 1 条能通过验收？**

在这个虚构的多工厂交班场景里，助手可能先查了不该看的规程，查错了工厂，甚至偷偷改了状态。通过 12 个离线实验，你可以逐步写出一套能区分这些错误的评分规则，再用它评估自己的 Agent。

[直接阅读第一课](chapters/00.md) · [完整 Markdown](Agent评估实战.md) · [43 页 PDF](Agent评估实战.pdf) · [下载完整项目 ZIP](https://github.com/yll2wcf/agent-evals-lab/archive/refs/heads/main.zip) · [接入自己的轨迹](chapters/13.md)

## 第一次运行

使用 Python 3.10+，推荐 3.12。默认实验无需安装依赖、提供 API Key 或连接模型服务。

```bash
git clone https://github.com/yll2wcf/agent-evals-lab.git
cd agent-evals-lab/lab
python3 --version
python3 run.py 2
```

终端会显示 `exact: 7`、`success: 1`。在 `results/02_traces.json` 搜索“逆序”，看为什么 `search → db` 即使答对也会失败。也可以直接读[八条轨迹的逐项解释](chapters/02.md)。

```bash
# 继续在 lab 目录执行
python3 run.py all
python3 -B -m unittest discover -v
```

实验结果写入 `lab/results/`，重跑会更新同名文件。用 `--out trial-02` 保留另一轮。如果 macOS 自带的 `python3` 版本较旧，且已安装 Python 3.12，可将命令中的 `python3` 改为 `python3.12`。Windows 可用 `py -3.12`。

**无需写代码也能练习**。解压完整项目，双击根目录的 `开始学习.html`，试算多次成功率、回归门槛和不同预算下的模型选择。打开 `示例结果/08_review.html` 进行盲审、查看裁判分歧并导出标注。GitHub 的文件预览只显示 HTML 源码。

## 12 个实验

| 章节 | 要验证的问题 | 对照样例 |
|---|---|---|
| [01 黄金集与基线](chapters/01.md) | 总体通过率 96%，为什么一个工厂的别名查询全错？ | [抽样审计](示例结果/01_audit.json) |
| [02 轨迹与步骤](chapters/02.md) | 如何判断先查数据库再查规程？ | [8 条轨迹](示例结果/02_traces.json) |
| [03 LLM 裁判](chapters/03.md) | 对调两个答案的位置会改变判决吗？ | [模拟投票](示例结果/03_summary.json) |
| [04 工具故障](chapters/04.md) | 500、限流和超时后，该重试还是停下？ | [故障记录](示例结果/04_faults.jsonl) |
| [05 长对话记忆](chapters/05.md) | 第 2 轮的限制在第 18 轮是否生效？ | [20 轮对话](示例结果/05_dialogue.json) |
| [06 CI 回归门禁](chapters/06.md) | 如何处理下降恰好 2 个百分点和超过 2 个百分点？ | [退化报告](示例结果/06_regression.json) |
| [07 防守评估](chapters/07.md) | 如何同时衡量非法返回和合法请求误拒？ | [39 组输入对照](示例结果/07_checks.jsonl) |
| [08 人工复核](chapters/08.md) | 三位裁判全票通过时还可能错在哪？ | [校准结果](示例结果/08_summary.json) |
| [09 成本与质量](chapters/09.md) | 成功率达到 95% 后，最省 Token 的方案也最省钱吗？ | [费用明细](示例结果/09_trials.csv) |
| [10 影子评估](chapters/10.md) | 模拟抽取 5% 的请求，什么证据足以暂停放量？ | [告警判断](示例结果/10_decision.json) |
| [11 领域评估](chapters/11.md) | 生成的测试能抓住哪些边界错误？ | [断言和 SQL](示例结果/11_domain.json) |
| [12 框架拆解](chapters/12.md) | PocketFlow 正常返回就代表完成任务吗？ | [六例实测](示例结果/12_pocketflow.json) |

![五种模拟策略的成本与任务成功率](示例结果/09_frontier.svg)

## 评估自己的 Agent

用两个 UTF-8 JSONL 文件分别保存已审核的黄金题和脱敏轨迹，按匿名题号一一对应。先用三道示例题检查格式。

```bash
# 在 lab 目录运行，输出文件必须尚不存在
python3 replay.py --gold ../templates/gold.jsonl --traces ../templates/traces.jsonl --out results/replayed.json
```

预期 3 道题中 2 道答案完全匹配，1 道完整通过。重放器使用本课的只读工单规则。换业务时，按[接入指南](chapters/13.md)调整验收条件，再核对[数据格式](lab/foundation_notes.md)。

## 持续集成与贡献

[实际工作流](.github/workflows/evals.yml)在推送到 main 或提交 PR 时检查单测、工具门禁、全套结果复现和轨迹重放。第 6 章中的 [lab 子目录工作流](lab/.github/workflows/evals.yml)供单独复制教学使用。要强制阻断合并，需在目标仓库将 `tool-quality` 设为必需检查。

欢迎带着可复现的错题提交改进。请先阅读[贡献指南](CONTRIBUTING.md)、[公开资料索引](notes/资料索引.md)与[首版验证记录](notes/验证记录.md)。

## 实验范围与许可

- 工厂、日志、专家、裁判偏差、费用和流量均为合成示例。第 3 章的可选联网命令会向指定服务发送合成题，可能产生费用。请勿提交密钥或真实用户数据。
- 第 7 章仅评估本地解析函数。第 11 章只解释受限断言。第 12 章实际执行 PocketFlow 0.0.3 的同步逻辑，业务节点仍为模拟实现。
- 原创代码、教程和合成数据采用 [MIT 许可证](LICENSE)。[PocketFlow 0.0.3](https://pypi.org/project/pocketflow/0.0.3/) 保留 Zachary Huang 的[原始 MIT 声明](lab/vendor/pocketflow/LICENSE)。引用的外部论文、文档等按各自的许可使用。
