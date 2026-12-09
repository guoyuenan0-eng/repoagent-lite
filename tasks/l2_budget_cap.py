"""评测任务 l2_budget_cap（L2）"""

TASK = {
    "id": 'l2_budget_cap',
    "level": 'L2',
    "instruction": (
        "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"
    ),
    "timeout_s": 300,
    # 评测器用这两行把 bug 埋进去，跑完 git checkout 恢复
    "bug": {
        "file": 'src/repoagent/context/manager.py',
        "old": '                      ratio: float = 0.45, keep_full: int = 4,',
        "new": '                      ratio: float = 0.45, keep_full: int = 9999,',
    },
}
