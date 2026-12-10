"""Cliente HTTP mínimo con la librería estándar, inyectable en pruebas."""
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable, Optional


@dataclass
class Response:
    status: int
    body: dict


Transport = Callable[[str, str, dict, Optional[bytes]], Response]


def urllib_transport(method: str, url: str, headers: dict, data: Optional[bytes]) -> Response:
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read()
            return Response(resp.status, json.loads(raw) if raw else {})
    except urllib.error.HTTPError as err:
        raw = err.read()
        try:
            body = json.loads(raw) if raw else {}
        except ValueError:
            body = {"message": raw.decode("utf-8", "replace")}
        return Response(err.code, body)
