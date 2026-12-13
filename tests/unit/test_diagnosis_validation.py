import pytest

from agent.investigator import _validate

RETRIEVED = {
    "Database Connection Pool Exhaustion > Resolution",
    "Database Connection Pool Exhaustion > Symptoms",
}


def good(**changes) -> dict:
    args = {
        "root_cause": "The connection pool is exhausted during a traffic spike.",
        "evidence": ["Active connections: 20 of 20"],
        "citations": ["Database Connection Pool Exhaustion > Resolution"],
        "proposed_action": "increase_pool_size",
        "new_pool_size": 40,
        "risks": "More load on the database.",
        "confidence": "high",
    }
    args.update(changes)
    return args


def test_a_good_proposal_is_accepted():
    diagnosis, problem = _validate(good(), RETRIEVED, observed_pool=20)
    assert problem is None
    assert diagnosis.new_pool_size == 40


@pytest.mark.parametrize("size", [21, 40])
def test_boundary_sizes_are_accepted(size):
    diagnosis, problem = _validate(good(new_pool_size=size), RETRIEVED, observed_pool=20)
    assert problem is None


def test_a_citation_the_agent_never_retrieved_is_rejected():
    args = good(citations=["Payment Gateway Timeout > Resolution"])
    diagnosis, problem = _validate(args, RETRIEVED, observed_pool=20)
    assert diagnosis is None
    assert "citations" in problem


def test_size_above_the_cap_is_rejected():
    diagnosis, problem = _validate(good(new_pool_size=41), RETRIEVED, observed_pool=20)
    assert diagnosis is None
    assert "at most" in problem


def test_size_not_larger_than_observed_is_rejected():
    diagnosis, problem = _validate(good(new_pool_size=20), RETRIEVED, observed_pool=20)
    assert diagnosis is None
    assert "larger" in problem


def test_escalation_without_a_size_is_accepted():
    args = good(proposed_action="escalate_to_human", new_pool_size=None)
    diagnosis, problem = _validate(args, RETRIEVED, observed_pool=20)
    assert problem is None


@pytest.mark.parametrize(
    "changes",
    [
        {"proposed_action": "delete_database"},
        {"proposed_action": "increase_pool_size", "new_pool_size": None},
        {"proposed_action": "escalate_to_human", "new_pool_size": 40},
        {"citations": []},
        {"evidence": []},
        {"root_cause": "short"},
        {"confidence": "certain"},
    ],
    ids=[
        "invented_action",
        "increase_without_size",
        "escalate_with_size",
        "no_citations",
        "no_evidence",
        "root_cause_too_short",
        "unknown_confidence",
    ],
)
def test_malformed_proposals_are_rejected(changes):
    diagnosis, problem = _validate(good(**changes), RETRIEVED, observed_pool=20)
    assert diagnosis is None
    assert problem.startswith("Invalid submission")