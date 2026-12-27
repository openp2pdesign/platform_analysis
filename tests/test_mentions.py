"""
Links between people who take part in the same discussion.

Specification: Figure 2 of Menichinelli (2017),
https://doi.org/10.1080/14606925.2017.1352869
(a) each participant is linked to all the previous ones;
(b) each @mention is one direct link.
"""

import datetime

import networkx as nx

from platform_analysis.github_analysis import comments_analysis

JOINED = "issue comment"
MENTION = "comment mention"


def message(author, text, day):
    return {
        "@node": day,
        "date": datetime.datetime(2018, 1, day),
        "msg": text,
        "author": {"#text": author, "@email": "None", "avatar_url": "None"},
    }


def analyse(discussion):
    """Return the links of the main graph, after checking the local one."""
    graph = nx.MultiDiGraph()
    local_graph = comments_analysis(discussion, graph, comment_type=JOINED)
    assert links(local_graph, JOINED) == links(graph, JOINED)
    assert links(local_graph, MENTION) == links(graph, MENTION)
    return graph


def links(graph, link_type):
    return sorted(
        (u, v) for u, v, d in graph.edges(data=True) if d["type"] == link_type)


def test_figure_2():
    graph = analyse([
        message("Alice", "Proin erat @Bob.", 1),
        message("Bob", "adipiscing elit @Carol. Proin erat.", 2),
        message("Carol", "sit amet, @Alice consectetur", 3)])
    assert links(graph, MENTION) == [
        ("Alice", "Bob"), ("Bob", "Carol"), ("Carol", "Alice")]
    assert links(graph, JOINED) == [
        ("Bob", "Alice"), ("Carol", "Alice"), ("Carol", "Bob")]


def test_mention_in_the_first_message_counts():
    graph = analyse([message("Alice", "Hello @Bob.", 1)])
    assert links(graph, MENTION) == [("Alice", "Bob")]


def test_mention_without_punctuation_counts():
    graph = analyse([
        message("Alice", "Hello", 1), message("Bob", "Thanks @Alice", 2)])
    assert links(graph, MENTION) == [("Bob", "Alice")]


def test_mention_after_three_comments_counts_once():
    graph = analyse([
        message("Alice", "One", 1),
        message("Bob", "Two", 2),
        message("Carol", "Three", 3),
        message("Dave", "Thanks @Alice.", 4)])
    assert links(graph, MENTION) == [("Dave", "Alice")]


def test_email_address_is_not_a_mention():
    graph = analyse([
        message("Alice", "Hello", 1),
        message("Bob", "Write to alice@example.org.", 2)])
    assert links(graph, MENTION) == []


def test_at_sign_without_a_name_is_not_a_mention():
    graph = analyse([message("Alice", "Meet @ noon, or @. or @@", 1)])
    assert links(graph, MENTION) == []
