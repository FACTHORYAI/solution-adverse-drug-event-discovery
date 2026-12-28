-- Drug-event pairs with their reporting odds ratio (ROR) and its 95 % confidence interval.
--
-- A tie is one text tying one drug to one event, in a mention of a counted kind:
--   experienced             always counted
--   experienced_drug_unsure the event happened, the drug is only suspected: counted unless
--                           $include_drug_unsure is off
--   unclear_if_happened, feared_or_asked, conditional
--                           counted only when $include_uncertain is on
--   denied                  never counted
-- A text counts once for each pair of drug and event it ties. An event tied to no drug is in no
-- tie, and drugs and events of one text are never crossed. The 2x2 table counts ties, so that how
-- the ties are spread over texts changes nothing:
--
--   reports          = a   ties of this drug and this event: the texts that tie the pair
--   drug_other_event = b   ties of this drug with another event
--   event_other_drug = c   ties of this event with another drug
--   other_pairs      = d   all other ties;  all_pairs = a + b + c + d
--
--   ROR = (a * d) / (b * c)
--   95 % confidence interval = exp( ln(ROR) -/+ 1.959963984540054 * sqrt(1/a + 1/b + 1/c + 1/d) )
--
-- The interval takes the ties as independent; ties from one text are not quite that.
--
-- When b, c or d is 0, 0.5 is added to all four (Haldane-Anscombe) and half_added says so. A pair
-- with fewer than $min_reports reports (a) gets no ratio. Within 0.995 to 1.005 the lower limit has
-- three decimals, rounded away from 1, so that it reads above 1 exactly when above_expected is true.
-- Other values are rounded to two decimals as floor(x * 100 + 0.5) / 100, the same on any machine.
--
-- Names are compared in every query as: no zero-width characters, NFC, every dash a hyphen, every
-- run of white space one space, trimmed, lower-cased. Rows without a text_id are left out.
WITH noted AS (
    SELECT text_id,
           lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace(event, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))) AS event,
           lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace(coalesce(drug, ''), '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))) AS drug,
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
all_ties AS (
    SELECT count(*) AS n FROM ties
),
drug_totals AS (
    SELECT drug, count(*) AS n FROM ties GROUP BY drug
),
event_totals AS (
    SELECT event, count(*) AS n FROM ties GROUP BY event
),
tied AS (
    SELECT drug, event, count(*) AS reports FROM ties GROUP BY drug, event
),
cells AS (
    SELECT t.drug,
           t.event,
           t.reports,
           d.n - t.reports AS drug_other_event,
           e.n - t.reports AS event_other_drug,
           a.n - d.n - e.n + t.reports AS other_pairs,
           a.n AS all_pairs
    FROM tied AS t
    JOIN drug_totals AS d USING (drug)
    JOIN event_totals AS e USING (event)
    CROSS JOIN all_ties AS a
),
corrected AS (
    SELECT *,
           reports >= greatest($min_reports, 1) AS enough,
           drug_other_event = 0 OR event_other_drug = 0 OR other_pairs = 0 AS zero_cell,
           CASE WHEN drug_other_event = 0 OR event_other_drug = 0 OR other_pairs = 0
                THEN 0.5::DOUBLE ELSE 0::DOUBLE END AS added
    FROM cells
),
logs AS (
    SELECT *,
           ((reports + added) * (other_pairs + added))
               / ((drug_other_event + added) * (event_other_drug + added)) AS ratio,
           1.959963984540054 * sqrt(
               1 / (reports + added) + 1 / (drug_other_event + added)
               + 1 / (event_other_drug + added) + 1 / (other_pairs + added)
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
           drug_other_event,
           event_other_drug,
           other_pairs,
           all_pairs,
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
           enough AND zero_cell AS half_added
    FROM bounds
)
SELECT pair, drug, event, reports, drug_other_event, event_other_drug, other_pairs, all_pairs,
       ror, ror_low, ror_high, enough_reports, above_expected, half_added
FROM pairs
WHERE contains(drug, lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace($drug, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))))
  AND contains(event, lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace($event, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))))
  AND (NOT $only_above OR coalesce(above_expected, false))
ORDER BY ror_low DESC NULLS LAST, reports DESC, drug, event
