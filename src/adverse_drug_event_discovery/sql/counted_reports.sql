-- The reports the pairs are counted from: each text that ties a drug to an event in a mention of a
-- counted kind, with the pairs it ties (each counts once) and the text. Counting follows
-- drug_event_pairs.sql.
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
items AS (
    SELECT text_id,
           list(drug || ' – ' || event ORDER BY drug, event) AS pairs
    FROM ties
    GROUP BY text_id
),
texts AS (
    SELECT text_id, min(text) AS text FROM reports WHERE text_id IS NOT NULL GROUP BY text_id
)
SELECT i.text_id, i.pairs, t.text
FROM items AS i
LEFT JOIN texts AS t ON t.text_id = i.text_id
ORDER BY i.text_id
