import re

from packages.plugins._cti_mapper import (
    BaseCTIMapper,
    CTIMapperRegistry,
    CTIMapping,
    CVEMapper,
    CWEMapper,
    MitreTTPMapper,
    default_cti_registry,
)


def test_cve_mapper_extracts_and_normalizes():
    mapper = CVEMapper()
    text = "Exploits cve-2026-1234 and CVE-2024-1234567 in the wild, plus cve-2026-1234 again."
    mappings = mapper.extract(text)
    ids = [m.identifier for m in mappings]
    assert "CVE-2026-1234" in ids
    assert "CVE-2024-1234567" in ids
    assert all(m.kind == "cve" for m in mappings)


def test_cwe_mapper_extracts_and_normalizes():
    mapper = CWEMapper()
    text = "Root causes include cwe-79 (XSS) and CWE-89 (SQLi)."
    mappings = mapper.extract(text)
    ids = [m.identifier for m in mappings]
    assert ids == ["CWE-79", "CWE-89"]
    assert all(m.kind == "cwe" for m in mappings)


def test_mitre_ttp_mapper_extracts_techniques_and_subtechniques():
    mapper = MitreTTPMapper()
    text = "Adversary used t1059 and T1059.001 (PowerShell), followed by T1566.002."
    mappings = mapper.extract(text)
    ids = [m.identifier for m in mappings]
    assert ids == ["T1059", "T1059.001", "T1566.002"]
    assert all(m.kind == "mitre_ttp" for m in mappings)


def test_registry_deduplicates_mappings():
    registry = default_cti_registry()
    text = (
        "Advisory for cve-2026-1234 and CVE-2026-1234. "
        "Mapped to CWE-79, cwe-79, T1059.001, and t1059.001."
    )
    mappings = registry.map_text(text)
    pairs = [(m.kind, m.identifier) for m in mappings]
    assert pairs == [
        ("cve", "CVE-2026-1234"),
        ("cwe", "CWE-79"),
        ("mitre_ttp", "T1059.001"),
    ]


def test_registry_supports_custom_mapper_plugin():
    class CAPECMapper(BaseCTIMapper):
        kind = "capec"
        _pattern = re.compile(r"\bCAPEC-\d{1,5}\b", re.IGNORECASE)

        def extract(self, text: str) -> list[CTIMapping]:
            return [
                CTIMapping(kind=self.kind, identifier=match.group(0).upper(), raw=match.group(0))
                for match in self._pattern.finditer(text or "")
            ]

    registry = default_cti_registry()
    registry.register(CAPECMapper())

    text = "Linked to capec-63, CAPEC-63, and CVE-2026-1234."
    mappings = registry.map_text(text)
    pairs = [(m.kind, m.identifier) for m in mappings]
    assert ("cve", "CVE-2026-1234") in pairs
    assert ("capec", "CAPEC-63") in pairs
    assert pairs.count(("capec", "CAPEC-63")) == 1
