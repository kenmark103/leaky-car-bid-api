-- API helper functions owned by the schema owner and granted to the pool that needs them.
-- These exist only where the senior schema's column-limited grants make a documented flow impossible.

CREATE OR REPLACE FUNCTION lb.api_consume_approval(p_id uuid, p_type text, p_subject uuid)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, lb, public AS $$
BEGIN
  PERFORM lb.consume_approval(p_id, p_type, p_subject, NULL);
END $$;

GRANT EXECUTE ON FUNCTION lb.api_consume_approval(uuid, text, uuid) TO leakeybid_backoffice;
