"""The code does not use deprecated parts of the packages it needs."""

import warnings
from types import SimpleNamespace

import networkx as nx
import pytest
from github import Github

from platform_analysis import github_analysis


@pytest.fixture(autouse=True)
def warnings_are_errors():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        yield


@pytest.fixture
def seen(monkeypatch):
    """The user name and the way of logging in, without using GitHub."""
    seen = {}

    def get_user(self, username):
        seen.update(username=username, auth=self.requester.auth)
        return SimpleNamespace(
            get_repos=lambda: [SimpleNamespace(name="repo")],
            get_repo=lambda name: name)

    monkeypatch.setattr(Github, "get_user", get_user)
    # github_login is also the name of the connection: put it back after
    monkeypatch.setattr(
        github_analysis, "github_login", github_analysis.github_login)
    return seen


def test_login_with_a_token(seen):
    # The module also uses this name for the connection
    login = github_analysis.github_login
    results = login("alice", "a-token")
    assert results[0]["name"] == "repo"
    assert seen["username"] == "alice"
    assert seen["auth"].token == "a-token"


def test_analysis_with_a_username_and_a_token(seen, monkeypatch):
    for name in ("repo_analysis", "fork_analysis", "pull_requests_analysis"):
        monkeypatch.setattr(github_analysis, name, lambda **options: None)
    github_analysis.github_analysis("repo", "alice", "bob", "a-token", "/tmp")
    assert seen["username"] == "alice"
    assert seen["auth"].login == "bob"
    assert seen["auth"].password == "a-token"


def test_only_the_first_assignee_of_an_issue_counts():
    """As in GitHub's assignee, which PyGithub replaces with assignees."""

    class Issue(SimpleNamespace):
        @property
        def assignee(self):
            warnings.warn("Use assignees instead", DeprecationWarning)

    def user(login):
        return SimpleNamespace(login=login, email="None", avatar_url="None")

    issue = Issue(
        id=1, title="Title", body="Text", created_at=None, user=user("Alice"),
        assignees=[user("Bob"), user("Carol")], get_comments=lambda: [])
    graph = nx.MultiDiGraph()
    github_analysis.issue_analysis(issue, graph)
    assert list(graph.edges()) == [("Alice", "Bob")]
