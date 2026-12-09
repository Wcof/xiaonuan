#!/usr/bin/env python3
"""Run persona-loop's gen_samples.py unchanged, with production sampling settings.

Production (SenseNova) sends no temperature or max_tokens. gen_samples.py always sends them,
so this wrapper removes both fields from each request body before it goes out, without
modifying persona-loop.

Usage: gen_prod.py <path/to/persona-loop/scripts/gen_samples.py> [gen_samples args...]
"""
import json
import runpy
import sys
import urllib.request

STRIP = ("temperature", "max_tokens")
_orig = urllib.request.urlopen


def _patched(req, *a, **k):
    if isinstance(req, urllib.request.Request) and req.data:
        try:
            body = json.loads(req.data)
        except ValueError:
            body = None
        if isinstance(body, dict) and any(key in body for key in STRIP):
            for key in STRIP:
                body.pop(key, None)
            req.data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            for h in ("Content-length", "Content-Length"):
                req.headers.pop(h, None)
                req.unredirected_hdrs.pop(h, None)
    return _orig(req, *a, **k)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    script = sys.argv.pop(1)
    urllib.request.urlopen = _patched
    sys.argv[0] = script
    runpy.run_path(script, run_name="__main__")


if __name__ == "__main__":
    main()
