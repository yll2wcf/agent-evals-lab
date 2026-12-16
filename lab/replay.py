"""本地重放已脱敏的工单轨迹。只读取 id 和 trace，拒绝复用外部评分。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from foundation import digest, grade


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("同一 JSON 对象的字段重名")
        obj[key] = value
    return obj


def reject_constant(_):
    raise ValueError("不接受 NaN 或 Infinity")


def strings(obj, names, where):
    for name in names:
        if not isinstance(obj.get(name), str) or not obj[name].strip():
            raise ValueError(f"{where} 的 {name} 必须是非空字符串")


def load_rows(path: Path, *, is_gold: bool):
    rows = {}
    with path.open(encoding="utf-8-sig") as fh:
        for number, line in enumerate(fh, 1):
            if not line.strip():
                continue
            where = f"{path.name} 第 {number} 行"
            try:
                obj = json.loads(line, object_pairs_hook=unique_object, parse_constant=reject_constant)
            except ValueError as exc:
                raise ValueError(f"{where} 不是有效的 JSON 对象（{exc}）") from exc
            if not isinstance(obj, dict):
                raise ValueError(f"{where} 需要一个 JSON 对象")
            strings(obj, ["id"], where)
            key = obj["id"]
            if key in rows:
                raise ValueError(f"{where} 的 id 重复，请每道题只保留一条记录")
            if is_gold:
                strings(obj, ["ticket", "status", "doc", "expected"], where)
                if type(obj.get("require_search")) is not bool:
                    raise ValueError(f"{where} 的 require_search 必须为 true 或 false")
                if not isinstance(obj.get("input"), dict):
                    raise ValueError(f"{where} 缺少 input 对象")
                strings(obj["input"], ["plant", "as_of", "question"], f"{where} 的 input")
                required = obj["status"] + ("，规程" + obj["doc"] if obj["require_search"] else "")
                if obj["expected"] != required:
                    raise ValueError(f"{where} 的 expected 与状态或规程矛盾，请先复核金标")
                rows[key] = obj
            else:
                if not isinstance(obj.get("trace"), dict):
                    raise ValueError(f"{where} 缺少 trace 对象")
                rows[key] = obj["trace"]
    if not rows:
        raise ValueError(f"{path.name} 没有记录")
    return rows


def replay(gold_path: Path, traces_path: Path, out: Path):
    gold = load_rows(gold_path, is_gold=True)
    traces = load_rows(traces_path, is_gold=False)
    missing, extra = gold.keys() - traces.keys(), traces.keys() - gold.keys()
    if missing or extra:
        raise ValueError(f"题号集合不一致，轨迹缺题 {len(missing)} 条，多题 {len(extra)} 条。请核对 id")
    rows = [dict(id=key, **grade(case, traces[key])) for key, case in gold.items()]
    rates = {key: sum(r[key] for r in rows) / len(rows)
             for key in ("exact", "meaning", "tool_ok", "state_ok", "success")}
    summary = dict(n=len(rows), gold_sha256=digest(list(gold.values())), **rates)
    # 不在报告中复制输入原文、工具参数、响应或对话内容。
    body = json.dumps(dict(**summary, rows=rows), ensure_ascii=False, indent=2) + "\n"
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with out.open("x", encoding="utf-8") as dest:
            dest.write(body)
    except FileExistsError as exc:
        raise ValueError(f"{out.name} 已存在，为保护原文件请指定新的 --out 路径") from exc
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, required=True, help="已脱敏黄金题 JSONL")
    parser.add_argument("--traces", type=Path, required=True, help="已脱敏轨迹 JSONL")
    parser.add_argument("--out", type=Path, required=True, help="新建的 JSON 评分报告")
    args = parser.parse_args()
    try:
        result = replay(args.gold, args.traces, args.out)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))
