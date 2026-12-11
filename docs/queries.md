# Queries and Findings

The SQL is in [`sql/queries.sql`](../sql/queries.sql): ten numbered queries, each showing a different SQL technique and answering a business question for the clinic. The results below come from the full seeded database (2,006 visits, January 2020 to September 2026).

Queries with large results use `LIMIT` to show the first rows and add `COUNT(*) OVER () AS TotalRows`. The window function is computed before `LIMIT`, so `TotalRows` is the full size of the result even though only a few rows are displayed.

| # | Technique | Question | Answer |
|---|---|---|---|
| 1 | `SELECT *` ordered by PK | Is every table loaded? | All 10 tables, 17,685 rows |
| 2 | `INNER JOIN` through a junction table | What was billed on invoice 41406? | 5 services, $235.00 |
| 3 | `LEFT OUTER JOIN` | How often is each service billed? | Recheck Exam has never been billed |
| 4 | Single-row subquery | Which visits are above the average total? | 538 of 2,006 (average $416.29) |
| 5 | Multiple-row subquery (`IN`) | Which visits included a vaccine? | 713 visits |
| 6 | `GROUP BY` on two columns | Visits and revenue by clinic and visit type | Sick is the most common type at every clinic |
| 7 | `NOT IN` | Which pets have never had an emergency? | 267 of 350 |
| 8 | `CASE` | Which invoices are paid, partial or unpaid? | $76,546.25 outstanding |
| 9 | `NOT EXISTS` | Which pets have never had a wellness exam? | 119 of 350 |
| 10 | `IS NOT NULL` in a derived table | How many insured pets does each owner have? | 184 owners, 254 insured pets |

## 1. Every table, ordered by primary key

Ten `SELECT *` statements, one per table, each ordered by its primary key (both columns for the junction tables) with `LIMIT 5` and a `TotalRows` column. The totals match the expected counts: Owner 256, Clinic 4, Service 54, Medication 50, Pet 350, Staff 32, Visit 2,006, VisitTechnician 4,016, VisitService 8,233, Prescription 2,684.

## 2. One invoice, rebuilt from the junction table

Joins Service → VisitService → Visit to list the line items on invoice 41406, a cat's first visit. The five services that were packed into one spreadsheet cell come back as separate rows: a New Patient Exam, three vaccines (Rabies, FVRCP, FeLV) and a Fecal Exam. They add up to $235.00, the invoice total in the original spreadsheet.

## 3. Services that are never used

Counts how many visits billed each service. The `LEFT JOIN` keeps every service even when it has no VisitService rows, so all 54 appear and **Recheck Exam** shows `TimesBilled = 0`. An `INNER JOIN` would return only 53 rows, and the unused service would silently disappear. The most-billed service is Fecal Exam (709 visits), followed by Sick Visit Exam (671).

## 4. Visits above the average total

The subquery in `HAVING` returns one value, the average visit total of **$416.29**. 538 visits (27%) are above it, mostly the expensive visit types: all 146 Dental and all 94 Surgery visits, plus 86 of 103 Emergency visits.

## 5. Visits that included a vaccine

Nested `IN` subqueries find the ServiceIDs of every vaccine, then the visits that billed one. **713 visits** (36%) included at least one vaccine, all of them Initial Visits (350) or Wellness visits (363). Rabies is the most common vaccine (400 doses). Using `IN` rather than a join lists a visit with three vaccines only once.

## 6. Visits and revenue by clinic and visit type

Groups by clinic and visit type: 28 groups (4 × 7). Revenue here is the amount actually collected.

| Clinic | Visits | Collected |
|---|---:|---:|
| Linda Lane | 566 | $218,623.00 |
| Morton Branch | 524 | $197,876.20 |
| Martin Fall | 506 | $189,031.85 |
| Davis Drives | 410 | $152,998.60 |
| **Total** | **2,006** | **$758,529.65** |

Sick visits are the most common type at every clinic. Dental and Surgery visits are less frequent but average about $1,070–$1,110 each, compared with about $220 for a Wellness visit.

## 7. Pets that have never had an emergency

`NOT IN` against the pets with an Emergency visit: **267 of 350 pets** (76%) have never needed emergency care, a similar share for cats and dogs. `NOT IN` is safe here because `Visit.PetID` is `NOT NULL`. If the subquery could return a NULL, `NOT IN` would return no rows at all.

## 8. Payment status

A `CASE` expression labels each invoice by comparing the amount paid with the total billed. The first statement shows the label per invoice; the summary statement groups by it:

| Status | Visits | Invoiced | Paid | Balance due |
|---|---:|---:|---:|---:|
| Paid | 1,803 | $743,089.65 | $743,089.65 | $0.00 |
| Partial | 87 | $36,457.25 | $15,440.00 | $21,017.25 |
| Unpaid | 116 | $55,529.00 | $0.00 | $55,529.00 |

90% of invoices are paid in full, but **$76,546.25 is still outstanding**, nearly three-quarters of it on invoices with no payment at all. This is an accounts-receivable list the clinic could follow up on.

## 9. Pets that have never had a wellness exam

A correlated `NOT EXISTS` subquery finds **119 of 350 pets** with no Wellness visit. Many are not a concern: 72 were first seen in the last year of the data and were not yet due, and 38 have an End of Life Care visit. Any active pet left on the list is due for a wellness exam.

## 10. Insured pets per owner

A derived table keeps only pets where `InsuranceProvider IS NOT NULL`, then joins to Owner. **184 of 256 owners** (72%) have at least one insured pet, 254 insured pets in total: 124 owners have one, 50 have two and 10 have three.
