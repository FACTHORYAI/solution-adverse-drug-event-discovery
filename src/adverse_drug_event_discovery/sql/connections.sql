-- The network: one line from a drug to an event for each listed pair reported more often than
-- expected (the lower end of its 95 % interval is above 1). A line is no proof of a cause.
SELECT 'drug:' || drug AS source_id,
       drug AS source_label,
       'Drug' AS source_type,
       'event:' || event AS target_id,
       event AS target_label,
       'Event' AS target_type,
       'reported with' AS relationship,
       reports
FROM pairs
WHERE above_expected
ORDER BY source_id, target_id
