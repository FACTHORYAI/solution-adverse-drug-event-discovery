-- How the event mentions divide over the assertion kinds, and which kinds are counted.
--
-- One mention is one event at one place in one text; an event the text ties to two drugs is still
-- one mention. $drug and $event keep the mentions whose name contains the text ('' keeps all).
WITH mentions AS (
    SELECT text_id,
           lower(trim(regexp_replace(event, '\s+', ' ', 'g'))) AS event,
           lower(trim(assertion)) AS assertion,
           start_offset,
           end_offset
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
SELECT assertion,
       count(*) AS mentions,
       count(DISTINCT text_id) AS texts,
       CASE assertion
           WHEN 'present' THEN $include_present
           WHEN 'someone_else' THEN $include_someone_else
           WHEN 'possible' THEN $include_possible
           WHEN 'hypothetical' THEN $include_hypothetical
           WHEN 'conditional' THEN $include_conditional
           WHEN 'absent' THEN $include_absent
           ELSE false
       END AS counted
FROM mentions
GROUP BY assertion
ORDER BY CASE assertion
             WHEN 'present' THEN 1
             WHEN 'someone_else' THEN 2
             WHEN 'possible' THEN 3
             WHEN 'hypothetical' THEN 4
             WHEN 'conditional' THEN 5
             WHEN 'absent' THEN 6
             ELSE 7
         END,
         assertion
