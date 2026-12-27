"""JC-004: a retired source is not crawled by default, but is still known (for reparse)."""

import pytest

from crawler.__main__ import main
from crawler.sources import ACTIVE, SOURCES


def test_retired_source_is_not_crawled_by_default():
    assert "topdev" not in ACTIVE


def test_retired_source_is_still_known_for_reparse():
    assert "topdev" in SOURCES


def test_reparse_accepts_retired_source(capsys):
    # Regression (JC-004): reparse once used ACTIVE, so `--source topdev` was rejected.
    with pytest.raises(SystemExit):  # argparse exits after printing --help
        main(["reparse", "--help"])
    out = capsys.readouterr().out
    assert "topdev" in out
