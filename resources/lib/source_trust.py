# -*- coding: utf-8 -*-
"""Evidence-based classification of sports broadcast metadata providers.

Provider independence and broadcast authorization are separate facts.
A site can be independent without every event it lists being unauthorized.
"""
from copy import deepcopy

STATUS_OFFICIAL = "official_verified"
STATUS_INDEPENDENT = "independent"
STATUS_UNAUTHORIZED = "known_unauthorized"
STATUS_UNVERIFIED = "unverified"
RIGHTS_AUTHORIZED = "authorized"
RIGHTS_UNAUTHORIZED = "unauthorized"
RIGHTS_UNKNOWN = "unknown"

_AUTHORIZATION_KINDS = {
    "rights_holder_authorization",
    "official_broadcaster_schedule",
    "competition_rights_announcement",
}
_UNAUTHORIZED_KINDS = {
    "rights_holder_unauthorized_notice",
    "regulator_unauthorized_finding",
    "court_unauthorized_finding",
}

def classify_provider(evidence):
    """Classify from explicit evidence, never from a provider name/domain.

    Evidence items are dictionaries with a kind plus optional url,
    observed_at, jurisdiction and scope. A provider disclaimer proves
    independence only; it does not prove that every listed stream is illegal.
    """
    items = [deepcopy(item) for item in (evidence or [])
             if isinstance(item, dict) and item.get("kind")]
    kinds = {str(item["kind"]).strip().casefold() for item in items}

    if kinds & _UNAUTHORIZED_KINDS:
        matched = [item for item in items
                   if str(item["kind"]).strip().casefold() in _UNAUTHORIZED_KINDS]
        return {"provider_status": STATUS_UNAUTHORIZED,
                "rights_status": RIGHTS_UNAUTHORIZED,
                "confidence": "high", "evidence": matched}

    if kinds & _AUTHORIZATION_KINDS:
        matched = [item for item in items
                   if str(item["kind"]).strip().casefold() in _AUTHORIZATION_KINDS]
        return {"provider_status": STATUS_OFFICIAL,
                "rights_status": RIGHTS_AUTHORIZED,
                "confidence": "high", "evidence": matched}

    independent = [item for item in items
                   if str(item["kind"]).strip().casefold() in {
                       "provider_disclaimer", "non_affiliation_statement",
                       "independent_operator_statement"}]
    if independent:
        return {"provider_status": STATUS_INDEPENDENT,
                "rights_status": RIGHTS_UNKNOWN,
                "confidence": "medium", "evidence": independent}

    return {"provider_status": STATUS_UNVERIFIED,
            "rights_status": RIGHTS_UNKNOWN,
            "confidence": "low", "evidence": items}

def classify_broadcast(provider_evidence, event_evidence=None):
    """Resolve one event without inheriting blanket provider authorization.

    Event-specific evidence takes precedence. Provider evidence is a fallback
    and is explicitly identified in the returned basis.
    """
    event_result = classify_provider(event_evidence or [])
    if event_result["rights_status"] != RIGHTS_UNKNOWN:
        event_result["basis"] = "event"
        return event_result
    provider_result = classify_provider(provider_evidence or [])
    provider_result["basis"] = "provider"
    return provider_result
