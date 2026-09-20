# Merchant freeze economics

```
python3 run.py      # stdlib only, no install, ~45 seconds
```

60,000 merchants, $3.9B annualised GPV, 697 bad actors, one year. Generated feed,
deterministic seed, no real company's data.

---

## The decision

An acquirer that suspects a merchant can freeze the account. Almost every write-up
of that decision treats it as a classification problem: score the merchant, pick a
threshold, measure recall.

It is not a classification problem. It is a decision with two costs that move in
opposite directions, and a queue sitting between them.

| | |
|---|---|
| freeze a bad actor | you avoid the losses they would have shipped |
| freeze a good one | they stop processing, and some share of them never come back |

The second cost is not paid at the moment of the decision. It is paid **per day the
account sits frozen waiting for a human**, which makes review latency part of the
risk policy whether anyone models it that way or not.

## Four findings

### 1. Catching almost all of it is the worst policy on the board

| threshold | bad caught | good frozen | good per bad | net vs freezing nobody |
|---|---|---|---|---|
| 0.50 | 98% | 29,527 | 43.4 | **-$9,056,284** |
| 0.60 | 94% | 20,382 | 31.1 | $3,676,242 |
| 0.70 | 84% | 12,085 | 20.6 | $8,527,729 |
| **0.80** | **66%** | **5,151** | **11.2** | **$11,858,330** |
| 0.90 | 33% | 896 | 3.9 | $9,474,528 |

Freezing everything above 0.50 stops 98% of the bad actors and destroys $9.1M more
than it saves. The fraud is real. The policy is not. A recall number with no price
attached cannot tell you this, which is why recall is the wrong headline metric for
a decision that takes a business offline.

### 2. The profit-maximising policy still freezes mostly innocent merchants

At the optimum: **461 bad actors stopped, 5,151 good merchants frozen.** Eleven
legitimate businesses interrupted for every bad one caught. 1,050 of them left for
another processor permanently; 134 were terminated outright by a reviewer who got it
wrong. $6.9M of margin destroyed to avoid $18.8M of fraud.

That is the *best available* policy under this model, not a failure of it. Anyone
running a freeze policy at scale is doing a version of this arithmetic, whether or
not they have written it down. Writing it down is the difference between choosing
the ratio and inheriting it.

Bad-actor recall at the optimum is 66%. The other 34% is cheaper to eat than to stop.

### 3. Time to resolution beats model accuracy, and it is not close

| change | net | gain | recall |
|---|---|---|---|
| resolution 3.0 days (base) | $11,858,330 | | 66% |
| resolution 2.0 days | $13,652,934 | +$1,794,603 | 70% |
| **resolution 1.0 days** | **$16,404,947** | **+$4,546,617** | 70% |
| resolution 0.5 days | $18,077,662 | +$6,219,332 | 86% |
| model AUC 0.903 → 0.922 | $15,115,209 | +$3,256,879 | 77% |
| model AUC 0.903 → 0.949 | $18,101,074 | +$6,242,744 | 73% |

Cutting the time a frozen merchant waits from three days to one is worth more than a
two-point AUC gain. One of those is a quarter of platform work: async document
collection, a status page, a clock that starts when the merchant uploads rather than
when a reviewer opens the case. The other is a research programme with an uncertain
landing date.

Faster resolution also *buys back recall*. At half-day resolution the optimal
threshold drops to 0.69 and recall rises to 86%, because freezing costs less when it
lasts hours. Speed is not a customer-experience nicety bolted onto the risk stack.
It is the thing that decides how much fraud you can afford to stop.

### 4. Headcount is invisible until it is catastrophic

| reviewers | net at optimum | median freeze at threshold 0.50 |
|---|---|---|
| 3 | $11,858,330 | **116 days** |
| 5 | $11,858,330 | 4 days |
| 12 | $11,858,330 | 3 days |
| 20 | $11,858,330 | 3 days |

At the optimum, reviewer count does not move the answer at all, because elapsed time
is the merchant round trip and not the reviewer's minutes. Headcount cannot compress
a wait that is mostly the merchant waiting to be asked.

Loosen the threshold on a thin team and the same invisible constraint becomes a
116-day median freeze. Nobody decides that. It is what a queue does when arrivals
outrun service, and it is the mechanism behind every "my account has been under
review for four months" complaint that has ever been posted.

## Two more things that fall out

**How fast your merchants can leave decides how much fraud you should eat.**

| churn hazard | optimal threshold | bad recall | net |
|---|---|---|---|
| 3%/day, sticky | 0.78 | 70% | $15,702,356 |
| 7.5%/day, base | 0.80 | 66% | $11,858,330 |
| 15%/day, one click away | 0.87 | 44% | $9,630,757 |

Same fraud, same model, same reviewers. The correct amount of fraud to tolerate
moves by 26 points of recall, driven entirely by a number most risk teams do not
own and often cannot measure: how quickly a frozen merchant can be live somewhere
else. In a market where switching takes an afternoon, the risk team's threshold is
set by the competition's onboarding speed.

**Tiering by size is worth less than it looks: +$460,381, or +3.9%.** The per-decile
optimal thresholds are noisy and not cleanly monotone. The signal that survives is
the top decile, which wants the highest bar of all (0.87 against a global 0.80),
because that is where a wrongful freeze costs the most. A single threshold applied
from the corner shop to the platform is a choice, not a default, but it is a smaller
mistake than either of the two above.

## What is modelled, and what is not

Modelled: heavy-tailed merchant sizes (lognormal, median $18K/month, long right
tail); bad actors who run hotter than their stated size; a risk score that is a
distorted view of the truth with size leaking into it, the way it does in production;
a FIFO review queue bounded by reviewer minutes; a fixed document round trip; a daily
churn hazard on frozen good merchants; reviewer error in both directions at 3%.

Not modelled: reputational contagion when a freeze becomes a public complaint;
recovery of some frozen volume after reinstatement; merchants who return later;
regulatory obligations that make some freezes non-negotiable regardless of price;
the second-order effect of a freeze policy on who chooses to onboard in the first
place. Every one of those makes wrongful freezes *more* expensive, not less, so the
thresholds here are if anything too aggressive.

The parameters worth arguing with are `CHURN_HAZARD_DAY`, `LOSS_RATE_BAD` and
`PIPELINE_DAYS` in `freeze.py`. They are the assumptions, they are all in one place,
and every number above moves when you change them.

## Files

```
generate.py   merchant portfolio, bad actors, risk score, review cost
freeze.py     the policy simulation: queue, latency, churn, P&L
run.py        the report
results.json  written by run.py
```
