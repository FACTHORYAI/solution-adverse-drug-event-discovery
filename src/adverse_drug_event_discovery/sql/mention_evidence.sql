-- Every event mention with its text and place: the rows behind mention_kinds.
--
-- The label is the event, followed by the drugs the text ties it to. $drug and $event filter as in
-- mention_kinds.sql.
WITH mentions AS (
    SELECT text_id,
           lower(trim(regexp_replace(event, '\s+', ' ', 'g'))) AS event,
           lower(trim(assertion)) AS assertion,
           start_offset,
           end_offset,
           string_agg(
               DISTINCT lower(trim(regexp_replace(drug, '\s+', ' ', 'g'))), ', '
               ORDER BY lower(trim(regexp_replace(drug, '\s+', ' ', 'g')))
           ) FILTER (WHERE trim(drug) <> '') AS drugs
    FROM event_mentions
    WHERE lower(trim(regexp_replace(event, '\s+', ' ', 'g'))) <> ''
    GROUP BY ALL
    HAVING bool_or(contains(
               lower(trim(regexp_replace(coalesce(drug, ''), '\s+', ' ', 'g'))),
               lower(trim(regexp_replace($drug, '\s+', ' ', 'g')))))
       AND bool_or(contains(
               lower(trim(regexp_replace(event, '\s+', ' ', 'g'))),
               lower(trim(regexp_replace($event, '\s+', ' ', 'g')))))
)
SELECT m.assertion,
       m.text_id,
       m.start_offset,
       m.end_offset,
       m.event || coalesce(' – ' || m.drugs, '') AS label,
       r.text
FROM mentions AS m
LEFT JOIN reports AS r ON r.text_id = m.text_id
ORDER BY m.assertion, m.text_id, m.start_offset NULLS LAST, m.end_offset NULLS LAST, label,
         r.text NULLS LAST
