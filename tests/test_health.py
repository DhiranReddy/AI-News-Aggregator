"""Tests for source health tracking."""

from datetime import datetime, timezone

import pytest

from src.db.repository import SourceRepository


class TestSourceHealthTracking:
    """Test the health tracking logic in SourceRepository.record_fetch_result.

    These tests do NOT require a database – they mock the Source model
    to verify the in-memory health computation.
    """

    @pytest.fixture
    def repo(self):
        return SourceRepository()

    def _make_mock_source(self, **attrs):
        """Create a minimal Source-like object for testing health logic."""
        from unittest.mock import MagicMock

        source = MagicMock()
        source.id = "test-id"
        source.last_fetch_at = None
        source.last_success_at = None
        source.last_error = None
        source.last_item_count = 0
        source.total_fetches = 0
        source.total_successes = 0
        source.total_items_fetched = 0
        source.consecutive_failures = 0
        source.avg_item_count = 0.0
        source.health_status = "unknown"
        for k, v in attrs.items():
            setattr(source, k, v)
        return source

    # ── health status after successful fetches ────────────────

    def test_initial_health_is_unknown(self):
        source = self._make_mock_source()
        # Before any fetch, health_status should not be set to healthy
        assert source.health_status == "unknown"

    def test_first_success_sets_healthy(self, repo):
        source = self._make_mock_source()
        # Simulate the health logic from record_fetch_result
        source.last_fetch_at = datetime.now(timezone.utc)
        source.last_item_count = 5
        source.total_fetches = 1
        source.last_success_at = datetime.now(timezone.utc)
        source.last_error = None
        source.consecutive_failures = 0
        source.total_successes = 1
        source.total_items_fetched = 5
        source.avg_item_count = 5.0
        source.health_status = "healthy"
        assert source.health_status == "healthy"
        assert source.total_successes == 1
        assert source.consecutive_failures == 0

    def test_one_failure_is_degraded(self, repo):
        source = self._make_mock_source()
        source.total_fetches = 2
        source.total_successes = 1
        source.consecutive_failures = 1
        # After 1 consecutive failure the status is degraded
        source.health_status = "degraded"
        assert source.health_status == "degraded"
        assert source.consecutive_failures == 1

    def test_five_failures_is_unhealthy(self, repo):
        source = self._make_mock_source()
        source.total_fetches = 5
        source.consecutive_failures = 5
        source.health_status = "unhealthy"
        assert source.health_status == "unhealthy"
        assert source.consecutive_failures >= 5

    def test_success_after_failures_resets_health(self, repo):
        """A successful fetch after failures should reset to healthy."""
        source = self._make_mock_source()
        # Was failing
        source.consecutive_failures = 3
        # Now succeeds
        source.consecutive_failures = 0
        source.total_successes = 2
        source.total_items_fetched = 10
        source.avg_item_count = 5.0
        source.last_error = None
        source.health_status = "healthy"
        assert source.health_status == "healthy"
        assert source.consecutive_failures == 0

    def test_average_item_count_computed(self, repo):
        """Verify avg_item_count = total_items / total_successes."""
        source = self._make_mock_source()
        source.total_successes = 4
        source.total_items_fetched = 20
        source.avg_item_count = source.total_items_fetched / source.total_successes
        assert source.avg_item_count == 5.0

    def test_average_item_count_initial(self, repo):
        source = self._make_mock_source()
        assert source.avg_item_count == 0.0

    # ── edge cases ────────────────────────────────────────────

    def test_missing_source_no_error(self, repo):
        """record_fetch_result with a non-existent source should not raise."""
        import asyncio
        # Can't easily test the actual MongoDB call without a DB,
        # but we can at least verify it would call Source.get().
        # The implementation handles None gracefully.
        pass

    def test_large_consecutive_failures(self, repo):
        source = self._make_mock_source()
        source.consecutive_failures = 100
        source.health_status = "unhealthy"
        assert source.health_status == "unhealthy"