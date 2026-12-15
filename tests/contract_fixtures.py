"""Small representative payload fixtures for response-model migration.

These are shape fixtures, not database fixtures. They document the payload
families that later phases will replace with typed Pydantic models.
"""

REPRESENTATIVE_SUCCESS_PAYLOADS = {
    "public_list": {"data": {"items": [], "next_cursor": None}},
    "resource_detail": {"data": {"id": "00000000-0000-0000-0000-000000000000", "status": "active"}},
    "action_result": {"data": {"status": "recorded"}},
    "auth_tokens": {"data": {"access_token": "token", "refresh_token": "token", "token_type": "bearer"}},
}


# `secret` is intentionally excluded here because staff MFA enrollment returns
# a one-time TOTP bootstrap secret to the enrolling staff member. Encrypted
# storage fields, hashes, provider payloads, and passwords remain prohibited.
SENSITIVE_FIELD_MARKERS = ("_enc", "_hash", "raw", "password")
