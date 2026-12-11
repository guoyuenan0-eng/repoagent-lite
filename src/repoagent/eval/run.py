"""D7 · 评测执行器

跑法（仓库根目录）：
    source .venv/bin/activate
    python -m repoagent.eval.run                  # 跑全部任务
    python -m repoagent.eval.run --limit 3        # 先跑 3 个试水
    python -m repoagent.eval.run --task l2_ambiguous_check

它做的事（每个任务）：
    1. 断言工作区干净（否则结果不可信）
    2. 按 task["bug"] 埋入缺陷
    3. 用真实 agent 跑任务
    4. 用 run_tests_guarded() 判分 —— 只看测试，不听 agent 自称
    5. git checkout 恢复
    6. 追加一行到 reports/baseline_<日期>.jsonl

⚠️ 会修改 src/，必须在干净工作区上跑，且跑完自动恢复。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv

from repoagent import loop, paths
from repoagent.llm import LLM
from repoagent.sandbox import run_tests_guarded
from repoagent.state import SessionState


# ---------------------------------------------------------------- 任务加载

def load_tasks(tasks_dir: Path) -> list[dict]:
    tasks = []
    for f in sorted(tasks_dir.glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"task_{f.stem}", f)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)          # type: ignore[union-attr]
        tasks.append(mod.TASK)
    return tasks


# ---------------------------------------------------------------- 仓库状态

def git_clean() -> bool:
    r = subprocess.run(["git", "status", "--porcelain"], cwd=paths.REPO_ROOT,
                       capture_output=True, text=True)
    return not r.stdout.strip()


def restore() -> None:
    subprocess.run(["git", "checkout", "--", "src", "tests"],
                   cwd=paths.REPO_ROOT, capture_output=True, text=True)


def apply_bug(bug: dict) -> bool:
    p = paths.REPO_ROOT / bug["file"]
    s = p.read_text(encoding="utf-8")
    if bug["old"] not in s:
        return False
    p.write_text(s.replace(bug["old"], bug["new"], 1), encoding="utf-8")
    return True


# ---------------------------------------------------------------- 跑一个任务

def run_task(task: dict) -> dict:
    tid = task["id"]
    t0 = time.monotonic()

    if not apply_bug(task["bug"]):
        return {"id": tid, "level": task.get("level"), "error": "埋 bug 失败（源码已变）",
                "pass": False}

    state = SessionState(session_id=f"eval_{tid}_{uuid.uuid4().hex[:6]}")
    state.budget.max_steps = 30
    trace = f"traces/eval_{tid}.jsonl"

    try:
        reason = loop.run(state, task["instruction"], loop.LLM(), trace_path=trace)
        verdict = run_tests_guarded()
    finally:
        restore()

    wall = time.monotonic() - t0
    return {
        "id": tid,
        "level": task.get("level"),
        "pass": bool(verdict.ok),
        "stop_reason": str(reason),
        "steps": len(state.steps),
        "tokens": state.budget.tokens_used,
        "tool_calls": sum(len(s.tool_calls) for s in state.steps),
        "edits": sum(1 for st in state.steps for c in st.tool_calls
                     if c.name in ("edit_file", "apply_patch")),
        "wall_s": round(wall, 1),
        "fail_kind": None if verdict.ok else verdict.kind,
        "fail_summary": None if verdict.ok else verdict.summary.splitlines()[0][:120],
        "trace": trace,
    }


# ---------------------------------------------------------------- 汇总

def report(rows: list[dict], out: Path) -> None:
    n = len(rows)
    ok = sum(1 for r in rows if r["pass"])
    steps = [r["steps"] for r in rows if "steps" in r]
    toks = [r["tokens"] for r in rows if "tokens" in r]

    print("\n" + "=" * 74)
    print(f"{'任务':<24}{'档':<5}{'结果':<6}{'步数':>5}{'token':>9}{'耗时':>8}{'失败类型':>12}")
    print("-" * 74)
    for r in rows:
        print(f"{r['id']:<24}{r.get('level') or '':<5}"
              f"{'✓' if r['pass'] else '✗':<6}"
              f"{r.get('steps', 0):>5}{r.get('tokens', 0):>9}"
              f"{r.get('wall_s', 0):>7}s{(r.get('fail_kind') or '-'):>12}")
    print("=" * 74)
    print(f"pass@1 = {ok}/{n} = {ok / n:.0%}")
    zero = sum(1 for r in rows if r.get("edits", 0) == 0)
    print(f"零编辑任务 {zero}/{n} —— 直接反映「分析瘫痪」")
    if steps:
        print(f"平均步数 {sum(steps) / len(steps):.1f} | "
              f"平均 token {sum(toks) / len(toks):.0f} | "
              f"总耗时 {sum(r.get('wall_s', 0) for r in rows):.0f}s")


def main() -> int:
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="tasks")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--task", default=None, help="只跑某个 id")
    args = ap.parse_args()

    if not git_clean():
        print("✗ 工作区不干净。先 commit，否则测的是你自己的改动。")
        return 1

    tasks = load_tasks(paths.REPO_ROOT / args.tasks)
    if args.task:
        tasks = [t for t in tasks if t["id"] == args.task]
    if args.limit:
        tasks = tasks[: args.limit]
    if not tasks:
        print("✗ 没有可跑的任务")
        return 1

    out_dir = paths.REPO_ROOT / "reports"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"baseline_{time.strftime('%Y%m%d_%H%M')}.jsonl"

    rows = []
    for i, task in enumerate(tasks, 1):
        print(f"\n[{i}/{len(tasks)}] {task['id']} ({task.get('level')}) ...", flush=True)
        row = run_task(task)
        rows.append(row)
        with out.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"    {'✓ 通过' if row['pass'] else '✗ 失败'}  "
              f"{row.get('steps', 0)} 步 / {row.get('tokens', 0)} token / "
              f"{row.get('wall_s', 0)}s")

    report(rows, out)
    print(f"\n明细已写入 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
