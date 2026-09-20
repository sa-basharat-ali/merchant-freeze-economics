"""The freeze decision, priced.

A freeze is not a classification. It is a decision with two costs that move in
opposite directions and a queue sitting between them:

  freeze a bad actor  ->  you avoid the losses they would have shipped
  freeze a good one   ->  they stop processing, and some share of them leave

The second cost is not paid at the moment of the decision. It is paid per day
the account sits frozen waiting for a human, which makes review capacity part
of the risk policy whether anyone models it that way or not.
"""
import math
import generate as G

# Reviewer capacity, in minutes per day, across the whole review team.
REVIEW_MINUTES_DAY = 8 * 60 * 5       # 5 reviewers on the queue

# A case is not one uninterrupted sitting. The reviewer asks for documents, the
# merchant answers, someone looks again. Two touches with the merchant waiting in
# between is the optimistic version of what that costs in elapsed days.
PIPELINE_DAYS = 3.0

# Daily hazard of a frozen good merchant leaving for another processor.
# 0.075 -> ~20% gone by day 3, ~41% by day 7, ~65% by day 14.
CHURN_HAZARD_DAY = 0.075

# Humans are not oracles.
REVIEW_FALSE_CONFIRM = 0.03   # good merchant wrongly terminated
REVIEW_FALSE_CLEAR   = 0.03   # bad actor wrongly released

def simulate(merchants, threshold, review_minutes_day=REVIEW_MINUTES_DAY,
             churn_hazard=CHURN_HAZARD_DAY, horizon=G.HORIZON_DAYS,
             pipeline_days=PIPELINE_DAYS):
    """Run one policy: freeze every account scoring at or above `threshold`."""
    frozen = [m for m in merchants if m["score"] >= threshold]
    frozen.sort(key=lambda m: m["flag_day"])

    # ---- queue: FIFO by flag day, bounded by reviewer minutes per day -------
    latency = {}
    day, minutes_left, idx = 0, review_minutes_day, 0
    pending = []
    while idx < len(frozen) or pending:
        while idx < len(frozen) and frozen[idx]["flag_day"] <= day:
            pending.append(frozen[idx]); idx += 1
        if not pending:
            day = frozen[idx]["flag_day"] if idx < len(frozen) else day + 1
            minutes_left = review_minutes_day
            continue
        m = pending[0]
        need = m.get("_remaining", m["review_minutes"])
        if need <= minutes_left:
            minutes_left -= need
            m.pop("_remaining", None)
            latency[m["id"]] = max(0, day - m["flag_day"]) + pipeline_days
            pending.pop(0)
        else:
            m["_remaining"] = need - minutes_left
            day += 1
            minutes_left = review_minutes_day
        if minutes_left <= 0:
            day += 1
            minutes_left = review_minutes_day

    # ---- price every merchant ----------------------------------------------
    loss_avoided = 0.0      # fraud we stopped
    loss_taken   = 0.0      # fraud we ate
    margin_lost  = 0.0      # good merchants: freeze days + churn + wrongful termination
    churned      = 0
    wrongly_terminated = 0
    frozen_good  = 0
    freeze_days_good = 0.0

    frozen_ids = {m["id"] for m in frozen}
    for m in merchants:
        bad = m["is_bad"]
        if m["id"] in frozen_ids:
            L = latency[m["id"]]
            if bad:
                # held before they could ship the losses; a share slip through review
                if _hash01(m["id"]) < REVIEW_FALSE_CLEAR:
                    loss_taken += G.LOSS_RATE_BAD * m["daily_gpv"] * G.NATURAL_DETECT_DAYS
                else:
                    loss_avoided += G.LOSS_RATE_BAD * m["daily_gpv"] * G.NATURAL_DETECT_DAYS
            else:
                frozen_good += 1
                freeze_days_good += L
                daily_margin = m["daily_gpv"] * G.NET_MARGIN
                margin_lost += daily_margin * L          # nothing processes while frozen
                days_left = max(0.0, horizon - (m["flag_day"] + L))
                if _hash01(m["id"] + "term") < REVIEW_FALSE_CONFIRM:
                    wrongly_terminated += 1
                    margin_lost += daily_margin * days_left
                else:
                    p_churn = 1.0 - math.exp(-churn_hazard * L)
                    if _hash01(m["id"] + "churn") < p_churn:
                        churned += 1
                        margin_lost += daily_margin * days_left
        else:
            if bad:
                loss_taken += G.LOSS_RATE_BAD * m["daily_gpv"] * G.NATURAL_DETECT_DAYS

    lat_vals = sorted(latency.values()) or [0.0]
    return {
        "threshold": threshold,
        "frozen": len(frozen),
        "frozen_good": frozen_good,
        "frozen_bad": len(frozen) - frozen_good,
        "freeze_rate": len(frozen) / len(merchants),
        "median_latency_days": lat_vals[len(lat_vals) // 2],
        "p90_latency_days": lat_vals[min(len(lat_vals) - 1, int(len(lat_vals) * 0.9))],
        "mean_latency_days": sum(lat_vals) / len(lat_vals),
        "loss_avoided": loss_avoided,
        "loss_taken": loss_taken,
        "margin_lost": margin_lost,
        "churned": churned,
        "wrongly_terminated": wrongly_terminated,
        "net": loss_avoided - margin_lost,
        "bad_recall": (len(frozen) - frozen_good) / max(1, sum(m["is_bad"] for m in merchants)),
    }

def _hash01(s):
    """Deterministic uniform in [0,1) from a string, so review error and churn
    outcomes stay fixed for a merchant across every policy we compare."""
    h = 2166136261
    for ch in s:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h / 0x100000000

def do_nothing(merchants):
    """The baseline every policy has to beat: freeze no one."""
    return sum(G.LOSS_RATE_BAD * m["daily_gpv"] * G.NATURAL_DETECT_DAYS
               for m in merchants if m["is_bad"])

def sweep(merchants, thresholds, **kw):
    return [simulate(merchants, t, **kw) for t in thresholds]
