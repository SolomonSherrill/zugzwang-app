-- UPDATE-1 D2 (UPDATES.md U18): uptake. Per day (the last 30), the installs that checked on each version and that version's share of
-- the day's checks, newest day first and the most used version first: how fast a release replaces the one before it.
SELECT period AS day, version, SUM(count) AS installs,
  ROUND(100.0 * SUM(count) / (SELECT SUM(t.count) FROM install_counts t WHERE t.period = c.period), 1) AS share_pct
FROM install_counts c
WHERE period IN (SELECT DISTINCT period FROM install_counts WHERE length(period) = 10 ORDER BY period DESC LIMIT 30)
GROUP BY period, version
ORDER BY period DESC, installs DESC;
