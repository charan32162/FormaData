"""Fail CI if selected regression cases were silently skipped."""
import os

import pytest


def pytest_sessionfinish(session, exitstatus):
    if os.getenv("CI") and exitstatus == 0:
        reporter = session.config.pluginmanager.get_plugin("terminalreporter")
        if not session.testscollected or len(reporter.stats.get("passed", [])) != session.testscollected:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
