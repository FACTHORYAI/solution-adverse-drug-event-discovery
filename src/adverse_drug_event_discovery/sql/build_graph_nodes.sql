-- Nodes of the drug and adverse-event graph (graph tables, draft 0).
-- node_id = node_type || ':' || key, stable across runs. key is the name as every query compares it
-- (see drug_event_pairs.sql); label is a name as written. A drug or an event is one node however
-- many texts name it.
WITH mentions AS (
    SELECT 'Drug' AS node_type, lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace(drug, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))) AS key, trim(regexp_replace(nfc_normalize(regexp_replace(drug, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g')) AS label
    FROM drug_mentions
    WHERE text_id IS NOT NULL

    UNION ALL

    SELECT 'Drug', lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace(drug, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))), trim(regexp_replace(nfc_normalize(regexp_replace(drug, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))
    FROM event_mentions
    WHERE text_id IS NOT NULL

    UNION ALL

    SELECT 'ADE', lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace(event, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))), trim(regexp_replace(nfc_normalize(regexp_replace(event, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g'))
    FROM event_mentions
    WHERE text_id IS NOT NULL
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
