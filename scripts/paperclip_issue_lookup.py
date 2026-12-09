"""Safe Paperclip issue lookups — the only sanctioned way to fetch or list issues.

ADR-008 / NFM-2036. See the post-mortem on NFM-1909.

Why this module exists
----------------------
Three Paperclip API behaviours make a *live* issue look deleted. On 2026-07-29
an agent hit two of them and asserted across three heartbeats that NFM-1909 had
been deleted. It had not.

    | Call                                         | Actual response                       | Misread as     |
    |----------------------------------------------|---------------------------------------|----------------|
    | GET /api/issues/{id}         (no auth)       | 401 {"error": "Unauthorized"}         | 404 / deleted  |
    | GET /api/issues?limit=5      (no companyId)  | 400 {"error": "Missing companyId..."} | len() == 0     |
    | GET /api/companies/{id}/issues?limit=2000    | 1000 rows, silently truncated         | complete set   |
    | GET /api/companies/{id}/issues/{uuid}        | row present but expanded fields missing | no blockers    |

The fourth row is the **trap-3** pitfall: the collection endpoint silently
strips ``blockedBy``, ``comments``, ``ancestors``, ``blocks``,
``terminalBlockers``, ``planDocument``, and ``workProducts``.  An agent
that reads blockers through the collection path concludes "no blockers"
even when the issue is genuinely blocked.

``lookup_issue()`` mitigates trap-3 by resolving the UUID through the
collection, then re-fetching via the bare ``GET /api/issues/{uuid}``
endpoint which returns the full expanded payload.  ``lookup_issues()``
deliberately stays on the collection — callers must NOT trust
``blockedBy`` from list reads.

Every one of those reaches a naive caller as "zero issues". This module makes
that shape unreachable.

The safety property
-------------------
**An empty result can only ever mean "the API really has no matching issues".**
Auth and wrong-path failures are *raised*, never returned, so they can never be
mistaken for an empty list. A genuine no-match is ``Ok(issues=[])``.

**A non-empty result can only ever mean "these rows match the filters you asked
for".** This is the second half of the same promise, and it needs its own guard
because the server **silently drops query parameters it does not recognise**
instead of returning 400. A misnamed or wrong-shaped filter therefore comes back
as a full *unfiltered* page of real, plausible issues — the most dangerous
failure this module can have, because nothing about the result looks wrong.
See NFM-4538 for the two live incidents:

    | Call                                   | Was            | Should be   |
    |----------------------------------------|----------------|-------------|
    | ``lookup_issues({'parentId': uuid})``  | Ok, 12 unrelated rows | FilterError |
    | ``lookup_issues(status="done")``       | Ok(issues=[]), 3768 matched | FilterError |

The first shredded a dict onto the ``q`` positional and fuzzy-searched. The
second relied on ``",".join("done") == "d,o,n,e"``. The bare-string status
shape is still rejected pre-flight by :class:`FilterError`; the dict-mapping
shape — the one callers naturally write — is **interpreted as a filter set**
since NFM-6158 (see below). Either way, every filter that *can* be re-checked
against the returned rows **is** re-checked locally — a server-side filter is
treated as an optimisation, never as a guarantee.

NFM-6158 (2026-12-08/09) added three guards of its own:

    | Call                                        | Was                       | Now                     |
    |---------------------------------------------|---------------------------|-------------------------|
    | ``lookup_issues({'parentId': P})``          | FilterError (NFM-4538)    | Ok, only true children  |
    | ``assignee_agent_id="None"`` (or nil/NULL…) | sent raw → HTTP 500 12-08 | normalised to ``"null"`` |
    | ``parent_id="NFM-5324"`` (not a UUID)       | sent silently             | FilterError, 0 HTTP     |

The mapping form is what callers actually write — it produced this incident
twice across NFM-4538 and NFM-6158 — so it is now first-class: keys match
case-insensitively across camelCase and snake_case, unknown keys raise, and
the rows are still re-verified client-side. The null-sentinel family means
"unassigned" and is normalised to the canonical ``"null"`` the server
documents before anything is sent. UUID-shaped filters (``assignee_agent_id``,
``parent_id``, ``project_id``) are validated pre-flight, so no param shape can
reach the server in a form it rejects.

**Deployment staleness is itself a trap (NFM-6158):** the 2026-12-08 incident
was *not* a regression in this file — the operational copies installed at
``~/.paperclip/scripts/`` and the per-agent workspaces predated the NFM-4538
fix and exhibited its pre-fix behaviour verbatim. A fix in this repo does not
exist operationally until every deployed copy is re-synced from it. Known
server-side filter support (probed 2026-12-09):

    | Parameter          | Honoured? |
    |--------------------|-----------|
    | ``assigneeAgentId``| yes — including the literal ``null`` (= unassigned); malformed values 422 |
    | ``status``         | yes       |
    | ``projectId``      | yes       |
    | ``parentId``       | yes       |
    | ``parentIssueId``  | **no — silently ignored** (wrong name; use ``parentId``) |
    | ``identifier``     | **no — silently ignored** (use ``q`` + local exact-match) |
    | ``issueNumber``    | **no — silently ignored** |

Server behaviour can drift between probes — the client-side re-verification
is the guarantee; this table is only an optimisation note.

Raised vs returned
------------------
``LookupResult`` is the complete result vocabulary, but the three members that
describe a broken *caller environment* arrive as exceptions rather than return
values:

* **Raised** — ``AuthError``, ``WrongPath``, ``FilterError``. Caller/config bugs
  (missing key, hand-built URL, wrong-shaped filter). Failing loud is the point:
  a returned error object can be ignored, an exception cannot.
* **Returned** — ``Ok``, ``NotFound``, ``ApiError``. Genuine remote outcomes the
  caller is expected to branch on.

All three raised types are frozen dataclasses *and* exceptions, so they carry
structured fields either way.

Usage
-----
    from paperclip_issue_lookup import lookup_issue, Ok, NotFound

    result = lookup_issue("NFM-1909")
    match result:
        case Ok(issues=[issue]):
            print(issue["title"])
        case NotFound(identifier=ident):
            print(f"{ident} genuinely does not exist")

Never conclude "the issue was deleted" from anything other than ``NotFound``.
"""

# ruff: noqa: N818, UP007
from __future__ import annotations

import os
import re
import urllib.parse
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Union

import requests

__all__ = [
    "ApiError",
    "AuthError",
    "FilterError",
    "LookupResult",
    "NotFound",
    "Ok",
    "WrongPath",
    "WrongPathError",
    "lookup_issue",
    "lookup_issues",
]

# --- Configuration -----------------------------------------------------------
# BASE_URL is the *full issues-collection endpoint*, not just the host. The path
# validator inspects it on every call, so patching it to a bare `/api/issues`
# path is caught before any socket is opened.

API_ROOT = os.environ.get("PAPERCLIP_API_URL", "").rstrip("/")
COMPANY_ID = os.environ.get("PAPERCLIP_COMPANY_ID", "")

BASE_URL = f"{API_ROOT}/api/companies/{COMPANY_ID}/issues"

PAGE_SIZE = 1000
DEFAULT_MAX_PAGES = 10
DEFAULT_TIMEOUT = 30.0

# A valid issues endpoint must be company-scoped. This is the trap-2 guard.
_COMPANY_SCOPED = re.compile(r"/api/companies/[^/]+/issues/?$")

_UUID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


# --- Result vocabulary -------------------------------------------------------


@dataclass(frozen=True)
class Ok:
    """A successful lookup. ``issues`` may legitimately be empty."""

    issues: list[dict]
    pages_consumed: int
    truncated: bool = False


@dataclass(frozen=True)
class NotFound:
    """The identifier was searched for and genuinely has no match."""

    identifier: str
    http_status: int = 404


@dataclass(frozen=True)
class ApiError:
    """The API returned something we could not interpret as issues."""

    http_status: int
    body: str
    kind: str  # "server" | "rate_limited" | "unknown"


@dataclass(frozen=True)
class AuthError(Exception):
    """Raised when credentials are missing or rejected. Never a "not found"."""

    http_status: int
    message: str
    hint: str
    preflight: bool = False

    def __str__(self) -> str:
        stage = "pre-flight" if self.preflight else f"HTTP {self.http_status}"
        return f"[{stage}] {self.message} — {self.hint}"


@dataclass(frozen=True)
class WrongPath(Exception):
    """Raised when the endpoint is not company-scoped. Never a "not found"."""

    called_path: str
    hint: str

    def __str__(self) -> str:
        return f"refusing to call {self.called_path!r} — {self.hint}"


@dataclass(frozen=True)
class FilterError(Exception):
    """Raised when a filter argument is the wrong shape. Never a "not found".

    The server silently drops query parameters it cannot parse or does not
    recognise, so a wrong-shaped filter degrades into an *unfiltered* or
    *nonsense-filtered* query rather than an error. Both outcomes are
    indistinguishable from a legitimate result at the call site, so the shape is
    rejected here, before any socket is opened.
    """

    parameter: str
    received: str
    hint: str

    def __str__(self) -> str:
        return f"{self.parameter}={self.received} is not a usable filter — {self.hint}"


# The acceptance spec names this type `WrongPathError`; both names are supported.
WrongPathError = WrongPath

LookupResult = Union[Ok, AuthError, NotFound, WrongPath, FilterError, ApiError]


# --- Pre-flight guards -------------------------------------------------------


def _api_key() -> str:
    """Read the key at call time so tests can unset it without reimporting."""
    key = os.environ.get("PAPERCLIP_API_KEY", "").strip()
    if not key:
        raise AuthError(
            http_status=401,
            message="PAPERCLIP_API_KEY is missing or empty",
            hint="missing or invalid PAPERCLIP_API_KEY; no HTTP request was attempted",
            preflight=True,
        )
    return key


def _validated_url() -> str:
    """Reject any endpoint that is not company-scoped, before opening a socket."""
    url = BASE_URL
    path = urllib.parse.urlparse(url).path
    if not _COMPANY_SCOPED.search(path):
        raise WrongPath(
            called_path=url,
            hint=(
                "use /api/companies/{companyId}/issues — the bare /api/issues path "
                "returns an error object that a naive len() reads as 'zero issues match'"
            ),
        )
    return url


# --- HTTP --------------------------------------------------------------------


def _get(url: str, params: dict[str, Any], key: str) -> requests.Response:
    """Single funnel for every outbound request, so stubbing `requests` catches all."""
    return requests.get(
        url,
        params=params,
        headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
        timeout=DEFAULT_TIMEOUT,
    )


def _error_kind(status: int) -> str:
    if status == 429:
        return "rate_limited"
    if status >= 500:
        return "server"
    return "unknown"


def _rows_from(response: requests.Response) -> list[dict] | ApiError:
    """Extract issue rows, refusing to treat an error object as an empty list."""
    if response.status_code in (401, 403):
        raise AuthError(
            http_status=response.status_code,
            message=f"API rejected the credentials ({response.status_code})",
            hint="missing or invalid PAPERCLIP_API_KEY",
        )

    try:
        body = response.json()
    except ValueError:
        return ApiError(
            http_status=response.status_code,
            body=response.text[:500],
            kind="unknown",
        )

    # An `{"error": ...}` object is never zero results — it is a failure.
    if isinstance(body, dict) and "error" in body:
        return ApiError(
            http_status=response.status_code,
            body=str(body["error"])[:500],
            kind=_error_kind(response.status_code),
        )

    if isinstance(body, list):
        return body
    if isinstance(body, dict) and isinstance(body.get("issues"), list):
        return body["issues"]

    return ApiError(
        http_status=response.status_code,
        body=f"unexpected response shape: {type(body).__name__}",
        kind="unknown",
    )


def _paginate(params: dict[str, Any], max_pages: int) -> tuple[list[dict], int, bool] | ApiError:
    """Walk `offset` in PAGE_SIZE chunks until a short read or the page cap."""
    key = _api_key()
    url = _validated_url()

    rows: list[dict] = []
    pages = 0
    truncated = False

    while pages < max_pages:
        page_params = {**params, "limit": PAGE_SIZE, "offset": pages * PAGE_SIZE}
        chunk = _rows_from(_get(url, page_params, key))
        if isinstance(chunk, ApiError):
            return chunk

        pages += 1
        rows.extend(chunk)

        if len(chunk) < PAGE_SIZE:
            break
    else:
        # Cap reached without a short read: more rows may exist upstream.
        truncated = True

    return rows, max(pages, 1), truncated


# --- Expanded single-issue fetch (trap-3 mitigation) ------------------------

# The collection endpoint (GET /api/companies/{id}/issues) silently strips
# several expanded fields: blockedBy, comments, ancestors, blocks,
# terminalBlockers, planDocument, workProducts.  Reading blockers through
# the collection path always reports "no blockers" even when they exist.
#
# The bare per-issue endpoint (GET /api/issues/{uuid}) returns the full
# expanded payload including all of the above.  This module therefore
# resolves the UUID through the collection, then re-fetches via the bare
# endpoint so callers of ``lookup_issue()`` see the true ``blockedBy`` set.
#
# ``lookup_issues()`` deliberately stays on the collection endpoint —
# callers must NOT trust ``blockedBy`` from list reads.


def _issue_from(response: requests.Response) -> dict | ApiError:
    """Extract a single expanded issue dict from a bare ``GET /api/issues/{uuid}``."""
    if response.status_code in (401, 403):
        raise AuthError(
            http_status=response.status_code,
            message=f"API rejected the credentials ({response.status_code})",
            hint="missing or invalid PAPERCLIP_API_KEY",
        )

    try:
        body = response.json()
    except ValueError:
        return ApiError(
            http_status=response.status_code,
            body=response.text[:500],
            kind="unknown",
        )

    if isinstance(body, dict) and "error" in body:
        return ApiError(
            http_status=response.status_code,
            body=str(body["error"])[:500],
            kind=_error_kind(response.status_code),
        )

    if isinstance(body, dict) and "id" in body:
        return body

    return ApiError(
        http_status=response.status_code,
        body=f"unexpected response shape: {type(body).__name__}",
        kind="unknown",
    )


def _fetch_expanded_issue(uuid: str) -> dict | ApiError:
    """Fetch a single issue by UUID via the bare ``GET /api/issues/{uuid}``.

    This intentionally bypasses :func:`_validated_url` because the bare
    per-issue endpoint is *not* company-scoped — that scoping guard only
    applies to collection operations.
    """
    key = _api_key()
    url = f"{API_ROOT}/api/issues/{uuid}"
    response = _get(url, {}, key)
    return _issue_from(response)


def _clean(params: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in params.items() if v not in (None, "", [])}


def _same(a: Any, b: str) -> bool:
    return isinstance(a, str) and a.strip().casefold() == b.casefold()


# --- Filter shape guards (NFM-4538, extended NFM-6158) ----------------------
# Every guard here runs before `_api_key()` and before any socket is opened, so
# a wrong-shaped filter can never reach the server and come back as a plausible
# unfiltered page — or in a shape the server rejects outright.

# The server's canonical spelling for "no assignee". Callers naturally write
# "None" or "nil"; raw non-canonical shapes were observed to 500 on the server
# (2026-12-08, NFM-6158), so the whole family is normalised here and never
# sent raw.
_UNASSIGNED = "null"
_NULLISH = frozenset({"null", "none", "nil"})

# Mapping-positioned filter keys, matched case-insensitively across the
# camelCase (server param) and snake_case (kwarg) spellings.
_FILTER_KEY_ALIASES = {
    "q": "q",
    "status": "status",
    "assigneeagentid": "assignee_agent_id",
    "assignee_agent_id": "assignee_agent_id",
    "parentid": "parent_id",
    "parent_id": "parent_id",
    "projectid": "project_id",
    "project_id": "project_id",
    "identifier": "identifier",
}


def _require_text(parameter: str, value: Any, hint: str) -> str | None:
    """Accept ``None`` or a non-blank ``str``; reject every other shape loudly."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise FilterError(parameter=parameter, received=type(value).__name__, hint=hint)
    return value.strip() or None


def _require_status_list(value: Any) -> list[str] | None:
    """Accept ``None`` or a sequence of status strings.

    A bare ``str`` is rejected rather than accepted, because ``",".join("done")``
    is ``"d,o,n,e"`` — a filter that matches nothing and returns the empty ``Ok``
    this module's contract reserves for "the API really has no matching issues".
    """
    if value is None:
        return None

    hint = (
        'expected a list of status strings — pass status=["done"], not status="done" '
        '(a bare string is shredded into "d,o,n,e", which matches nothing and returns '
        "an empty Ok that is indistinguishable from a genuine no-match)"
    )
    if isinstance(value, str):
        raise FilterError(parameter="status", received=repr(value), hint=hint)
    if not isinstance(value, (list, tuple, set, frozenset)):
        raise FilterError(parameter="status", received=type(value).__name__, hint=hint)

    statuses = [s.strip() for s in value if isinstance(s, str) and s.strip()]
    if len(statuses) != len(list(value)):
        raise FilterError(
            parameter="status",
            received=repr(value),
            hint="every status must be a non-blank string",
        )
    return statuses or None


def _require_uuid(parameter: str, value: Any, hint: str) -> str | None:
    """Accept ``None``, a blank string, or a UUID-shaped ``str``; else FilterError.

    A blank string is treated as "no filter" (the caller's evident intent), but
    anything else non-UUID is rejected pre-flight — the server 422s malformed
    shapes today and has 500'd on wrong shapes before (NFM-6158).
    """
    if value is None:
        return None
    if not isinstance(value, str):
        raise FilterError(parameter=parameter, received=type(value).__name__, hint=hint)
    stripped = value.strip()
    if not stripped:
        return None
    if not _UUID.match(stripped):
        raise FilterError(parameter=parameter, received=repr(value), hint=hint)
    return stripped


def _normalize_assignee(parameter: str, value: Any) -> str | None:
    """Accept ``None``, the null-sentinel family, or an agent UUID; else FilterError.

    ``"null"``/``"None"``/``"nil"`` in any casing all mean "unassigned" and are
    normalised to the canonical ``"null"`` the server documents, so no caller
    spelling can reach the server in a form it rejects.
    """
    if value is None:
        return None
    if not isinstance(value, str):
        raise FilterError(
            parameter=parameter,
            received=type(value).__name__,
            hint="expected an agent UUID string, or the literal 'null' for unassigned",
        )
    stripped = value.strip()
    if not stripped:
        return None
    if stripped.casefold() in _NULLISH:
        return _UNASSIGNED
    if _UUID.match(stripped):
        return stripped
    raise FilterError(
        parameter=parameter,
        received=repr(value),
        hint=(
            "expected an agent UUID, or the literal 'null' for unassigned — the server "
            "has rejected other shapes outright (HTTP 500 on 2026-12-08, NFM-6158)"
        ),
    )


def _status_values(value: Any) -> list[str] | None:
    """Lenient status normalisation for mapping values only.

    The kwarg form keeps the strict list-only rule (``",".join("done")``
    shredding), but inside a mapping ``{"status": "todo"}`` unambiguously means
    one status, so a bare string is wrapped here before the strict check runs.
    """
    if isinstance(value, str):
        return _require_status_list([value])
    return _require_status_list(value)


def _filters_from_mapping(mapping: Mapping[str, Any]) -> dict[str, Any]:
    """Interpret a mapping-positioned filter set (NFM-6158).

    ``lookup_issues({"parentId": P})`` is the shape callers naturally write —
    it produced a silent fuzzy-search superset before NFM-4538 and a hard
    reject after it. It is now first-class: keys match case-insensitively
    across camelCase and snake_case, unknown keys raise ``FilterError`` with
    zero HTTP calls, and explicit kwargs still override mapping values.
    """
    unknown = [key for key in mapping if str(key).casefold() not in _FILTER_KEY_ALIASES]
    if unknown:
        raise FilterError(
            parameter="filter mapping keys",
            received=repr(sorted(str(key) for key in unknown)),
            hint=(
                "unknown filter — valid keys: q, status, assigneeAgentId, parentId, "
                "projectId, identifier (camelCase and snake_case both accepted)"
            ),
        )

    filters: dict[str, Any] = {}
    for key, value in mapping.items():
        if value is None:
            continue
        slot = _FILTER_KEY_ALIASES[str(key).casefold()]
        filters.setdefault(slot, value)
    return filters


def _verified(
    rows: list[dict],
    *,
    status: list[str] | None,
    parent_id: str | None,
    identifier: str | None,
    assignee_agent_id: str | None,
    project_id: str | None,
) -> list[dict]:
    """Re-check server-side filters against the rows that came back.

    A server-side filter is an optimisation, never a guarantee: unrecognised
    parameters are dropped silently, so the response may be an unfiltered page.
    Every filter that can be checked from the collection projection is checked
    here. Returns a new list; never mutates the input.
    """
    checked = rows
    if status:
        wanted = frozenset(status)
        checked = [row for row in checked if row.get("status") in wanted]
    if parent_id:
        checked = [row for row in checked if row.get("parentId") == parent_id]
    if identifier:
        checked = [row for row in checked if _same(row.get("identifier"), identifier)]
    if assignee_agent_id == _UNASSIGNED:
        checked = [row for row in checked if row.get("assigneeAgentId") is None]
    elif assignee_agent_id:
        checked = [row for row in checked if row.get("assigneeAgentId") == assignee_agent_id]
    if project_id:
        checked = [row for row in checked if row.get("projectId") == project_id]
    return checked


# --- Public surface ----------------------------------------------------------


def lookup_issue(identifier: str, max_pages: int = DEFAULT_MAX_PAGES) -> LookupResult:
    """Fetch exactly one issue by identifier (``"NFM-1909"``) or UUID.

    Returns ``Ok`` with a single-element list, or ``NotFound``.
    Raises ``AuthError`` / ``WrongPath`` — see the module docstring.

    The returned issue dict includes expanded fields (``blockedBy``,
    ``comments``, ``ancestors``, etc.) by re-fetching via the bare per-issue
    endpoint after UUID resolution.  This is the trap-3 mitigation — see
    module docstring.
    """
    ident = (identifier or "").strip()
    if not ident:
        raise ValueError("identifier must be a non-empty string")

    # Fast path: caller already has the UUID — skip the collection entirely.
    if _UUID.match(ident):
        expanded = _fetch_expanded_issue(ident)
        if isinstance(expanded, ApiError):
            return expanded
        return Ok(issues=[expanded], pages_consumed=1)

    # The server's `q` search is relevance-ranked and fuzzy: it returns unrelated
    # rows for a nonsense identifier, so we must exact-match locally.
    query = _clean({"q": ident})

    page = _paginate(query, max_pages)
    if isinstance(page, ApiError):
        return page
    rows, pages, truncated = page

    for row in rows:
        if _same(row.get("identifier"), ident):
            # Re-fetch via the bare per-issue endpoint to get expanded fields
            # (blockedBy, comments, ancestors, etc.) that the collection strips.
            row_uuid = row.get("id")
            if row_uuid:
                expanded = _fetch_expanded_issue(row_uuid)
                if isinstance(expanded, ApiError):
                    # Fall back to the collection row if expanded fetch fails.
                    return Ok(issues=[row], pages_consumed=pages, truncated=truncated)
                return Ok(issues=[expanded], pages_consumed=pages, truncated=truncated)
            return Ok(issues=[row], pages_consumed=pages, truncated=truncated)

    if truncated:
        # We never saw the whole collection, so "absent" is not a safe claim.
        return ApiError(
            http_status=200,
            body=(
                f"scanned {pages} pages ({len(rows)} rows) without finding {ident!r}, "
                "but the page cap was hit — raise max_pages before concluding anything"
            ),
            kind="unknown",
        )

    return NotFound(identifier=ident)


def lookup_issues(
    q: str | Mapping[str, Any] | None = None,
    status: list[str] | None = None,
    assignee_agent_id: str | None = None,
    project_id: str | None = None,
    parent_id: str | None = None,
    identifier: str | None = None,
    max_pages: int = DEFAULT_MAX_PAGES,
) -> LookupResult:
    """List issues with optional filters, auto-paginating past the 1000-row cap.

    Returns ``Ok`` (possibly with an empty ``issues`` list — that means no row
    in the fetched pool satisfied the filters). Inspect ``Ok.truncated`` before
    treating the result as the complete set. Raises ``AuthError`` / ``WrongPath``
    / ``FilterError``.

    Call shapes
    -----------
    Keyword arguments are the primary form. A filter **mapping** is also
    accepted in the ``q`` slot — ``lookup_issues({"parentId": P})`` is the
    shape callers naturally write, and NFM-4538's hard reject of it kept
    producing surprise at call sites, so NFM-6158 made it first-class. Mapping
    keys match case-insensitively across camelCase and snake_case
    (``parentId`` == ``parent_id`` …); unknown keys raise ``FilterError`` with
    zero HTTP calls; explicit kwargs override mapping values; a bare-string
    status inside a mapping means one status.

    Filters
    -------
    ``q``
        Free-text relevance search. Fuzzy and server-ranked, so it is the one
        filter that is *not* re-checked locally — matching is the server's call.
        A ``str`` or a filter mapping; any other shape raises ``FilterError``
        rather than being serialised onto the query string.
    ``status``
        A **list** of status strings, e.g. ``["todo", "in_progress"]``. A bare
        string via the kwarg raises ``FilterError``; inside a mapping it means
        one status.
    ``assignee_agent_id``
        An agent UUID, or the literal ``"null"`` (any casing; ``"None"`` /
        ``"nil"`` accepted) for **unassigned** issues. The sentinel family is
        normalised to the canonical ``"null"`` before anything is sent, and
        rows are re-verified as unassigned client-side. Malformed values raise
        ``FilterError`` — the server has 500'd on raw wrong shapes
        (2026-12-08, NFM-6158).
    ``project_id`` / ``parent_id``
        Exact-match UUID filters. Non-UUID values raise ``FilterError``
        pre-flight (an identifier like ``"NFM-5324"`` is not a parent id).
    ``identifier``
        Exact identifier such as ``"NFM-3880"``. The server has no identifier
        filter and silently ignores the parameter, so this narrows via ``q``
        and then exact-matches locally. Prefer :func:`lookup_issue` for a
        single issue — it also returns the expanded payload.

    Every filter except ``q`` is re-verified against the returned rows, so a
    non-empty result provably satisfies what you asked for.
    """
    if isinstance(q, Mapping):
        mapping = _filters_from_mapping(q)
        q = mapping.get("q")
        status = status if status is not None else _status_values(mapping.get("status"))
        assignee_agent_id = (
            assignee_agent_id if assignee_agent_id is not None else mapping.get("assignee_agent_id")
        )
        project_id = project_id if project_id is not None else mapping.get("project_id")
        parent_id = parent_id if parent_id is not None else mapping.get("parent_id")
        identifier = identifier if identifier is not None else mapping.get("identifier")
    elif q is not None and not isinstance(q, str):
        raise FilterError(
            parameter="q",
            received=type(q).__name__,
            hint=(
                "expected a search string or a filter mapping — pass explicit keywords "
                'instead, e.g. {"parentId": ...}, status=["todo"], assignee_agent_id=...'
            ),
        )

    q = _require_text("q", q, "expected a search string")
    statuses = _require_status_list(status)
    assignee_agent_id = _normalize_assignee("assignee_agent_id", assignee_agent_id)
    project_id = _require_uuid("project_id", project_id, "expected a project UUID string")
    parent_id = _require_uuid(
        "parent_id",
        parent_id,
        "expected a parent issue UUID string (note: the server parameter is `parentId`; "
        '`parentIssueId` is silently ignored, and an issue identifier like "NFM-5324" '
        "is not a parent id)",
    )
    identifier = _require_text(
        "identifier", identifier, 'expected an issue identifier string such as "NFM-3880"'
    )

    if q is not None and identifier is not None:
        raise FilterError(
            parameter="identifier",
            received=repr(identifier),
            hint=(
                "cannot be combined with q= — both drive the same server-side search "
                "parameter; drop one"
            ),
        )

    params = _clean(
        {
            # `identifier` has no server-side filter, so narrow the search with it.
            "q": q if q is not None else identifier,
            "status": ",".join(statuses) if statuses else None,
            "assigneeAgentId": assignee_agent_id,
            "projectId": project_id,
            "parentId": parent_id,
        }
    )

    page = _paginate(params, max_pages)
    if isinstance(page, ApiError):
        return page

    rows, pages, truncated = page
    rows = _verified(
        rows,
        status=statuses,
        parent_id=parent_id,
        identifier=identifier,
        assignee_agent_id=assignee_agent_id,
        project_id=project_id,
    )
    return Ok(issues=rows, pages_consumed=pages, truncated=truncated)
