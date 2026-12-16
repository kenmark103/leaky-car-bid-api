from sqlalchemy import text

from app.core.deps import TxHandle

SALE_COLS = "s.id, s.lot_id, s.bidder_id, s.hammer_price, s.premium_rate, s.premium_amount, s.vat_rate, s.vat_amount, s.total_due, s.status, s.paid_in_full_at, s.collector_name, s.collector_id_last4, s.created_at, coalesce((SELECT sum(f.amount) FROM lb.fund_allocations f JOIN lb.sale_instalments si ON si.id = f.instalment_id WHERE si.sale_id = s.id AND f.amount > 0), 0) AS amount_paid, lb.sale_outstanding(s.id) AS amount_outstanding"
INST_COLS = "i.id, i.sale_id, i.kind, i.amount_due, i.due_at, i.status, i.paid_at"

async def list_sales(handle: TxHandle, bidder_id: str) -> list[dict]:
    rows = (await handle.conn.execute(text(f"SELECT {SALE_COLS} FROM lb.sales s WHERE s.bidder_id = CAST(:bidder AS uuid) ORDER BY s.created_at DESC, s.id"), {"bidder": bidder_id})).mappings().all()
    result = []
    for row in rows:
        item = dict(row)
        item["instalments"] = [dict(x) for x in (await handle.conn.execute(text(f"SELECT {INST_COLS} FROM lb.sale_instalments i WHERE i.sale_id = CAST(:sale AS uuid) ORDER BY i.kind"), {"sale": str(row["id"])})).mappings().all()]
        result.append(item)
    return result

async def get_sale(handle: TxHandle, sale_id: str, bidder_id: str | None = None) -> dict | None:
    where = "s.id = CAST(:id AS uuid)"
    params = {"id": sale_id}
    if bidder_id:
        where += " AND s.bidder_id = CAST(:bidder AS uuid)"
        params["bidder"] = bidder_id
    row = (await handle.conn.execute(text(f"SELECT {SALE_COLS} FROM lb.sales s WHERE {where}"), params)).mappings().first()
    if not row: return None
    item = dict(row)
    item["instalments"] = [dict(x) for x in (await handle.conn.execute(text(f"SELECT {INST_COLS} FROM lb.sale_instalments i WHERE i.sale_id = CAST(:sale AS uuid) ORDER BY i.kind"), {"sale": sale_id})).mappings().all()]
    return item

async def list_all_sales(handle: TxHandle) -> list[dict]:
    rows = (await handle.conn.execute(text(f"SELECT {SALE_COLS} FROM lb.sales s ORDER BY s.created_at DESC, s.id"))).mappings().all()
    return [dict(r) for r in rows]

async def create_payment_intent(handle: TxHandle, bidder_id: str, sale_id: str, instalment_id: str, method: str, key: str, msisdn: str | None) -> dict:
    row = (await handle.conn.execute(text("SELECT payment_intent_id, reference, amount, replayed FROM lb.api_create_sale_payment_intent(CAST(:bidder AS uuid), CAST(:sale AS uuid), CAST(:instalment AS uuid), :method, :key, :msisdn)"), {"bidder": bidder_id, "sale": sale_id, "instalment": instalment_id, "method": method, "key": key, "msisdn": msisdn})).mappings().one()
    return {"payment_intent_id": str(row["payment_intent_id"]), "reference": row["reference"], "amount": row["amount"], "replayed": bool(row["replayed"])}

