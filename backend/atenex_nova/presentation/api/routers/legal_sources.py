"""Compatibility shim: the legal source router lives in ``atenex_nova.legal_evidence.presentation.legal_sources``.

The product app no longer composes it (``atenex_nova.main.create_app`` is corpus-generic); the legal research
extension does, in ``atenex_nova.legal_evidence.live_app``. This module keeps the old import path working for tests
and frozen experiments (``create_router``); it is the only product-tree module allowed to import ``legal_evidence``.
"""

from atenex_nova.legal_evidence.presentation.legal_sources import (
    CitationLocatorRequest,
    GenerationId,
    create_router,
)

__all__ = ["CitationLocatorRequest", "GenerationId", "create_router"]
