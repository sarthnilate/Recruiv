import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


LINKEDIN_HOST_RE = re.compile(r"^([a-z0-9-]+\.)?linkedin\.com$", re.IGNORECASE)
POSTS_PATH_RE = re.compile(r"^/posts/[^/]+", re.IGNORECASE)
ACTIVITY_PATH_RE = re.compile(r"^/feed/update/urn:li:activity:\d+", re.IGNORECASE)
PULSE_PATH_RE = re.compile(r"^/pulse(/|$)", re.IGNORECASE)

TRACKING_QUERY_PARAMS = frozenset(
    {
        "rcm",
        "trk",
        "trkinfo",
        "lipi",
        "refid",
        "originalsubdomain",
        "trackingid",
        "midtoken",
        "midsig",
        "upsellorderorigin",
        "fbclid",
        "gclid",
        "mc_cid",
        "mc_eid",
    }
)


def _is_tracking_param(key: str) -> bool:
    lower = key.lower()
    return lower.startswith("utm_") or lower in TRACKING_QUERY_PARAMS


def normalize_linkedin_post_url(raw_url: str) -> str:
    """
    Validate and normalise a LinkedIn post URL for uniqueness:
    - Lowercases scheme and host
    - Rejects /pulse/ and non-post LinkedIn URLs
    - Strips tracking query params (utm_*, rcm, trk, lipi, etc.) and fragments
    - Strips trailing slashes from the path
    """
    cleaned = (raw_url or "").strip()
    if not cleaned:
        raise ValueError("Please enter a LinkedIn post URL.")

    if not cleaned.lower().startswith(("http://", "https://")):
        cleaned = f"https://{cleaned}"

    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if not host or not LINKEDIN_HOST_RE.match(host):
        raise ValueError("URL must belong to linkedin.com.")

    path = re.sub(r"/+$", "", parsed.path or "") or "/"
    if PULSE_PATH_RE.match(path):
        raise ValueError(
            "LinkedIn Pulse articles (/pulse/) are not supported. Use /posts/... or /feed/update/urn:li:activity:..."
        )

    if not (POSTS_PATH_RE.match(path) or ACTIVITY_PATH_RE.match(path)):
        raise ValueError(
            "URL must point to a LinkedIn post (/posts/... or /feed/update/urn:li:activity:...)."
        )

    kept_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not _is_tracking_param(k)
    ]
    kept_params.sort(key=lambda item: item[0].lower())
    query = urlencode(kept_params)

    port = f":{parsed.port}" if parsed.port else ""
    return urlunparse(("https", f"{host}{port}", path, "", query, ""))
