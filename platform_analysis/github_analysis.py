# -*- encoding: utf-8 -*-
#
# Social Network Analysis of Git, Hg, SVN, GitHub, BitBucket repositories
#
# Author: Massimo Menichinelli
# Homepage: http://www.openp2pdesign.org
# License: LGPL-3.0-only
#

import re

from github import (
    Auth, Github, GithubException, RateLimitExceededException)

import networkx as nx
from . import git
import datetime
import warnings


# Global variables
# Edge counting
edge_key = 0
# The main graph
global_graph = nx.MultiDiGraph()
# Log in to GitHub
github_login = Github()


# The kinds of accounts on GitHub
KINDS = {"User": "person", "Bot": "bot", "Organization": "organization"}


# What could not be read: for each kind of thing, which ones
not_read = {}


def could_not_read(what, which):
    """
    Remember something that could not be read, without stopping the analysis.
    """

    not_read.setdefault(what, set()).add(str(which))


def describe_not_read():
    """
    Say what could not be read since the start of the last analysis. Things
    are listed by name, but only counted if they belong to deleted accounts.
    """

    return ["%s: %s" % (
        what, len(which) if "deleted" in what or len(which) > 10
        else ", ".join(sorted(which))) for what, which in not_read.items()]


def username(user, what, which):
    """
    The username of an account, or "None" if the account was deleted. GitHub
    gives nothing for these accounts, or the account "ghost" for all of them:
    it is not one person, so it cannot be in the network.
    """

    if user is None or user.login == "ghost":
        could_not_read(what + " by a deleted account", which)
        return "None"
    return user.login


def check_none(value_to_check):
    """
    Helper function that checks for None values from the GitHub APIs.
    """

    return value_to_check if value_to_check is not None else "None"


def remove_code_and_quotes(text):
    """
    Remove from a Markdown text what its author did not write as a message:
    blocks of code, inline code, quoted lines (starting with ">") and hidden
    HTML comments (<!-- -->).
    """

    text = text.replace("\r\n", "\n")
    # Mark the comments that are never closed, which go on until the end
    end = text.rfind("-->") + 1
    text = text[:end] + text[end:].replace("<!--", "\x01")
    # What comes first wins: "<!--" in a code is not a comment, and "`" in a
    # comment is not code. Inline code is only skipped here, see below
    text = re.sub(
        # Blocks between ``` or ~~~, up to the end of the text if never closed
        r"^[ \t]*(?P<fence>`{3,}|~{3,})[^`\n]*\n.*?"
        r"(?:^[ \t]*(?P=fence)[`~]*[ \t]*$|\Z)|"
        r"(?P<inline>(?<!`)(?P<ticks>`+)(?!`)(?:(?!\n\n).)+?"
        r"(?<!`)(?P=ticks)(?!`))|"
        # Hidden HTML comments
        r"<!--(?:-?>|.*?-->)|^ {0,3}\x01.*\Z",
        lambda found: found.group() if found.group("inline") else " ",
        text, flags=re.MULTILINE | re.DOTALL)

    lines = []
    in_list = False
    in_code = False
    after_blank = True
    for line in text.split("\n"):
        if line.strip() == "":
            after_blank = True
            lines.append("")
            continue
        # Blocks of code can also be indented after an empty line, but in a
        # list the indentation only continues the same item
        indented = re.match(r" {4}| {0,3}\t", line) is not None
        in_code = indented and not in_list and (after_blank or in_code)
        if not indented:
            if re.match(r" {0,3}([-*+]|\d+[.)])\s", line):
                in_list = True
            elif after_blank and not line.startswith(" "):
                in_list = False
        after_blank = False
        if not in_code and not line.lstrip().startswith(">"):
            lines.append(line)
    text = "\n".join(lines)

    # Inline code: the same number of ` on both sides, in one paragraph
    return re.sub(
        r"(?<!`)(`+)(?!`)(?:(?!\n\n).)+?(?<!`)\1(?!`)", " ", text,
        flags=re.DOTALL)


def find_mentions(text):
    """
    Return the list of GitHub usernames mentioned with @username in a text.

    A username has letters, digits and single hyphens, up to 39 characters.
    E-mail and web addresses, code, quoted lines, teams (@org/team) and
    packages (@types/node) are not mentions of people.
    """

    text = remove_code_and_quotes(text)
    # Web addresses, with or without http://
    text = re.sub(
        r"(?:\b[a-z][a-z0-9+.-]{0,30}://|\bwww\.|"
        r"(?<![\w@.-])(?:[a-z0-9-]+\.)+[a-z]{2,}/)"
        r"(?:\([^\s()<>]*\)|[^\s()<>])*",
        " ", text, flags=re.IGNORECASE)
    # Underscores used for _emphasis_
    text = re.sub(r"(?<!\w)_+(?=@)", " ", text)

    # Before a mention there is no word (e-mail addresses); after it there is
    # no other word, address, domain, team or package
    words = re.findall(
        r"(?<![\w@+%])@([A-Za-z0-9-]+)(?![A-Za-z0-9-]|_*[^\W_]|@|\.\w|/\w)", text)
    # Final hyphens are punctuation
    words = [word.rstrip("-") for word in words]
    return [word for word in words if len(word) <= 39 and
            re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", word)]


def github_login(username, token):
    """
    Login on GitHub in order to retrieve a dict of repositories
    for a given username. Get the GitHub token from https://github.com/settings/tokens
    """

    # Log in to GitHub
    global github_login
    github_login = Github(auth=Auth.Token(token))

    results = {}

    # Load the repositories of the username
    for k, repo in enumerate(github_login.get_user(username).get_repos()):
        results[k] = {"name": repo.name, "data": repo}

    return results


def join_mentioned_names(graph):
    """
    Join a person known only from mentions, for example as @bob, with the
    same person found later in the project as Bob.
    """

    def only_mentioned(name):
        links = [d.get("type") for u, v, d in graph.in_edges(name, data=True)]
        return (graph.out_degree(name) == 0 and len(links) > 0 and
                set(links) == {"comment mention"})

    mentioned = {name for name in graph if only_mentioned(name)}
    found = {str(name).lower(): name for name in graph
             if name not in mentioned}
    names = {name: found[name.lower()] for name in mentioned
             if name.lower() in found}
    nx.relabel_nodes(graph, names, copy=False)


def clean_graph(graph):
    """
    Check the missing attributes of every node, and add a "No" when it is not
    present. With this you can, for example, use the attribute for graph
    partitioning in Gephi
    """

    join_mentioned_names(graph)

    for i in graph.nodes():
        graph.nodes[i]["Label"] = str(i)
        if "kind" not in graph.nodes[i]:
            # A name from git without an account, or only from a mention
            graph.nodes[i]["kind"] = (
                "bot" if str(i).endswith("[bot]") else "unknown")
        if "owner" not in graph.nodes[i]:
            graph.nodes[i]["owner"] = "No"
        if "committer" not in graph.nodes[i]:
            graph.nodes[i]["committer"] = "No"
        if "forker" not in graph.nodes[i]:
            graph.nodes[i]["forker"] = "No"
        if "stargazer" not in graph.nodes[i]:
            graph.nodes[i]["stargazer"] = "No"
        if "contributor" not in graph.nodes[i]:
            graph.nodes[i]["contributor"] = "No"
        if "collaborator" not in graph.nodes[i]:
            graph.nodes[i]["collaborator"] = "No"
        if "watcher" not in graph.nodes[i]:
            graph.nodes[i]["watcher"] = "No"
        if "subscriber" not in graph.nodes[i]:
            graph.nodes[i]["subscriber"] = "No"
        if "issue creator" not in graph.nodes[i]:
            graph.nodes[i]["issue creator"] = "No"
        if "issue commenter" not in graph.nodes[i]:
            graph.nodes[i]["issue commenter"] = "No"
        if "pull request assignee" not in graph.nodes[i]:
            graph.nodes[i]["pull request assignee"] = "No"
        if "issue assignee" not in graph.nodes[i]:
            graph.nodes[i]["issue assignee"] = "No"
        if "email" not in graph.nodes[i]:
            graph.nodes[i]["email"] = "None"
        if "avatar_url" not in graph.nodes[i]:
            graph.nodes[i]["avatar_url"] = "None"

    # Fix None nodes and attributes
    for v in list(graph.nodes(data=True)):
        for attrib in v[1]:
            # Convert nonetype values to string "None"
            if v[1][attrib] is None:
                graph.nodes[v[0]][attrib] = "None"
        # Remove any None node
        if v[0] == "None" or v[0] is None:
            graph.remove_node(v[0])

    return graph


def github_analysis(repository, username, userlogin, token, path, graph=None):
    """
    Analyse a specific repository. Get the GitHub token from https://github.com/settings/tokens

    Each analysis starts with an empty network. To join several repositories
    in one network, give the same graph to each analysis.

    To keep the data, or to analyse it more than once, see github_data.
    """

    # Log in to GitHub
    global github_login
    github_login = Github(auth=Auth.Login(userlogin, token))
    repository_object = github_login.get_user(username).get_repo(repository)

    # Graph creation
    global global_graph
    global_graph = nx.MultiDiGraph() if graph is None else graph
    not_read.clear()
    repo_analysis(repository=repository_object, path=path, graph=global_graph)
    fork_analysis(repository=repository_object, graph=global_graph)
    pull_requests_analysis(repository=repository_object, graph=global_graph)
    clean_graph(graph=global_graph)
    if not_read:
        warnings.warn("%s was read, except: %s" % (
            repository_object.full_name, "; ".join(describe_not_read())),
            stacklevel=2)

    return global_graph


def fork_analysis(repository, graph):
    """
    Analyse the forks of a repository.
    """

    # Global variable
    global edge_key

    # Local graph variable
    local_graph = nx.MultiDiGraph()

    forks_found = repository.get_forks()

    for f, i in enumerate(forks_found):
        if username(i.owner, "fork", i.full_name) != "None" and \
                repository.owner is not None:
            # Add edge from the forker to the owner
            if i.owner.login not in graph.nodes():
                get_users(
                    element=i.owner, user_type="forker", graph=graph)
                get_users(
                    element=i.owner,
                    user_type="forker",
                    graph=local_graph)
            edge_key += 1
            graph.add_edge(
                i.owner.login,
                repository.owner.login,
                key=edge_key,
                node=f,
                msg=i.full_name,
                type="fork",
                start=i.created_at,
                endopen=datetime.datetime.now().year)
            local_graph.add_edge(
                i.owner.login,
                repository.owner.login,
                key=edge_key,
                node=f,
                msg=i.full_name,
                type="fork",
                start=i.created_at,
                endopen=datetime.datetime.now().year)

    return local_graph


def pull_requests_analysis(repository, graph):
    """
    Analyse the discussion of pull requests of a repository.
    """

    # Global variable
    global edge_key

    # Local graph variable
    local_graph = nx.MultiDiGraph()

    # Check both open and closed pull requests
    # Open pull requests are not merged
    pull_request_states = ["closed", "open"]

    for state in pull_request_states:
        pulls = repository.get_pulls(state=state)
        for f, i in enumerate(pulls):
            if i.is_merged() is True:
            # if state == "closed":
                # Add edge from who merged the pull request to who did it
                merger = username(i.merged_by, "merge", i.id)
                author = username(i.user, "pull request", i.id)
                if merger != "None" and author != "None":
                    if i.merged_by.login not in graph.nodes():
                        get_users(
                            element=i.merged_by,
                            user_type="forker",
                            graph=graph)
                        get_users(
                            element=i.merged_by,
                            user_type="forker",
                            graph=local_graph)
                    if i.user.login not in graph.nodes():
                        get_users(
                            element=i.user, user_type="forker", graph=graph)
                        get_users(
                            element=i.user,
                            user_type="forker",
                            graph=local_graph)
                    edge_key += 1
                    graph.add_edge(
                        i.merged_by.login,
                        i.user.login,
                        key=edge_key,
                        node=i.merge_commit_sha,
                        msg=i.title,
                        type="merged pull request",
                        start=i.merged_at,
                        endopen=datetime.datetime.now().year)
                    local_graph.add_edge(
                        i.merged_by.login,
                        i.user.login,
                        key=edge_key,
                        node=i.merge_commit_sha,
                        msg=i.title,
                        type="merged pull request",
                        start=i.merged_at,
                        endopen=datetime.datetime.now().year)

            # Add edge from who did the pull requests to the repo owner
            if repository.owner is not None and username(
                    i.user, "pull request", i.id) != "None":
                if repository.owner.login not in graph.nodes():
                    get_users(
                        element=repository.owner,
                        user_type="created a pull request",
                        graph=graph)
                    get_users(
                        element=repository.owner,
                        user_type="created a pull request",
                        graph=local_graph)
                edge_key += 1
                graph.add_edge(
                    i.user.login,
                    repository.owner.login,
                    key=edge_key,
                    node=i.id,
                    msg=i.title,
                    type="created a pull request",
                    start=i.created_at,
                    endopen=datetime.datetime.now().year)
                local_graph.add_edge(
                    i.user.login,
                    repository.owner.login,
                    key=edge_key,
                    node=i.id,
                    msg=i.title,
                    type="created a pull request",
                    start=i.created_at,
                    endopen=datetime.datetime.now().year)

            # Add edge from owner to assignee
            if i.assignee is not None and i.assignee.login != "ghost":
                get_users(
                    element=i.assignee,
                    user_type="pull request assignee",
                    graph=graph)
                get_users(
                    element=i.assignee,
                    user_type="pull request assignee",
                    graph=local_graph)
                edge_key += 1
                graph.add_edge(
                    repository.owner.login,
                    i.assignee.login,
                    key=edge_key,
                    node=i.id,
                    msg=i.title,
                    type="pull request assignee",
                    start=i.created_at,
                    endopen=datetime.datetime.now().year)

            # Comments
            # for j in i.get_comments():
            #     print(j)
            # for j in i.get_review_comments():
            #     print(j)
            # for j in i.get_issue_comments():
            #     print(j)

            # Check the comments in the pull request
            pull_request_comments = []

            comments = i.get_comments()

            for j in comments:
                comment = {'@node': j.id,
                           'date': j.created_at,
                           'msg': j.body,
                           'author': {'#text': username(
                                          j.user, "pull request comment",
                                          j.id),
                                      '@email': 'None'}}
                get_users(
                    element=j.user,
                    user_type="pull request commenter",
                    graph=graph)
                pull_request_comments.append(comment)

            comments_analysis(
                pull_request_comments,
                graph,
                comment_type="pull request comment")
            comments_analysis(
                pull_request_comments,
                local_graph,
                comment_type="pull request comment")

    return local_graph


def issue_analysis(issue, graph):
    """
    Analyse the discussion of a single issue.
    """

    # Global variable
    global edge_key

    # Local graph variable
    local_graph = nx.MultiDiGraph()

    if issue.user is not None:
        # Issue creator
        get_users(element=issue.user, user_type="issue creator", graph=graph)
    creator = username(issue.user, "issue", issue.id)

    # Issue assignee
    if issue.assignees:
        # As before, only the first one counts if there are many
        assignee = issue.assignees[0]
        edge_key += 1
        get_users(
            element=assignee, user_type="issue assignee", graph=graph)
        for each_graph in (graph, local_graph):
            if creator == "None" or assignee.login == "ghost":
                continue
            each_graph.add_edge(
                creator,
                assignee.login,
                key=edge_key,
                node=issue.id,
                msg=issue.title,
                type="issue assignation",
                start=issue.created_at,
                endopen=datetime.datetime.now().year)

    # Check the comments in the issue
    issues_comments = []
    first_issue_comment = {
        '@node': issue.id,
        'date': issue.created_at,
        # Who opens the issue writes both its title and its body
        'msg': issue.title + "\n\n" + (issue.body or ""),
        'author': {'#text': creator, '@email': 'None'}}
    issues_comments.append(first_issue_comment)
    icomments = issue.get_comments()
    for j, f in enumerate(icomments):
        comment = {'@node': f.id,
                   'date': f.created_at,
                   'msg': f.body or "",
                   'author': {'#text': username(
                                  f.user, "issue comment", f.id),
                              '@email': 'None'}}
        get_users(element=f.user, user_type="issue commenter", graph=graph)
        issues_comments.append(comment)

    comments_analysis(
        issues_comments,
        graph,
        comment_type="issue comment")
    comments_analysis(
        issues_comments,
        local_graph,
        comment_type="issue comment")

    return local_graph


def comments_analysis(discussion, graph, comment_type):
    """
    Analyse the discussion of a GitHub discussion.
    Add edges to the graph and return a graph of the specified discussion.
    """

    # Global variable
    global edge_key

    # Local graph variable
    local_graph = nx.MultiDiGraph()

    # Usernames are the same in upper and lower case: in mentions, use the
    # name of who writes in this discussion or of who is already in the graph
    known_names = {}
    for name in [f["author"]["#text"] for f in discussion] + list(graph):
        if name == "None":
            continue
        known_names.setdefault(str(name).lower(), name)

    # Check all the comments in the commit
    for j, f in enumerate(discussion):
        # Deleted accounts could be one person or many: they have no links
        if f["author"]["#text"] == "None":
            continue
        # Add an edge to all the previous participants in the discussion
        for k in discussion[:j]:
            if k["author"]["#text"] == "None":
                continue
            edge_key += 1
            graph.add_edge(
                f["author"]["#text"], k["author"]["#text"], key=edge_key,
                node=f["@node"], type=comment_type, msg=f["msg"],
                start=f["date"], endopen=datetime.datetime.now().year)
            local_graph.add_edge(
                f["author"]["#text"], k["author"]["#text"], key=edge_key,
                type=comment_type, node=f["@node"], date=f["date"],
                start=f["date"], msg=f["msg"],
                endopen=datetime.datetime.now().year)
            # removed msg=f["msg"],

        # Check if there are any username mentions in the body of each
        # comment, and add an edge from its author if there are any
        mentioned = set()
        for word in find_mentions(f["msg"] or ""):
            # Each person counts once in each message
            if word.lower() in mentioned:
                continue
            mentioned.add(word.lower())
            word = known_names.setdefault(word.lower(), word)
            edge_key += 1
            graph.add_edge(
                f["author"]["#text"], word, key=edge_key,
                type="comment mention", start=f["date"],
                endopen=datetime.datetime.now().year)
            local_graph.add_edge(
                f["author"]["#text"], word, key=edge_key,
                type="comment mention", start=f["date"],
                endopen=datetime.datetime.now().year)

    return local_graph


def get_users(element, user_type, graph):
    """
    Add an account to the graph, or mark an account that is already there,
    with the way in which it takes part (user_type). The e-mail address is
    never read.
    """

    if element is None or getattr(element, "login", None) == "ghost":
        return
    if type(element) == str:
        name, avatar_url, kind = element, "None", None
    else:
        name, avatar_url = str(element.login), str(element.avatar_url)
        kind = KINDS.get(getattr(element, "type", None))

    if name not in graph:
        graph.add_node(name, email="None", avatar_url=avatar_url)
    graph.nodes[name][user_type] = "Yes"
    if kind is not None:
        graph.nodes[name]["kind"] = kind


def list_people(repository, kind):
    """
    One of the lists of people of a repository, for example its collaborators.
    Not everybody can read all of them: an empty list does not stop the
    analysis.
    """

    try:
        return list(getattr(repository, "get_" + kind)())
    except RateLimitExceededException:
        raise
    except GithubException as error:
        if error.status not in (403, 404):
            raise
        could_not_read("list of " + kind, repository.full_name)
        return []


def describe_commit(commit):
    """
    A commit as the first message of the discussion about it.
    """

    # Commits without an account only have a name in git
    known = commit.author is not None and commit.author.login != "ghost"
    return {
        "@node": check_none(commit.sha),
        "date": check_none(commit.commit.author.date),
        "msg": check_none(commit.commit.message),
        "author": {"#text": commit.author.login if known else "None",
                   "@email": "None"}}


def other_commit(repository, sha):
    """
    A commit that has comments but is outside the main branch, for example in
    a pull request. GitHub does not keep all of them.
    """

    try:
        return describe_commit(repository.get_commit(sha))
    except RateLimitExceededException:
        raise
    except GithubException as error:
        if error.status not in (404, 409, 422):
            raise
        could_not_read("commit that has comments", sha)
        return None


def repo_analysis(repository, path, graph):
    """
    Analyse a specific GitHub repo.
    """

    # Global variable
    global edge_key

    # Local graph variable
    local_graph = nx.MultiDiGraph()

    # Add the repo owner to the graph
    get_users(element=repository.owner, user_type="owner", graph=graph)
    get_users(element=repository.owner, user_type="owner", graph=local_graph)

    # Add an edge from the owner to the repo, to mark the creation of the repo
    graph.add_node(repository.full_name, kind="repository")
    if repository.created_at is not None:
        edge_key += 1
        graph.add_edge(
            repository.owner.login,
            repository.full_name,
            key=edge_key,
            type="repository creation",
            start=repository.created_at,
            endopen=datetime.datetime.now().year)

    # Add the repo watchers to the graph
    for i in list_people(repository, "stargazers"):
        get_users(element=i, user_type="stargazer", graph=graph)
        get_users(element=i, user_type="stargazer", graph=local_graph)

    # Add the repo collaborators to the graph
    for i in list_people(repository, "collaborators"):
        get_users(element=i, user_type="collaborator", graph=graph)
        get_users(element=i, user_type="collaborator", graph=local_graph)

    # Add the repo contributors to the graph
    for i in list_people(repository, "contributors"):
        get_users(element=i, user_type="contributor", graph=graph)
        get_users(element=i, user_type="contributor", graph=local_graph)

    # Add the repo watchers to the graph
    for i in list_people(repository, "watchers"):
        get_users(element=i, user_type="watcher", graph=graph)
        get_users(element=i, user_type="watcher", graph=local_graph)

    # Add the repo subscribers to the graph
    for i in list_people(repository, "subscribers"):
        get_users(element=i, user_type="subscriber", graph=graph)
        get_users(element=i, user_type="subscriber", graph=local_graph)

    # Analyse issues of the repo
    if repository.has_issues is True:
        prova_issues = repository.get_issues(state="all")
        for i in prova_issues:
            issue_analysis(i, graph)
            issue_analysis(i, local_graph)

    # Analyse the commits of the repo

    # Get the log from GitHub, we want the GitHub username
    commits = [i for i in repository.get_commits() if i is not None]
    github_commits = {i.sha: describe_commit(i) for i in commits}

    # Unfortunately, it's hard to understand the work on files from GitHub
    # And sometimes the same person uses different names on GitHub and git.
    # So we merge the GitHub log with the git log.

    if hasattr(repository, "get_files_log"):
        # A repository saved by github_data already has it
        git_commits = repository.get_files_log()
    else:
        # Get the files log from cloning the repo
        git_commits = git.git_remote_repo_log(
            repository.clone_url, path, log_type="files")

    # Add GitHub user details from the GitHub log to the git log of files
    # By checking the commit sha
    github_files_log = {}
    for k, each_git_file in enumerate(git_commits):
        # Collect the log of the files from git
        github_files_log[each_git_file] = git_commits[each_git_file]

    # Check with the log from GitHub, and add username details from it
    for each_file in github_files_log.values():
        for each_commit in each_file:
            each_commit["author"]["@email"] = "None"
            found = github_commits.get(each_commit["@node"])
            if found is not None and found["author"]["#text"] != "None":
                each_commit["author"]["#text"] = found["author"]["#text"]

    # Update the main graph from the git + GitHub log
    git.git_repo_analysis(github_files_log, graph)
    git.git_repo_analysis(github_files_log, local_graph)
    for i in commits:
        for each_graph in (graph, local_graph):
            if i.author is not None and i.author.login in each_graph:
                get_users(i.author, "committer", each_graph)

    # Get interactions from comments in commits on GitHub
    github_commits_comments = {}
    for i in repository.get_comments():
        if i.commit_id not in github_commits_comments:
            # Add the commit to the comments, it is part of the discussion
            commit = github_commits.get(i.commit_id)
            if commit is None:
                commit = other_commit(repository, i.commit_id)
            github_commits_comments[i.commit_id] = (
                [] if commit is None else [commit])
        github_commits_comments[i.commit_id].append({
            '@node': i.commit_id,
            'date': i.created_at,
            'msg': i.body,
            'author': {'#text': username(
                           i.user, "commit comment",
                           getattr(i, "id", i.created_at)),
                       '@email': 'None'}})

    # Analyse each commit and its comments
    for each_commit in github_commits_comments:
        comments_analysis(
            github_commits_comments[each_commit],
            graph,
            comment_type="commit comment")
        comments_analysis(
            github_commits_comments[each_commit],
            local_graph,
            comment_type="commit comment")

    return local_graph


if __name__ == "__main__":
    pass
