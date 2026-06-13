from prometheus_client import Counter, Gauge, Histogram

DOCUMENTS_UPLOADED = Counter(
    "documents_uploaded_total",
    "Total number of documents uploaded",
)

DOCUMENTS_PROCESSED = Counter(
    "documents_processed_total",
    "Total number of documents processed",
    ["status"],
)

HTTP_REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "endpoint", "status_code"],
    buckets=(0.01, 0.05, 0.1, 0.5, 1.0, 5.0),
)

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status_code"],
)

HTTP_REQUESTS_IN_PROGRESS = Gauge(
    "http_requests_in_progress",
    "Number of HTTP requests in progress",
    ["method", "endpoint"],
)

PIPELINE_DURATION = Histogram(
    "pipeline_duration_seconds",
    "Document pipeline processing duration in seconds",
    ["stage"],
    buckets=(1, 5, 10, 30, 60, 120, 300),
)

ACTIVE_PROCESSING = Gauge(
    "documents_active_processing",
    "Number of documents currently being processed",
)

CACHE_HITS = Counter(
    "cache_hits_total",
    "Total cache hits",
    ["cache_type"],
)

CACHE_MISSES = Counter(
    "cache_misses_total",
    "Total cache misses",
    ["cache_type"],
)

AUTH_LOGIN_SUCCESS = Counter(
    "auth_login_success_total",
    "Total successful logins",
)

AUTH_LOGIN_FAILED = Counter(
    "auth_login_failed_total",
    "Total failed login attempts",
)

AUTH_TOKEN_REFRESH = Counter(
    "auth_token_refresh_total",
    "Total token refreshes",
)

AUTH_TOKEN_BLACKLISTED = Counter(
    "auth_token_blacklisted_total",
    "Total blacklisted tokens",
)

DB_QUERY_DURATION = Histogram(
    "db_query_duration_seconds",
    "Database query duration in seconds",
    ["operation"],
    buckets=(0.001, 0.005, 0.01, 0.05, 0.1, 0.5),
)

FILE_UPLOAD_SIZE = Histogram(
    "file_upload_size_bytes",
    "Uploaded file size in bytes",
    buckets=(1024, 10240, 102400, 1048576, 10485760),
)

RATE_LIMIT_BLOCKS = Counter(
    "rate_limit_blocks_total",
    "Total rate limit blocks",
    ["type"],
)
