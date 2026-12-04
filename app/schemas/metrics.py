from datetime import date, datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class MetricsGranularity(str, Enum):
    HOUR = "HOUR"
    DAY = "DAY"
    WEEK = "WEEK"


class ArticleSortBy(str, Enum):
    PAGEVIEWS = "PAGEVIEWS"
    UNIQUE_VISITORS = "UNIQUE_VISITORS"
    AVG_ENGAGEMENT_TIME = "AVG_ENGAGEMENT_TIME"
    AVG_SCROLL_DEPTH = "AVG_SCROLL_DEPTH"
    READ_COMPLETION_RATE = "READ_COMPLETION_RATE"
    ORGANIC_CLICKS = "ORGANIC_CLICKS"


class ScrollBucketsOut(BaseModel):
    pct_0_to_25: int
    pct_25_to_50: int
    pct_50_to_75: int
    pct_75_to_100: int


class DimensionCountOut(BaseModel):
    key: str
    count: int
    percentage: float


class TimeSeriesPointOut(BaseModel):
    bucket: datetime
    pageviews: int
    sessions: int
    unique_visitors: int
    engaged_sessions: int


class AudienceSummaryOut(BaseModel):
    pageviews: int
    sessions: int
    unique_visitors: int
    new_visitors: int
    returning_visitors: int
    returning_rate: float


class EngagementSummaryOut(BaseModel):
    engaged_sessions: int
    engagement_rate: float
    bounce_rate: float
    avg_engagement_time_sec: float
    avg_scroll_depth_pct: float
    read_completion_rate: float
    scroll_distribution: ScrollBucketsOut


class BlogOverviewOut(BaseModel):
    from_date: datetime
    to_date: datetime
    granularity: MetricsGranularity
    audience: AudienceSummaryOut
    engagement: EngagementSummaryOut
    by_traffic_source: list[DimensionCountOut]
    by_device: list[DimensionCountOut]
    top_referrers: list[DimensionCountOut]
    series: list[TimeSeriesPointOut]


class EditorialCategoryOut(BaseModel):
    category_id: int | None = None
    name: str
    slug: str


class ArticleSummaryOut(BaseModel):
    slug: str
    path: str
    pageviews: int
    sessions: int
    unique_visitors: int
    returning_visitors: int
    avg_engagement_time_sec: float
    avg_scroll_depth_pct: float
    read_completion_rate: float
    bounce_rate: float
    organic_clicks: int
    organic_impressions: int
    organic_ctr: float


class EnrichedArticleSummaryOut(ArticleSummaryOut):
    post_id: int | None = None
    title: str | None = None
    category: EditorialCategoryOut | None = None
    published_at: datetime | None = None
    status: str | None = None


class SearchQueryMetricOut(BaseModel):
    query: str
    clicks: int
    impressions: int
    ctr: float
    avg_position: float


class SearchPageMetricOut(BaseModel):
    slug: str | None = None
    page_path: str
    clicks: int
    impressions: int
    ctr: float
    avg_position: float


class EnrichedSearchPageMetricOut(SearchPageMetricOut):
    post_id: int | None = None
    title: str | None = None
    category: EditorialCategoryOut | None = None
    published_at: datetime | None = None
    status: str | None = None


class ArticleOrganicSearchOut(BaseModel):
    from_date: date
    to_date: date
    total_clicks: int
    total_impressions: int
    ctr: float
    avg_position: float
    top_queries: list[SearchQueryMetricOut]
    last_synced_at: datetime | None = None


class OrganicSearchReportOut(ArticleOrganicSearchOut):
    top_pages: list[SearchPageMetricOut]


class EnrichedOrganicSearchReportOut(ArticleOrganicSearchOut):
    top_pages: list[EnrichedSearchPageMetricOut]


class ArticleMetricsOut(BaseModel):
    slug: str
    path: str
    from_date: datetime
    to_date: datetime
    granularity: MetricsGranularity
    audience: AudienceSummaryOut
    engagement: EngagementSummaryOut
    by_traffic_source: list[DimensionCountOut]
    by_device: list[DimensionCountOut]
    top_referrers: list[DimensionCountOut]
    series: list[TimeSeriesPointOut]
    organic_search: ArticleOrganicSearchOut


class EnrichedArticleMetricsOut(ArticleMetricsOut):
    post_id: int | None = None
    title: str | None = None
    category: EditorialCategoryOut | None = None
    published_at: datetime | None = None
    status: str | None = None


class DashboardOverviewOut(BaseModel):
    overview: BlogOverviewOut
    top_articles: list[EnrichedArticleSummaryOut]


class SearchConsoleRowIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    page_path: str = Field(..., min_length=1)
    slug: str | None = None
    query: str = Field(..., min_length=1)
    clicks: int = Field(..., ge=0)
    impressions: int = Field(..., ge=0)
    position: float = Field(..., ge=0.0)


class SearchConsoleImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rows: list[SearchConsoleRowIn] = Field(..., min_length=1)


class SearchConsoleIngestResultOut(BaseModel):
    upserted: int
    rejected: int


class SearchConsoleSyncIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_date: date
    to_date: date


class SearchConsoleSyncResultOut(BaseModel):
    synced_rows: int
    from_date: date
    to_date: date
    source: str
