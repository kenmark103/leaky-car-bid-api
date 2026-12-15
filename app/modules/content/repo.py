from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate

TERMS_COLS = (
    "id, version_no, status, body_md, summary_for_bidders, effective_from, must_accept_before_bid, "
    "document_id, approval_id, published_at, published_by, created_at, updated_at, row_version"
)
FAQ_COLS = "id, topic, question, answer, sort_order, status, created_at, updated_at, row_version"


async def list_terms(handle: TxHandle, page: PageParams, statuses: list[str] | None) -> dict:
    where = "TRUE"
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if statuses:
        where = "status = ANY(:statuses)"
        params["statuses"] = statuses
    rows = (await handle.conn.execute(
        text(f"SELECT {TERMS_COLS} FROM lb.terms_versions WHERE {where} ORDER BY version_no DESC LIMIT :limit OFFSET :offset"),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def get_terms(handle: TxHandle, version_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {TERMS_COLS} FROM lb.terms_versions WHERE id = :id"), {"id": version_id}
    )).mappings().first()
    return dict(row) if row else None


async def current_terms(handle: TxHandle) -> dict | None:
    row = (await handle.conn.execute(
        text(
            f"SELECT {TERMS_COLS} FROM lb.terms_versions WHERE status = 'published' "
            "AND (effective_from IS NULL OR effective_from <= CURRENT_DATE) ORDER BY version_no DESC LIMIT 1"
        )
    )).mappings().first()
    return dict(row) if row else None


async def next_terms_version_no(handle: TxHandle) -> int:
    return int((await handle.conn.execute(text("SELECT coalesce(max(version_no), 0) + 1 FROM lb.terms_versions"))).scalar())


async def insert_terms(handle: TxHandle, version_no: int, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.terms_versions (version_no, status, body_md, summary_for_bidders, effective_from, "
            "must_accept_before_bid, document_id) VALUES (:version_no, 'draft', :body_md, :summary_for_bidders, "
            ":effective_from, :must_accept_before_bid, CAST(:document_id AS uuid)) RETURNING " + TERMS_COLS
        ),
        {"version_no": version_no, **data},
    )).mappings().one()
    return dict(row)


async def update_terms(handle: TxHandle, version_id: str, data: dict) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.terms_versions SET body_md = coalesce(:body_md, body_md), "
            "summary_for_bidders = coalesce(:summary, summary_for_bidders), "
            "effective_from = coalesce(:effective_from, effective_from), "
            "must_accept_before_bid = coalesce(:must_accept, must_accept_before_bid), "
            "document_id = coalesce(CAST(:document_id AS uuid), document_id) "
            f"WHERE id = :id AND row_version = :v AND status IN ('draft', 'pending_legal') RETURNING {TERMS_COLS}"
        ),
        {
            "id": version_id, "body_md": data.get("body_md"), "summary": data.get("summary_for_bidders"),
            "effective_from": data.get("effective_from"), "must_accept": data.get("must_accept_before_bid"),
            "document_id": data.get("document_id"), "v": data["row_version"],
        },
    )).mappings().first()
    return dict(row) if row else None


async def publish_terms(handle: TxHandle, version_id: str, actor_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.terms_versions SET status = 'published', published_at = now(), published_by = :actor, "
            "effective_from = coalesce(effective_from, CURRENT_DATE) "
            f"WHERE id = :id AND status IN ('draft', 'pending_legal') RETURNING {TERMS_COLS}"
        ),
        {"id": version_id, "actor": actor_id},
    )).mappings().first()
    if row:
        await handle.conn.execute(
            text("UPDATE lb.terms_versions SET status = 'superseded' WHERE status = 'published' AND id <> :id"),
            {"id": version_id},
        )
    return dict(row) if row else None


async def find_acceptance(handle: TxHandle, bidder_id: str, version_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "SELECT id, bidder_id, terms_version_id, accepted_at, created_at FROM lb.terms_acceptances "
            "WHERE bidder_id = :bidder_id AND terms_version_id = :version_id"
        ),
        {"bidder_id": bidder_id, "version_id": version_id},
    )).mappings().first()
    return dict(row) if row else None


async def insert_acceptance(handle: TxHandle, bidder_id: str, version_id: str, ip: str | None, user_agent: str | None) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.terms_acceptances (bidder_id, terms_version_id, accepted_at, ip, user_agent) "
            "VALUES (:bidder_id, :version_id, now(), CAST(:ip AS inet), :ua) "
            "RETURNING id, bidder_id, terms_version_id, accepted_at, created_at"
        ),
        {"bidder_id": bidder_id, "version_id": version_id, "ip": ip, "ua": user_agent},
    )).mappings().one()
    return dict(row)


async def list_acceptances(handle: TxHandle, bidder_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "SELECT a.id, a.bidder_id, a.terms_version_id, t.version_no, a.accepted_at "
            "FROM lb.terms_acceptances a JOIN lb.terms_versions t ON t.id = a.terms_version_id "
            "WHERE a.bidder_id = :bidder_id ORDER BY a.accepted_at DESC"
        ),
        {"bidder_id": bidder_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def list_faqs(handle: TxHandle, page: PageParams, topic: str | None, statuses: list[str] | None) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if topic:
        where.append("topic = :topic")
        params["topic"] = topic
    if statuses:
        where.append("status = ANY(:statuses)")
        params["statuses"] = statuses
    rows = (await handle.conn.execute(
        text(
            f"SELECT {FAQ_COLS} FROM lb.faqs WHERE " + " AND ".join(where) +
            " ORDER BY coalesce(sort_order, 32767), created_at, id LIMIT :limit OFFSET :offset"
        ),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def get_faq(handle: TxHandle, faq_id: str) -> dict | None:
    row = (await handle.conn.execute(text(f"SELECT {FAQ_COLS} FROM lb.faqs WHERE id = :id"), {"id": faq_id})).mappings().first()
    return dict(row) if row else None


async def insert_faq(handle: TxHandle, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.faqs (topic, question, answer, sort_order, status) "
            "VALUES (:topic, :question, :answer, :sort_order, :status) RETURNING " + FAQ_COLS
        ),
        data,
    )).mappings().one()
    return dict(row)


async def update_faq(handle: TxHandle, faq_id: str, data: dict) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.faqs SET topic = coalesce(:topic, topic), question = coalesce(:question, question), "
            "answer = coalesce(:answer, answer), sort_order = coalesce(:sort_order, sort_order), "
            "status = coalesce(:status, status) WHERE id = :id AND row_version = :v RETURNING " + FAQ_COLS
        ),
        {"id": faq_id, "topic": data.get("topic"), "question": data.get("question"), "answer": data.get("answer"),
         "sort_order": data.get("sort_order"), "status": data.get("status"), "v": data["row_version"]},
    )).mappings().first()
    return dict(row) if row else None
