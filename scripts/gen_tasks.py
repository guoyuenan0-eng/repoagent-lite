"""D7 · 生成 10 个评测任务，并验证每个任务真的能让测试变红

用法：
    cd ~/code/repoagent-lite
    python .../notes/07-gen-tasks.py            # 生成 tasks/*.py
    python .../notes/07-gen-tasks.py --check    # 逐个埋 bug → 跑测试 → 必须失败 → 恢复

为什么用 .py 而不是 .yaml：任务里的 setup 是一段代码，用 .py 免掉 PyYAML 依赖，
而且能直接写断言和注释。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

# (id, level, 文件, 原文, 替换为, 任务指令)
BUGS = [
    # ---------------- L1 单点逻辑错 ----------------
    ("l1_estimate_cjk", "L1", "src/repoagent/context/manager.py",
     'cjk = len(re.findall(r"[\\u3000-\\u9fff\\uff00-\\uffef]", text))',
     'cjk = len(re.findall(r"[a-z]", text))',
     "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"),

    ("l1_fold_group_empty", "L1", "src/repoagent/context/manager.py",
     '    return f"- 调用 {\',\'.join(parts)} -> {status}"', '    return ""',
     "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"),

    ("l1_group_last", "L1", "src/repoagent/context/manager.py",
     "    if cur:\n        groups.append(cur)\n    return groups", "    return groups",
     "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"),

    # ---------------- L2 整段逻辑被删 ----------------
    ("l2_budget_cap", "L2", "src/repoagent/context/manager.py",
     "                      ratio: float = 0.45, keep_full: int = 4,",
     "                      ratio: float = 0.45, keep_full: int = 9999,",
     "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"),

    ("l2_ambiguous_check", "L2", "src/repoagent/editing/__init__.py",
     'if count > 1:', 'if False:',
     "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"),

    ("l2_no_normalize", "L2", "src/repoagent/paths.py",
     '.strip().strip("`\'\\"").strip()', '.strip()',
     "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"),

    # ---------------- L3 跨文件不一致 ----------------
    ("l3_write_overwrite", "L3", "src/repoagent/editing/__init__.py",
     "    if p.exists() and not overwrite:", "    if False:",
     "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"),

    ("l3_write_parents", "L3", "src/repoagent/editing/__init__.py",
     "    p.parent.mkdir(parents=True, exist_ok=True)", "    pass",
     "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"),

    # ---------------- L4 行为级失效 ----------------
    ("l4_no_compress", "L4", "src/repoagent/context/manager.py",
     "    if estimate_messages(messages) <= budget_tokens * 0.7:\n        return messages",
     "    if True:\n        return messages",
     "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"),

    ("l4_no_syntax_check", "L4", "src/repoagent/editing/__init__.py",
     'if p.suffix == ".py":', 'if False:',
     "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"),
]

TEMPLATE = """\"\"\"评测任务 {tid}（{lvl}）\"\"\"

TASK = {{
    "id": {tid!r},
    "level": {lvl!r},
    "instruction": (
        "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"
    ),
    "timeout_s": 300,
    # 评测器用这两行把 bug 埋进去，跑完 git checkout 恢复
    "bug": {{
        "file": {f!r},
        "old": {old!r},
        "new": {new!r},
    }},
}}
"""


def generate(root: Path) -> int:
    tasks = root / "tasks"
    tasks.mkdir(exist_ok=True)
    n = 0
    for tid, level, f, old, new, _instr in BUGS:
        (tasks / f"{tid}.py").write_text(
            TEMPLATE.format(tid=tid, lvl=level, f=f, old=old, new=new),
            encoding="utf-8")
        n += 1
    print(f"生成 {n} 个任务到 tasks/")
    return 0


def apply_bug(root: Path, idx: int) -> bool:
    tid, _lvl, f, old, new, _i = BUGS[idx]
    p = root / f
    s = p.read_text(encoding="utf-8")
    if old not in s:
        print(f"  ✗ {tid}: 在 {f} 里找不到要替换的片段")
        return False
    p.write_text(s.replace(old, new, 1), encoding="utf-8")
    return True


def restore(root: Path) -> None:
    subprocess.run(["git", "checkout", "--", "src", "tests"], cwd=root,
                   capture_output=True, text=True)


def check(root: Path) -> int:
    bad = []
    for i, (tid, lvl, *_rest) in enumerate(BUGS):
        if not apply_bug(root, i):
            bad.append((tid, "无法应用"))
            continue
        import os
        env = {**os.environ, "PYTHONPATH": str(root / "src")}
        r = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--tb=no", "-p", "no:cacheprovider"],
            cwd=root, capture_output=True, text=True, env=env,
        )
        restore(root)
        if r.returncode == 0:
            bad.append((tid, "埋了 bug 测试却全绿"))
            print(f"  ✗ {tid} ({lvl}): 测试全绿，这个任务无效")
        else:
            tail = (r.stdout.strip().splitlines() or [""])[-1][:60]
            print(f"  ✓ {tid} ({lvl}): 测试变红 — {tail}")

    print()
    if bad:
        print(f"✗ {len(bad)} 个任务无效，必须先修：")
        for t, why in bad:
            print(f"   - {t}: {why}")
        return 1
    print(f"✓ 全部 {len(BUGS)} 个任务都能触发失败，可以跑评测了")
    return 0


if __name__ == "__main__":
    root = Path.cwd()
    if "--check" in sys.argv:
        sys.exit(check(root))
    sys.exit(generate(root))
