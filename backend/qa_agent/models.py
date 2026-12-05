"""Data models — the shared vocabulary of the whole agent."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class Severity(str, Enum):
    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"
    INFO = "Info"

    @property
    def rank(self) -> int:
        order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, "Info": 4}
        return order[self.value]


class CheckStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    WARN = "warn"


class Category(str, Enum):
    FUNCTIONAL = "Functional"
    VISUAL = "Visual"
    RESPONSIVE = "Responsive"
    ACCESSIBILITY = "Accessibility"
    STRUCTURE = "Structure"
    CONTENT = "Content"


@dataclass
class Evidence:
    screenshot: str | None = None
    selector: str | None = None
    box: dict | None = None
    snippet: str | None = None
    url: str | None = None
    extra: dict = field(default_factory=dict)


@dataclass
class Issue:
    type: str
    title: str
    category: Category = Category.FUNCTIONAL
    severity: Severity = Severity.MEDIUM
    description: str = ""
    explanation: str = ""
    suggested_fix: str = ""
    page_url: str = ""
    evidence: Evidence = field(default_factory=Evidence)
    source: str = "ai"
    confidence: float = 1.0
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])


@dataclass
class Check:
    name: str
    category: Category
    status: CheckStatus
    page_url: str = ""
    detail: str = ""
    issue_id: str | None = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])


@dataclass
class TraceStep:
    """One observe -> think -> act step recorded by the agent."""
    step: int
    page_url: str
    tool: str
    args: dict = field(default_factory=dict)
    reason: str = ""
    result_summary: str = ""
    status: str = "ok"
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


@dataclass
class PageResult:
    url: str
    title: str = ""
    loaded_ok: bool = True
    load_error: str | None = None
    inventory: dict = field(default_factory=dict)
    screenshots: dict = field(default_factory=dict)
    checks: list[Check] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    trace: list[TraceStep] = field(default_factory=list)


@dataclass
class RunResult:
    start_url: str
    started_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    finished_at: str | None = None
    ai_provider: str = "gemini"
    pages: list[PageResult] = field(default_factory=list)

    @property
    def all_checks(self) -> list[Check]:
        return [c for p in self.pages for c in p.checks]

    @property
    def all_issues(self) -> list[Issue]:
        return [i for p in self.pages for i in p.issues]

    @property
    def all_trace(self) -> list[TraceStep]:
        return [t for p in self.pages for t in p.trace]

    @property
    def total_checks(self) -> int:
        return len(self.all_checks)

    @property
    def passed_checks(self) -> int:
        return sum(1 for c in self.all_checks if c.status == CheckStatus.PASS)

    @property
    def failed_checks(self) -> int:
        return sum(1 for c in self.all_checks if c.status == CheckStatus.FAIL)

    @property
    def warned_checks(self) -> int:
        return sum(1 for c in self.all_checks if c.status == CheckStatus.WARN)

    @property
    def issues_by_severity(self) -> dict[str, int]:
        counts = {s.value: 0 for s in Severity}
        for issue in self.all_issues:
            counts[issue.severity.value] += 1
        return counts

    def sorted_issues(self) -> list[Issue]:
        return sorted(self.all_issues, key=lambda i: i.severity.rank)