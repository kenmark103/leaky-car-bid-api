from app.core.errors import DomainError
from . import repo

async def mine(handle, bidder_id):
    return {"items": await repo.list_sales(handle, bidder_id), "next_cursor": None}

async def one(handle, sale_id, bidder_id=None):
    row = await repo.get_sale(handle, sale_id, bidder_id)
    if not row: raise DomainError(404, "not_found", "Sale not found")
    return row

