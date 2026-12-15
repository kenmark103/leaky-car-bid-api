from fastapi import APIRouter, Depends, Query

from app.core.deps import TxHandle, app_tx, require_permission
from app.core.http import PUBLIC_ERROR_RESPONSES, ok, wrap
from app.core.pagination import PageParams, page_params
from app.modules.catalogue import schemas, service
from app.api_contracts.public import MakeListResponse, ModelListResponse, VehicleListResponse, VehicleResponse

router = APIRouter(tags=["catalogue"])


@router.get("/public/makes", summary="List vehicle makes", response_model=MakeListResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_makes(q: str | None = Query(default=None), page: PageParams = Depends(page_params), handle: TxHandle = Depends(app_tx)):
    return wrap(await service.list_makes(handle, page, q))


@router.get("/public/models", summary="List vehicle models", response_model=ModelListResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_models(
    make_id: int | None = Query(default=None),
    q: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(app_tx),
):
    return wrap(await service.list_models(handle, page, make_id, q))


@router.get("/public/vehicles", summary="List vehicles", response_model=VehicleListResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_vehicles(
    make_id: int | None = Query(default=None),
    model_id: int | None = Query(default=None),
    q: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(app_tx),
):
    return wrap(await service.list_vehicles(handle, page, make_id, model_id, q))


@router.get("/public/vehicles/{vehicle_id}", summary="View a vehicle", response_model=VehicleResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_vehicle(vehicle_id: str, handle: TxHandle = Depends(app_tx)):
    return wrap(await service.get_vehicle(handle, vehicle_id))


@router.post("/admin/makes", summary="Create a make", status_code=201)
async def create_make(payload: schemas.MakeCreate, handle: TxHandle = Depends(require_permission("catalogue.manage"))):
    return ok(await service.create_make(handle, payload), status_code=201)


@router.patch("/admin/makes/{make_id}", summary="Update a make")
async def update_make(make_id: int, payload: schemas.MakeUpdate, handle: TxHandle = Depends(require_permission("catalogue.manage"))):
    return ok(await service.update_make(handle, make_id, payload))


@router.post("/admin/models", summary="Create a model", status_code=201)
async def create_model(payload: schemas.ModelCreate, handle: TxHandle = Depends(require_permission("catalogue.manage"))):
    return ok(await service.create_model(handle, payload), status_code=201)


@router.patch("/admin/models/{model_id}", summary="Update a model")
async def update_model(model_id: int, payload: schemas.ModelUpdate, handle: TxHandle = Depends(require_permission("catalogue.manage"))):
    return ok(await service.update_model(handle, model_id, payload))


@router.get("/admin/vehicles", summary="List vehicles (admin)")
async def admin_vehicles(
    make_id: int | None = Query(default=None),
    model_id: int | None = Query(default=None),
    q: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("catalogue.manage")),
):
    return ok(await service.list_vehicles(handle, page, make_id, model_id, q))


@router.post("/admin/vehicles", summary="Create a vehicle", status_code=201)
async def create_vehicle(payload: schemas.VehicleCreate, handle: TxHandle = Depends(require_permission("catalogue.manage"))):
    return ok(await service.create_vehicle(handle, payload), status_code=201)


@router.get("/admin/vehicles/{vehicle_id}", summary="View a vehicle (admin)")
async def admin_vehicle(vehicle_id: str, handle: TxHandle = Depends(require_permission("catalogue.manage"))):
    return ok(await service.get_vehicle(handle, vehicle_id))


@router.patch("/admin/vehicles/{vehicle_id}", summary="Update a vehicle")
async def update_vehicle(vehicle_id: str, payload: schemas.VehicleUpdate, handle: TxHandle = Depends(require_permission("catalogue.manage"))):
    return ok(await service.update_vehicle(handle, vehicle_id, payload))
