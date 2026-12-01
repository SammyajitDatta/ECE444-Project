import ipaddress
import json
import re
import socket
from email.message import Message
from urllib.parse import urljoin, urlsplit

import certifi
import urllib3
from app.services.ai_gateway import html_document
from flask import abort
from werkzeug.exceptions import HTTPException

GLOBAL_UNICAST_V6 = ipaddress.ip_network("2000::/3")


def public_pool(url):
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").encode("idna").decode("ascii")
        secure = parsed.scheme == "https"
        port = parsed.port or (443 if secure else 80)
        if (
            parsed.scheme not in {"http", "https"}
            or not host
            or parsed.username is not None
            or port not in {80, 443}
            or "%" in host
            or "\\" in url
        ):
            raise ValueError
        answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        addresses = [ipaddress.ip_address(answer[4][0]) for answer in answers]
        if not addresses or any(
            not ip.is_global
            or ip.is_multicast
            or (
                ip.version == 6
                and (ip not in GLOBAL_UNICAST_V6 or ip.sixtofour or ip.teredo)
            )
            for ip in addresses
        ):
            raise ValueError
    except (UnicodeError, ValueError, OSError):
        abort(422, "Enter a reachable public HTTP or HTTPS posting URL.")
    ip = str(addresses[0])
    if secure:
        pool = urllib3.HTTPSConnectionPool(
            ip,
            port,
            server_hostname=host,
            assert_hostname=host,
            cert_reqs="CERT_REQUIRED",
            ca_certs=certifi.where(),
        )
    else:
        pool = urllib3.HTTPConnectionPool(ip, port)
    authority = f"[{host}]" if ":" in host else host
    if parsed.port:
        authority += f":{port}"
    return pool, authority, parsed


def fetch_page(url, accept, content_types):
    for _ in range(5):
        pool, host, parsed = public_pool(url)
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        try:
            with (
                pool,
                pool.urlopen(
                    "GET",
                    path,
                    headers={
                        "Host": host,
                        "Accept": accept,
                        "Accept-Encoding": "identity",
                        "User-Agent": "ApplyPilot/1.0",
                    },
                    redirect=False,
                    retries=False,
                    preload_content=False,
                    timeout=urllib3.Timeout(connect=4, read=8),
                ) as response,
            ):
                if response.status in {
                    301,
                    302,
                    303,
                    307,
                    308,
                } and response.headers.get("Location"):
                    url = urljoin(url, response.headers["Location"])
                    continue
                if response.status != 200:
                    abort(
                        422,
                        "The posting site did not provide the page. Upload a saved copy.",
                    )
                mime = Message()
                mime["content-type"] = response.headers.get("Content-Type", "")
                if mime.get_content_type() not in content_types:
                    abort(422, "The link did not return the expected job posting format.")
                limit = 5 * 1024 * 1024
                data = response.read(limit + 1)
                if len(data) > limit:
                    abort(413, "The public posting exceeds 5 MiB.")
                return data.decode(mime.get_content_charset() or "utf-8", errors="replace"), url
        except (OSError, ValueError, LookupError, urllib3.exceptions.HTTPError):
            abort(422, "Could not read the public posting. Upload a saved copy.")
    abort(422, "The job posting redirected too many times. Upload a saved copy.")


def amd_pay_metadata(url, job_id):
    # The career site can render its header from the requisition's public JSON record.
    try:
        raw, final_url = fetch_page(url, "application/json", {"application/json"})
        if urlsplit(final_url).hostname != "careers.amd.com":
            return ""
        record = json.loads(raw)
        if isinstance(record, dict):
            record = record.get("job", record)
        if isinstance(record, dict):
            record = record.get("data", record)
        if not isinstance(record, dict):
            return ""
        identifiers = [str(record.get(key, "")) for key in ("req_id", "id", "slug", "reference_number")]
        if not any(re.fullmatch(r"(?:\d{4}-)?" + job_id, value) for value in identifiers):
            return ""
        fields = {key: value for key, value in record.items() if re.search(
            r"salary|compensation|hiring.?target|custom.?field|pay.?range", key, re.I
        )}
        if fields:
            evidence = json.dumps(fields, ensure_ascii=False)
            if len(evidence) <= 16000:
                return evidence
    except (HTTPException, ValueError, RecursionError):
        pass  # The original posting is still usable when the supplementary feed is unavailable.
    return ""


def fetch_posting(url):
    raw, url = fetch_page(url, "text/html", {"text/html", "application/xhtml+xml"})
    document = html_document(raw)
    parsed = urlsplit(url)
    job = re.fullmatch(r"/(?:careers-home/)?jobs/(\d+)/?", parsed.path)
    if parsed.hostname == "careers.amd.com" and job and not re.search(
        r"(?:CAD|USD|EUR)\s*[$€]?\s*[\d,.]+\s*/(?:yr|hr|year|hour)", document["text"], re.I
    ):
        job_id = job[1]
        metadata = amd_pay_metadata(f"https://careers.amd.com/api/jobs/{job_id}?lang=en-us", job_id)
        if metadata and len(document["text"]) + len(metadata) + 32 <= 160000:
            document["text"] += "\nPosting metadata:\n" + metadata
    return document, url
