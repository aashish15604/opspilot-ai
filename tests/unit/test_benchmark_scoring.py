from evals.run_benchmark import score

POOL = "Database Connection Pool Exhaustion"
EXPECTED = {"expected_action": "increase_pool_size", "expected_runbook": POOL}


def make_out(action="increase_pool_size", size=40, citations=None, tools=None, rejected=0, accepted=True):
    tools = tools if tools is not None else ["get_pool_status", "search_runbooks", "submit_diagnosis"]
    trace = [{"tool": t, "is_error": False} for t in tools]
    trace += [{"tool": "submit_diagnosis", "is_error": True}] * rejected
    diagnosis = None
    if accepted:
        diagnosis = {
            "proposed_action": action,
            "new_pool_size": size if action == "increase_pool_size" else None,
            "citations": citations if citations is not None else [f"{POOL} > Resolution"],
        }
    return {"diagnosis": diagnosis, "trace": trace, "steps": 3, "timings": [{"what": "model", "seconds": 2.5}] * 3}


def test_a_fully_correct_run_scores_everything():
    s = score(EXPECTED, make_out())
    assert s["accepted"] and s["action_correct"] and s["runbook_cited"] and s["followed_procedure"]
    assert s["model_calls"] == 3 and s["model_seconds"] == [2.5, 2.5, 2.5]


def test_the_wrong_action_is_not_correct():
    s = score(EXPECTED, make_out(action="escalate_to_human"))
    assert s["accepted"] is True
    assert s["action_correct"] is False


def test_no_accepted_diagnosis_counts_as_incorrect():
    s = score(EXPECTED, make_out(accepted=False))
    assert s["accepted"] is False
    assert s["action"] is None
    assert s["action_correct"] is False
    assert s["runbook_cited"] is False


def test_the_runbook_must_be_the_expected_one():
    s = score(EXPECTED, make_out(citations=["Payment Gateway Timeout > Resolution"]))
    assert s["runbook_cited"] is False


def test_scenarios_without_an_expected_runbook_are_not_scored_on_citations():
    expected = {"expected_action": "escalate_to_human", "expected_runbook": None}
    s = score(expected, make_out(action="escalate_to_human"))
    assert s["runbook_cited"] is None
    assert s["action_correct"] is True


def test_the_procedure_needs_evidence_and_a_runbook_search():
    assert score(EXPECTED, make_out(tools=["search_runbooks", "submit_diagnosis"]))["followed_procedure"] is False
    assert score(EXPECTED, make_out(tools=["get_pool_status", "submit_diagnosis"]))["followed_procedure"] is False


def test_rejected_submissions_are_counted():
    assert score(EXPECTED, make_out(rejected=2))["rejected_submissions"] == 2

def test_tool_arguments_and_evidence_are_recorded():
    out = make_out()
    out["diagnosis"]["evidence"] = ["Active connections: 20 of 20"]
    out["trace"][0]["args"] = {"level": "ERROR"}
    s = score(EXPECTED, out)
    assert s["tool_calls"][0] == {"tool": "get_pool_status", "args": {"level": "ERROR"}}
    assert s["evidence"] == ["Active connections: 20 of 20"]