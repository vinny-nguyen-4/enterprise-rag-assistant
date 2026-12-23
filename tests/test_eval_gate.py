from eval.run_eval import GATES, run


def test_eval_gate_passes(agent):
    result = run(agent)
    assert result["passed"], result["failures"]
    assert set(GATES) <= set(result["metrics"])
