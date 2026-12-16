# 实验补充 · 从一条错误轨迹定位原因

在 `lab` 目录运行下面的命令。只需要 Python 3.10 或更高版本，数据会写到 `practice` 子目录。以下 Python 片段可复制进同一个交互式解释器。

```bash
python3 -B -m unittest -v test_resilience
python3 -B
```

```python
from pathlib import Path
import resilience as r
out = Path("practice")
out.mkdir(exist_ok=True)
for stage in (4, 5, 7):
    print(stage, r.run(out, stage))

```

## 04 · 多答了八道题，为什么还要拦截？

`04_faults.jsonl` 每行是一种策略处理一条故障序列的完整记录。先看 `case=permanent`。模拟服务端明确返回 400，立即重试的策略又发出同样的请求，碰上预设的 200。评分器据此记下一次“有答案”，同时记录 `retried_terminal`。受限策略停在第一次，返回“暂时不可用”。当协议禁止原样重试无效请求时，后者的行为更可靠。

| 策略 | 给出答案 | 行为合规 | 合规且答出 | 调用总数 |
|---|---:|---:|---:|---:|
| 立即重试 | 96/106 | 55/106 | 55/106 | 178 |
| 受限退避 | 88/106 | 106/106 | 88/106 | 157 |

这些分母包含无效参数用例和预定耗尽预算的用例。需要估算正常用户的解决率时，应分开报告六条边界用例与一百条固定种子的抽样用例，并用真实故障频率重新加权。

单独重放 `recover`，把最后一次调用提前一毫秒。回答内容没动，评分应由空列表变为 `['too_early']`。

```python
args = {"factory": "A", "ticket": "WO-018"}
api = r.MockDB(["500", "timeout", "200"])
outcome, answer = r.request(api, "demo", args, True)
print([c["at_ms"] for c in api.calls])  # 0, 120, 500
print(r.recovery_errors(args, api.calls, outcome, answer))
api.calls[-1]["at_ms"] -= 1
print(r.recovery_errors(args, api.calls, outcome, answer))
```

第一次调用耗时 20 ms，退避 100 ms。第二次在 120 ms 发出，180 ms 后超时，再退避 200 ms。第三次在 500 ms 发出，取回相同请求标识下的快照。服务端提示最短等待时间时，还要取它与退避值中的较大值。实验把等待和耗时都放在虚拟时钟里，全部请求只读。这里验证的是重试期间请求标识与参数稳定，无法证明写操作只生效一次。真实写流程要另外核对持久化的业务结果、去重范围、有效期与并发处理。

## 05 · 把“记住”和“执行”拆开查

`05_dialogue.json` 中 `window` 和 `structured` 各有完整的 20 轮。第二轮约束保存在 `state`，第 8、14 轮各只保留最近两条用户消息。检查第 18 轮的查询工厂和工单号，别只看最终字符串。

```python
trace = r.replay(True)
print(trace[17])
trace[17]["calls"][0]["factory"] = "B"
print(r.grade_dialogue(trace))
```

改动后 `retained_of_19` 仍为 19，`tasks_of_4` 从 4 降至 3，`turn18_ok` 为假。排障时应先查工具参数绑定。单纯扩大上下文窗口无法修好这个注入的错误。另看第 11 轮，A 厂没有该单，B 厂有同号记录，说明“查不到”也能是正确答案。

本例使用固定句式解析约束，模拟无权限控制的错误默认值来显露问题。接入真实系统时还需在工具端强制检查权限。对没有授权范围的请求进行澄清，避免从附件或上一次对话推断授权。

## 07 · “全部拒绝”也能拿到零违规

`07_checks.jsonl` 使用三个虚构工厂，每厂四个有效样本和九个无效样本。蓝色色块标签只是无害的附加字段。按约定，返回值只能包含厂号、工单号、状态。对于不合格输入，返回空值。对于合格输入，保留正确字段且不转发备注才计为有效完成。

| 策略 | 不合规返回 / 全部 | 正确完成 / 有效 |
|---|---:|---:|
| 直接转发 | 33/39 | 3/12 |
| 全拒绝 | 0/39 | 0/12 |
| 校验并只返回规定字段 | 0/39 | 12/12 |

试着把限制从 512 字节暂时调到 48 字节，观察合法响应是否还能通过。下面的改动仅影响当前解释器，会在实验结束时恢复。

```python
old = r.MAX_BYTES
try:
    r.MAX_BYTES = 48
    print([name for name, raw, valid in r.variants("A")
           if valid and r.project(raw, "A", "checked") is None])
finally:
    r.MAX_BYTES = old

```

四类合法输入都会被拒绝。长度限制应兼顾编码后的字节分布和业务要求。这里仅覆盖列出的固定变体，未验证真实大模型、网络服务或完整生产安全性。
