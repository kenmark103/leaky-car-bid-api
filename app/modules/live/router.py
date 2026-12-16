from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.api_contracts.public import (
    LiveAuctionSnapshotResponse,
    LiveLotSnapshotResponse,
)
from app.core.deps import TxHandle, app_tx, require_any_permission, require_permission
from app.core.http import PUBLIC_ERROR_RESPONSES, wrap
from app.modules.live import schemas, service

router = APIRouter(tags=["live"])

SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}

CONTROL_READERS = ("bidding.control", "auctions.manage", "lots.manage")


# ---------------------------------------------------------------- public
@router.get("/public/lots/{lot_id}/live", summary="Current live state of a lot (snapshot, no stream)", response_model=LiveLotSnapshotResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_lot_state(lot_id: str, handle: TxHandle = Depends(app_tx)):
    return wrap(await service.lot_snapshot(handle, lot_id))


@router.get("/public/lots/{lot_id}/stream", summary="SSE stream of price, bid count, close time and status")
async def public_lot_stream(lot_id: str, request: Request):
    stream = await service.lot_stream(request, lot_id)  # validates the lot before the response starts
    return StreamingResponse(stream, media_type="text/event-stream", headers=SSE_HEADERS)


@router.get("/public/auctions/{auction_id}/live", summary="Current live state of an auction (snapshot, no stream)", response_model=LiveAuctionSnapshotResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_auction_state(auction_id: str, handle: TxHandle = Depends(app_tx)):
    return wrap(await service.auction_snapshot(handle, auction_id))


@router.get("/public/auctions/{auction_id}/stream", summary="SSE stream of pause/resume and lot closures")
async def public_auction_stream(auction_id: str, request: Request):
    stream = await service.auction_stream(request, auction_id)
    return StreamingResponse(stream, media_type="text/event-stream", headers=SSE_HEADERS)


# ---------------------------------------------------------------- bidder
@router.get("/me/stream", summary="SSE stream of my lots (leading, outbid, won, lost)")
async def my_stream(request: Request):
    stream = await service.my_stream(request)
    return StreamingResponse(stream, media_type="text/event-stream", headers=SSE_HEADERS)


# ---------------------------------------------------------------- admin live control
@router.get("/admin/auctions/{auction_id}/live", summary="Live auction state with incidents (admin)")
async def admin_auction_live(
    auction_id: str,
    handle: TxHandle = Depends(require_any_permission(*CONTROL_READERS)),
):
    return wrap(await service.admin_auction_state(handle, auction_id))


@router.post("/admin/auctions/{auction_id}/open", summary="Open a published auction for bidding")
async def open_auction(
    auction_id: str,
    handle: TxHandle = Depends(require_permission("bidding.control")),
):
    return wrap(await service.open_auction(handle, auction_id))


@router.post("/admin/auctions/{auction_id}/pause", summary="Pause a live auction and record an incident")
async def pause_auction(
    auction_id: str,
    payload: schemas.PauseRequest,
    handle: TxHandle = Depends(require_permission("bidding.control")),
):
    return wrap(await service.pause_auction(handle, auction_id, payload))


@router.post("/admin/auctions/{auction_id}/finish", summary="Finish an auction whose lots are all closed")
async def finish_auction(
    auction_id: str,
    handle: TxHandle = Depends(require_permission("bidding.control")),
):
    return wrap(await service.finish_auction(handle, auction_id))


@router.get("/admin/auctions/{auction_id}/incidents", summary="List incidents for an auction")
async def list_incidents(
    auction_id: str,
    handle: TxHandle = Depends(require_any_permission(*CONTROL_READERS)),
):
    return wrap({"items": await service.list_incidents(handle, auction_id), "next_cursor": None})


@router.get("/admin/incidents/{incident_id}", summary="View an incident and the lots it paused")
async def get_incident(
    incident_id: str,
    handle: TxHandle = Depends(require_any_permission(*CONTROL_READERS)),
):
    return wrap(await service.get_incident(handle, incident_id))


@router.post("/admin/incidents/{incident_id}/resume", summary="Resume paused lots with an approved resume_lots request")
async def resume_auction(
    incident_id: str,
    payload: schemas.ResumeRequest,
    handle: TxHandle = Depends(require_permission("bidding.control")),
):
    return wrap(await service.resume_auction(handle, incident_id, payload))


@router.post("/admin/lots/{lot_id}/close", summary="Close a lot whose time is up (manual)")
async def close_lot(
    lot_id: str,
    handle: TxHandle = Depends(require_permission("bidding.control")),
):
    return wrap(await service.close_lot(handle, lot_id))


@router.get("/admin/lots/{lot_id}/reserve-decision", summary="View the below-reserve decision for a lot")
async def reserve_decision(
    lot_id: str,
    handle: TxHandle = Depends(require_permission("lots.manage")),
):
    return wrap(await service.reserve_decision(handle, lot_id))


@router.post("/admin/lots/{lot_id}/reserve-decision", summary="Record the consignor's accept/decline of a below-reserve bid")
async def decide_reserve(
    lot_id: str,
    payload: schemas.ReserveDecisionRequest,
    handle: TxHandle = Depends(require_permission("lots.manage")),
):
    return wrap(await service.decide_reserve(handle, lot_id, payload))
