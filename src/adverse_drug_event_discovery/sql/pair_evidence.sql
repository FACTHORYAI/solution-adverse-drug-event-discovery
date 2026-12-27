-- The texts behind each listed pair, one row per marked place, for the ties of its 2x2 table.
--
-- cell 'both'        the ties of this drug and this event (a)
-- cell 'drug_other'  ties of this drug with another event (b)
-- cell 'event_other' ties of this event with another drug (c)
--
-- Each row belongs to one tie of one text: its drug and its event are marked, and heading names
-- them, as 'lisinopril – nausea · 10/31', the ties shown and all in the cell. Each cell holds the
-- first $max_reports ties by text_id; total is how many the cell has. drug_other and event_other are
-- kept only for the pairs with a ratio. report is the text_id, with (2), (3) where one text has
-- more than one tie behind the pair. Counting follows drug_event_pairs.sql.
--
-- The candidates are numbered within their drug or event and joined by number, so the work grows
-- with the rows kept, not with pairs times ties.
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
listed AS (
    SELECT pair, drug, event, reports, drug_other_event, event_other_drug, enough_reports
    FROM pairs
),
numbered_drugs AS (
    SELECT drug, text_id, event,
           row_number() OVER (PARTITION BY drug ORDER BY text_id, event) AS n
    FROM ties
),
numbered_events AS (
    SELECT event, text_id, drug,
           row_number() OVER (PARTITION BY event ORDER BY text_id, drug) AS n
    FROM ties
),
-- a of a drug's ties are of the pair, and a of an event's: the first a + $max_reports hold enough
drug_numbers AS (
    SELECT pair, drug, event, drug_other_event, unnest(range(1, reports + $max_reports + 1)) AS n
    FROM listed
    WHERE enough_reports
),
event_numbers AS (
    SELECT pair, drug, event, event_other_drug, unnest(range(1, reports + $max_reports + 1)) AS n
    FROM listed
    WHERE enough_reports
),
shown AS (
    SELECT l.pair, 'both' AS cell, l.reports AS total, t.text_id,
           t.drug AS tie_drug, t.event AS tie_event
    FROM ties AS t
    JOIN listed AS l USING (drug, event)
    QUALIFY row_number() OVER (PARTITION BY l.pair ORDER BY t.text_id) <= $max_reports

    UNION ALL

    SELECT w.pair, 'drug_other', w.drug_other_event, d.text_id, d.drug, d.event
    FROM drug_numbers AS w
    JOIN numbered_drugs AS d USING (drug, n)
    WHERE d.event <> w.event
    QUALIFY row_number() OVER (PARTITION BY w.pair ORDER BY d.text_id, d.event) <= $max_reports

    UNION ALL

    SELECT w.pair, 'event_other', w.event_other_drug, e.text_id, e.drug, e.event
    FROM event_numbers AS w
    JOIN numbered_events AS e USING (event, n)
    WHERE e.drug <> w.drug
    QUALIFY row_number() OVER (PARTITION BY w.pair ORDER BY e.text_id, e.drug) <= $max_reports
),
counted AS (
    SELECT *,
           count(*) OVER (PARTITION BY pair, cell) AS shown,
           row_number() OVER (PARTITION BY pair, text_id ORDER BY cell, tie_drug, tie_event) AS in_text
    FROM shown
),
ties_shown AS (
    SELECT pair, cell, total, text_id, tie_drug, tie_event,
           CASE WHEN in_text = 1 THEN text_id ELSE text_id || ' (' || in_text || ')' END AS report,
           tie_drug || ' – ' || tie_event || ' · ' || shown || '/' || total AS heading
    FROM counted
),
-- the two names to mark for each tie
wanted AS (
    SELECT pair, cell, heading, total, report, text_id, 'drug' AS side, tie_drug AS name
    FROM ties_shown

    UNION ALL

    SELECT pair, cell, heading, total, report, text_id, 'event', tie_event
    FROM ties_shown
),
places AS (
    SELECT text_id,
           'drug' AS side,
           lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace(drug, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))) AS name,
           start_offset,
           end_offset,
           'drug' AS kind
    FROM drug_mentions

    UNION ALL

    SELECT text_id,
           'event',
           lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace(event, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))),
           start_offset,
           end_offset,
           lower(trim(regexp_replace(coalesce(assertion, ''), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g')))
    FROM event_mentions
),
texts AS (
    SELECT text_id, min(text) AS text FROM reports WHERE text_id IS NOT NULL GROUP BY text_id
)
SELECT DISTINCT
       w.pair,
       w.cell,
       w.heading,
       w.total,
       w.report,
       p.start_offset,
       p.end_offset,
       w.name AS label,
       CASE WHEN w.side = 'drug' THEN 'drug:' || w.cell ELSE coalesce(p.kind, 'event') END AS kind,
       t.text
FROM wanted AS w
LEFT JOIN places AS p ON p.text_id = w.text_id AND p.side = w.side AND p.name = w.name
LEFT JOIN texts AS t ON t.text_id = w.text_id
ORDER BY w.pair, w.cell, w.report, p.start_offset NULLS LAST, p.end_offset NULLS LAST,
         label, kind
