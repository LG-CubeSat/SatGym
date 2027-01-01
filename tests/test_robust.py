import pytest
import torch

from satgym.algorithms.neural import robust_training
from satgym.evaluation import results, robust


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


def test_every_statistic_matches_a_plain_calculation(tmp_path):
    g = torch.Generator().manual_seed(1)
    error, valid = (
        3 * torch.rand(200, 30, generator=g).double(),
        torch.rand(200, 30, generator=g) < 0.8,
    )
    count = results.drawn(30, 50)
    assert (count.sum(1) == 30).all() and (count[0] == 1).all()
    found = results.errors(error, valid, count)
    assert abs(found["Mean error"][0] - error[valid].mean()) < 1e-9
    for name, part in results.PARTS.items():
        assert abs(found[name][0] - error[valid].quantile(part)) < 0.01
        again = error.repeat_interleave(count[7], 1), valid.repeat_interleave(count[7], 1)
        assert abs(found[name][7] - again[0][again[1]].quantile(part)) < 0.01


def test_a_smaller_error_and_fewer_wrong_answers_count_as_better():
    noise = 0.01 * torch.randn(1001, generator=torch.Generator().manual_seed(0)).double()
    low, high = 0.2 + noise, 0.4 + noise
    for name in ("95% error", "Sure but wrong", "Off by over 5° at least once"):
        assert (
            results.judge(name, low, high)["better"]
            and not results.judge(name, high, low)["better"]
        )
    assert results.judge("Within 1°", high, low)["better"]
    rows = [{"pair": "one", "measure": "x", "p": p} for p in (0.04, 0.001, 0.5)]
    results.verdicts(rows)
    assert [r["clear"] for r in rows] == [True, True, False]
    assert [r["holds"] for r in rows] == [False, True, False]


def test_tables_go_between_their_marks():
    text = "a\n<!-- table: x y -->\nold\n<!-- end -->\nb"
    once = results.fill(text, {"x y": "| new |"})
    assert "old" not in once and "| new |" in once and once.endswith("\nb")
    assert results.fill(once, {"x y": "| new |"}) == once


def test_each_star_tracker_has_flights_of_its_own(tmp_path, monkeypatch):
    out, data = tmp_path / "out", tmp_path / "data"
    stars = {"one_chip": b"small", "two_chips": b"large"}
    for system, weights in stars.items():
        (out / system).mkdir(parents=True)
        for name in ("star_picker.pt", "star_namer.pt"):
            (out / system / name).write_bytes(weights)
    asked = []

    def record(shards, data, models, say):
        asked.append((shards, models, robust_training.flights_folder(data, models)))
        raise InterruptedError

    monkeypatch.setattr(robust_training, "record_faulty_flights", record)
    for system in stars:
        with pytest.raises(InterruptedError):
            robust_training.make_estimator(system, 1, 6, data, out, tmp_path)
    assert [(n, m) for n, m, _ in asked] == [(6, out / "one_chip"), (6, out / "two_chips")]
    assert asked[0][2] != asked[1][2]
    asked[0][2].mkdir(parents=True)  # a run that stopped after two parts goes on to six
    (asked[0][2] / "flights_0.pt").touch()
    (asked[0][2] / "flights_1.pt").touch()
    with pytest.raises(InterruptedError):
        robust_training.make_estimator("one_chip", 1, 6, data, out, tmp_path)
    assert asked[2][0] == 6
