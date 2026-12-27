# -*- encoding: utf-8 -*-
#
# Social Network Analysis of Git, Hg, SVN, GitHub, BitBucket repositories
#
# Author: Massimo Menichinelli
# Homepage: http://www.openp2pdesign.org
# License: LGPL-3.0-only
#

import re
import subprocess
import os
import shutil
from collections import OrderedDict
from dateutil.parser import parse

from . import github_analysis

import networkx as nx
import datetime


def read_git_log(path, *options):
    """
    Read the log of a git repository into a list of commits, newest first.

    The parts of the log are separated by the null character, which git never
    allows in names, messages and files: any other character is safe. With the
    option --name-status, the "paths" of each commit are the files it changed.
    """

    fields = ["%H", "%aD", "%f", "%aN", "%aE", "%cN", "%cE"]
    output = subprocess.check_output(
        ['git', '--literal-pathspecs', '-c', 'log.showRoot=true', 'log', '-z',
         '--no-show-signature', '--no-color', '--encoding=UTF-8',
         '--format=format:commit%x00' + '%x00'.join(fields) + '%x00',
         *options],
        cwd=path)

    commits = []
    parts = iter(output.split(b"\0"))
    for part in parts:
        part = part.strip(b"\n")
        if part == b"commit":
            # A new commit: its fields come next, always in the same number
            node, date, msg, author, author_email, committer, \
                committer_email = [
                    next(parts).decode("utf-8", "replace") for f in fields]
            commits.append({
                "@node": node,
                "date": date,
                "msg": msg,
                "author": {"#text": author, "@email": author_email},
                "committer": {"#text": committer, "@email": committer_email},
                "paths": []})
        elif part != b"":
            # A file: what happened, then its name (or old and new name)
            action = part.decode("ascii")
            names = [next(parts).decode("utf-8", "backslashreplace")
                     for n in range(2 if action[0] in "RC" else 1)]
            commits[-1]["paths"].append((action, *names))

    return commits


def get_commits_log(path):
    """
    Get the history of the commits of a git repository into a dict.
    """

    # Get the log
    all_commits = read_git_log(path, '--name-status', '--no-renames')

    # Describe the files like hg and svn
    for i in all_commits:
        i["paths"] = {
            k: {"@action": action, "#text": name}
            for k, (action, name) in enumerate(i["paths"])}

    # Format the log like hg and svn
    all_commits = {"log": {"logentry": all_commits}}

    # Return the full log with files changed at each commit
    return all_commits


def get_files_log(path, revision="HEAD"):
    """
    Get the history of each edited file in a git repository into a dict.

    A renamed file is one file, with its last name. A copy is a new file, and
    so is a file that takes the name that a renamed file had before.

    The history ends at the revision, for example the id of a commit.
    """

    # Older commits come last, also when branches have been merged
    all_commits = read_git_log(
        path, '--topo-order', '--name-status', '-M', revision)

    # The commits of each file, and its last name
    files = []
    # Which file has, or had, each name. Old names are kept, because the file
    # can still be changed with its old name in another branch
    known = {}
    old_names = set()

    # From the oldest commit to the newest, to follow the names
    for commit in reversed(all_commits):
        paths = commit.pop("paths")
        renamed = {names[1]: known[names[0]] for action, *names in paths
                   if action[0] == "R" and names[0] in known}
        for action, *names in paths:
            name = names[-1]
            if name in renamed:
                known[name] = renamed[name]
                known[name]["name"] = name
                old_names.add(names[0])
                old_names.discard(name)
            elif name not in known or (
                    action[0] in "AC" and name in old_names):
                known[name] = {"name": name, "commits": []}
                files.append(known[name])
                old_names.discard(name)
            known[name]["commits"].append(commit)

    git_all_files_log = {}
    for each_file in files:
        # Two files can have had the same last name, one after the other
        name = each_file["name"]
        number = 2
        while name in git_all_files_log:
            name = each_file["name"] + " (" + str(number) + ")"
            number += 1
        # Newest first, like git log
        git_all_files_log[name] = each_file["commits"][::-1]

    # Format the log like hg and svn
    all_files = {"log": {"logentry": git_all_files_log}}

    # Return the full log with the history of each file
    return all_files


def git_repo_analysis(git_files_log, graph):
    """
    The main function of SNA for a git repo.

    Each commit to a file adds one link to every earlier commit to the same
    file, from the later person to the earlier one. Repeat edits therefore
    give several links between the same people, and links from a person to
    themselves (sna.save_graph can remove them with self_loops=False).
    """

    # For each file, check its history and connect committers based on
    # commit order: connect each committer with the previous ones for the
    # same file (path dependency)
    for k, each_file in enumerate(git_files_log):
        file_history = {}
        for l, each_commit in enumerate(git_files_log[each_file]):
            file_history[l] = {
                "author": each_commit["author"]["#text"],
                "email": each_commit["author"]["@email"],
                "date": each_commit["date"],
                "@node": each_commit["@node"],
                "msg": re.sub(r'-', " ", each_commit["msg"])
            }

        # Sort the commits from the oldest to the newest, comparing real dates
        # and not their text. git log lists the newest commit first: reverse
        # it, so that commits with the same date also stay in order
        sorted_file_history = OrderedDict(
            enumerate(
                sorted(
                    reversed(list(file_history.values())),
                    key=lambda x: parse(x["date"]))))

        # Add an edge from a committer to the previous ones
        # since there are interactions on the same file
        for j in sorted_file_history:

            # Add the committers in case they are not in the graph
            if sorted_file_history[j]["author"] not in graph:
                graph.add_node(
                    sorted_file_history[j]["author"], committer="Yes",
                    email=sorted_file_history[j]["email"])
            else:
                graph.nodes[sorted_file_history[j]["author"]]["committer"] = "Yes"

            # Look for the interactions with all the previous commits
            for t in range(j):
                # From the later committer to the earlier one
                first_actor = sorted_file_history[j]["author"]
                second_actor = sorted_file_history[t]["author"]
                # Add the nodes of the edge
                graph.add_node(first_actor, Label=first_actor)
                graph.add_node(second_actor, Label=second_actor)
                # Add the edge
                github_analysis.edge_key += 1
                graph.add_edge(
                    first_actor,
                    second_actor,
                    key=github_analysis.edge_key,
                    node=sorted_file_history[j]["@node"], type="commit",
                    msg=re.sub(r'-', " ", sorted_file_history[j]["msg"]),
                    start=parse(sorted_file_history[j]["date"]),
                    endopen=datetime.datetime.now().year)

    return graph


def git_remote_repo_log(url, path, log_type):
    """
    Clone, retrieve the log of (and then remove the local copy) a remote git repository.
    """

    # If we are on Linux or Mac
    if os.name == "posix":
        tmp_dir = "git.py.tmp"
        where = path + "/" + tmp_dir

        # Remove the temporary directory if it exists
        if os.path.isdir(where):
            try:
                shutil.rmtree(where)
            except subprocess.CalledProcessError as e:
                return e.returncode

        # Git clone to the temporary directory
        try:
            subprocess.check_output(["git", "clone", url, where], cwd=path)
        except subprocess.CalledProcessError as e:
            return e.returncode

        # Load the log output
        if log_type.lower() == "files" or log_type.lower() == "file":
            git_log = get_files_log(where)["log"]["logentry"]
        else:
            git_log = get_commits_log(where)["log"]["logentry"]

        # Remove the temporary directory if it exists
        if os.path.isdir(where):
            try:
                shutil.rmtree(where)
            except subprocess.CalledProcessError as e:
                return e.returncode

    return git_log


def git_remote_repo_analysis(url, path, graph):
    """
    Clone, analyse (and then remove the local copy) a remote git repository.
    """

    # If we are on Linux or Mac
    if os.name == "posix":
        tmp_dir = "git.py.tmp"
        where = path + "/" + tmp_dir

        # Remove the temporary directory if it exists
        if os.path.isdir(where):
            try:
                shutil.rmtree(where)
            except subprocess.CalledProcessError as e:
                return e.returncode

        # Git clone to the temporary directory
        try:
            subprocess.check_output(["git", "clone", url, where], cwd=path)
        except subprocess.CalledProcessError as e:
            return e.returncode

        # Load the log output for each file
        git_files_log = get_files_log(where)["log"]["logentry"]

        # Analyse the repo
        git_repo_analysis(git_files_log=git_files_log, graph=graph)

        # Remove the temporary directory if it exists
        if os.path.isdir(where):
            try:
                shutil.rmtree(where)
            except subprocess.CalledProcessError as e:
                return e.returncode

    return graph


def git_local_repo_analysis(path, graph):
    """
    Analyse a local git repository.
    """

    # If we are on Linux or Mac
    if os.name == "posix":

        # Load the log output for each file
        git_files_log = get_files_log(path)["log"]["logentry"]

        # Analyse the repo
        git_repo_analysis(git_files_log=git_files_log, graph=graph)

    return graph


if __name__ == "__main__":
    pass
