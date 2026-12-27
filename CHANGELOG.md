# Changelog

## Unreleased

### Results made with v0.2 and v0.31 can differ

Versions 0.2 and 0.31 count interactions with the same rules, and both have the errors listed below. **If you repeat an analysis that you made with them, the numbers can change, even with the same data.** The new numbers follow the model of the 2017 article ([Menichinelli, 2017](https://doi.org/10.1080/14606925.2017.1352869), Figures 1 and 2).

Do not compare old and new results directly. To compare them, run the analysis again on all the data, and write which version you used.

What usually changes:

| | v0.2 and v0.31 | Now | Why |
|---|---|---|---|
| Commit links | too few | more | one earlier commit was always skipped |
| Direction and date of commit links | often wrong | from the later person to the earlier one, with the later date | commits were sorted by the text of the date ("Fri" before "Mon") |
| Mentions | too many or too few | one for each person in each message | they were counted once for each earlier comment, only if followed by punctuation, and never in the first message |
| Mentions in issues | only from the title | from the title and the text | the text of issues and comments was not read |
| Pull requests and forks | too few | one link for each | links between the same two people replaced each other |
| "Merged pull request" | also for pull requests that were not merged | only for merged ones | wrong label |
| People | some extra nodes | fewer false people | an assignee could appear twice, and wrong names were read as people |
| Time series | dates in local time, or an error | dates in UTC | commits in different time zones could not be compared |

What does not change: the links between people who join the same discussion, and the way in which `time_analysis` counts. It counts moments of activity, not links.

### Fixed

Git:

- Commits are sorted by their real date, also in different time zones.
- Each commit is linked to all the earlier commits to the same file, from the later person to the earlier one.
- The date of a link comes from the later commit, like its message and id.
- Each person is labelled with their own name.
- The files of the first commit of a repository are read.
- `get_commits_log` and `utils.convert_log_to_dict` work on Python 3.

GitHub:

- Each mention counts once for each person in each message, wherever it is.
- Only valid GitHub usernames are read as mentions. E-mail and web addresses, code, quoted lines, hidden HTML comments, teams and packages are not people.
- Upper and lower case usernames are the same person.
- Each fork, pull request, merge and assignment keeps its own link.
- Pull requests that are not merged are not labelled as merged.
- The assignee of a pull request is a username, not an object.

Time:

- `graph_to_pandas_time_series` accepts commits in different time zones.
- `endopen` is a year (a number). Before, it became a date in 1970.

### Changed

- Mentions are read from the text of issues and of their comments, not only from the title. The `msg` of these links is now the text of the comment, not the title of the issue.
- The dates of the time series and of the saved GraphML file are in UTC. GraphML files saved with older versions have local times, but are read as UTC: save them again from the original data.
- Python 3.9, pandas 2.2.2 and networkx 3.2, or later versions, are needed.
- The requirements have minimum versions, not exact ones, and list only the packages that the code imports.

### Added

- Automatic tests, with small invented data and no internet.
- A page of the documentation on how interactions are counted, with a figure for each platform.
- This changelog.

## 0.31 and earlier

There was no changelog. See the [history of the commits](https://github.com/openp2pdesign/platform_analysis/commits/master).
