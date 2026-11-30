#!/usr/bin/env python3
from __future__ import annotations

import html
import re
import urllib.request
import xml.etree.ElementTree as ET
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, build_opener
from urllib.parse import urlsplit
from time import time_ns

HOST = "pomerol.trade"
BASE = f"https://{HOST}"
KEY = "6ef27e4a81efe1ff6c679ee852d012f2"
UA = "SEO-Monitor/2.0 (+https://pomerol.trade/)"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def verify_home_redirect(url: str, expected_location: str) -> None:
    cache_key = f"seo_monitor={time_ns()}"
    separator = "&" if "?" in url else "?"
    original_url = f"{url}{separator}{cache_key}"
    expected_location = f"{expected_location}?{cache_key}"
    opener = build_opener(NoRedirect)
    current_url = original_url
    redirects: list[tuple[int, str, str]] = []
    for _ in range(5):
        request = urllib.request.Request(current_url, headers={"User-Agent": UA, "Cache-Control": "no-cache"})
        try:
            response = opener.open(request, timeout=25)
        except HTTPError as error:
            response = error
        location = response.headers.get("Location", "")
        if response.code not in (301, 302, 303, 307, 308) or not location:
            break
        redirects.append((response.code, current_url, location))
        if location == expected_location:
            if response.code != 308:
                raise RuntimeError(f"{current_url}: expected final HTTP 308 to {expected_location}, got HTTP {response.code}")
            return
        # Cloudflare first canonicalizes www to the apex while preserving the
        # path and query. The apex then applies the app's /index.html -> /en/
        # redirect. Validate this intermediate hop instead of requiring a
        # single redirect from www directly to the localized homepage.
        source = urlsplit(current_url)
        target = urlsplit(location)
        if not (
            response.code == 301
            and source.hostname == f"www.{HOST}"
            and target.hostname == HOST
            and target.path == source.path
            and target.query == source.query
        ):
            raise RuntimeError(f"{current_url}: unexpected intermediate HTTP {response.code} redirect to {location}")
        current_url = location
    chain = " -> ".join(f"HTTP {code} {source} => {target}" for code, source, target in redirects)
    raise RuntimeError(f"{original_url}: expected final HTTP 308 to {expected_location}; redirect chain: {chain or '(none)'}")


def fetch(url: str, user_agent: str = UA) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": user_agent, "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=25) as response:
        if response.status != 200:
            raise RuntimeError(f"{url}: HTTP {response.status}")
        return response.read().decode("utf-8", "replace")


class MetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.titles: list[str] = []
        self.h1s: list[str] = []
        self.descriptions: list[str] = []
        self.robots: list[str] = []
        self.canonicals: list[str] = []
        self._title_open = False
        self._h1_depth = 0
        self._title_parts: list[str] = []
        self._h1_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.lower(): value or "" for key, value in attrs}
        if tag.lower() == "title":
            self._title_open = True
            self._title_parts = []
            self.titles.append("")
        elif tag.lower() == "h1":
            self._h1_depth += 1
            if self._h1_depth == 1:
                self._h1_parts = []
                self.h1s.append("")
        elif tag.lower() == "meta":
            name = values.get("name", "").lower()
            if name == "description":
                self.descriptions.append(values.get("content", "").strip())
            elif name == "robots":
                self.robots.append(values.get("content", "").strip())
        elif tag.lower() == "link" and "canonical" in values.get("rel", "").lower().split():
            self.canonicals.append(values.get("href", "").strip())

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title" and self._title_open:
            self.titles[-1] = " ".join("".join(self._title_parts).split())
            self._title_open = False
        elif tag.lower() == "h1" and self._h1_depth:
            self._h1_depth -= 1
            if self._h1_depth == 0:
                self.h1s[-1] = " ".join("".join(self._h1_parts).split())

    def handle_data(self, data: str) -> None:
        if self._title_open:
            self._title_parts.append(data)
        if self._h1_depth:
            self._h1_parts.append(data)


def normalize_url(value: str) -> tuple[str, str, str, str, str]:
    parsed = urlsplit(value)
    path = parsed.path.rstrip("/") or "/"
    return parsed.scheme.lower(), parsed.hostname.lower() if parsed.hostname else "", str(parsed.port or ""), path, parsed.query


def inspect(url: str) -> tuple[str, MetadataParser, list[str]]:
    html = fetch(url)
    page = MetadataParser()
    page.feed(html)
    issues = []
    if len(page.titles) != 1 or not page.titles[0]:
        issues.append("title must appear exactly once and be non-empty")
    if len(page.h1s) != 1 or not page.h1s[0]:
        issues.append("H1 must appear exactly once and be non-empty")
    if len(page.descriptions) != 1 or not page.descriptions[0]:
        issues.append("meta description must appear exactly once and be non-empty")
    if len(page.canonicals) != 1 or not page.canonicals[0]:
        issues.append("canonical must appear exactly once and be non-empty")
    elif normalize_url(page.canonicals[0]) != normalize_url(url):
        issues.append("canonical does not match sitemap URL")
    if any(re.search(r"\bnoindex\b", item, re.IGNORECASE) for item in page.robots):
        issues.append("sitemap URL is marked noindex")
    return url, page, issues


robots = fetch(f"{BASE}/robots.txt")
llms = fetch(f"{BASE}/llms.txt")
contact_paths = ("", "es/", "ja/", "pt/", "ru/", "zh/")
contact_pages = {locale or "en": fetch(f"{BASE}/{locale}contact/") for locale in contact_paths}
contact = contact_pages["en"]
key_file = fetch(f"{BASE}/{KEY}.txt").strip()
verify_home_redirect(f"{BASE}/", f"{BASE}/en/")
verify_home_redirect("https://www.pomerol.trade/", f"{BASE}/en/")
verify_home_redirect(f"{BASE}/index.html", f"{BASE}/en/")
verify_home_redirect("https://www.pomerol.trade/index.html", f"{BASE}/en/")
if key_file != KEY:
    raise RuntimeError("IndexNow key verification file does not match")
if not re.search(r"(?im)^sitemap:\s*https://pomerol\.trade/sitemap\.xml\s*$", robots):
    raise RuntimeError("robots.txt does not declare the production sitemap")
if not re.search(r"(?im)^Content-Signal:\s*search=yes,\s*ai-input=yes,\s*ai-train=no\s*$", robots):
    raise RuntimeError("robots.txt must allow search and AI input while blocking AI training")
if not re.search(r"OAI-SearchBot|Claude-SearchBot|PerplexityBot", robots):
    raise RuntimeError("robots.txt does not include AI search crawlers")
for crawler in ("360Spider", "Sogou web spider", "Sogou inst spider"):
    if f"user-agent: {crawler}".lower() not in robots.lower():
        raise RuntimeError(f"robots.txt does not explicitly allow {crawler}")
if not re.search(r"(?ims)^User-agent:\s*Applebot\s*$[\s\S]*?^Allow:\s*/\s*$", robots):
    raise RuntimeError("robots.txt does not explicitly allow Applebot search")
if not re.search(r"(?ims)^User-agent:\s*Applebot-Extended\s*$[\s\S]*?^Disallow:\s*/\s*$", robots):
    raise RuntimeError("robots.txt does not explicitly block Applebot-Extended training")
if not llms.strip():
    raise RuntimeError("llms.txt is empty")
if "not evidence of completed customer projects" not in llms:
    raise RuntimeError("llms.txt must disclose that illustrative sourcing scenarios are not verified completed customer projects")
for required in (f"{BASE}/contact/", f"{BASE}/zh/contact/", f"{BASE}/sitemap.xml"):
    if required not in llms:
        raise RuntimeError(f"llms.txt is missing the public discovery URL {required}")
CONTACT_LABELS = {
    "en": ("Phone / WeChat:", "Direct email:", "Business email:"),
    "zh": ("电话 / 微信：", "联系邮箱：", "业务邮箱："),
    "ja": ("電話 / WeChat：", "連絡用メール：", "業務用メール："),
    "ru": ("Телефон / WeChat:", "Прямой email:", "Рабочий email:"),
    "es": ("Teléfono / WeChat:", "Correo directo:", "Correo comercial:"),
    "pt": ("Telefone / WeChat:", "E-mail direto:", "E-mail comercial:"),
}


def normalize_contact_label(value: str) -> str:
    return re.sub(r"[\W_]+", "", value.casefold())


def verify_footer_contact_labels(document: str, locale: str, url: str) -> None:
    footer_match = re.search(r"<footer\b[^>]*>([\s\S]*?)</footer>", document, re.IGNORECASE)
    if not footer_match:
        raise RuntimeError(f"{url}: footer not found")

    labels = CONTACT_LABELS[locale.rstrip("/").split("-", 1)[0]]
    footer = footer_match.group(1)
    targets = [
        ("tel:+8613923387986", labels[0]),
        ("mailto:abd.yusuf.ibrahim.mustafa@gmail.com", labels[1]),
    ]
    if "mailto:contact@pomerol.trade" in footer.casefold():
        targets.append(("mailto:contact@pomerol.trade", labels[2]))
    for href, label in targets:
        anchor_pattern = re.compile(
            r"""<a\b[^>]*\bhref=["']""" + re.escape(href) + r"""["'][^>]*>(.*?)</a>""",
            re.IGNORECASE | re.DOTALL,
        )
        matches = anchor_pattern.findall(footer)
        if len(matches) != 1:
            raise RuntimeError(f"{url}: expected one footer link for {href}, found {len(matches)}")
        visible = html.unescape(re.sub(r"<[^>]+>", " ", matches[0]))
        occurrences = normalize_contact_label(visible).count(normalize_contact_label(label))
        if occurrences != 1:
            raise RuntimeError(
                f"{url}: expected exactly one {label!r} label for {href}, found {occurrences}"
            )

for locale, page in contact_pages.items():
    if "abd.yusuf.ibrahim.mustafa@gmail.com" not in page or "contact@pomerol.trade" not in page or not re.search(r"139\D*2338\D*7986", page) or "Nicole" not in page:
        raise RuntimeError(f"{locale} contact page does not contain Nicole’s unified contact details and business email")
    verify_footer_contact_labels(
        page, locale, f"{BASE}/{locale if locale != 'en' else ''}contact/"
    )

# Keep homepage and the focused sourcing-agent landing page aligned with their separate search intents.
for url, keyword in [
    (f"{BASE}/en/", "China product sourcing"),
    (f"{BASE}/china-sourcing-agent/", "China sourcing agent"),
]:
    _, page, issues = inspect(url)
    if issues:
        raise RuntimeError(f"{url}: {'; '.join(issues)}")
    if keyword.casefold() not in page.titles[0].casefold() or keyword.casefold() not in page.h1s[0].casefold():
        raise RuntimeError(f"{url}: title and H1 must cover {keyword!r}")
    if url == f"{BASE}/china-sourcing-agent/":
        verify_footer_contact_labels(fetch(url), "en", url)
    if url == f"{BASE}/en/" and "Pomerol International" not in page.titles[0]:
        raise RuntimeError(f"{url}: homepage title must use the distinct Pomerol International brand")

pending = deque([f"{BASE}/sitemap.xml"])
visited: set[str] = set()
urls: set[str] = set()
while pending:
    sitemap_url = pending.popleft()
    if sitemap_url in visited:
        continue
    visited.add(sitemap_url)
    root = ET.fromstring(fetch(sitemap_url))
    kind = root.tag.rsplit("}", 1)[-1]
    sitemap_ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    if kind == "sitemapindex":
        for node in root.findall(f"./{sitemap_ns}sitemap/{sitemap_ns}loc"):
            if node.text:
                pending.append(node.text.strip())
    elif kind == "urlset":
        for node in root.findall(f"./{sitemap_ns}url/{sitemap_ns}loc"):
            if node.text and node.text.strip().startswith(f"{BASE}/"):
                urls.add(node.text.strip())

if not urls:
    raise RuntimeError("Sitemap contains no canonical pomerol.trade URLs")
for url in urls:
    if urlsplit(url).hostname != HOST:
        raise RuntimeError(f"Non-canonical sitemap host: {url}")

failures: list[str] = []
titles: dict[str, list[str]] = {}
with ThreadPoolExecutor(max_workers=12) as executor:
    futures = [executor.submit(inspect, url) for url in sorted(urls)]
    for future in as_completed(futures):
        try:
            url, page, issues = future.result()
            if issues:
                failures.append(f"{url}: {'; '.join(issues)}")
            if page.titles and page.titles[0]:
                titles.setdefault(page.titles[0], []).append(url)
        except Exception as error:
            failures.append(str(error))
for title, matching_urls in titles.items():
    if len(matching_urls) > 1:
        failures.append(f"duplicate title {title!r}: {', '.join(sorted(matching_urls))}")
if failures:
    raise RuntimeError(f"Sitemap SEO checks failed ({len(failures)}):\n" + "\n".join(failures[:30]))

for bot in ("Googlebot", "bingbot", "360Spider", "Sogou web spider/4.0", "Sogou inst spider/4.0", "OAI-SearchBot", "Claude-SearchBot", "PerplexityBot"):
    fetch(f"{BASE}/", bot)

print(f"{HOST}: robots, llms, {len(urls)} sitemap pages, unique titles, H1, descriptions, canonicals, indexability, contact, and search-intent checks passed")



