# -*- encoding: utf-8 -*-
#
# Social Network Analysis of Git, Hg, SVN, GitHub, BitBucket repositories
#
# Author: Massimo Menichinelli
# Homepage: http://www.openp2pdesign.org
# License: LGPL-3.0-only
#


import networkx as nx
import datetime
import pandas as pd


def to_utc(date):
    """
    Convert a date to UTC. Dates without a time zone are already in UTC (as
    those from GitHub), and so are the dates written as text by save_graph.
    """

    if isinstance(date, str):
        try:
            date = datetime.datetime.strptime(date, '%Y/%m/%d-%H:%M:%S')
        except ValueError:
            pass

    return pd.to_datetime(date, utc=True)


def save_graph(graph, filename, self_loops):
    """
    Transform date on a graph to string, in UTC, and save as a graphml file.
    If self_loops is False, remove the links from a person to themselves.
    """

    for u, v, key, attr in graph.edges(data=True, keys=True):
        if isinstance(attr["start"], datetime.datetime):
            attr["start"] = to_utc(attr["start"]).strftime('%Y/%m/%d-%H:%M:%S')
        attr["endopen"] = str(attr["endopen"])

    if self_loops is False:
        self_loops_edges = nx.selfloop_edges(graph, keys=True, data=True)
        graph.remove_edges_from(list(self_loops_edges))
    else:
        pass

    nx.write_graphml(graph, filename)

    return


def graph_to_pandas_time_series(graph):
    """
    Transform a graph into a pandas time series DataFrame. All the dates of
    the interactions (the start column) are in UTC. A graph without links
    gives an empty DataFrame, with the same columns.

    The first person (the column 0) is who acts, also in an undirected
    network, if its links have the attribute actor_id, as in the module
    actions. An undirected network has one more column, directed, always
    False: time_analysis needs it to know who receives.
    """

    # List of rows
    rows_list = []

    # Empty DataFrame of interactions
    time_dataframe = pd.DataFrame(columns=[
        '0',
        '1',
        'node',
        'msg',
        'type',
        'endopen',
        'start',
        'value'
        ])

    # Iterate over edges to create a DataFrame of interactions
    for u, v, d in graph.edges(data=True):
        if "node" in d:
            node = d["node"]
        else:
            node = "None"
        if "msg" in d:
            msg = d["msg"]
        else:
            msg = "None"
        # An undirected link gives its two people in any order
        if not graph.is_directed() and "actor_id" in d:
            if d["actor_id"] not in (u, v):
                raise ValueError(
                    "The actor_id of a link is %r, but the link is between %r "
                    "and %r. If you changed the names of the nodes, change "
                    "actor_id too" % (d["actor_id"], u, v))
            if d["actor_id"] != u:
                u, v = v, u
        # Create a new row
        new_row = [
            u,
            v,
            node,
            msg,
            d["type"],
            d["endopen"],
            to_utc(d["start"]),
            1
            ]
        # Add the new row to the DataFrame of interactions
        #time_dataframe.loc[len(time_dataframe)] = new_row
        row_df = pd.DataFrame([new_row])
        rows_list.append(row_df)

    # No links: an empty DataFrame, with the usual kind of content
    if len(rows_list) == 0:
        return time_dataframe.astype({
            "0": "str", "1": "str", "node": "str", "msg": "str",
            "type": "str", "endopen": "int64",
            "start": "datetime64[us, UTC]", "value": "int64"})

    # Convert list to full dataframe
    time_dataframe = pd.concat(rows_list, axis=0)
    time_dataframe = time_dataframe.rename(columns={
        0: "0", 1: "1", 2: 'node', 3: 'msg', 4: 'type', 5: 'endopen',
        6: 'start', 7: 'value'})

    # Convert column strings to datetimes
    time_dataframe['start'] = pd.to_datetime(time_dataframe['start'], utc=True)
    if not graph.is_directed():
        time_dataframe['directed'] = False
    # endopen is a year: keep it as a number, also from a saved graph
    time_dataframe['endopen'] = pd.to_numeric(time_dataframe['endopen'])

    return time_dataframe


def time_analysis(data, focus, interaction, structure):
    """
    Analyse a pandas time series DataFrame.
    Returns a time-series DataFrame. If structure == "combined".
    Returns a Series with all the interactions merged.

    It counts moments of activity, not links: one for each person, moment and
    type of interaction, as in the charts of Menichinelli (2017). For example,
    a commit that links a person to three previous ones is one moment. To
    count links, use the rows of the DataFrame given as data.

    With interaction=0 the moments are of who acts, and with interaction=1 of
    who receives. In an undirected network both people receive.

    Without interactions the result is empty. It has no columns, because they
    are the types of interaction.
    """

    # No interactions
    if len(data) == 0:
        times = pd.DatetimeIndex([], dtype="datetime64[us, UTC]")
        if focus.lower() == "user":
            times = pd.MultiIndex.from_arrays(
                [pd.Index([], dtype="str"), times], names=['users', 'time'])
        if structure.lower() == "combined":
            return pd.Series(index=times, dtype="int64")
        return pd.DataFrame(index=times)

    # Define the DataFrame index as time-based
    data.index = data['start']
    # List of types of interaction
    interaction_types = data["type"].value_counts()

    # The column of the people to count: who starts (0) or who receives (1)
    column = "1" if str(interaction) == "1" else "0"
    if column == "1" and "directed" in data:
        # Undirected links reach both people: count them in both directions
        undirected = data[(data["directed"] == False) &  # noqa: E712
                          (data["0"] != data["1"])]
        data = pd.concat([
            data, undirected.rename(columns={"0": "1", "1": "0"})])

    # Users stats
    # Empty dictionary of DataFrames (one for each user)
    users_stats = {}

    # Create a list of users
    users = data[column].value_counts()

    # Add empty DataFrame for each active user
    for i in users.index:
        users_stats[i] = pd.DataFrame(columns=list(interaction_types.index))
    # Fill each Dataframe of active users with zeroes, as the default value
    for i in data.iterrows():
        users_stats[i[1][column]].loc[i[1]["start"]] = [0] * len(list(interaction_types.index))
    # Add a 1 to each timed interaction
    for i in data.iterrows():
        users_stats[i[1][column]].loc[i[1]["start"], i[1]["type"]] = 1

    # Global stats
    data_list = []
    index_list = []
    for i in users_stats:
        users_stats[i].index = pd.to_datetime(users_stats[i].index)
        data_list.append(users_stats[i])
        index_list.append(i)
    global_stats = pd.concat(data_list)
    global_stats.index = pd.to_datetime(global_stats.index)

    # Merge interactions if required by the user
    if structure.lower() == "combined":
        global_stats = global_stats.sum(axis=1)
        data_list = [each.sum(axis=1) for each in data_list]

    # Transform users_stats into a multi index DataFrame
    users_stats = pd.concat(data_list, keys=index_list)
    users_stats.index.names = ['users', 'time']

    # Final output
    if focus.lower() == "global":
        return global_stats
    elif focus.lower() == "user":
        return users_stats
    else:
        return global_stats


def type_stats(data, focus):
    """
    Return the totals of a result of time_analysis: one for each type of
    interaction, or only one number if they are combined.

    With focus="user", return a dict with the totals of each user. The data
    must be a result of time_analysis with focus="user".
    """

    if focus.lower() == "global":
        return data.sum(axis=0)
    elif focus.lower() == "user":
        users = data.index.get_level_values("users").unique()
        return {user: data.loc[user].sum(axis=0) for user in users}
    else:
        return data.sum(axis=0)


if __name__ == "__main__":
    pass
