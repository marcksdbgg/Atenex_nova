"""The product is corpus-generic: legal code is a research extension under ``atenex_nova/legal_evidence``.

- no product module imports ``atenex_nova.legal_evidence`` (the old router path is the only compatibility shim);
- the product app has no ``/legal-sources`` routes; ``legal_evidence.live_app`` composes them;
- the ``legal-pe`` texts live in the neutral profile registry and the legal modules re-export the same objects with
  byte-identical content (frozen experiments import them);
- ``evidence_profile`` is a registry-validated name, not a legal literal in the settings type.
"""

from __future__ import annotations

import ast
import hashlib
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[2] / "atenex_nova"
ALLOWED_IMPORTERS = {Path("presentation/api/routers/legal_sources.py")}  # compatibility shim


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


def test_no_product_module_imports_the_legal_extension():
    offenders = []
    for path in sorted(PACKAGE.rglob("*.py")):
        relative = path.relative_to(PACKAGE)
        if relative.parts[0] == "legal_evidence" or relative in ALLOWED_IMPORTERS:
            continue
        if any(name == "atenex_nova.legal_evidence" or name.startswith("atenex_nova.legal_evidence.")
               for name in _imports(path)):
            offenders.append(str(relative))
    assert offenders == []


def test_product_app_has_no_legal_routes_and_the_extension_composes_them():
    from atenex_nova.legal_evidence.live_app import create_legal_app
    from atenex_nova.main import create_app

    product = set(create_app().openapi()["paths"])
    assert not any(path.startswith("/legal-sources") for path in product)
    legal = set(create_legal_app(None).openapi()["paths"])
    assert "/legal-sources/active" in legal and product <= legal


def test_legal_pe_texts_moved_with_byte_parity_and_identity():
    from atenex_nova.application.policies.corpus_profiles import legal_pe
    from atenex_nova.application.policies.evidence_profiles import get_profile
    from atenex_nova.legal_evidence.application.answer_legal_question import LEGAL_PE_PROFILE
    from atenex_nova.legal_evidence.domain import answer_contract, retrieval_policy

    digests = {
        "INSTRUCTION_V1": "f86a50203f223bbef387dae4728317c64fce6f10c24d9f65c38281792e349b90",
        "INSTRUCTION_V2": "fb9137b81e546b7a3fbe7c6ab01291a2cf681faf4e86f1a38302f53ef9d824a7",
        "REWRITE_PROMPT": "b0d32c5e7a1f8326e64e17abf273d9daf3498b2483f5f2241b891150eea97674",
    }
    for name, digest in digests.items():
        assert hashlib.sha256(getattr(legal_pe, name).encode()).hexdigest() == digest, name
    assert answer_contract.INSTRUCTION_V1 is legal_pe.INSTRUCTION_V1
    assert answer_contract.INSTRUCTIONS is legal_pe.INSTRUCTIONS
    assert retrieval_policy.REWRITE_PROMPT is legal_pe.REWRITE_PROMPT
    assert frozenset(
        {"guía o manual oficial", "flujograma oficial", "documento de consulta", "documento oficial"}) == retrieval_policy.DEMOTED_ROLES
    assert LEGAL_PE_PROFILE is legal_pe.LEGAL_PE_PROFILE is get_profile("legal-pe")


def test_evidence_profile_is_a_registry_validated_name():
    from atenex_nova.application.policies.evidence_profiles import profile_names, register_profile
    from atenex_nova.domain.services.sentence_citation import AnswerContract
    from atenex_nova.domain.value_objects.evidence_profile import EvidenceProfile
    from atenex_nova.shared.config.settings import Settings

    assert {"generic-es", "legal-pe"} <= set(profile_names())
    assert Settings(_env_file=None, evidence_profile="legal-pe").evidence_profile == "legal-pe"
    with pytest.raises(ValueError, match="unknown evidence profile"):
        Settings(_env_file=None, evidence_profile="medical-xx")
    register_profile(EvidenceProfile("test-corpus", {c: "instrucción" for c in AnswerContract}, "{question}"))
    assert Settings(_env_file=None, evidence_profile="test-corpus").evidence_profile == "test-corpus"


def test_legal_pe_environment_selects_the_profile_and_the_fine_tuned_reranker(monkeypatch):
    from atenex_nova.application.passage_rerankers import RerankerSettings
    from atenex_nova.legal_evidence.settings_profile import (
        LEGAL_PE_RERANKER_CHECKPOINT,
        legal_pe_environment,
    )
    from atenex_nova.shared.config.settings import Settings

    for name, value in legal_pe_environment().items():
        monkeypatch.setenv(name, value)
    settings = Settings(_env_file=None)
    assert settings.evidence_profile == "legal-pe" and settings.answer_citation_contract == "sentence_ids"
    reranker = RerankerSettings.from_settings(settings)
    assert (reranker.model, reranker.max_length, reranker.batch_size) == (LEGAL_PE_RERANKER_CHECKPOINT, 1024, 4)
    assert Settings(_env_file=None, passage_reranker_model="x").passage_reranker_model == "x"
