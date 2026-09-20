"""Synthetic merchant portfolio for an acquirer that can freeze accounts.

Construction, in the order that makes the later sections meaningful:
  1. every merchant gets a size (monthly GPV) from a heavy-tailed lognormal
  2. a small share are bad actors: bust-out or laundering, both of which ramp
     volume before the losses land
  3. the risk score is a distorted view of the truth, not the truth: bad actors
     score higher on average, but the overlap is large and size leaks into the
     score the way it does in production, because big new merchants look risky

No customer data, no scraped data, deterministic seed. The point is the method.
"""
import math, random

SEED = 20260920

HORIZON_DAYS   = 365
N_MERCHANTS    = 60000

# Economics. Net margin an acquirer keeps after interchange and scheme fees,
# i.e. the spread, not the headline rate.
NET_MARGIN     = 0.0085

# Share of processed volume that becomes unrecoverable loss when a bad actor
# is paid out: chargebacks arriving after the money has left.
LOSS_RATE_BAD  = 0.35

# A bad actor left alone is caught by chargeback flow-back in about a month.
NATURAL_DETECT_DAYS = 30

BAD_RATE       = 0.012

def _lognormal(rng, median, sigma):
    return median * math.exp(rng.gauss(0.0, sigma))

def build(n=N_MERCHANTS, seed=SEED):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        monthly_gpv = _lognormal(rng, 18_000.0, 1.45)
        monthly_gpv = min(monthly_gpv, 12_000_000.0)
        daily_gpv   = monthly_gpv / 30.0
        is_bad      = rng.random() < BAD_RATE
        kind        = None
        if is_bad:
            kind = "bust_out" if rng.random() < 0.65 else "laundering"
            # bad actors run hotter than their stated size
            daily_gpv *= 2.3 if kind == "bust_out" else 1.4

        # Risk score. Truth shifts it; size leaks into it; noise dominates the middle.
        signal = 1.75 if is_bad else 0.0
        size_leak = 0.30 * math.log10(max(monthly_gpv, 1.0) / 18_000.0)
        raw = signal + size_leak + rng.gauss(0.0, 1.0)
        score = 1.0 / (1.0 + math.exp(-raw))

        # How long a human review takes, in minutes. Bigger merchants have more
        # to read: more history, more counterparties, more documents.
        review_min = 18.0 + 9.0 * max(0.0, math.log10(max(monthly_gpv, 1.0) / 18_000.0)) + rng.expovariate(1 / 6.0)

        out.append({
            "id": f"acct_{i:05d}",
            "monthly_gpv": monthly_gpv,
            "daily_gpv": daily_gpv,
            "is_bad": is_bad,
            "kind": kind,
            "score": score,
            "review_minutes": review_min,
            # day the account is flagged for decision, uniform over the horizon
            "flag_day": rng.randrange(0, HORIZON_DAYS - NATURAL_DETECT_DAYS),
        })
    return out

def auc(ms):
    pos = sorted(m["score"] for m in ms if m["is_bad"])
    neg = sorted(m["score"] for m in ms if not m["is_bad"])
    if not pos or not neg:
        return float("nan")
    # rank-based, ties counted as half
    allv = sorted([(s, 1) for s in pos] + [(s, 0) for s in neg])
    rank_sum, i = 0.0, 0
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and allv[j + 1][0] == allv[i][0]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            if allv[k][1] == 1:
                rank_sum += avg_rank
        i = j + 1
    n1, n0 = len(pos), len(neg)
    return (rank_sum - n1 * (n1 + 1) / 2.0) / (n1 * n0)

def sharpen(ms, target_auc, seed=SEED + 1):
    """Return a copy with a *better* score, to price model accuracy against latency.

    Re-draws the score with less noise until the realised AUC clears the target.
    Same truth, same sizes: only the score changes.
    """
    rng = random.Random(seed)
    lo, hi = 0.05, 1.0
    for _ in range(40):
        sigma = (lo + hi) / 2.0
        trial = []
        r2 = random.Random(seed)
        for m in ms:
            signal = 1.75 if m["is_bad"] else 0.0
            size_leak = 0.30 * math.log10(max(m["monthly_gpv"], 1.0) / 18_000.0)
            raw = signal + size_leak + r2.gauss(0.0, sigma)
            n = dict(m); n["score"] = 1.0 / (1.0 + math.exp(-raw))
            trial.append(n)
        a = auc(trial)
        if a < target_auc:
            hi = sigma
        else:
            lo = sigma
        if abs(a - target_auc) < 0.002:
            return trial, a
    return trial, a
