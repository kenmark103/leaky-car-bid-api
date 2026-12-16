from sqlalchemy import text

from app.core.deps import TxHandle

STATEMENT_COLS = "s.id, s.consignor_id, s.auction_id, s.version, s.status, s.supersedes_id, s.hammer_total, s.commission_total, s.deductions_total, s.net_due, s.payable_now, s.payable_later, s.terms_id, s.prepared_by, s.prepared_at, s.checked_by, s.checked_at, s.sent_by, s.sent_at, s.sent_to, s.sent_cc, s.message, s.created_at, s.updated_at, s.row_version"
LINE_COLS = "l.id, l.statement_id, l.lot_id, l.sale_id, l.outcome, l.hammer, l.commission_rate, l.commission, l.deductions, l.net, l.buyer_paid_in_full, l.note"

async def get(handle: TxHandle, statement_id: str) -> dict | None:
    row = (await handle.conn.execute(text(f"SELECT {STATEMENT_COLS} FROM lb.consignor_statements s WHERE s.id = CAST(:id AS uuid)"), {"id": statement_id})).mappings().first()
    if not row: return None
    out = dict(row)
    out["lines"] = [dict(x) for x in (await handle.conn.execute(text(f"SELECT {LINE_COLS} FROM lb.statement_lines l WHERE l.statement_id = CAST(:id AS uuid) ORDER BY l.id"), {"id": statement_id})).mappings().all()]
    return out

async def list_for_consignor(handle: TxHandle, consignor_id: str) -> list[dict]:
    rows = (await handle.conn.execute(text(f"SELECT {STATEMENT_COLS} FROM lb.consignor_statements s WHERE s.consignor_id = CAST(:id AS uuid) ORDER BY s.created_at DESC, s.id"), {"id": consignor_id})).mappings().all()
    return [dict(x) for x in rows]

async def create_preview(handle: TxHandle, consignor_id: str, auction_id: str, message: str | None) -> str:
    await handle.conn.execute(text("SELECT pg_advisory_xact_lock(hashtext('consignor_statement'), hashtext(:key))"), {"key": f"{consignor_id}:{auction_id}"})
    version = int((await handle.conn.execute(text("SELECT coalesce(max(version), 0) + 1 FROM lb.consignor_statements WHERE consignor_id = CAST(:c AS uuid) AND auction_id = CAST(:a AS uuid)"), {"c": consignor_id, "a": auction_id})).scalar_one())
    rows = (await handle.conn.execute(text("SELECT l.id AS lot_id, s.id AS sale_id, CASE WHEN s.id IS NULL THEN 'not_sold' ELSE 'sold' END AS outcome, coalesce(s.hammer_price,0) AS hammer, coalesce(s.commission_amount,0) + coalesce(s.commission_vat,0) AS commission, greatest(0, coalesce(s.hammer_price,0) - coalesce(s.commission_amount,0) - coalesce(s.commission_vat,0)) AS net, CASE WHEN s.id IS NOT NULL AND lb.sale_outstanding(s.id) = 0 THEN true ELSE false END AS buyer_paid_in_full FROM lb.lots l JOIN lb.listings li ON li.id = l.listing_id LEFT JOIN lb.sales s ON s.lot_id = l.id WHERE li.consignor_id = CAST(:c AS uuid) AND l.auction_id = CAST(:a AS uuid) AND l.status <> 'cancelled' ORDER BY l.sequence, l.id"), {"c": consignor_id, "a": auction_id})).mappings().all()
    hammer = sum((r["hammer"] or 0) for r in rows); commission = sum((r["commission"] or 0) for r in rows); net = sum((r["net"] or 0) for r in rows)
    row = (await handle.conn.execute(text("INSERT INTO lb.consignor_statements (consignor_id, auction_id, version, status, hammer_total, commission_total, deductions_total, net_due, payable_now, payable_later, prepared_by, prepared_at, message) VALUES (CAST(:c AS uuid), CAST(:a AS uuid), :version, 'draft', :hammer, :commission, 0, :net, :net, 0, CAST(:actor AS uuid), clock_timestamp(), :message) RETURNING id"), {"c": consignor_id, "a": auction_id, "version": version, "hammer": hammer, "commission": commission, "net": net, "actor": handle.ctx.actor_id, "message": message})).scalar_one()
    for r in rows:
        await handle.conn.execute(text("INSERT INTO lb.statement_lines (statement_id, lot_id, sale_id, outcome, hammer, commission, deductions, net, buyer_paid_in_full) VALUES (CAST(:statement AS uuid), CAST(:lot AS uuid), CAST(:sale AS uuid), :outcome, :hammer, :commission, 0, :net, :paid)"), {"statement": str(row), "lot": str(r["lot_id"]), "sale": str(r["sale_id"]) if r["sale_id"] else None, "outcome": r["outcome"], "hammer": r["hammer"], "commission": r["commission"], "net": r["net"], "paid": r["buyer_paid_in_full"]})
    return str(row)

async def check(handle: TxHandle, statement_id: str) -> dict | None:
    row = (await handle.conn.execute(text("UPDATE lb.consignor_statements SET status = 'checked', checked_by = CAST(:actor AS uuid), checked_at = clock_timestamp() WHERE id = CAST(:id AS uuid) AND status = 'draft' RETURNING id"), {"id": statement_id, "actor": handle.ctx.actor_id})).scalar()
    return await get(handle, statement_id) if row else None

async def send(handle: TxHandle, statement_id: str, data: dict) -> dict | None:
    row = (await handle.conn.execute(text("UPDATE lb.consignor_statements SET status = 'sent', sent_by = CAST(:actor AS uuid), sent_at = clock_timestamp(), sent_to = coalesce(:to, sent_to), sent_cc = coalesce(:cc, sent_cc), message = coalesce(:message, message) WHERE id = CAST(:id AS uuid) AND status = 'checked' RETURNING id"), {"id": statement_id, "actor": handle.ctx.actor_id, "to": data.get("sent_to"), "cc": data.get("sent_cc"), "message": data.get("message")})).scalar()
    return await get(handle, statement_id) if row else None
