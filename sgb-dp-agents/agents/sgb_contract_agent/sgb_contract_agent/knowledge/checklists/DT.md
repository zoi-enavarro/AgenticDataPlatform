# Contract checklist -- BU Distribution (Division Distribution)

**Output language:** English (source is EN-only; German contracts receive English output until a German version exists).

## Master item index

This checklist has exactly 22 items. `section_a` must contain exactly one row per Nr. below, no more, no fewer, and no invented Nr. values:

**1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.8, 1.9, 1.10, 1.11, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 2.10, 2.11, 2.13**

*(Items 1.7 and 2.12 are intentionally absent, faithfully preserving the numbering gaps in the source document.)*

Before finalizing section_a, count your rows against this list. If the count doesn't match 22, or any Nr. above is missing, go back and evaluate the missing item(s) from its Section table below — do not proceed with a partial list.

## RED Condition Reference (use this to decide RED vs GREEN for each item)

**Division VP escalation rule:** Where approval is required by Division VP, this requires sign-off from one of: VP Div Distribution, VP Division Europe, or VP Division America/Asia.

**Rule for graded/parametric items:** The first/lowest tier defined in the source is the GREEN threshold; any escalation beyond that threshold is RED at the matching named approver tier. A parameter value with no named approver (e.g. liability cap ≤100%, EBIT margin >15%, validity ≤30 days) is GREEN with no Freigabe.

**Rule for binary/compliance items:** If the contract clause is fully compliant (e.g. consequential damages excluded without exception = Yes, no unilateral termination without cause = No) → GREEN; any non-compliant exception or deviation → RED at the tier matching the clause.

**Multi-question items:** When a row's Frage contains multiple distinct sub-questions (e.g. 1.3, 1.6, 2.1, 2.2, 2.4, 2.5), evaluate each sub-question independently. A GREEN answer on one sub-question never implies GREEN on another in the same item. If ANY sub-condition triggers RED, the item is RED.

**Handling Silent / Unstated Contract Terms:**
- **Implicit Compliance vs Exposure**: If a contract does not mention an optional risk clause (e.g. consortium constellation, offshore application, AI restrictions, serial defect clause, or complex installation), evaluate as **GREEN (compliant / not applicable)** unless the contract text actually introduces that risk.
- **Missing Required Limits/Terms**: If a contract is completely silent on a required limit where absence creates unlimited liability or open exposure (e.g. missing total liability cap, missing validity limit, missing payment terms, missing LD cap), evaluate as **RED** because the absence of a cap represents an uncontained exposure.

## Per-item escalation rules (22 items)

| Item | GREEN (first tier / compliant) | RED starts at |
|---|---|---|
| 1.1 Consequential damages | Mark GREEN if consequential damages are excluded without exception ("Yes"). | Mark RED if not excluded without exception ("No"): ≤500% of contract price per unit: Division VP and General Manager. >500% of contract price per unit: CEO or CFO, SGB-SMIT Group |
| 1.2 Limitation of liability | Mark GREEN if overall liability cap is ≤100% of contract price per unit (no approver required). | Mark RED if overall liability cap exceeds 100%: <200%: Team leader. >200%: Entity Head of sales. >300%: Division VP and General Manager. >500% and ≥500T€ total order volume: CEO or CFO SGB-SMIT Group |
| 1.3 Liquidated damages (LD's) or Penalties | Mark GREEN if ALL sub-conditions pass: (a) Rate/Cap: No LD for delayed transformer unit price, OR ≤5% of delayed unit price (Sales responsible is first tier → GREEN). (b) Multi-unit basis: LDs are linked to affected unit(s) only. (c) Sole remedy: Other damage claims related to late delivery are excluded ("No" / LD is sole remedy). (d) Indemnity cap: Indemnity duties are NOT excluded from the liability cap ("No"). | Mark RED if ANY sub-condition triggers escalation: (a) Rate/Cap for delay: ≤10% of delayed: Head of Sales or Team leader; >10%: General Manager; >15%: Division VP. (b) Multi-unit basis: calculated on total contract price (not per unit): Head of Sales; >total contract price: Division VP and General Manager. (c) Other damage claims possible ("Yes" / LD not sole remedy): Division VP and General Manager. (d) Indemnity excluded from liability cap ("Yes" / unlimited indemnity): ≤500% of contract price per unit: Division VP and General Manager; >500%: CEO or CFO, SGB-SMIT Group |
| 1.4 Indemnity | Mark GREEN if technical risk analysis indicates no serial defect risk ("No"). | Mark RED if technical risk analysis indicates risk for serial defect ("Yes"): Head of Group Technology |
| 1.5 Serial Defects | Mark GREEN if contract contains no serial defect threshold clause ("No"). | Mark RED if contract contains a serial defect threshold clause ("Yes"): >20% of total order volume of affected transformers: Division VP. ≤20% of total order volume of affected transformers: CEO or CFO SGB-SMIT Group (e.g. if failures in <20 out of 100 units constitute serial defect). Burden of proof is placed on SGB side: CEO or CFO SGB-SMIT Group |
| 1.6 Warranty | Mark GREEN if ALL sub-conditions pass: (a) Duration: <24 months (Sales responsible is first tier → GREEN). (b) Start/End date: Explicit start and end date defined ("Yes"). (c) In/Out cost: No complex/uninsurable installation/removal situation ("No"). | Mark RED if ANY sub-condition triggers escalation: (a) Duration: <60 months: Head of Sales + GM; <72 months: General Manager + Division VP; >72 months: General Manager + Division VP; >84 months: CEO or CFO SGB-SMIT Group. (b) No explicit start and end date ("No"): General Manager. (c) Complex/uninsurable in/out costs ("Yes", e.g. offshore, ships, helicopter): Division VP and General Manager |
| 1.8 Termination of contract without cause | Mark GREEN if unilateral termination without cause and without financial compensation is excluded ("No"). | Mark RED if unilateral termination on one side without cause and without financial compensation is permitted ("Yes"): General Manager |
| 1.9 Transfer of Risk | Mark GREEN if an Incoterm other than DDP is agreed in the offer ("No"). | Mark RED if Incoterm is DDP OR if Incoterm is not specified in the quotation: Head of Sales |
| 1.10 Consortium Constellations | Mark GREEN if the contract is not a consortium ("No"). | Mark RED if it is a consortium ("Yes"): CEO or CFO SGB-SMIT Group. Supplementary guidance (not part of the operative approval rule): check the consortium contract, liability scheme, and caps. |
| 1.11 Use of AI | Mark GREEN if T&Cs do not restrict the usage of closed AI-Agents ("No" — inferred by analogy with every other binary item in this workbook; the source cell for this item states only the "Yes" trigger). | Mark RED if T&Cs restrict the usage of closed AI-Agents ("Yes"): Group Head of Sales. Supplementary guidance (not part of the operative approval rule): insert a disclaimer in the T&Cs. |
| 2.1 Technical Penalties | Mark GREEN if ALL sub-conditions pass: (a) Po: No deviation in no-load losses ("No"). (b) Pk: No deviation in load losses ("No"). (c) Noise: No deviation in noise levels ("No"). (d) Rejection: No immediate right to reject unit ("No"). (e) Eco-Design: Losses comply with Eco Guideline Tier II ("Yes"), or deliveries are outside EU ("No, deliveries outside EU"). | Mark RED if ANY sub-condition triggers escalation: (a) Deviation in no-load losses Po: Head of Engineering. (b) Deviation in load losses Pk: Head of Engineering. (c) Deviation in noise levels: Head of Engineering. (d) Immediate right to reject unit for not meeting specification: General Manager. (e) Losses non-compliant with Eco Guideline Tier II for deliveries within EU: Head of Engineering |
| 2.2 Technical Complexity | Mark GREEN if ALL sub-conditions pass: (a) Complexity: Standard designs, no high technical complexity ("No"). (b) Short circuit: No dynamic short circuit test required ("No"). (c) Seismic/Stress: No seismic or extreme mechanical stress requirements ("No"). | Mark RED if ANY sub-condition triggers escalation: (a) Products with high technical complexity and new designs: Division VP and General Manager. (b) Dynamic short circuit test required: 1 unit per rating: General Manager; >1 unit per rating: Division VP & Head of Group Technology. (c) Seismic requirements or extreme mechanical stresses: General Manager and R&D/Engineering |
| 2.3 Offshore Project | Mark GREEN if not an offshore application ("No"). (Note: any offshore application is at minimum Division VP / General Manager level — no first-tier GREEN exists for offshore projects.) | Mark RED if it is an offshore application ("Yes"): ≤3 Mio.€ total order volume: Division VP and General Manager. >3 Mio.€ total order volume: CEO or CFO SGB-SMIT Group |
| 2.4 Payment Terms | Mark GREEN if ALL sub-conditions pass: (a) Progress terms: ≤30 days (Team leader is first tier → GREEN). (b) Warranty withholding: No withheld amount, OR ≤5% of contract value and <500k€ (General Manager and Head of Sales are first tier → GREEN). (c) Latest payment date: Defined for every milestone ("Yes"). | Mark RED if ANY sub-condition triggers escalation: (a) Progress payment terms: >30 days & ≤60 days: GM & Commercial Manager; >60 days & ≤90 days: Head of Sales Division Distribution & Director Fin. Sub.Div.; >90 days: Sub Div. Manager & Director Fin. Sub.Div. (b) Withheld amount during warranty period: >5% of contract value OR ≥500k€: BU Manager and General Manager. (c) Latest payment date NOT defined for every milestone ("No"): Head of Sales Division Distribution |
| 2.5 Pricing | Mark GREEN if ALL sub-conditions pass: (a) Price escalation considered OR offer validity purposefully limited ("Yes"). (b) No deviation in FX calculation rates ("No"). | Mark RED if ANY sub-condition triggers escalation: (a) Price escalation NOT considered and offer validity NOT purposefully limited ("No"): General Manager. (b) Deviation in FX calculation rates from Group Treasury rates ("Yes"): General Manager |
| 🟧 2.6 Quotation/Order Volume | Mark GREEN if quotation/order volume is ≤100.000€ (no approval required). | Mark RED if volume exceeds 100.000€: >100.000€ & ≤500.000€: Team leader. >500.000€ & ≤1.000.000€: Head of Sales + information to Head of sales Div Distribution. >1.000.000€: General Manager + Head of sales Div Distribution + information to Division VP. >10.000.000€: Division VP's. >50.000.000€: CEO or CFO SGB-SMIT Group |
| 2.7 Margin in the offered transformer price | Mark GREEN if minimum EBIT margin is >15% (no approval required). | Mark RED if minimum EBIT margin is ≤15%: 10%–15%: Head of Sales. 5%–10%: General Manager. 0%–5%: Head of sales Division Distribution + information to Division VP. ≤0%: Division VP |
| 2.8 Validity Quotation | Mark GREEN if customer acceptance period is ≤30 days (no approval required). | Mark RED if customer acceptance period exceeds 30 days: >30 days & ≤60 days: Team leader. >60 days & ≤90 days: Head of Sales. >90 days: General Manager |
| 2.9 Postponement, Suspension and Storage | Mark GREEN if no postponement, suspension, and storage is allowed. (Note: total cost of maximum storage period must be calculated in offer price). | Mark RED if customer is allowed to postpone orders and SGB-SMIT entity is obliged to store transformer: max.1 month: Team leader. max.3 months: Head of Sales. >3 months: General Manager |
| 2.10 Solvency unknown | Mark GREEN if customer is known ("Not needed") OR creditability check is positive ("Creditability check is positive"). | Mark RED if creditability check is negative: Head of Sales |
| 2.11 Securities | Mark GREEN if customer does not require security in the form of a bond ("No"). | Mark RED if bond/security is required ("Yes"): Parent company guarantee (SGB preferred solution): Team Lead & Legal check. Bank guarantee <100.000€: Head of Sales. Bank guarantee ≥100.000€: Sub Division Manager |
| 🟧 2.13 Frame agreements | Mark GREEN if legal check is positive ("Legal check is positive"). (Note: all frame contracts must be informed to Head of sales Div Distribution). | Mark RED if: Legal check is negative: Head of Sales. No termination/cancellation from SGB side is possible OR customer can prolong frame contract without SGB confirmation: Division VP |

*(🟧 = flagged item with an open question or documented source gap — see DT_DIST_Orange_Items_Explained.docx for why.)*

## Section 1: Legal Review

| Nr. | Frage |
|---|---|
| 1.1 | Consequential damages: Are consequential damages excluded without exception? |
| 1.2 | Limitation of liability: Overall liability cap at the contract price, per unit |
| 1.3 | Liquidated damages (LD's) or Penalties: (a) What is % amount for delay (transformer and additional delay such as documents, etc)? (b) In case multi-units order calculation: Are LD's only based upon contract value of late units? (c) Are other damage claims related to late delivery possible? (LD's are not the sole remedy) (d) Are indemnity duties excluded from the liability cap and therefore duty to indemnify from third party claims is unlimited? |
| 1.4 | Indemnity: Does technical risk analysis indicate risk for serial defect? |
| 1.5 | Serial Defects: Does contract contain a threshold for same or similar defects, above which all transformers which may contain this failure must be repaired or replaced? |
| 1.6 | Warranty: (a) What is duration of warranty? (b) Do the warranty rules provide an explicit start and end date of warranty period? (c) In/Out cost: Is there a complex installation and removal situation that could lead to high costs and possibly not be insurable? (offshore, ships, helicopter needed, etc.) |
| 1.8 | Termination of contract without cause: Termination of contract on one side without cause and without financial compensation |
| 1.9 | Transfer of Risk: Is the Incoterm DDP agreed on or is it not specified? |
| 1.10 | Consortium Constellations: Is it a consortium? |
| 1.11 | Use of AI: Do the T&Cs restrict the usage of closed AI-Agents? |

## Section 2: Sales Review

| Nr. | Frage |
|---|---|
| 2.1 | Technical Penalties: (a) by deviation in No load losses (Po) (b) by deviation in Load losses (Pk) (c) by deviation in Noise levels (d) Immediate right to reject the unit for not meeting specification (e) Losses according to Eco Guideline Tier II |
| 2.2 | Technical Complexity: (a) Products with high technical complexity and new designs (b) Dyn. short circuit test required (c) Seismic requirements or extreme mechanical stresses |
| 2.3 | Offshore Project: Is it an offshore application? |
| 2.4 | Payment Terms: (a) Payment Terms (Standard Progress) (b) Withheld amount during the warranty period (c) Is a latest payment date defined for every payment milestone? |
| 2.5 | Pricing: (a) Price escalation clause considered or validity of the offer purposefully limited (pass-through of altering material prices) (b) Deviation in FX calculation rates as provided by Group treasury |
| 2.6 | Quotation/Order Volume: Threshold values |
| 2.7 | Margin in the offered transformer price: Minimum EBIT Margin |
| 2.8 | Validity Quotation: Customer acceptance period |
| 2.9 | Postponement, Suspension and Storage: Is customer allowed to postpone orders and SGB SMIT entity is obliged to store transformer |
| 2.10 | Solvency unknown: Creditability check mandatory for new customers |
| 2.11 | Securities: Does the customer require security in the form of a bond? |
| 2.13 | Frame agreements: Legal review of framework agreements is mandatory |
