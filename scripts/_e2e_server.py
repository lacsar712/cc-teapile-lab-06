#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地 E2E 用线程化 WSGI 服务器（-I 隔离，显式补 user site）。"""
import os
import site
import sys
import threading
from pathlib import Path
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

for _p in site.getusersitepackages(), *site.getsitepackages():
    if _p and _p not in sys.path:
        sys.path.append(_p)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app_factory import create_app  # noqa: E402


class ThreadingServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class Quiet(WSGIRequestHandler):
    def log_message(self, *args):
        pass


def utf8_qs(app):
    """wsgiref/Bottle0.13 对百分号 query 会二次解码成 latin1 乱码；
    这里先 unquote 成 UTF-8 明文，Bottle 遇不到 % 即按原文保留（waitress 无此问题）。"""
    from urllib.parse import unquote

    def wrapper(environ, start_response):
        qs = environ.get("QUERY_STRING", "")
        if qs:
            environ["QUERY_STRING"] = unquote(qs, encoding="utf-8", errors="replace")
        return app(environ, start_response)
    return wrapper


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 13507
    httpd = make_server("127.0.0.1", port, utf8_qs(create_app()), ThreadingServer, Quiet)
    print("serving on", port, flush=True)
    httpd.serve_forever()
