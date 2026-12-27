"""
A small invented GitHub, which answers the requests of the real PyGithub.
"""

import json
import re
import subprocess
from urllib.parse import parse_qs, urlsplit

import requests

API = "https://api.github.com"
REPO = API + "/repos/Olivia/repo"


def user(login, type="User"):
    if login is None:
        return None
    return {"login": login, "type": type, "avatar_url": "a/" + login,
            "url": API + "/users/" + login, "id": sum(map(ord, login))}


def day(number, month=1):
    return "2018-%02d-%02dT12:00:00Z" % (month, number)


def make_git_repository(path):
    """Four commits by Bob, a bot, and a person with only an e-mail address."""
    def run(*command, **env):
        subprocess.run(["git", "-c", "commit.gpgsign=false", *command],
                       cwd=path, check=True, capture_output=True, env=env)
    run("init", "-q")
    for number, (name, message) in enumerate([
            ("Bobby", "Start"), ("robot", "Update"),
            ("secret@example.org", "Ask boss@example.org"),
            ("Bobby", "End")], start=1):
        (path / "file.txt").write_text("text\n" * number)
        run("add", ".")
        date = "2018-01-%02dT10:00:00+0100" % number
        run("commit", "-q", "-m", message, GIT_AUTHOR_NAME=name,
            GIT_AUTHOR_EMAIL="hidden@example.org", GIT_COMMITTER_NAME=name,
            GIT_COMMITTER_EMAIL="hidden@example.org", GIT_AUTHOR_DATE=date,
            GIT_COMMITTER_DATE=date, HOME=str(path))
    return subprocess.check_output(
        ["git", "log", "--format=%H"], cwd=path, text=True).split()


class FakeGitHub:

    def __init__(self, git_path, shas):
        self.requests = []
        # The connection drops at this number of requests
        self.drop_at = None
        # Answers that are not 200, for each address
        self.status = {"/collaborators": 403}
        accounts = {"Bobby": user("Bob"), "robot": user("robot[bot]", "Bot")}
        names = ["Bobby", None, "robot", "Bobby"]
        texts = ["End", "Ask boss@example.org", "Update", "Start"]
        self.repository = {
            "full_name": "Olivia/repo", "name": "repo", "url": REPO,
            "owner": user("Olivia"), "created_at": day(1), "has_issues": True,
            "default_branch": "main", "clone_url": str(git_path)}
        self.commits = [self.commit(sha, accounts.get(name), text, 4 - n)
                        for n, (sha, name, text) in enumerate(
                            zip(shas, names, texts))]
        self.other = {"aaa": self.commit("aaa", user("Carol"), "Other", 9)}
        self.issues = [
            self.issue(1, "Bob", "Help @carol", 5, assignees=["Olivia"]),
            self.issue(2, None, "I am boss@example.org", 6),
            self.issue(3, "Carol", None, 7, pull=True),
            self.issue(4, "Dave", "Pull", 8, pull=True)]
        self.comments = {
            1: [self.comment(11, "Carol", "Yes, x@example.org @Bob", 6),
                self.comment(12, "ghost", "Gone @Bob", 7),
                self.comment(13, "robot[bot]", "Beep", 8, "Bot"),
                self.comment(14, "Bob", "Thanks", 1, month=3)],
            4: [self.comment(15, "Olivia", "Nice", 9)]}
        self.pulls = [
            self.pull(3, "Carol", 7, merged=(20, 3), by="Olivia"),
            self.pull(4, "Dave", 8, assignee="Carol")]
        self.pull_comments = {
            3: [self.comment(31, "Olivia", "Line", 10),
                self.comment(32, "Carol", "Done", 11)]}
        self.commit_comments = [
            {**self.comment(41, "Carol", "Good", 12), "commit_id": shas[0]},
            {**self.comment(42, "Dave", "Why?", 13), "commit_id": "aaa"},
            {**self.comment(43, "Dave", "Lost", 14), "commit_id": "bbb"}]
        self.forks = [self.fork(51, "Erin", 15), self.fork(52, "Dave", 1, 4)]
        self.stars = [(user("Frank"), day(16)), (user("Late"), day(1, 5))]
        self.contributors = [user("Bob"), user("robot[bot]", "Bot")]
        self.subscribers = [user("Olivia"), user("Quiet")]

    @staticmethod
    def commit(sha, account, message, number):
        person = {"name": "Git", "email": "hidden@example.org",
                  "date": day(number)}
        return {"sha": sha, "url": REPO + "/commits/" + sha,
                "author": account, "committer": account,
                "commit": {"message": message, "author": person,
                           "committer": person}}

    @staticmethod
    def comment(number, login, body, date, type="User", month=1):
        return {"id": number, "user": user(login, type), "body": body,
                "created_at": day(date, month)}

    def issue(self, number, login, body, date, assignees=(), pull=False):
        found = {
            "id": 100 + number, "number": number, "title": "T%d" % number,
            "url": REPO + "/issues/%d" % number, "user": user(login),
            "body": body, "created_at": day(date), "state": "open",
            "html_url": "https://github.com/Olivia/repo/%s/%d" % (
                "pull" if pull else "issues", number),
            "assignees": [user(login) for login in assignees],
            "assignee": user(assignees[0]) if assignees else None}
        if pull:
            found["pull_request"] = {"url": REPO + "/pulls/%d" % number}
        return found

    def pull(self, number, login, date, merged=None, by=None, assignee=None):
        return {
            "id": 200 + number, "number": number, "title": "P%d" % number,
            "url": REPO + "/pulls/%d" % number, "user": user(login),
            "created_at": day(date), "state": "closed" if merged else "open",
            "merged_at": day(*merged) if merged else None,
            "merge_commit_sha": "m%d" % number, "by": user(by),
            "assignee": user(assignee),
            "assignees": [user(assignee)] if assignee else []}

    @staticmethod
    def fork(number, login, date, month=1):
        name = login + "/repo"
        return {"id": number, "full_name": name, "owner": user(login),
                "created_at": day(date, month), "url": API + "/repos/" + name}

    def find(self, path, query, headers):
        """The answer for an address, or None."""
        if path == "":
            return self.repository
        if path == "/branches/main":
            return {"name": "main", "commit": self.commits[0]}
        if path == "/issues/comments":
            return [{**c, "issue_url": REPO + "/issues/%d" % n}
                    for n, found in self.comments.items() for c in found]
        if path == "/pulls/comments":
            return [{**c, "pull_request_url": REPO + "/pulls/%d" % n}
                    for n, found in self.pull_comments.items() for c in found]
        # In the lists, GitHub does not say who merged a pull request
        pulls = [{k: v for k, v in p.items() if k != "by"}
                 for p in self.pulls]
        if path == "/pulls":
            return [p for p in pulls
                    if query.get("state", ["open"])[0] in ("all", p["state"])]
        if path == "/stargazers":
            if "star" in headers.get("Accept", ""):
                return [{"starred_at": d, "user": u} for u, d in self.stars]
            return [u for u, d in self.stars]
        lists = {
            "/issues": self.issues, "/commits": self.commits,
            "/comments": self.commit_comments, "/forks": self.forks,
            "/contributors": self.contributors, "/collaborators": [],
            "/watchers": [u for u, d in self.stars],
            "/subscribers": self.subscribers}
        if path in lists:
            return lists[path]
        found = re.fullmatch(r"/(\w+)/(\w+)(/\w+)?", path)
        if found is None:
            return None
        kind, name, more = found.groups()
        if kind == "commits":
            return self.other.get(name)
        number = int(name)
        if kind == "issues" and more == "/comments":
            return self.comments.get(number, [])
        if kind == "pulls" and more == "/comments":
            return self.pull_comments.get(number, [])
        if kind == "pulls":
            for p in self.pulls:
                if p["number"] == number:
                    if more == "/merge":
                        return {} if p["merged_at"] else None
                    return {**p, "merged_by": p["by"]}

    def send(self, request, **options):
        """In place of requests.adapters.HTTPAdapter.send."""
        assert request.method == "GET"
        url = urlsplit(request.url)
        path, query = url.path, parse_qs(url.query)
        assert path.startswith("/repos/Olivia/repo"), path
        path = path[len("/repos/Olivia/repo"):]
        if self.drop_at is not None and len(self.requests) >= self.drop_at:
            raise requests.ConnectionError("The connection dropped")
        self.requests.append(path)

        headers = {"Content-Type": "application/json"}
        found = self.find(path, query, request.headers)
        status = self.status.get(path, 404 if found is None else 200)
        if path.endswith("/merge") and found is not None:
            status = 204
        if status >= 400:
            found = {"message": "Not Found" if status == 404 else "Refused"}
        elif isinstance(found, list):
            size = int(query.get("per_page", [30])[0])
            page = int(query.get("page", [1])[0])
            if page * size < len(found):
                headers["Link"] = '<%s%s?per_page=%d&page=%d>; rel="next"' % (
                    REPO, path, size, page + 1)
            found = found[(page - 1) * size:page * size]
        response = requests.Response()
        response.status_code = status
        response.headers.update(headers)
        response._content = b"" if status == 204 else json.dumps(
            found).encode()
        response.url, response.request = request.url, request
        return response
