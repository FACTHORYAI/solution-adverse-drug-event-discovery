-- The reports behind each listed pair, one row per marked place in a text.
--
-- cell 'both'       the reports with the drug and the event (the pair's `reports` count)
-- cell 'drug_only'  with the drug, without the event; the drug and the report's events are marked
-- cell 'event_only' with the event, without the drug; the event and the report's drugs are marked
--
-- 'both' holds every report of every listed pair. The other two are kept only for the pairs with a
-- ratio (enough_reports), and hold the first $max_reports reports by text_id, so that the table stays
-- small; the counts themselves are complete, in `pairs`, and counted_reports holds every report.
-- Counting follows drug_event_pairs.sql: the same kinds of mention, the same reports, the same names.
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
sides AS (
    SELECT p.pair, p.drug, p.event, p.enough_reports, d.text_id,
           true AS has_drug, false AS has_event
    FROM pairs AS p
    JOIN report_drugs AS d ON d.drug = p.drug

    UNION ALL

    SELECT p.pair, p.drug, p.event, p.enough_reports, e.text_id, false, true
    FROM pairs AS p
    JOIN report_events AS e ON e.event = p.event
),
cells AS (
    SELECT pair,
           drug,
           event,
           enough_reports,
           text_id,
           CASE
               WHEN bool_or(has_drug) AND bool_or(has_event) THEN 'both'
               WHEN bool_or(has_drug) THEN 'drug_only'
               ELSE 'event_only'
           END AS cell
    FROM sides
    GROUP BY pair, drug, event, enough_reports, text_id
),
shown AS (
    SELECT pair, drug, event, text_id, cell
    FROM cells
    QUALIFY cell = 'both'
        OR (enough_reports
            AND row_number() OVER (PARTITION BY pair, cell ORDER BY text_id) <= $max_reports)
),
-- the names to mark in each report of each pair
wanted AS (
    SELECT pair, cell, text_id, 'drug' AS side, drug AS name FROM shown WHERE cell <> 'event_only'

    UNION ALL

    SELECT pair, cell, text_id, 'event', event FROM shown WHERE cell <> 'drug_only'

    UNION ALL

    SELECT s.pair, s.cell, s.text_id, 'event', e.event
    FROM shown AS s
    JOIN report_events AS e USING (text_id)
    WHERE s.cell = 'drug_only'

    UNION ALL

    SELECT s.pair, s.cell, s.text_id, 'drug', d.drug
    FROM shown AS s
    JOIN report_drugs AS d USING (text_id)
    WHERE s.cell = 'event_only'
),
places AS (
    SELECT text_id,
           'drug' AS side,
           lower(trim(regexp_replace(drug, '\s+', ' ', 'g'))) AS name,
           start_offset,
           end_offset,
           'drug' AS kind
    FROM drug_mentions

    UNION ALL

    SELECT text_id,
           'event',
           lower(trim(regexp_replace(event, '\s+', ' ', 'g'))),
           start_offset,
           end_offset,
           lower(trim(assertion))
    FROM event_mentions
)
SELECT DISTINCT
       w.pair,
       w.cell,
       w.text_id,
       p.start_offset,
       p.end_offset,
       w.name AS label,
       coalesce(p.kind, w.side) AS kind,
       r.text
FROM wanted AS w
LEFT JOIN places AS p ON p.text_id = w.text_id AND p.side = w.side AND p.name = w.name
LEFT JOIN reports AS r ON r.text_id = w.text_id
ORDER BY w.pair, w.cell, w.text_id, p.start_offset NULLS LAST, p.end_offset NULLS LAST,
         label, kind, r.text NULLS LAST
