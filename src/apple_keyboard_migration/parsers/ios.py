"""Optional user-supplied iOS keyboard artefacts (research targets).

No iOS device access, backup creation or jailbreak is performed. The operator
may point the CLI at a copied directory containing iOS keyboard files; this
module discovers and classifies them read-only. All of these formats are
unsupported until independently verified.
"""

from __future__ import annotations

from pathlib import Path

from ..discovery import DiscoveredSource, discover_root

# Candidate iOS file names worth classifying when supplied by the operator.
IOS_CANDIDATE_NAMES = (
    "dynamic-lexicon.dat",
    "dynamic-text.dat",
    "UserDictionary.sqlite",
    "AutocorrectionRejections.db",
    "user_model_database.sqlite",
)


def discover_ios(root: str | Path) -> list[DiscoveredSource]:
    """Discover iOS keyboard artefacts inside an operator-supplied directory."""
    return discover_root(root)


def is_ios_candidate(source: DiscoveredSource) -> bool:
    return source.path is not None and source.path.name in IOS_CANDIDATE_NAMES
