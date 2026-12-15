from sqlalchemy import text
async def overview(conn):
    row = (await conn.execute(text("SELECT (SELECT count(*) FROM lb.auctions) AS auctions, (SELECT count(*) FROM lb.lots) AS lots, (SELECT count(*) FROM lb.sales) AS sales, (SELECT coalesce(sum(amount),0) FROM lb.deposits WHERE status IN ('cleared','applied')) AS deposits_held, (SELECT count(*) FROM lb.refunds WHERE status IN ('initiated','sent')) AS refunds_due"))).mappings().one()
    return dict(row)

