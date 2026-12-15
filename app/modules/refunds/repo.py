from sqlalchemy import text
from app.core.deps import TxHandle

REFUND_COLS = "r.id, r.deposit_id, r.bidder_id, r.original_payment_id, r.amount, r.method, r.destination_masked, r.status, r.initiated_at, r.due_by, r.completed_at"
async def create(handle, deposit, key):
    return str((await handle.conn.execute(text("SELECT lb.create_refund(CAST(:deposit AS uuid), :key)"), {"deposit": deposit, "key": key})).scalar_one())
async def start(handle, refund, key):
    # The database function currently owns payout state transitions.  Keep the
    # key at the API boundary now; the function can adopt it without changing
    # the public contract when payout-attempt idempotency is added.
    return str((await handle.conn.execute(text("SELECT lb.start_refund_payout(CAST(:refund AS uuid))"), {"refund": refund})).scalar_one())
async def result(handle, attempt, data):
    await handle.conn.execute(text("SELECT lb.record_payout_result(CAST(:attempt AS uuid), :result, :code, :confirmed)"), {"attempt": attempt, **data})
async def get(handle, refund):
    row = (await handle.conn.execute(text(f"SELECT {REFUND_COLS} FROM lb.refunds r WHERE r.id = CAST(:id AS uuid)"), {"id": refund})).mappings().first()
    return dict(row) if row else None

