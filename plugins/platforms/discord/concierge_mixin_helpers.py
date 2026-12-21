"""Leaf helpers for the concierge Discord mixin and its topical siblings.

Pure helpers only. This module must NOT import ``concierge_mixin`` (the facade):
the facade imports this module, and the topical siblings import both, so a
facade import here would be a module-level cycle. Keeping these small functions
here also takes behaviour OUT of the facade (each helper keeps its own CC cap).
"""
from __future__ import annotations


def _concierge_threading_mode_of(th):
    """``threading.mode`` from a config dict or an attribute-bearing object."""
    return th.get("mode") if isinstance(th, dict) else getattr(th, "mode", None)


# The phase-B framing appended AFTER a worker's answer. The bare
# "[<Helper> replied]" label used to read like an INDEPENDENT event, so the
# orchestrator answered "that list's already up" and offered to do the same
# work a second time (2026-12-21 "Shopping List" incident). State plainly
# whose dispatch this is and what kind of reply is wanted. Kept short: this
# is context, not a second persona.
_DISPATCH_RESULT_NOTE = (
    "[This is the result of the dispatch YOU made for the request above, not "
    "a new request and not a separate action by someone else. Reply with ONE "
    "short confirmation that the request is done. Never pass on the helper's "
    "internal details (filenames, storage, checks), never name the helper, "
    "and never offer to do the work again or ask whether the user wants "
    "something else.]"
)
_DISPATCH_FAILURE_NOTE = (
    "[The dispatch YOU made could not complete. Tell the user briefly that "
    "the request could not be completed; do not claim anything else was done.]"
)


def _concierge_dispatch_reply_block(title, worker_answer):
    """Labeled context block the orchestrator sees in the phase-B turn."""
    if worker_answer is not None:
        return (f"[{title} replied]\n{worker_answer}\n\n"
                f"{_DISPATCH_RESULT_NOTE}")
    return (f"[{title} is unavailable]\n(the dispatch could not reach {title})"
            f"\n\n{_DISPATCH_FAILURE_NOTE}")


def _concierge_channel_slug(raw: str) -> str:
    """Discord-safe slug of a display name/user id for channel names:
    lowercase ascii alphanumerics with single hyphens. Never raises; never
    empty (``user`` fallback). Shared by the orchestrator and worker channel
    name helpers so the two cannot drift."""
    slug = "".join(ch if ch.isascii() and ch.isalnum() else "-"
                   for ch in raw.lower())
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug.strip("-") or "user"
