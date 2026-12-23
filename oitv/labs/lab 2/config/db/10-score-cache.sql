\set ON_ERROR_STOP on
-- score depends only on uid and constants; orders_count must remain live.
-- Keep an exact reference implementation for validation and out-of-range users.
CREATE OR REPLACE FUNCTION user_report_uncached(uid int)
RETURNS TABLE (orders_count bigint, score bigint) AS $$
  SELECT (SELECT count(*) FROM orders WHERE user_id = uid),
         (SELECT count(*) FROM generate_series(1, 150000) g WHERE md5(g::text || uid::text) < '1')
$$ LANGUAGE sql STABLE;

CREATE TABLE IF NOT EXISTS user_report_scores (
  user_id int PRIMARY KEY,
  score bigint NOT NULL
);

INSERT INTO user_report_scores (user_id, score)
SELECT u.uid, (SELECT score FROM user_report_uncached(u.uid))
FROM generate_series(1, :users) AS u(uid)
WHERE NOT EXISTS (SELECT 1 FROM user_report_scores s WHERE s.user_id = u.uid);

CREATE OR REPLACE FUNCTION user_report(uid int)
RETURNS TABLE (orders_count bigint, score bigint) AS $$
  SELECT (SELECT count(*) FROM orders WHERE user_id = uid),
         COALESCE((SELECT s.score FROM user_report_scores s WHERE s.user_id = uid),
                  (SELECT count(*) FROM generate_series(1, 150000) g WHERE md5(g::text || uid::text) < '1'))
$$ LANGUAGE sql STABLE;

ANALYZE user_report_scores;
