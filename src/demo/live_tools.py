"""Live-mode helpers: turn an uploaded file or a public web page into plain text.
These endpoints make no API calls and cost nothing. They only work when the server was started with DEMO_LIVE=1.
Optional libraries: pip install pypdf python-docx   (needed only for PDF and DOCX files)."""
import base64
import importlib.util
import ipaddress
import os
import re
import socket
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

MAX_FILE, MAX_PAGE, MAX_PDF_PAGES = 6_000_000, 3_000_000, 80
ALLOW_PRIVATE = os.environ.get("LIVE_ALLOW_PRIVATE") == "1"        # only for automated tests; never set it in normal use
UA = "Mozilla/5.0 (compatible; TrustAwareDemo/1.0; academic project)"


def capabilities():
    return {"pdf": importlib.util.find_spec("pypdf") is not None, "docx": importlib.util.find_spec("docx") is not None}


def tidy(text):
    text = text.replace("\r", "\n").replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return "\n".join(line.strip() for line in text.split("\n")).strip()


class _Page(HTMLParser):
    """Collects readable text. Prefers <article>, then <main>, then the whole body; skips menus, scripts and footers."""
    SKIP = {"script", "style", "nav", "header", "footer", "aside", "form", "noscript", "svg", "iframe", "button", "select"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article", "blockquote", "pre", "ul", "ol", "table"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.title = ""
        self.in_title = False
        self.parts = {"article": [], "main": [], "body": []}
        self.open = {"article": 0, "main": 0}

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.in_title = True
        if tag in self.SKIP:
            self.skip += 1
        if tag in self.open:
            self.open[tag] += 1
        if tag in self.BLOCK:
            self._add("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag in self.open and self.open[tag]:
            self.open[tag] -= 1
        if tag in self.BLOCK:
            self._add("\n")

    def _add(self, s):
        self.parts["body"].append(s)
        for k in ("article", "main"):
            if self.open[k]:
                self.parts[k].append(s)

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self._add(data)


def html_to_text(html):
    p = _Page()
    p.feed(html)
    chosen = ""
    for k in ("article", "main", "body"):
        t = tidy("".join(p.parts[k]))
        if len(t) >= 400 or (k == "body" and t):
            chosen = t
            break
    return tidy(p.title), chosen


def extract_bytes(name, data):
    ext = os.path.splitext(name.lower())[1]
    if ext in (".txt", ".md", ".text", ""):
        return "", tidy(data.decode("utf-8", errors="replace"))
    if ext in (".html", ".htm"):
        return html_to_text(data.decode("utf-8", errors="replace"))
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            raise HTTPException(422, "PDF files need one extra library. In the terminal run:  pip install pypdf   and restart the server.")
        try:
            rd = PdfReader(__import__("io").BytesIO(data))
            if rd.is_encrypted:
                raise HTTPException(422, "This PDF is password protected.")
            text = "\n\n".join((pg.extract_text() or "") for pg in rd.pages[:MAX_PDF_PAGES])
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(422, "This PDF could not be read. Copy the text out of it and paste it instead.")
        if len(text.strip()) < 50:
            raise HTTPException(422, "No text was found in this PDF (it may be a scanned image). Copy the text and paste it instead.")
        return "", tidy(text)
    if ext == ".docx":
        try:
            import docx
        except ImportError:
            raise HTTPException(422, "DOCX files need one extra library. In the terminal run:  pip install python-docx   and restart the server.")
        try:
            d = docx.Document(__import__("io").BytesIO(data))
            text = "\n".join(p.text for p in d.paragraphs) + "\n" + "\n".join(c.text for t in d.tables for r in t.rows for c in r.cells)
        except Exception:
            raise HTTPException(422, "This DOCX file could not be read. Copy the text and paste it instead.")
        return "", tidy(text)
    raise HTTPException(422, f"Files of type {ext} are not supported. Use TXT, PDF, DOCX or HTML, or paste the text.")


def check_public(url):
    """Refuse anything that is not an ordinary public web address (so the demo cannot be used to reach your own network)."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise HTTPException(400, "Enter a full web address that starts with http:// or https://")
    if ALLOW_PRIVATE:
        return
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise HTTPException(400, "That web address could not be found.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            raise HTTPException(400, "Only public web pages can be fetched.")


class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    check_public(url)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/pdf,text/plain;q=0.9,*/*;q=0.5"})
    try:
        with urllib.request.build_opener(_Redirect).open(req, timeout=20) as r:
            ctype = (r.headers.get("Content-Type") or "").lower()
            body = r.read(MAX_PAGE + 1)
            charset = r.headers.get_content_charset() or "utf-8"
            final = r.geturl()
    except urllib.error.HTTPError as e:
        raise HTTPException(502, f"The website answered with an error ({e.code}). Some sites block automatic downloads: open the page, copy the text and paste it instead.")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, "The page could not be downloaded. Check the address, or copy the text and paste it instead.")
    if len(body) > MAX_PAGE:
        raise HTTPException(413, "That page is too large.")
    if "pdf" in ctype or final.lower().split("?")[0].endswith(".pdf"):
        return extract_bytes("page.pdf", body)
    if "html" in ctype or "xml" in ctype or not ctype:
        return html_to_text(body.decode(charset, errors="replace"))
    if "text/plain" in ctype:
        return "", tidy(body.decode(charset, errors="replace"))
    raise HTTPException(422, "That address is not a web page or PDF.")


class FileIn(BaseModel):
    name: str
    data: str            # base64


class UrlIn(BaseModel):
    url: str


def make_router(is_live):
    router = APIRouter()

    def need_live():
        if not is_live():
            raise HTTPException(403, "Live mode is off. Start the server with DEMO_LIVE=1 to enable it.")

    @router.post("/api/extract")
    def extract(req: FileIn):
        need_live()
        try:
            raw = base64.b64decode(req.data, validate=False)
        except Exception:
            raise HTTPException(400, "The file could not be read.")
        if len(raw) > MAX_FILE:
            raise HTTPException(413, "That file is larger than 6 MB.")
        title, text = extract_bytes(req.name, raw)
        return {"name": req.name, "title": title, "text": text, "chars": len(text)}

    @router.post("/api/fetch")
    def fetch_page(req: UrlIn):
        need_live()
        title, text = fetch(req.url.strip())
        if len(text) < 200:
            raise HTTPException(422, "Very little text was found on that page. Copy the report text and paste it instead.")
        return {"url": req.url.strip(), "title": title, "text": text, "chars": len(text)}

    return router
