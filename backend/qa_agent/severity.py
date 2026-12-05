"""Severity helpers — turn a pile of issues into one overall verdict."""

from __future__ import annotations

from .models import RunResult, Severity


_PENALTY = {
    Severity.CRITICAL: 30,
    Severity.HIGH: 15,
    Severity.MEDIUM: 6,
    Severity.LOW: 2,
    Severity.INFO: 0,
}


def health_score(run: RunResult) -> int:
    score = 100
    for issue in run.all_issues:
        score -= _PENALTY.get(issue.severity, 0)
    return max(0, score)


def verdict(run: RunResult) -> str:
    counts = run.issues_by_severity
    if counts["Critical"] > 0:
        return "Critical issues found"
    if counts["High"] > 0:
        return "Needs attention"
    if counts["Medium"] > 0:
        return "Minor issues found"
    if counts["Low"] > 0:
        return "Mostly healthy"
    return "Healthy"