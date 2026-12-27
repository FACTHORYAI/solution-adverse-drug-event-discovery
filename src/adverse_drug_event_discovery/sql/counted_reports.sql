-- The reports the 2x2 tables count: each text with at least one drug-event link of a counted kind,
-- with its drugs, its events and the text. Counting follows drug_event_pairs.sql.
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
reports_counted AS (
    SELECT DISTINCT text_id FROM counted WHERE drug <> '' AND event <> ''
),
items AS (
    SELECT text_id,
           coalesce(list(DISTINCT drug ORDER BY drug) FILTER (WHERE drug <> '' AND event <> ''),
                    []) AS drugs,
           list(DISTINCT event ORDER BY event) FILTER (WHERE event <> '') AS events
    FROM counted SEMI JOIN reports_counted USING (text_id)
    GROUP BY text_id
),
texts AS (
    SELECT text_id, min(text) AS text FROM reports GROUP BY text_id
)
SELECT i.text_id, i.drugs, i.events, t.text
FROM items AS i
LEFT JOIN texts AS t ON t.text_id = i.text_id
ORDER BY i.text_id
