"""The measures of each person, the communities and the similarity."""

import copy
import json
import os
import random
import subprocess
import sys
from collections import Counter
from itertools import combinations

import networkx as nx
import pytest

from platform_analysis import actions, measures

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "tests", "data")
FULL = os.path.join(DATA, "actions-example.json")
CODES = os.path.join(DATA, "actions-example-codes.json")
CENTRALITIES = ["betweenness", "pagerank", "closeness", "eigenvector"]


@pytest.fixture
def example():
    return actions.read_openmeta_actions(FULL)


def make(*made):
    """Actions as (actor, verb, thing, more), one each minute."""
    def split(text):
        kind, name = text.split(":")
        return {"kind": kind, "id": name or None}
    return {"source": "OpenMetaPlatform", "actions": [{
        "id": "x%d" % n, "actor": split(actor), "verb": verb,
        "date": actions.read_moment(
            "2026-04-%02dT10:%02d:00" % (1 + n // 60, n % 60), None),
        "object": split(thing), "about": None, "replyTo": None,
        "mentions": [], "causedBy": None, **(more[0] if more else {})}
        for n, (actor, verb, thing, *more) in enumerate(made, start=1)]}


def answers(*pairs):
    """A message by each first person that mentions the second one."""
    return make(*[("person:" + a, "commented", "discussion:d",
                   {"mentions": [b]}) for a, b in pairs])


def by_id(result):
    return {each["id"]: each for each in result["people"]}


def invented(people, number, seed=1):
    """A bigger project, with changes, messages, answers and mentions."""
    chance = random.Random(seed)
    made = []
    for n in range(1, number + 1):
        who = "person:p%d" % chance.randrange(people)
        if chance.random() < 0.4:
            made.append((who, "edited", "flow:%d" % chance.randrange(people)))
            continue
        more = {"mentions": ["p%d" % chance.randrange(people)]
                if chance.random() < 0.3 else []}
        if n > 1 and chance.random() < 0.4:
            more["replyTo"] = "x%d" % chance.randrange(1, n)
        made.append((who, "commented",
                     "discussion:%d" % chance.randrange(people), more))
    return make(*made)


# Expected values

def test_answered(example):
    people = by_id(measures.network_results(example))
    expected = {
        "anna": [2, 0.5, 0.707, 0.486, 1],
        "ben": [1, 0, 0.5, 0.464, 0.667],
        "carla": [1, 0, 0.5, 0.050, 0]}
    assert {name: [round(each[key], 3) for key in (
        "degree", "betweenness", "eigenvector", "pagerank", "closeness")]
        for name, each in people.items()} == expected
    assert {name: (each["given"], each["received"], each["interactions"])
            for name, each in people.items()} == {
        "anna": (1, 2, 3), "ben": (1, 1, 2), "carla": (1, 0, 1)}


def test_took_part(example):
    result = measures.network_results(example, network="took_part")
    for each in result["people"]:
        assert [round(each[key], 3) for key in (
            "degree", "betweenness", "eigenvector", "pagerank",
            "closeness")] == [2, 0, 0.577, 0.333, 1]
        assert each["given"] is None and each["received"] is None
    assert [each["interactions"] for each in result["people"]] == [3, 2, 3]
    assert [(each["people"], round(each["value"], 3))
            for each in result["similarity"]] == [
        (["person:anna", "person:ben"], 0.333),
        (["person:anna", "person:carla"], 0.333),
        (["person:ben", "person:carla"], 0.333)]


def test_similarity_in_answered(example):
    assert measures.network_results(example)["similarity"] == [
        {"people": ["person:ben", "person:carla"], "value": 1}]


@pytest.mark.parametrize("options", [
    {}, {"network": "took_part"}, {"non_humans": True},
    {"network": "took_part", "non_humans": True,
     "periods": [("2026-03-04", None)], "details_in_periods": True}])
def test_the_file_with_codes_gives_the_same_values(example, options):
    names = json.dumps(measures.network_results(example, **options))
    codes = json.dumps(measures.network_results(
        actions.read_openmeta_actions(CODES), **options))
    for name, code in (("anna", "P1"), ("ben", "P2"), ("carla", "P3")):
        names = names.replace('"%s"' % name, '"%s"' % code).replace(
            '"person:%s"' % name, '"person:%s"' % code)
    assert names == codes


def test_never_usernames(example):
    for person in example["people"]:
        person["username"] = "secret-" + person["id"]
    assert "secret" not in json.dumps(
        measures.network_results(example, non_humans=True))


# People

def lists(data, **options):
    result = measures.network_results(data, **options)
    return ([each["id"] for each in result["people"]],
            [each["id"] for each in result["withoutLinks"]])


def test_people_without_links():
    data = make(
        ("person:anna", "invited", "person:only-invited"),
        ("person:anna", "invited", "person:gone"),
        ("person:anna", "removed", "person:gone"),
        ("person:anna", "invited", "person:back"),
        ("person:anna", "removed", "person:back"),
        ("person:anna", "invited", "person:back"),
        ("person:active", "created", "flow:f"),
        ("person:anna", "removed", "person:active"),
        ("person:ben", "commented", "discussion:d",
         {"mentions": ["mentioned", None]}),
        ("person:", "commented", "discussion:d"),
        ("person:anna", "invited", "bot:helper"),
        ("system:platform", "edited", "flow:g", {"causedBy": "x1"}))
    assert lists(data) == (
        ["ben", "mentioned"], ["anna", "only-invited", "back", "active"])
    # A mention is not a link here, but the person is still in the list
    assert lists(data, network="took_part") == (
        [], ["anna", "only-invited", "back", "active", "ben", "mentioned"])
    linked, alone = lists(data, non_humans=True)
    assert linked == ["anna", "ben", "mentioned", "platform"]
    assert "helper" in alone
    result = measures.network_results(data, network="took_part")
    assert result["withoutLinks"][0] == {
        "node": "person:anna", "id": "anna", "kind": "person", "degree": 0,
        "given": None, "received": None, "interactions": 0,
        "betweenness": None, "pagerank": None, "closeness": None,
        "eigenvector": None, "community": None}


def test_a_removed_person_with_a_link_stays():
    data = make(
        ("person:anna", "commented", "discussion:d", {"mentions": ["gone"]}),
        ("person:anna", "removed", "person:gone"))
    # Without this person, a link would lead to nobody
    assert lists(data) == (["anna", "gone"], [])
    assert lists(data, network="took_part") == ([], ["anna"])


def test_links_to_oneself_do_not_count():
    data = make(("person:anna", "created", "flow:f"),
                ("person:anna", "edited", "flow:f"),
                ("person:ben", "created", "flow:g"),
                ("person:ben", "edited", "flow:g"),
                ("person:carla", "edited", "flow:g"))
    result = measures.network_results(data)
    assert lists(data) == (["ben", "carla"], ["anna"])
    assert [each["interactions"] for each in result["people"]] == [1, 1]
    assert len(result["links"]) == 1


# The same values as networkx

def simple_network(data, network="answered"):
    """The network, without links to oneself and without weights."""
    graph = actions.people_network(data, network=network)
    simple = nx.DiGraph() if graph.is_directed() else nx.Graph()
    simple.add_edges_from((u, v) for u, v in graph.edges() if u != v)
    return simple


@pytest.mark.parametrize("network", ["answered", "took_part"])
@pytest.mark.parametrize("people, number", [(40, 60), (40, 300)])
def test_the_same_as_networkx(network, people, number):
    data = invented(people, number)
    graph = simple_network(data, network)
    result = measures.network_results(data, network=network)
    found = {each["node"]: each for each in result["people"]}
    assert set(found) == set(graph)
    both = graph.to_undirected()
    for name, expected in {
            "degree": dict(both.degree()),
            "betweenness": nx.betweenness_centrality(graph),
            "closeness": nx.closeness_centrality(graph),
            "pagerank": nx.pagerank(graph, tol=1e-12, max_iter=1000)}.items():
        assert {n: each[name] for n, each in found.items()} == pytest.approx(
            expected, rel=1e-5), name
    pairs = {frozenset((u, v)): value for u, v, value in
             nx.jaccard_coefficient(both, list(combinations(both, 2)))
             if value > 0}
    assert {frozenset(each["people"]): each["value"]
            for each in result["similarity"]} == pytest.approx(pairs, rel=1e-5)
    assert len(result["similarity"]) == len(pairs) > 30
    if nx.is_connected(both):
        assert {n: each["eigenvector"] for n, each in found.items()} == \
            pytest.approx(nx.eigenvector_centrality(
                both, max_iter=10000, tol=1e-9), rel=1e-4, abs=1e-6)
    else:
        # There is one test with and one without separate parts
        assert number == 60


# Tiny networks and separate parts

@pytest.mark.parametrize("network", ["answered", "took_part"])
@pytest.mark.parametrize("data", [
    make(), make(("person:", "created", "flow:f")),
    make(("person:anna", "created", "flow:f")),
    make(("person:anna", "invited", "person:ben"))])
def test_nobody_has_links(network, data):
    result = measures.network_results(
        data, network=network, periods=[("2026-04-01", "2026-04-02")],
        details_in_periods=True)
    assert result["people"] == result["links"] == result["similarity"] == []
    assert result["periods"][0]["people"] == []


def test_two_people():
    people = by_id(measures.network_results(answers(("anna", "ben"))))
    assert people["ben"] == {
        "node": "person:ben", "id": "ben", "kind": "person", "degree": 1,
        "given": 0, "received": 1, "interactions": 1, "betweenness": 0,
        "pagerank": pytest.approx(0.649123, abs=1e-6), "closeness": 1,
        "eigenvector": pytest.approx(0.707107, abs=1e-6), "community": 1}


def test_separate_parts():
    # Two equal pairs, and a bigger part: a star
    pairs = [("a", "b"), ("c", "d")]
    people = by_id(measures.network_results(answers(*pairs)))
    assert [round(each["eigenvector"], 3) for each in people.values()] == [
        0.5] * 4
    people = by_id(measures.network_results(answers(
        *pairs, ("e", "f"), ("g", "f"), ("h", "f"))))
    # As in networkx and Gephi, only the strongest part has a value
    assert people["a"]["eigenvector"] == people["d"]["eigenvector"] == 0
    assert round(people["f"]["eigenvector"], 3) == 0.707
    assert len({people[name]["community"] for name in "aceg"}) == 3


def test_a_long_chain():
    # The power method of networkx does not converge here
    chain = [("p%d" % n, "p%d" % (n + 1)) for n in range(400)]
    values = [each["eigenvector"] for each in measures.network_results(
        answers(*chain))["people"]]
    assert max(values) == values[200] > values[100] > values[0] > 0


# Communities

def two_groups():
    """Two groups of four and six people, with one link between them."""
    return answers(*combinations("abcd", 2), *combinations("efghij", 2),
                   ("a", "e"))


def communities(result):
    return {each["id"]: each["community"] for each in result["people"]}


def test_communities_from_the_largest():
    assert communities(measures.network_results(two_groups())) == {
        **dict.fromkeys("efghij", 1), **dict.fromkeys("abcd", 2)}


def test_the_resolution_is_the_one_of_gephi():
    data = invented(60, 300)
    graph = nx.Graph()
    result = measures.network_results(data, network="took_part")
    for link in result["links"]:
        first, second = link["people"]
        old = graph.get_edge_data(first, second, {"weight": 0})["weight"]
        graph.add_edge(first, second, weight=old + sum(link["numbers"]))

    def number(resolution):
        found = communities(measures.network_results(
            data, network="took_part", resolution=resolution))
        groups = {}
        for name, group in found.items():
            groups.setdefault(group, set()).add("person:" + name)
        sizes = [len(groups[n]) for n in sorted(groups)]
        assert sizes == sorted(sizes, reverse=True)
        assert sorted(groups) == list(range(1, len(groups) + 1))
        # As good as the ones of networkx, which start from another order
        best = nx.community.modularity(
            graph, groups.values(), resolution=1 / resolution)
        other = nx.community.louvain_communities(
            graph, resolution=1 / resolution, seed=1)
        assert best > 0.9 * nx.community.modularity(
            graph, other, resolution=1 / resolution)
        return len(groups)
    # In Gephi, a lower number gives more and smaller groups
    assert number(0.25) > number(1) > number(10) == 1


def test_communities_count_the_interactions():
    # A ring of four: only the numbers of links say who is closer
    ring = [("a", "b")] * 5 + [("b", "c")] + [("c", "d")] * 5 + [("d", "a")]
    found = communities(measures.network_results(answers(*ring)))
    assert found["a"] == found["b"] != found["c"] == found["d"]


@pytest.mark.parametrize("resolution", [0, -1, float("nan"), float("inf"),
                                        "high", None, True])
def test_a_wrong_resolution_is_refused(example, resolution):
    with pytest.raises(ValueError, match="resolution"):
        measures.network_results(example, resolution=resolution)


# Choices

def test_kinds_of_links(example):
    def found(**options):
        return [(link["people"][0][7:], link["people"][1][7:], link["kind"],
                 link["numbers"]) for link in measures.network_results(
                     example, **options)["links"]]
    discussions = [("anna", "ben", "discussions", [1, 1])]
    changes = [("anna", "carla", "changes", [0, 1])]
    assert found() == discussions + changes
    assert found(kinds="discussions") == discussions
    assert found(kinds="changes") == changes
    result = measures.network_results(example, kinds="changes")
    assert result["kinds"] == "changes"
    assert [each["id"] for each in result["withoutLinks"]] == ["ben"]
    for wrong in ("messages", None, []):
        with pytest.raises(ValueError, match="kinds"):
            measures.network_results(example, kinds=wrong)
    with pytest.raises(ValueError, match="network"):
        measures.network_results(example, network="joined")


def test_non_humans(example):
    result = measures.network_results(example, non_humans=True)
    assert result["nonHumans"] is True
    platform = result["people"][-1]
    assert (platform["node"], platform["id"], platform["kind"]) == (
        "system:platform", "platform", "system")
    assert [(link["people"], link["kind"], link["numbers"])
            for link in result["links"][-2:]] == [
        (["person:ben", "system:platform"], "changes", [0, 1]),
        (["person:ben", "system:platform"], "causes", [0, 1])]


def test_the_same_id_for_a_person_and_the_platform():
    result = measures.network_results(make(
        ("person:platform", "created", "flow:f"),
        ("system:platform", "edited", "flow:f")), non_humans=True)
    assert result["links"][0]["people"] == [
        "person:platform", "system:platform"]


# The result

def test_the_top_of_the_result(example):
    result = measures.network_results(
        example, since="2026-03-04", until="2026-03-31", resolution=2)
    assert {key: value for key, value in result.items() if key not in (
        "people", "withoutLinks", "links", "similarity")} == {
            "format": "openmeta-network", "formatVersion": "0.1",
            "network": "answered", "directed": True,
            "counting": "once per person", "kinds": "all",
            "nonHumans": False, "resolution": 2,
            "period": {"since": "2026-03-04T00:00:00+00:00",
                       "until": "2026-03-31T23:59:59.999999+00:00"},
            "periods": []}
    result = measures.network_results(example, network="took_part")
    assert result["directed"] is False
    assert result["period"] == {"since": None, "until": None}


def test_links_have_numbers_and_dates():
    data = answers(("anna", "ben"), ("ben", "anna"), ("anna", "ben"),
                   ("carla", "anna"))
    assert measures.network_results(data)["links"] == [
        {"people": ["person:anna", "person:ben"], "kind": "discussions",
         "numbers": [2, 1], "first": "2026-04-01T10:01:00+00:00",
         "last": "2026-04-01T10:03:00+00:00"},
        {"people": ["person:anna", "person:carla"], "kind": "discussions",
         "numbers": [0, 1], "first": "2026-04-01T10:04:00+00:00",
         "last": "2026-04-01T10:04:00+00:00"}]


def test_dates_are_in_utc():
    data = answers(("anna", "ben"))
    data["actions"][0]["date"] = actions.read_moment(
        "2026-04-01T01:00:00+02:00", None)
    assert measures.network_results(data)["links"][0]["first"] == \
        "2026-03-31T23:00:00+00:00"


@pytest.mark.parametrize("network", ["answered", "took_part"])
def test_the_links_are_those_of_the_network(network):
    data = invented(20, 200)
    result = measures.network_results(data, network=network)
    graph = actions.people_network(data, network=network)
    expected = Counter()
    for u, v, link in graph.edges(data=True):
        if u != v:
            first = link.get("actor_id", u)
            expected[first, v if first == u else u] += 1
    found = Counter()
    for link in result["links"]:
        first, second = link["people"]
        found[first, second] += link["numbers"][0]
        found[second, first] += link["numbers"][1]
    assert +found == expected
    assert sum(each["interactions"] for each in result["people"]) == \
        2 * sum(expected.values())


def test_ready_for_json_and_the_input_does_not_change(example):
    before = copy.deepcopy(example)
    result = measures.network_results(
        example, non_humans=True, periods=[("2026-03-04", None)],
        details_in_periods=True)
    assert example == before
    assert json.loads(json.dumps(result, allow_nan=False)) == result


def test_the_same_result_each_time(tmp_path):
    """Also in another process, where Python orders texts in another way."""
    code = (
        "import sys, json; sys.path[:0] = [%r, %r];"
        "import test_measures as t;"
        "print(json.dumps([t.measures.network_results(t.invented(40, 300),"
        " network=n) for n in ('answered', 'took_part')]))" % (
            ROOT, os.path.join(ROOT, "tests")))
    found = {subprocess.run(
        [sys.executable, "-c", code], check=True, capture_output=True,
        env={**os.environ, "PYTHONHASHSEED": seed}, cwd=tmp_path,
        text=True).stdout for seed in ("1", "2", "3")}
    assert len(found) == 1


# Periods

def test_periods_in_one_request():
    data = invented(20, 300)
    days = [("2026-04-01", "2026-04-02"), ("2026-04-03", "2026-04-03"),
            (None, "2026-04-02"), ("2030-01-01", None)]
    for network in ("answered", "took_part"):
        result = measures.network_results(
            data, network=network, periods=days, details_in_periods=True)
        assert len(result["periods"]) == 4
        for (since, until), found in zip(days, result["periods"]):
            alone = measures.network_results(
                data, network=network, since=since, until=until)
            assert found == {key: alone[key] for key in (
                "period", "people", "withoutLinks", "links", "similarity")}
            graph = actions.people_network(
                data, network=network, since=since, until=until)
            assert {each["node"] for each in found["people"]} == {
                n for u, v in graph.edges() if u != v for n in (u, v)}
        # Everybody is in one of the two lists, also when nothing happens
        assert result["periods"][3]["people"] == []
        assert len(result["periods"][3]["withoutLinks"]) == 20


def test_details_in_periods_only_when_asked(example):
    days = [("2026-03-04", "2026-03-04")]
    result = measures.network_results(example, periods=days)
    period = result["periods"][0]
    assert period["similarity"] is None
    assert {each["community"] for each in period["people"]} == {None}
    assert result["similarity"] and result["people"][0]["community"] == 1
    result = measures.network_results(
        example, periods=days, details_in_periods=True)
    assert result["periods"][0]["similarity"]
    assert result["periods"][0]["people"][0]["community"] == 1


def test_a_wrong_period_is_refused(example):
    with pytest.raises(ValueError, match="since.*until"):
        measures.network_results(
            example, periods=[("2026-03-05", "2026-03-04")])
    for wrong in ["2026-03-05", ("2026-03-05",), 5]:
        with pytest.raises(ValueError, match="period"):
            measures.network_results(example, periods=[wrong])
