"""Minimal OpenAI-compatible Chat Completions client."""

import ipaddress
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from .spec import BuildError, unique_object


MAX_RESPONSE_BYTES = 512 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def is_loopback(host):
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class Model:
    def __init__(self, base_url, name, key_env, timeout):
        try:
            url = urllib.parse.urlsplit(base_url)
            url.port
        except ValueError as error:
            raise BuildError("invalid model base URL") from error
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username
                or url.password or "@" in url.netloc or url.query or url.fragment):
            raise BuildError("use a model base URL without credentials, query, or fragment")
        local = is_loopback(url.hostname)
        if url.scheme == "http" and not local:
            raise BuildError("remote model endpoints must use HTTPS")
        if not name.strip():
            raise BuildError("provide --model or AAC_MODEL for a model build")
        self.endpoint = base_url.rstrip("/") + "/chat/completions"
        self.name = name
        self.api_key = os.environ.get(key_env)
        self.timeout = timeout
        handlers = [NoRedirect()]
        if local:
            handlers.append(urllib.request.ProxyHandler({}))
        self.opener = urllib.request.build_opener(*handlers)

    def generate(self, system, spec, previous=None, feedback=None):
        builder_input = {key: value for key, value in spec.items() if key != "acceptance"}
        payload = {"specification": builder_input}
        if previous is not None:
            payload["previous_candidate"] = previous
        if feedback is not None:
            payload["build_feedback"] = feedback
        request_body = json.dumps({
            "model": self.name,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            "stream": False,
        }, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        request = urllib.request.Request(self.endpoint, data=request_body, headers=headers, method="POST")
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as error:
            error.close()
            raise BuildError(f"model endpoint returned HTTP {error.code}") from error
        except (OSError, ValueError, urllib.error.URLError) as error:
            raise BuildError("could not read the model endpoint response") from error
        if len(raw) > MAX_RESPONSE_BYTES:
            raise BuildError("model endpoint response exceeded 512 KiB")
        try:
            response = json.loads(raw, object_pairs_hook=unique_object)
            answer = response["choices"][0]["message"]["content"]
            if not isinstance(answer, str):
                raise ValueError("invalid content")
            return answer
        except (KeyError, ValueError, IndexError, TypeError, RecursionError) as error:
            raise BuildError("model endpoint returned an invalid Chat Completions response") from error
