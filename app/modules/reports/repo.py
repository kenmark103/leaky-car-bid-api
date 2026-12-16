from sqlalchemy import text


async def overview(conn):
    row = (await conn.execute(text("SELECT (SELECT count(*) FROM lb.auctions) AS auctions, (SELECT count(*) FROM lb.lots) AS lots, (SELECT count(*) FROM lb.sales) AS sales, (SELECT coalesce(sum(amount),0) FROM lb.deposits WHERE status IN ('cleared','applied')) AS deposits_held, (SELECT count(*) FROM lb.refunds WHERE status IN ('initiated','sent')) AS refunds_due"))).mappings().one()
    return dict(row)

async def export_sales(conn) -> list[dict]:
    rows = (await conn.execute(text("SELECT s.id, s.lot_id, s.bidder_id, s.hammer_price, s.total_due, s.status, s.created_at FROM lb.sales s ORDER BY s.created_at, s.id"))).mappings().all()
    return [dict(x) for x in rows]

async def ledger_reconciliation(conn) -> dict:
    row = (await conn.execute(text("SELECT * FROM lb.ledger_reconciliation()"))).mappings().one()
    return dict(row)

