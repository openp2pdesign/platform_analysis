# -*- encoding: utf-8 -*-
#
# Social Network Analysis of lists of actions: who or what did what, on what
# and when
#
# Author: Massimo Menichinelli
# Homepage: http://www.openp2pdesign.org
# License: LGPL-3.0-only
#

import copy
import datetime
import json
import warnings

import networkx as nx


FORMAT = "openmeta-actions"
VERSIONS = ["0.1"]
VERBS = ["created", "edited", "moved", "deleted", "commented", "invited",
         "removed"]
# Who or what can act. All the kinds except person are non-humans
ACTORS = ["person", "bot", "system", "thing"]
# The verbs that change an item
CHANGES = ["created", "edited", "moved", "deleted"]
# The type of the links between people who change the same item
CHANGED = "changed the same item after"
# Outside services: their name, and what an edit means for them. The place of
# an activity is looked for only when its address changes
SERVICES = {"google-geocoding": ("Google", "address changed")}
# The two networks of people, and the rule of each one
NETWORKS = {
    "answered": (
        "Directed. A message links its author to the person answered and to "
        "the people mentioned. A change links its author to those who "
        "changed the same item before. Who deletes something is linked to "
        "those who changed what the platform deleted with it."),
    "took_part": (
        "Undirected. A message links its author to those who wrote before in "
        "the same discussion. A change links its author to those who changed "
        "the same item before. Who deletes something is linked to those who "
        "changed what the platform deleted with it.")}


def read_openmeta_actions(filename):
    """
    Read a file with the actions of a project, in the format openmeta-actions
    of OpenMetaPlatform, with usernames or with codes.

    Returns the content of the file as a dict, with real dates in the actions.
    A file that cannot be read safely gives a ValueError that says why.
    """

    with open(filename, encoding="utf-8") as f:
        try:
            data = json.load(f)
        except ValueError as error:
            raise ValueError(
                "%s is not a JSON file: %s" % (filename, error)) from error

    return check_actions(data, filename)


def load_openmeta_actions(data):
    """
    The same as read_openmeta_actions, for actions that are already in memory:
    a dict, or JSON as text or bytes (in UTF-8). It does not read or write
    files.

    Returns a new dict, with real dates in the actions: the dict received does
    not change. Wrong data give a ValueError that says why.
    """

    if isinstance(data, dict):
        return check_actions(copy.deepcopy(data), "the actions")
    if not isinstance(data, (str, bytes, bytearray)):
        raise TypeError(
            "load_openmeta_actions needs a dict, or JSON as text or bytes, "
            "but it got %s. For a file, use read_openmeta_actions" %
            type(data).__name__)

    problem = None
    try:
        if not isinstance(data, str):
            data = data.decode("utf-8")
        data = json.loads(data)
    except ValueError as error:
        problem = str(error)
    # Out of the except: the error of Python has a copy of the whole text
    if problem is not None:
        raise ValueError("the actions are not JSON: %s" % problem)

    return check_actions(data, "the actions")


def check_actions(data, name):
    """
    Check the content of a file with actions, and change the dates from text
    to dates. The name, for the errors, says where the data come from.
    """

    found = data.get("format") if isinstance(data, dict) else None
    if found != FORMAT:
        raise ValueError("%s: the format should be %s, but it is %r" % (
            name, FORMAT, found))
    if data.get("formatVersion") not in VERSIONS:
        raise ValueError(
            "%s: this version of platform_analysis reads version %s of the "
            "format, but the file has version %r" % (
                name, " or ".join(VERSIONS), data.get("formatVersion")))
    # Files do not have the name of the product yet, but they could
    if not isinstance(data.get("product") or "", str):
        raise ValueError("%s: the product should be a name, but it is %r" % (
            name, data["product"]))
    if not isinstance(data.get("actions"), list):
        raise ValueError("%s has no list of actions" % name)

    ids = set()
    unknown = 0
    for number, action in enumerate(data["actions"], start=1):
        where = "%s, action %d" % (name, number)
        if not isinstance(action, dict) or not isinstance(
                action.get("id"), str):
            raise ValueError("%s has no id" % where)
        where += " (%s)" % action["id"]
        if action["id"] in ids:
            raise ValueError("%s: another action has the same id" % where)
        ids.add(action["id"])
        check_action(action, where)
        if None in [action["actor"]["id"], action["object"]["id"],
                    *action["mentions"]]:
            unknown += 1

    if unknown > 0:
        warnings.warn(
            "%s: %d action%s with a person that the platform does not know. "
            "The networks leave these people out." % (
                name, unknown, "" if unknown == 1 else "s"), stacklevel=3)

    return data


def check_action(action, where):
    """
    Check one action, and change its date from text to a date.
    """

    try:
        date = datetime.datetime.fromisoformat(action.get("date"))
    except (TypeError, ValueError):
        raise ValueError("%s: the date %r cannot be read" % (
            where, action.get("date"))) from None
    if date.tzinfo is None:
        date = date.replace(tzinfo=datetime.timezone.utc)
    action["date"] = date

    if action.get("verb") not in VERBS:
        raise ValueError("%s: the verb %r is not one of %s" % (
            where, action.get("verb"), ", ".join(VERBS)))

    check_thing(action.get("actor"), "actor", where)
    if action["actor"]["kind"] not in ACTORS:
        raise ValueError("%s: the kind of the actor %r is not one of %s" % (
            where, action["actor"]["kind"], ", ".join(ACTORS)))

    check_thing(action.get("object"), "object", where)
    if action.get("about") is not None:
        check_thing(action["about"], "about", where)
    for key in ("object", "about"):
        # It would mix with the platform and the outside services
        if (action.get(key) or {}).get("kind") == "system":
            raise ValueError("%s: the kind of %s cannot be system" % (
                where, key))

    action["mentions"] = action.get("mentions") or []
    if not isinstance(action["mentions"], list):
        raise ValueError("%s: mentions is not a list" % where)


def check_thing(thing, key, where):
    """
    Check who or what is in an action: a kind and an id. Only the id of a
    person can be None, when the platform does not know who it was.
    """

    if not isinstance(thing, dict) or not isinstance(thing.get("kind"), str):
        raise ValueError("%s: %s needs a kind and an id, but it is %r" % (
            where, key, thing))
    # The character between kind and id in the names of the nodes
    if ":" in thing["kind"]:
        raise ValueError("%s: the kind of %s cannot have a colon: %r" % (
            where, key, thing["kind"]))
    if not isinstance(thing.setdefault("id", None), str) and not (
            thing["kind"] == "person" and thing["id"] is None):
        raise ValueError("%s: %s has no id" % (where, key))


def node_id(thing):
    """
    The name of a node: the kind and the id, for example "person:anna". Two
    things of different kinds can have the same id, and never mix.
    """

    return thing["kind"] + ":" + thing["id"]


class Names:
    """
    The names of people, non-humans and things in a list of actions, for one
    network.
    """

    def __init__(self, data, product=None):
        self.actions = {action["id"]: action for action in data["actions"]}
        self.people = {person["id"]: person.get("username")
                       for person in data.get("people") or []}
        # The option comes first, then the name in the file. Without them,
        # use the name of the platform
        self.product = (product or data.get("product") or
                        data.get("source") or "Platform")
        # The links added until now
        self.links = 0

    def of(self, thing):
        """The name of a node. Bots and things only have their id."""
        if thing["kind"] == "person":
            return self.people.get(thing["id"]) or thing["id"]
        if thing["kind"] != "system":
            return thing["id"]
        if thing["id"] == "platform":
            return self.product + " Actor"
        if thing["id"] in SERVICES:
            return SERVICES[thing["id"]][0] + " Actor"
        # For example, "weather-forecast" is Weather
        name = thing["id"].split("-")[0]
        return name[:1].upper() + name[1:] + " Actor"

    def in_action(self, action):
        """
        The name of who acts, on a link. Non-humans have their context: the
        action that made them act.
        """
        actor = action["actor"]
        cause = self.actions.get(action.get("causedBy"))
        if actor["kind"] == "person" or cause is None:
            return self.of(actor)
        if (cause["verb"] == "edited" and actor["kind"] == "system" and
                actor["id"] in SERVICES):
            context = SERVICES[actor["id"]][1]
        else:
            verb = "changed" if cause["verb"] == "edited" else cause["verb"]
            context = cause["object"]["kind"] + " " + verb
        return self.of(actor) + " (" + context + ")"


def add_node(graph, thing, names):
    """
    Add a person, a non-human or a thing to a network.
    """

    graph.add_node(node_id(thing), kind=thing["kind"], Label=names.of(thing))


def add_link(graph, first, second, link_type, action, names):
    """
    Add a link that comes from an action. The links of unknown people are left
    out: two unknown people could be the same person, or not.
    """

    if first["id"] is None or second["id"] is None:
        return
    add_node(graph, first, names)
    add_node(graph, second, names)
    attributes = {}
    if first == action["actor"]:
        attributes["actor"] = names.in_action(action)
    if not graph.is_directed():
        # Here the order of the two does not say who acts
        attributes["actor_id"] = node_id(first)
    # The key is different for each link of the graph, as GraphML needs. To ask
    # the graph for its number of links is slow in a big network
    names.links += 1
    graph.add_edge(
        node_id(first), node_id(second), key=names.links,
        node=action["id"], type=link_type, start=action["date"],
        endopen=datetime.datetime.now().year, **attributes)


def read_moment(date, time):
    """
    A date as a moment, in UTC. A day without a time gets the time given: its
    start or its end.
    """

    if isinstance(date, str):
        try:
            if len(date) == 10:
                date = datetime.date.fromisoformat(date)
            else:
                date = datetime.datetime.fromisoformat(date)
        except ValueError:
            raise ValueError("The date %r cannot be read: write it as "
                             "2016-12-22" % date) from None
    if not isinstance(date, datetime.datetime):
        date = datetime.datetime.combine(date, time)
    if date.tzinfo is None:
        date = date.replace(tzinfo=datetime.timezone.utc)
    return date


def period(since, until):
    """
    The first and the last moment of a period. Without since it has no start,
    and without until it has no end.
    """

    first = read_moment(since or datetime.date.min, datetime.time.min)
    last = read_moment(until or datetime.date.max, datetime.time.max)
    if first > last:
        raise ValueError("The period is empty: since (%s) is after until (%s)"
                         % (since, until))
    return first, last


def people_network(data, non_humans=False, product=None, network="answered",
                   each_earlier=False, since=None, until=None):
    """
    The network of who interacts with whom, from a list of actions (see
    read_openmeta_actions). There are two networks:

    - "answered", directed: a message links its author to the person answered
      ("replied to") and to the people mentioned ("mentioned"). If they are
      the same person, there is only "replied to". A message that answers and
      mentions nobody gives no link.
    - "took_part", undirected: a message links its author to everybody who
      wrote before in the same discussion ("joined the discussion after").
      The attribute actor_id of a link says who of the two acts.

    To compare platforms, use "took_part" on both. In both networks a change
    links its author to everybody who changed the same item before ("changed
    the same item after"). Each message or change gives one link for each
    person, also to oneself. With each_earlier=True it gives one link for each
    earlier message or change, as in Menichinelli (2017). To invite and to
    remove people are only in full_network.

    When a person deletes something, and the platform deletes other things
    because of it, that person is linked to everybody who had changed those
    things ("deleted with it"): once for each person and deletion, and only if
    the deletion does not link the two already. The link has the action and
    the date of the person's deletion.

    With since and until, for example "2026-03-01" and "2026-03-31", there are
    only the links of that period, and who acted in it. Both days count, in
    UTC. A date with a time is also accepted. The links are the same as in the
    whole network: they can go to people who acted before the period.

    The network says how it was made in graph.graph, and also in the GraphML
    file: network, rule, counting, and since and until if there are.

    Only people are in the network, unless non_humans is True: then there are
    also bots, things that act, the platform and outside services, and the
    links "acted because of". The product is the name of the app, for the name
    of its platform: "OpenMetaDesign" gives "OpenMetaDesign Actor". Without
    it, the name is the product in the file, if there is one, or the platform.
    Bots and things have their own id as name.
    """

    if network not in NETWORKS:
        raise ValueError("The network %r is not one of %s" % (
            network, ", ".join(NETWORKS)))

    first, last = period(since, until)
    graph = nx.MultiDiGraph() if network == "answered" else nx.MultiGraph()
    graph.graph.update(
        network=network, rule=NETWORKS[network],
        counting="each earlier message or change" if each_earlier
        else "once per person")
    if since:
        graph.graph["since"] = first.isoformat()
    if until:
        graph.graph["until"] = last.isoformat()
    names = Names(data, product)
    # Who already changed each item, and who already wrote in each discussion
    earlier = {}
    # The deletion by a person that each deletion comes from, and who each of
    # these deletions already reached
    origins, reached = {}, {}

    # The actions are already in order, with each cause before its effects
    for action in data["actions"]:
        actor, verb, thing = action["actor"], action["verb"], action["object"]
        if verb not in CHANGES and verb != "commented":
            continue
        if verb == "deleted":
            origin = action
            if actor["kind"] != "person":
                origin = None
                if node_id(actor) == "system:platform":
                    origin = origins.get(action.get("causedBy"))
            if origin is not None:
                origins[action["id"]] = origin
                people = {
                    person["id"]: person for person in earlier.get(
                        (CHANGED, thing["kind"], thing["id"]), {}).values()
                    if person["kind"] == "person"}
                if origin is action:
                    # The rule on changes links these people, below
                    reached[action["id"]] = {actor["id"], *people}
                else:
                    add_deleted_with_it(
                        graph, origin, people, reached[origin["id"]], names,
                        first <= origin["date"] <= last)
        if actor["kind"] != "person" and not non_humans:
            continue
        # Also what is out of the period is a part of the history
        in_period = first <= action["date"] <= last
        if in_period and actor["id"] is not None:
            add_node(graph, actor, names)

        if verb == "commented" and network == "answered":
            if in_period:
                add_answers(graph, action, names, non_humans)
        else:
            link_type = "joined the discussion after"
            if verb in CHANGES:
                link_type = CHANGED
            history = earlier.setdefault(
                (link_type, thing["kind"], thing["id"]), {})
            if in_period:
                for previous in history.values():
                    add_link(graph, actor, previous, link_type, action, names)
            # Each person counts once, or each action
            history[action["id"] if each_earlier else (
                actor["kind"], actor["id"])] = actor

        if non_humans and in_period:
            add_cause(graph, action, names)

    return graph


def add_answers(graph, action, names, non_humans):
    """
    Add the links of a message to the person answered and to the people
    mentioned: one for each person.
    """

    answered = None
    message = names.actions.get(action.get("replyTo"))
    if message is not None and (
            non_humans or message["actor"]["kind"] == "person"):
        answered = message["actor"]
        add_link(graph, action["actor"], answered, "replied to", action, names)
    for name in dict.fromkeys(action["mentions"]):
        person = {"kind": "person", "id": name}
        if answered is None or (
                answered["kind"], answered["id"]) != ("person", name):
            add_link(graph, action["actor"], person, "mentioned", action,
                     names)


def add_deleted_with_it(graph, deletion, people, reached, names, in_period):
    """
    Add the links from who deleted something to the people who had changed what
    the platform deleted with it, without those already reached.
    """

    for name, person in people.items():
        if name not in reached:
            reached.add(name)
            if in_period:
                add_link(graph, deletion["actor"], person, "deleted with it",
                         deletion, names)


def add_cause(graph, action, names):
    """
    Add the link from who acts to who made it act.
    """

    cause = names.actions.get(action.get("causedBy"))
    if cause is not None:
        add_link(graph, action["actor"], cause["actor"], "acted because of",
                 action, names)


def full_network(data, product=None):
    """
    The network of people, non-humans and things, from a list of actions (see
    read_openmeta_actions). Each node has its kind: person, bot, thing, system
    (the platform or an outside service), project, discussion, or a kind of
    the product.

    The type of the links is the verb of each action, or: mentioned, replied
    to, acted because of, and about, from each discussion to its item. For the
    product, see people_network.
    """

    graph = nx.MultiDiGraph()
    names = Names(data, product)
    # The discussions that already have a link to their item
    linked = set()

    for action in data["actions"]:
        # Also the actions of unknown people say that these things exist
        for thing in (action["actor"], action["object"]):
            if thing["id"] is not None:
                add_node(graph, thing, names)
        add_link(graph, action["actor"], action["object"], action["verb"],
                 action, names)
        message = names.actions.get(action.get("replyTo"))
        if message is not None:
            add_link(graph, action["actor"], message["actor"], "replied to",
                     action, names)
        for person in action["mentions"]:
            add_link(graph, action["actor"], {"kind": "person", "id": person},
                     "mentioned", action, names)
        add_cause(graph, action, names)

        discussion, item = action["object"], action.get("about")
        if item is not None and node_id(discussion) not in linked:
            linked.add(node_id(discussion))
            add_link(graph, discussion, item, "about", action, names)

    return graph
