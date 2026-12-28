# Changelog

## Unreleased

### Added

- `.zenodo.json`, with the metadata for Zenodo, which archives each release. It names the EU grant, because Zenodo asks for it in each new version and does not read funding from `CITATION.cff`.

## 0.40 - 2026-12-28

**In short:**

- **The numbers change.** Versions 0.2 and 0.31 had errors in how they counted: they missed some links, and counted others twice or with the wrong name. If you repeat an old analysis, the results can differ.
- For a comparison, run the analysis again on all the data with 0.40, and write which version you used.
- New: networks from a list of actions (OpenMetaDesign), GitHub repositories read once into a file, and a network to compare platforms.
- Python 3.12 or later is needed.

### Results made with v0.2 and v0.31 can differ

Versions 0.2 and 0.31 count interactions with the same rules, and both have the errors listed below. **If you repeat an analysis that you made with them, the numbers can change, even with the same data.** The new numbers follow the model of the 2017 article ([Menichinelli, 2017](https://doi.org/10.1080/14606925.2017.1352869), Figures 1 and 2).

Do not compare old and new results directly. To compare them, run the analysis again on all the data, and write which version you used.

What usually changes:

| | v0.2 and v0.31 | Now | Why |
|---|---|---|---|
| Commit links | too few | more | the link to the commit just before was always missing, so a file changed only twice gave no link |
| Commit links of renamed files | some counted twice | counted once | the history was read with the old and the new name |
| Message and id of commit links | from the earlier commit | from the later commit, like the date | the two commits were mixed |
| Names of people (`Label`) | sometimes the name of another person | their own name | wrong label |
| Mentions | too many or too few | one for each person in each message | they were counted once for each earlier comment, only if followed by punctuation, and never in the first message |
| Mentions in issues | only from the title | from the title and the text | the text of issues and comments was not read |
| Pull requests and forks | too few | one link for each | links between the same two people replaced each other |
| "Merged pull request" | also for pull requests that were not merged | only for merged ones | wrong label |
| People | some extra nodes | fewer false people | an assignee could appear twice, and wrong names were read as people |
| Time series | dates in local time, or an error | dates in UTC | commits in different time zones could not be compared |

What does not change:

- The direction and the date of commit links. They were already right in v0.2 and v0.31: from the later person to the earlier one, with the date of the later commit. The only exception is when the dates of the commits do not follow the order of the Git history, for example after a rebase: the old versions followed the history, now the dates count.
- The links between people who join the same discussion.
- The way in which `time_analysis` counts. It counts moments of activity, not links.

### Fixed

Git:

- Each commit is linked to all the earlier commits to the same file, also to the one just before.
- The message and the id of a link come from the later commit, like its date.
- Commits are sorted by their date, also in different time zones, and not by their place in the history.
- Each person is labelled with their own name.
- The files of the first commit of a repository are read.
- A renamed file is one file: its history counts once. Before, it counted with the old name and again with the new one. A copy is a new file.
- Files with any letters in their name (è, ñ, 日本) give links.
- Any character in names and messages is accepted. Before, a `"` in the name of an author stopped the analysis.
- `get_commits_log` works on Python 3.

GitHub:

- Each mention counts once for each person in each message, wherever it is.
- Only valid GitHub usernames are read as mentions. E-mail and web addresses, code, quoted lines, hidden HTML comments, teams and packages are not people.
- Upper and lower case usernames are the same person.
- Each fork, pull request, merge and assignment keeps its own link.
- Pull requests that are not merged are not labelled as merged.
- The assignee of a pull request is a username, not an object.
- These do not stop the analysis any more: no permission to list the collaborators, deleted accounts, and comments on commits outside the main branch. A warning says what could not be read.
- Deleted accounts have no links. GitHub shows all of them as one account, `ghost`, and before it was counted as one person.
- Each analysis starts with an empty network. Before, the second repository was added to the first one. To join them, use the option `graph`.
- There is no fixed wait of 10 seconds for each commit. PyGithub waits when GitHub asks for it.

Time:

- `time_analysis` combines the types of interaction also for each user. Before, `structure="combined"` did nothing with `focus="user"`.
- `type_stats` gives the totals of each user with `focus="user"`. Before, it gave nothing, or an error.
- `time_analysis` counts who receives with `interaction=1`. Before, it stopped with an error, or gave the moments of who acts. In an undirected network both people receive.
- `graph_to_pandas_time_series` accepts commits in different time zones.
- `endopen` is a year (a number). Before, it became a date in 1970.
- A network without links gives an empty time series and an empty analysis. Before, it was an error, for all the platforms.

Packages:

- The page of the library on PyPI shows its images, and its links work.
- The source archive has the tests with their data. The tests that need the repository are skipped there.
- Both packages have the license of NetworkX, because the module `mailman` has code from one of its examples.

### Changed

- Mentions are read from the text of issues and of their comments, not only from the title. The `msg` of these links is now the text of the comment, not the title of the issue.
- The dates of the time series and of the saved GraphML file are in UTC. GraphML files saved with older versions have local times, but are read as UTC: save them again from the original data.
- Python 3.12 or later is needed, with recent versions of all the packages (see `requirements.txt`).
- `git.get_files_log` gives each renamed file only once, with its last name.
- The license of the library is stated as `LGPL-3.0-only`. The text of the license is the same. The label of the package is `LGPL-3.0-only AND BSD-3-Clause`, because the module `mailman` has code from an example of NetworkX.
- The description of the package names only Git and GitHub as examples. Before, it also named YouTube, GitLab and BitBucket, but there was no code for them.
- The requirements have minimum versions, not exact ones, and list only the packages that the code imports.

### Removed

- The e-mail addresses of GitHub accounts. The nodes still have the attribute `email`, always `None`.
- The module `utils` and the function `git.convert_log_to_dict`. They read the log of Git as JSON, which is not used any more. The package `splitstream` is not needed any more.

### Added

- The module `github_data`: it reads a GitHub repository into one file, continues if the connection drops, and counts from the file without internet, also until a date.
- The nodes of GitHub have a `kind`: `person`, `bot`, `organization`, `repository` or `unknown`. Bots are marked, not removed.
- The module `actions`, a shared core that builds networks from a list of actions (who or what did what, on what, and when). It reads the format `openmeta-actions` 0.1 of OpenMetaPlatform, on which OpenMetaDesign is built. It gives two networks of people, with non-humans as an option, and a full network of people, non-humans and what they act on. Non-humans are the platform, outside services, bots and things that act. Git and GitHub do not use it yet. It needs only NetworkX: `pip install --no-deps platform_analysis networkx` is enough to use it.
- `actions.load_openmeta_actions` reads actions that are already in memory: a dict, or JSON as text or bytes. It makes the same checks as `actions.read_openmeta_actions`, which reads a file.
- Two networks of people in `actions.people_network`, which are never mixed:
  - `answered`, directed, the default: a message links its author to the person answered and to the people mentioned.
  - `took_part`, undirected: a message links its author to everybody who wrote before in the same discussion.
  - In both, a change links its author to everybody who changed the same item before. There is one link for each person, or one for each earlier message or change with `each_earlier=True`, as in 2017.
  - When a person deletes something and the platform deletes other things because of it, that person is linked to everybody who had changed those things, with the type *deleted with it*. There is one link for each person and deletion. The rule is only for the platform, not for bots or outside services.
  - A reply does not count also as joined. To invite and to remove people are only in the full network.
  - With `since` and `until` there are only the links of a period. They are calculated on the whole history.
  - Each network says which rule it uses, also in the saved GraphML file.
- `github_data.discussions_network` gives `took_part` for the discussions of issues and pull requests of GitHub. **To compare platforms, use `took_part` on both.**
- The time series accept undirected networks, and keep who acts in the first column.
- Automatic tests, with small invented data and no internet.
- A page of the documentation on how interactions are counted, with the rules and a figure for each platform, and what works today.
- `CITATION.cff`, which says how to cite the library.
- A page of the documentation, "Analysing a network". The library rebuilds the networks, and does not measure them: for measures, save the network as GraphML and open it with graph-tool, NetworkX, igraph or Gephi. The activity over time in `sna` is there to reproduce the charts of the 2017 article.
- The configuration of Read the Docs, `.readthedocs.yaml`.
- This changelog.

## 0.31 and earlier

There was no changelog. See the [history of the commits](https://github.com/openp2pdesign/platform_analysis/commits/master).
