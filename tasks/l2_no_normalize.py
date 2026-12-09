"""评测任务 l2_no_normalize（L2）"""

TASK = {
    "id": 'l2_no_normalize',
    "level": 'L2',
    "instruction": (
        "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"
    ),
    "timeout_s": 300,
    # 评测器用这两行把 bug 埋进去，跑完 git checkout 恢复
    "bug": {
        "file": 'src/repoagent/paths.py',
        "old": '.strip().strip("`\'\\"").strip()',
        "new": '.strip()',
    },
}
