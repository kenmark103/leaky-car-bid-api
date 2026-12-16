from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate

DOC_COLS = (
    "id, owner_type, owner_id, kind, visibility, storage_key, filename, mime_type, size_bytes, signed, signed_at, "
    "supersedes_id, created_at, created_by, updated_at, updated_by, row_version"
)
DOC_CHAIN_COLS = "d.id, d.owner_type, d.owner_id, d.kind, d.visibility, d.storage_key, d.filename, d.mime_type, d.size_bytes, d.signed, d.signed_at, d.supersedes_id, d.created_at, d.updated_at, d.row_version"


async def insert_document(handle: TxHandle, data: dict) -> dict:
    if data["owner_type"] == "bidder":
        document_id = (await handle.conn.execute(text(
            "SELECT lb.api_insert_bidder_document(CAST(:owner_id AS uuid), CAST(:kind AS text), CAST(:visibility AS text), CAST(:storage_key AS text), CAST(:filename AS text), CAST(:mime_type AS text), CAST(:size_bytes AS bigint), CAST(:sha256 AS text), CAST(:supersedes_id AS uuid), CAST(:signed AS boolean))"
        ), data)).scalar()
        return await get_document(handle, str(document_id))
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.documents (owner_type, owner_id, kind, visibility, storage_key, filename, mime_type, "
            "size_bytes, sha256, signed, supersedes_id) VALUES (:owner_type, CAST(:owner_id AS uuid), :kind, :visibility, "
            ":storage_key, :filename, :mime_type, :size_bytes, :sha256, :signed, CAST(:supersedes_id AS uuid)) "
            f"RETURNING {DOC_COLS}"
        ),
        data,
    )).mappings().one()
    return dict(row)


async def get_document(handle: TxHandle, document_id: str) -> dict | None:
    row = (await handle.conn.execute(text(f"SELECT {DOC_COLS} FROM lb.documents WHERE id = :id"), {"id": document_id})).mappings().first()
    return dict(row) if row else None


async def list_documents(handle: TxHandle, page: PageParams, owner_type: str | None, owner_id: str | None, kind: str | None) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if owner_type:
        where.append("owner_type = :owner_type")
        params["owner_type"] = owner_type
    if owner_id:
        where.append("owner_id = :owner_id")
        params["owner_id"] = owner_id
    if kind:
        where.append("kind = :kind")
        params["kind"] = kind
    rows = (await handle.conn.execute(
        text(f"SELECT {DOC_COLS} FROM lb.documents WHERE " + " AND ".join(where) + " ORDER BY created_at DESC, id LIMIT :limit OFFSET :offset"),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def update_document(handle: TxHandle, document_id: str, data: dict) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.documents SET signed = coalesce(:signed, signed), signed_at = coalesce(:signed_at, signed_at) "
            f"WHERE id = :id AND row_version = :v RETURNING {DOC_COLS}"
        ),
        {"id": document_id, "signed": data.get("signed"), "signed_at": data.get("signed_at"), "v": data["row_version"]},
    )).mappings().first()
    return dict(row) if row else None


async def newer_versions(handle: TxHandle, document_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "WITH RECURSIVE chain AS ("
            f"SELECT {DOC_CHAIN_COLS}, 0 AS depth FROM lb.documents d WHERE d.supersedes_id = :id "
            f"UNION ALL SELECT {DOC_CHAIN_COLS}, c.depth + 1 FROM lb.documents d JOIN chain c ON d.supersedes_id = c.id WHERE c.depth < 50) "
            "SELECT id, owner_type, owner_id, kind, visibility, storage_key, filename, mime_type, size_bytes, signed, "
            "signed_at, supersedes_id, created_at, updated_at, row_version FROM chain ORDER BY depth"
        ),
        {"id": document_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def older_versions(handle: TxHandle, document_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "WITH RECURSIVE chain AS ("
            f"SELECT {DOC_CHAIN_COLS}, 0 AS depth FROM lb.documents d WHERE d.id = :id "
            f"UNION ALL SELECT {DOC_CHAIN_COLS}, c.depth + 1 FROM lb.documents d JOIN chain c ON d.id = c.supersedes_id WHERE c.depth < 50) "
            "SELECT id, owner_type, owner_id, kind, visibility, storage_key, filename, mime_type, size_bytes, signed, "
            "signed_at, supersedes_id, created_at, updated_at, row_version FROM chain WHERE depth > 0 ORDER BY depth"
        ),
        {"id": document_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def list_bidder_documents(handle: TxHandle, bidder_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            f"SELECT {DOC_COLS} FROM lb.documents WHERE owner_type = 'bidder' AND owner_id = :bid AND visibility IN ('owner', 'public') ORDER BY created_at DESC"
        ),
        {"bid": bidder_id},
    )).mappings().all()
    return [dict(r) for r in rows]
