"""S00: exploratory check of the coherence-audit, label-noise and coverage maths.

Simulation only, no battery data. Interpretation: docs/maths-audit.md
Run all parts in parallel:  uv run python experiments/S00_math_audit/audit.py --out artifacts/S00
"""

import argparse
import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy import stats

from healthhalo.manifest import write_manifest

SEED = 20261225
STEPS = 30


def gaussian_forecaster(rng, n):
    """Ideal Bayesian forecaster of a fixed target from noisy sequential evidence."""
    prior, noise = 100.0, 4.0
    target = rng.normal(0, math.sqrt(prior), n)
    y = target[:, None] + rng.normal(0, math.sqrt(noise), (n, STEPS))
    var = 1 / (1 / prior + np.arange(STEPS + 1) / noise)
    mean = np.c_[np.zeros(n), np.cumsum(y, 1) / noise] * var
    return target, mean, var


def pooled_b(mean, var):
    """Total squared revision over total claimed variance reduction."""
    return float((np.diff(mean, axis=1) ** 2).sum() / (len(mean) * (var[0] - var[-1])))


def coherence(rng):
    target, m, v = gaussian_forecaster(rng, 100_000)

    def coverage90(mean, var, step):
        return float((np.abs(target - mean[:, step]) < 1.645 * np.sqrt(var[step])).mean())

    lag = m.copy()
    for t in range(1, STEPS + 1):
        lag[:, t] = 0.7 * lag[:, t - 1] + 0.3 * m[:, t]
    shifted = m.copy()
    shifted[:, 15:] += 8
    offset = v - 0.9 * v[-1]
    step = np.diff(lag, axis=1)
    return {
        "ideal": {"B": pooled_b(m, v), "coverage90": coverage90(m, v, 10)},
        "constant_bias_10": {"B": pooled_b(m + 10, v), "coverage90": coverage90(m + 10, v, 10)},
        "variance_times_0.25": {
            "B": pooled_b(m, v / 4),
            "coverage90": coverage90(m, v / 4, 10),
        },
        "variance_minus_constant": {
            "B": pooled_b(m, offset),
            "coverage90": coverage90(m, offset, 25),
        },
        "lagging": {
            "B": pooled_b(lag, v),
            "revision_corr": float(np.corrcoef(step[:, 5], step[:, 6])[0, 1]),
        },
        "eol_redefined": {"B": pooled_b(shifted, v)},
        "alternate_steps_missing": {"B": pooled_b(m[:, ::2], v[::2])},
    }


def few_paths(rng):
    out = {}
    for cells in (1, 10, 40, 100):
        _, m, v = gaussian_forecaster(rng, cells * 2000)
        b = [pooled_b(x, v) for x in m.reshape(2000, cells, -1)]
        out[f"cells_{cells}"] = np.percentile(b, [2.5, 97.5]).tolist()
    return out


def random_variance(rng):
    """Exact Bayes with unknown spread: claimed variance can rise, so ratios misbehave."""
    n, steps, noise = 50_000, 12, 20.0
    s2 = np.array([1.0, 100.0])
    target = rng.normal(0, np.sqrt(s2[rng.integers(0, 2, n)]))
    y = target[:, None] + rng.normal(0, math.sqrt(noise), (n, steps))
    means, variances = [np.zeros(n)], [np.full(n, s2.mean())]
    for t in range(1, steps + 1):
        ybar = y[:, :t].mean(1)
        like = stats.norm.pdf(ybar[:, None], 0, np.sqrt(s2 + noise / t))
        w = like / like.sum(1, keepdims=True)
        pv = 1 / (1 / s2 + t / noise)
        pm = ybar[:, None] * t / noise * pv
        mu = (w * pm).sum(1)
        means.append(mu)
        variances.append((w * (pv + pm**2)).sum(1) - mu**2)
    num = np.diff(np.array(means), axis=0) ** 2
    den = -np.diff(np.array(variances), axis=0)
    return {
        "ratio_of_means": float(num.mean() / den.mean()),
        "mean_of_ratios": float((num / den).mean()),
        "negative_denominator_fraction": float((den < 0).mean()),
    }


def survivors(rng):
    """Constant-hazard life: the ideal forecast EOL is t + 1/p while the cell is alive."""
    p = 0.02
    life = rng.geometric(p, 100_000)
    every, alive_only = [], []
    for t in range(60):
        nxt = np.where(life > t + 1, t + 1 + 1 / p, t + 1)
        inc = nxt - (t + 1 / p)
        every.append(inc[life > t])
        alive_only.append(inc[life > t + 1])
    return {
        "mean_revision_all": float(np.concatenate(every).mean()),
        "mean_revision_survivors_only": float(np.concatenate(alive_only).mean()),
    }


def correlated_cells(rng):
    reps, cells, rho = 4000, 40, 0.3
    z = math.sqrt(rho) * rng.normal(size=(reps, 1))
    z = z + math.sqrt(1 - rho) * rng.normal(size=(reps, cells))
    t = z.mean(1) / (z.std(1, ddof=1) / math.sqrt(cells))
    return {"nominal_5pct_test_size": float((abs(t) > stats.t.ppf(0.975, cells - 1)).mean())}


def exact_results(_rng):
    """Closed forms; no simulation."""
    coverage = {}
    for n in (9, 16, 20, 40, 100):
        k = math.floor((n + 1) * 0.1)
        coverage[f"units_{n}"] = stats.beta(n + 1 - k, k).ppf([0.05, 0.95]).tolist()
    return {
        "conformal90_realised_coverage_5_95": coverage,
        "zero_failure_units_for_risk": {
            r: math.ceil(math.log(0.05) / math.log(1 - r)) for r in (0.05, 0.10, 0.20)
        },
        "risk_bound95_if_zero_failures": {n: 1 - 0.05 ** (1 / n) for n in (11, 16, 63)},
        "mean_abs_over_sigma": {
            "gaussian": math.sqrt(2 / math.pi),
            "laplace": 1 / math.sqrt(2),
            "student_t3": 2 / math.pi,
            "uniform": math.sqrt(3) / 2,
        },
    }


PARTS = [coherence, few_paths, random_variance, survivors, correlated_cells, exact_results]


def run(index):
    return PARTS[index].__name__, PARTS[index](np.random.default_rng([SEED, index]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(max_workers=3) as pool:
        results = dict(pool.map(run, range(len(PARTS))))
    text = json.dumps(results, indent=2)
    (out / "results.json").write_text(text, encoding="utf-8", newline="\n")
    path = write_manifest(
        out,
        experiment_id="S00",
        seed=SEED,
        config={"steps": STEPS},
        is_synthetic=True,
        limitations=["Idealised simulations; no battery data; not a power study."],
    )
    print(text)
    print(json.loads(path.read_text(encoding="utf-8"))["run_id"])


if __name__ == "__main__":
    main()
