-- The network: one line from a drug to an event for each listed pair reported more often than
-- expected. A line is no proof of a cause. The lines come in the order of their lower limit
-- (ror_low), highest first. A node is ranked by the highest lower limit of its lines; only lines
-- whose two ends are among the first $max_nodes nodes are here, and nodes_total says how many nodes
-- there are in all.
WITH lines AS (
    SELECT 'drug:' || drug AS source_id,
           drug AS source_label,
           'Drug' AS source_type,
           'event:' || event AS target_id,
           event AS target_label,
           'Event' AS target_type,
           reports,
           ror_low
    FROM pairs
    WHERE above_expected
),
ends AS (
    SELECT source_id AS id, ror_low FROM lines
    UNION ALL
    SELECT target_id, ror_low FROM lines
),
nodes AS (
    SELECT id, max(ror_low) AS highest FROM ends GROUP BY id
),
kept AS (
    SELECT id FROM nodes
    QUALIFY row_number() OVER (ORDER BY highest DESC, id) <= $max_nodes
)
SELECT l.*, (SELECT count(*) FROM nodes) AS nodes_total
FROM lines AS l
WHERE l.source_id IN (SELECT id FROM kept) AND l.target_id IN (SELECT id FROM kept)
ORDER BY l.ror_low DESC, l.reports DESC, l.source_id, l.target_id
