"""Copyable standard-library client for the refund review API."""
import json
from urllib.parse import urlparse
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener


class RefuseRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        raise HTTPError(request.full_url, code, "Use the final deployment URL. Redirects are disabled to protect the workspace token.", headers, response)


class ReplayDesk:
    def __init__(self, base_url, token=""):
        parsed = urlparse(base_url)
        if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Use a deployment base URL without credentials, query parameters or a fragment.")
        if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1")):
            raise ValueError("Use HTTPS for remote installations.")
        self.base_url = base_url.rstrip("/")
        self.token = token

    def submit(self, evidence):
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        request = Request(self.base_url + "/api/reviews", data=json.dumps(evidence, separators=(",", ":")).encode(), headers=headers)
        with build_opener(RefuseRedirects()).open(request, timeout=20) as response:
            return json.load(response)
