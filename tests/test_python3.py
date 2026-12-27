"""Functions that read real git output, checked on a small local repository."""

import os
import subprocess

import networkx as nx
import pytest

from platform_analysis import git, utils


@pytest.fixture
def small_repository(tmp_path):
    """The repository of Figure 1: three commits, three files, three people."""

    def run(*command, **variables):
        subprocess.run(
            ["git", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
             *command],
            cwd=tmp_path, check=True, capture_output=True,
            env={**os.environ, **variables})

    run("init")
    for day, (author, files) in enumerate(
            [("Alice", "AB"), ("Bob", "BC"), ("Carol", "AC")], start=1):
        for name in files:
            with open(tmp_path / name, "a") as f:
                f.write(author + "\n")
        email = author.lower() + "@example.org"
        date = "2018-01-0%dT10:00:00+0000" % day
        run("add", ".")
        run("commit", "-m", "Work of " + author,
            GIT_AUTHOR_NAME=author, GIT_AUTHOR_EMAIL=email,
            GIT_AUTHOR_DATE=date, GIT_COMMITTER_NAME=author,
            GIT_COMMITTER_EMAIL=email, GIT_COMMITTER_DATE=date)
    return str(tmp_path)


def test_commits_log(small_repository):
    commits = git.get_commits_log(small_repository)["log"]["logentry"]
    assert [c["author"]["#text"] for c in commits] == ["Carol", "Bob", "Alice"]
    assert [sorted(p["#text"] for p in c["paths"].values())
            for c in commits] == [["A", "C"], ["B", "C"], ["A", "B"]]


def test_local_repository_gives_figure_1(small_repository):
    graph = git.git_local_repo_analysis(small_repository, nx.MultiDiGraph())
    assert sorted((u, v) for u, v in graph.edges()) == [
        ("Bob", "Alice"), ("Carol", "Alice"), ("Carol", "Bob")]


def test_utils_convert_log_to_dict():
    assert utils.convert_log_to_dict(b'{"a": 1},{"b": 2}') == [
        {"a": 1}, {"b": 2}]
