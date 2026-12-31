import torch

from cubesat_adcs.evaluation import robust


def test_comparisons_pair_the_same_spacecraft(tmp_path, monkeypatch):
    """Method "a" has half the error of "b", but is silent in the hardest moments of some craft."""
    monkeypatch.setattr(robust, "CASES", {"everything": [], "gyro silent": []})
    g = torch.Generator().manual_seed(0)
    for case in robust.CASES:
        error = 0.2 + 2.5 * torch.rand(600, 40, generator=g)
        spread, valid = torch.full_like(error, 0.1), torch.ones_like(error)
        a = torch.stack([error / 2, spread, (error < 2.5).float()], -1)
        b = torch.stack([error, spread, valid], -1)
        saved = [{"dt": 0.1}, torch.stack([a, b]), ["a", "b"]]
        torch.save(saved, tmp_path / f"{robust._file(case)}.pt")
    within = robust.versus(tmp_path, [("a", "b")], 500)[0]
    assert within["measure"] == "Within 1°"
    assert abs(within["share"] - 0.72) < 0.02 and abs(within["other"] - 0.32) < 0.02
    assert 0 < within["low"] < within["share"] - within["other"] < within["high"]
    for r in robust.shared(tmp_path, [("a", "b")], 20):
        assert abs(r["ratio"] - 0.5) < 1e-3 and r["low"] <= r["ratio"] <= r["high"]
