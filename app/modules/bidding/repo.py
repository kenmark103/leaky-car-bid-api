from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams

BID_CONTEXT_SQL = """
SELECT l.id AS lot_id, l.auction_id, l.lot_number, l.status AS lot_status, l.sequence,
       l.opening_bid, l.current_close_at, l.scheduled_close_at, l.high_bid_id, l.high_bidder_id,
       l.bid_count, l.extensions_count,
       h.amount AS high_amount,
       a.name AS auction_name, a.mode AS auction_mode, a.status AS auction_status, a.bidding_opens_at,
       a.anti_snipe_window_s, a.anti_snipe_extension_s,
       b.status AS bidder_status, b.mobile_verified_at,
       EXISTS (
         SELECT 1 FROM lb.deposits d
          WHERE d.bidder_id = b.id AND d.auction_id = l.auction_id AND d.status = 'cleared'
       ) AS has_deposit,
       EXISTS (
         SELECT 1 FROM lb.terms_versions tv
          WHERE tv.status = 'published' AND tv.must_accept_before_bid
            AND tv.effective_from <= current_date
            AND NOT EXISTS (
              SELECT 1 FROM lb.terms_acceptances ta
               WHERE ta.bidder_id = b.id AND ta.terms_version_id = tv.id
            )
       ) AS terms_missing,
       (SELECT ib.increment FROM lb.increment_bands ib
         WHERE ib.settings_version_id = a.settings_version_id
           AND coalesce(h.amount, l.opening_bid) >= ib.from_amount
           AND (ib.to_amount IS NULL OR coalesce(h.amount, l.opening_bid) < ib.to_amount)
         LIMIT 1) AS increment,
       clock_timestamp() AS server_time
  FROM lb.lots l
  JOIN lb.auctions a ON a.id = l.auction_id
  JOIN lb.bidders b ON b.id = CAST(:bidder AS uuid)
  LEFT JOIN LATERAL (SELECT hb.amount FROM lb.bids hb WHERE hb.id = l.high_bid_id) h ON true
 WHERE l.id = CAST(:lot AS uuid)
"""

MY_BIDS_SQL = """
WITH mine AS (
  SELECT b.lot_id,
         max(b.amount) FILTER (WHERE b.status = 'accepted') AS my_amount,
         max(b.seq_no) FILTER (WHERE b.status = 'accepted') AS my_seq_no,
         max(b.id) FILTER (WHERE b.status = 'accepted') AS my_bid_id,
         count(*) AS my_bid_attempts,
         max(b.server_received_at) AS last_bid_at
    FROM lb.bids b
   WHERE b.bidder_id = CAST(:bidder AS uuid)
   GROUP BY b.lot_id
)
SELECT l.id AS lot_id, l.auction_id, a.name AS auction_name, a.status AS auction_status,
       l.lot_number, l.status AS lot_status, l.result AS lot_result, l.opening_bid,
       l.current_close_at, l.closed_at, hb.amount AS high_amount, l.high_bidder_id,
       hbd.bidder_number AS high_bidder_number,
       mine.my_amount, mine.my_seq_no, mine.my_bid_id, mine.my_bid_attempts, mine.last_bid_at,
       s.id AS sale_id, s.status AS sale_status, rd.decision AS reserve_decision
  FROM mine
  JOIN lb.lots l ON l.id = mine.lot_id
  JOIN lb.auctions a ON a.id = l.auction_id
  LEFT JOIN lb.bids hb ON hb.id = l.high_bid_id
  LEFT JOIN lb.bidders hbd ON hbd.id = l.high_bidder_id
  LEFT JOIN lb.sales s ON s.lot_id = l.id AND s.bidder_id = CAST(:bidder AS uuid)
  LEFT JOIN lb.reserve_decisions rd ON rd.lot_id = l.id
 ORDER BY l.current_close_at DESC, l.id
 LIMIT :limit OFFSET :offset
"""

MY_BIDS_COUNT_SQL = """
SELECT count(DISTINCT b.lot_id) FROM lb.bids b WHERE b.bidder_id = CAST(:bidder AS uuid)
"""


async def get_context(handle: TxHandle, lot_id: str, bidder_id: str) -> dict | None:
    row = (
        await handle.conn.execute(text(BID_CONTEXT_SQL), {"lot": lot_id, "bidder": bidder_id})
    ).mappings().first()
    return dict(row) if row else None


async def place_bid(
    handle: TxHandle,
    *,
    lot_id: str,
    bidder_id: str,
    amount,
    key: str,
    client_sent_at,
    ip: str | None,
    user_agent: str | None,
    device_id: str | None,
    fast_bid: bool,
) -> dict:
    row = (
        await handle.conn.execute(
            text(
                "SELECT bid_id, accepted, reason, high_amount, close_at "
                "FROM lb.place_bid(CAST(:lot AS uuid), CAST(:bidder AS uuid), :amount, :key, "
                ":client_sent_at, CAST(NULLIF(:ip, '') AS inet), :user_agent, CAST(:device AS uuid), :fast)"
            ),
            {
                "lot": lot_id,
                "bidder": bidder_id,
                "amount": amount,
                "key": key,
                "client_sent_at": client_sent_at,
                "ip": ip,
                "user_agent": user_agent,
                "device": device_id,
                "fast": fast_bid,
            },
        )
    ).mappings().one()
    return dict(row)


async def get_bid(handle: TxHandle, bid_id: int) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                "SELECT id, lot_id, bidder_id, amount, seq_no, status, reject_reason, "
                "server_received_at, client_sent_at, fast_bid FROM lb.bids WHERE id = :id"
            ),
            {"id": bid_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def list_my_bids(handle: TxHandle, bidder_id: str, page: PageParams) -> dict:
    rows = (
        await handle.conn.execute(
            text(MY_BIDS_SQL),
            {"bidder": bidder_id, "limit": page.limit + 1, "offset": page.offset},
        )
    ).mappings().all()
    total = (await handle.conn.execute(text(MY_BIDS_COUNT_SQL), {"bidder": bidder_id})).scalar()
    from app.core.pagination import paginate

    result = paginate([dict(r) for r in rows], page)
    result["total"] = int(total or 0)
    return result


async def my_bids_for_stream(handle: TxHandle, bidder_id: str, limit: int = 50) -> list[dict]:
    rows = (
        await handle.conn.execute(
            text(MY_BIDS_SQL.replace("LIMIT :limit OFFSET :offset", "LIMIT :limit OFFSET 0")),
            {"bidder": bidder_id, "limit": limit},
        )
    ).mappings().all()
    return [dict(r) for r in rows]
