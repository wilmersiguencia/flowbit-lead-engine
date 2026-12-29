import html as html_lib
import http.client
import random
import re
import ssl
import time
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlparse
from urllib.request import Request, urlopen


# ----------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------
MAX_BYTES = 1_000_000
TIMEOUT = 10
MAX_CONTACT_PAGES = 4
RETRIES = 1
RETRY_DELAY = 1.5
RETRY_STATUS = {429, 500, 502, 503, 504}
SLOW_MS = 3000

# Pause between leads (seconds). Keeps the audit polite and avoids blocks.
PAUSE_MIN = 1.0
PAUSE_MAX = 2.5

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
}

EMAIL_PATTERN = re.compile(
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    re.IGNORECASE,
)

CONTACT_PATTERN = re.compile(
    r"contact|about|quote|estimate|request|appointment",
    re.IGNORECASE,
)

FORM_EMBED_PATTERN = re.compile(
    r"jotform|typeform|hubspot|wufoo|formspree|google\.com/forms|"
    r"forms\.gle|calendly|housecallpro|jobber|servicetitan|gravity",
    re.IGNORECASE,
)

JUNK_EMAIL_SUFFIXES = (
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg",
    ".css", ".js", ".woff", ".woff2", ".ico",
)

JUNK_EMAIL_DOMAINS = (
    "example.com", "domain.com", "yourdomain.com", "email.com",
    "sentry.io", "wixpress.com", "godaddy.com", "schema.org",
)

JUNK_EMAIL_LOCALS = ("noreply", "no-reply", "donotreply", "do-not-reply")

GENERIC_LOCALS = (
    "info", "contact", "office", "hello", "sales", "service",
    "support", "admin", "estimates", "quotes",
)

# Links that are social profiles / directories / AI chat pages,
# not the company's own website.
PLATFORM_HOSTS = (
    "facebook.com", "instagram.com", "yelp.com", "linktr.ee",
    "google.com", "runable.com", "linkedin.com", "twitter.com",
    "x.com", "youtube.com", "tiktok.com", "yellowpages.com",
    "angi.com", "homeadvisor.com", "thumbtack.com", "nextdoor.com",
)


# ----------------------------------------------------------------------
# HTML parser
# ----------------------------------------------------------------------
class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.in_title = False
        self.links = []
        self.mailtos = []
        self.has_tel = False
        self.has_viewport = False
        self.contact_link = False
        self.contact_forms = 0
        self.embedded_form = False
        self._form = None

    def handle_starttag(self, tag, attrs):
        attrs = {k: (v or "") for k, v in attrs}

        if tag == "title":
            self.in_title = True

        elif tag == "meta":
            if attrs.get("name", "").lower() == "viewport":
                self.has_viewport = True

        elif tag == "form":
            action = attrs.get("action", "").lower()
            role = attrs.get("role", "").lower()
            self._form = {
                "textarea": False,
                "contact_field": False,
                "inputs": 0,
                "search": "search" in action or role == "search",
            }

        elif tag == "textarea" and self._form is not None:
            self._form["textarea"] = True

        elif tag == "input" and self._form is not None:
            kind = (attrs.get("type") or "text").lower()
            if kind in ("hidden", "submit", "button", "image"):
                return
            self._form["inputs"] += 1
            ident = " ".join(
                [attrs.get("name", ""), attrs.get("id", ""),
                 attrs.get("placeholder", "")]
            ).lower()
            if kind in ("email", "tel") or "email" in ident or "phone" in ident:
                self._form["contact_field"] = True

        elif tag == "iframe":
            src = attrs.get("src") or attrs.get("data-src") or ""
            if FORM_EMBED_PATTERN.search(src):
                self.embedded_form = True

        elif tag == "a":
            href = attrs.get("href", "")
            label = attrs.get("aria-label", "")

            if href:
                self.links.append(href)
                lowered = href.lower()
                if lowered.startswith("mailto:"):
                    self.mailtos.append(href)
                elif lowered.startswith("tel:"):
                    self.has_tel = True

            if CONTACT_PATTERN.search(f"{href} {label}"):
                self.contact_link = True

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

        elif tag == "form" and self._form is not None:
            form = self._form
            # A newsletter box (1 email field) is NOT a contact form.
            is_contact = form["textarea"] or (
                form["contact_field"] and form["inputs"] >= 2
            )
            if is_contact and not form["search"]:
                self.contact_forms += 1
            self._form = None

    def handle_data(self, data):
        if self.in_title:
            cleaned = data.strip()
            if cleaned:
                self.title += cleaned + " "


# ----------------------------------------------------------------------
# Fetching
# ----------------------------------------------------------------------
def _error_name(error):
    reason = getattr(error, "reason", error)
    if isinstance(reason, ssl.SSLError) or isinstance(error, ssl.SSLError):
        return "SSLError"
    return type(error).__name__


def _decode(raw, charset):
    try:
        return raw.decode(charset or "utf-8", errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def fetch_page(url, verify=True, retries=RETRIES):
    if verify:
        context = ssl.create_default_context()
    else:
        # Used ONLY to inspect a site whose certificate is broken.
        context = ssl._create_unverified_context()

    request = Request(url, headers=REQUEST_HEADERS)
    error_name = "Unknown"

    for attempt in range(retries + 1):
        started = time.monotonic()

        try:
            with urlopen(request, timeout=TIMEOUT, context=context) as response:
                content_type = response.headers.get("Content-Type", "")
                html = ""

                if "html" in content_type.lower():
                    raw = response.read(MAX_BYTES)
                    html = _decode(raw, response.headers.get_content_charset())

                return {
                    "status": response.status,
                    "url": response.geturl(),
                    "html": html,
                    "error": None,
                    "headers": response.headers,
                    "elapsed_ms": int((time.monotonic() - started) * 1000),
                }

        except HTTPError as error:
            if error.code in RETRY_STATUS and attempt < retries:
                time.sleep(RETRY_DELAY)
                continue

            return {
                "status": error.code,
                "url": error.geturl(),
                "html": "",
                "error": None,
                "headers": error.headers,
                "elapsed_ms": int((time.monotonic() - started) * 1000),
            }

        except (URLError, TimeoutError, OSError, ValueError,
                http.client.HTTPException) as error:
            error_name = _error_name(error)
            if error_name == "SSLError":
                break
            if attempt < retries:
                time.sleep(RETRY_DELAY)

    return {
        "status": None,
        "url": url,
        "html": "",
        "error": error_name,
        "headers": None,
        "elapsed_ms": None,
    }


# ----------------------------------------------------------------------
# Parsing helpers
# ----------------------------------------------------------------------
def parse_page(html):
    parser = PageParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:
        pass  # malformed HTML: keep whatever was parsed

    found = []

    # 1) mailto: links are the most reliable source
    for href in parser.mailtos:
        address = unquote(href[len("mailto:"):]).split("?")[0]
        found.extend(EMAIL_PATTERN.findall(address))

    # 2) emails written as plain text (also decodes &#64; style)
    found.extend(EMAIL_PATTERN.findall(html_lib.unescape(html)))

    return parser, found


def _root_host(host):
    host = (host or "").lower()
    return host[4:] if host.startswith("www.") else host


def clean_emails(candidates, site_host):
    """Remove junk and sort: same-domain first, then generic inboxes."""
    root = _root_host(site_host)
    cleaned = []

    for email in candidates:
        email = email.strip().strip(".").lower()
        local, _, domain = email.partition("@")

        if not local or not domain:
            continue
        if email.endswith(JUNK_EMAIL_SUFFIXES):
            continue
        if domain.endswith(JUNK_EMAIL_DOMAINS):
            continue
        if local in JUNK_EMAIL_LOCALS:
            continue

        cleaned.append(email)

    cleaned = list(dict.fromkeys(cleaned))

    def rank(email):
        local, _, domain = email.partition("@")
        same_domain = bool(root) and (
            domain == root
            or domain.endswith("." + root)
            or root.endswith("." + domain)
        )
        return (0 if same_domain else 1, 0 if local in GENERIC_LOCALS else 1)

    return sorted(cleaned, key=rank)


def missing_security_headers(headers, uses_https):
    """Passive check of headers the server already sent us."""
    if headers is None:
        return []

    missing = []
    csp = headers.get("Content-Security-Policy", "") or ""

    if uses_https and not headers.get("Strict-Transport-Security"):
        missing.append("HSTS")
    if not csp:
        missing.append("CSP")
    if not headers.get("X-Content-Type-Options"):
        missing.append("X-Content-Type-Options")
    if not headers.get("X-Frame-Options") and "frame-ancestors" not in csp.lower():
        missing.append("X-Frame-Options")

    return missing


def is_platform_url(host):
    host = _root_host(host)
    return any(host == p or host.endswith("." + p) for p in PLATFORM_HOSTS)


def score_and_prioritize(result):
    """
    Turn the findings into: pitch_angle, lead_score and priority.
    priority values:
      hot         -> reachable by email AND clear problems to pitch
      warm        -> reachable, some problems
      cold        -> reachable, site looks fine
      find_email  -> site inspected but no public email found
      retry       -> site could not be inspected, try again later
      find_website-> no usable website URL
      phone_only  -> no website at all (do NOT cold-SMS; TCPA risk)
    """
    status = result["website_status"]

    if status == "no_website":
        result["priority"] = "phone_only"
        return
    if status in ("invalid_url", "platform_link"):
        result["priority"] = "find_website"
        return
    if status != "online" or result["has_contact_form"] == "unknown":
        result["priority"] = "retry"
        return

    issues = []
    points = 0

    if result["ssl_valid"] is False:
        issues.append("invalid_ssl_certificate")
        points += 25
    elif result["uses_https"] is False:
        issues.append("no_https")
        points += 20

    if result["has_contact_form"] is False:
        issues.append("no_contact_form_found")
        points += 25

    if result["mobile_friendly"] is False:
        issues.append("not_mobile_friendly")
        points += 15

    if result["response_ms"] and result["response_ms"] > SLOW_MS:
        issues.append("slow_site")
        points += 10

    if result["has_click_to_call"] is False:
        issues.append("no_click_to_call")
        points += 5

    missing = [h for h in result["missing_security_headers"].split(", ") if h]
    if len(missing) >= 3:
        issues.append("missing_security_headers")
        points += 5

    has_email = bool(result["contact_email"])
    result["pitch_angle"] = "; ".join(issues)
    result["lead_score"] = min(100, points + (30 if has_email else 0))

    if not has_email:
        result["priority"] = "find_email"
    elif points >= 35:
        result["priority"] = "hot"
    elif points >= 20:
        result["priority"] = "warm"
    else:
        result["priority"] = "cold"


# ----------------------------------------------------------------------
# Main audit
# ----------------------------------------------------------------------
def audit_website(website):
    result = {
        "website_status": "no_website",
        "http_status": None,
        "final_url": None,
        "uses_https": None,
        "ssl_valid": None,
        "response_ms": None,
        "page_title": None,
        "contact_email": None,
        "has_contact_form": "unknown",
        "has_contact_link": "unknown",
        "has_click_to_call": "unknown",
        "mobile_friendly": "unknown",
        "missing_security_headers": "",
        "pitch_angle": "",
        "lead_score": 0,
        "audit_notes": "",
        "priority": "phone_only",
    }

    if not website:
        result["audit_notes"] = "No website URL captured. Search and verify manually."
        return result

    website = website.strip()
    had_scheme = website.startswith(("http://", "https://"))

    if not had_scheme:
        website = "https://" + website

    parsed = urlparse(website)

    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        result["website_status"] = "invalid_url"
        result["audit_notes"] = "Invalid website URL."
        score_and_prioritize(result)
        return result

    if is_platform_url(parsed.hostname):
        result["website_status"] = "platform_link"
        result["audit_notes"] = (
            "URL is a social/directory/platform page, not the company's own site."
        )
        score_and_prioritize(result)
        return result

    # --- homepage request (with SSL + http fallbacks) ------------------
    homepage = fetch_page(website)

    if homepage["error"] == "SSLError":
        result["ssl_valid"] = False
        homepage = fetch_page(website, verify=False)

    if homepage["error"] and not had_scheme and website.startswith("https://"):
        fallback = fetch_page("http://" + website[len("https://"):])
        if not fallback["error"]:
            homepage = fallback

    if homepage["error"]:
        result["website_status"] = "connection_error"
        result["audit_notes"] = (
            f"Homepage request failed ({homepage['error']}); "
            "manual verification required."
        )
        score_and_prioritize(result)
        return result

    status = homepage["status"]
    final_url = homepage["url"]
    uses_https = urlparse(final_url).scheme == "https"

    result["http_status"] = status
    result["final_url"] = final_url
    result["uses_https"] = uses_https
    result["response_ms"] = homepage["elapsed_ms"]

    if uses_https and result["ssl_valid"] is None:
        result["ssl_valid"] = True

    if status is not None and 200 <= status < 400:
        result["website_status"] = "online"
    elif status in (401, 403, 429):
        result["website_status"] = "restricted"
    elif status == 404:
        result["website_status"] = "not_found"
    elif status is not None and status >= 500:
        result["website_status"] = "server_error"
    else:
        result["website_status"] = "http_error"

    result["missing_security_headers"] = ", ".join(
        missing_security_headers(homepage["headers"], uses_https)
    )

    if not homepage["html"]:
        result["audit_notes"] = (
            f"Homepage returned HTTP {status}, but no HTML was inspected."
        )
        score_and_prioritize(result)
        return result

    # --- inspect homepage ---------------------------------------------
    parser, emails = parse_page(homepage["html"])
    result["page_title"] = parser.title.strip() or None
    result["has_contact_link"] = parser.contact_link
    result["has_click_to_call"] = parser.has_tel
    result["mobile_friendly"] = parser.has_viewport

    has_form = parser.contact_forms > 0 or parser.embedded_form
    has_contact_link = parser.contact_link
    has_tel = parser.has_tel

    checked_pages = 1
    visited = {final_url}
    base_host = urlparse(final_url).hostname
    candidates = []

    for href in parser.links:
        if not CONTACT_PATTERN.search(href):
            continue

        target = urljoin(final_url, href).split("#")[0]
        target_parsed = urlparse(target)

        if target_parsed.scheme not in ("http", "https"):
            continue
        if target_parsed.hostname != base_host:
            continue
        if target in visited:
            continue

        visited.add(target)
        candidates.append(target)

        if len(candidates) >= MAX_CONTACT_PAGES:
            break

    # Fallback: common contact paths when the homepage has no useful links
    if not candidates:
        for path in ("/contact", "/contact-us", "/about"):
            target = urljoin(final_url, path)
            if target not in visited:
                visited.add(target)
                candidates.append(target)

    for page_url in candidates:
        page = fetch_page(page_url, retries=0)

        if page["error"] or not page["html"]:
            continue

        checked_pages += 1
        page_parser, page_emails = parse_page(page["html"])
        emails.extend(page_emails)

        if page_parser.contact_forms or page_parser.embedded_form:
            has_form = True
        if page_parser.contact_link:
            has_contact_link = True
        if page_parser.has_tel:
            has_tel = True

        time.sleep(random.uniform(0.3, 0.8))

    result["has_contact_form"] = has_form
    result["has_contact_link"] = has_contact_link
    result["has_click_to_call"] = has_tel

    ranked = clean_emails(emails, base_host)
    result["contact_email"] = ranked[0] if ranked else None

    # --- notes ---------------------------------------------------------
    notes = [f"Inspected homepage and {checked_pages - 1} internal page(s)."]

    if result["website_status"] == "restricted":
        notes.append("Access restricted; site may still be operational.")
    elif result["website_status"] == "not_found":
        notes.append("HTTP 404; verify manually.")
    elif result["website_status"] == "server_error":
        notes.append("Server error; retry before concluding.")

    if not result["contact_email"]:
        notes.append("No public email detected on inspected pages.")

    if not has_form:
        notes.append(
            "No contact form found in static HTML (may be JavaScript-loaded; "
            "verify manually before mentioning it to the client)."
        )

    if result["ssl_valid"] is False:
        notes.append("SSL certificate failed validation.")
    elif uses_https is False:
        notes.append("Final URL does not use HTTPS.")

    result["audit_notes"] = " ".join(notes)

    score_and_prioritize(result)
    return result


def audit_leads(leads):
    audited = []

    for index, lead in enumerate(leads, start=1):
        updated = dict(lead)

        try:
            updated.update(audit_website(lead.get("website")))
        except Exception as error:  # one bad site must not kill the batch
            updated.update(
                {
                    "website_status": "audit_error",
                    "audit_notes": f"Unexpected error: {type(error).__name__}",
                    "priority": "retry",
                }
            )

        audited.append(updated)

        print(
            f"[{index}/{len(leads)}] "
            f"{updated.get('company_name', 'Unknown')} -> "
            f"{updated['website_status']} | "
            f"priority={updated['priority']} | "
            f"score={updated.get('lead_score', 0)}"
        )

        if lead.get("website"):
            time.sleep(random.uniform(PAUSE_MIN, PAUSE_MAX))

    return audited