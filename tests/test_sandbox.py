from repoagent.sandbox import parse_pytest


def test_parse_assertion_failure():
    out = """\nFAILED tests/test_a.py::test_fail - assert 3 == 2\n2 failed, 1 passed in 0.00s\n"""
    r = parse_pytest(out, exit_code=1, duration=0.02)
    assert not r.ok and r.kind == "assertion"
    assert "test_a.py::test_fail" in r.summary
    assert "3 == 2" in r.summary

def test_parse_collection_error():
    out = "ERROR tests/test_b.py\n1 error in 0.05s\n"
    r = parse_pytest(out, exit_code=2, duration=0.05)
    assert r.kind == "collection_error"
    assert "test_b.py" in r.summary

def test_summary_capped():
    out = "\n".join(f"FAILED t.py::test_{i} - x" for i in range(50)) + "\n50 failed in 1s\n"
    r = parse_pytest(out, 1, 1.0)
    assert r.summary.count("\n") < 14, "回灌给模型的摘要必须有上限"