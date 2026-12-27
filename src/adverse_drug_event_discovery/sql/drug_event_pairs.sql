-- Drug-event pairs with their reporting odds ratio (ROR) and its 95 % confidence interval.
--
-- A tie is a text that ties this drug to this event, in a mention of a counted kind:
--   experienced             always counted
--   experienced_drug_unsure the event happened, the drug is only suspected: counted unless
--                           $include_drug_unsure is off
--   unclear_if_happened, feared_or_asked, conditional
--                           counted only when $include_uncertain is on
--   denied                  never counted
-- An event the text ties to no drug is in no tie, and drugs and events of one text are never
-- crossed. One report is one text_id; the reports of the 2x2 table are those with a tie.
--
--   reports     = a   reports that tie the drug and the event
--   drug_only   = b   the other reports with this drug
--   event_only  = c   the reports with this event and without this drug
--   neither     = d   the rest;  total = a + b + c + d
--
-- A report that has the drug and the event, each tied to something else, is in b.
--
--   ROR = (a * d) / (b * c)
--   95 % confidence interval = exp( ln(ROR) -/+ 1.959963984540054 * sqrt(1/a + 1/b + 1/c + 1/d) )
--
-- When b, c or d is 0, 0.5 is added to all four (Haldane-Anscombe) and half_added says so. A pair
-- with fewer than $min_reports reports (a) gets no ratio. Within 0.995 to 1.005 the lower end has
-- three decimals, rounded away from 1, so that it reads above 1 exactly when above_expected is true.
-- Other values are rounded to two decimals as floor(x * 100 + 0.5) / 100, the same on any machine.
--
-- Names are compared in every query as: NFC, every dash a hyphen, every run of white space one
-- space, trimmed, lower-cased. Rows without a text_id are left out.
WITH noted AS (
    SELECT text_id,
           lower(trim(regexp_replace(translate(nfc_normalize(event), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))) AS event,
           lower(trim(regexp_replace(translate(nfc_normalize(coalesce(drug, '')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))) AS drug,
           lower(trim(regexp_replace(coalesce(assertion, ''), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))) AS assertion
    FROM event_mentions
    WHERE text_id IS NOT NULL
),
ties AS (
    SELECT DISTINCT text_id, drug, event
    FROM noted
    WHERE drug <> '' AND event <> '' AND CASE assertion
        WHEN 'experienced' THEN true
        WHEN 'experienced_drug_unsure' THEN $include_drug_unsure
        WHEN 'unclear_if_happened' THEN $include_uncertain
        WHEN 'feared_or_asked' THEN $include_uncertain
        WHEN 'conditional' THEN $include_uncertain
        ELSE false
    END
),
drug_reports AS (
    SELECT DISTINCT text_id, drug FROM ties
),
event_reports AS (
    SELECT DISTINCT text_id, event FROM ties
),
total AS (
    SELECT count(DISTINCT text_id) AS reports FROM ties
),
drug_totals AS (
    SELECT drug, count(*) AS reports FROM drug_reports GROUP BY drug
),
event_totals AS (
    SELECT event, count(*) AS reports FROM event_reports GROUP BY event
),
tied AS (
    SELECT drug, event, count(*) AS reports FROM ties GROUP BY drug, event
),
-- the reports with both the drug and the event, tied to each other or not
named AS (
    SELECT d.drug, e.event, count(*) AS reports
    FROM drug_reports AS d
    JOIN event_reports AS e USING (text_id)
    GROUP BY d.drug, e.event
),
cells AS (
    SELECT t.drug,
           t.event,
           t.reports,
           d.reports - t.reports AS drug_only,
           e.reports - n.reports AS event_only,
           total.reports - d.reports - (e.reports - n.reports) AS neither,
           total.reports AS total
    FROM tied AS t
    JOIN named AS n USING (drug, event)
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
bounds AS (
    SELECT *, exp(ln(ratio) - half_width) AS low, exp(ln(ratio) + half_width) AS high
    FROM logs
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
           CASE WHEN enough THEN floor(ratio * 100 + 0.5) / 100 END AS ror,
           CASE
               WHEN NOT enough THEN NULL
               WHEN low >= 0.995 AND low < 1.005 AND low > 1 THEN ceil(low * 1000) / 1000
               WHEN low >= 0.995 AND low < 1.005 THEN floor(low * 1000) / 1000
               ELSE floor(low * 100 + 0.5) / 100
           END AS ror_low,
           CASE WHEN enough THEN floor(high * 100 + 0.5) / 100 END AS ror_high,
           enough AS enough_reports,
           CASE WHEN enough THEN low > 1 END AS above_expected,
           CASE WHEN enough THEN zero_cell END AS half_added
    FROM bounds
)
SELECT pair, drug, event, reports, drug_only, event_only, neither, total,
       ror, ror_low, ror_high, enough_reports, above_expected, half_added
FROM pairs
WHERE contains(drug, lower(trim(regexp_replace(translate(nfc_normalize($drug), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))))
  AND contains(event, lower(trim(regexp_replace(translate(nfc_normalize($event), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))))
  AND (NOT $only_above OR coalesce(above_expected, false))
ORDER BY ror_low DESC NULLS LAST, reports DESC, drug, event
