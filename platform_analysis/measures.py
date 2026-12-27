# -*- encoding: utf-8 -*-
#
# The measures of a network of people: each person, the communities and the
# similarity, from a list of actions
#
# Author: Massimo Menichinelli
# Homepage: http://www.openp2pdesign.org
# License: LGPL-3.0-only
#

import datetime

import networkx as nx
from scipy import linalg, sparse
from scipy.sparse import csgraph
from scipy.sparse.linalg import ArpackError, eigsh

from . import actions

# The kinds of links, from the types of links of actions.people_network. The
# other types are of discussions
KINDS = {"changed the same item after": "changes",
         "acted because of": "causes"}
# The order of the links of two people
ORDER = ["discussions", "changes", "causes"]
MEASURES = ["degree", "given", "received", "interactions", "betweenness",
            "pagerank", "closeness", "eigenvector"]
# From this number of people, not all the values of the matrix are used
BIG = 500


# People and links

def list_people(data, non_humans=False):
    """
    All the people of a list of actions: who acted, was invited or was
    mentioned, in the order in which they first appear. Who was removed and
    never acted is not there. With non_humans=True, there are also bots, things
    that act, the platform and outside services.

    Returns a dict from the name of each node to its kind and id.
    """

    found, acted, removed = {}, set(), set()

    def add(kind, name):
        if name is None or (kind != "person" and not non_humans):
            return None
        thing = {"kind": kind, "id": name}
        node = actions.node_id(thing)
        found.setdefault(node, thing)
        return node

    for action in data["actions"]:
        acted.add(add(action["actor"]["kind"], action["actor"]["id"]))
        thing = action["object"]
        if action["verb"] == "invited" and thing["kind"] in actions.ACTORS:
            # Who is invited again is back
            removed.discard(add(thing["kind"], thing["id"]))
        if action["verb"] == "removed" and thing["id"] is not None:
            removed.add(actions.node_id(thing))
        for name in action["mentions"]:
            add("person", name)
    return {node: thing for node, thing in found.items()
            if node in acted or node not in removed}


def list_links(graph):
    """
    The links of a network of people, without the links to oneself: who acts,
    who is reached, the kind of link and the date.
    """

    found = []
    for first, second, link in graph.edges(data=True):
        if first == second:
            continue
        if link.get("actor_id", first) != first:
            first, second = second, first
        found.append((first, second, KINDS.get(link["type"], "discussions"),
                      link["start"]))
    return found


def rounded(value):
    """
    Six significant digits: the others can change from computer to computer.
    """

    return 0 if abs(value) < 1e-12 else float("%.6g" % value)


# The measures of each person. People are numbers here, because Python does not
# always give a set of texts in the same order

def adjacency(graph):
    """
    The matrix of a network without weights: 1 for each link.
    """

    rows, columns = [], []
    for first, second in graph.edges():
        rows.append(first)
        columns.append(second)
        if not graph.is_directed():
            rows.append(second)
            columns.append(first)
    number = len(graph)
    return sparse.csr_array(
        ([1.0] * len(rows), (rows, columns)), shape=(number, number))


def closeness(graph):
    """
    How close the others are to each person, as closeness_centrality of
    networkx, which is slower. In a directed network, only the links that
    lead to the person count.
    """

    towards = adjacency(graph).T.tocsr()
    number = len(graph)
    result = []
    # Some people at a time: all the distances together need much memory
    for start in range(0, number, BIG):
        distances = csgraph.dijkstra(
            towards, unweighted=True,
            indices=list(range(start, min(start + BIG, number))))
        for row in distances:
            row = row[row < float("inf")]
            others, total = len(row) - 1, float(row.sum())
            # Who is reached only by some of the others counts less
            result.append(others / total * others / (number - 1)
                          if total else 0)
    return result


def strongest_direction(matrix):
    """
    The largest eigenvalue of a connected network, and its eigenvector.
    """

    number = matrix.shape[0]
    if number > BIG:
        try:
            values, vectors = eigsh(
                matrix, k=1, which="LA", v0=matrix.sum(axis=1))
            return float(values[0]), abs(vectors[:, 0])
        except ArpackError:
            # Slower, but it always finds it
            pass
    values, vectors = linalg.eigh(
        matrix.toarray(), subset_by_index=[number - 1, number - 1])
    return float(values[0]), abs(vectors[:, 0])


def eigenvector(both):
    """
    The eigenvector centrality of a network without direction. If the network
    has separate parts, only the part with the largest eigenvalue has values
    above 0, or more than one if they are equal. This is where the usual
    method goes, step by step, but that one can stop before with an error.
    """

    matrix = adjacency(both)
    parts = {}
    for person, part in enumerate(csgraph.connected_components(
            matrix, directed=False)[1].tolist()):
        parts.setdefault(part, []).append(person)
    found = [(people, *strongest_direction(matrix[people][:, people]))
             for people in parts.values()]
    largest = max(value for people, value, vector in found)
    result = [0] * len(both)
    for people, value, vector in found:
        if value >= largest * (1 - 1e-9):
            size = float(vector.sum())
            for person, each in zip(people, vector.tolist()):
                result[person] = each * size
    length = sum(each * each for each in result) ** 0.5
    return [each / length for each in result]


def measure_people(graph, both, links):
    """
    The measures of each person of a network where everybody has a link. The
    links are pairs of numbers, one for each interaction.
    """

    directed = graph.is_directed()
    interactions = [0] * len(graph)
    for first, second in links:
        interactions[first] += 1
        interactions[second] += 1
    betweenness = nx.betweenness_centrality(graph)
    # Until the numbers do not change any more
    pagerank = nx.pagerank(graph, weight=None, tol=1e-12, max_iter=1000)
    close, eigen = closeness(graph), eigenvector(both)
    return [{
        "degree": both.degree(person),
        "given": graph.out_degree(person) if directed else None,
        "received": graph.in_degree(person) if directed else None,
        "interactions": interactions[person],
        "betweenness": rounded(betweenness[person]),
        "pagerank": rounded(pagerank[person]),
        "closeness": rounded(close[person]),
        "eigenvector": rounded(eigen[person])} for person in range(len(graph))]


# Communities and similarity

def communities(both, resolution):
    """
    The community of each person, as a number: 1 is the largest. It uses the
    method of Louvain, without direction, and the links count with their
    weight. The resolution is the one of Gephi: lower than 1 gives more and
    smaller communities. In networkx it is the inverse.
    """

    groups = [sorted(group) for group in nx.community.louvain_communities(
        both, weight="weight", resolution=1 / resolution, seed=1)]
    # Of two groups with the same size, the one of who appears first
    groups.sort(key=lambda group: (-len(group), group[0]))
    return {person: number for number, group in enumerate(groups, start=1)
            for person in group}


def similarity(both):
    """
    The similarity of Jaccard for each pair of people, without direction: how
    many people both have a link with, divided by how many at least one of them
    has a link with. Only the pairs above 0.
    """

    matrix = adjacency(both)
    degree = matrix.sum(axis=1).tolist()
    # In common, for each pair once: only above the diagonal
    common = sparse.triu(matrix @ matrix, k=1, format="csr")
    common.sort_indices()
    common = common.tocoo()
    return [(first, second, rounded(
        number / (degree[first] + degree[second] - number)))
        for first, second, number in zip(
            common.row.tolist(), common.col.tolist(), common.data.tolist())]


# The result

def network_results(data, network="answered", kinds="all", non_humans=False,
                    resolution=1, since=None, until=None, periods=(),
                    details_in_periods=False):
    """
    The measures of a network of people, from a list of actions (see
    actions.read_openmeta_actions), as a dict ready for JSON. The network is
    "answered" or "took_part", see actions.people_network. Links to oneself do
    not count.

    - kinds: "all", or only the links of "discussions" or of "changes".
    - non_humans: True to have also bots, things that act, the platform and
      outside services.
    - resolution: of the communities, as in Gephi. Lower than 1 gives more and
      smaller communities.
    - since, until: only the links of a period, see actions.people_network.
    - periods: more periods to calculate, as pairs of since and until, for
      example [("2026-03-01", "2026-03-31"), ("2026-04-01", None)]. They have
      no communities and no similarity, unless details_in_periods is True.

    The result has the format "openmeta-network", version 0.1, explained in
    the documentation. It has the ids or the codes of the file, and never the
    usernames. The same input always gives the same result.
    """

    if kinds not in ("all", "discussions", "changes"):
        raise ValueError(
            "The kinds of links %r are not one of all, discussions, changes"
            % (kinds,))
    if (isinstance(resolution, bool) or
            not isinstance(resolution, (int, float)) or
            not 0 < resolution < float("inf")):
        raise ValueError("The resolution should be a number above 0, but it "
                         "is %r" % (resolution,))
    for each in periods:
        if not isinstance(each, (list, tuple)) or len(each) != 2:
            raise ValueError("A period should be a pair of since and until, "
                             "but it is %r" % (each,))
    # Before the slow part: a wrong date stops here
    moments = [actions.period(*each) for each in periods]
    first, last = actions.period(since, until)

    # The links of all the history: each period only chooses some of them
    graph = actions.people_network(
        data, non_humans=non_humans, network=network)
    links = [link for link in list_links(graph) if kinds in ("all", link[2])]
    people = list_people(data, non_humans)
    # Who was removed and never acted, but has a link
    for node, attributes in graph.nodes(data=True):
        people.setdefault(node, {
            "kind": attributes["kind"], "id": node.split(":", 1)[1]})

    def part(pair, first, last, details):
        chosen = [link for link in links if first <= link[3] <= last]
        return {"period": {
            "since": first.isoformat() if pair[0] else None,
            "until": last.isoformat() if pair[1] else None},
            **one_period(people, chosen, graph.is_directed(),
                         resolution if details else None)}

    return {
        "format": "openmeta-network", "formatVersion": "0.1",
        "network": network, "directed": graph.is_directed(),
        "counting": graph.graph["counting"], "kinds": kinds,
        "nonHumans": bool(non_humans), "resolution": resolution,
        **part((since, until), first, last, True),
        "periods": [part(pair, *each, details_in_periods)
                    for pair, each in zip(periods, moments)]}


def one_period(people, links, directed, resolution):
    """
    The people, the links and the similarity of one period. Without a
    resolution, there are no communities and no similarity.
    """

    linked = {node for link in links for node in link[:2]}
    names = [node for node in people if node in linked]
    numbers = {node: number for number, node in enumerate(names)}
    pairs = [(numbers[link[0]], numbers[link[1]]) for link in links]

    graph = nx.DiGraph() if directed else nx.Graph()
    both = nx.Graph()
    for network in (graph, both):
        network.add_nodes_from(range(len(names)))
    graph.add_edges_from(pairs)
    for first, second in pairs:
        weight = both.get_edge_data(first, second, {"weight": 0})["weight"]
        both.add_edge(first, second, weight=weight + 1)

    found = measure_people(graph, both, pairs) if names else []
    groups, similar = {}, None
    if resolution is not None:
        groups = communities(both, resolution) if names else {}
        similar = [{"people": [names[first], names[second]], "value": value}
                   for first, second, value in (
                       similarity(both) if names else [])]
    # Counts are 0, and what cannot be calculated is null
    nothing = {key: None for key in MEASURES}
    nothing.update(degree=0, interactions=0, community=None)
    if directed:
        nothing.update(given=0, received=0)
    return {
        "people": [{"node": node, **identity(people[node]), **found[number],
                    "community": groups.get(number)}
                   for number, node in enumerate(names)],
        "withoutLinks": [{"node": node, **identity(thing), **nothing}
                         for node, thing in people.items()
                         if node not in linked],
        "links": join_links(names, numbers, links), "similarity": similar}


def identity(thing):
    return {"id": thing["id"], "kind": thing["kind"]}


def join_links(names, numbers, links):
    """
    One link for each pair of people and kind of link. The two numbers are the
    links from the first person to the second, and from the second to the first.
    """

    found = {}
    for first, second, kind, date in links:
        first, second = numbers[first], numbers[second]
        pair = min(first, second), max(first, second)
        link = found.setdefault(
            (*pair, ORDER.index(kind)), {"numbers": [0, 0], "dates": []})
        link["numbers"][0 if first == pair[0] else 1] += 1
        link["dates"].append(date)
    return [{
        "people": [names[first], names[second]], "kind": ORDER[kind],
        "numbers": link["numbers"], "first": in_utc(min(link["dates"])),
        "last": in_utc(max(link["dates"]))}
        for (first, second, kind), link in sorted(
            found.items(), key=lambda item: item[0])]


def in_utc(date):
    return date.astimezone(datetime.timezone.utc).isoformat()
