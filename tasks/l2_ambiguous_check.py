"""评测任务 l2_ambiguous_check（L2）"""

TASK = {
    "id": 'l2_ambiguous_check',
    "level": 'L2',
    "instruction": (
        "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"
    ),
    "timeout_s": 300,
    # 评测器用这两行把 bug 埋进去，跑完 git checkout 恢复
    "bug": {
        "file": 'src/repoagent/editing/__init__.py',
        "old": 'if count > 1:',
        "new": 'if False:',
    },
}
