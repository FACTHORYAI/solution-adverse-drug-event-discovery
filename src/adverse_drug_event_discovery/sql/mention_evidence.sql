-- Every event mention with its text and place: the rows behind mention_kinds.
--
-- One row is one mention, of any kind: the number of rows is not the number of reports of a pair.
-- The label is the event, followed by the drugs the text ties it to. $drug and $event filter as in
-- mention_kinds.sql.
WITH noted AS (
    SELECT text_id,
           lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace(event, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))) AS event,
           lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace(coalesce(drug, ''), '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))) AS drug,
           lower(trim(regexp_replace(coalesce(assertion, ''), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))) AS assertion,
           start_offset,
           end_offset
    FROM event_mentions
    WHERE text_id IS NOT NULL
),
mentions AS (
    SELECT text_id, event, assertion, start_offset, end_offset,
           string_agg(DISTINCT drug, ', ' ORDER BY drug) FILTER (WHERE drug <> '') AS drugs
    FROM noted
    WHERE event <> ''
    GROUP BY text_id, event, assertion, start_offset, end_offset
    HAVING bool_or(contains(drug, lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace($drug, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g')))))
       AND bool_or(contains(event, lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace($event, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g')))))
),
texts AS (
    SELECT text_id, min(text) AS text FROM reports WHERE text_id IS NOT NULL GROUP BY text_id
)
SELECT m.assertion AS how_reported,
       m.text_id,
       m.start_offset,
       m.end_offset,
       m.event || coalesce(' – ' || m.drugs, '') AS label,
       t.text
FROM mentions AS m
LEFT JOIN texts AS t ON t.text_id = m.text_id
ORDER BY how_reported, m.text_id, m.start_offset NULLS LAST, m.end_offset NULLS LAST, label
