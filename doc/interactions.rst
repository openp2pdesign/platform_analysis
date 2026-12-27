How interactions are counted
=============================================

*platform_analysis* turns what people do on a platform into a network. Each person is a node. Each interaction is a link, from the person who acts to the person who is reached.

This page has one section for each platform, with a figure, the rule in words, and what the code does today.

**The figures show the model, not the code.** For some platforms the code does not follow the whole figure yet, and for others there is no code yet. Each section says so, with one of these words:

* **Works**: the code follows the figure.
* **Partly**: some of the code is there. The section says what is missing.
* **Planned**: you cannot use it today.

.. list-table::
   :header-rows: 1
   :widths: 30 15 55

   * - Platform
     - Today
     - In short
   * - Git
     - Works
     - Links between people who changed the same file.
   * - GitHub issues
     - Works
     - Discussions and mentions.
   * - GitHub pull requests
     - Partly
     - Forks, pull requests and merges work. Non-humans and checks are planned.
   * - Mercurial
     - Partly
     - Only reads the history. There are no links yet.
   * - Subversion
     - Partly
     - Only reads the history. There are no links yet.
   * - Discourse
     - Partly
     - The rule works for one topic. Reading a whole site does not work.
   * - Mailman
     - Planned
     - There is old code, but it does not run on Python 3.
   * - Twitter
     - Partly
     - The network of followers is there, but it needs an old version of the Twitter API.
   * - OpenMetaDesign
     - Planned
     - There is no code yet.

The code for Git and GitHub has automatic tests with small invented data. The rules for both come from Menichinelli (2017), see :doc:`research`.


Rules for all the platforms
---------------------------------------------

One link for each earlier action
    If Bob changes a file that Alice changed three times before, there are three links from Bob to Alice, not one. In the same way, a comment gives one link for each earlier message in the discussion.

Links to oneself
    If Alice changes the same file twice, there is a link from Alice to Alice. ``sna.save_graph`` removes these links when ``self_loops=False``.

Which action a link describes
    The date, the text and the id of a link come from the later action: the one that creates the link.

Links and moments are different numbers
    The graph counts links. ``sna.time_analysis`` counts *moments of activity*: one for each person, moment and type of interaction. A commit that links Carol to three earlier commits is three links, but one moment. The charts of the 2017 article show moments. To count links, use the rows of ``sna.graph_to_pandas_time_series``.

Dates are in UTC
    People work in different time zones. The time series and the saved GraphML file have all the dates in UTC, so that they can be compared. An action close to midnight can therefore be on another day than in the local time of the person. Dates without a time zone are read as UTC.

The end of a link
    ``endopen`` is only a year, the one in which you run the analysis. It is a number, not a date.


Git
---------------------------------------------

.. image:: images/model/git.svg
   :alt: Three commits by Alice, Bob and Carol. Each person is linked to who changed the same file before.

**Rule.** Each person is linked to everyone who changed the same file before.

**Today: works.** Use ``git.git_local_repo_analysis`` for a folder on your computer, or ``git.git_remote_repo_analysis`` for an address. They work with any Git repository, on any website, but they only read the commits. They need Linux or macOS.

What counts as the same file:

* A renamed file is one file: its history continues with the new name. Git decides what is a rename: usually, when at least half of the content is the same.
* A copy is a new file. Its history starts with the copy.
* A new file that takes the old name of a renamed file is another file.
* A file that is deleted and comes back with the same name is the same file.

Limit: people are recognised by their name in Git. The same person with two names is two people.


GitHub issues
---------------------------------------------

.. image:: images/model/github-issues.svg
   :alt: An issue by Alice and two comments by Bob and Carol, with links to earlier participants and to mentioned people.

**Rule.** (a) Each person who writes is linked to the author of every earlier message in the discussion. (b) Each person who writes ``@username`` is linked to that person.

**Today: works.** ``github_analysis.github_analysis`` reads a whole repository.

How mentions are read:

* They are read from the title and the text of the issue, and from the text of each comment.
* Only valid GitHub usernames count: letters, digits and single hyphens, up to 39 characters.
* The same person counts once in each message. Upper and lower case are the same person.
* These do not count: e-mail and web addresses, code, quoted lines that start with ``>``, hidden HTML comments (``<!-- -->``), teams (``@org/team``) and packages (``@types/node``).
* Not counted today: a name joined to the next word by a full stop (``@bob.Thanks``), and usernames with ``_``, which some companies have.

The code also adds things that are not in the figure:

* a link from who opened the issue to the person it is assigned to;
* the same two rules for the comments on commits;
* the commits of the repository, with the rule for Git, using GitHub usernames when they are known;
* a link from the owner to the repository itself, for its creation. This node is not a person.


GitHub pull requests
---------------------------------------------

.. image:: images/model/github-pull-requests.svg
   :alt: A repository by Alice, a fork and a pull request by Bob, a merge by Carol, and a pull request and a failed check by two GitHub Actors, which are not people.

**Rule.** (a) Who forks a repository is linked to its owner. (b) Who opens a pull request is linked to the owner. (c) Who merges a pull request is linked to its author. (d) A check that reports a failure is linked to the author of the pull request. A failed check does not always stop the pull request.

Some of those who act are not people, for example a program that updates packages, or an automatic check. The figure calls them *GitHub Actor*, with their context: *GitHub Actor (package update)*, *GitHub Actor (pull request)*.

**Today: partly.**

* (a), (b) and (c) work.
* (d) is planned: the code does not read checks.
* GitHub Actors are planned: today a program that opens a pull request is counted like a person, with its username on GitHub and nothing that marks it as a non-human.

The code also adds a link from the owner to the person a pull request is assigned to, and uses the two rules for issues in the comments on the code of a pull request. GitHub lists pull requests among the issues too, so their general comments are counted as issue comments.


Mercurial
---------------------------------------------

.. image:: images/model/mercurial.svg
   :alt: Three changesets by Alice, Bob and Carol. Each person is linked to who changed the same file before.

**Rule.** The same as for Git. A commit is called a changeset.

**Today: partly.** ``hg.get_log`` reads the history of a local repository. The code does not create any links from it yet. There are no automatic tests.


Subversion
---------------------------------------------

.. image:: images/model/subversion.svg
   :alt: Three revisions by Alice, Bob and Carol. Each person is linked to who changed the same file before.

**Rule.** The same as for Git. A commit is called a revision.

**Today: partly.** ``svn.get_log`` reads the history of a local copy. The code does not create any links from it yet. There are no automatic tests.


Discourse
---------------------------------------------

.. image:: images/model/discourse.svg
   :alt: Three posts by Alice, Bob and Carol, with links for replies, earlier participants and mentions.

**Rule.** (a) Each person who writes is linked to the author of every earlier post in the topic. (b) Who mentions a person is linked to that person. (c) Who replies to a post is linked to its author. One post can give more than one link to the same person.

**Today: partly.**

* ``discourse.discourse_topic_discussion_analysis`` follows (a), (b) and (c) for one topic, if you already have its posts.
* ``discourse.discourse_analysis``, which reads a whole site, stops with an error with the versions of NetworkX that the library needs.
* Also in that function, the first page of topics is skipped, and only the links of the last topic are returned.
* There are no automatic tests.


Mailman
---------------------------------------------

.. image:: images/model/mailman.svg
   :alt: Three emails by Alice, Bob and Carol, with links for replies, earlier participants and direct recipients.

**Rule.** (a) Each person who writes is linked to the author of every earlier email in the discussion. (b) Who writes directly to a person (To or Cc) is linked to that person. (c) Who replies to an email is linked to its author.

**Today: planned.** ``mailman.mailman_analysis`` was written for Python 2 and stops with an error on Python 3. Even in that code there is only (b), and the address of the list itself is counted like a person. (a) and (c) were never written.


Twitter
---------------------------------------------

.. image:: images/model/twitter.svg
   :alt: Three accounts, Alice, Bob and Carol, with links to the accounts they follow.

**Rule.** Each account is linked to the accounts it follows. These are connections, not actions: they have no date.

**Today: partly.** ``twitter_sna.twitter_accounts_graph`` creates these links among the accounts that you choose or find with keywords. But:

* It uses version 1.1 of the Twitter API. Twitter is now called X, and its documentation sends developers to version 2. We checked the links only with invented accounts, not with the real service, so it may not work today.
* ``sna.save_graph`` and the time series functions do not work with this graph, because its links have no type and no date.
* There are no automatic tests.


OpenMetaDesign
---------------------------------------------

.. image:: images/model/openmetadesign.svg
   :alt: An invitation, activities, messages and a flow in OpenMetaDesign, with links between Alice, Bob, Carol and the platform.

**Rule.** (a) Each person who writes is linked to the author of every earlier message in the discussion. (b) Who mentions a person is linked to that person. (c) Who replies to a message is linked to its author. (d) Who invites a person is linked to that person. (e) Who changes an item is linked to who changed it before. (f) When the platform acts because of a person, it is linked to that person. The platform acts, but it is not a person.

**Today: planned.** There is no code yet.


YouTube, GitLab and BitBucket
---------------------------------------------

**Today: planned.** There is no code and no figure for them yet. For a Git repository on GitLab or BitBucket you can use the functions for Git, which only read the commits.


The figures
---------------------------------------------

The figures are drawn by the script ``doc/images/model/make_figures.py``, in the style of the figures of the 2017 article.
