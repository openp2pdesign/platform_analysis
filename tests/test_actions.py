"""The shared core: from a list of actions to the networks."""

import copy
import json
import os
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


def test_unknown_people_give_a_warning(load, example):
    example["actions"][6]["actor"]["id"] = None
    with pytest.warns(UserWarning, match="1 action"):
        load(example)


# People network

PEOPLE = Counter([
    (ANNA, BEN, "invited"),
    (ANNA, CARLA, "invited"),
    (CARLA, ANNA, CHANGED),
    (ANNA, BEN, "mentioned"),
    (BEN, ANNA, JOINED),
    (BEN, ANNA, REPLIED),
    (CARLA, ANNA, JOINED),
    (CARLA, BEN, JOINED),
    (BEN, BEN, CHANGED)])


def test_people_network():
    graph = actions.people_network(actions.read_openmeta_actions(FULL))
    assert links(graph) == PEOPLE
    between = [1 for u, v in graph.edges() if u != v]
    assert len(between) == 8
    assert [(u, v) for u, v in graph.edges() if u == v] == [(BEN, BEN)]
    assert dict(graph.nodes(data=True)) == {
        ANNA: {"kind": "person", "Label": "anna"},
        BEN: {"kind": "person", "Label": "ben"},
        CARLA: {"kind": "person", "Label": "carla"}}


def test_people_network_with_non_humans():
    graph = actions.people_network(
        actions.read_openmeta_actions(FULL), non_humans=True,
        product="OpenMetaDesign")
    assert graph.number_of_edges() == 11
    assert links(graph) == PEOPLE + Counter([
        (PLATFORM, BEN, CHANGED), (PLATFORM, BEN, BECAUSE)])
    assert graph.nodes[PLATFORM] == {
        "kind": "system", "Label": "OpenMetaDesign Actor"}
    names = {d["actor"] for u, v, d in graph.edges(data=True) if u == PLATFORM}
    assert names == {"OpenMetaDesign Actor (activity deleted)"}


def test_a_link_describes_the_later_action():
    graph = actions.people_network(actions.read_openmeta_actions(FULL))
    link = [d for u, v, d in graph.edges(data=True)
            if (u, v, d["type"]) == (CARLA, ANNA, CHANGED)][0]
    assert link["node"] == "a07"
    assert link["actor"] == "carla"
    assert link["start"].isoformat() == "2026-03-04T15:30:00+00:00"
    assert isinstance(link["endopen"], int)


def test_one_link_for_each_earlier_action(load, example):
    example["actions"] = [
        make(1, "person:anna", "created", "flow:f"),
        make(2, "person:anna", "moved", "flow:f"),
        make(3, "person:anna", "created", "activity:f"),
        make(4, "person:ben", "deleted", "flow:f")]
    # The activity with the same id is another item
    assert links(actions.people_network(load(example))) == Counter({
        (ANNA, ANNA, CHANGED): 1, (BEN, ANNA, CHANGED): 2})


def test_removed_people(load, example):
    example["actions"] = [make(1, "person:anna", "removed", "person:ben")]
    data = load(example)
    assert links(actions.people_network(data)) == Counter(
        [(ANNA, BEN, "removed")])
    assert links(actions.full_network(data)) == Counter(
        [(ANNA, BEN, "removed")])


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
    people = actions.people_network(data)
    assert links(people) == Counter()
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
    ("full_network", {})])
def test_the_file_with_codes_gives_the_same_networks(network, options):
    network = getattr(actions, network)
    names = network(actions.read_openmeta_actions(FULL), **options)
    codes = network(actions.read_openmeta_actions(CODES), **options)
    assert links(nx.relabel_nodes(names, TO_CODES)) == links(codes)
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
        (node, ANNA, JOINED), (node, ANNA, REPLIED), (node, ANNA, "mentioned"),
        (ANNA, ANNA, JOINED), (ANNA, node, JOINED), (ANNA, node, REPLIED)])
    assert {d["actor"] for u, v, d in graph.edges(data=True)
            if u == node} == {"helper-1"}
    assert links(actions.people_network(data)) == Counter(
        [(ANNA, ANNA, JOINED)])


def test_an_invited_bot(load, example, kind):
    example["actions"] = [
        make(1, "person:anna", "invited", kind + ":helper-1"),
        make(2, "person:anna", "removed", kind + ":helper-1")]
    data = load(example)
    node = kind + ":helper-1"
    expected = Counter([(ANNA, node, "invited"), (ANNA, node, "removed")])
    assert links(actions.people_network(data)) == Counter()
    assert links(actions.people_network(data, non_humans=True)) == expected
    assert links(actions.full_network(data)) == expected


def test_a_bot_or_a_thing_needs_an_id(load, example, kind):
    example["actions"] = [make(1, kind + ":", "created", "activity:a")]
    refused(load, example, "x01", "actor", "id")


# Saving and time series

@pytest.mark.parametrize("name, options, number", [
    ("people_network", {}, 9), ("people_network", {"non_humans": True}, 11),
    ("full_network", {}, 16)])
def test_save_graph_and_time_series(tmp_path, name, options, number):
    graph = getattr(actions, name)(
        actions.read_openmeta_actions(FULL), **options)
    before = links(graph)
    nodes = copy.deepcopy(dict(graph.nodes(data=True)))
    series = sna.graph_to_pandas_time_series(graph)
    assert len(series) == number
    assert str(series["start"].dt.tz) == "UTC"
    total = sna.time_analysis(series.copy(), "global", 0, "separated")
    assert set(total.columns) == {kind for u, v, kind in before}

    filename = str(tmp_path / "graph.graphml")
    sna.save_graph(graph, filename, self_loops=True)
    saved = nx.read_graphml(filename, force_multigraph=True)
    assert links(saved) == before
    assert dict(saved.nodes(data=True)) == nodes
    # Each link has its own id in the file
    assert len({key for u, v, key in saved.edges(keys=True)}) == number
    again = sna.graph_to_pandas_time_series(saved)
    assert sorted(again["start"]) == sorted(series["start"])

    sna.save_graph(graph, filename, self_loops=False)
    saved = nx.read_graphml(filename, force_multigraph=True)
    assert all(u != v for u, v in saved.edges())
