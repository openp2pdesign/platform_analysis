"""
A whole repository with the existing functions: deleted accounts, bots, what
cannot be read, and an empty network for each analysis. Objects are invented.
"""

import datetime
import inspect
import time
from collections import Counter
from types import SimpleNamespace

import networkx as nx
import pytest
from github import GithubException, RateLimitExceededException

from platform_analysis import git, github_analysis

DAY = datetime.datetime(2018, 1, 1, tzinfo=datetime.timezone.utc)


class User(SimpleNamespace):
    """An account. Nothing should ask for its e-mail address."""

    def __init__(self, login, type="User"):
        super().__init__(login=login, type=type, avatar_url="a/" + login)

    @property
    def email(self):
        raise AssertionError("The e-mail address was read")


OLIVIA, BOB = User("Olivia"), User("Bob")
ROBOT = User("robot[bot]", "Bot")
GHOST = User("ghost")


def refuse(status, error=GithubException):
    def refused():
        raise error(status, {"message": "No"}, {})
        yield
    return refused


def text(user, body="Text", number=1, **more):
    return SimpleNamespace(
        id=number, user=user, body=body, created_at=DAY, **more)


def issue(user, comments=(), assignees=(), number=1):
    return text(user, number=number, title="Title", assignees=list(assignees),
                get_comments=lambda: list(comments))


def pull(user, merged_by=None, merged=False, assignee=None, comments=()):
    return SimpleNamespace(
        id=9, title="Pull", user=user, created_at=DAY, merged_at=DAY,
        is_merged=lambda: merged, merged_by=merged_by, merge_commit_sha="m",
        assignee=assignee, get_comments=lambda: list(comments))


def commit(sha, author):
    return SimpleNamespace(
        sha=sha, author=author, committer=author, commit=SimpleNamespace(
            message="Message", author=SimpleNamespace(date=DAY, name="Git")))


def make(name="Olivia/repo", owner=OLIVIA, **lists):
    def get(key):
        found = lists.get(key, [])
        return found if callable(found) else lambda *a, **k: list(found)
    return SimpleNamespace(
        owner=owner, full_name=name, created_at=DAY, has_issues=True,
        clone_url="invented", get_commit=lists.get(
            "commit", lambda sha: next(refuse(404)())),
        **{"get_" + key: get(key) for key in (
            "stargazers", "collaborators", "contributors", "watchers",
            "subscribers", "issues", "commits", "comments", "forks",
            "pulls")})


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    """No git, and an error if something waits."""
    def wait(seconds):
        raise AssertionError("Waited %s seconds" % seconds)
    monkeypatch.setattr(time, "sleep", wait)
    if hasattr(github_analysis, "sleep"):
        monkeypatch.setattr(github_analysis, "sleep", wait)
    monkeypatch.setattr(
        git, "git_remote_repo_log", lambda url, path, log_type: {})


def analyse(repository):
    graph = nx.MultiDiGraph()
    github_analysis.repo_analysis(repository, "/tmp", graph)
    github_analysis.fork_analysis(repository, graph)
    github_analysis.pull_requests_analysis(repository, graph)
    return github_analysis.clean_graph(graph)


def links(graph):
    return Counter((u, v, d["type"]) for u, v, d in graph.edges(data=True))


CREATED = ("Olivia", "Olivia/repo", "repository creation")


def test_commits_are_read_without_waiting():
    analyse(make(commits=[commit("c%d" % n, BOB) for n in range(5)]))


def test_the_github_functions_do_not_use_ratelimit():
    assert "ratelimit" not in inspect.getsource(github_analysis)


# Deleted accounts: the API gives nothing, or the account "ghost"

@pytest.mark.parametrize("gone", [None, GHOST])
def test_deleted_accounts_do_not_stop_the_analysis(gone):
    graph = analyse(make(
        issues=[issue(gone, [text(BOB, "@Olivia", 2), text(gone, "@Bob", 3),
                             text(OLIVIA, "Yes", 4)], [BOB])],
        pulls=lambda state: [pull(gone, BOB, True, OLIVIA, [text(gone)])]
        if state == "closed" else [],
        forks=[SimpleNamespace(owner=gone, full_name="x/y", created_at=DAY)],
        stargazers=[gone], commits=[commit("c1", gone)]))
    # What people did among themselves is still there, and nobody is invented
    assert links(graph) == Counter([
        CREATED, ("Bob", "Olivia", "comment mention"),
        ("Olivia", "Bob", "issue comment"),
        ("Olivia", "Olivia", "pull request assignee")])
    assert set(graph) == {"Olivia", "Bob", "Olivia/repo"}


def test_deleted_accounts_are_reported():
    github_analysis.not_read.clear()
    analyse(make(issues=[issue(None, [text(None, number=2),
                                      text(GHOST, number=3)])]))
    said = " ".join(github_analysis.describe_not_read())
    assert "issue by a deleted account: 1" in said
    assert "issue comment by a deleted account: 2" in said


# What cannot be read

@pytest.mark.parametrize("status", [403, 404])
def test_no_permission_to_list_collaborators(status):
    github_analysis.not_read.clear()
    graph = analyse(make(collaborators=refuse(status), contributors=[BOB]))
    assert graph.nodes["Bob"]["contributor"] == "Yes"
    assert github_analysis.describe_not_read() == [
        "list of collaborators: Olivia/repo"]


def test_other_errors_still_stop_the_analysis():
    for error in (refuse(500), refuse(403, RateLimitExceededException)):
        with pytest.raises(GithubException):
            analyse(make(collaborators=error))


def comment_on(sha, user, body="Text"):
    return SimpleNamespace(commit_id=sha, created_at=DAY, body=body, user=user)


def test_comments_on_a_commit_outside_the_main_branch():
    github_analysis.not_read.clear()
    comments = [comment_on("other", OLIVIA), comment_on("other", OLIVIA)]
    known = make(comments=comments, commit=lambda sha: commit(sha, BOB))
    assert links(analyse(known)) == Counter([
        CREATED, *[("Olivia", "Bob", "commit comment")] * 2,
        ("Olivia", "Olivia", "commit comment")])
    assert github_analysis.describe_not_read() == []
    # GitHub does not have the commit any more
    for status in (404, 422):
        lost = make(comments=comments,
                    commit=lambda sha: next(refuse(status)()))
        assert links(analyse(lost)) == Counter([
            CREATED, ("Olivia", "Olivia", "commit comment")])
        assert github_analysis.describe_not_read() == [
            "commit that has comments: other"]


# E-mail addresses and bots

def test_no_email_addresses(monkeypatch):
    history = {"A": [{
        "@node": "c1", "date": "2018-01-01", "msg": "m",
        "author": {"#text": "Git", "@email": "git@example.org"}}]}
    monkeypatch.setattr(
        git, "git_remote_repo_log", lambda url, path, log_type: history)
    graph = analyse(make(issues=[issue(BOB)], stargazers=[OLIVIA]))
    assert {d["email"] for n, d in graph.nodes(data=True)} == {"None"}


def test_accounts_have_their_kind(monkeypatch):
    history = {"A": [{
        "@node": sha, "date": "2018-01-01", "msg": "m",
        "author": {"#text": name, "@email": "x"}} for sha, name in [
            ("c1", "Robot"), ("c2", "Someone"), ("c3", "old[bot]")]]}
    monkeypatch.setattr(
        git, "git_remote_repo_log", lambda url, path, log_type: history)
    graph = analyse(make(
        owner=User("Company", "Organization"), name="Company/repo",
        issues=[issue(BOB, [text(BOB, "@Nobody")])],
        commits=[commit("c1", ROBOT)],
        forks=[SimpleNamespace(
            owner=User("Forker"), full_name="x/y", created_at=DAY)]))
    assert {n: d["kind"] for n, d in graph.nodes(data=True)} == {
        "Company": "organization", "Company/repo": "repository",
        "Bob": "person", "Forker": "person", "robot[bot]": "bot",
        "old[bot]": "bot", "Someone": "unknown", "Nobody": "unknown"}
    # Bots are marked, not removed
    assert ("robot[bot]", "old[bot]", "commit") in links(graph) or (
        "old[bot]", "robot[bot]", "commit") in links(graph)


# An empty network for each analysis

@pytest.fixture
def two_repositories(monkeypatch):
    def get_repo(name):
        return make("Olivia/" + name, issues=[issue(BOB)],
                    collaborators=refuse(403))
    monkeypatch.setattr(github_analysis, "Github", lambda **options:
                        SimpleNamespace(get_user=lambda name: SimpleNamespace(
                            get_repo=get_repo)))
    monkeypatch.setattr(
        github_analysis, "github_login", github_analysis.github_login)


def run(name, **options):
    with pytest.warns(UserWarning, match="collaborators: Olivia/" + name):
        return github_analysis.github_analysis(
            name, "Olivia", "me", "a-token", "/tmp", **options)


def test_each_analysis_starts_with_an_empty_network(two_repositories):
    first, second = run("one"), run("two")
    assert "Olivia/one" in first and "Olivia/two" not in first
    assert "Olivia/two" in second and "Olivia/one" not in second


def test_joining_repositories_is_a_choice(two_repositories):
    graph = nx.MultiDiGraph()
    assert run("one", graph=graph) is graph
    run("two", graph=graph)
    assert {"Olivia/one", "Olivia/two"} < set(graph)
    keys = [key for u, v, key in graph.edges(keys=True)]
    assert len(keys) == len(set(keys)) == 2
