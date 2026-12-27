"""Which names are taken from a text, and which person they belong to."""

import datetime
import time

import networkx as nx
import pytest

from platform_analysis.github_analysis import clean_graph, comments_analysis


def message(author, text):
    return {
        "@node": 1, "date": datetime.datetime(2018, 1, 1), "msg": text,
        "author": {"#text": author, "@email": "None", "avatar_url": "None"}}


def mentions(graph):
    return [(u, v) for u, v, d in graph.edges(data=True)
            if d["type"] == "comment mention"]


def names(text):
    graph = nx.MultiDiGraph()
    comments_analysis([message("Zoe", text)], graph, "issue comment")
    return [v for u, v in mentions(graph)]


@pytest.mark.parametrize("text, expected", [
    ("(@Dave)", ["Dave"]),
    ("@Alice's idea", ["Alice"]),
    ("**@bob**", ["bob"]),
    ("_@bob_ and __@carol__", ["bob", "carol"]),
    ("@bob/@carol", ["bob", "carol"]),
    ("@bob,@carol", ["bob", "carol"]),
    ("Thanks @bob... and [@carol](https://github.com/carol)!",
     ["bob", "carol"]),
    ("cc @mary-jane-2", ["mary-jane-2"]),
    ("@bob- yes", ["bob"]),
    ("@" + "a" * 39, ["a" * 39]),
])
def test_usernames(text, expected):
    assert names(text) == expected


@pytest.mark.parametrize("text", [
    "@" + "a" * 40,
    "@two--hyphens",
    "@-bob",
    "@some_name",
    "@josé",
    "@", "@.", "@@",
])
def test_not_valid_usernames(text):
    assert names(text) == []


@pytest.mark.parametrize("text", [
    "alice@example.org",
    "(first.last+tag@mail.example.org)",
    "alice@localhost",
    "git@github.com:alice/repo.git",
    "@alice@mastodon.example",
    "https://medium.com/@alice",
    "[post](https://medium.com/@alice/title)",
    "www.example.org/@alice",
    "medium.com/@alice",
    "https://example.org/a_(b)/@alice",
    "@org/team",
    "@types/node",
    "npm install @types/node@1.2",
])
def test_not_people(text):
    assert names(text) == []


@pytest.mark.parametrize("text", [
    "`@decorator`",
    "``a ` @decorator``",
    "```\n@decorator\n```",
    "```python\r\n@decorator\r\n\r\n@other\r\n```",
    "~~~\n@decorator\n~~~",
    "````\n```\n@decorator\n```\n````",
    "- a list\n\n  ```\n  @decorator\n  ```",
    "```\n@decorator never closed",
    "Example:\n\n    @decorator\n    def f():",
    "> @quoted said this",
    "  >@quoted",
    "> > @quoted",
])
def test_code_and_quotes_are_not_read(text):
    assert names(text) == []


@pytest.mark.parametrize("text, expected", [
    ("```\n@decorator\n```\n@bob", ["bob"]),
    ("`x` @bob `@decorator`", ["bob"]),
    ("a ` alone, @bob", ["bob"]),
    ("> @quoted said\r\n\r\n@bob agrees", ["bob"]),
    ("5 > 3, @bob", ["bob"]),
    ("alice@example.org and @bob", ["bob"]),
    ("https://medium.com/@alice @bob", ["bob"]),
    ("@org/team and @bob", ["bob"]),
    ("- one\n\n    @bob, still in the list", ["bob"]),
])
def test_the_rest_of_the_text_is_read(text, expected):
    assert names(text) == expected


def test_same_person_twice_in_one_message_counts_once():
    assert names("@bob, are you there? @Bob! @BOB") == ["bob"]


def test_same_person_in_two_messages_counts_twice():
    graph = nx.MultiDiGraph()
    comments_analysis(
        [message("Zoe", "@bob"), message("Zoe", "@Bob")], graph, "comment")
    assert mentions(graph) == [("Zoe", "bob"), ("Zoe", "bob")]


def test_the_name_already_in_the_graph_is_used():
    graph = nx.MultiDiGraph()
    graph.add_node("Bob")
    local_graph = comments_analysis(
        [message("Zoe", "@bob")], graph, "comment")
    assert mentions(graph) == mentions(local_graph) == [("Zoe", "Bob")]


def test_the_name_of_who_writes_later_in_the_discussion_is_used():
    graph = nx.MultiDiGraph()
    comments_analysis(
        [message("Zoe", "@bob"), message("Bob", "Yes")], graph, "comment")
    assert mentions(graph) == [("Zoe", "Bob")]
    assert set(graph) == {"Zoe", "Bob"}


def test_clean_graph_joins_a_mention_with_a_person_found_later():
    graph = nx.MultiDiGraph()
    comments_analysis([message("Zoe", "@bob")], graph, "comment")
    graph.add_node("Bob", committer="Yes")
    clean_graph(graph)
    assert set(graph) == {"Zoe", "Bob"}
    assert mentions(graph) == [("Zoe", "Bob")]
    assert graph.nodes["Bob"]["committer"] == "Yes"
    assert graph.nodes["Bob"]["Label"] == "Bob"


@pytest.mark.parametrize("text", [
    "<!-- @hidden -->",
    "<!-- Please ping\r\n\r\n@hidden\r\n-->",
    "Text <!-- @hidden\n@other --> more text",
    "<!-- `@hidden -->",
    "<!-- never closed\n@hidden",
])
def test_hidden_html_comments_are_not_read(text):
    assert names(text) == []


@pytest.mark.parametrize("text", [
    "<!-- @hidden --> @bob <!-- @other -->",
    "<!--> @bob",
    "The code `<!--` opens a comment, @bob, and `-->` closes it",
    "```\n<!--\n```\n@bob",
    "An arrow --> @bob",
    "Not at the start of a line, <!-- is normal text @bob",
])
def test_text_outside_html_comments_is_read(text):
    assert names(text) == ["bob"]


@pytest.mark.parametrize("text", [
    "a." * 32000, "@" + "a-" * 32000, "<!--" * 16000, "--> <!--" * 8000])
def test_long_texts_are_read_quickly(text):
    # GitHub allows 65536 characters; these took about 10 seconds
    start = time.perf_counter()
    assert names(text) == []
    assert time.perf_counter() - start < 3
