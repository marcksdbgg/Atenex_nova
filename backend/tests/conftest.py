"""Shared test configuration.

The product default is ``pipeline_preset="recommended"``. Most tests exercise the pre-preset ("legacy") behaviour
of individual components, so the suite pins ``ATENEX_PIPELINE_PRESET=legacy`` in the environment. Tests that need the
recommended pipeline pass ``pipeline_preset="recommended"`` explicitly (a keyword argument beats the environment), and
``test_pipeline_preset.py`` checks the class default with the variable removed.
"""

import pytest


@pytest.fixture(autouse=True)
def _pin_legacy_pipeline_preset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ATENEX_PIPELINE_PRESET", "legacy")
