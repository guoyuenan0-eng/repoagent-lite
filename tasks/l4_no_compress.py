"""评测任务 l4_no_compress（L4）"""

TASK = {
    "id": 'l4_no_compress',
    "level": 'L4',
    "instruction": (
        "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"
    ),
    "timeout_s": 300,
    # 评测器用这两行把 bug 埋进去，跑完 git checkout 恢复
    "bug": {
        "file": 'src/repoagent/context/manager.py',
        "old": '    if estimate_messages(messages) <= budget_tokens * 0.7:\n        return messages',
        "new": '    if True:\n        return messages',
    },
}
