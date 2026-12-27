-- How the event mentions divide over the kinds, and which kinds the ratios count.
--
-- It counts mentions and texts, not the reports of a pair: every kind is here, the denied ones too,
-- tied to a drug or not. One mention is one event at one place in one text; an event the text ties
-- to two drugs is still one mention. $drug keeps the mentions tied to a drug whose name contains
-- the text (for a denied event, the drug the denial is about), $event those whose event does.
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
    SELECT text_id, event, assertion, start_offset, end_offset
    FROM noted
    WHERE event <> ''
    GROUP BY ALL
    HAVING bool_or(contains(drug, lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace($drug, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g')))))
       AND bool_or(contains(event, lower(trim(regexp_replace(translate(nfc_normalize(regexp_replace($event, '[\x{ad}\x{200b}-\x{200d}\x{2060}\x{feff}]', '', 'g')), '‐‑‒–—―−', '-------'), '[\t\n\x0b\f\r\x{85}\p{Z}]+', ' ', 'g')))))
)
SELECT assertion AS how_reported,
       count(*) AS mentions,
       count(DISTINCT text_id) AS texts,
       CASE assertion
           WHEN 'experienced' THEN true
           WHEN 'experienced_drug_unsure' THEN $include_drug_unsure
           WHEN 'unclear_if_happened' THEN $include_uncertain
           WHEN 'feared_or_asked' THEN $include_uncertain
           WHEN 'conditional' THEN $include_uncertain
           ELSE false
       END AS counted
FROM mentions
GROUP BY assertion
ORDER BY CASE assertion
             WHEN 'experienced' THEN 1
             WHEN 'experienced_drug_unsure' THEN 2
             WHEN 'unclear_if_happened' THEN 3
             WHEN 'feared_or_asked' THEN 4
             WHEN 'conditional' THEN 5
             WHEN 'denied' THEN 6
             ELSE 7
         END,
         assertion
