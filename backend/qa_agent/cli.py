"""Command-line entry point.  Run: python -m qa_agent https://example.com [options]"""

from __future__ import annotations

import argparse
import os
import sys
import webbrowser

from .config import Config
from .agent import run_qa
from .ai.key_pool import AIServiceUnavailableError
from .severity import health_score, verdict
from .report.json_report import write_json
from .report.html_report import write_html
from .report.pdf_report import write_pdf


def _print_summary(run) -> None:
    sev = run.issues_by_severity
    try:
        from rich.console import Console
        from rich.table import Table

        console = Console()
        console.rule("[bold]QA Summary")
        console.print(f"[bold]{verdict(run)}[/bold] — health "
                      f"{health_score(run)}/100  (AI: {run.ai_provider})")

        table = Table(show_header=True, header_style="bold")
        table.add_column("Metric")
        table.add_column("Value", justify="right")
        table.add_row("Pages tested", str(len(run.pages)))
        table.add_row("Total checks", str(run.total_checks))
        table.add_row("[green]Passed[/green]", str(run.passed_checks))
        table.add_row("[red]Failed[/red]", str(run.failed_checks))
        table.add_row("[yellow]Warnings[/yellow]", str(run.warned_checks))
        console.print(table)

        console.print(f"Issues — Critical {sev['Critical']}, High {sev['High']}, "
                      f"Medium {sev['Medium']}, Low {sev['Low']}")
        colour = {"Critical": "red", "High": "dark_orange",
                  "Medium": "yellow", "Low": "grey62", "Info": "blue"}
        for i in run.sorted_issues()[:12]:
            c = colour.get(i.severity.value, "white")
            console.print(f"  [{c}]{i.severity.value:8}[/{c}] {i.title}")
    except Exception:
        print("=" * 52)
        print(f"{verdict(run)} — health {health_score(run)}/100 "
              f"(AI: {run.ai_provider})")
        print(f"Pages {len(run.pages)} | Checks {run.total_checks} | "
              f"Pass {run.passed_checks} | Fail {run.failed_checks} | "
              f"Warn {run.warned_checks}")
        print("Issues by severity:", sev)
        for i in run.sorted_issues():
            print(f"  [{i.severity.value}] {i.title}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="qa_agent",
        description="AI-Powered Visual Website Testing Agent",
    )
    parser.add_argument("url", help="Website URL to test, e.g. https://example.com")
    parser.add_argument("--max-pages", type=int, default=None,
                        help="Max pages to crawl (default 5)")
    parser.add_argument("--max-depth", type=int, default=None,
                        help="How many clicks deep to crawl (default 2)")
    parser.add_argument("--out", default=None,
                        help="Output folder for reports (default 'reports')")
    parser.add_argument("--no-probe", action="store_true",
                        help="Do not click buttons or fill forms")
    parser.add_argument("--show-browser", action="store_true",
                        help="Show the browser window while testing")
    parser.add_argument("--open", action="store_true",
                        help="Open the HTML report in your browser when done")
    args = parser.parse_args(argv)

    url = args.url
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    cfg = Config.load(
        start_url=url,
        max_pages=args.max_pages,
        max_depth=args.max_depth,
        output_dir=args.out,
        screenshot_dir=(os.path.join(args.out, "screenshots") if args.out else None),
        interaction_probe=(False if args.no_probe else None),
        headless=(False if args.show_browser else None),
    )

    try:
        run = run_qa(cfg)
    except AIServiceUnavailableError as exc:
        print(f"\n[AI Service Down] {exc}")
        return 2
    json_path = write_json(run, cfg)
    html_path = write_html(run, cfg)
    pdf_path = write_pdf(run, cfg)

    _print_summary(run)
    print(f"\nJSON report: {json_path}")
    print(f"HTML report: {html_path}")
    print(f"PDF report:  {pdf_path}")

    if args.open:
        webbrowser.open("file://" + os.path.abspath(html_path))

    serious = run.issues_by_severity["Critical"] + run.issues_by_severity["High"]
    return 1 if serious else 0


if __name__ == "__main__":
    sys.exit(main())