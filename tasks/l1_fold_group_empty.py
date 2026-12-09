"""评测任务 l1_fold_group_empty（L1）"""

TASK = {
    "id": 'l1_fold_group_empty',
    "level": 'L1',
    "instruction": (
        "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"
    ),
    "timeout_s": 300,
    # 评测器用这两行把 bug 埋进去，跑完 git checkout 恢复
    "bug": {
        "file": 'src/repoagent/context/manager.py',
        "old": '    return f"- 调用 {\',\'.join(parts)} -> {status}"',
        "new": '    return ""',
    },
}
