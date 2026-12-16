from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.errors import DomainError
from app.modules.payments import repo as payments_repo

REFUND_COLS = "r.id, r.deposit_id, r.bidder_id, r.original_payment_id, r.amount, r.method, r.destination_masked, r.status, r.initiated_at, r.due_by, r.completed_at"
async def create(handle, deposit, key):
    # The database function is SECURITY DEFINER and therefore cannot infer the
    # bidder from database privileges.  Keep the bidder ownership check at the
    # API boundary before calling it.
    owner = (await handle.conn.execute(
        text("SELECT 1 FROM lb.deposits WHERE id = CAST(:deposit AS uuid) AND bidder_id = CAST(:bidder AS uuid)"),
        {"deposit": deposit, "bidder": handle.bidder["id"]},
    )).scalar()
    if not owner:
        raise DomainError(404, "not_found", "Deposit not found")
    return str((await handle.conn.execute(text("SELECT lb.create_refund(CAST(:deposit AS uuid), :key)"), {"deposit": deposit, "key": key})).scalar_one())
async def start(handle, refund, key):
    scope = f"refund-payout:{refund}"
    await payments_repo.idem_lock(handle, scope, key)
    replay = await payments_repo.idem_get(handle, scope, key)
    if replay:
        return replay
    attempt = str((await handle.conn.execute(
        text("SELECT lb.start_refund_payout(CAST(:refund AS uuid))"), {"refund": refund}
    )).scalar_one())
    await payments_repo.idem_put(handle, scope, key, attempt)
    return attempt
async def result(handle, attempt, data):
    await handle.conn.execute(text("SELECT lb.record_payout_result(CAST(:attempt AS uuid), :result, :code, :confirmed)"), {"attempt": attempt, **data})
async def get(handle, refund):
    row = (await handle.conn.execute(text(f"SELECT {REFUND_COLS} FROM lb.refunds r WHERE r.id = CAST(:id AS uuid)"), {"id": refund})).mappings().first()
    return dict(row) if row else None

