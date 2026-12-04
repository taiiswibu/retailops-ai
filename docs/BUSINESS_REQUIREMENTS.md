# RetailOps AI — Business and Product Requirements (v1)
## Purpose and scope
Build decision support and operational automation for a hypothetical small/mid-sized online retailer, not a technology showcase. Personas, pain points and workflows below are hypotheses, not validated customer interviews or observed company outcomes. Keep the seven-day MVP and existing architecture; prioritize useful vertical slices rather than adding frameworks. No real company adoption, savings, ROI or revenue uplift may be claimed without evidence. Do not include personal interview feedback in public documentation.

## Decision-first development gate
Before implementing each feature, record a short decision card:
1. Who uses it, in what role and at what cadence?
2. What problem and current manual process does it address?
3. What decision/action changes, who owns it, and what happens next?
4. Which input fields, source, grain, time window, coverage and data quality are needed? What is missing?
5. What is the simplest viable approach (including non-AI baseline)? Why is AI/ML justified, if used?
6. What output, caveat, action and fallback must the user see?
7. How do we test business usefulness and technical correctness? Define baseline, metric, guardrail, measurement method and evidence status.
Reject or narrow features that cannot answer these questions. Preserve current source limits. Never treat a KPI, a forecast, or a plausible recommendation as evidence of causal business benefit.

## Decision map (proposed, validate with actual users later)
| Persona / cadence | Decision and action | Evidence and output | Limits / guardrail |
|---|---|---|---|
| Director / weekly | Investigate unusual net transaction value movement; assign owner | Period comparison, gross, cancellations, order count, AOV, ranked contributions, drilldown | UCI historical/replay only; no causal attribution, profit or current revenue |
| Sales manager / daily or weekly | Prioritize investigation of products with rising cancellation values or declining sales | Invoice lines, stock codes, time, cancellation signs; rank by value and compare like periods | No reliable cancellation-to-original order link; no return reason; ratio is not probability |
| Marketing / weekly | Choose known customer cohorts for a proposed reactivation campaign | RFM as of historical date, eligible known IDs, cohort size/value | Missing IDs excluded and coverage displayed; no consent/contact data; do not send real campaigns |
| Admin / daily | Resolve import errors and approve or correct reports | ETL job logs, rejected counts, freshness, source checksums, reconciliation, report versions | Separate UCI historical/replay from sandbox; approval bound to version; no duplicate delivery |
| Customer support / on demand | Answer policy/catalog queries or escalate, look up own sandbox order | Approved demo policy corpus, product catalog, authorized sandbox order API | No actual customer identity inferred from UCI; no unsupported policy promises |
| IT/QA / per release | Block release on critical regression; assign and retest incident | Playwright/pytest artifacts, failing step, severity, commit, reproduction, retest | Agent can propose, not autonomously deploy; distinguish observed failure from diagnosis hypothesis |
| AI team / daily | Investigate failing/slow agent runs or consider cheaper model | Actual execution logs, latency, error type, available token usage, evaluation results | Unknown usage stays unknown; cheaper model must preserve groundedness and approval controls |
| Planning manager / weekly | Use a 7-day historical demand/sales estimate as an input for planning | Chronological forecast, baseline, historical error, as-of date | No replenishment quantity, stockout or cash requirement without stock, lead time, costs, inbound orders, service level |

## Data sufficiency
Primary dataset UCI Online Retail II (2009–2011, CC BY 4.0, DOI 10.24432/C5CG6D): invoice, stock code, description, quantity, date, price GBP, customer ID, country. Existing manifest is user-reported, not independently audited here: 1,067,001 accepted rows, 242,637 missing customer IDs (~22.74% of accepted lines, not customers or revenue), 4,382 missing descriptions. Preserve source row identity and compare against actual current manifest. Inspect non-merchandise codes, outliers, date coverage, currency and cancellation rules before naming KPIs.
Missing: on-hand inventory, inbound stock, lead time, supplier prices/COGS, operating expenses, actual returns reasons, marketing exposure, delivery status, actual employee effort, actual current transactions. Do not infer profit, stockout rate, lost sales, exact purchase quantity, logistics SLA, causal campaign effects or real labor savings from UCI. A clearly labeled sandbox can exercise operational logic, not prove actual business benefit. For future customer integration, request only required data via CSV/API adapters. For replenishment, require available stock, on-order stock, demand estimate, lead time and safety-stock policy; for cash need, purchase cost and constraints. Do not implement an actual recommendation if those inputs are absent.

## KPI contract (select only decision-relevant metrics)
Each metric needs owner, definition, numerator/denominator, grain, time basis, source/snapshot, filters, missing-value behavior, comparison window, interpretation and action. Prefer 1–3 headline metrics per screen/report, diagnostics below. Show as-of date, data mode, currency, coverage and evidence link. Use SQL/Python Decimal for deterministic numbers.
- Gross sales: sum valid positive sale-line values; cancellation value: absolute sum of qualifying negative cancellation-line values; provisional net = gross minus cancellation value, not audited accounting revenue. Review adjustments separately. Orders = distinct valid sale invoice IDs within period/snapshot; AOV = gross/orders, undefined if zero. Compare equal-length/seasonally comparable periods and mark incomplete periods. Action: investigate volume, basket value and cancellation contributions.
- Customer coverage = accepted lines with known ID / accepted lines; report coverage separately for any customer-only analysis; do not extrapolate RFM to unidentified buyers.
- Cancellation invoice ratio = distinct cancellation invoices / distinct sale invoices; not an order cancellation probability. Use product-level cancellation value as investigation priority, not proof of product defect.
- Forecast MAE/RMSE/WAPE using time-ordered held-out windows and seasonal-naive baseline. Report uncertainty/limitations; if no operational cost or tolerance is known, do not assert acceptable accuracy.
- Report cycle time = from start of preparation to manager-ready/approved report (choose one consistent endpoint before timing); compare equivalent manual and automated tasks including human review. Track accuracy, corrections, failures, timeouts and cost so speed cannot hide quality loss.
- QA: detection of predeclared controlled regressions, false alerts, reproduction/retest time, critical tests passed. Test pass is not a guarantee of bug-free production.
- Agent operations: successful executions / eligible attempts, latency distribution, cost per valid report when usage/prices known. Separate retry attempts and task-level success. Do not invent token usage or costs.

## Business value evaluation (proposed protocol, not measured outcomes)
P0 run a repeatable paired manual-vs-assisted report task on the same historical snapshot and rubric, at least 3 comparable trials if time permits. Record task IDs, dates, input snapshot, participant/role, start/end, manual/assisted, active vs elapsed time, reviewer corrections, numerical errors, approval and delivery status. One developer doing both is a demonstration with practice/order bias, not representative customer research. Report sample size, median minutes, variation and limitations; if not run, state not measured. A report should include evidence, what changed, ranked contributors, recommended investigation/action, responsible role, urgency and data gaps. A recommendation must be actionable, bounded and evidence-linked, not invented causality.
Acceptance guardrails: all displayed critical numeric claims match reference SQL for tested inputs; no unsupported data claims on tested questions; unauthorized/stale/unapproved sends rejected; duplicate order/import events handled safely; release blocked on failed critical tests; restore verified in separate test DB. These are test targets, not achieved results.
Time saved per period = (manual minutes - assisted minutes including review) × comparable task frequency / 60; use measured times and explicit frequency assumptions. Monetary benefit = time saved × loaded hourly labor cost (only if supplied/assumed and labeled). Net benefit = monetary benefit - incremental operating/maintenance costs. ROI = net benefit / investment cost for an explicitly defined horizon and cost basis, undefined if denominator is zero. Do not equate freed time with cash savings or claim revenue uplift without an appropriate study. No real ROI until costs and observed use are available.

## MVP priorities and delivery
- Day 1: decision cards + data quality and DB reconciliation; verify KPI eligibility.
- Day 2: director/sales dashboard with period/source labels, drilldown and next actions; historical forecast with baseline.
- Day 3: Sales report -> manager correction/approval -> private Telegram -> audit; measure paired manual/assisted task. Admin/AI Ops follow.
- Day 4: sandbox order and customer support use cases; RFM for known IDs, no live campaign.
- Day 5: QA incident -> reproduction -> fix -> retest; controlled failure evidence.
- Day 6: operational reliability, backup restore, workflow error and costs.
- Day 7: README with user problem, decision/data mapping, screenshots, measured evidence and limitations, no fabricated outcomes. If time runs short, preserve core decision loop and defer breadth.

## Definition of Done and interview explanation
A feature is done when persona/problem/decision are explicit, data sufficiency checked, output explains what to do next, business metric/guardrail and verification evidence are documented, failures have a fallback, and technical tests pass. Distinguish planned, implemented, verified on fixtures, verified on full historical data, sandbox demo and real user validation. Include one interview-ready explanation in Vietnamese: problem -> user decision -> why these data -> why this solution -> how measured -> limitation -> next validation. Do not publish personal skills, secrets or interview details.
