-- Task 20: make overdue settlement state explicit without performing a
-- destructive default or re-auction. Those actions require a separate,
-- approved staff decision and must not be inferred by a scheduler.
CREATE OR REPLACE FUNCTION lb.mark_overdue_sale_instalments()
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, lb, public
AS $$
DECLARE changed integer;
BEGIN
  UPDATE lb.sale_instalments
     SET status = 'overdue'
   WHERE status = 'open'
     AND due_at <= clock_timestamp()
     AND lb.instalment_paid(id) < amount_due;
  GET DIAGNOSTICS changed = ROW_COUNT;
  RETURN changed;
END $$;

REVOKE ALL ON FUNCTION lb.mark_overdue_sale_instalments() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION lb.mark_overdue_sale_instalments() TO leakeybid_worker;

COMMENT ON FUNCTION lb.mark_overdue_sale_instalments() IS
  'Marks unpaid due instalments overdue; default, forfeiture, and re-auction remain approval-controlled.';
