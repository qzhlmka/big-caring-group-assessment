"""Claude clients for HealthLink's AI features (triage second opinion and the
booking assistant).

A key can come from two places:
  * the server's environment (ANTHROPIC_API_KEY, or an `ant auth login`
    profile), used when the request carries no key;
  * the person testing the site, who pastes their own key in the page's
    AI settings. The page sends it with each AI request in the
    X-Anthropic-Key header. The server uses it for that request only: it is
    never written to disk or logged. Clients are kept in memory (a few, most
    recent first) so each message doesn't reconnect.
"""
from __future__ import annotations

import hashlib
import os
import threading
from collections import OrderedDict
from typing import Any, Optional

MODEL = "claude-opus-5-5"
KEY_HEADER = "X-Anthropic-Key"
_MAX_CLIENTS = 8

_clients: "OrderedDict[tuple, Any]" = OrderedDict()
_lock = threading.Lock()


class BadKey(ValueError):
    """The key in the request isn't shaped like a Claude API key."""


def sdk_available() -> bool:
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def server_has_key() -> bool:
    """Whether the server's environment provides credentials. (An `ant auth
    login` profile also works but isn't detected here.)"""
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def clean_key(raw: Optional[str]) -> Optional[str]:
    """The key from the request header, or None to use the server's. Raises
    BadKey for something that can't be a key, so the page can say so."""
    if raw is None or not raw.strip():
        return None
    key = raw.strip()
    if not key.startswith("sk-ant-") or len(key) > 300 or any(c.isspace() for c in key):
        raise BadKey("That doesn't look like a Claude API key. It should start with sk-ant-.")
    return key


def client_for(api_key: Optional[str], timeout: float) -> Any:
    """An Anthropic client for this key (None: the server's credentials)."""
    import anthropic

    tag = hashlib.sha256(api_key.encode()).hexdigest() if api_key else None
    with _lock:
        cache_key = (tag, timeout)
        client = _clients.get(cache_key)
        if client is None:
            kwargs = {"timeout": timeout, "max_retries": 1}
            if api_key:
                kwargs["api_key"] = api_key
            client = anthropic.Anthropic(**kwargs)
            _clients[cache_key] = client
            while len(_clients) > _MAX_CLIENTS:
                _clients.popitem(last=False)
        else:
            _clients.move_to_end(cache_key)
        return client


def test_key(api_key: Optional[str]) -> Optional[str]:
    """Check a key works for MODEL without spending tokens (a model lookup).
    Returns None if it works, otherwise a sentence for the page."""
    import anthropic

    try:
        client_for(api_key, 20.0).models.retrieve(MODEL)
        return None
    except anthropic.AuthenticationError:
        return "Claude didn't accept that key. Check you copied all of it."
    except (anthropic.PermissionDeniedError, anthropic.NotFoundError):
        return f"The key works, but this account can't use {MODEL}."
    except anthropic.APIConnectionError:
        return "Couldn't reach Claude from the server. Check its internet connection."
    except Exception as e:  # noqa: BLE001
        if api_key is None and "api_key" in str(e).lower():
            return "The server has no Claude key. Paste one in AI settings."
        return "Couldn't check the key right now. Please try again."
