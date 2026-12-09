"""评测任务 l1_group_last（L1）"""

TASK = {
    "id": 'l1_group_last',
    "level": 'L1',
    "instruction": (
        "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"
    ),
    "timeout_s": 300,
    # 评测器用这两行把 bug 埋进去，跑完 git checkout 恢复
    "bug": {
        "file": 'src/repoagent/context/manager.py',
        "old": '    if cur:\n        groups.append(cur)\n    return groups',
        "new": '    return groups',
    },
}
