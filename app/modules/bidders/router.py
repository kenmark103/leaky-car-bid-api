from fastapi import APIRouter, Depends, Query

from app.api_contracts.bidder import (
    ActionResponse,
    DataRequestListResponse,
    DataRequestResponse,
)
from app.core.deps import (
    TxHandle,
    current_bidder,
    require_any_permission,
    require_permission,
)
from app.core.http import ME_ERROR_RESPONSES, wrap
from app.core.pagination import PageParams, page_params
from app.modules.bidders import schemas, service

router = APIRouter(tags=["bidders"])


@router.post("/me/data-requests", summary="Submit a data request", status_code=201, response_model=DataRequestResponse, responses=ME_ERROR_RESPONSES)
async def create_my_data_request(payload: schemas.DataRequestCreate, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.create_my_data_request(handle, payload))


@router.get("/me/data-requests", summary="List my data requests", response_model=DataRequestListResponse, responses=ME_ERROR_RESPONSES)
async def list_my_data_requests(handle: TxHandle = Depends(current_bidder)):
    return wrap({"items": await service.list_my_data_requests(handle), "next_cursor": None})


@router.get("/admin/bidders", summary="List and search bidders")
async def list_bidders(
    q: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("bidders.manage")),
):
    return wrap(await service.list_bidders(handle, page, q, status))


@router.get("/admin/bidders/{bidder_id}", summary="View a bidder")
async def get_bidder(bidder_id: str, handle: TxHandle = Depends(require_permission("bidders.manage"))):
    return wrap(await service.get_bidder(handle, bidder_id))


@router.post("/admin/bidders/{bidder_id}/suspend", summary="Suspend a bidder")
async def suspend(bidder_id: str, payload: schemas.SuspendRequest, handle: TxHandle = Depends(require_permission("bidders.manage"))):
    return wrap(await service.suspend(handle, bidder_id, payload.reason))


@router.post("/admin/bidders/{bidder_id}/reinstate", summary="Reinstate a suspended bidder")
async def reinstate(bidder_id: str, payload: schemas.ReinstateRequest | None = None, handle: TxHandle = Depends(require_permission("bidders.manage"))):
    return wrap(await service.reinstate(handle, bidder_id))


@router.post("/admin/bidders/{bidder_id}/correct", summary="Correct bidder details")
async def correct(bidder_id: str, payload: schemas.CorrectBidderRequest, handle: TxHandle = Depends(require_permission("bidders.manage"))):
    return wrap(await service.correct(handle, bidder_id, payload))


@router.post("/admin/bidders/{bidder_id}/close", summary="Close a bidder account")
async def close(bidder_id: str, payload: schemas.CloseRequest, handle: TxHandle = Depends(require_permission("bidders.manage"))):
    return wrap(await service.close(handle, bidder_id, payload.reason))


@router.post("/admin/bidders/{bidder_id}/anonymise", summary="Anonymise a closed bidder after retention")
async def anonymise(bidder_id: str, handle: TxHandle = Depends(require_permission("bidders.manage"))):
    return wrap(await service.anonymise(handle, bidder_id))


@router.get("/admin/data-requests", summary="List bidder data requests")
async def list_data_requests(
    status: str | None = Query(default=None),
    type: str | None = Query(default=None),
    bidder_id: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_any_permission("bidders.manage", "data.requests.manage")),
):
    return wrap(await service.list_data_requests(handle, page, status, type, bidder_id))


@router.post("/admin/data-requests/{request_id}/resolve", summary="Resolve a bidder data request")
async def resolve_data_request(
    request_id: str,
    payload: schemas.DataRequestResolve,
    handle: TxHandle = Depends(require_any_permission("bidders.manage", "data.requests.manage")),
):
    return wrap(await service.resolve_data_request(handle, request_id, payload))
