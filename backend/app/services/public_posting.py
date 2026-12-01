import ipaddress
import socket
from email.message import Message
from urllib.parse import urljoin, urlsplit

import certifi
import urllib3
from app.services.ai_gateway import html_document
from flask import abort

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


def fetch_posting(url):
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
                        "Accept": "text/html",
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
                if mime.get_content_type() not in {
                    "text/html",
                    "application/xhtml+xml",
                }:
                    abort(422, "The link must lead to a job posting in HTML.")
                limit = 5 * 1024 * 1024
                data = response.read(limit + 1)
                if len(data) > limit:
                    abort(413, "The public posting exceeds 5 MiB.")
                return html_document(
                    data.decode(mime.get_content_charset() or "utf-8", errors="replace")
                ), url
        except (OSError, ValueError, LookupError, urllib3.exceptions.HTTPError):
            abort(422, "Could not read the public posting. Upload a saved copy.")
    abort(422, "The job posting redirected too many times. Upload a saved copy.")
