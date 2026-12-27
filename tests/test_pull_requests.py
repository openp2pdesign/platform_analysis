"""Links created by pull requests and forks, with invented GitHub objects."""

import datetime
from collections import Counter
from types import SimpleNamespace

import networkx as nx

from platform_analysis.github_analysis import (
    fork_analysis, pull_requests_analysis)

DAY = datetime.datetime(2018, 1, 1)


class User:
    """Like the users of PyGithub, an object that can be used as a node."""

    def __init__(self, login):
        self.login = login
        self.email = login + "@example.org"
        self.avatar_url = "None"


OWNER = User("Olivia")


def pull(number, author, merged_by=None, assignee=None):
    return SimpleNamespace(
        id=number, title="Pull %d" % number, user=author, created_at=DAY,
        is_merged=lambda: merged_by is not None, merged_by=merged_by,
        merged_at=DAY, merge_commit_sha="sha%d" % number, assignee=assignee,
        get_comments=lambda: [])


def repository(closed=(), opened=(), forks=()):
    return SimpleNamespace(
        owner=OWNER,
        get_forks=lambda: list(forks),
        get_pulls=lambda state: list(closed if state == "closed" else opened))


def types(graph):
    return Counter(d["type"] for u, v, d in graph.edges(data=True))


def test_three_pull_requests_and_a_fork_stay_four_links():
    alice = User("Alice")
    fork = SimpleNamespace(owner=alice, full_name="Alice/repo", created_at=DAY)
    repo = repository(opened=[pull(n, alice) for n in (1, 2, 3)], forks=[fork])
    graph = nx.MultiDiGraph()
    local_forks = fork_analysis(repo, graph)
    local_pulls = pull_requests_analysis(repo, graph)
    assert graph.number_of_edges("Alice", "Olivia") == 4
    assert types(graph)["fork"] == 1
    assert local_forks.number_of_edges() == 1
    assert local_pulls.number_of_edges() == 3


def test_fork_does_not_replace_an_earlier_link():
    from platform_analysis import github_analysis
    graph = nx.MultiDiGraph()
    # The last link added by the other functions uses the current key
    graph.add_edge(
        "Alice", "Olivia", key=github_analysis.edge_key, type="commit")
    fork = SimpleNamespace(
        owner=User("Alice"), full_name="Alice/repo", created_at=DAY)
    fork_analysis(repository(forks=[fork]), graph)
    assert types(graph) == {"commit": 1, "fork": 1}


def test_owner_merging_their_own_pull_request_makes_two_links():
    graph = nx.MultiDiGraph()
    pull_requests_analysis(
        repository(closed=[pull(1, OWNER, merged_by=OWNER)]), graph)
    assert graph.number_of_edges("Olivia", "Olivia") == 2


def test_pull_request_that_is_not_merged_is_not_labelled_merged():
    graph = nx.MultiDiGraph()
    local_graph = pull_requests_analysis(
        repository(closed=[pull(1, User("Alice"))],
                   opened=[pull(2, User("Bob"))]), graph)
    for each_graph in (graph, local_graph):
        assert set(types(each_graph)) == {"created a pull request"}


def test_merged_pull_request_is_labelled_merged_once():
    graph = nx.MultiDiGraph()
    pull_requests_analysis(
        repository(closed=[pull(1, User("Alice"), merged_by=User("Bob"))]),
        graph)
    assert sorted((u, v, d["type"]) for u, v, d in graph.edges(data=True)) == [
        ("Alice", "Olivia", "created a pull request"),
        ("Bob", "Alice", "merged pull request")]


def test_assignee_is_a_username():
    graph = nx.MultiDiGraph()
    pull_requests_analysis(
        repository(opened=[pull(1, User("Alice"), assignee=User("Bob"))]),
        graph)
    assert set(graph.nodes()) == {"Alice", "Bob", "Olivia"}
    assert types(graph)["pull request assignee"] == 1
    assert graph.has_edge("Olivia", "Bob")


def test_assignee_already_in_the_graph_is_still_marked_as_assignee():
    graph = nx.MultiDiGraph()
    graph.add_node("Bob")
    pull_requests_analysis(
        repository(opened=[pull(1, User("Alice"), assignee=User("Bob"))]),
        graph)
    assert graph.nodes["Bob"]["pull request assignee"] == "Yes"
