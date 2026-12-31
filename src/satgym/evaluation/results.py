"""Every statistic of the chip systems against the fair Kalman filter, from the errors that
``satgym.evaluation.robust`` saved. Fills the tables in the pages given.

``python -m satgym.evaluation.results docs/benchmarks/chips docs/results.md docs/results-tables.md``

A window is one case, or one part of it: while the trouble lasts, and after it. Ranges hold 95% of
repeats with other spacecraft. Whole spacecraft are drawn, the same for both methods.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

import torch
from torch import Tensor

from satgym.algorithms.library import SYSTEMS
from satgym.evaluation.robust import CASES, PASSING, TITLES, _file

FAIR = "fair_catalog"
SHOWN = (FAIR, "free_one_chip", "one_chip", "free_two_chips", "two_chips")
PAIRS = {
    "one": ("one_chip", FAIR),
    "two": ("two_chips", FAIR),
    "one_same": ("one_chip", "free_one_chip"),
    "two_same": ("two_chips", "free_two_chips"),
    "one_first": ("one_chip", "free_catalog"),
    "two_first": ("two_chips", "free_catalog"),
    "two_one": ("two_chips", "one_chip"),
}
# Counted moments / all moments. More is better for the first group, less for the second.
GOOD = {
    "Answers at all": lambda e, s, v: v,
    **{f"Within {x}°": (lambda e, s, v, x=x: v & (e < x)) for x in (0.05, 0.1, 0.25, 0.5, 1, 2, 5)},
}
BAD = {
    **{f"Answer off by over {x}°": (lambda e, s, v, x=x: v & (e > x)) for x in (1, 2, 5, 10, 20)},
    "Sure but wrong": lambda e, s, v: v & (e > 1) & (e > 3 * s),
    "Sure but wrong by over 5°": lambda e, s, v: v & (e > 5) & (e > 3 * s),
}
HONEST = "True error inside its own 3-sigma limit"  # of its answers
PARTS = {"Median error": 0.5, "90% error": 0.9, "95% error": 0.95, "99% error": 0.99}
MEANS = {"Mean error": 1, "Root mean square error": 2}
ERRORS = [*PARTS, *MEANS]
BOTH = ", when both answer"
LESS = {*BAD, *ERRORS, *(e + BOTH for e in ERRORS)}
HARM = ("Sure but wrong", "Off by over")  # events that are bad


def windows(parts: Path) -> list[tuple[str, str, Tensor, list[str]]]:
    """Case, span, [method, step, craft, (error, own opinion of it, valid)] and the methods. The
    span "whole" of a case with passing trouble joins the other two and the 5 s between them."""
    out = []
    for case in CASES:
        about, data, names = torch.load(parts / f"{_file(case)}.pt", weights_only=True)
        time = torch.arange(1, data.shape[1] + 1) * about["dt"]
        spans = {"trouble": (20, 40), "after": (45, 1e9), "whole": (20, 1e9)}
        for span, (low, high) in (spans if case in PASSING else {"flight": (10, 1e9)}).items():
            out.append((case, span, data[:, (time > low) & (time <= high)].double(), names))
    return out


def drawn(craft: int, draws: int) -> Tensor:
    """How often each spacecraft is in each repeat [1 + draws, craft]. The first is the real one."""
    g = torch.Generator().manual_seed(0)
    who = torch.randint(craft, (draws, craft), generator=g)
    count = torch.zeros(draws, craft, dtype=torch.int32)
    count.scatter_add_(1, who, torch.ones_like(who, dtype=torch.int32))
    return torch.cat([torch.ones(1, craft, dtype=torch.int32), count])


def _ratio(top: Tensor, bottom: Tensor, count: Tensor) -> Tensor:
    return (count.double() @ top.double()) / (count.double() @ bottom.double())


def errors(error: Tensor, use: Tensor, count: Tensor) -> dict[str, Tensor]:
    """Sizes of the errors [step, craft] at the moments to ``use``, for every repeat."""
    out = {
        k: _ratio((error**p * use).sum(0), use.sum(0), count) ** (1 / p) for k, p in MEANS.items()
    }
    craft = torch.arange(error.shape[1]).expand_as(error)[use]
    size, order = error[use].sort()
    craft, found = craft[order], []
    parts = torch.tensor(list(PARTS.values()), dtype=torch.float64)
    for some in count.split(200):
        total = some[:, craft].cumsum(1, dtype=torch.int32)
        at = (parts * total[:, -1:]).ceil().int().clamp(min=1)
        found.append(size[torch.searchsorted(total, at)])
    return out | dict(zip(PARTS, torch.cat(found).T, strict=True))


def measure(data: Tensor, names: list[str], count: Tensor) -> dict[str, tuple[Tensor, Tensor]]:
    """Every statistic of both methods of every pair, for every repeat."""
    alone = {}
    for k in {m for pair in PAIRS.values() for m in pair}:
        e, s, v = data[names.index(k)].unbind(-1)
        v = v > 0
        all_ = torch.ones_like(v).sum(0)
        alone[k] = {n: _ratio(f(e, s, v).sum(0), all_, count) for n, f in {**GOOD, **BAD}.items()}
        alone[k][HONEST] = _ratio((v & (e < 3 * s)).sum(0), v.sum(0), count)
        alone[k] |= errors(e, v, count)
    out = {}
    for pair, (one, other) in PAIRS.items():
        a, b = (data[names.index(k)] for k in (one, other))
        both = (a[..., 2] > 0) & (b[..., 2] > 0)
        x, y = (errors(z[..., 0], both, count) for z in (a, b))
        out[pair] = {k: (alone[one][k], alone[other][k]) for k in alone[one]}
        out[pair] |= {k + BOTH: (x[k], y[k]) for k in ERRORS}
    return out


def judge(name: str, a: Tensor, b: Tensor) -> dict:
    """Difference of two shares, or ratio of two errors, its range and whether chance explains it."""
    ratio = name.removesuffix(BOTH) in ERRORS
    gap = (a / b).log() if ratio else a - b
    low, high = gap[1:].quantile(torch.tensor([0.025, 0.975], dtype=torch.float64))
    p = 2 * min((gap[1:] <= 0).double().mean().item(), (gap[1:] >= 0).double().mean().item())
    show = torch.stack([gap[0], low, high])
    value, low, high = (show.exp() if ratio else show).tolist()
    better = gap[0].item() * (-1 if name in LESS or name.startswith(HARM) else 1)
    return {"measure": name, "ours": a[0].item(), "theirs": b[0].item(),
            "kind": "ratio" if ratio else "difference", "change": value, "low": low, "high": high,
            "p": min(1.0, max(p, 2 / (len(gap) - 1))), "better": better > 0}  # fmt: skip


def verdicts(rows: list[dict]) -> None:
    """Clear on its own, and still clear after Holm's correction for the number of windows."""
    groups = {}
    for r in rows:
        groups.setdefault((r["pair"], r["measure"]), []).append(r)
    for group in groups.values():
        level = True
        for i, r in enumerate(sorted(group, key=lambda r: r["p"])):
            level = level and r["p"] * (len(group) - i) <= 0.05
            r["holds"] = level
            r["clear"] = r["p"] < 0.05


def head_to_head(data: Tensor, names: list[str], pair: str) -> dict:
    """Shares of the time: which of the two has a good answer, and which a bad one."""
    (e, _, v), (f, _, w) = (data[names.index(k)].unbind(-1) for k in PAIRS[pair])
    v, w = v > 0, w > 0
    good, fine, off, astray = v & (e < 1), w & (f < 1), v & (e > 5), w & (f > 5)
    of = {
        "both within 1°": good & fine, "only ours within 1°": good & ~fine,
        "only theirs within 1°": fine & ~good, "neither within 1°": ~good & ~fine,
        "ours within 1°, theirs off by over 5°": good & astray,
        "theirs within 1°, ours off by over 5°": fine & off,
        "both answer": v & w, "both answer, ours closer": v & w & (e < f),
        "both answer, ours at least 2 times closer": v & w & (2 * e < f),
        "both answer, theirs at least 2 times closer": v & w & (e > 2 * f),
        "ours at least 1° closer": v & w & (f - e > 1), "theirs at least 1° closer": v & w & (e - f > 1),
        "only ours answers": v & ~w, "only theirs answers": w & ~v,
    }  # fmt: skip
    return {k: x.double().mean().item() for k, x in of.items()}


def by_craft(data: Tensor, names: list[str], method: str) -> dict[str, Tensor]:
    """What happens to a spacecraft at least once in a flight [craft]."""
    e, s, v = data[names.index(method)].unbind(-1)
    v = v > 0
    wrong = v & (e > 1) & (e > 3 * s)
    run, longest = torch.zeros(e.shape[1]), torch.zeros(e.shape[1])
    for now in wrong:
        run = (run + 1) * now
        longest = torch.maximum(longest, run)
    return {
        "Sure but wrong at least once": wrong.any(0),
        "Sure but wrong for 5 s without a break": longest >= 50,
        **{f"Off by over {x}° at least once": (v & (e > x)).any(0) for x in (5, 10, 20)},
        "Within 1° all the time": (v & (e < 1)).all(0),
        "Within 1° at least once": (v & (e < 1)).any(0),
    }


def by_time(case: str, data: Tensor, names: list[str], method: str, dt: float) -> dict[str, Tensor]:
    """Which spacecraft are within 1° at some moments: after the start, and around the trouble."""
    e, _, v = data[names.index(method)].unbind(-1)
    good = (v > 0) & (e < 1)
    if case in PASSING:
        moments = (18, 21, 25, 30, 39.9, 41, 45, 50, 60)
        return {f"Within 1° at {t} s": good[round(t / dt) - 1] for t in moments}
    return {f"Within 1° by {t} s": good[: round(t / dt)].any(0) for t in (1, 2, 5, 10, 30, 60)}


def events(parts: Path, count: Tensor) -> list[dict]:
    """Shares of spacecraft, as a mean over the cases, with the ranges against the fair filter."""
    found: dict[tuple[str, str], dict[str, list[Tensor]]] = {}
    worst = dict.fromkeys(SHOWN, 0.0)
    for case in CASES:
        about, data, names = torch.load(parts / f"{_file(case)}.pt", weights_only=True)
        time = torch.arange(1, data.shape[1] + 1) * about["dt"]
        later = data[:, time > (20 if case in PASSING else 10)]
        for k in SHOWN:
            e, _, v = later[names.index(k)].unbind(-1)
            worst[k] = max(worst[k], e[v > 0].max().item())
            kinds = {"craft": by_craft(later, names, k)}
            kinds["recovery" if case in PASSING else "start"] = by_time(
                case, data, names, k, about["dt"]
            )
            for kind, x in kinds.items():
                for name, who in x.items():
                    found.setdefault((kind, name), {}).setdefault(k, []).append(who.double())
    rows = []
    for (kind, name), of in found.items():
        share = {k: torch.stack(x).mean(0) for k, x in of.items()}
        share = {k: _ratio(x, torch.ones_like(x), count) for k, x in share.items()}
        row = {"kind": kind, "measure": name, **{k: x[0].item() for k, x in share.items()}}
        for k in SYSTEMS:
            row[f"{k} change"] = judge(name, share[k], share[FAIR])
        rows.append(row)
    rows.append({"kind": "worst", "measure": "Worst error of all, deg", **worst})
    return rows


def means(parts: Path) -> dict:
    """Shares of every recorded method, as means over the cases, in the same time as the main table."""
    rows = {}
    for case in CASES:
        about, data, names = torch.load(parts / f"{_file(case)}.pt", weights_only=True)
        time = about["dt"] * torch.arange(1, data.shape[1] + 1)
        for k, x in zip(names, data[:, time > (20 if case in PASSING else 10)], strict=True):
            e, spread, v = x.unbind(-1)
            wrong = (v > 0) & (e > torch.clamp(3 * spread, min=1.0))
            shares = [((v > 0) & (e < limit)).double().mean() for limit in (1, 5)]
            rows.setdefault(k, []).append(torch.stack([*shares, wrong.double().mean()]))
    kinds = ("within_1", "within_5", "sure_but_wrong")
    return {
        k: dict(zip(kinds, torch.stack(r).mean(0).tolist(), strict=True)) for k, r in rows.items()
    }


def curves(parts: Path) -> dict:
    """Every half second of every case: the share of spacecraft within 1 degree, and the error of the
    median one, where no answer counts as 180 degrees."""
    out = {}
    for case in CASES:
        about, data, names = torch.load(parts / f"{_file(case)}.pt", weights_only=True)
        every = round(0.5 / about["dt"])
        out[case] = {"time_s": [round(0.5 * (i + 1), 1) for i in range(data.shape[1] // every)]}
        for k in SHOWN:
            e, _, v = data[names.index(k)].unbind(-1)
            e = torch.where(v > 0, e, 180.0).unflatten(0, (-1, every))
            within = (e < 1).double().mean((1, 2))
            middle = e.mean(1).median(1).values
            out[case][k] = {
                "within_1": _round(within.tolist()),
                "median_deg": _round(middle.tolist()),
            }
    return out


def _round(x):
    """Six digits, so that rounding once more for print cannot change the last digit."""
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_round(v) for v in x]
    return float(f"{x:.6g}") if isinstance(x, float) else x


def everything(parts: Path, draws: int) -> dict:
    flown = windows(parts)
    count = drawn(flown[0][2].shape[2], draws)
    rows, duel, pooled = [], [], {}
    for case, span, data, names in flown:
        found = measure(data, names, count)
        about = {"case": case, "span": span}
        for pair, both in found.items():
            for name, (a, b) in both.items():
                ratio = name.removesuffix(BOTH) in ERRORS
                # As in the main table: shares over the whole time, errors while the trouble lasts.
                if span in ("flight", "trouble" if ratio else "whole"):
                    pooled.setdefault((pair, name), []).append((a, b))
                if span != "whole":
                    rows.append({"pair": pair, **about, **judge(name, a, b)})
        if span in ("flight", "whole"):
            duel += [{"pair": p, **about, **head_to_head(data, names, p)} for p in PAIRS]
        print(case, span, flush=True)
    verdicts(rows)
    total = []
    for (pair, name), x in pooled.items():
        a, b = (torch.stack(z) for z in zip(*x, strict=True))
        if name.removesuffix(BOTH) in ERRORS:
            a, b = a.log().mean(0).exp(), b.log().mean(0).exp()
        else:
            a, b = a.mean(0), b.mean(0)
        total.append({"pair": pair, **judge(name, a, b)})
    return {
        "draws": draws,
        "total": total,
        "rows": rows,
        "duel": duel,
        "events": events(parts, count),
    }


# ---- Tables ----


def _md(head: list[str], lines: list[list[str]]) -> str:
    return "\n".join("| " + " | ".join(x) + " |" for x in [head, ["---"] * len(head), *lines])


def _size(r: dict, k: str) -> str:
    if r["kind"] == "ratio":
        return f"{r[k]:.3f}°" if r[k] < 1 else f"{r[k]:.1f}°"
    return f"{100 * r[k]:.1f}%"


def _change(r: dict) -> str:
    if r["kind"] == "ratio":
        text = f"{r['change']:.2f}× ({r['low']:.2f} to {r['high']:.2f})"
    else:
        text = f"{100 * r['change']:+.1f} ({100 * r['low']:+.1f} to {100 * r['high']:+.1f})"
    return text


def _word(r: dict) -> str:
    if r["p"] >= 0.05:
        return "tie"
    return "**AKD better**" if r["better"] else "filter better"


def _where(r: dict) -> str:
    return r["case"] + {"trouble": ", during", "after": ", after"}.get(r["span"], "")


def summary_table(d: dict, pairs: tuple[str, str]) -> str:
    of = {(r["pair"], r["measure"]): r for r in d["total"]}
    head = ["Measure"]
    for p in pairs:
        head += [TITLES[PAIRS[p][1]], TITLES[PAIRS[p][0]], "Change (95% range)", "Verdict"]
    if PAIRS[pairs[0]][1] == PAIRS[pairs[1]][1]:
        head.pop(5)
    lines = []
    for name in dict.fromkeys(r["measure"] for r in d["total"]):
        line = [name]
        for i, p in enumerate(pairs):
            r = of[p, name]
            cells = [_size(r, "theirs"), _size(r, "ours"), _change(r), _word(r)]
            # Moments when both answer are others for each pair, so that the filter's errors differ.
            line += cells[1:] if i and len(head) == 8 else cells
        lines.append(line)
    return _md(head, lines)


def score_table(d: dict) -> str:
    head = ["Measure"]
    for p in ("one", "two", "one_same", "two_same"):
        head.append(f"{TITLES[PAIRS[p][0]].removeprefix('Spiking, ')} against "
                    + ("star catalogue" if PAIRS[p][1] == FAIR else "same star tracker"))  # fmt: skip
    lines = []
    for name in dict.fromkeys(r["measure"] for r in d["rows"]):
        line = [name]
        for p in ("one", "two", "one_same", "two_same"):
            x = [r for r in d["rows"] if r["pair"] == p and r["measure"] == name]
            won = [r for r in x if r["clear"] and r["better"]]
            lost = [r for r in x if r["clear"] and not r["better"]]
            strict = [sum(r["holds"] for r in y) for y in (won, lost)]
            tie = len(x) - len(won) - len(lost)
            line.append(f"**{len(won)}** / {tie} / {len(lost)} ({strict[0]} / {strict[1]})")
        lines.append(line)
    return _md(head, lines)


def case_table(d: dict, name: str, pairs=("one", "two")) -> str:
    of = {(r["pair"], r["case"], r["span"]): r for r in d["rows"] if r["measure"] == name}
    same = PAIRS[pairs[0]][1] != FAIR
    head = ["Window", "Filter", "One AKD1500", "Change", "Filter", "Two AKD1500s", "Change"]
    split = same or name.endswith(BOTH)
    lines = []
    for (_, case, span), r in [(k, r) for k, r in of.items() if k[0] == pairs[0]]:
        s, line = of[pairs[1], case, span], [_where(r)]
        for q in (r, s):
            mark = ("**", "**") if q["clear"] and q["better"] else ("", "")
            text = f"{mark[0]}{_change(q)}{mark[1]}"
            if q["clear"] and not q["better"]:
                text += " ▼"
            line += [_size(q, "theirs"), _size(q, "ours"), text + (" ★" if q["holds"] else "")]
        lines.append(line if split else line[:4] + line[5:])
    return _md(head if split else head[:4] + head[5:], lines)


def duel_table(d: dict) -> str:
    pairs = ("one", "two", "one_same", "two_same")
    mean = lambda p, k: sum(r[k] for r in d["duel"] if r["pair"] == p) / len(CASES)
    names = [k for k in d["duel"][0] if k not in ("pair", "case", "span")]
    head = ["Share of the time", "One AKD1500, star catalogue", "Two AKD1500s, star catalogue",
            "One AKD1500, same star tracker", "Two AKD1500s, same star tracker"]  # fmt: skip
    say = lambda k: k.replace("ours", "AKD").replace("theirs", "filter")
    return _md(
        head,
        [
            [say(k)[0].upper() + say(k)[1:], *(f"{100 * mean(p, k):.1f}%" for p in pairs)]
            for k in names
        ],
    )


def event_table(d: dict, kind: str) -> str:
    """Both filters with the star catalogue or not, both systems, and the change from the first."""
    head = [TITLES[FAIR], TITLES["one_chip"], "Change (95% range)", "Verdict"]
    head += [TITLES["two_chips"], "Change (95% range)", "Verdict"]
    head += [TITLES["free_one_chip"], TITLES["free_two_chips"]]
    lines = []
    for r in d["events"]:
        if r["kind"] == kind:
            share = lambda k, r=r: f"{100 * r[k]:.1f}%"
            line = [r["measure"], share(FAIR)]
            for k in SYSTEMS:
                line += [share(k), _change(r[f"{k} change"]), _word(r[f"{k} change"])]
            lines.append([*line, share("free_one_chip"), share("free_two_chips")])
        elif r["kind"] == "worst" and kind == "craft":
            size = {k: f"{r[k]:.0f}°" for k in SHOWN}
            line = [r["measure"].removesuffix(", deg"), size[FAIR], size["one_chip"], "", ""]
            line += [size["two_chips"], "", "", size["free_one_chip"], size["free_two_chips"]]
            lines.append(line)
    return _md(["Mean over the cases", *head], lines)


def list_table(d: dict, pair: str, better: bool) -> str:
    """Every window and measure where one of the two is clearly better."""
    lines = []
    for name in dict.fromkeys(r["measure"] for r in d["rows"]):
        for r in d["rows"]:
            if (r["pair"], r["measure"], r["better"]) == (pair, name, better) and r["clear"]:
                star = " ★" if r["holds"] else ""
                lines.append(
                    [name, _where(r), _size(r, "theirs"), _size(r, "ours"), _change(r) + star]
                )
    ours, theirs = (TITLES[k] for k in PAIRS[pair])
    return _md(["Measure", "Window", theirs, ours, "Change (95% range)"], lines)


LEVELS = {"nominal": "Normal", "degraded": "Noisier", "severe": "Much noisier",
          "held_out": "Other defects"}  # fmt: skip


def _share(r: dict) -> str:
    return f"{100 * r['right']:.1f}%"


def image_table(folder: Path) -> str:
    rows = json.loads((folder / "star_tracker/images.json").read_text("utf-8"))["skies"]
    of = {(r["level"], r["method"]): r for r in rows if r["view"] == "stars in view"}
    lines = []
    for level, title in LEVELS.items():
        r = [of[level, m] for m in ("catalog", "one_chip", "two_chips")]
        arc = [f"{x['median_arcsec']:.0f} / {x['p95_arcsec']:.0f}″" for x in r]
        wrong = [f"{100 * x['wrong']:.1f}%" for x in r]
        lines.append([title, *map(_share, r), *arc, " / ".join(wrong)])
    who = ("star catalogue", "one AKD1500", "two AKD1500s")
    head = ["Images", *(f"Solved, {w}" for w in who), *(f"Error, {w}" for w in who), "Wrong"]
    return _md(head, lines)


def defect_table(folder: Path) -> str:
    """``before`` is the star tracker of one chip in this file, and ``after`` that of two."""
    rows = json.loads((folder / "star_tracker/defects.json").read_text("utf-8"))["rows"]
    of = {(r["defect"], r["method"]): r for r in rows}
    names = list(dict.fromkeys(r["defect"] for r in rows))
    gain = lambda n: of[n, "before"]["right"] - of[n, "catalog"]["right"]
    lines = []
    for n in sorted(names, key=gain, reverse=True):
        c, one, two = (of[n, m] for m in ("catalog", "before", "after"))
        gaps = [f"{100 * (x['right'] - c['right']):+.1f}" for x in (one, two)]
        arc = " / ".join(f"{x['median_arcsec']:.0f}" for x in (c, one, two)) + "″"
        lines.append([n.capitalize(), _share(c), _share(one), gaps[0], _share(two), gaps[1], arc])
    mean = [
        sum(of[n, m]["right"] for n in names) / len(names) for m in ("catalog", "before", "after")
    ]
    lines.append(["**Mean**", f"{mean[0]:.1%}", f"{mean[1]:.1%}", f"{100 * (mean[1] - mean[0]):+.1f}",
                  f"{mean[2]:.1%}", f"{100 * (mean[2] - mean[0]):+.1f}", ""])  # fmt: skip
    return _md(["One defect at a time", "Star catalogue", "One AKD1500", "Points", "Two AKD1500s",
                "Points", "Median error"], lines)  # fmt: skip


def tables(d: dict, folder: Path) -> dict[str, str]:
    out = {
        "total": summary_table(d, ("one", "two")),
        "total same": summary_table(d, ("one_same", "two_same")),
        "score": score_table(d),
        "duel": duel_table(d),
        **{k: event_table(d, k) for k in ("craft", "start", "recovery")},
        "total first": summary_table(d, ("one_first", "two_first")),
        **{
            f"{word} {p}": list_table(d, p, word == "wins")
            for p in ("one", "two", "one_same", "two_same")
            for word in ("wins", "losses")
        },
        "images": image_table(folder),
        "defects": defect_table(folder),
    }
    for name in dict.fromkeys(r["measure"] for r in d["rows"]):
        out[f"case {name}"] = case_table(d, name)
        out[f"same {name}"] = case_table(d, name, ("one_same", "two_same"))
    return out


def fill(text: str, made: dict[str, str]) -> str:
    """Put each table between its ``<!-- table: NAME -->`` and the next ``<!-- end -->``."""

    def one(m: re.Match) -> str:
        return f"<!-- table: {m[1]} -->\n\n{made[m[1]]}\n\n<!-- end -->"

    return re.sub(r"<!-- table: (.+?) -->.*?<!-- end -->", one, text, flags=re.DOTALL)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("pages", type=Path, nargs="+")
    parser.add_argument("--draws", type=int, default=4000)
    parser.add_argument("--fill", action="store_true", help="only write the tables again")
    a = parser.parse_args()
    saved = a.folder / "parts" / "all_stats.json"  # large, and made again in a minute
    if not a.fill:
        d = everything(a.folder / "parts", a.draws)
        saved.write_text(json.dumps(d, indent=0) + "\n", encoding="utf-8", newline="\n")
        short = {k: d[k] for k in ("draws", "total", "duel", "events")}
        short = (
            json.dumps(
                _round(
                    short
                    | {"means": means(a.folder / "parts"), "curves": curves(a.folder / "parts")}
                )
            )
            + "\n"
        )
        (a.folder / "summary.json").write_text(short, encoding="utf-8", newline="\n")
        with (a.folder / "all_stats.csv").open("w", encoding="utf-8", newline="") as f:
            rows = [
                _round(r) | {"pair": " against ".join(TITLES[k] for k in PAIRS[r["pair"]])}
                for r in d["rows"]
                if r["pair"] in ("one", "two", "one_same", "two_same")
            ]
            w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    d = json.loads(saved.read_text("utf-8"))
    made = tables(d, a.folder)
    for page in a.pages:
        page.write_text(fill(page.read_text("utf-8"), made), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
