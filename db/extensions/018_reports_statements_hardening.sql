-- Task 23: immutable sent statements, durable delivery queue, and ledger
-- reconciliation support. PDF rendering/provider delivery remains an external adapter.
CREATE TABLE IF NOT EXISTS lb.statement_delivery_outbox (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  statement_id uuid NOT NULL UNIQUE REFERENCES lb.consignor_statements(id),
  status text NOT NULL CHECK (status IN ('pending', 'sent', 'failed')) DEFAULT 'pending',
  attempts integer NOT NULL DEFAULT 0,
  last_error text,
  queued_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  delivered_at timestamptz
);
REVOKE ALL ON TABLE lb.statement_delivery_outbox FROM PUBLIC;
GRANT SELECT, UPDATE ON TABLE lb.statement_delivery_outbox TO leakeybid_worker, leakeybid_backoffice;

CREATE OR REPLACE FUNCTION lb.guard_sent_statement() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
BEGIN
  IF OLD.status = 'sent' AND (
    NEW.consignor_id IS DISTINCT FROM OLD.consignor_id OR NEW.auction_id IS DISTINCT FROM OLD.auction_id
    OR NEW.version IS DISTINCT FROM OLD.version OR NEW.hammer_total IS DISTINCT FROM OLD.hammer_total
    OR NEW.commission_total IS DISTINCT FROM OLD.commission_total OR NEW.deductions_total IS DISTINCT FROM OLD.deductions_total
    OR NEW.net_due IS DISTINCT FROM OLD.net_due OR NEW.payable_now IS DISTINCT FROM OLD.payable_now
    OR NEW.payable_later IS DISTINCT FROM OLD.payable_later OR NEW.pdf_document_id IS DISTINCT FROM OLD.pdf_document_id
    OR NEW.status IS DISTINCT FROM OLD.status
  ) THEN RAISE EXCEPTION 'a sent statement is immutable; create a new version' USING ERRCODE = 'P0001'; END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS guard_sent_statement ON lb.consignor_statements;
CREATE TRIGGER guard_sent_statement BEFORE UPDATE ON lb.consignor_statements FOR EACH ROW EXECUTE FUNCTION lb.guard_sent_statement();

CREATE OR REPLACE FUNCTION lb.enqueue_statement_delivery() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
BEGIN
  IF NEW.status = 'sent' AND (TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM 'sent') THEN
    INSERT INTO lb.statement_delivery_outbox (statement_id) VALUES (NEW.id) ON CONFLICT DO NOTHING;
  END IF;
  RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS statement_delivery_outbox ON lb.consignor_statements;
CREATE TRIGGER statement_delivery_outbox AFTER INSERT OR UPDATE ON lb.consignor_statements FOR EACH ROW EXECUTE FUNCTION lb.enqueue_statement_delivery();

CREATE OR REPLACE FUNCTION lb.ledger_reconciliation() RETURNS TABLE (
  ledger_debits numeric, ledger_credits numeric, payment_received numeric,
  payment_reversed numeric, sale_total_due numeric, sale_outstanding numeric
) LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
  SELECT coalesce(sum(e.debit), 0), coalesce(sum(e.credit), 0),
         coalesce((SELECT sum(amount) FROM lb.payments), 0),
         coalesce((SELECT sum(amount) FROM lb.payment_reversals), 0),
         coalesce((SELECT sum(total_due) FROM lb.sales WHERE status <> 'cancelled'), 0),
         coalesce((SELECT sum(lb.sale_outstanding(id)) FROM lb.sales WHERE status <> 'cancelled'), 0)
    FROM lb.ledger_entries e
$$;
REVOKE ALL ON FUNCTION lb.ledger_reconciliation() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION lb.ledger_reconciliation() TO leakeybid_reporting;
