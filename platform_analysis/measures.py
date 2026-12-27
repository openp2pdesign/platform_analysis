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
