"""Run an end-to-end AI QA demo against the bundled buggy site."""

from __future__ import annotations

import argparse
import functools
import http.server
import os
import socketserver
import sys
import threading
import webbrowser
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from qa_agent.agent import run_qa
from qa_agent.ai.key_pool import AIServiceUnavailableError
from qa_agent.cli import _print_summary
from qa_agent.config import Config
from qa_agent.report.html_report import write_html
from qa_agent.report.json_report import write_json
from qa_agent.report.pdf_report import write_pdf


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AI QA Agent against the bundled demo site.")
    parser.add_argument("--no-open", action="store_true", help="Do not open the HTML report in browser")
    parser.add_argument("--max-pages", type=int, default=3, help="Max demo pages to crawl (default 3)")
    args = parser.parse_args()

    demo_dir = Path(__file__).parent / "demo" / "buggy-site"
    if not demo_dir.exists():
        print(f"[demo] Error: {demo_dir} not found.")
        return 1

    handler = functools.partial(_QuietHandler, directory=str(demo_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    url = f"http://127.0.0.1:{port}/index.html"
    print(f"[demo] Serving buggy demo site at {url}")

    try:
        cfg = Config.load(start_url=url, max_pages=args.max_pages, max_depth=1)
        run = run_qa(cfg)
        json_path = write_json(run, cfg)
        html_path = write_html(run, cfg)
        pdf_path = write_pdf(run, cfg)
        _print_summary(run)
        print(f"\nJSON report: {json_path}")
        print(f"HTML report: {html_path}")
        print(f"PDF report:  {pdf_path}")
        if not args.no_open:
            webbrowser.open("file://" + os.path.abspath(html_path))
    except AIServiceUnavailableError as exc:
        print(f"\n[AI Service Down] {exc}")
        return 2
    finally:
        httpd.shutdown()
        httpd.server_close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
