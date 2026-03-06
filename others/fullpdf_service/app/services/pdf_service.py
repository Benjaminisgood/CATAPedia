from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

import httpx
from PyPDF2 import PdfReader  # type: ignore

from app.core.config import Settings
from app.services.agent_browser import AgentBrowserClient, AgentBrowserError

DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
PDF_MAGIC = b"%PDF"
REF_PATTERNS = [
    re.compile(r"ref=(e\d+)", re.IGNORECASE),
    re.compile(r"\[(e\d+)\]", re.IGNORECASE),
]
URL_RE = re.compile(r"https?://[^\s'\"<>]+", re.IGNORECASE)
BLOCKED_PDF_TEXT_MARKERS = (
    "there was a problem providing the content you requested",
    "please contact our support team",
    "access denied",
    "forbidden",
    "service unavailable",
    "temporarily unavailable",
    "robot",
    "captcha",
)
ELSEVIER_PII_RE = re.compile(r"(?:^|[^A-Z0-9])(S[0-9A-Z]{15,20})(?:$|[^A-Z0-9])", re.IGNORECASE)
DOI_PROVIDER_PREFIX = {
    "elsevier": ("10.1016/",),
    "springer": ("10.1038/", "10.1007/"),
}

PDF_LINK_EXTRACT_SCRIPT = r"""
(() => {
  const out = new Set();
  const add = (value) => {
    if (!value || typeof value !== "string") return;
    try {
      const url = new URL(value, location.href).href;
      const low = url.toLowerCase();
      if (low.startsWith("http") && (
        low.includes(".pdf") ||
        low.includes("pdf") ||
        low.includes("download")
      )) {
        out.add(url);
      }
    } catch (_) {}
  };

  const pdfMeta = document.querySelector('meta[name="citation_pdf_url"]')?.content;
  add(pdfMeta);

  const links = document.querySelectorAll("a[href], link[href], iframe[src], embed[src]");
  for (const el of links) {
    add(el.getAttribute("href") || el.getAttribute("src"));
  }

  return Array.from(out);
})()
""".strip()


class PdfDownloadError(RuntimeError):
    """Raised when PDF retrieval fails."""


@dataclass(slots=True)
class PdfFetchResult:
    doi: str
    normalized_doi: str
    file_name: str
    file_path: Path
    file_size: int
    source_url: str | None
    from_cache: bool
    strategy: str


class PdfDownloadService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.browser = AgentBrowserClient(settings=settings)
        self.download_dir = settings.download_dir
        self.download_dir.mkdir(parents=True, exist_ok=True)

    def fetch_pdf_by_doi(self, doi: str, force: bool = False) -> PdfFetchResult:
        normalized_doi = normalize_doi(doi)
        file_name = f"{doi_to_filename(normalized_doi)}.pdf"
        output_path = self.download_dir / file_name

        if output_path.exists() and not force:
            if is_valid_pdf(output_path):
                blocked_reason = self._blocked_pdf_reason(output_path)
                if blocked_reason is None:
                    return PdfFetchResult(
                        doi=doi,
                        normalized_doi=normalized_doi,
                        file_name=file_name,
                        file_path=output_path,
                        file_size=output_path.stat().st_size,
                        source_url=None,
                        from_cache=True,
                        strategy="cache",
                    )
            output_path.unlink(missing_ok=True)

        self.browser.ensure_available()

        session = f"{self.settings.agent_browser_session_prefix}-{os.urandom(4).hex()}"
        # Keep DOI slash unescaped for clearer DOI resolver behavior.
        doi_url = f"https://doi.org/{quote(normalized_doi, safe='/')}"

        source_url: str | None = None

        try:
            self.browser.open_url(session, doi_url)
            self.browser.wait_ms(session, 350)
            self.browser.wait_for_load(session, self.settings.browser_wait_load_state)
            self.browser.wait_ms(session, self.settings.browser_wait_after_click_ms)

            source_url = self.browser.get_current_url(session) or doi_url
            browser_candidates = self._collect_candidate_urls(session=session, current_url=source_url)
            api_candidates = self._collect_api_candidates(normalized_doi)
            candidates = prioritize_urls(api_candidates + browser_candidates)

            downloaded_from = self._download_from_candidates(
                candidates=candidates,
                target_path=output_path,
                referer=source_url,
                doi=normalized_doi,
            )
            if downloaded_from:
                return PdfFetchResult(
                    doi=doi,
                    normalized_doi=normalized_doi,
                    file_name=file_name,
                    file_path=output_path,
                    file_size=output_path.stat().st_size,
                    source_url=downloaded_from,
                    from_cache=False,
                    strategy="candidate-url",
                )

            if self.settings.allow_page_pdf_fallback:
                self.browser.save_page_pdf(session, str(output_path))
                if not is_valid_pdf(output_path):
                    raise PdfDownloadError("agent-browser 页面导出 PDF 失败，文件无效。")

                blocked_reason = self._blocked_pdf_reason(output_path)
                if blocked_reason is not None:
                    output_path.unlink(missing_ok=True)
                    raise PdfDownloadError(
                        "命中页面 PDF fallback，但内容疑似平台拦截页，已拒绝返回。"
                        f" 触发关键词: {blocked_reason}"
                    )

                return PdfFetchResult(
                    doi=doi,
                    normalized_doi=normalized_doi,
                    file_name=file_name,
                    file_path=output_path,
                    file_size=output_path.stat().st_size,
                    source_url=source_url,
                    from_cache=False,
                    strategy="page-pdf-fallback",
                )

            raise PdfDownloadError(
                "未获取到可用论文 PDF。当前 DOI 可能被期刊平台反爬/权限策略拦截，"
                "或需要机构登录态/API 凭据。"
            )
        except AgentBrowserError as exc:
            raise PdfDownloadError(str(exc)) from exc
        finally:
            try:
                self.browser.close_session(session)
            except AgentBrowserError:
                pass

    def _collect_candidate_urls(self, session: str, current_url: str) -> list[str]:
        candidates: list[str] = []
        seen: set[str] = set()

        def add(url: str | None) -> None:
            if not url or not url.startswith(("http://", "https://")):
                return
            if url in seen:
                return
            seen.add(url)
            candidates.append(url)

        add(current_url)

        for url in self._extract_urls_from_page(session):
            add(url)

        try:
            snapshot_text = self.browser.snapshot(session)
            refs = extract_pdf_refs(snapshot_text)
        except AgentBrowserError:
            refs = []

        for ref in refs[: self.settings.max_pdf_candidates]:
            try:
                self.browser.click_ref(session, ref)
                self.browser.wait_for_load(session, self.settings.browser_wait_load_state)
                self.browser.wait_ms(session, self.settings.browser_wait_after_click_ms)
            except AgentBrowserError:
                continue

            add(self.browser.get_current_url(session))
            for url in self._extract_urls_from_page(session):
                add(url)

            self.browser.back(session)
            self.browser.wait_ms(session, 300)

        # 更可能是 PDF 的链接优先尝试。
        candidates.sort(key=lambda u: (0 if looks_like_pdf_url(u) else 1, len(u)))
        return candidates[: self.settings.max_pdf_candidates]

    def _extract_urls_from_page(self, session: str) -> list[str]:
        try:
            value = self.browser.eval_script(session, PDF_LINK_EXTRACT_SCRIPT)
        except AgentBrowserError:
            return []
        urls = extract_urls(value)
        return [url for url in urls if url.startswith(("http://", "https://"))]

    def _download_from_candidates(
        self,
        candidates: list[str],
        target_path: Path,
        referer: str | None,
        doi: str,
    ) -> str | None:
        for url in candidates:
            if not self._download_pdf_url(url=url, target_path=target_path, referer=referer, doi=doi):
                continue
            blocked_reason = self._blocked_pdf_reason(target_path)
            if blocked_reason is not None:
                target_path.unlink(missing_ok=True)
                continue
            return url
        return None

    def _download_pdf_url(self, url: str, target_path: Path, referer: str | None, doi: str) -> bool:
        headers = self._build_download_headers(url=url, referer=referer, doi=doi)

        tmp_fd, tmp_name = tempfile.mkstemp(prefix="pdfdl-", suffix=".tmp", dir=str(target_path.parent))
        os.close(tmp_fd)
        tmp_path = Path(tmp_name)

        try:
            with httpx.Client(
                timeout=self.settings.request_timeout_seconds,
                follow_redirects=True,
                headers=headers,
            ) as client:
                with client.stream("GET", url) as response:
                    if response.status_code >= 400:
                        return False

                    content_type = (response.headers.get("content-type") or "").lower()
                    first_bytes = b""
                    with tmp_path.open("wb") as handle:
                        for chunk in response.iter_bytes():
                            if not chunk:
                                continue
                            if len(first_bytes) < 16:
                                need = 16 - len(first_bytes)
                                first_bytes += chunk[:need]
                            handle.write(chunk)

            is_pdf = ("pdf" in content_type) or first_bytes.startswith(PDF_MAGIC)
            if not is_pdf:
                return False

            tmp_path.replace(target_path)
            return True
        except (httpx.HTTPError, OSError):
            return False
        finally:
            if tmp_path.exists() and tmp_path != target_path:
                tmp_path.unlink(missing_ok=True)

    def _build_download_headers(self, url: str, referer: str | None, doi: str) -> dict[str, str]:
        headers = {"User-Agent": self.settings.request_user_agent, "Accept": "application/pdf,*/*"}
        if referer:
            headers["Referer"] = referer

        low = url.lower()
        if (
            self.settings.elsevier_api_key
            and ("elsevier.com" in low or "sciencedirect.com" in low or doi.startswith("10.1016/"))
        ):
            headers["X-ELS-APIKey"] = self.settings.elsevier_api_key
        return headers

    def _collect_api_candidates(self, doi: str) -> list[str]:
        primary = guess_provider_by_doi(doi)
        candidates: list[str] = []
        if primary == "elsevier":
            candidates.extend(self._collect_elsevier_api_candidates(doi))
        elif primary == "springer":
            candidates.extend(self._collect_springer_api_candidates(doi))
        else:
            # Unknown prefix: try what is configured, but keep volume bounded.
            if self.settings.elsevier_api_key:
                candidates.extend(self._collect_elsevier_api_candidates(doi))
            if self.settings.springer_open_access_key or self.settings.springer_meta_api_key:
                candidates.extend(self._collect_springer_api_candidates(doi))
        return prioritize_urls(candidates)

    def _collect_springer_api_candidates(self, doi: str) -> list[str]:
        out: list[str] = []
        headers = {"User-Agent": self.settings.request_user_agent, "Accept": "application/json"}

        with httpx.Client(timeout=self.settings.request_timeout_seconds, follow_redirects=True) as client:
            if self.settings.springer_open_access_key:
                try:
                    response = client.get(
                        self.settings.springer_open_access_api_base,
                        params={"q": f"doi:{doi}", "api_key": self.settings.springer_open_access_key},
                        headers=headers,
                    )
                    if response.status_code == 200:
                        payload = response.json()
                        out.extend(extract_springer_urls(payload))
                except (httpx.HTTPError, ValueError, TypeError):
                    pass

            if self.settings.springer_meta_api_key:
                try:
                    response = client.get(
                        self.settings.springer_meta_api_base,
                        params={"q": f"doi:{doi}", "api_key": self.settings.springer_meta_api_key},
                        headers=headers,
                    )
                    if response.status_code == 200:
                        payload = response.json()
                        out.extend(extract_springer_urls(payload))
                except (httpx.HTTPError, ValueError, TypeError):
                    pass

        return prioritize_urls(out)

    def _collect_elsevier_api_candidates(self, doi: str) -> list[str]:
        if not self.settings.elsevier_api_key:
            return []

        endpoint = f"https://api.elsevier.com/content/article/doi/{quote(doi, safe='')}"
        headers = {
            "User-Agent": self.settings.request_user_agent,
            "Accept": "application/json, application/xml;q=0.9",
            "X-ELS-APIKey": self.settings.elsevier_api_key,
        }
        params = {"view": "FULL"}

        out: list[str] = []
        try:
            with httpx.Client(timeout=self.settings.request_timeout_seconds, follow_redirects=True) as client:
                response = client.get(endpoint, headers=headers, params=params)
            if response.status_code != 200:
                return []

            try:
                payload = response.json()
                out.extend(extract_urls(payload))
                pii = find_elsevier_pii(payload)
            except ValueError:
                payload = response.text
                out.extend(extract_urls(payload))
                pii = find_elsevier_pii(payload)

            if pii:
                out.extend(
                    [
                        f"https://www.sciencedirect.com/science/article/pii/{pii}/pdf",
                        f"https://www.sciencedirect.com/science/article/pii/{pii}/pdfft",
                        f"https://www.sciencedirect.com/science/article/pii/{pii}",
                        f"https://api.elsevier.com/content/article/pii/{pii}?httpAccept=application/pdf",
                    ]
                )
        except (httpx.HTTPError, TypeError):
            return []

        return prioritize_urls(out)

    def _blocked_pdf_reason(self, path: Path) -> str | None:
        if not self.settings.reject_blocked_pdf:
            return None

        text = extract_pdf_text(path=path, max_pages=2, max_chars=8000).lower()
        if not text:
            return None

        for marker in BLOCKED_PDF_TEXT_MARKERS:
            if marker in text:
                return marker
        return None


def normalize_doi(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        raise ValueError("DOI 不能为空")

    lowered = text.lower()
    if lowered.startswith("https://doi.org/"):
        text = text[16:]
    elif lowered.startswith("http://doi.org/"):
        text = text[15:]
    elif lowered.startswith("doi:"):
        text = text[4:]

    text = unquote(text).strip().rstrip(".,;)")

    if not DOI_PATTERN.match(text):
        raise ValueError(f"无效 DOI：{raw}")

    return text


def doi_to_filename(doi: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9._-]+", "_", doi.lower()).strip("._")
    return safe[:180] if len(safe) > 180 else safe


def is_valid_pdf(path: Path) -> bool:
    if not path.exists() or path.stat().st_size < 4:
        return False
    with path.open("rb") as handle:
        return handle.read(4) == PDF_MAGIC


def extract_pdf_refs(snapshot_text: str) -> list[str]:
    refs: list[str] = []
    seen: set[str] = set()

    for line in snapshot_text.splitlines():
        lower = line.lower()
        if "pdf" not in lower and "download" not in lower:
            continue

        for pattern in REF_PATTERNS:
            for ref in pattern.findall(line):
                normalized = ref.lower()
                if normalized not in seen:
                    seen.add(normalized)
                    refs.append(normalized)

    return refs


def extract_urls(value: Any) -> list[str]:
    if value is None:
        return []

    collected: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, str):
            collected.extend(URL_RE.findall(node))
            return
        if isinstance(node, dict):
            for item in node.values():
                walk(item)
            return
        if isinstance(node, list):
            for item in node:
                walk(item)

    walk(value)

    # 去重并保持顺序
    deduped: list[str] = []
    seen: set[str] = set()
    for url in collected:
        if url not in seen:
            seen.add(url)
            deduped.append(url)
    return deduped


def looks_like_pdf_url(url: str) -> bool:
    low = url.lower()
    return ".pdf" in low or "pdf" in low or "download" in low


def extract_pdf_text(path: Path, max_pages: int = 2, max_chars: int = 8000) -> str:
    try:
        reader = PdfReader(str(path))
    except Exception:
        return ""

    parts: list[str] = []
    pages = min(max_pages, len(reader.pages))
    for idx in range(pages):
        try:
            text = reader.pages[idx].extract_text() or ""
        except Exception:
            continue
        if text:
            parts.append(text)
        current = "\n".join(parts)
        if len(current) >= max_chars:
            return current[:max_chars]
    return "\n".join(parts)[:max_chars]


def guess_provider_by_doi(doi: str) -> str | None:
    for provider, prefixes in DOI_PROVIDER_PREFIX.items():
        if doi.startswith(prefixes):
            return provider
    return None


def prioritize_urls(urls: list[str]) -> list[str]:
    deduped: list[str] = []
    seen: set[str] = set()
    for url in urls:
        if not isinstance(url, str):
            continue
        if not url.startswith(("http://", "https://")):
            continue
        if url in seen:
            continue
        seen.add(url)
        deduped.append(url)
    deduped.sort(key=lambda u: (0 if looks_like_pdf_url(u) else 1, len(u)))
    return deduped


def extract_springer_urls(payload: Any) -> list[str]:
    candidates: list[str] = []
    if isinstance(payload, dict):
        records = payload.get("records")
        if isinstance(records, list):
            for record in records:
                if not isinstance(record, dict):
                    continue
                entries = record.get("url")
                if not isinstance(entries, list):
                    continue
                for entry in entries:
                    if not isinstance(entry, dict):
                        continue
                    value = entry.get("value")
                    if isinstance(value, str):
                        candidates.append(value)
    candidates.extend(extract_urls(payload))
    return candidates


def find_elsevier_pii(payload: Any) -> str | None:
    values: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, str):
            values.append(node)
            return
        if isinstance(node, dict):
            for key, value in node.items():
                if isinstance(key, str) and key.lower().endswith("pii") and isinstance(value, str):
                    values.append(value)
                walk(value)
            return
        if isinstance(node, list):
            for item in node:
                walk(item)

    walk(payload)
    for value in values:
        text = value.strip()
        if text.upper().startswith("PII:"):
            text = text[4:].strip()
        if text and text.upper().startswith("S") and 16 <= len(text) <= 22:
            return text
        match = ELSEVIER_PII_RE.search(value)
        if match:
            return match.group(1)
    return None
