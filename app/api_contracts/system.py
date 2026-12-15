from .common import ApiModel, ApiResponse


class HealthStatus(ApiModel):
    status: str
    pools: dict[str, str]


class HookResult(ApiModel):
    status: str
    message: str | None = None


class HealthResponse(ApiResponse[HealthStatus]):
    pass


class HookResponse(ApiResponse[HookResult]):
    pass
