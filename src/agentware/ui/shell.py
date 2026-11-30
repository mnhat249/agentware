"""The app window (S07 T00): a pywebview window (Edge WebView2 on Windows) showing the
React build in ``static/`` with :class:`~agentware.ui.bridge.Bridge` as its JS API.

* Compact (400 × 680, the reading window) or large (1200 × 800, resizable) size.
* ``--pin`` keeps the window on top.
* The theme follows Windows: WebView2 reports the system theme to the page as
  ``prefers-color-scheme``, which the SDS tokens switch on.
* pywebview serves ``static/`` from its built-in server on 127.0.0.1 only; the page itself
  makes no network calls (fonts are bundled).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from importlib import resources
from pathlib import Path

from agentware.ui.reader import ReaderBridge

COMPACT = (400, 680)
LARGE = (1200, 800)
MIN_SIZE = (360, 520)
BUILD_HINT = "The window is not built yet: run `npm ci && npm run build` in ui/web."


def static_dir() -> Path:
    return Path(str(resources.files("agentware.ui").joinpath("static")))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentware ui", description="open the Agentware window")
    parser.add_argument("--large", action="store_true", help="open the large window")
    parser.add_argument("--pin", action="store_true", help="keep the window on top")
    parser.add_argument("--debug", action="store_true", help="enable the WebView dev tools")
    args = parser.parse_args(argv)

    index = static_dir() / "index.html"
    if not index.is_file():
        print(BUILD_HINT, file=sys.stderr)
        return 2
    try:
        import webview
    except ImportError:
        print('pywebview is not installed: pip install -e ".[ui]"', file=sys.stderr)
        return 2

    width, height = LARGE if args.large else COMPACT
    webview.create_window(
        "Agentware",
        url=str(index),
        js_api=ReaderBridge(),
        width=width,
        height=height,
        min_size=MIN_SIZE,
        on_top=args.pin,
    )
    webview.start(http_server=True, debug=args.debug, private_mode=True)
    return 0
