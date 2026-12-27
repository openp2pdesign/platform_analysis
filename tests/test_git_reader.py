"""Reading real git repositories: renamed files, and any name or message."""

import os
import subprocess

import networkx as nx
import pytest

from platform_analysis import git


class Repository:
    """A small repository where each commit is made one day after the last."""

    def __init__(self, path):
        self.path = str(path)
        self.day = 0
        self.git("init", "-b", "main")

    def git(self, *command, **variables):
        subprocess.run(
            ["git", "-c", "commit.gpgsign=false",
             "-c", "core.hooksPath=/dev/null", *command],
            cwd=self.path, check=True, capture_output=True,
            env={**os.environ, "GIT_AUTHOR_NAME": "x", "GIT_AUTHOR_EMAIL": "x",
                 "GIT_COMMITTER_NAME": "x", "GIT_COMMITTER_EMAIL": "x",
                 **variables})

    def commit(self, author, message="Message"):
        self.day += 1
        date = "2018-01-%02dT10:00:00+0000" % self.day
        self.git("add", "-A")
        self.git("commit", "--allow-empty-message", "-m", message,
                 GIT_AUTHOR_NAME=author, GIT_AUTHOR_DATE=date,
                 GIT_COMMITTER_DATE=date)

    def write(self, author, name, words, message="Message"):
        """Add ten lines to a file and commit it."""
        with open(os.path.join(self.path, name), "a") as f:
            f.write("".join("%s %d\n" % (words, n) for n in range(10)))
        self.commit(author, message)

    def rename(self, author, old, new):
        self.git("mv", old, new)
        self.commit(author)

    def links(self):
        graph = git.git_local_repo_analysis(self.path, nx.MultiDiGraph())
        return sorted((u, v) for u, v in graph.edges())


@pytest.fixture
def repository(tmp_path):
    return Repository(tmp_path)


# Renamed files

def test_the_history_of_a_renamed_file_counts_once(repository):
    repository.write("Alice", "a", "one")
    repository.write("Bob", "a", "two")
    repository.rename("Carol", "a", "b")
    repository.write("Dave", "b", "three")
    assert repository.links() == [
        ("Bob", "Alice"), ("Carol", "Alice"), ("Carol", "Bob"),
        ("Dave", "Alice"), ("Dave", "Bob"), ("Dave", "Carol")]
    files = git.get_files_log(repository.path)["log"]["logentry"]
    assert list(files) == ["b"]


def test_a_file_renamed_and_changed_in_the_same_commit(repository):
    repository.write("Alice", "a", "one")
    repository.write("Alice", "a", "two")
    repository.git("mv", "a", "b")
    repository.write("Bob", "b", "three")
    assert repository.links() == [
        ("Alice", "Alice"), ("Bob", "Alice"), ("Bob", "Alice")]


def test_a_file_renamed_there_and_back(repository):
    repository.write("Alice", "a", "one")
    repository.rename("Bob", "a", "b")
    repository.rename("Carol", "b", "a")
    assert repository.links() == [
        ("Bob", "Alice"), ("Carol", "Alice"), ("Carol", "Bob")]


def test_a_new_file_with_the_old_name_is_another_file(repository):
    repository.write("Alice", "a", "one")
    repository.rename("Bob", "a", "b")
    repository.write("Carol", "a", "something else")
    repository.write("Dave", "a", "two")
    assert repository.links() == [("Bob", "Alice"), ("Dave", "Carol")]


def test_a_file_renamed_with_the_name_of_a_deleted_one(repository):
    repository.write("Alice", "a", "one")
    repository.write("Bob", "b", "two")
    repository.git("rm", "b")
    repository.commit("Carol")
    repository.rename("Dave", "a", "b")
    repository.write("Erin", "b", "three")
    # The deleted file and the renamed one are two files
    assert repository.links() == [
        ("Carol", "Bob"),
        ("Dave", "Alice"), ("Erin", "Alice"), ("Erin", "Dave")]


def test_a_copied_file_is_a_new_file(repository):
    repository.write("Alice", "a", "one")
    repository.write("Bob", "a", "two")
    with open(os.path.join(repository.path, "a")) as f:
        text = f.read()
    with open(os.path.join(repository.path, "b"), "w") as f:
        f.write(text)
    repository.commit("Carol")
    assert repository.links() == [("Bob", "Alice")]


def test_a_deleted_file_that_comes_back_is_the_same_file(repository):
    repository.write("Alice", "a", "one")
    repository.git("rm", "a")
    repository.commit("Bob")
    repository.write("Carol", "a", "one")
    assert repository.links() == [
        ("Bob", "Alice"), ("Carol", "Alice"), ("Carol", "Bob")]


def test_a_file_renamed_in_a_branch_and_changed_in_another(repository):
    repository.write("Alice", "a", "one")
    repository.git("checkout", "-b", "other")
    repository.rename("Bob", "a", "b")
    repository.git("checkout", "main")
    repository.write("Carol", "a", "two")
    repository.git("merge", "--no-edit", "other")
    repository.write("Dave", "b", "three")
    assert repository.links() == [
        ("Bob", "Alice"), ("Carol", "Alice"), ("Carol", "Bob"),
        ("Dave", "Alice"), ("Dave", "Bob"), ("Dave", "Carol")]


# Any letter in the name of a file

@pytest.mark.parametrize("name", [
    "caffè.txt", "niño.txt", "with spaces.txt", "日本語.txt", "🙂.txt",
    'quo"te.txt', "back\\slash.txt", "tab\there.txt", "new\nline.txt",
    "*.txt", ":(top)a", "commit"])
def test_any_file_name_gives_links(repository, name):
    repository.write("Alice", name, "one")
    repository.write("Bob", name, "two")
    assert repository.links() == [("Bob", "Alice")]
    files = git.get_files_log(repository.path)["log"]["logentry"]
    assert list(files) == [name]
    commits = git.get_commits_log(repository.path)["log"]["logentry"]
    assert [c["paths"] for c in commits] == [
        {0: {"@action": "M", "#text": name}},
        {0: {"@action": "A", "#text": name}}]


# Any character in names and messages

@pytest.mark.parametrize("name", [
    'Al "Ace" Ice', "Al\\ice", "O'Alice", "{Alice}, [1]", "Alicè 🙂",
    "Ali\tce", "commit", "M"])
def test_any_name_of_a_person(repository, name):
    repository.write(name, "a", "one")
    repository.write("Bob", "a", "two")
    assert repository.links() == [("Bob", name)]


@pytest.mark.parametrize("message", [
    'Say "hello" \\ {"a": 1}', "commit", "", "M\n\nA\tfile", "è 🙂"])
def test_any_message(repository, message):
    repository.write("Alice", "a", "one", message)
    repository.write("Bob", "a", "two", message)
    assert repository.links() == [("Bob", "Alice")]
    commits = git.get_commits_log(repository.path)["log"]["logentry"]
    assert [c["author"]["#text"] for c in commits] == ["Bob", "Alice"]


def test_personal_settings_of_git_do_not_change_the_result(repository):
    repository.write("Alice", "a", "one")
    repository.write("Bob", "a", "two")
    for setting, value in [
            ("log.showRoot", "false"), ("log.showSignature", "true"),
            ("diff.renames", "false"), ("color.ui", "always")]:
        repository.git("config", setting, value)
    assert repository.links() == [("Bob", "Alice")]
    commits = git.get_commits_log(repository.path)["log"]["logentry"]
    assert [len(c["paths"]) for c in commits] == [1, 1]


def test_a_file_split_in_two_is_followed_once(repository):
    repository.write("Alice", "a", "one")
    with open(os.path.join(repository.path, "a")) as f:
        text = f.read()
    repository.git("rm", "a")
    for name in "bc":
        with open(os.path.join(repository.path, name), "w") as f:
            f.write(text)
    repository.commit("Bob")
    # One of the two is the renamed file, the other one is a copy
    assert repository.links() == [("Bob", "Alice")]
