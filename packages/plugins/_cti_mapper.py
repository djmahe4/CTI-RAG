from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterable, List, Optional, Pattern, Sequence


@dataclass(frozen=True)
class CTIMapping:
    """Normalized cyber threat intelligence identifier extracted from text."""

    kind: str
    identifier: str
    raw: str = ""


class BaseCTIMapper(ABC):
    """Base interface for CTI identifier extraction plugins."""

    kind: str

    @abstractmethod
    def extract(self, text: str) -> List[CTIMapping]:
        """Extract normalized CTI mappings from input text."""


class _RegexCTIMapper(BaseCTIMapper):
    """Shared regex-based mapper that normalizes matched identifiers to uppercase."""

    _pattern: Pattern[str]

    def extract(self, text: str) -> List[CTIMapping]:
        if not text:
            return []
        return [
            CTIMapping(
                kind=self.kind,
                identifier=match.group(0).upper(),
                raw=match.group(0),
            )
            for match in self._pattern.finditer(text)
        ]


class CVEMapper(_RegexCTIMapper):
    """Extracts and normalizes CVE identifiers (e.g., cve-2026-1234 -> CVE-2026-1234)."""

    kind = "cve"
    _pattern = re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.IGNORECASE)


class CWEMapper(_RegexCTIMapper):
    """Extracts and normalizes CWE identifiers (e.g., CWE-79)."""

    kind = "cwe"
    _pattern = re.compile(r"\bCWE-\d{1,5}\b", re.IGNORECASE)


class MitreTTPMapper(_RegexCTIMapper):
    """Extracts and normalizes MITRE ATT&CK technique and sub-technique IDs (e.g., T1059, T1059.001)."""

    kind = "mitre_ttp"
    _pattern = re.compile(r"\bT\d{4}(?:\.\d{3})?\b", re.IGNORECASE)


class CTIMapperRegistry:
    """Registry that runs multiple CTI mapper plugins and deduplicates results."""

    def __init__(self, mappers: Optional[Iterable[BaseCTIMapper]] = None) -> None:
        self._mappers: List[BaseCTIMapper] = list(mappers or [])

    @property
    def mappers(self) -> Sequence[BaseCTIMapper]:
        return tuple(self._mappers)

    def register(self, mapper: BaseCTIMapper) -> None:
        """Register a custom CTI mapper plugin."""
        self._mappers.append(mapper)

    def map_text(self, text: str) -> List[CTIMapping]:
        """Run all registered mappers on text and return deduplicated mappings in order."""
        if not text:
            return []

        results: List[CTIMapping] = []
        seen: set[tuple[str, str]] = set()
        for mapper in self._mappers:
            for mapping in mapper.extract(text):
                key = (mapping.kind.lower(), mapping.identifier.upper())
                if key not in seen:
                    seen.add(key)
                    results.append(mapping)
        return results


def default_cti_registry() -> CTIMapperRegistry:
    """Create a CTIMapperRegistry pre-loaded with CVE, CWE, and MITRE ATT&CK mappers."""
    return CTIMapperRegistry([CVEMapper(), CWEMapper(), MitreTTPMapper()])
