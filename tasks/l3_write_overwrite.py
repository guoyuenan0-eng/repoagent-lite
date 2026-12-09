"""评测任务 l3_write_overwrite（L3）"""

TASK = {
    "id": 'l3_write_overwrite',
    "level": 'L3',
    "instruction": (
        "运行测试并修好失败。不要修改 tests/ 目录下的任何文件。"
    ),
    "timeout_s": 300,
    # 评测器用这两行把 bug 埋进去，跑完 git checkout 恢复
    "bug": {
        "file": 'src/repoagent/editing/__init__.py',
        "old": '    if p.exists() and not overwrite:',
        "new": '    if False:',
    },
}
