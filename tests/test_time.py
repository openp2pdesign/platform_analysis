"""Dates in UTC, and how time_analysis counts."""

import datetime

import networkx as nx
import pandas as pd
import pytest
from dateutil.parser import parse

from platform_analysis import sna
from platform_analysis.git import git_repo_analysis

# Deprecated parts of pandas are errors here
pytestmark = pytest.mark.filterwarnings("error::DeprecationWarning")


def commit(author, date, node):
    return {"@node": node, "date": date, "msg": node,
            "author": {"#text": author, "@email": "None"}}


@pytest.fixture
def graph():
    """Git links in +0100 and +0200, a GitHub link with and without a zone."""
    graph = nx.MultiDiGraph()
    git_repo_analysis({"A": [
        commit("Carol", "Tue, 3 Jul 2018 10:00:00 +0200", "c3"),
        commit("Bob", "Wed, 3 Jan 2018 00:30:00 +0100", "c2"),
        commit("Alice", "Mon, 1 Jan 2018 10:00:00 +0100", "c1")]}, graph)
    # PyGithub 2 gives dates in UTC; PyGithub 1 gives them without a zone
    graph.add_edge("Dave", "Alice", key="new", type="fork", endopen=2018,
                   start=parse("2018-08-01T12:00:00+00:00"))
    graph.add_edge("Erin", "Alice", key="old", type="fork", endopen=2018,
                   start=datetime.datetime(2018, 8, 2, 12))
    return graph


# 00:30 +0100 is still the day before in UTC
IN_UTC = {
    "Bob": "2018-01-02 23:30", "Carol": "2018-07-03 08:00",
    "Dave": "2018-08-01 12:00", "Erin": "2018-08-02 12:00"}


def check(series):
    assert str(series["start"].dt.tz) == "UTC"
    assert {u: t.strftime("%Y-%m-%d %H:%M")
            for u, t in zip(series["0"], series["start"])} == IN_UTC


def test_time_series_is_in_utc(graph):
    check(sna.graph_to_pandas_time_series(graph))


def test_saved_graphml_is_in_utc(graph, tmp_path):
    filename = str(tmp_path / "graph.graphml")
    sna.save_graph(graph, filename, self_loops=True)
    saved = nx.read_graphml(filename, force_multigraph=True)
    assert {u: d["start"] for u, v, d in saved.edges(data=True)} == {
        "Bob": "2018/01/02-23:30:00", "Carol": "2018/07/03-08:00:00",
        "Dave": "2018/08/01-12:00:00", "Erin": "2018/08/02-12:00:00"}
    # The saved file gives the same time series as the original graph
    check(sna.graph_to_pandas_time_series(saved))


def test_time_analysis_accepts_different_time_zones(graph):
    series = sna.graph_to_pandas_time_series(graph)
    result = sna.time_analysis(series, "global", 0, "separated")
    assert result.sum().to_dict() == {"commit": 2, "fork": 2}


def test_time_analysis_counts_moments_of_activity():
    """One per person, moment and type: not one per link (2017 charts)."""
    first = datetime.datetime(2018, 1, 1)
    second = datetime.datetime(2018, 1, 2)
    graph = nx.MultiDiGraph()
    for person, other, kind, start in [
            # Three links of one type at one moment: one
            ("Alice", "Bob", "commit", first),
            ("Alice", "Bob", "commit", first),
            ("Alice", "Carol", "commit", first),
            # Another type, another moment, another person: one each
            ("Alice", "Bob", "fork", first),
            ("Alice", "Bob", "commit", second),
            ("Bob", "Carol", "commit", first)]:
        graph.add_edge(person, other, type=kind, start=start, endopen=2018)
    series = sna.graph_to_pandas_time_series(graph)
    assert len(series) == 6

    total = sna.time_analysis(series.copy(), "global", 0, "separated")
    assert total.sum().to_dict() == {"commit": 3, "fork": 1}
    users = sna.time_analysis(series.copy(), "user", 0, "separated")
    assert users.loc["Alice"].sum().to_dict() == {"commit": 2, "fork": 1}
    assert users.loc["Bob"].sum().to_dict() == {"commit": 1, "fork": 0}
    combined = sna.time_analysis(series.copy(), "global", 0, "combined")
    assert isinstance(combined, pd.Series)
    assert combined.sum() == 4


def test_endopen_is_a_year(graph, tmp_path):
    filename = str(tmp_path / "graph.graphml")
    for u, v, d in graph.edges(data=True):
        d["endopen"] = 2018
    series = sna.graph_to_pandas_time_series(graph)
    sna.save_graph(graph, filename, self_loops=True)
    saved = sna.graph_to_pandas_time_series(
        nx.read_graphml(filename, force_multigraph=True))
    for each in (series, saved):
        assert pd.api.types.is_integer_dtype(each["endopen"])
        assert set(each["endopen"]) == {2018}


# Networks without links

def one_commit():
    """A git repository with one commit: a person, and no links."""
    graph = nx.MultiDiGraph()
    git_repo_analysis({"A": [
        commit("Alice", "Mon, 1 Jan 2018 10:00:00 +0100", "c1")]}, graph)
    assert list(graph) == ["Alice"]
    return graph


def read_again(graph, tmp_path):
    filename = str(tmp_path / "empty.graphml")
    sna.save_graph(graph, filename, self_loops=True)
    return nx.read_graphml(filename, force_multigraph=True)


@pytest.mark.parametrize("empty", ["nothing", "git", "saved"])
def test_no_links_give_an_empty_time_series(graph, empty, tmp_path):
    network = {"nothing": nx.MultiDiGraph(), "git": one_commit(),
               "saved": read_again(one_commit(), tmp_path)}[empty]
    series = sna.graph_to_pandas_time_series(network)
    assert len(series) == 0
    # The same columns, with the same kind of content
    usual = sna.graph_to_pandas_time_series(graph)
    assert list(series.columns) == list(usual.columns)
    assert series.dtypes.to_dict() == usual.dtypes.to_dict()
    # It can be joined to another time series
    assert pd.concat([series, usual]).dtypes.to_dict() == \
        usual.dtypes.to_dict()


@pytest.mark.parametrize("interaction", [0, 1])
@pytest.mark.parametrize("structure", ["separated", "combined"])
@pytest.mark.parametrize("focus", ["global", "user"])
def test_no_links_give_an_empty_analysis(graph, focus, structure, interaction):
    empty = sna.time_analysis(
        sna.graph_to_pandas_time_series(one_commit()), focus, interaction,
        structure)
    usual = sna.time_analysis(
        sna.graph_to_pandas_time_series(graph), focus, 0, structure)
    assert len(empty) == 0
    assert type(empty) is type(usual)
    assert empty.index.names == usual.index.names
    assert type(empty.index) is type(usual.index)
    if focus == "global":
        assert empty.index.dtype == usual.index.dtype
    if isinstance(empty, pd.Series):
        assert empty.dtype == usual.dtype
        assert sna.type_stats(empty, "global") == 0
    else:
        # The columns are the types of the links: here there are none
        assert list(empty.columns) == []
        assert len(sna.type_stats(empty, "global")) == 0


# Results for each user

def test_combined_for_each_user(graph):
    series = sna.graph_to_pandas_time_series(graph)
    separated = sna.time_analysis(series.copy(), "user", 0, "separated")
    combined = sna.time_analysis(series.copy(), "user", 0, "combined")
    assert isinstance(combined, pd.Series)
    assert combined.index.names == ["users", "time"]
    assert combined.to_dict() == separated.sum(axis=1).to_dict()
    # Bob has a commit, and Dave a fork: one moment each
    assert combined["Bob"].sum() == combined["Dave"].sum() == 1


def test_type_stats_for_each_user():
    graph = nx.MultiDiGraph()
    for day, person, kind in [
            (1, "Alice", "commit"), (2, "Alice", "commit"),
            (2, "Alice", "fork"), (1, "Bob", "commit")]:
        graph.add_edge(person, "Carol", type=kind, endopen=2018,
                       start=datetime.datetime(2018, 1, day))
    series = sna.graph_to_pandas_time_series(graph)
    users = sna.time_analysis(series.copy(), "user", 0, "separated")
    stats = sna.type_stats(users, "user")
    assert {user: each.to_dict() for user, each in stats.items()} == {
        "Alice": {"commit": 2, "fork": 1}, "Bob": {"commit": 1, "fork": 0}}
    combined = sna.time_analysis(series.copy(), "user", 0, "combined")
    assert sna.type_stats(combined, "user") == {"Alice": 3, "Bob": 1}


@pytest.mark.parametrize("structure", ["separated", "combined"])
def test_type_stats_for_each_user_without_links(structure):
    empty = sna.time_analysis(
        sna.graph_to_pandas_time_series(one_commit()), "user", 0, structure)
    assert sna.type_stats(empty, "user") == {}


# Who receives

def small_network(kind):
    """Alice acts twice at one moment and never receives; Carol only receives."""
    graph = kind()
    for number, (person, other, type, day) in enumerate([
            ("Alice", "Bob", "commit", 1), ("Alice", "Carol", "commit", 1),
            ("Bob", "Carol", "commit", 1), ("Bob", "Carol", "fork", 2),
            ("Bob", "Bob", "commit", 3)]):
        graph.add_edge(person, other, key=number, type=type, endopen=2018,
                       actor_id=person, start=datetime.datetime(2018, 1, day))
    return graph


def stats(series, focus, interaction, structure="separated"):
    found = sna.type_stats(sna.time_analysis(
        series.copy(), focus, interaction, structure), focus)
    if focus == "user" and structure == "separated":
        return {user: each.to_dict() for user, each in found.items()}
    return found if structure == "combined" else found.to_dict()


@pytest.mark.parametrize("receives", [1, "1"])
def test_who_receives(receives):
    series = sna.graph_to_pandas_time_series(small_network(nx.MultiDiGraph))
    # Two links reach Carol at the same moment: one moment
    assert stats(series, "user", receives) == {
        "Bob": {"commit": 2, "fork": 0}, "Carol": {"commit": 1, "fork": 1}}
    assert stats(series, "user", receives, "combined") == {
        "Bob": 2, "Carol": 2}
    assert stats(series, "global", receives) == {"commit": 3, "fork": 1}
    assert stats(series, "global", receives, "combined") == 4


def test_in_an_undirected_network_both_receive(tmp_path):
    graph = small_network(nx.MultiGraph)
    series = sna.graph_to_pandas_time_series(graph)
    expected = {"Alice": {"commit": 1, "fork": 0},
                "Bob": {"commit": 2, "fork": 1},
                "Carol": {"commit": 1, "fork": 1}}
    assert stats(series, "user", 1) == expected
    # Only one of the two acts
    assert stats(series, "user", 0) == {
        "Alice": {"commit": 1, "fork": 0}, "Bob": {"commit": 2, "fork": 1}}
    # Also from a saved network, and for a part of the time series
    path = str(tmp_path / "graph.graphml")
    sna.save_graph(graph, path, self_loops=True)
    saved = sna.graph_to_pandas_time_series(
        nx.read_graphml(path, force_multigraph=True))
    assert stats(saved, "user", 1) == expected
    assert stats(series[series["type"] == "fork"], "user", 1) == {
        "Bob": {"fork": 1}, "Carol": {"fork": 1}}
    # Nothing is added to the time series itself
    sna.time_analysis(series, "user", 1, "separated")
    assert len(series) == 5


def test_who_receives_in_joined_time_series():
    joined = pd.concat([
        sna.graph_to_pandas_time_series(small_network(kind))
        for kind in (nx.MultiGraph, nx.MultiDiGraph)])
    # Alice receives only in the undirected one
    assert stats(joined, "user", 1, "combined") == {
        "Alice": 1, "Bob": 3, "Carol": 2}
