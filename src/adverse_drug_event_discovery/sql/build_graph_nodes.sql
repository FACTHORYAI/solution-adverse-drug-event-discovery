-- Nodes of the drug and adverse-event graph (graph tables, draft 0).
-- node_id = node_type || ':' || key, stable across runs. key is the name as every query compares it
-- (lower-cased, trimmed, runs of white space as one space); label is a name as written. A drug or
-- an event is one node however many texts name it.
WITH mentions AS (
    SELECT 'Drug' AS node_type,
           lower(trim(regexp_replace(drug, '\s+', ' ', 'g'))) AS key,
           trim(drug) AS label
    FROM drug_mentions

    UNION ALL

    SELECT 'Drug', lower(trim(regexp_replace(drug, '\s+', ' ', 'g'))), trim(drug)
    FROM event_mentions

    UNION ALL

    SELECT 'ADE', lower(trim(regexp_replace(event, '\s+', ' ', 'g'))), trim(event)
    FROM event_mentions
)
SELECT node_type || ':' || key AS node_id,
       node_type,
       key,
       min(label) AS label,
       NULL::VARCHAR AS properties
FROM mentions
WHERE key <> ''
GROUP BY node_type, key
ORDER BY node_id
