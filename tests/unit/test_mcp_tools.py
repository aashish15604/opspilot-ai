import pytest

from mcp_server.simulation.state import load_state, read_all
from mcp_server.tools import log_search
from mcp_server.tools.diagnostics import get_pool_status
from mcp_server.tools.log_search import search_logs
from mcp_server.tools.remediation import increase_pool_size

LOG = """2026-12-13 09:00:01 INFO payment-service Service started
2026-12-13 09:32:45 WARNING payment-service Pool at maximum
2026-12-13 09:34:05 ERROR payment-service Database connection timeout order_id=1
2026-12-13 09:35:15 ERROR payment-service Database connection timeout order_id=2
2026-12-13 09:35:16 ERROR payment-service Connection pool exhausted
"""


@pytest.fixture
def sample_log(tmp_path, monkeypatch):
    path = tmp_path / "payment-service.log"
    path.write_text(LOG, encoding="utf-8")
    monkeypatch.setattr(log_search, "LOG_FILE", path)


# ---------- log search (read-only) ----------

def test_filter_by_level(sample_log):
    assert search_logs(level="ERROR")["total_matches"] == 3


def test_level_is_case_insensitive(sample_log):
    assert search_logs(level="error")["total_matches"] == 3


def test_keyword_is_case_insensitive(sample_log):
    assert search_logs(keyword="TIMEOUT")["total_matches"] == 2


def test_keyword_and_level_together(sample_log):
    assert search_logs(keyword="exhausted", level="ERROR")["total_matches"] == 1


def test_limit_caps_the_lines_but_not_the_total(sample_log):
    result = search_logs(level="ERROR", limit=1)
    assert len(result["lines"]) == 1
    assert result["total_matches"] == 3


def test_limit_zero_becomes_one(sample_log):
    assert len(search_logs(limit=0)["lines"]) == 1


def test_no_match_returns_empty(sample_log):
    assert search_logs(keyword="banana") == {"total_matches": 0, "lines": []}


def test_unknown_level_is_rejected(sample_log):
    with pytest.raises(ValueError):
        search_logs(level="BANANA")


# ---------- pool status (read-only) ----------

def test_default_pool_is_at_maximum():
    status = get_pool_status()
    assert status["pool_size"] == 20
    assert status["pool_at_maximum"] is True


def test_status_reflects_a_change():
    increase_pool_size(40, "k1")
    status = get_pool_status()
    assert status["pool_size"] == 40
    assert status["pool_at_maximum"] is False


# ---------- the fix tool ----------

def test_first_call_changes_the_pool():
    result = increase_pool_size(40, "k1")
    assert result["status"] == "executed"
    assert (result["old_pool_size"], result["new_pool_size"]) == (20, 40)
    assert result["replayed"] is False
    assert load_state()["pool_size"] == 40


def test_same_key_is_replayed_and_changes_nothing():
    increase_pool_size(40, "k1")
    again = increase_pool_size(40, "k1")
    assert again["replayed"] is True
    assert load_state()["pool_size"] == 40


def test_same_key_with_a_different_size_still_returns_the_first_result():
    increase_pool_size(30, "k1")
    again = increase_pool_size(40, "k1")
    assert again["replayed"] is True
    assert again["new_pool_size"] == 30
    assert load_state()["pool_size"] == 30


@pytest.mark.parametrize("size", [20, 10, 0, -5])
def test_size_must_be_larger_than_current(size):
    with pytest.raises(ValueError):
        increase_pool_size(size, "k1")
    assert load_state()["pool_size"] == 20
    assert read_all()["executions"] == {}


@pytest.mark.parametrize("size", [41, 100, 500])
def test_size_above_the_cap_is_rejected(size):
    with pytest.raises(ValueError):
        increase_pool_size(size, "k1")
    assert load_state()["pool_size"] == 20


@pytest.mark.parametrize("key", ["", " ", "   "])
def test_empty_key_is_rejected(key):
    with pytest.raises(ValueError):
        increase_pool_size(40, key)
    assert load_state()["pool_size"] == 20