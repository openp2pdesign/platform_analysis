"""The shared core: from a list of actions to the networks."""

import copy
import datetime
import json
import os
import pathlib
import subprocess
import sys
from collections import Counter

import networkx as nx
import pytest

from platform_analysis import actions, sna

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FULL = os.path.join(DATA, "actions-example.json")
CODES = os.path.join(DATA, "actions-example-codes.json")

CHANGED = "changed the same item after"
JOINED = "joined the discussion after"
REPLIED = "replied to"
BECAUSE = "acted because of"
WITH = "deleted with it"

ANNA, BEN, CARLA = "person:anna", "person:ben", "person:carla"
PLATFORM = "system:platform"
TO_CODES = {ANNA: "person:P1", BEN: "person:P2", CARLA: "person:P3"}


@pytest.fixture
def example():
    with open(FULL, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def load(tmp_path):
    """Read a changed copy of the example."""
    def load(data):
        path = tmp_path / "actions.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return actions.read_openmeta_actions(str(path))
    return load


def links(graph):
    return Counter((u, v, d["type"]) for u, v, d in graph.edges(data=True))


def pairs(graph):
    """The links of an undirected network: the order of the two is the same."""
    assert not graph.is_directed()
    return Counter((*sorted((u, v)), d["type"])
                   for u, v, d in graph.edges(data=True))


def took_part(data, **options):
    return actions.people_network(data, network="took_part", **options)


def make(number, actor, verb, thing, **more):
    """An action, written as in the file. "kind:id" for actor and thing."""
    def split(text):
        kind, name = text.split(":")
        return {"kind": kind, "id": name or None}
    return {
        "id": "x%02d" % number, "date": "2026-04-01T10:%02d:00.000Z" % number,
        "project": "garden", "actor": split(actor), "verb": verb,
        "object": split(thing), "about": None, "replyTo": None,
        "mentions": [], "causedBy": None, **more}


# Reading the file

def test_read_the_example():
    data = actions.read_openmeta_actions(FULL)
    assert len(data["actions"]) == 12
    first = data["actions"][0]
    assert first["date"].isoformat() == "2026-03-02T09:00:00+00:00"
    assert first["verb"] == "created"


def refused(load, data, *words):
    with pytest.raises(ValueError) as error:
        load(data)
    for word in words:
        assert word in str(error.value)


def test_another_format_is_refused(load, example):
    refused(load, dict(example, format="other"), "openmeta-actions", "other")
    del example["format"]
    refused(load, example, "openmeta-actions")
    refused(load, [1, 2], "openmeta-actions")


def test_another_version_is_refused(load, example):
    refused(load, dict(example, formatVersion="0.2"), "0.1", "0.2")
    del example["formatVersion"]
    refused(load, example, "0.1")


def test_a_file_that_is_not_json_is_refused(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("Hello", encoding="utf-8")
    with pytest.raises(ValueError, match="notes.txt.*JSON"):
        actions.read_openmeta_actions(str(path))


def test_no_list_of_actions(load, example):
    del example["actions"]
    refused(load, example, "actions")


@pytest.mark.parametrize("key, value, words", [
    ("date", "yesterday", ["date", "yesterday"]),
    ("date", None, ["date"]),
    ("verb", "painted", ["verb", "painted"]),
    ("actor", {"kind": "robot", "id": "r"}, ["actor", "robot"]),
    ("actor", None, ["actor"]),
    ("object", "act1", ["object"]),
    # These would mix with the ids of other nodes
    ("object", {"kind": "system", "id": "platform"}, ["object", "system"]),
    ("object", {"kind": "a:b", "id": "c"}, ["object", "a:b"]),
    ("about", {"kind": "system", "id": "platform"}, ["about", "system"]),
    ("mentions", "ben", ["mentions"]),
])
def test_an_action_that_cannot_be_read(load, example, key, value, words):
    example["actions"][3][key] = value
    # The message says which action it is
    refused(load, example, "a04", *words)


def test_an_action_without_a_key(load, example):
    del example["actions"][3]["object"]
    refused(load, example, "a04", "object")


def test_two_actions_with_the_same_id(load, example):
    example["actions"][3]["id"] = "a01"
    refused(load, example, "a01")


# The same data, already in memory

def in_memory(data):
    """The three ways to give the data without a file."""
    text = json.dumps(data, ensure_ascii=False)
    return [data, text, text.encode("utf-8")]


@pytest.mark.parametrize("path", [FULL, CODES])
def test_the_same_networks_from_a_file_and_from_memory(path):
    def networks(data):
        graphs = [actions.full_network(data)] + [
            actions.people_network(data, network=network, non_humans=True)
            for network in ("answered", "took_part")]
        return [(dict(graph.nodes(data=True)),
                 list(graph.edges(keys=True, data=True))) for graph in graphs]
    with open(path, encoding="utf-8") as f:
        text = f.read()
    expected = actions.read_openmeta_actions(path)
    for given in (json.loads(text), text, text.encode("utf-8")):
        data = actions.load_openmeta_actions(given)
        assert data == expected
        assert networks(data) == networks(expected)


def test_letters_of_all_kinds_from_memory(example):
    example["people"][0]["username"] = "Zoè 日本"
    for given in in_memory(example):
        data = actions.load_openmeta_actions(given)
        graph = actions.people_network(data)
        assert graph.nodes[ANNA]["Label"] == "Zoè 日本"


def test_the_dict_received_is_not_changed(example):
    del example["actions"][0]["mentions"]
    example["actions"].append(make(13, "person:", "edited", "flow:flo1"))
    del example["actions"][-1]["actor"]["id"]
    before = copy.deepcopy(example)
    with pytest.warns(UserWarning):
        data = actions.load_openmeta_actions(example)
    assert example == before
    assert data["actions"][0]["mentions"] == []
    # And it can be read again
    with pytest.warns(UserWarning):
        assert actions.load_openmeta_actions(example) == data


def wrong(change):
    """The example, with something wrong."""
    with open(FULL, encoding="utf-8") as f:
        data = json.load(f)
    change(data)
    return data


@pytest.mark.parametrize("data", [
    {}, wrong(lambda d: d.update(format="other")),
    wrong(lambda d: d.update(formatVersion="0.2")),
    wrong(lambda d: d.update(product=3)),
    wrong(lambda d: d.pop("actions")),
    wrong(lambda d: d["actions"].append(None)),
    wrong(lambda d: d["actions"][3].pop("id")),
    wrong(lambda d: d["actions"][3].update(id="a01")),
    wrong(lambda d: d["actions"][3].update(date="yesterday")),
    wrong(lambda d: d["actions"][3].update(verb="liked")),
    wrong(lambda d: d["actions"][3].update(actor=None)),
    wrong(lambda d: d["actions"][3].update(mentions="ben"))])
def test_the_same_errors_from_a_file_and_from_memory(tmp_path, data):
    path = tmp_path / "actions.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError) as expected:
        actions.read_openmeta_actions(str(path))
    assert str(path) in str(expected.value)
    for given in in_memory(data):
        with pytest.raises(ValueError) as error:
            actions.load_openmeta_actions(given)
        assert str(error.value) == str(expected.value).replace(
            str(path), "the actions")


@pytest.mark.parametrize("given", [
    '{"secret": "of Anna', b'{"secret": "of Anna', b'{"secret": "\xff"}', ""])
def test_what_is_not_json_is_not_copied_in_the_error(given):
    with pytest.raises(ValueError, match="^the actions are not JSON") as error:
        actions.load_openmeta_actions(given)
    assert "secret" not in str(error.value)
    # The errors of Python keep the whole text
    assert error.value.__cause__ is None
    assert error.value.__context__ is None


@pytest.mark.parametrize("given", [None, 3, [], pathlib.Path(FULL)])
def test_other_types_are_refused(given):
    with pytest.raises(TypeError) as error:
        actions.load_openmeta_actions(given)
    assert "load_openmeta_actions" in str(error.value)
    assert "read_openmeta_actions" in str(error.value)
    assert type(given).__name__ in str(error.value)


def test_the_warning_from_memory(tmp_path, example):
    example["actions"][3]["actor"]["id"] = None
    path = tmp_path / "actions.json"
    path.write_text(json.dumps(example), encoding="utf-8")
    with pytest.warns(UserWarning) as expected:
        actions.read_openmeta_actions(str(path))
    for given in in_memory(example):
        with pytest.warns(UserWarning) as found:
            actions.load_openmeta_actions(given)
        assert str(found[0].message) == str(expected[0].message).replace(
            str(path), "the actions")
        # Both show the line that calls the function
        assert found[0].filename == expected[0].filename == __file__


def test_from_memory_without_the_other_packages():
    # As in the light installation: only networkx
    code = (
        "import sys\n"
        "for name in ('pandas', 'github', 'dateutil', 'pydiscourse',\n"
        "             'ratelimit', 'twitter', 'xmltodict'):\n"
        "    sys.modules[name] = None\n"
        "from platform_analysis import actions\n"
        "data = actions.load_openmeta_actions(sys.stdin.buffer.read())\n"
        "print(actions.people_network(data).number_of_edges())\n")
    with open(FULL, "rb") as f:
        result = subprocess.run(
            [sys.executable, "-c", code], stdin=f, capture_output=True,
            text=True, cwd=os.path.dirname(DATA[:-len("/data")]))
    assert result.stdout == "4\n", result.stderr


def test_unknown_people_give_a_warning(load, example):
    example["actions"][6]["actor"]["id"] = None
    with pytest.warns(UserWarning, match="1 action"):
        load(example)


# The two networks of people

ANSWERED = Counter([
    (CARLA, ANNA, CHANGED),
    (ANNA, BEN, "mentioned"),
    (BEN, ANNA, REPLIED),
    (BEN, BEN, CHANGED)])

TOOK_PART = Counter([
    (ANNA, CARLA, CHANGED),
    (ANNA, BEN, JOINED),
    (ANNA, CARLA, JOINED),
    (BEN, CARLA, JOINED),
    (BEN, BEN, CHANGED)])


def test_answered_is_the_default():
    data = actions.read_openmeta_actions(FULL)
    graph = actions.people_network(data)
    assert graph.is_directed()
    assert links(graph) == ANSWERED
    assert links(actions.people_network(data, network="answered")) == ANSWERED
    between = [1 for u, v in graph.edges() if u != v]
    assert (graph.number_of_edges(), len(between)) == (4, 3)
    assert dict(graph.nodes(data=True)) == {
        ANNA: {"kind": "person", "Label": "anna"},
        BEN: {"kind": "person", "Label": "ben"},
        CARLA: {"kind": "person", "Label": "carla"}}


def test_took_part():
    graph = took_part(actions.read_openmeta_actions(FULL))
    assert pairs(graph) == TOOK_PART
    between = [1 for u, v in graph.edges() if u != v]
    assert (graph.number_of_edges(), len(between)) == (5, 4)
    assert set(graph) == {ANNA, BEN, CARLA}


def test_another_network_is_refused():
    with pytest.raises(ValueError, match="joined.*answered.*took_part"):
        actions.people_network(
            actions.read_openmeta_actions(FULL), network="joined")


def test_both_networks_with_non_humans():
    data = actions.read_openmeta_actions(FULL)
    options = {"non_humans": True, "product": "OpenMetaDesign"}
    answered = actions.people_network(data, **options)
    assert answered.number_of_edges() == 6
    assert links(answered) == ANSWERED + Counter([
        (PLATFORM, BEN, CHANGED), (PLATFORM, BEN, BECAUSE)])
    together = took_part(data, **options)
    assert together.number_of_edges() == 7
    assert pairs(together) == TOOK_PART + Counter([
        (BEN, PLATFORM, CHANGED), (BEN, PLATFORM, BECAUSE)])
    for graph in (answered, together):
        assert graph.nodes[PLATFORM] == {
            "kind": "system", "Label": "OpenMetaDesign Actor"}
        assert {d["actor"] for u, v, d in graph.edges(data=True)
                if PLATFORM in (u, v)} == {
                    "OpenMetaDesign Actor (activity deleted)"}


def messages(*made):
    """Messages in one discussion: who writes, and more."""
    return [make(n, "person:" + who, "commented", "discussion:d", **more)
            for n, (who, more) in enumerate(made, start=1)]


def test_an_answer_that_also_mentions(load, example):
    example["actions"] = messages(
        ("anna", {}), ("carla", {}),
        # The same person is answered and mentioned: one link
        ("ben", {"replyTo": "x01", "mentions": ["anna", "carla", "carla"]}))
    data = load(example)
    assert links(actions.people_network(data)) == Counter([
        (BEN, ANNA, REPLIED), (BEN, CARLA, "mentioned")])
    # The full network does not change: a link for each
    assert links(actions.full_network(data))[(BEN, ANNA, "mentioned")] == 1


def test_a_message_that_answers_nobody_gives_no_link(load, example):
    example["actions"] = messages(("anna", {}), ("ben", {}))
    data = load(example)
    graph = actions.people_network(data)
    assert links(graph) == Counter()
    assert set(graph) == {ANNA, BEN}
    assert pairs(took_part(data)) == Counter([(ANNA, BEN, JOINED)])


def test_once_per_person(load, example):
    example["actions"] = messages(
        ("anna", {}), ("anna", {}), ("ben", {}), ("anna", {})) + [
            make(5, "person:anna", "created", "flow:f"),
            make(6, "person:anna", "moved", "flow:f"),
            make(7, "person:anna", "created", "activity:f"),
            make(8, "person:ben", "deleted", "flow:f")]
    data = load(example)
    # The activity with the same id is another item
    changes = Counter({(ANNA, ANNA, CHANGED): 1, (BEN, ANNA, CHANGED): 1})
    assert links(actions.people_network(data)) == changes
    assert pairs(took_part(data)) == Counter({
        (ANNA, ANNA, CHANGED): 1, (ANNA, BEN, CHANGED): 1,
        (ANNA, ANNA, JOINED): 2, (ANNA, BEN, JOINED): 2})


def test_each_earlier_message_or_change(load, example):
    example["actions"] = messages(
        ("anna", {}), ("anna", {}), ("ben", {}), ("anna", {})) + [
            make(5, "person:anna", "created", "flow:f"),
            make(6, "person:anna", "moved", "flow:f"),
            make(7, "person:ben", "deleted", "flow:f")]
    data = load(example)
    assert links(actions.people_network(data, each_earlier=True)) == Counter({
        (ANNA, ANNA, CHANGED): 1, (BEN, ANNA, CHANGED): 2})
    assert pairs(took_part(data, each_earlier=True)) == Counter({
        (ANNA, ANNA, CHANGED): 1, (ANNA, BEN, CHANGED): 2,
        (ANNA, ANNA, JOINED): 3, (ANNA, BEN, JOINED): 3})


def test_a_message_is_not_a_change(load, example):
    example["actions"] = messages(("anna", {})) + [
        make(2, "person:ben", "deleted", "discussion:d")]
    data = load(example)
    assert links(actions.people_network(data)) == Counter()
    assert pairs(took_part(data)) == Counter()


# A period

def test_a_period_only_filters_the_links(load, example):
    example["actions"] = [
        make(1, "person:anna", "created", "flow:f", date="2026-04-01T10:00Z"),
        make(2, "person:anna", "commented", "discussion:d",
             date="2026-04-02T10:00Z"),
        make(3, "person:ben", "edited", "flow:f", date="2026-04-03T10:00Z"),
        make(4, "person:ben", "commented", "discussion:d", replyTo="x02",
             date="2026-04-04T23:59:59.5Z"),
        make(5, "person:carla", "edited", "flow:f", date="2026-04-05T00:00Z")]
    data = load(example)
    days = {"since": "2026-04-03", "until": "2026-04-04"}
    # What came before the period is still known
    graph = actions.people_network(data, **days)
    assert links(graph) == Counter([
        (BEN, ANNA, CHANGED), (BEN, ANNA, REPLIED)])
    # Who only acts out of the period is not there
    assert set(graph) == {ANNA, BEN}
    assert pairs(took_part(data, **days)) == Counter([
        (ANNA, BEN, CHANGED), (ANNA, BEN, JOINED)])
    assert set(actions.people_network(data, until="2026-04-02")) == {ANNA}
    assert links(actions.people_network(data, since="2026-04-05")) == Counter([
        (CARLA, ANNA, CHANGED), (CARLA, BEN, CHANGED)])


@pytest.mark.parametrize("network", ["answered", "took_part"])
@pytest.mark.parametrize("each_earlier", [False, True])
def test_periods_add_up_to_the_whole(network, each_earlier):
    data = actions.read_openmeta_actions(FULL)
    options = {"network": network, "each_earlier": each_earlier}

    def found(**days):
        return Counter(
            (frozenset((u, v)), d["type"], d["node"]) for u, v, d in
            actions.people_network(data, **options, **days).edges(data=True))
    assert found(until="2026-03-04") + found(since="2026-03-05") == found()


def test_dates_of_a_period():
    data = actions.read_openmeta_actions(FULL)

    def number(**days):
        return actions.people_network(data, **days).number_of_edges()
    # a09 is at 16:20
    assert number(until="2026-03-04T16:20:00+00:00") == 3
    assert number(until="2026-03-04T17:19:00+01:00") == 2
    assert number(since="2026-03-04T16:20:00") == 2
    assert number(since=datetime.date(2026, 3, 4),
                  until=datetime.date(2026, 3, 4)) == 3
    with pytest.raises(ValueError, match="yesterday"):
        number(since="yesterday")
    with pytest.raises(ValueError, match="since.*until"):
        number(since="2026-03-05", until="2026-03-04")


# Which rule a network uses

def test_each_network_says_its_rule(tmp_path):
    data = actions.read_openmeta_actions(FULL)
    path = str(tmp_path / "graph.graphml")
    rules = set()
    for network in ("answered", "took_part"):
        for each_earlier in (False, True):
            graph = actions.people_network(
                data, network=network, each_earlier=each_earlier,
                since="2026-03-01", until="2026-03-31")
            about = dict(graph.graph)
            assert about["network"] == network
            assert about["since"] == "2026-03-01T00:00:00+00:00"
            assert about["until"].startswith("2026-03-31T23:59:59")
            rules.add((about["rule"], about["counting"]))
            sna.save_graph(graph, path, self_loops=False)
            saved = nx.read_graphml(path, force_multigraph=True)
            assert {k: saved.graph[k] for k in about} == about
    assert len(rules) == 4
    assert "since" not in actions.people_network(data).graph


def test_a_link_describes_the_later_action():
    graph = actions.people_network(actions.read_openmeta_actions(FULL))
    link = [d for u, v, d in graph.edges(data=True)
            if (u, v, d["type"]) == (CARLA, ANNA, CHANGED)][0]
    assert link["node"] == "a07"
    assert link["actor"] == "carla"
    assert link["start"].isoformat() == "2026-03-04T15:30:00+00:00"
    assert isinstance(link["endopen"], int)


def test_links_of_took_part_have_their_action_and_who_acts():
    graph = took_part(actions.read_openmeta_actions(FULL))
    link = [d for u, v, d in graph.edges(data=True)
            if {u, v} == {CARLA, ANNA} and d["type"] == CHANGED][0]
    assert (link["node"], link["actor"]) == ("a07", "carla")
    assert link["actor_id"] == CARLA
    assert link["start"].isoformat() == "2026-03-04T15:30:00+00:00"


def test_invited_and_removed_are_only_in_the_full_network(load, example):
    example["actions"] = [
        make(1, "person:anna", "invited", "person:ben"),
        make(2, "person:anna", "removed", "person:ben")]
    data = load(example)
    assert len(actions.people_network(data)) == 0
    assert len(took_part(data)) == 0
    assert links(actions.full_network(data)) == Counter(
        [(ANNA, BEN, "invited"), (ANNA, BEN, "removed")])


def test_people_without_links_are_in_the_network(load, example):
    example["actions"] = [make(1, "person:anna", "created", "flow:f")]
    assert list(actions.people_network(load(example))) == [ANNA]


def test_changes_after_a_non_human(load, example):
    example["actions"] = [
        make(1, "person:anna", "created", "project:garden"),
        make(2, "system:platform", "edited", "project:garden", causedBy="x01"),
        make(3, "person:ben", "edited", "project:garden")]
    data = load(example)
    assert links(actions.people_network(data)) == Counter(
        [(BEN, ANNA, CHANGED)])
    graph = actions.people_network(data, non_humans=True)
    assert links(graph) == Counter([
        (BEN, ANNA, CHANGED), (BEN, PLATFORM, CHANGED),
        (PLATFORM, ANNA, CHANGED), (PLATFORM, ANNA, BECAUSE)])


def test_the_network_is_a_history(load, example):
    # What happened stays, also when its item is deleted later
    dora, activity, flow = "person:dora", "activity:a", "flow:f"
    about = {"about": {"kind": "activity", "id": "a"}}
    before = [
        make(1, "person:anna", "created", activity),
        make(2, "person:dora", "created", flow),
        make(3, "person:ben", "edited", activity),
        make(4, "person:anna", "commented", "discussion:d", mentions=["ben"],
             **about),
        make(5, "person:ben", "commented", "discussion:d", replyTo="x04",
             **about)]
    deleted = [
        make(6, "person:carla", "deleted", activity),
        make(7, "system:platform", "deleted", flow, causedBy="x06")]
    example["actions"] = before
    earlier = load(example)
    example["actions"] = before + deleted
    data = load(example)

    # Anna and Ben keep all their links, and Carla has one to each of them.
    # She has one to Dora too, whose flow was deleted with the activity
    answered = Counter([
        (BEN, ANNA, CHANGED), (ANNA, BEN, "mentioned"), (BEN, ANNA, REPLIED)])
    together = Counter([(ANNA, BEN, CHANGED), (ANNA, BEN, JOINED)])
    by_carla = Counter([
        (CARLA, ANNA, CHANGED), (CARLA, BEN, CHANGED), (CARLA, dora, WITH)])
    assert links(actions.people_network(earlier)) == answered
    assert links(actions.people_network(data)) == answered + by_carla
    assert pairs(took_part(earlier)) == together
    assert pairs(took_part(data)) == together + Counter([
        (ANNA, CARLA, CHANGED), (BEN, CARLA, CHANGED), (CARLA, dora, WITH)])

    # Carla and Dora have one link, and the platform keeps its own
    for network in ("answered", "took_part"):
        people = actions.people_network(data, network=network)
        assert people.degree(dora) == 1
        everyone = actions.people_network(
            data, network=network, non_humans=True)
        assert [d["type"] for u, v, d in everyone.edges(data=True)
                if {u, v} == {CARLA, dora}] == [WITH]
        assert Counter(
            (frozenset((u, v)), d["type"]) for u, v, d in
            everyone.edges(data=True) if PLATFORM in (u, v)) == Counter([
                (frozenset((PLATFORM, dora)), CHANGED),
                (frozenset((PLATFORM, CARLA)), BECAUSE)])

    # The full network keeps what was deleted, and the cause
    full = actions.full_network(data)
    assert {activity, flow} <= set(full)
    assert links(full) == links(actions.full_network(earlier)) + Counter([
        (CARLA, activity, "deleted"), (PLATFORM, flow, "deleted"),
        (PLATFORM, CARLA, BECAUSE)])


# What the platform deletes because a person deletes something

DORA, EMIL, FAY = "person:dora", "person:emil", "person:fay"


def deleted_together():
    """
    Carla deletes an activity. The platform deletes three flows because of it,
    and a contradiction because of the first flow.
    """
    return [
        make(1, ANNA, "created", "activity:a"),
        make(2, DORA, "edited", "activity:a"),
        make(3, DORA, "created", "flow:f1"),
        make(4, EMIL, "created", "flow:f2"),
        make(5, EMIL, "edited", "flow:f1"),
        make(6, CARLA, "created", "flow:f3"),
        make(7, FAY, "created", "contradiction:c"),
        make(8, CARLA, "deleted", "activity:a"),
        make(9, PLATFORM, "deleted", "flow:f1", causedBy="x08"),
        make(10, PLATFORM, "deleted", "flow:f2", causedBy="x08"),
        make(11, PLATFORM, "deleted", "flow:f3", causedBy="x08"),
        make(12, PLATFORM, "deleted", "contradiction:c", causedBy="x09")]


def of_action(graph, action):
    """The links that come from an action: who acts, the other and the type."""
    found = Counter()
    for u, v, d in graph.edges(data=True):
        if d["node"] == action:
            if d.get("actor_id") == v:
                u, v = v, u
            found[(u, v, d["type"])] += 1
    return found


@pytest.mark.parametrize("network", ["answered", "took_part"])
@pytest.mark.parametrize("each_earlier", [False, True])
def test_deleted_with_it(load, example, network, each_earlier):
    example["actions"] = deleted_together()
    data = load(example)
    options = {"network": network, "each_earlier": each_earlier}
    expected = Counter([
        (CARLA, ANNA, CHANGED), (CARLA, DORA, CHANGED),
        (CARLA, EMIL, WITH), (CARLA, FAY, WITH)])
    people = actions.people_network(data, **options)
    assert of_action(people, "x08") == expected
    # The only other links: Dora edited after Anna, and Emil after Dora
    assert people.number_of_edges() == 6
    for u, v, d in people.edges(data=True):
        if d["type"] == WITH:
            assert d["start"] == data["actions"][7]["date"]
            assert d["actor"] == "carla"

    # With non-humans there is the same, and the links of the platform
    everyone = actions.people_network(data, non_humans=True, **options)
    assert of_action(everyone, "x08") == expected
    assert of_action(everyone, "x09") == Counter([
        (PLATFORM, DORA, CHANGED), (PLATFORM, EMIL, CHANGED),
        (PLATFORM, CARLA, BECAUSE)])
    assert of_action(everyone, "x12") == Counter([
        (PLATFORM, FAY, CHANGED), (PLATFORM, PLATFORM, BECAUSE)])


def test_deleted_with_it_is_not_in_the_full_network(load, example):
    example["actions"] = deleted_together()
    types = {kind for u, v, kind in links(
        actions.full_network(load(example)))}
    assert types == {"created", "edited", "deleted", BECAUSE}


def test_deleted_with_it_once_for_each_deletion(load, example):
    example["actions"] = [
        make(1, ANNA, "created", "activity:a"),
        make(2, ANNA, "created", "activity:b"),
        make(3, EMIL, "created", "flow:f1"),
        make(4, EMIL, "edited", "flow:f1"),
        make(5, EMIL, "created", "flow:f2"),
        make(6, EMIL, "created", "flow:f3"),
        make(7, CARLA, "deleted", "activity:a"),
        make(8, PLATFORM, "deleted", "flow:f1", causedBy="x07"),
        make(9, PLATFORM, "deleted", "flow:f2", causedBy="x07"),
        make(10, CARLA, "deleted", "activity:b"),
        make(11, PLATFORM, "deleted", "flow:f3", causedBy="x10")]
    data = load(example)
    for each_earlier in (False, True):
        graph = actions.people_network(data, each_earlier=each_earlier)
        for action in ("x07", "x10"):
            assert of_action(graph, action) == Counter([
                (CARLA, ANNA, CHANGED), (CARLA, EMIL, WITH)])


@pytest.mark.parametrize("first, second, third", [
    # The person did not delete
    ("edited", "deleted", "deleted"),
    # The platform did not delete, at the end or in the middle
    ("deleted", "edited", "edited"),
    ("deleted", "edited", "deleted")])
def test_only_chains_of_deletions(load, example, first, second, third):
    example["actions"] = [
        make(1, EMIL, "created", "flow:f1"),
        make(2, FAY, "created", "flow:f2"),
        make(3, CARLA, first, "activity:a"),
        make(4, PLATFORM, second, "flow:f1", causedBy="x03"),
        make(5, PLATFORM, third, "flow:f2", causedBy="x04")]
    data = load(example)
    assert links(actions.people_network(data)) == Counter()
    assert pairs(took_part(data)) == Counter()


def test_deleted_with_it_without_a_person_who_deletes(load, example):
    example["actions"] = [
        make(1, EMIL, "created", "flow:f1"),
        make(2, EMIL, "created", "flow:f2"),
        make(3, "person:", "created", "flow:f3"),
        make(4, "person:", "deleted", "activity:a"),
        make(5, PLATFORM, "deleted", "flow:f1", causedBy="x04"),
        make(6, PLATFORM, "deleted", "flow:f2"),
        make(7, CARLA, "deleted", "activity:b"),
        make(8, PLATFORM, "deleted", "flow:f3", causedBy="x07")]
    with pytest.warns(UserWarning, match="2 actions"):
        data = load(example)
    graph = actions.people_network(data)
    assert links(graph) == Counter()
    assert set(graph) == {EMIL, CARLA}


@pytest.mark.parametrize("who", ["system:google-geocoding", "bot:helper"])
def test_deleted_with_it_is_only_for_the_platform(load, example, who):
    example["actions"] = [
        make(1, EMIL, "created", "flow:f"),
        make(2, CARLA, "deleted", "activity:a"),
        make(3, who, "deleted", "flow:f", causedBy="x02")]
    data = load(example)
    assert links(actions.people_network(data)) == Counter()
    assert pairs(took_part(data)) == Counter()


def test_the_level_of_a_contradiction_gives_no_new_link(load, example):
    # Carla chooses another element for the contradiction made by Fay. The
    # platform calculates the level each time
    item = "contradiction:c"
    example["actions"] = [
        make(1, FAY, "created", item),
        make(2, PLATFORM, "edited", item, causedBy="x01"),
        make(3, CARLA, "edited", item),
        make(4, PLATFORM, "edited", item, causedBy="x03")]
    data = load(example)
    assert links(actions.people_network(data)) == Counter(
        [(CARLA, FAY, CHANGED)])
    assert pairs(took_part(data)) == Counter([(CARLA, FAY, CHANGED)])


def test_deleted_with_it_in_a_period(load, example):
    # The platform deletes after midnight: the date is that of the person
    example["actions"] = [
        make(1, EMIL, "created", "flow:f", date="2026-04-01T10:00Z"),
        make(2, CARLA, "deleted", "activity:a", date="2026-04-02T23:59:59Z"),
        make(3, PLATFORM, "deleted", "flow:f", causedBy="x02",
             date="2026-04-03T00:00:01Z")]
    data = load(example)
    for non_humans in (False, True):
        day = actions.people_network(
            data, since="2026-04-02", until="2026-04-02",
            non_humans=non_humans)
        assert links(day) == Counter([(CARLA, EMIL, WITH)])
    after = actions.people_network(data, since="2026-04-03")
    assert links(after) == Counter()


def test_a_reply_to_a_message_that_is_not_in_the_file(load, example):
    example["actions"] = [
        make(1, "person:anna", "commented", "discussion:d", replyTo="gone")]
    data = load(example)
    assert links(actions.people_network(data)) == Counter()
    assert links(actions.full_network(data)) == Counter(
        [(ANNA, "discussion:d", "commented")])


def test_unknown_people_are_never_one_person(load, example):
    example["actions"] = [
        make(1, "person:", "created", "flow:f"),
        make(2, "person:", "edited", "flow:f"),
        make(3, "person:anna", "edited", "flow:f"),
        make(4, "person:anna", "invited", "person:"),
        make(5, "person:", "commented", "discussion:d", mentions=["ben", None],
             about={"kind": "flow", "id": "f"}),
        make(6, "person:ben", "commented", "discussion:d", replyTo="x05",
             about={"kind": "flow", "id": "f"})]
    with pytest.warns(UserWarning, match="4 actions"):
        data = load(example)
    for people in (actions.people_network(data), took_part(data),
                   took_part(data, each_earlier=True)):
        assert people.number_of_edges() == 0
        assert set(people) == {ANNA, BEN}
    full = actions.full_network(data)
    assert set(full) == {ANNA, BEN, "flow:f", "discussion:d"}
    assert links(full) == Counter([
        (ANNA, "flow:f", "edited"), (BEN, "discussion:d", "commented"),
        ("discussion:d", "flow:f", "about")])


# Full network

def test_full_network():
    graph = actions.full_network(
        actions.read_openmeta_actions(FULL), product="OpenMetaDesign")
    assert graph.number_of_nodes() == 9
    assert graph.number_of_edges() == 16
    assert {n: d["kind"] for n, d in graph.nodes(data=True)} == {
        ANNA: "person", BEN: "person", CARLA: "person", PLATFORM: "system",
        "project:garden": "project", "activity:act1": "activity",
        "activity:act2": "activity", "flow:flo1": "flow",
        "discussion:dis1": "discussion"}
    assert links(graph) == Counter([
        (ANNA, "project:garden", "created"),
        (ANNA, BEN, "invited"),
        (ANNA, CARLA, "invited"),
        (ANNA, "activity:act1", "created"),
        (BEN, "activity:act2", "created"),
        (BEN, "flow:flo1", "created"),
        (CARLA, "activity:act1", "edited"),
        (ANNA, "discussion:dis1", "commented"),
        (BEN, "discussion:dis1", "commented"),
        (CARLA, "discussion:dis1", "commented"),
        (BEN, "activity:act2", "deleted"),
        (PLATFORM, "flow:flo1", "deleted"),
        (ANNA, BEN, "mentioned"),
        (BEN, ANNA, REPLIED),
        (PLATFORM, BEN, BECAUSE),
        ("discussion:dis1", "activity:act1", "about")])
    assert graph.nodes["activity:act1"]["Label"] == "act1"
    assert graph.nodes[PLATFORM]["Label"] == "OpenMetaDesign Actor"
    names = {d["actor"] for u, v, d in graph.edges(data=True) if u == PLATFORM}
    assert names == {"OpenMetaDesign Actor (activity deleted)"}


def test_ids_of_different_kinds_never_mix(load, example):
    example["people"] = [{"id": "platform", "username": "platform"}]
    example["actions"] = [
        make(1, "person:platform", "created", "project:platform"),
        make(2, "system:platform", "edited", "project:platform",
             causedBy="x01"),
        make(3, "person:platform", "created", "flow:platform"),
        make(4, "person:platform", "commented", "discussion:platform",
             about={"kind": "field", "id": "platform"})]
    data = load(example)
    assert set(actions.full_network(data)) == {
        "person:platform", "system:platform", "project:platform",
        "flow:platform", "discussion:platform", "field:platform"}
    assert set(actions.people_network(data, non_humans=True)) == {
        "person:platform", "system:platform"}


# With codes

@pytest.mark.parametrize("network, options", [
    ("people_network", {}), ("people_network", {"non_humans": True}),
    ("people_network", {"network": "took_part"}), ("full_network", {})])
def test_the_file_with_codes_gives_the_same_networks(network, options):
    network = getattr(actions, network)
    names = network(actions.read_openmeta_actions(FULL), **options)
    codes = network(actions.read_openmeta_actions(CODES), **options)
    if names.is_directed():
        assert links(nx.relabel_nodes(names, TO_CODES)) == links(codes)
    else:
        assert pairs(nx.relabel_nodes(names, TO_CODES)) == pairs(codes)
    assert set(nx.relabel_nodes(names, TO_CODES)) == set(codes)
    assert codes.nodes["person:P1"]["Label"] == "P1"


def test_an_account_without_a_username_has_its_id(load, example):
    example["people"][0]["username"] = None
    graph = actions.people_network(load(example))
    assert graph.nodes[ANNA]["Label"] == "anna"


# Names of non-humans

def names_of(load, example, *made, **options):
    example["actions"] = list(made)
    graph = actions.people_network(load(example), non_humans=True, **options)
    return ({d["Label"] for n, d in graph.nodes(data=True)
             if d["kind"] == "system"},
            {d["actor"] for u, v, d in graph.edges(data=True)
             if u.startswith("system:")})


@pytest.mark.parametrize("verb, thing, context", [
    ("created", "project:garden", "project created"),
    ("edited", "contradiction:c", "contradiction changed"),
    ("moved", "activity:a", "activity moved"),
    ("deleted", "activity:a", "activity deleted")])
def test_the_context_is_what_made_it_act(load, example, verb, thing, context):
    assert names_of(
        load, example, make(1, "person:anna", verb, thing),
        make(2, "system:platform", "edited", thing, causedBy="x01"),
        product="OpenMetaDesign") == (
            {"OpenMetaDesign Actor"},
            {"OpenMetaDesign Actor (" + context + ")"})


def test_outside_services_keep_their_own_name(load, example):
    # The platform writes the fields like this: "address" is not among them
    assert names_of(
        load, example,
        make(1, "person:anna", "edited", "activity:a",
             fields=["title", "location.street", "location.city"]),
        make(2, "system:google-geocoding", "edited", "activity:a",
             fields=["location.latitude"], causedBy="x01"),
        product="OpenMetaDesign") == (
            {"Google Actor"}, {"Google Actor (address changed)"})
    assert names_of(
        load, example, make(1, "person:anna", "created", "activity:a"),
        make(2, "system:weather-forecast", "edited", "activity:a",
             causedBy="x01"),
        product="OpenMetaDesign") == (
            {"Weather Actor"}, {"Weather Actor (activity created)"})


def test_names_without_a_product_or_a_cause(load, example):
    # The file only says which platform it is
    assert names_of(
        load, example, make(1, "person:anna", "created", "activity:a"),
        make(2, "system:platform", "edited", "activity:a")) == (
            {"OpenMetaPlatform Actor"}, {"OpenMetaPlatform Actor"})


def test_the_product_in_the_file(load, example):
    made = [make(1, "person:anna", "created", "activity:a"),
            make(2, "system:platform", "edited", "activity:a",
                 causedBy="x01")]
    example["product"] = "OpenMetaDesign"
    assert names_of(load, example, *made) == (
        {"OpenMetaDesign Actor"}, {"OpenMetaDesign Actor (activity created)"})
    # An empty option is like no option
    assert names_of(load, example, *made, product="")[0] == {
        "OpenMetaDesign Actor"}
    # The option comes first
    assert names_of(load, example, *made, product="Garden")[0] == {
        "Garden Actor"}
    # Without a name in the file, it is still the platform
    for empty in (None, ""):
        example["product"] = empty
        assert names_of(load, example, *made)[0] == {"OpenMetaPlatform Actor"}


def test_a_product_that_is_not_a_name_is_refused(load, example):
    refused(load, dict(example, product={"id": 1}), "product")


# Bots and things that act

@pytest.fixture(params=["bot", "thing"])
def kind(request):
    return request.param


def with_non_human(kind):
    """Anna edits, the non-human edits because of it, then Ben edits."""
    return [
        make(1, "person:anna", "edited", "activity:a"),
        make(2, kind + ":helper-1", "edited", "activity:a", causedBy="x01"),
        make(3, "person:ben", "edited", "activity:a")]


def test_bots_and_things_are_not_people(load, example, kind):
    example["actions"] = with_non_human(kind)
    graph = actions.people_network(load(example))
    assert set(graph) == {ANNA, BEN}
    assert links(graph) == Counter([(BEN, ANNA, CHANGED)])


def test_bots_and_things_as_an_option(load, example, kind):
    example["actions"] = with_non_human(kind)
    node = kind + ":helper-1"
    graph = actions.people_network(
        load(example), non_humans=True, product="OpenMetaDesign")
    assert links(graph) == Counter([
        (BEN, ANNA, CHANGED), (BEN, node, CHANGED), (node, ANNA, CHANGED),
        (node, ANNA, BECAUSE)])
    # Their own id, not the name of the product
    assert graph.nodes[node] == {"kind": kind, "Label": "helper-1"}
    assert {d["actor"] for u, v, d in graph.edges(data=True)
            if u == node} == {"helper-1 (activity changed)"}


def test_bots_and_things_are_in_the_full_network(load, example, kind):
    example["actions"] = with_non_human(kind)
    node = kind + ":helper-1"
    graph = actions.full_network(load(example), product="OpenMetaDesign")
    assert links(graph) == Counter([
        (ANNA, "activity:a", "edited"), (node, "activity:a", "edited"),
        (BEN, "activity:a", "edited"), (node, ANNA, BECAUSE)])
    assert graph.nodes[node] == {"kind": kind, "Label": "helper-1"}
    assert {d["actor"] for u, v, d in graph.edges(data=True)
            if u == node} == {"helper-1 (activity changed)"}


def test_a_bot_is_not_an_outside_service_with_the_same_id(load, example, kind):
    example["actions"] = [
        make(1, "person:anna", "edited", "activity:a"),
        make(2, kind + ":google-geocoding", "edited", "activity:a",
             causedBy="x01"),
        make(3, "system:google-geocoding", "edited", "activity:a",
             causedBy="x01")]
    graph = actions.people_network(load(example), non_humans=True)
    assert {n: d["Label"] for n, d in graph.nodes(data=True)} == {
        ANNA: "anna", kind + ":google-geocoding": "google-geocoding",
        "system:google-geocoding": "Google Actor"}
    names = {(u, d["actor"]) for u, v, d in graph.edges(data=True)}
    assert (kind + ":google-geocoding",
            "google-geocoding (activity changed)") in names


def test_a_bot_or_a_thing_without_a_cause(load, example, kind):
    example["actions"] = [
        make(1, "person:anna", "commented", "discussion:d"),
        make(2, kind + ":helper-1", "commented", "discussion:d",
             mentions=["anna"], replyTo="x01"),
        make(3, "person:anna", "commented", "discussion:d", replyTo="x02")]
    data = load(example)
    node = kind + ":helper-1"
    graph = actions.people_network(data, non_humans=True)
    assert links(graph) == Counter([
        (node, ANNA, REPLIED), (ANNA, node, REPLIED)])
    assert {d["actor"] for u, v, d in graph.edges(data=True)
            if u == node} == {"helper-1"}
    assert links(actions.people_network(data)) == Counter()
    assert pairs(took_part(data)) == Counter([(ANNA, ANNA, JOINED)])
    assert pairs(took_part(data, non_humans=True)) == Counter({
        (ANNA, ANNA, JOINED): 1, tuple(sorted((ANNA, node))) + (JOINED,): 2})


def test_an_invited_bot(load, example, kind):
    example["actions"] = [
        make(1, "person:anna", "invited", kind + ":helper-1"),
        make(2, "person:anna", "removed", kind + ":helper-1")]
    data = load(example)
    node = kind + ":helper-1"
    expected = Counter([(ANNA, node, "invited"), (ANNA, node, "removed")])
    assert links(actions.people_network(data, non_humans=True)) == Counter()
    assert links(actions.full_network(data)) == expected


def test_a_bot_or_a_thing_needs_an_id(load, example, kind):
    example["actions"] = [make(1, kind + ":", "created", "activity:a")]
    refused(load, example, "x01", "actor", "id")


# Saving and time series

@pytest.mark.parametrize("name, options, number", [
    ("people_network", {}, 4), ("people_network", {"non_humans": True}, 6),
    ("people_network", {"network": "took_part"}, 5),
    ("people_network", {"network": "took_part", "non_humans": True}, 7),
    ("full_network", {}, 16)])
def test_save_graph_and_time_series(tmp_path, name, options, number):
    graph = getattr(actions, name)(
        actions.read_openmeta_actions(FULL), **options)
    count = links if graph.is_directed() else pairs
    before = count(graph)
    nodes = copy.deepcopy(dict(graph.nodes(data=True)))
    series = sna.graph_to_pandas_time_series(graph)
    assert len(series) == number
    assert str(series["start"].dt.tz) == "UTC"
    total = sna.time_analysis(series.copy(), "global", 0, "separated")
    assert set(total.columns) == {kind for u, v, kind in before}

    filename = str(tmp_path / "graph.graphml")
    sna.save_graph(graph, filename, self_loops=True)
    saved = nx.read_graphml(filename, force_multigraph=True)
    assert saved.is_directed() == graph.is_directed()
    assert count(saved) == before
    assert dict(saved.nodes(data=True)) == nodes
    # Each link has its own id in the file
    assert len({key for u, v, key in saved.edges(keys=True)}) == number
    again = sna.graph_to_pandas_time_series(saved)
    columns = ["0", "1", "node", "type", "start"]
    assert sorted(again[columns].values.tolist()) == sorted(
        series[columns].values.tolist())

    sna.save_graph(graph, filename, self_loops=False)
    saved = nx.read_graphml(filename, force_multigraph=True)
    assert all(u != v for u, v in saved.edges())


def test_who_acts_comes_first_in_the_time_series(load, example):
    # Anna is the first node, and in an undirected network she would always
    # come first
    example["actions"] = messages(
        ("anna", {}), ("ben", {}), ("ben", {}), ("anna", {}))
    series = sna.graph_to_pandas_time_series(took_part(load(example)))
    assert sorted(series[["0", "1", "node"]].values.tolist()) == [
        [ANNA, ANNA, "x04"], [ANNA, BEN, "x04"], [BEN, ANNA, "x02"],
        [BEN, ANNA, "x03"], [BEN, BEN, "x03"]]
    moments = sna.type_stats(
        sna.time_analysis(series, "user", 0, "combined"), "user")
    assert moments == {ANNA: 1, BEN: 2}


def test_new_names_for_the_nodes_are_not_guessed():
    graph = nx.relabel_nodes(
        took_part(actions.read_openmeta_actions(FULL)), TO_CODES)
    with pytest.raises(ValueError, match="actor_id"):
        sna.graph_to_pandas_time_series(graph)


def test_an_undirected_network_without_who_acts():
    graph = nx.MultiGraph()
    graph.add_edge("a", "b", type="t", endopen=2026, start="2026-01-01")
    series = sna.graph_to_pandas_time_series(graph)
    assert series[["0", "1"]].values.tolist() == [["a", "b"]]


def test_who_receives_in_the_two_networks():
    data = actions.read_openmeta_actions(FULL)

    def moments(network):
        series = sna.graph_to_pandas_time_series(
            actions.people_network(data, network=network))
        return sna.type_stats(
            sna.time_analysis(series, "user", 1, "combined"), "user")
    # a07 and a09 reach Anna; a08 and a11 reach Ben
    assert moments("answered") == {ANNA: 2, BEN: 2}
    # a07, a09, a10; a09, a10, a11; a07, a10
    assert moments("took_part") == {ANNA: 3, BEN: 3, CARLA: 2}
