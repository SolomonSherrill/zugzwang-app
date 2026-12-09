-- STATS-1: the owner's totals (server/README.md "Active installs"): per period, the installs counted in it, newest first,
-- days (the last 90), then ISO weeks (the last 53), then months (the last 36), each with its split by platform and
-- version. A day's row counts each active install once that day, a week's once that week, a month's once that month
-- (each app sends its marker on its first update check of the period, by its own calendar). Installs with the count
-- switched off, dev builds and betas before 0.1.0-beta.33 are not in it.
WITH totals AS (
  SELECT
    CASE WHEN period LIKE '%-W%' THEN 'week' WHEN length(period) = 7 THEN 'month' ELSE 'day' END AS kind,
    period,
    SUM(count) AS installs,
    GROUP_CONCAT(platform || ' ' || version || ' ' || count, '; ') AS by_platform_and_version
  FROM install_counts
  GROUP BY period
),
ranked AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY kind ORDER BY period DESC) AS n FROM totals
)
SELECT kind, period, installs, by_platform_and_version
FROM ranked
WHERE n <= CASE kind WHEN 'day' THEN 90 WHEN 'week' THEN 53 ELSE 36 END
ORDER BY CASE kind WHEN 'day' THEN 1 WHEN 'week' THEN 2 ELSE 3 END, period DESC;
