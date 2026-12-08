"""Unit tests for paperclip_issue_lookup.py — filter-shape guarantees (NFM-6158).

Offline, monkeypatched — no network, no Paperclip access. Extends the
NFM-4538 guard set (see scripts/verify_paperclip_issue_lookup.py for the live
acceptance gate) with the NFM-6158 contract amendments:

- the mapping form ``lookup_issues({"parentId": P})`` is accepted and returns
  only rows that satisfy every requested filter. That mapping-positional shape
  is what callers naturally write (the CPO wrote it twice across NFM-4538 and
  NFM-6158); NFM-4538 rejected it, NFM-6158 interprets it — unknown keys still
  raise, so the loudness is preserved where it matters
- the ``assigneeAgentId`` null-sentinel family (``"null"``/``"None"``/``"nil"``,
  any case) is normalised to the canonical ``"null"`` the server documents, and
  rows are re-verified client-side as unassigned — no param shape reaches the
  server in a form it rejects (a ``500`` was observed on 2026-12-08)
- UUID-shaped filters (``assignee_agent_id`` / ``parent_id`` / ``project_id``)
  are validated pre-flight: malformed values raise ``FilterError`` with zero
  HTTP calls instead of degrading into a server error or an unfiltered page
- every filter except free-text ``q`` is re-verified against the returned rows,
  so a non-empty result provably satisfies what was asked for
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(_SCRIPTS_DIR))

import paperclip_issue_lookup as plu  # noqa: E402

FAKE_BASE_URL = "https://paperclip.test/api/companies/test-company/issues"
PARENT = "357d1b73-0de8-4d7f-a90d-ac50e22a3072"
OTHER_PARENT = "990cdabf-1815-4e47-9365-517302444390"
AGENT = "98fc3168-be45-4673-808e-22238b366352"
OTHER_AGENT = "2ee2415b-e43e-4806-888f-c231e60facaf"
PROJECT = "ec7c0ded-5688-4002-8d0c-672597244875"
OTHER_PROJECT = "0f6e9a5a-65b3-4c07-8d0c-672597244875"


def row(num, status="todo", parent=None, assignee=None, project=None):
    return {
        "id": f"00000000-0000-0000-0000-{num:012d}",
        "identifier": f"NFM-{num}",
        "issueNumber": num,
        "status": status,
        "parentId": parent,
        "assigneeAgentId": assignee,
        "projectId": project,
    }


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.status_code = status_code
        self.text = str(payload)
        self._payload = payload

    def json(self):
        return self._payload


class FakeRequests:
    """Serves `rows` paged exactly like the collection endpoint; records calls.

    Bare per-issue URLs (``/api/issues/{uuid}``) are served from `bare` keyed by
    uuid. When `response` is set, every call returns it verbatim (error shapes).

    Filter params are deliberately ignored — the dropped-param failure mode the
    NFM-6158 incident turned on — so every positive filter test below also
    proves the client-side ``_verified`` post-filter holds when the server
    answers a filtered call with a superset.
    """

    def __init__(self, rows, bare=None, response=None):
        self.rows = rows
        self.bare = bare or {}
        self.response = response
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "params": dict(params or {})})
        if self.response is not None:
            return self.response
        if "/api/issues/" in url and "/companies/" not in url:
            return FakeResponse(self.bare[url.rsplit("/", 1)[1]])
        offset = int((params or {}).get("offset", 0))
        limit = int((params or {}).get("limit", 1000))
        return FakeResponse(self.rows[offset : offset + limit])


@pytest.fixture
def api(monkeypatch):
    """Wire the module to a fake company-scoped endpoint; returns the fake."""
    monkeypatch.setattr(plu, "BASE_URL", FAKE_BASE_URL)
    monkeypatch.setenv("PAPERCLIP_API_KEY", "test-key")
    fake = FakeRequests([])
    monkeypatch.setattr(plu, "requests", fake)
    return fake


class TestMappingFormAcceptance:
    """``lookup_issues({...})`` positional mappings are filters, not search text."""

    def test_parentid_mapping_returns_only_true_children(self, api):
        api.rows = [
            row(1, parent=PARENT),
            row(2, parent=PARENT),
            row(3, parent=OTHER_PARENT),
            row(4, parent=None),
        ]
        result = plu.lookup_issues({"parentId": PARENT})
        assert isinstance(result, plu.Ok)
        assert [i["identifier"] for i in result.issues] == ["NFM-1", "NFM-2"]
        assert all(c["params"].get("parentId") == PARENT for c in api.calls)

    def test_status_mapping_returns_only_matching_rows(self, api):
        api.rows = [row(1, status="todo"), row(2, status="done"), row(3, status="cancelled")]
        result = plu.lookup_issues({"status": "todo"})
        assert isinstance(result, plu.Ok)
        assert [i["identifier"] for i in result.issues] == ["NFM-1"]
        assert api.calls[0]["params"]["status"] == "todo"

    def test_status_mapping_accepts_list_value(self, api):
        api.rows = [row(1, status="todo"), row(2, status="done")]
        result = plu.lookup_issues({"status": ["todo"]})
        assert isinstance(result, plu.Ok)
        assert [i["identifier"] for i in result.issues] == ["NFM-1"]
        assert api.calls[0]["params"]["status"] == "todo"

    def test_mapping_and_kwargs_intersect(self, api):
        api.rows = [
            row(1, status="todo", parent=PARENT),
            row(2, status="done", parent=PARENT),
            row(3, status="todo", parent=None),
        ]
        result = plu.lookup_issues({"parentId": PARENT}, status=["todo"])
        assert isinstance(result, plu.Ok)
        assert [i["identifier"] for i in result.issues] == ["NFM-1"]

    def test_mapping_identifier_exact_match(self, api):
        api.rows = [row(1), row(2)]
        result = plu.lookup_issues({"identifier": "NFM-2"})
        assert isinstance(result, plu.Ok)
        assert [i["identifier"] for i in result.issues] == ["NFM-2"]

    @pytest.mark.parametrize(
        "mapping",
        [
            {"bogusFilter": "x"},
            # Both names are silently ignored by the server (probed 2026-12-09,
            # NFM-6158): the correct key is `parentId`, and there is no
            # issue-number filter — both must raise instead of degrading.
            {"parentIssueId": PARENT},
            {"issueNumber": 6158},
        ],
        ids=["bogus-filter", "parentIssueId", "issueNumber"],
    )
    def test_mapping_unknown_key_raises_zero_http(self, api, mapping):
        with pytest.raises(plu.FilterError) as exc:
            plu.lookup_issues(mapping)
        assert api.calls == []
        assert next(iter(mapping)) in str(exc.value)

    def test_empty_mapping_is_unfiltered(self, api):
        api.rows = [row(1), row(2)]
        result = plu.lookup_issues({})
        assert isinstance(result, plu.Ok)
        assert len(result.issues) == 2
        sent = api.calls[0]["params"]
        assert not any(
            k in sent for k in ("status", "parentId", "assigneeAgentId", "projectId", "q")
        )

    def test_explicit_kwargs_override_mapping(self, api):
        api.rows = [row(1, parent=PARENT), row(2, parent=OTHER_PARENT)]
        result = plu.lookup_issues({"parentId": PARENT}, parent_id=OTHER_PARENT)
        assert isinstance(result, plu.Ok)
        assert [i["identifier"] for i in result.issues] == ["NFM-2"]
        assert api.calls[0]["params"]["parentId"] == OTHER_PARENT


class TestQShapeGuards:
    """A non-str, non-mapping ``q`` raises instead of being serialised as search text."""

    def test_int_q_raises_zero_http(self, api):
        with pytest.raises(plu.FilterError):
            plu.lookup_issues(123)
        assert api.calls == []

    def test_list_q_raises_zero_http(self, api):
        with pytest.raises(plu.FilterError):
            plu.lookup_issues(["a"])
        assert api.calls == []


class TestAssigneeSentinel:
    """The null-sentinel family means "unassigned" and never reaches the server raw."""

    @pytest.mark.parametrize("sentinel", ["null", "NULL", "None", "NONE", "nil", "none"])
    def test_sentinel_family_normalized_to_canonical_null(self, api, sentinel):
        api.rows = [row(1, assignee=None), row(2, assignee=AGENT)]
        result = plu.lookup_issues(assignee_agent_id=sentinel)
        assert isinstance(result, plu.Ok)
        assert api.calls[0]["params"]["assigneeAgentId"] == "null"
        assert [i["identifier"] for i in result.issues] == ["NFM-1"]

    def test_sentinel_postfilters_unassigned_rows(self, api):
        api.rows = [
            row(1, assignee=None),
            row(2, assignee=OTHER_AGENT),
            row(3, assignee=AGENT),
        ]
        result = plu.lookup_issues(assignee_agent_id="null")
        assert isinstance(result, plu.Ok)
        assert [i["identifier"] for i in result.issues] == ["NFM-1"]

    @pytest.mark.parametrize("sentinel", ["null", "None", "NIL"])
    def test_mapping_sentinel_form(self, api, sentinel):
        api.rows = [row(1, assignee=None), row(2, assignee=AGENT)]
        result = plu.lookup_issues({"assigneeAgentId": sentinel})
        assert isinstance(result, plu.Ok)
        assert api.calls[0]["params"]["assigneeAgentId"] == "null"
        assert [i["identifier"] for i in result.issues] == ["NFM-1"]

    @pytest.mark.parametrize("bad", ["not-a-uuid", "agent-123", "0"])
    def test_malformed_assignee_raises_zero_http(self, api, bad):
        with pytest.raises(plu.FilterError) as exc:
            plu.lookup_issues(assignee_agent_id=bad)
        assert api.calls == []
        assert "null" in str(exc.value)


class TestUuidShapeGuards:
    """UUID filters validate pre-flight — a wrong-shaped value can never be sent."""

    @pytest.mark.parametrize("bad", ["NFM-5324", "not-a-uuid"])
    def test_malformed_parent_id_raises_zero_http(self, api, bad):
        with pytest.raises(plu.FilterError):
            plu.lookup_issues(parent_id=bad)
        assert api.calls == []

    @pytest.mark.parametrize("bad", ["proj-1", "not-a-uuid"])
    def test_malformed_project_id_raises_zero_http(self, api, bad):
        with pytest.raises(plu.FilterError):
            plu.lookup_issues(project_id=bad)
        assert api.calls == []

    def test_empty_string_filters_are_no_ops(self, api):
        api.rows = [row(1), row(2)]
        result = plu.lookup_issues(parent_id="", project_id="", assignee_agent_id="")
        assert isinstance(result, plu.Ok)
        assert len(result.issues) == 2
        sent = api.calls[0]["params"]
        assert not any(k in sent for k in ("parentId", "projectId", "assigneeAgentId"))


class TestClientSidePostFilter:
    """Every structured filter is re-verified against the rows that came back."""

    def test_assignee_uuid_postfiltered(self, api):
        api.rows = [row(1, assignee=AGENT), row(2, assignee=OTHER_AGENT)]
        result = plu.lookup_issues(assignee_agent_id=AGENT)
        assert isinstance(result, plu.Ok)
        assert [i["identifier"] for i in result.issues] == ["NFM-1"]

    def test_project_id_postfiltered(self, api):
        api.rows = [row(1, project=PROJECT), row(2, project=OTHER_PROJECT)]
        result = plu.lookup_issues(project_id=PROJECT)
        assert isinstance(result, plu.Ok)
        assert [i["identifier"] for i in result.issues] == ["NFM-1"]

    def test_status_list_postfiltered(self, api):
        api.rows = [row(1, status="todo"), row(2, status="done")]
        result = plu.lookup_issues(status=["todo"])
        assert isinstance(result, plu.Ok)
        assert [i["identifier"] for i in result.issues] == ["NFM-1"]

    def test_parent_id_kwarg_postfiltered(self, api):
        api.rows = [row(1, parent=PARENT), row(2, parent=OTHER_PARENT)]
        result = plu.lookup_issues(parent_id=PARENT)
        assert isinstance(result, plu.Ok)
        assert [i["identifier"] for i in result.issues] == ["NFM-1"]

    def test_all_filters_compose(self, api):
        api.rows = [
            row(1, status="todo", parent=PARENT, assignee=None, project=PROJECT),
            row(2, status="done", parent=PARENT, assignee=None, project=PROJECT),
            row(3, status="todo", parent=OTHER_PARENT, assignee=None, project=PROJECT),
            row(4, status="todo", parent=PARENT, assignee=AGENT, project=PROJECT),
            row(5, status="todo", parent=PARENT, assignee=None, project=OTHER_PROJECT),
        ]
        result = plu.lookup_issues(
            {"parentId": PARENT}, status=["todo"], assignee_agent_id="null", project_id=PROJECT
        )
        assert isinstance(result, plu.Ok)
        assert [i["identifier"] for i in result.issues] == ["NFM-1"]


class TestExistingContractGuards:
    """NFM-4538's reject-loud shapes stay rejected."""

    def test_bare_string_status_kwarg_still_rejected(self, api):
        with pytest.raises(plu.FilterError):
            plu.lookup_issues(status="done")
        assert api.calls == []

    def test_unknown_kwarg_is_typeerror(self, api):
        with pytest.raises(TypeError):
            plu.lookup_issues(parentIssueId=PARENT)
        assert api.calls == []

    def test_identifier_kwarg_exact_match(self, api):
        api.rows = [row(1), row(2)]
        result = plu.lookup_issues(identifier="NFM-1")
        assert isinstance(result, plu.Ok)
        assert [i["identifier"] for i in result.issues] == ["NFM-1"]

    def test_q_and_identifier_conflict_still_rejected(self, api):
        with pytest.raises(plu.FilterError):
            plu.lookup_issues("search text", identifier="NFM-1")
        assert api.calls == []


class TestLookupIssue:
    """The single-issue fetch contract, including the trap-3 expanded payload."""

    def test_uuid_fast_path_returns_bare_expanded_row(self, api):
        api.bare = {"00000000-0000-0000-0000-000000000007": row(7)}
        result = plu.lookup_issue("00000000-0000-0000-0000-000000000007")
        assert isinstance(result, plu.Ok)
        assert result.issues[0]["identifier"] == "NFM-7"
        assert result.pages_consumed == 1
        assert api.calls[0]["url"].endswith("/api/issues/00000000-0000-0000-0000-000000000007")

    def test_identifier_search_expands_via_bare_endpoint(self, api):
        api.rows = [row(9)]
        api.bare = {row(9)["id"]: dict(row(9), blockedBy=["NFM-1"])}
        result = plu.lookup_issue("NFM-9")
        assert isinstance(result, plu.Ok)
        assert result.issues[0]["blockedBy"] == ["NFM-1"]
        assert len(api.calls) == 2  # collection q search, then bare per-issue fetch

    def test_bare_fetch_failure_falls_back_to_collection_row(self, api):
        api.rows = [row(9)]
        api.bare = {row(9)["id"]: {"error": "boom"}}
        result = plu.lookup_issue("NFM-9")
        assert isinstance(result, plu.Ok)
        assert result.issues[0]["identifier"] == "NFM-9"

    def test_absent_identifier_is_not_found(self, api):
        api.rows = [row(1)]
        result = plu.lookup_issue("NFM-404")
        assert isinstance(result, plu.NotFound)
        assert result.identifier == "NFM-404"

    def test_absent_identifier_with_capped_pool_is_api_error(self, api, monkeypatch):
        monkeypatch.setattr(plu, "PAGE_SIZE", 2)
        api.rows = [row(n) for n in range(1, 7)]  # 6 rows = 3 pages at PAGE_SIZE=2
        result = plu.lookup_issue("NFM-404", max_pages=2)
        assert isinstance(result, plu.ApiError)
        assert "page cap" in result.body

    def test_missing_key_raises_preflight_auth_error(self, api, monkeypatch):
        monkeypatch.delenv("PAPERCLIP_API_KEY")
        with pytest.raises(plu.AuthError) as exc:
            plu.lookup_issue("NFM-1")
        assert exc.value.preflight is True
        assert api.calls == []

    def test_blank_identifier_raises_value_error(self, api):
        with pytest.raises(ValueError):
            plu.lookup_issue("   ")
        assert api.calls == []


class TestHttpErrorBranches:
    """Server error shapes stay returned values, never "zero issues"."""

    def test_error_object_becomes_api_error(self, api):
        api.response = FakeResponse({"error": "Missing companyId"}, status_code=400)
        result = plu.lookup_issues()
        assert isinstance(result, plu.ApiError)
        assert result.http_status == 400
        assert "Missing companyId" in result.body

    def test_non_json_becomes_api_error(self, api):
        api.response = FakeResponse("not json", status_code=200)
        api.response.json = lambda: (_ for _ in ()).throw(ValueError("no json"))
        result = plu.lookup_issues()
        assert isinstance(result, plu.ApiError)
        assert result.kind == "unknown"

    def test_401_raises_auth_error(self, api):
        api.response = FakeResponse({"error": "Unauthorized"}, status_code=401)
        with pytest.raises(plu.AuthError):
            plu.lookup_issues()

    def test_429_is_rate_limited(self, api):
        api.response = FakeResponse({"error": "slow down"}, status_code=429)
        result = plu.lookup_issues()
        assert isinstance(result, plu.ApiError)
        assert result.kind == "rate_limited"
