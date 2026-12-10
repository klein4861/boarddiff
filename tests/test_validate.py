import shutil
from pathlib import Path

import pytest

from boarddiff.errors import BoarddiffError
from boarddiff.validate import validate_project

FIXTURE = Path(__file__).parent / "fixtures" / "basic"


def test_validate_missing_lceda_pro_raises():
    with pytest.raises(BoarddiffError, match="未找到 lceda-pro"):
        validate_project(FIXTURE, lceda_pro="boarddiff-no-such-editor")


def test_validate_fixture_project_passes():
    if shutil.which("lceda-pro") is None:
        pytest.skip("本机未安装 lceda-pro，跳过真机校验")
    assert validate_project(FIXTURE) == []
