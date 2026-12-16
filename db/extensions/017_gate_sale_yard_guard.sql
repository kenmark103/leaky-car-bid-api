-- Task 22: a gate pass must always belong to the sale's actual vehicle yard.
CREATE OR REPLACE FUNCTION lb.gate_pass_sale_yard_guard() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
DECLARE actual_yard uuid;
BEGIN
  SELECT li.yard_id INTO actual_yard
    FROM lb.sales s
    JOIN lb.lots l ON l.id = s.lot_id
    JOIN lb.listings li ON li.id = l.listing_id
   WHERE s.id = NEW.sale_id;
  IF actual_yard IS NULL THEN
    RAISE EXCEPTION 'sale % was not found for gate pass', NEW.sale_id USING ERRCODE = 'P0001';
  END IF;
  IF NEW.yard_id <> actual_yard THEN
    RAISE EXCEPTION 'gate pass yard does not match the sale yard' USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS gate_pass_sale_yard_guard ON lb.gate_passes;
CREATE TRIGGER gate_pass_sale_yard_guard BEFORE INSERT ON lb.gate_passes
  FOR EACH ROW EXECUTE FUNCTION lb.gate_pass_sale_yard_guard();

REVOKE ALL ON FUNCTION lb.gate_pass_sale_yard_guard() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION lb.gate_pass_sale_yard_guard() TO leakeybid_backoffice;
