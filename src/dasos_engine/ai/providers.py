"""Provider registry for bring-your-own-key AI services.

Rules enforced here:
* A consumer subscription (ChatGPT, Claude, Gemini apps) does NOT include API access.
  API usage is billed separately and must be set up by the user with the provider.
* Free-tier availability and limits change. DASOS does not state limit numbers; it links the
  user to the provider's current pricing and terms instead (text only, no URLs are fetched).
* Paid calls require explicit consent for that provider, recorded per session.
* Keys are read from the environment or the OS credential store (Phase 4). Only presence is
  reported; a key value is never returned, logged or stored in a project file.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

PAID_CALLS_ACTIVATED = False  # Phase 3: no provider request can be made. Changed in Phase 4 only.

COMMON_BILLING_NOTE = (
    "API access is billed separately from consumer subscriptions. A ChatGPT, Claude or Gemini "
    "subscription does not by itself include API access. Check the provider's current pricing and "
    "terms before connecting."
)
FREE_TIER_NOTE = (
    "Some providers offer a free API tier with limits. Availability, limits and eligibility change "
    "over time, so confirm them on the provider's pricing page. DASOS does not state limit numbers."
)


class AIDisabledError(RuntimeError):
    """Raised for any attempt to send a provider request in this version."""


class ConsentError(RuntimeError):
    """Raised when a paid request is attempted without recorded consent."""


@dataclass(frozen=True)
class ProviderInfo:
    provider_id: str
    display_name: str
    key_env_var: str
    default_model: str | None
    model_note: str
    tiers_note: str = FREE_TIER_NOTE
    billing_note: str = COMMON_BILLING_NOTE
    supports_vision: bool = True


@dataclass
class ConsentState:
    """Consent recorded for this session only. Nothing is persisted."""
    granted: set[str] = field(default_factory=set)

    def grant(self, provider_id: str) -> None:
        self.granted.add(provider_id)

    def revoke(self, provider_id: str) -> None:
        self.granted.discard(provider_id)

    def has(self, provider_id: str) -> bool:
        return provider_id in self.granted


REGISTRY: dict[str, ProviderInfo] = {
    "anthropic": ProviderInfo(
        provider_id="anthropic", display_name="Anthropic (Claude)", key_env_var="ANTHROPIC_API_KEY",
        default_model="claude-sonnet-5-6",
        model_note="Model is chosen by the user. Default shown for convenience; verify it is available "
                   "to your key."),
    "gemini": ProviderInfo(
        provider_id="gemini", display_name="Google Gemini", key_env_var="GEMINI_API_KEY",
        default_model=None,
        model_note="No default model is set. Choose one your key can access."),
    "openai": ProviderInfo(
        provider_id="openai", display_name="OpenAI", key_env_var="OPENAI_API_KEY",
        default_model=None,
        model_note="No default model is set. Choose one your key can access."),
}


def key_present(info: ProviderInfo, env: dict | None = None) -> bool:
    """True if a key is configured. The value itself is never returned."""
    source = os.environ if env is None else env
    return bool(str(source.get(info.key_env_var, "")).strip())


def status_for(provider_id: str, *, consent: ConsentState | None = None, env: dict | None = None) -> dict:
    info = REGISTRY[provider_id]
    has_key = key_present(info, env)
    consented = bool(consent and consent.has(provider_id))
    if not has_key:
        state, message = "not_connected", f"No key set. Add {info.key_env_var} in your environment or settings."
    elif not PAID_CALLS_ACTIVATED:
        state, message = "key_present_disabled", ("Key found, but paid AI calls are disabled in this version of "
                                                  "DASOS. Nothing is sent to the provider.")
    elif not consented:
        state, message = "consent_required", "Consent is required before artwork is sent to this provider."
    else:
        state, message = "ready", "Connected and consented for this session."
    return {
        "provider_id": info.provider_id,
        "display_name": info.display_name,
        "state": state,
        "message": message,
        "key_present": has_key,
        "default_model": info.default_model,
        "model_note": info.model_note,
        "tiers_note": info.tiers_note,
        "billing_note": info.billing_note,
        "consent_recorded": consented,
        "paid_calls_active": PAID_CALLS_ACTIVATED,
        "supports_vision": info.supports_vision,
    }


def all_status(*, consent: ConsentState | None = None, env: dict | None = None) -> list[dict]:
    return [status_for(pid, consent=consent, env=env) for pid in REGISTRY]


class ProviderGateway:
    """The only path that could send artwork to a provider. Every call is gated."""

    def __init__(self, consent: ConsentState) -> None:
        self.consent = consent

    def send(self, provider_id: str, payload: object) -> None:
        if provider_id not in REGISTRY:
            raise KeyError(f"unknown provider {provider_id!r}")
        if not PAID_CALLS_ACTIVATED:
            raise AIDisabledError("paid AI calls are not activated in this version; nothing was sent")
        if not self.consent.has(provider_id):
            raise ConsentError(f"no consent recorded for {provider_id}; nothing was sent")
        raise NotImplementedError("provider adapters are implemented in Phase 4")
