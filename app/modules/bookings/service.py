from . import repo
async def create(handle, bidder, payload): return await repo.book(handle, bidder, payload.model_dump())
async def mine(handle, bidder): return {"items": await repo.list_mine(handle, bidder), "next_cursor": None}

