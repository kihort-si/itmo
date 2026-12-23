\set ON_ERROR_STOP on
BEGIN;
DO $$
DECLARE
  old_count bigint;
  old_score bigint;
  actual record;
  reference record;
BEGIN
  SELECT orders_count, score INTO old_count, old_score FROM user_report(1);
  INSERT INTO orders(user_id,item,amount,status) VALUES(1,'sku-0',1,'paid');
  SELECT * INTO actual FROM user_report(1);
  SELECT * INTO reference FROM user_report_uncached(1);
  IF actual.orders_count <> old_count + 1
     OR actual.score <> old_score
     OR actual.orders_count <> reference.orders_count
     OR actual.score <> reference.score THEN
    RAISE EXCEPTION 'score cache changed live report semantics';
  END IF;
  RAISE NOTICE 'PASS: orders_count changes after INSERT; score remains equal to reference';
END $$;
ROLLBACK;
