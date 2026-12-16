"""运行一章或全套离线实验。缺省不联网，不使用密钥。"""
import argparse
import importlib
import json
from pathlib import Path

MODULES = ("foundation", "foundation", "judging", "resilience", "resilience", "foundation",
           "resilience", "judging", "operations", "operations", "specialists", "specialists")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", nargs="?", default="all", choices=["all"]+[str(i) for i in range(1,13)])
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    summary = {}
    for stage in (range(1,13) if args.stage=="all" else [int(args.stage)]):
        impl = importlib.import_module(MODULES[stage-1])
        report = impl.run(args.out, stage)
        print(f"{stage:02d}", json.dumps(report, ensure_ascii=False))
        summary[str(stage)] = report
    if args.stage == "all":
        (args.out/"summary.json").write_text(json.dumps(summary, ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"已写入 {args.out.resolve()}。模拟实验中的预期失败不影响教学运行退出码。真实阻断演示请调用 foundation.py gate。")


if __name__=="__main__":
    main()
