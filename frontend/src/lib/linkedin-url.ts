export interface LinkedInUrlValidationResult {
  valid: boolean;
  normalizedUrl?: string;
  error?: string;
}

const LINKEDIN_HOST_RE = /^([a-z0-9-]+\.)?linkedin\.com$/i;

export function validateLinkedInPostUrl(raw: string): LinkedInUrlValidationResult {
  const trimmed = (raw || "").trim();
  if (!trimmed) {
    return {
      valid: false,
      error: "Please paste a LinkedIn post URL before analysing.",
    };
  }

  const withProtocol = /^https?:\/\//i.test(trimmed)
    ? trimmed
    : `https://${trimmed}`;

  let parsed: URL;
  try {
    parsed = new URL(withProtocol);
  } catch {
    return {
      valid: false,
      error: "That does not look like a valid URL. Check the link and try again.",
    };
  }

  const host = parsed.hostname.toLowerCase();
  if (!LINKEDIN_HOST_RE.test(host)) {
    return {
      valid: false,
      error: "Please enter a linkedin.com URL (for example, https://www.linkedin.com/posts/...).",
    };
  }

  const path = parsed.pathname || "/";
  if (/^\/pulse(\/|$)/i.test(path)) {
    return {
      valid: false,
      error:
        "LinkedIn Pulse articles (/pulse/) are not supported. Please paste a LinkedIn post URL (/posts/... or /feed/update/urn:li:activity:...).",
    };
  }

  const isPostsPath = /^\/posts\/[^/]+/i.test(path);
  const isActivityFeedPath = /^\/feed\/update\/urn:li:activity:\d+/i.test(path);

  if (!isPostsPath && !isActivityFeedPath) {
    return {
      valid: false,
      error:
        "Please paste a direct LinkedIn post URL matching linkedin.com/posts/... or linkedin.com/feed/update/urn:li:activity:...",
    };
  }

  return {
    valid: true,
    normalizedUrl: parsed.toString(),
  };
}
