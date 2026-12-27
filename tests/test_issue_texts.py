"""Mentions are read from the text that each person wrote in an issue."""

import datetime
from types import SimpleNamespace

import networkx as nx

from platform_analysis.github_analysis import issue_analysis


def text(author, body, number, **more):
    return SimpleNamespace(
        id=number, body=body, created_at=datetime.datetime(2018, 1, number),
        user=SimpleNamespace(
            login=author, email="None", avatar_url="None"), **more)


def analyse(title, body, comments=()):
    issue = text(
        "Alice", body, 1, title=title, assignee=None, assignees=[],
        get_comments=lambda: [
            text(author, words, n)
            for n, (author, words) in enumerate(comments, start=2)])
    graph = nx.MultiDiGraph()
    issue_analysis(issue, graph)
    return graph


def mentions(graph):
    return sorted((u, v) for u, v, d in graph.edges(data=True)
                  if d["type"] == "comment mention")


def test_mention_in_the_body_of_a_comment():
    graph = analyse("Title", "Text", [("Bob", "What does @Carol think?")])
    assert mentions(graph) == [("Bob", "Carol")]


def test_mention_in_the_body_of_the_issue():
    assert mentions(analyse("Title", "Please check @Bob")) == [
        ("Alice", "Bob")]


def test_mention_in_the_title_counts_once_for_who_opened_the_issue():
    graph = analyse("Ask @Dave", "Text", [("Bob", "Yes"), ("Carol", "No")])
    assert mentions(graph) == [("Alice", "Dave")]


def test_issue_and_comment_without_text():
    graph = analyse("Title", None, [("Bob", None)])
    assert mentions(graph) == []
    assert list(graph.edges()) == [("Bob", "Alice")]


def test_links_carry_the_text_of_the_comment():
    graph = analyse("Title", "Text", [("Bob", "My answer")])
    assert [d["msg"] for u, v, d in graph.edges(data=True)] == ["My answer"]
