"""Collect the standalone wildlife test suites in the repository's tests/ CI run."""
from test_wildlife_review import ReviewTests
from test_wildlife_short import WildlifeTests

__all__ = ["ReviewTests", "WildlifeTests"]
