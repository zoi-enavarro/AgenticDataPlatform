# Vertragscheckliste / Contract checklist -- BU PT

Output language: **Default English** — infer from the user's messages; use German only if the user writes in German or asks for it. Checklist has DE and EN sections below; use the section matching your output language.

**Master item index — this checklist has exactly 30 items. `section_a` must contain exactly one row per Nr. below, no more, no fewer, and no invented Nr. values:**

1.1.1, 1.1.2, 1.1.3, 1.1.4, 1.1.5, 1.1.6, 1.1.7, 1.1.8, 1.1.9, 1.1.10, 1.1.11, 1.1.12, 1.1.13, 1.1.14, 1.1.15, 1.1.16, 1.2.1, 1.2.2, 1.2.3, 1.2.4, 1.2.5, 1.2.6, 1.2.7, 1.2.8, 1.2.9, 1.2.10, 1.2.11, 1.2.12, 1.2.13, 1.2.14

Before finalizing `section_a`, count your rows against this list. If the count doesn't match 30, or any Nr. above is missing, go back and evaluate the missing item(s) from its `### Section …` table below (use the Deutsch or English table matching your output language) — do not proceed with a partial list.

---

## RED Condition Reference (use this to decide RED vs GREEN for each item)

**Approver ladder (2026 source, lowest -> highest):** Sales Person (🟢 GREEN,
no escalation) -> Sales Manager -> General Manager -> CEO Group. `Team Lead`,
`BU Manager`, `Legal Check`, and `Technische Leitung der Gruppe` (Head of
Group Technology) are named on individual rows but their rank relative to
each other cannot be consistently determined from the source — item 1.2.9
places `Team Lead` *below* `Sales Manager` (the mildest tier), which does not
fit a single strict ladder position for that role. This does not change any
item's classification below — the rule that actually decides RED vs GREEN
(next paragraph) does not depend on relative ladder rank.

**Rule:** 🟢 GREEN only when a branch names no approver at all, or names
**Sales Person** explicitly. Any other named role is 🔴 RED at that role's
tier.
**Multi-question items:** when a row bundles more than one distinct
sub-question, treat each as an independently-triggered condition — a GREEN
answer on one sub-question never implies GREEN on another in the same cell.
**Flagged gaps (source silent, not resolved here):** several items name an
approver on every branch with no GREEN branch at all (1.1.2, 1.2.5, 1.2.9,
1.2.12, 1.2.13, 1.2.14) — the 2026 source's own wording implies these controls
always require at least the lowest named tier's sign-off; treated here as
always 🔴 RED at that minimum tier, flagged per-row below for business-owner
confirmation this isn't a source oversight.

| Item (EN / DE) | 🟢 GREEN | 🔴 RED |
|---|---|---|
| 1.1.1 Consequential damages / Mittelbare Schäden, Folgeschäden | Consequential damages excluded without exception → **Sales Person** | Any exception: value ≤100% of contract price/unit → **Sales Manager**; >100–≤500% → **BU Manager**; >500% → **CEO Group** |
| 1.1.2 Limitation of liability / Haftungsbeschränkung | *(no GREEN branch in source — flagged gap, see above)* | Cap ≤100% of contract price/unit → **Sales Manager** (minimum tier, always RED per source); >100–≤500% → **BU Manager**; >500% AND total order value ≥500T€ → **CEO Group** |
| 1.1.3 Liquidated damages/Penalties for late delivery / Pauschalierter Schadenersatz | Delay-penalty rate ≤10% of delayed unit, no source approver named for the "no" branch | (a) Rate >10% → **BU Manager**. (b) Overall cap >20% of order value → **General Manager**; ≤20% → **Sales Manager** (no fully-GREEN branch for this sub-question). (c) ANY late-documentation penalty → **Team Lead** — independent of (a)/(b). (d) LD is NOT the sole remedy → **BU Manager** — independent of (a)/(b)/(c) |
| 1.1.4 Indemnity / Haftungsfreistellung | *(no explicit "not capped" branch in source — flagged gap)* | Indemnity capped, value ≤100% → **Sales Manager**; >100–≤500% → **BU Manager**; >500% → **CEO Group**. If indemnity is not capped by the liability clause at all, no source branch exists — treat conservatively as **CEO Group** pending business-owner confirmation |
| 1.1.5 Serial defects / Serienschaden | No serial-defect risk indicated by the technical risk analysis | Risk indicated → **Technische Leitung der Gruppe** (independent, always RED). Separately: if a repair/replace threshold exists in the contract, threshold ≤20% of order value → **CEO Group**; threshold >20% → **Sales Person** (a *higher* stated threshold is the safer case for SGB) |
| 1.1.6 Warranty / Gewährleistung | Duration ≤60 months → **Sales Manager** (minimum tier; see 1.1.2-style flagged gap — no fully unescalated branch) | 60–84 months → **General Manager**; >84 months → **CEO Group**. Independent triggers (Stage 2 only, see Stage column): explicit start/end date given → **Sales Manager**; warranty start earlier than FAT+6mo/EXW+4mo → **Sales Manager**; renewal-on-component-replacement clause present → **General Manager**; in/out costs not excluded but insured (SGB standard) → **Sales Manager**; in/out cost estimate ≤10% of unit price → **Sales Manager**, ≤50% → **General Manager**, >50% → **CEO Group**; commissioning/installation is SGB's obligation → **Sales Manager**; explicit lifetime/reliability/availability guarantee clause → **General Manager** |
| 1.1.7 Cancellation with cause / Kündigung aus wichtigem Grund | Contract gives SGB an opportunity to cure before termination for cause → **Sales Person** | No cure opportunity → **General Manager** |
| 1.1.8 Termination without cause / Einseitige Vertragskündigung | No unilateral termination-without-cause clause, or adequate compensation → **Sales Person** | Unilateral termination without cause, no or below-cost compensation → **General Manager** |
| 1.1.9 Transfer of risk / Gefahrenübergang | Ownership transfer aligned with risk transfer → **Sales Person**. Incoterm other than exactly "DDP" (Stage 2 only) — no approver named | (a) Incoterm = exactly "DDP" (Stage 2 only) → **Sales Manager**. (b) Ownership transfer NOT aligned with risk transfer → **Legal Check** (independent, always RED) |
| 1.1.10 Access to site / Zugang zum Lieferort (**Stage 2 only**) | Stable site access guaranteed by buyer → **Sales Person** | Not guaranteed → **Sales Manager** |
| 1.1.11 Force Majeure / Höhere Gewalt | Force majeure includes acts of governing authorities and pandemics → **Sales Person** | Does not include both → **Sales Manager** |
| 1.1.12 Export Control / Exportkontrolle | No delivery to embargoed countries → **Sales Person** | Delivery to an embargoed country possible → **BU Manager** |
| 1.1.13 Insurance / Versicherung | Contractual liabilities do not exceed SGB-SMIT Group's insurance coverage → **Sales Person** | Contractual liabilities exceed coverage → **General Manager**. Separately (Stage 2 only, informational): confirm the draft was sent to the internal insurance department — no independent approver named |
| 1.1.14 Production Location / Produktionsstandort | No requirement restricting manufacture to a specific location/country → **Sales Person** | Customer requires a specific production location/country → **Sales Manager** |
| 1.1.15 Right of rectification / Recht auf Nachbesserung | Customer's rejection right is conditional on giving SGB a cure opportunity first → **Sales Person** | Customer has an immediate/unconditional right to reject → **General Manager** |
| 1.1.16 Consortium / Konstellation eines Konsortiums | Direct contract, no consortium structure → **Sales Person** | Consortium constellation → **CEO Group** |
| 1.2.1 Technical Penalties / Technische Pönale | Total technical penalties ≤10% of contract price/unit → **Sales Person**. Eco Design Directive Tier II compliance, no-load losses (Po), load losses (Pk), noise level, other technical penalties — informational Ja/Nein fields, no escalation rule | Total technical penalties >10% → **General Manager** |
| 1.2.2 Technical Complexity / Technische Komplexität (**ask user at Stage 2 — not extractable from the document**) | Not a high-complexity/new-design product → **Sales Person**. No Short Circuit Test needed → **Sales Person** | High-complexity/new-design product → **BU Manager**. Short Circuit Test needed → **CEO Group**. Count of units requiring KS-Prüfung: exactly 1 → **Sales Manager** stated in source; **>1 unit is not explicitly stated — carried forward from the 2021 source's rule (CEO Group) pending business-owner confirmation, since the 2026 source is silent on this branch.** Seismic calculation / extreme mechanical stress — informational, no escalation rule stated |
| 1.2.3 Offshore Project / Offshore-Projekt (**ask user at Stage 2 — not extractable from the document**) | *(no GREEN branch — BU Manager is the minimum tier once confirmed offshore)* | Offshore project confirmed → **BU Manager** (minimum); total order volume >3M€ → **CEO Group** |
| 1.2.4 Payment Terms / Zahlungsbedingungen | Standard terms (≤90 days, no special terms) → **Sales Person**. Every payment milestone has an explicit latest date → **Sales Person** | (a) >90 days with special payment terms → **Sales Manager**. (b) ANY milestone lacking an explicit latest date → **Sales Manager** — independent of (a) |
| 1.2.5 EBIT margin / Marge des angebotenen Transformatorpreises (**Stage 2 only**) | *(no GREEN branch in source — flagged gap)* | Margin ≤20% → **General Manager**; >20% → **Sales Manager** (minimum tier, always RED per source). **Note:** the 2021 source used a 2%/0% threshold with a GREEN branch at ≥2%; the 2026 source's 20% cutoff with no GREEN branch at all is a large change — flagged for business-owner confirmation this isn't a workbook error |
| 1.2.6 Validity Quotation / Angebotsgültigkeit (**Stage 2 only**) | Customer acceptance period ≤60 days → **Sales Person** | >60 days → **Sales Manager** |
| 1.2.7 Pricing / Preisstellung | Gleitpreis (SGB-Standard) confirmed → **Sales Person**. Festpreis NOT used → **Sales Person** | Gleitpreis NOT used → **BU Manager**. Teilgleitung used → **Team Lead** (independent). Festpreis used → **BU Manager** |
| 1.2.8 Transport (**ask user at Stage 2 — not extractable from the document**) | Always → **Sales Person** — informational Ja/Nein field only (transportation costs defined in the offer), no escalation rule | *(does not apply — no RED tier in source)* |
| 1.2.9 Storage / postponement / Verschiebung, Produktionsstop und Einlagerung | *(no GREEN branch stated for "no postponement obligation" — presumed Sales Person by default, flagged gap)* | Obligation ≤2 months → **Team Lead** (minimum tier); ≤6 months → **Sales Manager**; >6 months → **General Manager** |
| 1.2.10 Solvency / Bonitätsprüfung (**ask user at Stage 2 — not extractable from the document**) | Always → **Sales Person** — informational compliance note only (mandatory for new customers / customers with no relationship in the last 2 years), no escalation rule stated | *(does not apply — no RED tier in source)* |
| 1.2.11 Securities I (gate) / Sicherheiten I | No guarantee/bond requested → **Sales Person** | Bank guarantee, insurance bond, or other security requested → **Sales Manager** |
| 1.2.12 Securities II (policy detail) / Sicherheiten II | *(no explicit Ja/Nein/role in the 2026 source for this row — flagged gap; the 2021 source's rule is carried forward as the applied interpretation)* | Per the 2021 source's rule (unchanged substance): Konzernbürgschaft (parent-company/group guarantee) requested → **Legal Check**, regardless of terms. Bankbürgschaft missing any of elements (a) obligations in line with the main contract, (b) maximum liability amount, (c) grace period for payment (no first-demand obligation), (d) clear expiry date → **Legal Check** |
| 1.2.13 Bonding / Erfüllungs-/Gewährleistungsbürgschaft | *(no GREEN branch stated for "no bond requested" — presumed Sales Person by default, flagged gap)* | Performance bond ≤10% of order value/unit OR warranty bond ≤5%/unit → **Sales Manager** (minimum tier); performance bond >10% OR warranty bond >5% → **General Manager** |
| 1.2.14 Frame agreements / Rahmenvereinbarungen | *(no GREEN branch stated for "not a frame agreement" — presumed Sales Person by default, flagged gap)* | Offer for a new frame agreement → **CEO Group**; offer/order under an existing frame agreement → **Sales Manager** |

---

## Deutsch

### Section 1.1

| Nr. | Frage | Red condition | Stage |
|-----|-------|---------------|-------|
| 1.1.1 | Mittelbare Schäden, Folgeschäden: Sind mittelbare Schäden ausnahmslos ausgeschlossen? Geben Sie jegliche Ausnahmen für Schadenersatz, Patentverletzung, vorsätzliche, grobe Fahrlässigkeit an: | Ja (Sales Person) Nein, der Wert ist <= 100% des Vertragspreises je Einheit (Sales Manager) Nein, der Wert ist > 100% und <= 500% des Vertragspreises je Einheit (BU Manager) Nein, der Wert ist >500% des Vertragspreises je Einheit (CEO Group) Wert ist <= 100% des Vertragspreises je Einheit (Sales Manager) Wert ist > 100% und <= 500% des Vertragspreises je Einheit (BU Manager) Wert ist > 500% des Vertragspreises je Einheit (CEO Group) | Stage 1 + Stage 2 |
| 1.1.2 | Haftungsbeschränkung: Allgemeine Deckelung der Haftung zum Vertragspreis je Einheit (bedeutet je Transformator): | Decklnug ist <= 100% des Vertragspreises je Einheit (Sales Manager) Decklung ist > 100% und <= 500% des Vertragspreises je Einheit (BU Manager) Decklung ist > 500% des Vertragspreises je Einheit UND 500T € Gesamtauftragswert (CEO Group) | Stage 1 + Stage 2 |
| 1.1.3 | Pauschalisierter Schadenersatz oder Pönale für Lieferverzug: Ist die Lieferpönale > 10 % der verzögerten Einheit (je Transformator) ? Liegt die Höchstgrenze des pauschalierten Schadenersatzes (Liquidated damages) oder der Pönale für Lieferverzug je Einheit über 20 % des Auftragswertes? Gibt es Pönale auf die verspätete Bereitstsellung der Dokumente? Sind alle anderen Schadensersatzansprüche für Lieferverzug ausgeschlossen? (Ist der pauschalierte Schadenersatz, Liquidated Damages, das einzige Rechtsmittel) | Ja (BU Manager) Ja (General Manager) Nein (Sales Manager) Ja (Team Lead) Nein (BU Manager) | Stage 1 + Stage 2 |
| 1.1.4 | Haftungsfreistellung: Sind die Verpflichtungen zur Haftungsfreistellung durch die Haftungsbeschränkung gedeckelt? | Ja, der Wert ist <= 100% des Vertragspreises je Einheit (Sales Manager) Ja, der Wert ist > 100% und <= 500% des Vertragspreises je Einheit (BU Manager) Ja, der Wert ist > 500% ds Vertragspreises je Einheit (CEO Group) | Stage 1 + Stage 2 |
| 1.1.5 | Serienschaden: Gibt die technische Risikoanalyse Hinweise auf ein Risiko durch Serienfehler? Enthält der Vertrag einen Schwellenwert für gleiche oder gleichartige Schäden, bei dessen Überschreiten alle Transformatoren, die diesen Mangel beinhalten könnten, repariert oder ersetzt werden müssen? | Ja (Technische Leitung der Gruppe) Ja, er ist <= 20% des Auftraswertes je Einheit (CEO Group) Ja, er ist > 20% des Auftragswertes (Sales Person) | Stage 1 + Stage 2 |
| 1.1.6 | Gewährleistung: Gewährleistungsdauer Geben die Garantiebedingungen ein klares Start- und Enddatum der Garantiedauer an? Liegt das Startdatum der Garantiedauer früher als FAT+6 Monate oder EXW+4 Monate? Enthält der Vertrag ein Recht auf Neubeginn des Gewährleistungszeitraums für das gesamte Produkt, wenn lediglich Komponenten getauscht werden? Sind Kosten für Ein- und Ausbau ausgeschlossen? Geschätzte Kosten für Ein- und Ausbau vor Ort, die nicht versichert werden können oder hohe Kosten verursachen (z.B. Hubschrauber, Schiff, Bauarbeiten): Sind Inbetriebnahme und Installation Teil der vertraglichen Verpflichtungen der SGB? Enthält der Vertrag eine Klausel, in der die Lebensdauer, Zuverlässigkeit oder Verfügbarkeit des Transformators explizit garantiert wird? | <= 60 Monate (Sales Manager) > 60 Monate und <= 84 Monate (General Manager) > 84 Monate (CEO Group) Ja (Sales Manager) Ja (Sales Manager) Ja (General Manager) Ja (Sales Person) Nein, aber versichert (SGB-Standard) (Sales Manager) <= 10% des Gerätepreises (Sales Manager) <= 50% des Gerätepreises (General Manager) > 50% des Gerätepreises (CEO Group) Ja (Sales Manager) Nein (Sales Person) Sonstiges (Sales Person) Ja (General Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.6.1 | Gewährleistungsdauer | <= 60 Monate (Sales Manager) > 60 Monate und <= 84 Monate (General Manager) > 84 Monate (CEO Group) | Stage 1 + Stage 2 |
| 1.1.6.2 | Klares Start- und Enddatum: Geben die Garantiebedingungen ein klares Start- und Enddatum der Garantiedauer an? | Ja (Sales Person) Nein (Sales Manager) | Stage 1 + Stage 2 |
| 1.1.6.3 | Gewährleistungsbeginn früher als FAT+6Mo / EXW+4Mo: Liegt das Startdatum der Garantiedauer früher als FAT+6 Monate oder EXW+4 Monate? | Ja (Sales Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.6.4 | Erneuerung der Gewährleistung bei Tausch von Komponenten: Enthält der Vertrag ein Recht auf Neubeginn des Gewährleistungszeitraums für das gesamte Produkt, wenn lediglich Komponenten getauscht werden? | Ja (General Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.6.5 | Ausschluss von Ein- und Ausbaukosten: Sind Kosten für Ein- und Ausbau ausgeschlossen? | Ja (Sales Person) Nein, aber versichert (SGB-Standard) (Sales Manager) | Stage 1 + Stage 2 |
| 1.1.6.6 | Deckelung der geschätzten Ein- und Ausbaukosten vor Ort: Geschätzte Kosten für Ein- und Ausbau vor Ort, die nicht versichert werden können oder hohe Kosten verursachen (z.B. Hubschrauber, Schiff, Bauarbeiten) | <= 10% des Gerätepreises (Sales Manager) <= 50% des Gerätepreises (General Manager) > 50% des Gerätepreises (CEO Group) | Stage 1 + Stage 2 |
| 1.1.6.7 | Pflichten bei Inbetriebnahme und Installation: Sind Inbetriebnahme und Installation Teil der vertraglichen Verpflichtungen der SGB? | Ja (Sales Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.6.8 | Lebensdauer-, Zuverlässigkeits- oder Verfügbarkeitsgarantien: Enthält der Vertrag eine Klausel, in der die Lebensdauer, Zuverlässigkeit oder Verfügbarkeit des Transformators explizit garantiert wird? | Ja (General Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.7 | Kündigung des Vertrags aus wichtigem Grund: Gibt der Vertrag Gelegenheit zur Behebung von Mängeln? | Ja (Sales Person) Nein (General Manager) | Stage 1 + Stage 2 |
| 1.1.8 | Einseitige Vertragskündigung ohne Grund und ohne finanziellen Ausgleich oder mit einem finanziellen Ausgleich, der unterhalb der tatsächlichen Kosten liegt: Ist eine einseitige Vertragskündigung ohne Grund und ohne finanziellen Ausgleich oder mit einem finanziellen Ausgleich, der unterhalb der tatsächlichen Kosten liegt, möglich? | Ja (General Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.9 | Gefahrenübergang: Welcher Incoterm wurde vereinbart? Liegt der Eigentumsübergang im Einklang mit dem Gefahrenübergang? | DDP (Sales Manager) Ja (Sales Person) Nein (Legal Check) | Stage 1 + Stage 2 |
| 1.1.10 | Zugang zum Lieferort: Wird der stabile Zugang zum Lieferort vom Käufer gewährleistet? | Ja (Sales Person) Nein (Sales Manager) | Stage 2 only |
| 1.1.11 | Höhere Gewalt: Beinhaltet die höhere Gewalt behördliche Maßnahmen und Pandemien? | Ja (Sales Person) Nein (Sales Manager) | Stage 1 + Stage 2 |
| 1.1.12 | Exportkontrolle: Lieferung an Embargo-Länder? | Ja (BU Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.13 | Versicherung: Werden die vertraglichen Haftungen durch die Konzernversicherung abgedeckt? (Siehe SGB-SMIT Versicherungshandbuch) Liegen die vertraglichen Haftungen über der Deckungssumme? Wurde der Vertragsentwurf an die interne Versicherungsabteilung gesendet? | Ja (General Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.14 | Produktionsstandort: Verlangt der Kunde, dass der Transformator nur an einem bestimmten Produktionsstandort oder einem bestimmten Land hergestellt wird? | Ja (Sales Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.15 | Recht auf Nachbesserung eines Mangels: Besteht ein unmittelbares Rückweisungsrecht - ohne dass die SGB das Gerät nacharbeiten darf - falls das Gerät die Spezifikation nicht erfüllt? | Ja (General Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.16 | Konstellation eines Konsortiums: Ist es ein Konsortium? | Ja (CEO Group) Nein (Sales Person) | Stage 1 + Stage 2 |

### Section 1.2

| Nr. | Frage | Red condition | Stage |
|-----|-------|---------------|-------|
| 1.2.1 | Technische Pönale: Technische Pönale insgesamt >10% des Vertragspreises je Einheit? Verluste gemäß Ökodesign-Richtlinie Stufe 2 Leerlaufverluste (Po) Kurzschlußverluste (Pk) Geräuschpegel Weitere technische Pönalen | Ja (General Manager) Nein (Sales Person) Nur "Ja" / "Nein" als Auswahlfeld (aber ohne Freigaberegelung) | Stage 1 + Stage 2 |
| 1.2.2 | Technische Komplexität: Technisch hochkomplexe Produkte und Neukonstruktionen Kurzschlussprüfung benötigt Anzahl der Geräte für KS-Prüfung > 1? Seismische Berechnung oder extreme mechanische Belastung | Ja, ... (BU Manager) Nein (Sales Person) Nein (Sales Person) Ja (CEO Group) Nein (Sales Manager) | ask user at Stage 2 |
| 1.2.2.1 | Technisch hochkomplexes Produkt oder Neuentwicklung: Technisch hochkomplexe Produkte und Neukonstruktionen | Ja (BU Manager) Nein (Sales Person) | ask user at Stage 2 |
| 1.2.2.2 | Kurzschlussprüfung (KS-Prüfung) erforderlich: Kurzschlussprüfung benötigt | Ja (CEO Group) Nein (Sales Person) | ask user at Stage 2 |
| 1.2.2.3 | Anzahl der Einheiten mit KS-Prüfung > 1: Anzahl der Geräte für KS-Prüfung > 1 | Ja (CEO Group) Nein (Sales Manager) | ask user at Stage 2 |
| 1.2.2.4 | Seismische Berechnung oder extreme mechanische Beanspruchung: Seismische Berechnung oder extreme mechanische Belastung | Informational (Sales Person) | ask user at Stage 2 |
| 1.2.3 | Offshore-Projekt: Offshore-Projekt Offshore-Projekt mit Gesamt-Auftragsvolumen > 3 Mio. € | Ja (CEO Group) Nein (BU Manager) | ask user at Stage 2 |
| 1.2.4 | Zahlungsbedingungen: Zahlungsbedingungen > 90 Tage und Sonderzahlungsbedingungen? Wurde für jeden Zahlungsschritt ein Spätest-Datum festgelegt? | Ja (Sales Manager) Nein (Sales Person) Ja (Sales Person) Nein (Sales Manager) | Stage 1 + Stage 2 |
| 1.2.5 | Marge des angebotenen Transformatorpreises: Mindest EBIT-Marge | <= 20% (General Manager) > 20% (Sales Manager) | Stage 2 only |
| 1.2.6 | Angebotsgültigkeit: Zeit bis Angebotsannahme durch den Kunden > 60 Tage | Nein (Sales Person) Ja (Sales Manager) | Stage 2 only |
| 1.2.7 | Preisstellung: Gleitpreis (SGB-Standard) Teilgleitung Festpreis | Gleitpreis (SGB-Standard) - Ja (Sales Person) / Nein (BU Manager) Teilgleitung - Ja (Team Lead) Festpreis - Ja (BU Manager) / Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.2.8 | Transport: Wurden die Transportkosten im Angebot berücksichtigt? | Nur "Ja" / "Nein" als Prüfung (aber ohne Freigaberegelung) | ask user at Stage 2 |
| 1.2.9 | Verschiebung, Produktionsstop und Einlagerung: Darf der Kunde Aufträge verschieben und ist der SGB-SMIT Fertigungsstandort verpflichtet den Transformator einzulagern? Falls ja, wie lange? | Ja, max. 2 Monate (Team Lead) Ja, max. 6 Monate (Sales Manager) Ja, mehr als 6 Monate (General Manager) | Stage 1 + Stage 2 |
| 1.2.9.1 | Dauer der Verschiebungsverpflichtung: Darf der Kunde Aufträge verschieben und wie lange ist die Dauer der Verschiebungsverpflichtung? | Ja, max. 2 Monate (Team Lead) Ja, max. 6 Monate (Sales Manager) Ja, mehr als 6 Monate (General Manager) | Stage 1 + Stage 2 |
| 1.2.9.2 | Lagerverpflichtung und Kostenübernahme: Ist der SGB-SMIT Fertigungsstandort verpflichtet den Transformator einzulagern? | Ja, mit Kostenübernahme (Sales Person) Nein / ohne Kostenübernahme (Sales Manager) | Stage 1 + Stage 2 |
| 1.2.10 | Bonitätsprüfung: Bonitätsprüfung (für Neukunden und Kunden ohne Geschäftsbeziehung in den letzten 2 Jahren zwingend vorgeschrieben) | Siehe Freigabespalte | ask user at Stage 2 |
| 1.2.11 | Sicherheiten I: Sind Bankbürgschaften oder Versicherungsbürgschaften oder Sicherheiten gefordert? | Ja (Sales Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.2.12 | Sicherheiten II: SGB-SMIT Bürgschaftsrichtlinie ist zu befolgen | Bankbürgschaft: Enthält die Garantie folgende, für SGB-SMIT vorteilhafte Elemente: a) Verpflichtungen entsprechend denen des Hauptvertrags; b) Maximaler Haftungsbetrag der Bürgschaft, c) Nachfrist für die Zahlung (keine Pflicht bei erstem Anfordern) d) eindeutiges Ablaufdatum | Stage 1 + Stage 2 |
| 1.2.13 | Erfüllungs- / Gewährleistungsbürgschaft: Ist eine Vertragserfüllungs- / oder Gewährleistungsbürgschaft geforder? | ≤ 10% des Auftragswerts pro Gerät für die Erfüllungsbürgschaft oder ≤ 5% pro Gerät für die Gewährleistungsbürgschaft (Sales Manager) > 10% des Auftragswerts pro Gerät für die Erfüllungsbürgschaft oder > 5% pro Gerät für die Gewährleistungsbürgschaft(General Manager) | Stage 1 + Stage 2 |
| 1.2.14 | Rahmenvereinbarungen: Rahmenvereinbarungen | Ja, Angebot für neuen Rahmenvertrag (CEO Group) Ja, Angebot/Bestellung aus bestehendem Rahmenvertrag (Sales Manager) | Stage 1 + Stage 2 |

---

## English

### Section 1.1

| Nr. | Frage | Red condition | Stage |
|-----|-------|---------------|-------|
| 1.1.1 | Consequential damages: Are consequential damages excluded without exception? State any exceptions for indemnity, patent infringement, willful intent, or gross negligence. | Ja (Sales Person) Nein, der Wert ist <= 100% des Vertragspreises je Einheit (Sales Manager) Nein, der Wert ist > 100% und <= 500% des Vertragspreises je Einheit (BU Manager) Nein, der Wert ist >500% des Vertragspreises je Einheit (CEO Group) Wert ist <= 100% des Vertragspreises je Einheit (Sales Manager) Wert ist > 100% und <= 500% des Vertragspreises je Einheit (BU Manager) Wert ist > 500% des Vertragspreises je Einheit (CEO Group) | Stage 1 + Stage 2 |
| 1.1.2 | Limitation of liability: Overall liability cap at the contract price, per unit (per transformer): | Decklnug ist <= 100% des Vertragspreises je Einheit (Sales Manager) Decklung ist > 100% und <= 500% des Vertragspreises je Einheit (BU Manager) Decklung ist > 500% des Vertragspreises je Einheit UND 500T € Gesamtauftragswert (CEO Group) | Stage 1 + Stage 2 |
| 1.1.3 | Liquidated damages (LDs) / Penalties for late delivery: Is the delay penalty rate more than 10% of the delayed unit (per transformer)? Is the overall cap on liquidated damages/delay penalties per unit above 20% of the order value? Is there a penalty for late delivery of documents? Are all other delay-related damage claims excluded (is the LD the sole remedy)? | Ja (BU Manager) Ja (General Manager) Nein (Sales Manager) Ja (Team Lead) Nein (BU Manager) | Stage 1 + Stage 2 |
| 1.1.4 | Indemnity: Are the indemnity obligations capped by the limitation-of-liability clause? | Ja, der Wert ist <= 100% des Vertragspreises je Einheit (Sales Manager) Ja, der Wert ist > 100% und <= 500% des Vertragspreises je Einheit (BU Manager) Ja, der Wert ist > 500% ds Vertragspreises je Einheit (CEO Group) | Stage 1 + Stage 2 |
| 1.1.5 | Serial Defects: Does the technical risk analysis indicate a risk of serial defects? Does the contract contain a threshold for identical or similar defects, above which all transformers potentially containing that defect must be repaired or replaced? | Ja (Technische Leitung der Gruppe) Ja, er ist <= 20% des Auftraswertes je Einheit (CEO Group) Ja, er ist > 20% des Auftragswertes (Sales Person) | Stage 1 + Stage 2 |
| 1.1.6 | Warranty: Warranty duration. Do the warranty terms give a clear start and end date for the warranty period? Does the contract contain a right to restart the warranty period for the whole product when only components are replaced? Are in/out costs excluded? Estimated on-site in/out costs that cannot be insured or that cause high costs (e.g. helicopter, ship, construction work): Are commissioning and installation part of SGB's contractual obligations? Does the contract contain a clause explicitly warranting the transformer's lifetime, reliability, or availability? | <= 60 Monate (Sales Manager) > 60 Monate und <= 84 Monate (General Manager) > 84 Monate (CEO Group) Ja (Sales Manager) Ja (Sales Manager) Ja (General Manager) Ja (Sales Person) Nein, aber versichert (SGB-Standard) (Sales Manager) <= 10% des Gerätepreises (Sales Manager) <= 50% des Gerätepreises (General Manager) > 50% des Gerätepreises (CEO Group) Ja (Sales Manager) Nein (Sales Person) Sonstiges (Sales Person) Ja (General Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.6.1 | Warranty duration | <= 60 months (Sales Manager) > 60 months and <= 84 months (General Manager) > 84 months (CEO Group) | Stage 1 + Stage 2 |
| 1.1.6.2 | Clear start and end date: Do the warranty terms give a clear start and end date for the warranty period? | Yes (Sales Person) No (Sales Manager) | Stage 1 + Stage 2 |
| 1.1.6.3 | Warranty start earlier than FAT+6mo / EXW+4mo: Does warranty start earlier than FAT+6mo / EXW+4mo? | Yes (Sales Manager) No (Sales Person) | Stage 1 + Stage 2 |
| 1.1.6.4 | Renewal of warranty period upon component replacement: Does the contract contain a right to restart the warranty period for the whole product when only components are replaced? | Yes (General Manager) No (Sales Person) | Stage 1 + Stage 2 |
| 1.1.6.5 | Exclusion of in-and-out costs: Are in/out costs excluded? | Yes (Sales Person) No, but insured (SGB standard) (Sales Manager) | Stage 1 + Stage 2 |
| 1.1.6.6 | Estimated in/out cost ceiling: Estimated on-site in/out costs that cannot be insured or cause high costs | <= 10% of unit price (Sales Manager) <= 50% of unit price (General Manager) > 50% of unit price (CEO Group) | Stage 1 + Stage 2 |
| 1.1.6.7 | Commissioning and installation obligations: Are commissioning and installation part of SGB's contractual obligations? | Yes (Sales Manager) No (Sales Person) | Stage 1 + Stage 2 |
| 1.1.6.8 | Explicit lifetime, reliability, or availability guarantees: Does the contract contain a clause explicitly warranting the transformer's lifetime, reliability, or availability? | Yes (General Manager) No (Sales Person) | Stage 1 + Stage 2 |
| 1.1.7 | Cancellation of contract with cause: Does the contract give an opportunity to cure defects before termination for cause? | Ja (Sales Person) Nein (General Manager) | Stage 1 + Stage 2 |
| 1.1.8 | Termination without cause: Is unilateral termination without cause possible, with no compensation or with compensation below actual costs? | Ja (General Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.9 | Transfer of risk: Which Incoterm was agreed? Is transfer of ownership aligned with transfer of risk? | DDP (Sales Manager) Ja (Sales Person) Nein (Legal Check) | Stage 1 + Stage 2 |
| 1.1.10 | Access to site: Is stable access to the delivery site guaranteed by the buyer? | Ja (Sales Person) Nein (Sales Manager) | Stage 2 only |
| 1.1.11 | Force Majeure: Does force majeure include acts of governing authorities and pandemics? | Ja (Sales Person) Nein (Sales Manager) | Stage 1 + Stage 2 |
| 1.1.12 | Export Control: Delivery to embargoed countries? | Ja (BU Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.13 | Insurance: Are the contractual liabilities covered by the Group's insurance? (See SGB-SMIT Insurance manual) Are the contractual liabilities above the coverage amount? Was the contract draft sent to the internal insurance department? | Ja (General Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.14 | Production Location: Does the customer require the transformer to be manufactured only at a specific production location or country? | Ja (Sales Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.15 | Right of rectification of a defect: Does the customer have an immediate right to reject the unit — without SGB being allowed to rework it — if it fails to meet spec? | Ja (General Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.1.16 | Consortium Constellations: Is this a consortium arrangement? | Ja (CEO Group) Nein (Sales Person) | Stage 1 + Stage 2 |

### Section 1.2

| Nr. | Frage | Red condition | Stage |
|-----|-------|---------------|-------|
| 1.2.1 | Technical Penalties: Are total technical penalties more than 10% of the contract price per unit? Losses compliant with Eco Design Directive Tier II. No-load losses (Po). Load losses (Pk). Noise level. Other technical penalties. | Ja (General Manager) Nein (Sales Person) Nur "Ja" / "Nein" als Auswahlfeld (aber ohne Freigaberegelung) | Stage 1 + Stage 2 |
| 1.2.2 | Technical Complexity: High-complexity products and new designs. Short Circuit Test needed. Number of units requiring KS-Prüfung more than 1? Seismic calculation or extreme mechanical stress. | Ja, ... (BU Manager) Nein (Sales Person) Nein (Sales Person) Ja (CEO Group) Nein (Sales Manager) | ask user at Stage 2 |
| 1.2.2.1 | High-complexity product or new design: High-complexity products and new designs | Yes (BU Manager) No (Sales Person) | ask user at Stage 2 |
| 1.2.2.2 | Short Circuit Test (KS-Prüfung) required: Short Circuit Test needed | Yes (CEO Group) No (Sales Person) | ask user at Stage 2 |
| 1.2.2.3 | Number of units requiring Short Circuit Test > 1: Number of units requiring Short Circuit Test > 1 | Yes (CEO Group) No (Sales Manager) | ask user at Stage 2 |
| 1.2.2.4 | Seismic calculation or extreme mechanical stress: Seismic calculation or extreme mechanical stress | Informational (Sales Person) | ask user at Stage 2 |
| 1.2.3 | Offshore Project: Offshore project. Offshore project with total order volume more than 3M€. | Ja (CEO Group) Nein (BU Manager) | ask user at Stage 2 |
| 1.2.4 | Payment Terms: Payment terms more than 90 days with special payment terms? Was a latest date set for every payment step? | Ja (Sales Manager) Nein (Sales Person) Ja (Sales Person) Nein (Sales Manager) | Stage 1 + Stage 2 |
| 1.2.5 | Margin in the offered transformer price: Minimum EBIT margin | <= 20% (General Manager) > 20% (Sales Manager) | Stage 2 only |
| 1.2.6 | Validity Quotation: Is the customer's acceptance period for the quotation more than 60 days? | Nein (Sales Person) Ja (Sales Manager) | Stage 2 only |
| 1.2.7 | Pricing: Gleitpreis (SGB standard) / partial escalation / fixed price. | Gleitpreis (SGB-Standard) - Ja (Sales Person) / Nein (BU Manager) Teilgleitung - Ja (Team Lead) Festpreis - Ja (BU Manager) / Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.2.8 | Transportation: Were transportation costs taken into account in the offer? | Nur "Ja" / "Nein" als Prüfung (aber ohne Freigaberegelung) | ask user at Stage 2 |
| 1.2.9 | Postponement, Suspension and Storage: Is the customer allowed to postpone orders, and is the SGB-SMIT production site obliged to store the transformer? If yes, for how long? | Ja, max. 2 Monate (Team Lead) Ja, max. 6 Monate (Sales Manager) Ja, mehr als 6 Monate (General Manager) | Stage 1 + Stage 2 |
| 1.2.9.1 | Order postponement obligation duration: Is the customer allowed to postpone orders, and for how long? | Yes, max 2 months (Team Lead) Yes, max 6 months (Sales Manager) Yes, > 6 months (General Manager) | Stage 1 + Stage 2 |
| 1.2.9.2 | Storage obligation and cost coverage: Is the SGB-SMIT production site obliged to store the transformer? | Yes, with cost coverage (Sales Person) No / without cost coverage (Sales Manager) | Stage 1 + Stage 2 |
| 1.2.10 | Solvency check: Solvency check (mandatory for new customers and customers with no business relationship in the last 2 years) | See approval column in source | ask user at Stage 2 |
| 1.2.11 | Securities I: Are bank guarantees, insurance bonds, or other securities requested? | Ja (Sales Manager) Nein (Sales Person) | Stage 1 + Stage 2 |
| 1.2.12 | Securities II: The SGB-SMIT guarantee policy must be followed. Bank guarantee: does the guarantee contain the following elements favorable to SGB-SMIT: a) obligations in line with the main contract; b) maximum liability amount of the guarantee; c) grace period for payment (no first-demand obligation); d) a clear expiry date. | Bankbürgschaft: Enthält die Garantie folgende, advantageous elements for SGB-SMIT: a) Verpflichtungen entsprechend denen des Hauptvertrags; b) Maximaler Haftungsbetrag der Bürgschaft, c) Nachfrist für die Zahlung (keine Pflicht bei erstem Anfordern) d) eindeutiges Ablaufdatum | Stage 1 + Stage 2 |
| 1.2.13 | Bonding: Is a performance bond or warranty bond required? | ≤ 10% des Auftragswerts pro Gerät für die Erfüllungsbürgschaft oder ≤ 5% pro Gerät für die Gewährleistungsbürgschaft (Sales Manager) > 10% des Auftragswerts pro Gerät für die Erfüllungsbürgschaft oder > 5% pro Gerät für die Gewährleistungsbürgschaft(General Manager) | Stage 1 + Stage 2 |
| 1.2.14 | Frame agreements: Frame agreements. | Ja, Angebot für neuen Rahmenvertrag (CEO Group) Ja, Angebot/Bestellung aus bestehendem Rahmenvertrag (Sales Manager) | Stage 1 + Stage 2 |

---

## Possible Risks & Suggested Solutions Reference (PT only)

This maps each item to internal risk notes carried forward from the 2021
source (the 2026 source has no risks/solutions columns). Re-keyed to the
2026 item positions — see the Nr. mapping table in the PT checklist 2026 update
specification.
Only consult this when writing Section B of the **internal report** (see
contract_review.md) — never surface it verbatim in the customer-facing
Word report.

### Deutsch

| Nr. | Mögliche Risiken | Empfohlene Lösungsansätze |
|-----|-------------------|----------------------------|
| 1.1.3 | Zu hohe Pönalen / Keine Begrenzung / Pönalen auf gesamten Auftragswert | Pönalen ausschliessen / Höhe der Pönalen festlegen / Grenze angeben / Pönalen auf Trafopreis basieren / Pönale nur auf den jeweils betroffenen Trafo / Komponenten beschränken - nicht auf den kompletten Auftragswert |
| 1.1.6 | Hohes Risiko für Transformator und Zubehör. Allgemeine Risiken: Kosten für Rück-und Hintransport, Kosten für Aufwendungen Vorort z.B. Abbau von Anschüssen, Trennwänden, Mauern usw. / Schadenersatz bei Ausfall während Gewährleistungszeit. Sonderforderungen über die Verfügbarkeit von Ersatzteilen (z.B. 20 Jahre), Reparatur innerhalb von X Tagen, Sonderforderung wegen Korrossionsschutz. Verfügbarkeitsgarantie während der Gewährleistungszeit. | "In and Out" Kosten ausschliessen oder begrenzen. Schadenersatz immer ausschliessen. Gewährleistung der Anbauteile auf die GTZ der Hersteller begrenzen. Evtl. Abschluss einer Garantieversicherung. Soweit sich In/out Kosten nicht ausschließen lassen, sollen diese nur bis zum ursprünglichen Erfüllungsort (Incoterms) übernommen werden. |
| 1.1.9 | INCOTERMS AUS SEPARATER DATEI ERGÄNZEN | INCOTERMS AUS SEPARATER DATEI ERGÄNZEN |
| 1.2.4 | Kunde fordert im Vertrag Skonto / Kunde ist plötzlich zahlungsunfähig / Kunde verzögert Zahlung absichtlich / Auslösendes Moment ist nicht in der Verantwortung der SGB / Schwierig oder nicht erfüllbare LC Forderungen | Skonto generell ausschliessen / Neukunden beauskunften / Zahlungsplan so gestalten, daß alle auslösenden Momente bei der SGB liegen oder spätestens Klausel vereinbaren / Absicherung durch LC / Notwendigkeit von Kundendokumenten bei LC ausschliessen |
| 1.2.6 | Hohes Risiko wegen Material Preisschwankungen bei Festpreis und angebotenem Liefertermin. Bei Fremdwährung Risiko plötzlicher Währungsschwankungen. | Zusatz im Angebotstext: Dieser Liefertermin basiert auf der derzeitigen Auslastung und Bedarf einer Bestätigung vor Vergabe. Währungsschwankung begrenzen z.B. +/- 1% oder ausschliessen. Gleitpreis. |
| 1.2.7 | Risiko wegen Material Preisschwankungen bei Festpreis und angebotenem Liefertermin. Index in Fremdwährung (z.B. US$) beinhaltet Risiko von Währungsschwankungen. Risiko wegen Material Preisschwankungen der nichtgleitenden Materialien. | Gleitpreis oder Teilgleitung vereinbaren / Risikozuschläge bzw. Preissteigerungen einrechnen. Gleitung in Euro anbieten, um eine spezielle Sicherung der Fremdwährung zu vermeiden. Risikozuschläge bzw. Preissteigerungen für nichtgleitende Materialien einrechnen |
| 1.2.8 | Je nach Lieferort, Trafogröße und Gewicht können Transportkosten und VLM stark variieren. Abladen kann wegen Platzmangel nur mit Sonderaufwand möglich sein = Hohe Kosten. Lieferung ist wegen Gewicht "NICHT" oder nur bedingt mit erheblichen Extrakosten möglich. Bei Transporten in Fremdwährung besteht zusätzlich ein Währungsrisiko. Verweigerung der Transportgenehmigung durch Behörden. Transporteur kann vorgeschrieben sein. | Transportangebot einholen / Evtl. Baustellenbesichtigung / Versuchen VLM auszuschliessen oder mitkalkulieren/ Währungsrisiko begrenzen bzw. Währungssicherung / Falls bei schwierigen Projekten kein Angebot vorliegt Preis nur unter Vorbehalt für Bewertungszwecke angeben. Transport auf derzeitige behördliche Bestimmungen basieren / Transport auf freie Zugänglichkeit der Baustelle basieren. |
| 1.2.9 | Hohe Einlagerungskosten wenn kein Lagervertrag vorab geschlossen wurde. Achtung: Fakturierung kann sich nach hinten verschieben. | SGB-SMIT Standard Lagervertrag und spätesten Rechnungsstellungstermin beachten. |

### English

| Nr. | Possible Risks | Suggested Solutions |
|-----|-----------------|----------------------|
| 1.1.3 | Too high penalties / no limitations / penalties on the entire order value | Exclude penalties / determine the amount of penalties / definition of limits / penalties based on transformer price / limit penalties only to the respective transformer / components concerned - not to the entire order value |
| 1.1.6 | High risk for transformer and accessories. General risks: costs for outgoing and return transport, costs for local expenses e.g. dismantling of connections, partition walls, etc. / compensation in the event of failure during the guarantee period. Special requirements for the availability of spare parts (e.g. 20 years), repairs within X days, special requirements for corrosion protection. Availability guarantee during the guarantee period. | Exclude or limit "in and out" costs. Always exclude compensation. Limit the warranty of the mounted parts to the manufacturer's warranty period. Check if guarantee insurance shall be made. If in / out costs cannot be excluded, these should only be accepted up to the original place of performance (Incoterms). |
| 1.1.9 | INCOTERMS AUS SEPARATER DATEI ERGÄNZEN | INCOTERMS AUS SEPARATER DATEI ERGÄNZEN |
| 1.2.4 | Customer requests a discount in the contract/ customer is suddenly insolvent/customer deliberately delays payment/triggering moment of payment is not the responsibility of SGB-SMIT/LC requirements that are difficult or impossible to meet | Generally exclude discounts/Creditability check mandatory for new customers/Payment plan: all payment-triggering moments are with SGB-SMIT or agree on the latest clause/Secured by LC/exclude the need for customer documents at LC |
| 1.2.6 | High risk due to material price fluctuations with a fixed price and the offered delivery date. In the case of foreign currency, risk of sudden currency fluctuations. | Addition in the offer text: This delivery date is based on the current utilisation and the need for confirmation before contract award. Limit currency fluctuations e.g. +/- 1% or exclude. Price escalation. |
| 1.2.7 | Risk due to material price fluctuations for a fixed price and an offered delivery date. Index in foreign currency (e.g. US$) involves the risk of currency fluctuations. Risk due to fluctuations in the price of non-escalation materials. | Agree on sliding price or partial sliding / include risk surcharges or price increases. Offer sliding in euros in order to avoid special hedging of the foreign currency. Include risk surcharges or price increases for non-escalation materials |
| 1.2.8 | Depending on the place of delivery, transformer size and weight, transport costs and traffic control measures can vary greatly. Due to a lack of space, unloading can only be possible with extra effort = high costs. Due to the weight, delivery is "NOT" possible or only possible to a limited extent with considerable extra costs. There is also a currency risk for shipments in a foreign currency. Refusal of the transport permit by the authorities. Transporter may be required. | Obtain a transport offer / possible construction site visit / try to exclude or calculate traffic control measures / limit currency risk or currency hedging / if no offer is available for difficult projects, only quote the price with reservation for the purposes of evaluation. Transport based on current official regulations / Transport based on free accessibility of the construction site. |
| 1.2.9 | High storage costs if no storage contract has been concluded in advance. Attention: Invoicing could be postponed. | Please note the SGB-SMIT standard storage contract and the latest invoice date. |
