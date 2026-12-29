from ast_weaver_python.errors import WeaveError
from ast_weaver_python.gates import syntax


def test_syntax_gate_reports_only_new_findings() -> None:
    before = "def broken(:\n    pass\n"
    assert syntax.verify(before, before, "x.py")
    try:
        syntax.verify("x = 1\n", "x = (\n", "x.py")
    except WeaveError as error:
        assert error.code == "GATE_FAILED"
    else:
        raise AssertionError("new syntax error was accepted")

