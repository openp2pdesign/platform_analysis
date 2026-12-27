"""Reading a repository into a file, and counting from the file."""

import datetime
import json
import time
import warnings
from collections import Counter

import networkx as nx
import pytest
import requests
from github import Auth, Github

from fake_github import FakeGitHub, make_git_repository
from platform_analysis import github_analysis, github_data, sna

TOKEN = "invented-token-123"


@pytest.fixture(scope="module")
def git_repository(tmp_path_factory):
    path = tmp_path_factory.mktemp("git")
    return path, make_git_repository(path)


@pytest.fixture
def server(git_repository, monkeypatch):
    server = FakeGitHub(*git_repository)
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send",
                        lambda self, request, **o: server.send(request, **o))
    # PyGithub waits a quarter of a second between requests
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    monkeypatch.setenv("GITHUB_TOKEN", TOKEN)
    return server


@pytest.fixture
def filename(tmp_path):
    return str(tmp_path / "new" / "repo.json")


def read(filename, **options):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return github_data.read_repository(
            "Olivia/repo", filename, **options)


def count(data, **options):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return github_data.repository_network(data, **options)


def links(graph):
    return Counter((u, v, d["type"], sna.to_utc(d["start"]))
                   for u, v, d in graph.edges(data=True))


# Reading

def test_everything_is_in_one_file(server, filename):
    data = read(filename)
    with open(filename, encoding="utf-8") as f:
        assert json.load(f) == data
    assert data["complete"] is True
    assert data["repository"]["fullName"] == "Olivia/repo"
    assert {key: len(data[key]) for key in (
        "commits", "otherCommits", "issues", "issueComments", "pulls",
        "pullComments", "commitComments", "forks", "stargazers",
        "contributors", "subscribers", "collaborators")} == {
            "commits": 4, "otherCommits": 1, "issues": 4, "issueComments": 5,
            "pulls": 2, "pullComments": 2, "commitComments": 3, "forks": 2,
            "stargazers": 2, "contributors": 2, "subscribers": 2,
            "collaborators": 0}
    assert len(data["history"]["files"]["file.txt"]) == 4
    first, second = data["pulls"]
    assert (first["user"], first["mergedBy"]) == ("Carol", "Olivia")
    assert first["mergedAt"].startswith("2018-03-20T12:00:00")
    assert (second["mergedAt"], second["mergedBy"]) == (None, None)
    assert second["assignees"] == ["Carol"]
    assert [each["isPullRequest"] for each in data["issues"]] == [
        False, False, True, True]


def test_accounts_have_their_type(server, filename):
    accounts = read(filename)["accounts"]
    assert accounts["robot[bot]"]["type"] == "Bot"
    assert accounts["Bob"]["type"] == "User"
    assert "ghost" not in accounts


def test_no_email_addresses_and_no_token_in_the_file(server, filename):
    read(filename)
    with open(filename, encoding="utf-8") as f:
        text = f.read()
    assert "example.org" not in text
    assert "example-org" not in text.replace("example.org", "example-org")
    assert "hidden" not in text and "secret" not in text
    assert TOKEN not in text


def test_people_with_only_an_email_address_stay_different_people():
    names = github_data.names_without_emails(
        ["a@example.org", "Bob", "b@example.org", "a@example.org"])
    assert names["Bob"] == "Bob"
    assert names["a@example.org"] != names["b@example.org"]
    assert "@" not in "".join(names.values())


@pytest.mark.parametrize("text", [
    "me@example.org and @bob", "(a.b+c@mail.example.org)", "@types/node@1.2",
    "@types/a@next.js", "@alice@mastodon.example", "git@github.com:a/b.git",
    "https://u:p@example.org/@alice", "@bob, <me@example.org>", "`a@b.org`",
    "https://medium.com/@alice @bob", "@org/team me@example.org @Bob"])
def test_removing_addresses_does_not_change_the_mentions(text):
    assert github_analysis.find_mentions(github_data.remove_emails(text)) == \
        github_analysis.find_mentions(text)


def test_few_requests(server, filename):
    read(filename)
    # One for each list and an empty page at its end, the repository, its
    # branch, the merged pull request and the two other commits
    assert len(server.requests) <= 2 * 11 + 5
    # Never one request for each issue, comment, fork or person
    assert [path for path in server.requests if any(
        letter.isdigit() for letter in path)] == ["/pulls/3"]


def test_an_error_on_one_element_keeps_the_list(server, filename):
    server.status["/pulls/3"] = 404
    data = read(filename)
    assert "who merged the pull request 3 (404)" in data["notRead"]
    assert [each["mergedBy"] for each in data["pulls"]] == [None, None]
    assert data["pulls"][0]["mergedAt"] is not None
    types = [d["type"] for u, v, d in count(data).edges(data=True)]
    assert types.count("created a pull request") == 2


def test_a_finished_file_is_not_read_again(server, filename):
    data = read(filename)
    number = len(server.requests)
    assert read(filename) == data
    assert len(server.requests) == number


def test_reading_continues_where_it_stopped(server, filename, monkeypatch):
    # Pages of one: a drop in the middle of each list
    whole = read(filename.replace("repo.json", "whole.json"), per_page=1)
    needed = len(server.requests)
    wanted = {k: v for k, v in whole.items() if not k.endswith("At")}
    server.requests.clear()
    stops = 0
    total = 0
    while True:
        server.requests.clear()
        # Each time a few more requests, then the connection drops
        server.drop_at = 5
        try:
            data = read(filename, per_page=1)
            break
        except requests.ConnectionError as error:
            assert "again" in " ".join(error.__notes__)
            stops += 1
            total += len(server.requests)
            with open(filename, encoding="utf-8") as f:
                assert json.load(f)["complete"] is False
        assert stops < 100
    assert stops > 5
    assert {k: v for k, v in data.items() if not k.endswith("At")} == wanted
    # Only the repository itself is asked again each time
    assert total + len(server.requests) <= needed + 2 * stops


def test_an_unfinished_file_is_not_counted(server, filename):
    server.drop_at = 8
    with pytest.raises(requests.ConnectionError):
        read(filename)
    with pytest.raises(ValueError, match="not finished"):
        github_data.load_repository(filename)


def test_new_elements_while_reading_do_not_count_twice(server, filename):
    server.drop_at = 6
    with pytest.raises(requests.ConnectionError):
        read(filename, per_page=2)
    # A new fork comes first in the list, and moves the others
    server.drop_at = None
    server.forks.insert(0, server.fork(53, "New", 1, 6))
    data = read(filename, per_page=2)
    ids = [each["id"] for each in data["forks"]]
    assert len(ids) == len(set(ids)) == 3


def test_another_repository_or_file_is_refused(server, filename, tmp_path):
    read(filename)
    with pytest.raises(ValueError, match="Olivia/repo"):
        github_data.read_repository("Olivia/other", filename)
    other = tmp_path / "other.json"
    other.write_text('{"format": "x"}')
    with pytest.raises(ValueError, match="format"):
        github_data.read_repository("Olivia/repo", str(other))
    assert other.read_text() == '{"format": "x"}'


def test_no_token(server, filename, monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN")
    with pytest.raises(ValueError, match="GITHUB_TOKEN"):
        read(filename)


def test_what_could_not_be_read_is_said_at_the_end(server, filename):
    with pytest.warns(UserWarning) as found:
        data = github_data.read_repository("Olivia/repo", filename)
    said = str(found[-1].message)
    assert "collaborators" in said and "bbb" in said
    assert data["notRead"] == ["commit bbb (404)", "collaborators (403)"]
    with pytest.warns(UserWarning) as found:
        github_data.repository_network(data)
    said = str(found[-1].message)
    assert "collaborators" in said and "bbb" in said
    assert "issue by a deleted account: 1" in said
    assert "issue comment by a deleted account: 1" in said


@pytest.mark.parametrize("status", [401, 422])
def test_other_errors_stop_the_reading(server, filename, status):
    server.status["/issues"] = status
    with pytest.raises(Exception):
        read(filename)
    with open(filename, encoding="utf-8") as f:
        assert json.load(f)["complete"] is False


def test_a_limit_is_not_something_that_cannot_be_read(server, filename):
    server.status["/issues"] = 403
    find = server.send

    def limited(request, **options):
        response = find(request, **options)
        if response.status_code == 403:
            response._content = b'{"message": "API rate limit exceeded"}'
        return response
    server.send = limited
    with pytest.raises(github_data.RateLimitExceededException):
        read(filename)


# Counting

def test_counting_needs_no_internet(server, filename):
    read(filename)
    number = len(server.requests)
    server.drop_at = 0
    count(github_data.load_repository(filename))
    assert len(server.requests) == number


def test_the_same_network_as_the_existing_functions(server, filename):
    """The same repository, read directly and through the file."""
    live = nx.MultiDiGraph()
    repository = Github(auth=Auth.Token(TOKEN)).get_repo("Olivia/repo")
    # The secret name is an e-mail address, which the file replaces
    path = filename.rsplit("/", 2)[0]
    github_analysis.repo_analysis(repository, path, live)
    github_analysis.fork_analysis(repository, live)
    github_analysis.pull_requests_analysis(repository, live)
    github_analysis.clean_graph(live)
    saved = count(read(filename))
    code = [n for n in saved if "without a name" in n]
    assert len(code) == 1
    names = {"secret@example.org": code[0]}
    live = nx.relabel_nodes(live, names)
    live.nodes[code[0]]["Label"] = code[0]
    assert live.number_of_edges() > 25
    assert links(saved) == links(live)
    assert dict(saved.nodes(data=True)) == dict(live.nodes(data=True))
    assert saved.nodes["robot[bot]"]["kind"] == "bot"


def test_the_links_of_the_file(server, filename):
    types = Counter(d["type"] for u, v, d in count(
        read(filename)).edges(data=True))
    assert types == {
        # 4 commits to one file: 1 + 2 + 3
        "commit": 6,
        # Issue 1: Bob, Carol, (deleted), robot, Bob; pull 4: Dave, Olivia
        "issue comment": 1 + 2 + 3 + 1,
        # @carol, @Bob
        "comment mention": 2, "issue assignation": 1,
        "created a pull request": 2, "merged pull request": 1,
        "pull request assignee": 1, "pull request comment": 1,
        # Carol to Bob, Dave to Carol
        "commit comment": 2, "fork": 2, "repository creation": 1}


def test_each_count_starts_with_an_empty_network(server, filename):
    data = read(filename)
    first, second = count(data), count(data)
    assert first is not second
    assert links(first) == links(second)
    joined = count(data, graph=first)
    assert joined is first
    assert joined.number_of_edges() == 2 * second.number_of_edges()


def test_saving_and_time_series(server, filename, tmp_path):
    graph = count(read(filename))
    series = sna.graph_to_pandas_time_series(graph)
    assert len(series) == graph.number_of_edges()
    sna.time_analysis(series, "user", 0, "combined")
    path = str(tmp_path / "graph.graphml")
    sna.save_graph(graph, path, self_loops=True)
    assert links(nx.read_graphml(path, force_multigraph=True)) == links(graph)


# Until a date

def test_until_a_date(server, filename):
    data = read(filename)
    before = json.dumps(data)
    everything, graph = count(data), count(data, until="2018-02-28")
    last = datetime.datetime(2018, 3, 1, tzinfo=datetime.timezone.utc)
    assert links(graph) == Counter({
        link: n for link, n in links(everything).items() if link[3] < last})
    gone = links(everything) - links(graph)
    # The last comment, the merge and the last fork
    assert Counter(link[2] for link in gone) == {
        "issue comment": 3, "merged pull request": 1, "fork": 1}
    # The data are not changed
    assert json.dumps(data) == before


def test_the_whole_last_day_counts(server, filename):
    data = read(filename)
    day = datetime.date(2018, 4, 1)
    forks = [(until, sum(d["type"] == "fork" for u, v, d in count(
        data, until=until).edges(data=True))) for until in (
            "2018-04-01", day, "2018-03-31",
            "2018-04-01T11:59:00+00:00", "2018-04-01T14:00:00+02:00",
            datetime.datetime(2018, 4, 1, 12))]
    assert [number for until, number in forks] == [2, 2, 1, 1, 2, 2]


def test_people_who_came_later_are_not_there(server, filename):
    data = read(filename)
    everything, graph = count(data), count(data, until="2018-02-28")
    # Late gave a star later. Nobody knows since when Quiet follows
    assert {"Late", "Quiet", "Frank"} <= set(everything)
    assert "Late" not in graph and "Quiet" not in graph
    assert graph.nodes["Frank"]["stargazer"] == "Yes"
    # Who is there for another reason is still marked
    assert graph.nodes["Olivia"]["subscriber"] == "Yes"
    assert graph.nodes["Bob"]["contributor"] == "Yes"


def test_people_already_in_a_joined_network_stay(server, filename):
    graph = nx.MultiDiGraph()
    graph.add_node("Quiet")
    count(read(filename), until="2018-02-28", graph=graph)
    assert "Quiet" in graph


def test_until_a_date_before_the_repository(server, filename):
    graph = count(read(filename), until="2010-01-01")
    assert graph.number_of_edges() == 0
    assert len(sna.graph_to_pandas_time_series(graph)) == 0


def test_a_date_that_cannot_be_read(server, filename):
    data = read(filename)
    with pytest.raises(ValueError, match="yesterday"):
        count(data, until="yesterday")


# Discussions, to compare with other platforms

def discussions(data, **options):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return github_data.discussions_network(data, **options)


def undirected(graph):
    assert not graph.is_directed()
    return Counter((*sorted((u, v)), d["type"])
                   for u, v, d in graph.edges(data=True))


BOB, CAROL = "person:Bob", "person:Carol"
JOINED = "joined the discussion after"


def test_discussions_once_per_person(server, filename):
    graph = discussions(read(filename))
    # Issue 1: Bob, Carol, (deleted), robot, Bob; pull 4: Dave, Olivia.
    # A bot is not a person
    assert undirected(graph) == Counter({
        (BOB, CAROL, JOINED): 2, (BOB, BOB, JOINED): 1,
        ("person:Dave", "person:Olivia", JOINED): 1})
    assert graph.graph["network"] == "took_part"
    assert graph.nodes[BOB] == {"kind": "person", "Label": "Bob"}
    robot = discussions(read(filename), non_humans=True)
    assert robot.nodes["bot:robot[bot]"]["kind"] == "bot"
    assert robot.number_of_edges() == 4 + 3


def test_discussions_as_the_existing_functions(server, filename):
    """With each earlier message, the links are the existing ones."""
    data = read(filename)
    for until in (None, "2018-02-28"):
        old = Counter(
            (*sorted((u, v)), sna.to_utc(d["start"]))
            for u, v, d in count(data, until=until).edges(data=True)
            if d["type"] == "issue comment")
        graph = discussions(
            data, non_humans=True, each_earlier=True, until=until)
        new = Counter(
            (*sorted(graph.nodes[n]["Label"] for n in (u, v)),
             sna.to_utc(d["start"])) for u, v, d in graph.edges(data=True))
        assert new == old


def test_discussions_in_a_period(server, filename):
    # The last comment of issue 1. What came before is still known
    graph = discussions(read(filename), since="2018-02-01")
    assert undirected(graph) == Counter({
        (BOB, CAROL, JOINED): 1, (BOB, BOB, JOINED): 1})


def test_discussions_say_what_is_missing(server, filename):
    server.status["/issues/comments"] = 403
    data = read(filename)
    with pytest.warns(UserWarning) as found:
        github_data.discussions_network(data)
    said = str(found[-1].message)
    assert "issueComments (403)" in said
    assert "messages by deleted accounts: 1" in said
    # This has nothing to do with discussions
    assert "collaborators" not in said


def test_discussions_need_a_finished_file(server, filename):
    data = read(filename)
    data["complete"] = False
    with pytest.raises(ValueError, match="not finished"):
        github_data.discussions_network(data)


def test_discussions_in_the_time_series(server, filename):
    series = sna.graph_to_pandas_time_series(discussions(read(filename)))
    assert sorted(series["0"]) == [BOB, BOB, CAROL, "person:Olivia"]
