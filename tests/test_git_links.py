"""
Links between people who changed the same file.

Specification: Figure 1 of Menichinelli (2017),
https://doi.org/10.1080/14606925.2017.1352869
Each person is linked to everyone who changed the same file before.
"""

import networkx as nx
from dateutil.parser import parse

from platform_analysis.git import git_repo_analysis

# Format of git's %aD. The weekdays are deliberately not in alphabetical order.
MONDAY = "Mon, 1 Jan 2018 10:00:00 +0000"
TUESDAY = "Tue, 2 Jan 2018 10:00:00 +0000"
WEDNESDAY = "Wed, 3 Jan 2018 10:00:00 +0000"
FRIDAY = "Fri, 5 Jan 2018 10:00:00 +0000"


def commit(author, date, node):
    return {
        "@node": node,
        "date": date,
        "msg": "message-of-" + node,
        "author": {"#text": author, "@email": author.lower() + "@example.org"},
    }


def analyse(files):
    """Analyse files whose commits are listed newest first, like git log."""
    return git_repo_analysis(files, nx.MultiDiGraph())


def links(graph):
    return sorted((u, v) for u, v in graph.edges())


def test_figure_1():
    alice = commit("Alice", MONDAY, "c1")
    bob = commit("Bob", TUESDAY, "c2")
    carol = commit("Carol", WEDNESDAY, "c3")
    graph = analyse({"A": [carol, alice], "B": [bob, alice], "C": [carol, bob]})
    assert links(graph) == [
        ("Bob", "Alice"), ("Carol", "Alice"), ("Carol", "Bob")]


def test_everyone_who_changed_the_file_before_is_linked():
    graph = analyse({"A": [
        commit("Carol", WEDNESDAY, "c3"),
        commit("Bob", TUESDAY, "c2"),
        commit("Alice", MONDAY, "c1")]})
    assert links(graph) == [
        ("Bob", "Alice"), ("Carol", "Alice"), ("Carol", "Bob")]


def test_order_follows_the_date_and_not_the_weekday_name():
    # As text, "Fri..." sorts before "Mon...", but Friday is the later commit
    graph = analyse({"A": [
        commit("Bob", FRIDAY, "c2"), commit("Alice", MONDAY, "c1")]})
    assert links(graph) == [("Bob", "Alice")]


def test_order_takes_time_zones_into_account():
    # 23:00 +0900 is 14:00 UTC, which is before 15:00 UTC
    graph = analyse({"A": [
        commit("Bob", "Mon, 1 Jan 2018 15:00:00 +0000", "c2"),
        commit("Alice", "Mon, 1 Jan 2018 23:00:00 +0900", "c1")]})
    assert links(graph) == [("Bob", "Alice")]


def test_same_date_keeps_the_order_of_git_log():
    graph = analyse({"A": [
        commit("Bob", MONDAY, "c2"), commit("Alice", MONDAY, "c1")]})
    assert links(graph) == [("Bob", "Alice")]


def test_date_message_and_id_come_from_the_later_commit():
    graph = analyse({"A": [
        commit("Carol", WEDNESDAY, "c3"),
        commit("Bob", TUESDAY, "c2"),
        commit("Alice", MONDAY, "c1")]})
    found = sorted(
        (u, v, d["node"], d["msg"], d["start"])
        for u, v, d in graph.edges(data=True))
    assert found == [
        ("Bob", "Alice", "c2", "message of c2", parse(TUESDAY)),
        ("Carol", "Alice", "c3", "message of c3", parse(WEDNESDAY)),
        ("Carol", "Bob", "c3", "message of c3", parse(WEDNESDAY))]


def test_each_person_is_labelled_with_their_own_name():
    graph = analyse({"A": [
        commit("Carol", WEDNESDAY, "c3"),
        commit("Bob", TUESDAY, "c2"),
        commit("Alice", MONDAY, "c1")]})
    labels = {n: d["Label"] for n, d in graph.nodes(data=True) if "Label" in d}
    assert labels == {"Alice": "Alice", "Bob": "Bob", "Carol": "Carol"}


def test_repeat_edits_give_one_link_per_earlier_commit():
    graph = analyse({"A": [
        commit("Bob", FRIDAY, "c4"),
        commit("Alice", WEDNESDAY, "c3"),
        commit("Bob", TUESDAY, "c2"),
        commit("Alice", MONDAY, "c1")]})
    assert links(graph) == [
        ("Alice", "Alice"), ("Alice", "Bob"),
        ("Bob", "Alice"), ("Bob", "Alice"), ("Bob", "Alice"),
        ("Bob", "Bob")]
