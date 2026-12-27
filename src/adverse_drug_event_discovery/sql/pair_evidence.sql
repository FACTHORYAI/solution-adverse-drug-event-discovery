-- The texts behind each listed pair, one row per marked place in a text.
--
-- cell 'both'       the reports that tie the drug and the event (a)
-- cell 'drug_only'  the other reports with this drug (b); the drug and the report's events are marked
-- cell 'event_only' the reports with this event and without this drug (c); the event and the
--                   report's drugs are marked
--
-- Each cell holds the first $max_reports reports by text_id; total is how many the cell has, and
-- heading says how many are here and how many there are, as 10/214. drug_only and event_only are kept only for the
-- pairs with a ratio. Counting follows drug_event_pairs.sql: the same ties, reports and names.
--
-- The candidates are numbered within their drug or event and joined by number, so the work grows
-- with the rows kept, not with pairs times reports.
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
event_totals AS (
    SELECT event, count(*) AS reports FROM event_reports GROUP BY event
),
listed AS (
    SELECT p.pair, p.drug, p.event, p.reports, p.drug_only, p.event_only, p.enough_reports,
           e.reports - p.event_only AS with_drug
    FROM pairs AS p
    JOIN event_totals AS e USING (event)
),
numbered_drugs AS (
    SELECT drug, text_id, row_number() OVER (PARTITION BY drug ORDER BY text_id) AS n
    FROM drug_reports
),
numbered_events AS (
    SELECT event, text_id, row_number() OVER (PARTITION BY event ORDER BY text_id) AS n
    FROM event_reports
),
-- at most `reports` of a drug's reports tie the pair, and at most `with_drug` of an event's have
-- the drug: the first that many plus $max_reports hold enough candidates
drug_numbers AS (
    SELECT pair, drug, event, drug_only, unnest(range(1, reports + $max_reports + 1)) AS n
    FROM listed
    WHERE enough_reports
),
event_numbers AS (
    SELECT pair, drug, event, event_only, unnest(range(1, with_drug + $max_reports + 1)) AS n
    FROM listed
    WHERE enough_reports
),
shown AS (
    SELECT l.pair, l.drug, l.event, t.text_id, 'both' AS cell, l.reports AS total
    FROM ties AS t
    JOIN listed AS l USING (drug, event)
    QUALIFY row_number() OVER (PARTITION BY l.pair ORDER BY t.text_id) <= $max_reports

    UNION ALL

    SELECT w.pair, w.drug, w.event, d.text_id, 'drug_only', w.drug_only
    FROM drug_numbers AS w
    JOIN numbered_drugs AS d USING (drug, n)
    ANTI JOIN ties AS t ON t.text_id = d.text_id AND t.drug = w.drug AND t.event = w.event
    QUALIFY row_number() OVER (PARTITION BY w.pair ORDER BY d.text_id) <= $max_reports

    UNION ALL

    SELECT w.pair, w.drug, w.event, e.text_id, 'event_only', w.event_only
    FROM event_numbers AS w
    JOIN numbered_events AS e USING (event, n)
    ANTI JOIN drug_reports AS d ON d.text_id = e.text_id AND d.drug = w.drug
    QUALIFY row_number() OVER (PARTITION BY w.pair ORDER BY e.text_id) <= $max_reports
),
counted AS (
    SELECT *, count(*) OVER (PARTITION BY pair, cell) AS shown
    FROM shown
),
-- the names to mark in each report of each pair
wanted AS (
    SELECT pair, cell, text_id, 'drug' AS side, drug AS name FROM counted
    WHERE cell <> 'event_only'

    UNION ALL

    SELECT pair, cell, text_id, 'event', event FROM counted WHERE cell <> 'drug_only'

    UNION ALL

    SELECT c.pair, c.cell, c.text_id, 'event', t.event
    FROM counted AS c
    JOIN event_reports AS t USING (text_id)
    WHERE c.cell = 'drug_only'

    UNION ALL

    SELECT c.pair, c.cell, c.text_id, 'drug', t.drug
    FROM counted AS c
    JOIN drug_reports AS t USING (text_id)
    WHERE c.cell = 'event_only'
),
headings AS (
    SELECT DISTINCT pair, cell, text_id, total,
           drug || CASE WHEN cell = 'event_only' THEN ' ✗ · ' ELSE ' ✓ · ' END
               || event || CASE WHEN cell = 'drug_only' THEN ' ✗ · ' ELSE ' ✓ · ' END
               || shown || '/' || total AS heading
    FROM counted
),
places AS (
    SELECT text_id,
           'drug' AS side,
           lower(trim(regexp_replace(translate(nfc_normalize(drug), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))) AS name,
           start_offset,
           end_offset,
           'drug' AS kind
    FROM drug_mentions

    UNION ALL

    SELECT text_id,
           'event',
           lower(trim(regexp_replace(translate(nfc_normalize(event), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))),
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
       h.heading,
       h.total,
       w.text_id,
       p.start_offset,
       p.end_offset,
       w.name AS label,
       coalesce(p.kind, w.side) AS kind,
       t.text
FROM wanted AS w
JOIN headings AS h ON h.pair = w.pair AND h.cell = w.cell AND h.text_id = w.text_id
LEFT JOIN places AS p ON p.text_id = w.text_id AND p.side = w.side AND p.name = w.name
LEFT JOIN texts AS t ON t.text_id = w.text_id
ORDER BY w.pair, w.cell, w.text_id, p.start_offset NULLS LAST, p.end_offset NULLS LAST,
         label, kind
