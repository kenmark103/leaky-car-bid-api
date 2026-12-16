from sqlalchemy import text

from app.core.deps import TxHandle

LOT_STREAM_SQL = """
SELECT l.id, l.auction_id, l.lot_number, l.sequence, l.status AS lot_status, l.opening_bid,
       l.current_close_at, l.scheduled_close_at, l.extensions_count, l.bid_count,
       l.result, l.closed_at, hb.amount AS high_amount, hbd.bidder_number AS high_bidder_number,
       a.name AS auction_name, a.status AS auction_status, a.bidding_opens_at,
       a.first_lot_closes_at, li.status AS listing_status, li.discarded_at,
       coalesce((SELECT ib.increment FROM lb.increment_bands ib
                  WHERE ib.settings_version_id = a.settings_version_id
                    AND coalesce(hb.amount, l.opening_bid) >= ib.from_amount
                    AND (ib.to_amount IS NULL OR coalesce(hb.amount, l.opening_bid) < ib.to_amount)
                  LIMIT 1), 0) AS increment,
       clock_timestamp() AS server_time
  FROM lb.lots l
  JOIN lb.auctions a ON a.id = l.auction_id
  JOIN lb.listings li ON li.id = l.listing_id
  LEFT JOIN lb.bids hb ON hb.id = l.high_bid_id
  LEFT JOIN lb.bidders hbd ON hbd.id = l.high_bidder_id
 WHERE l.id = CAST(:id AS uuid)
   AND a.status IN ('published', 'live', 'paused', 'closed')
   AND li.discarded_at IS NULL
"""

AUCTION_STREAM_SQL = """
SELECT a.id, a.name, a.status, a.auction_date, a.bidding_opens_at, a.first_lot_closes_at,
       coalesce((
         SELECT jsonb_agg(jsonb_build_object(
           'id', l.id, 'lot_number', l.lot_number, 'sequence', l.sequence,
           'status', l.status, 'result', l.result, 'opening_bid', l.opening_bid,
           'bid_count', l.bid_count, 'current_close_at', l.current_close_at,
           'high_amount', hb.amount, 'high_bidder_number', hbd.bidder_number) ORDER BY l.sequence)
           FROM lb.lots l LEFT JOIN lb.bids hb ON hb.id = l.high_bid_id
           LEFT JOIN lb.bidders hbd ON hbd.id = l.high_bidder_id
          WHERE l.auction_id = a.id AND l.status NOT IN ('cancelled')
       ), '[]'::jsonb) AS lots,
       clock_timestamp() AS server_time
  FROM lb.auctions a
 WHERE a.id = CAST(:id AS uuid)
   AND a.status IN ('published', 'live', 'paused', 'closed')
"""

INCIDENT_COLS = (
    "i.id, i.auction_id, i.declared_at, i.declared_by, i.reason, i.status, i.planned_restart_at, "
    "i.resumed_at, i.resume_approval_id, i.resolved_at, i.notes, i.created_at, i.row_version"
)

INCILOT_COLS = (
    "il.incident_id, il.lot_id, il.remaining_ms_at_pause, il.outcome, il.outcome_at, il.outcome_by, "
    "l.lot_number, l.status AS lot_status"
)

RESERVE_COLS = (
    "r.id, r.lot_id, r.high_bid_id, r.deadline_at, r.decision, r.accepted_amount, r.consignor_contact, "
    "r.evidence_document_id, r.recorded_by, r.recorded_at, r.next_auction_id, r.created_at, r.row_version"
)


async def get_bidder(handle: TxHandle, bidder_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text("SELECT id, bidder_number, status FROM lb.bidders WHERE id = CAST(:id AS uuid)"),
            {"id": bidder_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def get_lot_stream(handle: TxHandle, lot_id: str) -> dict | None:
    row = (
        await handle.conn.execute(text(LOT_STREAM_SQL), {"id": lot_id})
    ).mappings().first()
    return dict(row) if row else None


async def get_auction_stream(handle: TxHandle, auction_id: str) -> dict | None:
    row = (
        await handle.conn.execute(text(AUCTION_STREAM_SQL), {"id": auction_id})
    ).mappings().first()
    return dict(row) if row else None


async def get_incident(handle: TxHandle, incident_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(f"SELECT {INCIDENT_COLS} FROM lb.incidents i WHERE i.id = CAST(:id AS uuid)"),
            {"id": incident_id},
        )
    ).mappings().first()
    if row is None:
        return None
    out = dict(row)
    lots = (
        await handle.conn.execute(
            text(
                f"SELECT {INCILOT_COLS} FROM lb.incident_lots il "
                "JOIN lb.lots l ON l.id = il.lot_id WHERE il.incident_id = CAST(:id AS uuid) "
                "ORDER BY l.sequence"
            ),
            {"id": incident_id},
        )
    ).mappings().all()
    out["lots"] = [dict(r) for r in lots]
    return out


async def list_incidents(handle: TxHandle, auction_id: str) -> list[dict]:
    rows = (
        await handle.conn.execute(
            text(
                f"SELECT {INCIDENT_COLS} FROM lb.incidents i WHERE i.auction_id = CAST(:id AS uuid) "
                "ORDER BY i.declared_at DESC, i.id"
            ),
            {"id": auction_id},
        )
    ).mappings().all()
    incidents = [dict(r) for r in rows]
    if not incidents:
        return incidents
    lots = (
        await handle.conn.execute(
            text(
                f"SELECT {INCILOT_COLS} FROM lb.incident_lots il "
                "JOIN lb.lots l ON l.id = il.lot_id "
                "WHERE il.incident_id IN (SELECT id FROM lb.incidents WHERE auction_id = CAST(:id AS uuid)) "
                "ORDER BY l.sequence"
            ),
            {"id": auction_id},
        )
    ).mappings().all()
    by_incident: dict[str, list[dict]] = {}
    for row in lots:
        by_incident.setdefault(str(row["incident_id"]), []).append(dict(row))
    for incident in incidents:
        incident["lots"] = by_incident.get(str(incident["id"]), [])
    return incidents


async def get_reserve_decision(handle: TxHandle, lot_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                f"SELECT {RESERVE_COLS}, l.lot_number, l.status AS lot_status, l.result "
                "FROM lb.reserve_decisions r JOIN lb.lots l ON l.id = r.lot_id "
                "WHERE r.lot_id = CAST(:id AS uuid)"
            ),
            {"id": lot_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def pause_auction(handle: TxHandle, auction_id: str, reason: str) -> str:
    return str(
        (
            await handle.conn.execute(
                text("SELECT lb.pause_auction(CAST(:id AS uuid), :reason)"),
                {"id": auction_id, "reason": reason},
            )
        ).scalar_one()
    )


async def resume_auction(handle: TxHandle, incident_id: str, approval_id: str) -> None:
    await handle.conn.execute(
        text("SELECT lb.resume_auction(CAST(:incident AS uuid), CAST(:approval AS uuid))"),
        {"incident": incident_id, "approval": approval_id},
    )


async def decide_reserve(handle: TxHandle, lot_id: str, accept: bool, contact: str, evidence_id: str | None) -> str | None:
    value = (
        await handle.conn.execute(
            text(
                "SELECT lb.decide_reserve(CAST(:lot AS uuid), :accept, :contact, CAST(:evidence AS uuid))"
            ),
            {"lot": lot_id, "accept": accept, "contact": contact, "evidence": evidence_id},
        )
    ).scalar()
    return str(value) if value else None


async def open_auction(handle: TxHandle, auction_id: str) -> str:
    return str(
        (
            await handle.conn.execute(
                text("SELECT lb.api_open_auction(CAST(:id AS uuid))"), {"id": auction_id}
            )
        ).scalar_one()
    )


async def close_lot(handle: TxHandle, lot_id: str) -> str | None:
    value = (
        await handle.conn.execute(
            text("SELECT lb.close_lot(CAST(:id AS uuid))"), {"id": lot_id}
        )
    ).scalar()
    return str(value) if value else None


async def finish_auction(handle: TxHandle, auction_id: str) -> str:
    return str(
        (
            await handle.conn.execute(
                text("SELECT lb.finish_auction(CAST(:id AS uuid))"), {"id": auction_id}
            )
        ).scalar_one()
    )


async def get_lot_result(handle: TxHandle, lot_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                "SELECT l.id, l.auction_id, l.status, l.result, l.closed_at, l.current_close_at, l.bid_count, l.high_bidder_id "
                "FROM lb.lots l WHERE l.id = CAST(:id AS uuid)"
            ),
            {"id": lot_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def get_auction_status(handle: TxHandle, auction_id: str) -> str | None:
    return (
        await handle.conn.execute(
            text("SELECT status FROM lb.auctions WHERE id = CAST(:id AS uuid)"), {"id": auction_id}
        )
    ).scalar()


async def live_events_after(handle: TxHandle, last_event_id: int, scope: str, resource_id: str | None = None) -> list[dict]:
    where = ["event_id > :last"]
    params = {"last": last_event_id}
    if scope == "lot":
        where.append("lot_id = CAST(:resource AS uuid)")
        params["resource"] = resource_id
    elif scope == "auction":
        where.append("auction_id = CAST(:resource AS uuid)")
        params["resource"] = resource_id
    rows = (await handle.conn.execute(text(
        "SELECT event_id, topic, event_type, payload, created_at FROM lb.live_events WHERE "
        + " AND ".join(where) + " ORDER BY event_id LIMIT 500"
    ), params)).mappings().all()
    return [dict(row) for row in rows]


async def latest_live_event_id(handle: TxHandle) -> int:
    return int((await handle.conn.execute(text("SELECT coalesce(max(event_id), 0) FROM lb.live_events"))).scalar_one())
