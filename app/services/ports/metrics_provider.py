from datetime import date, datetime
from typing import Protocol

from app.schemas.metrics import (
    ArticleMetricsOut,
    ArticleSummaryOut,
    BlogOverviewOut,
    OrganicSearchReportOut,
    SearchConsoleIngestResultOut,
    SearchConsoleRowIn,
    SearchConsoleSyncResultOut,
)


class MetricsError(Exception):
    """Error base para fallos al consumir metrics-api."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class MetricsUnavailableError(MetricsError):
    """El servicio metrics-api no respondió, falló por red/timeout o está deshabilitado."""

    def __init__(self, message: str = "El servicio de métricas no está disponible en este momento."):
        super().__init__(message)


class MetricsAuthError(MetricsError):
    """Error crítico de autenticación interna (X-API-Key faltante o rechazada por metrics-api)."""

    def __init__(self, message: str = "Error de autenticación interna con el servicio de métricas."):
        super().__init__(message)


class MetricsInvalidDateRangeError(MetricsError):
    """El rango de fechas enviado fue rechazado por metrics-api (INVALID_DATE_RANGE)."""

    def __init__(self, message: str = "El rango de fechas proporcionado no es válido."):
        super().__init__(message)


class MetricsGscNotConfiguredError(MetricsError):
    """Google Search Console no tiene credenciales configuradas en metrics-api (GSC_NOT_CONFIGURED)."""

    def __init__(
        self,
        message: str = (
            "Google Search Console no está configurado en metrics-api. "
            "Configura GSC_CREDENTIALS_JSON o usa la importación manual."
        ),
    ):
        super().__init__(message)


class MetricsGscSyncError(MetricsError):
    """Error al sincronizar con la API de Google Search Console (GSC_SYNC_ERROR)."""

    def __init__(self, message: str = "Error al sincronizar datos con Google Search Console."):
        super().__init__(message)


class MetricsUpstreamError(MetricsError):
    """Error inesperado devuelto por metrics-api."""

    def __init__(self, message: str = "Error inesperado al consultar el servicio de métricas."):
        super().__init__(message)


class MetricsProvider(Protocol):
    async def get_dashboard_overview(
        self,
        from_date: datetime,
        to_date: datetime,
        granularity: str = "DAY",
        sort_by: str = "PAGEVIEWS",
        limit: int = 10,
        site: str = "BLOG",
    ) -> tuple[BlogOverviewOut, list[ArticleSummaryOut]]: ...

    async def get_blog_overview(
        self,
        from_date: datetime,
        to_date: datetime,
        granularity: str = "DAY",
        site: str = "BLOG",
    ) -> BlogOverviewOut: ...

    async def get_top_articles(
        self,
        from_date: datetime,
        to_date: datetime,
        sort_by: str = "PAGEVIEWS",
        limit: int = 10,
    ) -> list[ArticleSummaryOut]: ...

    async def get_article_metrics(
        self,
        slug: str,
        from_date: datetime,
        to_date: datetime,
        granularity: str = "DAY",
    ) -> ArticleMetricsOut: ...

    async def get_organic_search_overview(
        self,
        from_date: date,
        to_date: date,
        slug: str | None = None,
        limit: int = 20,
        site: str = "BLOG",
    ) -> OrganicSearchReportOut: ...

    async def ingest_search_console_metrics(
        self,
        rows: list[SearchConsoleRowIn],
        site: str = "BLOG",
    ) -> SearchConsoleIngestResultOut: ...

    async def sync_search_console(
        self,
        from_date: date,
        to_date: date,
        site: str = "BLOG",
    ) -> SearchConsoleSyncResultOut: ...
