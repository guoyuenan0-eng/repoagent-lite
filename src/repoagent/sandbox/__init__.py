# sandbox/__init__.py
import hashlib
import os
import re
import shlex
import subprocess
import time
import uuid
from dataclasses import dataclass

from repoagent import paths


@dataclass
class TestResult:
    ok: bool
    summary: str          # 压缩后的可读摘要
    failed: list[str]
    kind: str             # pass / assertion / collection_error / timeout / env_error
    duration_s: float
    exit_code: int | None = None

def _env_error(msg: str, duration_s: float = -1) -> TestResult:
    """环境问题的统一构造：文案说清「不是你的任务」，参数一律关键字传。"""
    return TestResult(
        ok=False,
        kind="env_error",
        failed=[],
        duration_s=duration_s,
        summary=(
            f"[环境问题，不是你的任务] {msg}\n"
            "请停止探索并把这个情况报告给用户，不要尝试修改工具代码。"
        ),
    )

RE_STAT = re.compile(r"^(?:\d+ (?:failed|passed|error).*|no tests ran.*)$", re.M)
RE_FAILED = re.compile(r"^FAILED (\S+)(?: - (.*))?$", re.M)
RE_ERROR = re.compile(r"^ERROR (\S+)$", re.M)
IMAGE = os.getenv("REPOAGENT_TEST_IMAGE", "repoagent-test:py312")
DEFAULT_CMD = "pytest -q --tb=line -W ignore -p no:cacheprovider"

def classify(exit_code: int) -> str:
    return {0: "pass", 1: "assertion", 2: "collection_error"}.get(exit_code, "env_error")

def parse_pytest(stdout: str, exit_code: int, duration: float) -> TestResult:
    kind = classify(exit_code)
    failed = [f"{m.group(1)}  {m.group(2) or ''}".strip()
              for m in RE_FAILED.finditer(stdout)]
    errors = [f"收集失败: {m.group(1)}" for m in RE_ERROR.finditer(stdout)]
    stat = (RE_STAT.findall(stdout) or ["无统计行"])[-1]

    lines = [stat] + failed + errors
    return TestResult(
        ok=(kind == "pass"),
        kind=kind,
        summary="\n".join(lines[:12]),      # 硬上限，防止意外超长
        failed=[m.group(1) for m in RE_FAILED.finditer(stdout)],
        duration_s=duration,
        exit_code=exit_code,
    )

def docker_ready() -> tuple[bool, str]:
    """先花 200ms 确认 docker 能用，别等到测试跑一半才发现。"""
    try:
        r = subprocess.run(["docker", "info"], capture_output=True, text=True, timeout=10)
    except FileNotFoundError:
        return False, "未安装 docker"
    except subprocess.TimeoutExpired:
        return False, "docker 无响应（Docker Desktop 没启动？）"
    if r.returncode != 0:
        return False, f"docker 不可用: {r.stderr.strip()[:200]}"
    r = subprocess.run(["docker", "image", "inspect", IMAGE],
                       capture_output=True, text=True, timeout=10)
    if r.returncode != 0:
        return False, f"镜像 {IMAGE} 不存在，先构建：docker build -t {IMAGE} -f Dockerfile.test ."
    return True, "ok"

def run_tests(cmd: str = "pytest -q", timeout: int = 60) -> TestResult:
    if cmd.lstrip().startswith("pytest") and not (paths.REPO_ROOT / "tests").exists():
        return _env_error(
            f"仓库根目录下找不到 tests/，当前 REPO_ROOT={paths.REPO_ROOT}。"
            "通常说明启动目录不对或 REPO_ROOT 探测错误。"
        )

    ok, why = docker_ready()
    if not ok:
        return _env_error(duration_s=-1, msg=f"{why}")
    repo = paths.REPO_ROOT
    name = f"rl-test-{uuid.uuid4().hex[:8]}"  # 固定名字，超时才能精确 kill
    argv = [
        "docker", "run", "--rm",
        "--name", name,
        "-v", f"{repo}:/work",  # 仓库挂进容器
        "-w", "/work",  # 工作目录
        "-e", "PYTHONPATH=/work/src",  # 关键：包没装进镜像，靠这个让 import 生效
        "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-e", "PYTHONUNBUFFERED=1",
        "--network", "none",  # 断网：模型生成的代码不该有外网权限
        "--memory", "1g", "--cpus", "1",  # 资源上限，防止死循环/DOS 拖垮宿主机
        IMAGE,
        *shlex.split(cmd),  # 不用 shell=True，避免注入
    ]
    started = time.monotonic()
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill(name)
        return TestResult(ok=False, kind="timeout",
                          summary=f"[超时] {timeout}s 内没跑完。可能是死循环，不要原样重试",
                          duration_s=time.monotonic() - started, failed=[])
    except Exception as e:  # noqa: BLE001
        return _env_error(duration_s=-1, msg=f"{type(e).__name__}: {e}")
    elapsed = time.monotonic() - started
    stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
    # docker 自身出错（不是测试失败）：125/126/127
    if code in (125, 126, 127):
        return _env_error(duration_s=elapsed, msg=f"docker 退出码 {code}: {stderr.strip()[:300]}")
    return parse_pytest(stdout, code, elapsed)

def _tests_fingerprint() -> str:
    h = hashlib.sha256()
    tests = paths.REPO_ROOT / "tests"
    for p in sorted(tests.rglob("*.py")):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()

def run_tests_guarded(cmd: str= DEFAULT_CMD) -> TestResult:
    before = _tests_fingerprint()
    r = run_tests(cmd)
    if _tests_fingerprint() != before:
        return TestResult(
            ok=False, kind="env_error",
            summary="[测试文件被修改] 本次结果不可信。请恢复 tests/ 后重新运行",
            failed=[],
            duration_s=-1,
        )
    return r

def _kill(name: str) -> None:
    """超时后必须杀容器，否则 docker run 的客户端被杀了，容器还在跑。"""
    try:
        subprocess.run(["docker", "kill", name], capture_output=True, timeout=10)
    except Exception:                                         # noqa: BLE001
        pass

if __name__ == '__main__':
    run_tests_guarded()