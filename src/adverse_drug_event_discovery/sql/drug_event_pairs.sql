-- Drug-event pairs with their reporting odds ratio (ROR) and its 95 % interval.
--
-- One report is one text (text_id). A mention counts when its assertion is one the parameters
-- include; by default 'present' and 'someone_else', the two that say the event happened. A drug
-- counts in a report when the text ties a counted event to it; a drug the text only names does
-- not. The reports of the 2x2 table are the texts with at least one such drug-event link.
--
--   reports     = a   reports with the drug and the event
--   drug_only   = b   with the drug, without the event
--   event_only  = c   with the event, without the drug
--   neither     = d   with neither;  total = a + b + c + d
--
--   ROR = (a * d) / (b * c)
--   95 % interval = exp( ln(ROR) -/+ 1.959963984540054 * sqrt(1/a + 1/b + 1/c + 1/d) )
--
-- When b, c or d is 0, 0.5 is added to all four cells (Haldane-Anscombe) and half_added says so.
-- A pair with fewer than $min_reports reports (a) gets no ratio and no interval.
--
-- Names are compared lower-cased, trimmed, with runs of white space as one space, in every query.
WITH counted AS (
    SELECT text_id,
           lower(trim(regexp_replace(event, '\s+', ' ', 'g'))) AS event,
           lower(trim(regexp_replace(coalesce(drug, ''), '\s+', ' ', 'g'))) AS drug
    FROM event_mentions
    WHERE CASE lower(trim(assertion))
              WHEN 'present' THEN $include_present
              WHEN 'someone_else' THEN $include_someone_else
              WHEN 'possible' THEN $include_possible
              WHEN 'hypothetical' THEN $include_hypothetical
              WHEN 'conditional' THEN $include_conditional
              WHEN 'absent' THEN $include_absent
              ELSE false
          END
),
report_drugs AS (
    SELECT DISTINCT text_id, drug FROM counted WHERE drug <> '' AND event <> ''
),
reports_counted AS (
    SELECT DISTINCT text_id FROM report_drugs
),
report_events AS (
    SELECT DISTINCT text_id, event
    FROM counted SEMI JOIN reports_counted USING (text_id)
    WHERE event <> ''
),
drug_totals AS (
    SELECT drug, count(*) AS reports FROM report_drugs GROUP BY drug
),
event_totals AS (
    SELECT event, count(*) AS reports FROM report_events GROUP BY event
),
together AS (
    SELECT d.drug, e.event, count(*) AS reports
    FROM report_drugs AS d
    JOIN report_events AS e USING (text_id)
    GROUP BY d.drug, e.event
),
total AS (
    SELECT count(*) AS reports FROM reports_counted
),
cells AS (
    SELECT t.drug,
           t.event,
           t.reports,
           d.reports - t.reports AS drug_only,
           e.reports - t.reports AS event_only,
           total.reports - d.reports - e.reports + t.reports AS neither,
           total.reports AS total
    FROM together AS t
    JOIN drug_totals AS d USING (drug)
    JOIN event_totals AS e USING (event)
    CROSS JOIN total
),
corrected AS (
    SELECT *,
           reports >= greatest($min_reports, 1) AS enough,
           drug_only = 0 OR event_only = 0 OR neither = 0 AS zero_cell,
           CASE WHEN drug_only = 0 OR event_only = 0 OR neither = 0
                THEN 0.5::DOUBLE ELSE 0::DOUBLE END AS added
    FROM cells
),
logs AS (
    SELECT *,
           ((reports + added) * (neither + added))
               / ((drug_only + added) * (event_only + added)) AS ratio,
           1.959963984540054 * sqrt(
               1 / (reports + added) + 1 / (drug_only + added)
               + 1 / (event_only + added) + 1 / (neither + added)
           ) AS half_width
    FROM corrected
),
pairs AS (
    SELECT drug || ' – ' || event AS pair,
           drug,
           event,
           reports,
           drug_only,
           event_only,
           neither,
           total,
           CASE WHEN enough THEN round(ratio, 2) END AS ror,
           CASE WHEN enough THEN round(exp(ln(ratio) - half_width), 2) END AS ror_low,
           CASE WHEN enough THEN round(exp(ln(ratio) + half_width), 2) END AS ror_high,
           enough AS enough_reports,
           CASE WHEN enough THEN exp(ln(ratio) - half_width) > 1 END AS above_expected,
           enough AND zero_cell AS half_added
    FROM logs
)
SELECT pair, drug, event, reports, drug_only, event_only, neither, total,
       ror, ror_low, ror_high, enough_reports, above_expected, half_added
FROM pairs
WHERE contains(drug, lower(trim(regexp_replace($drug, '\s+', ' ', 'g'))))
  AND contains(event, lower(trim(regexp_replace($event, '\s+', ' ', 'g'))))
  AND (NOT $only_above OR coalesce(above_expected, false))
ORDER BY ror_low DESC NULLS LAST, reports DESC, drug, event
