-- Edges of the drug and adverse-event graph (graph tables, draft 0): one fact per row.
--   Drug -HAS_ADVERSE_EVENT-> ADE        from every event mention the text ties to a drug,
--                                        whatever its assertion kind
--   ADE -ASSERTION-> (literal kind)      from every event mention; the kind is in value
-- Every fact carries the text it came from and, when known, the place in it (start included, end
-- excluded, counted from 0). The texts carry no date, so valid_from and valid_to are null.
WITH mentions AS (
    SELECT text_id,
           lower(trim(regexp_replace(event, '\s+', ' ', 'g'))) AS event,
           lower(trim(regexp_replace(coalesce(drug, ''), '\s+', ' ', 'g'))) AS drug,
           lower(trim(assertion)) AS assertion,
           start_offset,
           end_offset
    FROM event_mentions
),
facts AS (
    SELECT 'Drug:' || drug AS source_id,
           'ADE:' || event AS target_id,
           'HAS_ADVERSE_EVENT' AS relationship,
           NULL::VARCHAR AS value,
           text_id,
           start_offset,
           end_offset
    FROM mentions
    WHERE drug <> '' AND event <> ''

    UNION ALL

    SELECT 'ADE:' || event, NULL::VARCHAR, 'ASSERTION', assertion, text_id, start_offset, end_offset
    FROM mentions
    WHERE assertion <> '' AND event <> ''
)
SELECT md5(concat_ws('|', source_id, relationship, coalesce(target_id, ''), coalesce(value, ''),
                     text_id, coalesce(start_offset, -1))) AS edge_id,
       source_id,
       target_id,
       relationship,
       value,
       NULL::DATE AS valid_from,
       NULL::DATE AS valid_to,
       text_id AS evidence_document_id,
       start_offset AS evidence_start,
       max(end_offset) AS evidence_end,
       NULL::DOUBLE AS confidence,
       NULL::VARCHAR AS properties
FROM facts
GROUP BY source_id, target_id, relationship, value, text_id, start_offset
ORDER BY evidence_document_id, source_id, relationship, target_id, value, evidence_start, edge_id
