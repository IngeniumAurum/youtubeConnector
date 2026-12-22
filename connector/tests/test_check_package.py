import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "skills/youtube-channel-manager/scripts/check_package.py"
spec = importlib.util.spec_from_file_location("check_package", SCRIPT)
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


def errors(duration):
    return checker.check({"title": "T", "description": "0:00 a\n0:20 b\n1:00 c", "duration": duration,
                          "privacy": "private", "made_for_kids": True})[0]


@pytest.mark.parametrize("text,want", [("9:05", 545), ("1:02:03", 3723), ("PT9M", 540), ("PT9M5S", 545),
                                       ("PT1H2M3S", 3723), ("PT45S", 45), ("P1DT1S", 86401)])
def test_durations(text, want):
    assert checker.seconds(text) == want


def test_chapters_against_youtube_duration():
    assert errors("PT9M") == [] and errors("9:00") == []
    assert "after the video ends" in errors("PT50S")[0]
    assert "shorter than 10" in errors("PT1M5S")[0]


@pytest.mark.parametrize("bad", ["soon", "PT", "P"])
def test_bad_duration_is_an_error_not_a_crash(bad):
    assert "Duration must look like" in errors(bad)[0]
