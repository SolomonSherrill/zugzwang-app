-- REPORTS-1: the owner's query (server/README.md "Error reports"): the reports received in the last 90 days, identical ones
-- grouped, newest first: the first and the last day one came, how many came in all, and the report as the app sent it.
SELECT MAX(day) AS last_day, MIN(day) AS first_day, SUM(count) AS reports, body
FROM error_reports
GROUP BY digest
ORDER BY last_day DESC, reports DESC;
