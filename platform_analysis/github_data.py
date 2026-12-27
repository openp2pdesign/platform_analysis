# -*- encoding: utf-8 -*-
#
# Read a GitHub repository into one file, and count its interactions from the
# file, without internet
#
# Author: Massimo Menichinelli
# Homepage: http://www.openp2pdesign.org
# License: LGPL-3.0-only
#

import datetime
import json
import os
import re
import subprocess
import tempfile
import time
import warnings
from types import SimpleNamespace

import networkx as nx
from dateutil.parser import parse
from github import (
    Auth, Github, GithubException, RateLimitExceededException,
    UnknownObjectException)

from . import actions, git, github_analysis

FORMAT = "platform-analysis-github"
VERSION = "0.1"
# While reading, the file is saved at most once in this time
SAVE_SECONDS = 10
# The answers of GitHub for what is not there, or that we are not allowed to
# read: 409 is an empty repository, 410 a repository without issues
NOT_AVAILABLE = (403, 404, 409, 410, 451)


# E-mail addresses

def remove_emails(text):
    """
    Remove the e-mail addresses from a text. The mentions of people (@bob)
    stay as they are.
    """

    return re.sub(
        r"(?<![\w.+%@-])[\w.+%-]+@(?:[\w-]+\.)+[A-Za-z]{2,}(?![\w-])",
        "e-mail-removed", text or "")


def names_without_emails(names):
    """
    Some people have an e-mail address as their name in git. Give each of them
    a different name, so that they stay different people.
    """

    result = {}
    number = 0
    for name in names:
        if name in result:
            continue
        result[name] = name
        if "@" in name and remove_emails(name) != name:
            number += 1
            result[name] = "Person %d without a name" % number
    return result


# Reading

def read_repository(name, filename, token=None, per_page=100):
    """
    Read a GitHub repository, for example "owner/repository", and save it in
    one JSON file: commits, issues, pull requests, comments, forks, and the
    accounts with their type. It only reads from GitHub. Returns the data.

    The token is taken from the environment variable GITHUB_TOKEN, if it is
    not given. It is not saved, and neither are e-mail addresses.

    If the reading stops, for example because the connection drops, call this
    function again with the same file: it continues where it stopped. A file
    that is finished is not read again: use another file for newer data.

    When GitHub asks to wait, PyGithub waits. It can take up to one hour.
    """

    data = new_data(name)
    if os.path.exists(filename):
        data = open_file(filename)
        if data["requested"].lower() != name.lower():
            raise ValueError("%s has the data of %s, not of %s" % (
                filename, data["requested"], name))
        if data["complete"]:
            return data

    token = token or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise ValueError("Reading from GitHub needs a token: put it in the "
                         "environment variable GITHUB_TOKEN")

    connection = Github(auth=Auth.Token(token), per_page=per_page)
    reader = Reader(data, filename, connection)
    try:
        reader.read()
    except BaseException as error:
        error.add_note("What was read is in %s. Call read_repository again "
                       "to continue." % filename)
        raise
    finally:
        reader.save()
        connection.close()

    if data["notRead"]:
        warnings.warn("%s was read, except: %s" % (
            name, "; ".join(data["notRead"])), stacklevel=2)
    return data


def new_data(name):
    """
    The content of the file before reading.
    """

    data = {
        "format": FORMAT, "formatVersion": VERSION, "requested": name,
        "startedAt": now(), "finishedAt": None, "complete": False,
        # For each list, the next page to read, or "done"
        "progress": {}, "notRead": [], "repository": None, "accounts": {}}
    for key in ("commits", "otherCommits", "issues", "issueComments", "pulls",
                "pullComments", "commitComments", "forks", "stargazers",
                "contributors", "collaborators", "subscribers"):
        data[key] = []
    data["history"] = {"commits": {}, "files": {}}
    return data


def open_file(filename):
    """
    Open a file of read_repository, finished or not.
    """

    with open(filename, encoding="utf-8") as f:
        try:
            data = json.load(f)
        except ValueError as error:
            raise ValueError(
                "%s is not a JSON file: %s" % (filename, error)) from error
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError("%s: the format is not %s" % (filename, FORMAT))
    if data.get("formatVersion") != VERSION:
        raise ValueError(
            "%s: this version of platform_analysis reads version %s of the "
            "format, but the file has version %r" % (
                filename, VERSION, data.get("formatVersion")))
    return data


def load_repository(filename):
    """
    Load a finished file of read_repository, without internet.
    """

    data = open_file(filename)
    check_complete(data)
    return data


def check_complete(data):
    if not data["complete"]:
        raise ValueError("The reading of %s is not finished: call "
                         "read_repository again" % data["requested"])


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def date_text(date):
    return None if date is None else date.isoformat()


def last_number(address):
    """The number at the end of the address of an issue or pull request."""
    return int(address.rsplit("/", 1)[1])


class Reader:
    """
    Reads what is missing in the data of a repository.
    """

    def __init__(self, data, filename, connection):
        self.data = data
        self.filename = filename
        self.connection = connection
        self.saved_at = time.monotonic()

    def save(self):
        """Save in a new file first: a half-written file never stays."""
        folder = os.path.dirname(os.path.abspath(self.filename))
        os.makedirs(folder, exist_ok=True)
        part = self.filename + ".part"
        with open(part, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
        os.replace(part, self.filename)
        self.saved_at = time.monotonic()

    def save_sometimes(self):
        if time.monotonic() - self.saved_at > SAVE_SECONDS:
            self.save()

    def read(self):
        data = self.data
        repository = self.connection.get_repo(data["requested"])
        if data["repository"] is None:
            self.read_description(repository)
        head = data["repository"]["head"]

        oldest_first = {"sort": "created", "direction": "asc"}
        if head is not None:
            self.read_list("commits", lambda: repository.get_commits(
                sha=head), self.commit, "sha")
            self.read_history(repository, head)
        self.read_list("commitComments", repository.get_comments,
                       self.commit_comment)
        self.read_other_commits(repository)
        self.read_list("issues", lambda: repository.get_issues(
            state="all", **oldest_first), self.issue)
        # These are also the general comments of the pull requests
        self.read_list("issueComments", lambda: repository.get_issues_comments(
            **oldest_first), lambda i: self.comment(i, i.issue_url))
        self.read_list("pulls", lambda: repository.get_pulls(
            state="all", **oldest_first), self.pull)
        self.read_list("pullComments", lambda: repository.get_pulls_comments(
            **oldest_first), lambda i: self.comment(i, i.pull_request_url))
        self.read_list("forks", repository.get_forks, self.fork)
        self.read_list("stargazers", repository.get_stargazers_with_dates,
                       self.stargazer, None)
        for key in ("contributors", "collaborators", "subscribers"):
            self.read_list(key, getattr(repository, "get_" + key),
                           self.account, None)

        data["complete"] = True
        data["finishedAt"] = now()

    def read_description(self, repository):
        try:
            # Everything is read up to this commit, also if there are new ones
            head = repository.get_branch(repository.default_branch).commit.sha
        except RateLimitExceededException:
            raise
        except GithubException as error:
            if error.status not in NOT_AVAILABLE:
                raise
            head = None
            self.not_read("commits", error)
        self.data["repository"] = {
            "fullName": repository.full_name,
            "owner": self.account(repository.owner),
            "createdAt": date_text(repository.created_at),
            "hasIssues": repository.has_issues, "head": head}

    def not_read(self, what, error):
        self.data["notRead"].append("%s (%d)" % (what, error.status))

    def read_list(self, key, get, describe, identity="id"):
        """
        Read a list page by page. What is already in the data is skipped: the
        same thing can be in two pages, if there are new ones meanwhile.
        """

        found, progress = self.data[key], self.data["progress"]
        page = progress.get(key, 0)
        if page == "done":
            return
        # Accounts are only a name, or a name and a date
        seen = {each[identity] for each in found} if identity else set()
        pages = get()
        while True:
            try:
                elements = list(pages.get_page(page))
            except RateLimitExceededException:
                raise
            except GithubException as error:
                if error.status not in NOT_AVAILABLE:
                    raise
                self.not_read(key, error)
                break
            if not elements:
                break
            for element in elements:
                if identity and getattr(element, identity) in seen:
                    continue
                described = describe(element)
                if described is not None and (
                        identity or described not in found):
                    found.append(described)
            page += 1
            progress[key] = page
            self.save_sometimes()
        progress[key] = "done"

    def read_history(self, repository, head):
        """
        Read which files each commit changed. GitHub gives it only with one
        request for each commit, and git with one for all of them.
        """

        if self.data["progress"].get("history") == "done":
            return
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(
                ["git", "clone", "--quiet", "--bare", repository.clone_url,
                 "copy"], cwd=folder, capture_output=True, text=True,
                # An error, and not a question, if git needs a password
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
            if result.returncode != 0:
                raise RuntimeError("git could not copy the repository: " +
                                   result.stderr.strip())
            log = git.get_files_log(os.path.join(folder, "copy"), head)
        self.data["history"] = self.history(log["log"]["logentry"])
        self.data["progress"]["history"] = "done"
        self.save_sometimes()

    def history(self, log):
        messages = {each["sha"]: each["message"].split("\n")[0]
                    for each in self.data["commits"]}
        history = {"commits": {}, "files": {}}
        names = names_without_emails(sorted({
            commit["author"]["#text"]
            for commits in log.values() for commit in commits}))
        for name, commits in log.items():
            name = remove_emails(name)
            while name in history["files"]:
                name += " (another)"
            history["files"][name] = [commit["@node"] for commit in commits]
            for commit in commits:
                message = commit["msg"]
                # git writes the addresses in another way, without the @
                if "e-mail-removed" in messages.get(commit["@node"], ""):
                    message = messages[commit["@node"]]
                history["commits"][commit["@node"]] = {
                    "name": names[commit["author"]["#text"]],
                    "date": parse(commit["date"]).isoformat(),
                    "message": message}
        return history

    def read_other_commits(self, repository):
        """
        Read the commits that have comments but are not in the main branch.
        """

        data = self.data
        if data["progress"].get("otherCommits") == "done":
            return
        known = {each["sha"] for each in data["commits"]}
        known.update(each["sha"] for each in data["otherCommits"])
        # Those already looked for, if the reading stopped here
        tried = data["progress"].setdefault("otherCommits", [])
        for comment in data["commitComments"]:
            sha = comment["commit"]
            if sha in known or sha in tried:
                continue
            try:
                commit = self.commit(repository.get_commit(sha))
                data["otherCommits"].append(commit)
            except RateLimitExceededException:
                raise
            except GithubException as error:
                if error.status not in NOT_AVAILABLE + (422,):
                    raise
                self.not_read("commit " + sha, error)
            tried.append(sha)
        data["progress"]["otherCommits"] = "done"

    # What is saved of each thing

    def account(self, user):
        """
        The username, or None for deleted accounts. "ghost" is the account
        that GitHub shows in place of all of them.
        """
        if user is None or user.login == "ghost":
            return None
        self.data["accounts"][user.login] = {
            "type": user.type, "avatar": user.avatar_url}
        return user.login

    def commit(self, i):
        return {"sha": i.sha, "user": self.account(i.author),
                "date": date_text(i.commit.author.date),
                "message": remove_emails(i.commit.message)}

    def commit_comment(self, i):
        return {"id": i.id, "commit": i.commit_id,
                "user": self.account(i.user), "body": remove_emails(i.body),
                "createdAt": date_text(i.created_at)}

    def comment(self, i, address):
        return {"id": i.id, "number": last_number(address),
                "user": self.account(i.user), "body": remove_emails(i.body),
                "createdAt": date_text(i.created_at)}

    def issue(self, i):
        return {"id": i.id, "number": i.number, "user": self.account(i.user),
                "title": remove_emails(i.title), "body": remove_emails(i.body),
                "createdAt": date_text(i.created_at),
                "assignees": [self.account(user) for user in i.assignees],
                # i.pull_request would be one more request for each issue
                "isPullRequest": "/pull/" in i.html_url}

    def pull(self, i):
        merged_by = None
        if i.merged_at is not None:
            # This is one more request, only for the merged ones
            try:
                merged_by = self.account(i.merged_by)
            except RateLimitExceededException:
                raise
            except GithubException as error:
                if error.status not in NOT_AVAILABLE:
                    raise
                self.not_read(
                    "who merged the pull request %d" % i.number, error)
        return {"id": i.id, "number": i.number, "user": self.account(i.user),
                "title": remove_emails(i.title),
                "createdAt": date_text(i.created_at),
                "assignees": [self.account(user) for user in i.assignees],
                "mergedAt": date_text(i.merged_at),
                "mergedBy": merged_by,
                "mergeCommit": i.merge_commit_sha}

    def fork(self, i):
        return {"id": i.id, "name": i.full_name,
                "owner": self.account(i.owner),
                "createdAt": date_text(i.created_at)}

    def stargazer(self, i):
        user = self.account(i.user)
        return user and {"user": user, "date": date_text(i.starred_at)}


# Counting

def repository_network(data, until=None, graph=None):
    """
    The network of a repository, from the data of read_repository or
    load_repository. It follows the same rules as github_analysis, because it
    uses the same functions, and it needs no internet.

    With until, count only what happened until a date, for example
    "2016-12-22": the whole day counts, in UTC. A date with a time is also
    accepted. See the documentation for what GitHub gives only as it is today.

    Each network starts empty. To join several repositories in one network,
    give the same graph each time.
    """

    check_complete(data)
    graph = nx.MultiDiGraph() if graph is None else graph
    already_there = set(graph)
    repository = SavedRepository(data, last_moment(until))

    github_analysis.not_read.clear()
    # The files are in the data: there is no folder to use for git
    github_analysis.repo_analysis(repository, None, graph)
    github_analysis.fork_analysis(repository, graph)
    github_analysis.pull_requests_analysis(repository, graph)
    if until is not None:
        remove_undated(graph, already_there)
    github_analysis.clean_graph(graph)

    # The commits that were not found are already in the data
    github_analysis.not_read.pop("commit that has comments", None)
    missing = data["notRead"] + github_analysis.describe_not_read()
    if missing:
        warnings.warn("The network of %s does not have: %s" % (
            data["requested"], "; ".join(missing)), stacklevel=2)
    return graph


def discussions_network(data, non_humans=False, each_earlier=False,
                        since=None, until=None):
    """
    Who took part in the same discussions of issues and pull requests, from
    the data of read_repository or load_repository. It is the network
    "took_part" of actions.people_network, with the same options, so it can be
    compared with the one of another platform. Who opens an issue or a pull
    request writes its first message.

    It has only the general discussions: the comments on commits and on the
    code of pull requests are only in repository_network. Bots and
    organizations are there only with non_humans=True.
    """

    check_complete(data)
    messages = discussion_messages(data)
    graph = actions.people_network(
        {"source": "GitHub", "actions": messages}, non_humans=non_humans,
        network="took_part", each_earlier=each_earlier, since=since,
        until=until)

    missing = [each for each in data["notRead"]
               if each.startswith(("issues ", "issueComments "))]
    first, last = actions.period(since, until)
    deleted = sum(message["actor"]["id"] is None and
                  first <= message["date"] <= last for message in messages)
    if deleted:
        missing.append("messages by deleted accounts: %d" % deleted)
    if missing:
        warnings.warn("The discussions of %s do not have: %s" % (
            data["requested"], "; ".join(missing)), stacklevel=2)
    return graph


def discussion_messages(data):
    """
    The messages of issues and pull requests, as a list of actions like the
    one of actions.read_openmeta_actions. In each discussion, the oldest is
    first.
    """

    comments = {}
    for each in sorted(data["issueComments"], key=lambda each: (
            datetime.datetime.fromisoformat(each["createdAt"]), each["id"])):
        comments.setdefault(each["number"], []).append(each)

    found = []
    # As in repository_network, nothing counts if the issues are switched off
    for issue in data["issues"] if data["repository"]["hasIssues"] else []:
        written = [("issue", issue)] + [
            ("comment", each) for each in comments.get(issue["number"], [])]
        for what, message in written:
            name = message["user"]
            # Nobody knows who a deleted account was
            kind = "person" if name is None else github_analysis.KINDS.get(
                data["accounts"][name]["type"], "person")
            found.append({
                "id": "%s:%d" % (what, message["id"]),
                "date": datetime.datetime.fromisoformat(message["createdAt"]),
                "actor": {"kind": kind, "id": name}, "verb": "commented",
                "object": {"kind": "discussion", "id": str(issue["number"])},
                "about": None, "replyTo": None, "mentions": [],
                "causedBy": None})
    return found


def last_moment(until):
    """
    The last moment that counts. A day counts until its end, in UTC.
    """

    if until is None:
        return None
    return actions.read_moment(until, datetime.time.max)


def remove_undated(graph, already_there):
    """
    GitHub does not say since when a person is a contributor, a collaborator
    or a subscriber. Who is in the network only for this could have come after
    the date.
    """

    undated = {"contributor", "collaborator", "subscriber"}
    for name in set(graph) - already_there:
        reasons = {key for key, value in graph.nodes[name].items()
                   if value == "Yes"}
        if graph.degree(name) == 0 and reasons and reasons <= undated:
            graph.remove_node(name)


class SavedRepository:
    """
    The data of a repository, with the names that PyGithub uses. In this way
    the functions of github_analysis work without internet.
    """

    def __init__(self, data, last=None):
        self.data = data
        self.last = last
        about = data["repository"]
        self.full_name = about["fullName"]
        self.owner = self.account(about["owner"])
        self.created_at = self.if_counts(about["createdAt"])
        self.has_issues = about["hasIssues"]

    def if_counts(self, text):
        """A date, or None if it is after the last moment that counts."""
        if text is None:
            return None
        date = datetime.datetime.fromisoformat(text)
        return None if self.last is not None and date > self.last else date

    def that_count(self, key, date="createdAt"):
        return [each for each in self.data[key]
                if self.if_counts(each[date]) is not None]

    def account(self, name):
        if name is None:
            return None
        found = self.data["accounts"][name]
        return SimpleNamespace(
            login=name, type=found["type"], avatar_url=found["avatar"])

    def accounts(self, key):
        return [self.account(name) for name in self.data[key]]

    # Lists of people

    def get_stargazers(self):
        return [self.account(each["user"])
                for each in self.that_count("stargazers", "date")]

    # For GitHub, the watchers are the stargazers
    get_watchers = get_stargazers

    def get_contributors(self):
        return self.accounts("contributors")

    def get_collaborators(self):
        return self.accounts("collaborators")

    def get_subscribers(self):
        return self.accounts("subscribers")

    # Commits

    def commit(self, each):
        return SimpleNamespace(
            sha=each["sha"], author=self.account(each["user"]),
            commit=SimpleNamespace(
                message=each["message"], author=SimpleNamespace(
                    date=datetime.datetime.fromisoformat(each["date"]))))

    def get_commits(self):
        return [self.commit(i) for i in self.that_count("commits", "date")]

    def get_commit(self, sha):
        # Someone wrote about it: it was already there, whatever its date
        for each in self.data["commits"] + self.data["otherCommits"]:
            if each["sha"] == sha:
                return self.commit(each)
        raise UnknownObjectException(404, {"message": "Not Found"}, {})

    def get_files_log(self):
        """The history of each file, like git.get_files_log."""
        commits = self.data["history"]["commits"]
        files = {}
        for name, shas in self.data["history"]["files"].items():
            files[name] = [
                {"@node": sha, "date": commits[sha]["date"],
                 "msg": commits[sha]["message"],
                 "author": {"#text": commits[sha]["name"], "@email": "None"}}
                for sha in shas
                if self.if_counts(commits[sha]["date"]) is not None]
        return files

    # Discussions, pull requests and forks

    def messages(self, key):
        """The comments of each issue or pull request, oldest first."""
        found = {}
        for i in sorted(self.that_count(key),
                        key=lambda i: (i["createdAt"], i["id"])):
            found.setdefault(i["number"], []).append(SimpleNamespace(
                id=i["id"], user=self.account(i["user"]), body=i["body"],
                created_at=self.if_counts(i["createdAt"])))
        return found

    def get_comments(self):
        return [SimpleNamespace(
            id=i["id"], commit_id=i["commit"], body=i["body"],
            user=self.account(i["user"]),
            created_at=self.if_counts(i["createdAt"]))
            for i in self.that_count("commitComments")]

    def get_issues(self, state):
        comments = self.messages("issueComments")
        return [SimpleNamespace(
            id=i["id"], user=self.account(i["user"]), title=i["title"],
            body=i["body"], created_at=self.if_counts(i["createdAt"]),
            assignees=[self.account(name) for name in i["assignees"] if name],
            get_comments=lambda number=i["number"]: comments.get(number, []))
            for i in self.that_count("issues")]

    def get_pulls(self, state):
        # The functions ask first for the closed ones, then for the open ones,
        # and do the same with both
        if state != "closed":
            return []
        comments = self.messages("pullComments")
        return [self.pull(i, comments.get(i["number"], []))
                for i in self.that_count("pulls")]

    def pull(self, i, comments):
        # What was merged after the last moment was still open then
        merged_at = self.if_counts(i["mergedAt"])
        assignees = [self.account(name) for name in i["assignees"] if name]
        return SimpleNamespace(
            id=i["id"], user=self.account(i["user"]), title=i["title"],
            created_at=self.if_counts(i["createdAt"]), merged_at=merged_at,
            is_merged=lambda: merged_at is not None,
            merged_by=self.account(i["mergedBy"]),
            merge_commit_sha=i["mergeCommit"],
            assignee=assignees[0] if assignees else None,
            get_comments=lambda: comments)

    def get_forks(self):
        return [SimpleNamespace(
            owner=self.account(i["owner"]), full_name=i["name"],
            created_at=self.if_counts(i["createdAt"]))
            for i in self.that_count("forks")]
