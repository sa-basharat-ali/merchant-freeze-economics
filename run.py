#!/usr/bin/env python3
"""Merchant freeze economics: what a wrongly frozen merchant costs, priced.

    python3 run.py        stdlib only, no install, ~40s

Everything below is generated. No customer data, no scraped data, deterministic
seed. The point is the method and the failure modes it exposes, not the numbers.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))
import generate as G, freeze as F

money = lambda x: f"${x:,.0f}"
line  = lambda c="=", n=86: print(c * n)
TH    = [0.50 + 0.01 * i for i in range(50)]

ms = G.build()
ms_by_size = sorted(ms, key=lambda m: m["monthly_gpv"])
bad = sum(m["is_bad"] for m in ms)
gpv_year = sum(m["daily_gpv"] for m in ms) * 365
nop = F.do_nothing(ms)

print()
line()
print("  MERCHANT FREEZE ECONOMICS: THE COST OF BEING WRONG, IN BOTH DIRECTIONS")
line()
print(f"  {len(ms):,} merchants   {money(gpv_year)} annualised GPV   "
      f"{bad} bad actors ({bad/len(ms):.2%})   score AUC {G.auc(ms):.3f}")
print(f"  freeze nobody and the year costs {money(nop)} in fraud")
print(f"  net margin on the good book: {money(sum(m['daily_gpv'] for m in ms if not m['is_bad'])*G.NET_MARGIN*365)}/yr")

sweep = [F.simulate(ms, t) for t in TH]
best  = max(sweep, key=lambda r: r["net"])

# ---- 1 ----------------------------------------------------------------------
print("\n\n1. CATCHING ALMOST ALL OF IT IS THE WORST POLICY ON THE BOARD\n")
print(f"   {'threshold':<11}{'bad caught':>12}{'good frozen':>14}{'good per bad':>14}{'net vs no policy':>20}")
print("   " + "-" * 71)
for t in (0.50, 0.60, 0.70, 0.80, 0.90, 0.95):
    r = [x for x in sweep if abs(x["threshold"] - t) < 1e-9][0]
    gpb = r["frozen_good"] / max(1, r["frozen_bad"])
    print(f"   {t:<11.2f}{r['bad_recall']:>11.0%}{r['frozen_good']:>14,}{gpb:>14.1f}{money(r['net']):>20}")
print(f"\n   Freezing everything above 0.50 stops {sweep[0]['bad_recall']:.0%} of the bad actors and still")
print(f"   destroys {money(-sweep[0]['net'])} more than it saves. The fraud is real. The policy is not.")

# ---- 2 ----------------------------------------------------------------------
print("\n\n2. THE PROFIT-MAXIMISING POLICY STILL FREEZES MOSTLY INNOCENT MERCHANTS\n")
print(f"   optimum at threshold {best['threshold']:.2f}")
print(f"   {best['frozen_bad']:,} bad actors stopped, {best['frozen_good']:,} good merchants frozen "
      f"-> {best['frozen_good']/best['frozen_bad']:.1f} good per bad")
print(f"   {best['churned']:,} of those good merchants left for another processor and did not come back")
print(f"   {best['wrongly_terminated']:,} were terminated outright by a reviewer who got it wrong")
print(f"   {money(best['margin_lost'])} of margin destroyed to avoid {money(best['loss_avoided'])} of fraud")
print(f"   bad-actor recall at the optimum: {best['bad_recall']:.0%}. The other {1-best['bad_recall']:.0%} is cheaper to eat.")

# ---- 3 ----------------------------------------------------------------------
print("\n\n3. TIME TO RESOLUTION BEATS MODEL ACCURACY, AND IT IS NOT CLOSE\n")
rows = []
for pd_ in (3.0, 2.0, 1.0, 0.5):
    b = max((F.simulate(ms, t, pipeline_days=pd_) for t in TH), key=lambda r: r["net"])
    rows.append((f"resolution {pd_:.1f} days", b["net"], b["threshold"], b["bad_recall"]))
acc = []
for target in (0.92, 0.95):
    sm, a = G.sharpen(ms, target)
    b = max((F.simulate(sm, t) for t in TH), key=lambda r: r["net"])
    acc.append((f"model AUC {a:.3f}", b["net"], b["threshold"], b["bad_recall"]))
base_net = rows[0][1]
print(f"   {'change':<24}{'net':>16}{'gain':>14}{'threshold':>12}{'recall':>10}")
print("   " + "-" * 76)
for label, net, th, rc in rows + acc:
    gain = "" if net == base_net else f"{money(net-base_net):>14}"
    print(f"   {label:<24}{money(net):>16}{gain:>14}{th:>12.2f}{rc:>10.0%}")
print(f"\n   Cutting resolution from 3 days to 1 is worth {money(rows[2][1]-base_net)}.")
print(f"   Lifting AUC from {G.auc(ms):.3f} to {acc[0][0].split()[-1]} is worth {money(acc[0][1]-base_net)}.")
print("   One of those is a quarter of platform work. The other is a research programme.")

# ---- 4 ----------------------------------------------------------------------
print("\n\n4. HEADCOUNT IS INVISIBLE UNTIL IT IS CATASTROPHIC\n")
print(f"   {'reviewers':<12}{'net at optimum':>18}{'median freeze, at 0.50':>26}")
print("   " + "-" * 56)
for rev in (3, 5, 12, 20):
    b = max((F.simulate(ms, t, review_minutes_day=8*60*rev) for t in TH), key=lambda r: r["net"])
    loose = F.simulate(ms, 0.50, review_minutes_day=8*60*rev)
    print(f"   {rev:<12}{money(b['net']):>18}{loose['median_latency_days']:>24.0f}d")
print("\n   At the optimum, reviewer count does not move the answer at all: elapsed time")
print("   is the merchant round trip, not the reviewer's minutes, and headcount cannot")
print("   compress a wait that is mostly the merchant waiting to be asked.")
print("   Loosen the threshold on a thin team and the same invisible constraint turns")
print("   into a 116-day median freeze. Nobody decided that. It is what a queue does")
print("   when arrivals outrun service, and every day of it is priced in section 5.")

# ---- 5 ----------------------------------------------------------------------
print("\n\n5. HOW FAST YOUR MERCHANTS CAN LEAVE DECIDES HOW MUCH FRAUD YOU SHOULD EAT\n")
print(f"   {'churn hazard':<26}{'threshold':>12}{'bad recall':>13}{'net':>16}")
print("   " + "-" * 67)
for h, label in ((0.03, "3%/day  (sticky)"), (0.075, "7.5%/day (base case)"), (0.15, "15%/day (one click away)")):
    b = max((F.simulate(ms, t, churn_hazard=h) for t in TH), key=lambda r: r["net"])
    print(f"   {label:<26}{b['threshold']:>12.2f}{b['bad_recall']:>13.0%}{money(b['net']):>16}")
print("\n   Same fraud, same model, same reviewers. The correct amount of fraud to")
print("   tolerate moves by 26 points of recall on a number most risk teams do not own.")

# ---- 6 ----------------------------------------------------------------------
print("\n\n6. ONE THRESHOLD FOR A CORNER SHOP AND A PLATFORM IS A CHOICE, NOT A DEFAULT\n")
k = len(ms_by_size) // 10
tier_total = glob_total = 0.0
print(f"   {'decile':<9}{'median GPV':>14}{'own threshold':>16}{'net, own':>14}{'net, global':>14}")
print("   " + "-" * 67)
for i in range(10):
    d = ms_by_size[i*k:(i+1)*k]
    rs = [F.simulate(d, t) for t in TH]
    b = max(rs, key=lambda r: r["net"])
    g = min(rs, key=lambda r: abs(r["threshold"] - best["threshold"]))
    tier_total += b["net"]; glob_total += g["net"]
    if i in (0, 4, 8, 9):
        print(f"   {i+1:<9}{d[len(d)//2]['monthly_gpv']:>14,.0f}{b['threshold']:>16.2f}"
              f"{money(b['net']):>14}{money(g['net']):>14}")
print(f"\n   Tiering by size is worth {money(tier_total-glob_total)}, {((tier_total-glob_total)/glob_total):+.1%}. Modest, and the per-decile")
print(f"   thresholds are noisy. The signal that survives: the largest decile wants the")
print(f"   highest bar of all, because that is where a wrongful freeze costs the most.")

json.dump({
    "portfolio": {"merchants": len(ms), "bad_actors": bad, "auc": G.auc(ms),
                  "gpv_annualised": gpv_year, "no_policy_fraud_loss": nop},
    "optimum": best,
    "sweep": sweep,
}, open("results.json", "w"), indent=2)
print("\n\n   results.json written\n")
line()
