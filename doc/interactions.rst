How interactions are counted
=============================================

*platform_analysis* turns what people do on a platform into a network. Each person is a node. Each interaction is a link, from the person who acts to the person who is reached.

This page has one section for each platform, with one or two figures, the rule in words, and what the code does today. Discourse, Mailman and OpenMetaDesign have two figures, one for each of the `Two networks of people`_.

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
     - Forks, pull requests and merges work, and bots are marked. Checks are planned.
   * - Mercurial
     - Partly
     - Only reads the history. There are no links yet.
   * - Subversion
     - Partly
     - Only reads the history. There are no links yet.
   * - Discourse
     - Partly
     - One topic works, but with an older rule: only one network. Reading a whole site does not work.
   * - Mailman
     - Planned
     - There is old code, but it does not run on Python 3.
   * - Twitter
     - Partly
     - The network of followers is there, but it needs an old version of the Twitter API.
   * - OpenMetaDesign
     - Works
     - Reads the list of actions that the platform gives for a project.

The code for Git, GitHub and OpenMetaDesign has automatic tests with small invented data. The rules for Git and GitHub come from Menichinelli (2017), see :doc:`research`.


Rules for all the platforms
---------------------------------------------

One link for each earlier action, or for each person
    The functions for Git and GitHub give one link for each earlier action, as in the 2017 article. If Bob changes a file that Alice changed three times before, there are three links from Bob to Alice, not one. In the same way, a comment gives one link for each earlier message in the discussion. The networks ``answered`` and ``took_part`` below give one link for each person instead: there, Bob has one link to Alice for that change.

Links to oneself
    If Alice changes the same file twice, there is a link from Alice to Alice. ``sna.save_graph`` removes these links when ``self_loops=False``.

Which action a link describes
    The date, the text and the id of a link come from the later action: the one that creates the link.

Links and moments are different numbers
    The graph counts links. ``sna.time_analysis`` counts *moments of activity*: one for each person, moment and type of interaction. A commit that links Carol to three earlier commits is three links, but one moment. ``sna.type_stats`` gives their totals, also for each user. With ``interaction=0`` the moments are of who acts, and with ``interaction=1`` of who receives. The charts of the 2017 article show moments, and these two functions are there to reproduce them: new analysis is done outside the library, see :doc:`analysis`. To count links, use the rows of ``sna.graph_to_pandas_time_series``.

Dates are in UTC
    People work in different time zones. The time series and the saved GraphML file have all the dates in UTC, so that they can be compared. An action close to midnight can therefore be on another day than in the local time of the person. Dates without a time zone are read as UTC.

No links
    A network without links, for example of a repository with one commit, gives an empty time series, with the usual columns.

The end of a link
    ``endopen`` is only a year, the one in which you run the analysis. It is a number, not a date.


Two networks of people
---------------------------------------------

A message can say two different things: whom a person answers, and with whom they take part in a discussion. These are two networks, and they are never mixed.

.. list-table::
   :header-rows: 1
   :widths: 24 38 38

   * -
     - ``answered`` (the default)
     - ``took_part``
   * - Question
     - Who addresses whom?
     - Who takes part together with whom?
   * - Direction
     - Directed, from who acts to who is reached
     - Undirected
   * - A message links its author to
     - the person answered (*replied to*) and the people mentioned (*mentioned*). If they are the same person, only *replied to*
     - everybody who wrote before in the same discussion (*joined the discussion after*)
   * - A message that answers and mentions nobody
     - gives no link
     - gives the same links as any other message
   * - A change links its author to
     - everybody who changed the same item before (*changed the same item after*)
     - the same people, but the link is undirected
   * - A deletion also links its author to
     - everybody who changed what the platform deleted because of it (*deleted with it*)
     - the same people, but the link is undirected

In both networks:

* Each message or change gives one link for each person, also to oneself. With ``each_earlier=True`` it gives one for each earlier message or change, as in the 2017 article. The links *deleted with it* are different, see `OpenMetaDesign`_.
* Each link keeps its type, its date and its action.
* To invite and to remove people are not in these networks. They are in the full network, see `OpenMetaDesign`_.

**To compare platforms, use the network "took_part" on both**, with the same options. Not all the platforms have replies, and people do not use mentions in the same way everywhere. But on all of them you can see who wrote in the same discussion.

.. code-block:: python

   from platform_analysis import actions, github_data

   one = actions.people_network(
       actions.read_openmeta_actions("actions-example.json"),
       network="took_part")
   other = github_data.discussions_network(
       github_data.load_repository("repository.json"))

The GitHub network has only discussions, and the other one also has changes. To compare the discussions, count only the links of type *joined the discussion after* in both.

**A period.** With ``since="2026-03-01"`` and ``until="2026-03-31"`` there are only the links with a date in that period. Both days count, in UTC. The links are always calculated on the whole history, and then filtered: a message of March can have a link to a person who wrote in February. A person who did nothing in the period is there only if a link reaches them.

**Which rule a network uses** is written in the network, in ``graph.graph``, and in the GraphML file that ``sna.save_graph`` saves: ``network``, ``rule``, ``counting``, and ``since`` and ``until`` if you used them.

**Undirected links and time.** An undirected link does not say who acts, so in ``took_part`` each link has it in ``actor_id``. The time series uses it: its first column is always who acts, and with ``interaction=0`` the moments of activity belong to that person. With ``interaction=1`` both people receive, so each moment counts for both. If you change the names of the nodes, change ``actor_id`` too: if not, there is an error.

Today these networks work for OpenMetaDesign. For the discussions of GitHub issues and pull requests there is ``took_part``. The other functions for Git and GitHub follow the rules in their own sections, and their results do not change.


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

**Today: works.** See `Reading a GitHub repository`_ below.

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
* Bots are marked, not removed: their node has the kind ``bot``. Their links are the same as those of people, and do not have the context of the figure yet. Some programs use the account of a person: GitHub does not say it, so they are marked as people.

The code also adds a link from the owner to the person a pull request is assigned to, and uses the two rules for issues in the comments on the code of a pull request. GitHub lists pull requests among the issues too, so their general comments are counted as issue comments. The text of a review (*approved*, *changes requested*) is not read.


Reading a GitHub repository
---------------------------------------------

Reading and counting are separate. You read a repository once, into one file, and you can count from the file as many times as you want, without internet.

.. code-block:: python

   from platform_analysis import github_data, sna

   # Read, or continue if it stopped
   github_data.read_repository("owner/repository", "repository.json")

   # Count, without internet
   data = github_data.load_repository("repository.json")
   graph = github_data.repository_network(data)
   # Only until a date
   before = github_data.repository_network(data, until="2016-12-22")

   # Who took part in the same discussions, to compare with other platforms
   together = github_data.discussions_network(data, until="2016-12-22")

   # Links and moments of activity, by type
   links = sna.graph_to_pandas_time_series(before)
   print(links["type"].value_counts())
   moments = sna.time_analysis(links, "global", 0, "separated")
   print(sna.type_stats(moments, "global"))

**The token.** Reading needs a `GitHub token <https://github.com/settings/tokens>`_, in the environment variable ``GITHUB_TOKEN``. It is never written in the file. The code only reads from GitHub. Some lists can be refused, also for public repositories: it depends on the token and on your role in the repository. In our first real trial, a fine-grained token could not read the stars, the subscribers and the collaborators. The rest was read. It also needs ``git``, which gives the files that each commit changed.

**The time.** GitHub limits how much can be read in one hour. When it says to wait, the code waits, also for up to one hour, and then goes on. If the connection drops, or you stop it, do the same reading again with the same file: it continues where it stopped. A finished file is not read again.

**What is in the file.** Commits, issues, pull requests, all their comments, forks, stars, and the accounts with their type (*User*, *Bot* or *Organization*). E-mail addresses are never saved: in texts, there is *e-mail-removed* in their place, and a person whose name in Git is an e-mail address is called *Person 1 without a name*. **The file is not anonymous**: it has usernames, names from Git and all the texts.

**What cannot be read** does not stop the analysis. There is a warning at the end, both when you read and when you count:

* the lists that GitHub refuses: often the collaborators, which it shows only to those who can write in the repository, and with some tokens also the stars and the subscribers. The links do not change, but the people who are only in these lists are missing;
* the messages of deleted accounts. GitHub shows all of them as one account, *ghost*, so nobody knows how many people they are: they have no links;
* commits that have comments but that GitHub does not have any more. The comments still count among themselves.

**Until a date.** The whole day counts, in UTC. A pull request that was merged later counts as not merged. But GitHub gives some things only as they are today: the text of a message that was changed later, who is assigned, and the names of accounts. It does not say since when a person is a contributor, a collaborator or a subscriber: with a date, those who are in the network only for this are left out. Commits, issues and forks deleted later are missing.

**Several repositories.** Each network starts empty. To join several repositories, give the same graph each time: ``repository_network(data, graph=graph)``.

**Comparing with other platforms.** ``repository_network`` follows the rules of the 2017 article. ``discussions_network`` gives the network ``took_part``, see `Two networks of people`_. It has the general discussions of issues and pull requests, and who opens one writes its first message. It does not have the comments on commits and on the code of pull requests, nor commits, mentions and forks. Bots and organizations are there only with ``non_humans=True``. The names of its nodes are like ``person:anna``.

**The kind of each node** in ``repository_network`` is in ``kind``: ``person``, ``bot``, ``organization``, ``repository``, or ``unknown`` for a name that comes only from Git or from a mention.

You can still use ``github_analysis.github_analysis``, which reads and counts at the same time. It follows the same rules, but it keeps nothing, so it has to start again if it stops, and it needs more time.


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

**Answered**, directed:

.. image:: images/model/discourse-answered.svg
   :alt: Three posts by Alice, Bob and Carol. Bob replies to Alice, and Carol mentions Bob.

**Rule.** (a) Who replies to a post is linked to its author. (b) Who mentions a person is linked to that person.

**Took part together**, undirected:

.. image:: images/model/discourse-took-part.svg
   :alt: The same three posts. Alice, Bob and Carol are all linked to each other, without direction.

**Rule.** Each person who writes is linked to everybody who wrote before in the same topic.

**Today: partly.**

* The code does not make the two networks yet. ``discourse.discourse_topic_discussion_analysis`` puts everything in one directed network, for one topic, if you already have its posts: replies, mentions, and one link to the author of every earlier post.
* ``discourse.discourse_analysis``, which reads a whole site, stops with an error with the versions of NetworkX that the library needs.
* Also in that function, the first page of topics is skipped, and only the links of the last topic are returned.
* There are no automatic tests.


Mailman
---------------------------------------------

**Answered**, directed:

.. image:: images/model/mailman-answered.svg
   :alt: Three emails by Alice, Bob and Carol. Bob replies to Alice, and Carol replies to Bob and writes directly to Alice.

**Rule.** (a) Who replies to an email is linked to its author. (b) Who writes directly to a person (To or Cc) is linked to that person.

**Took part together**, undirected:

.. image:: images/model/mailman-took-part.svg
   :alt: The same three emails. Alice, Bob and Carol are all linked to each other, without direction.

**Rule.** Each person who writes is linked to everybody who wrote before in the same discussion.

**Today: planned.** ``mailman.mailman_analysis`` was written for Python 2 and stops with an error on Python 3. Even in that code there is only (b), and the address of the list itself is counted like a person. The replies and the second network were never written.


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

**Answered** (``answered``), directed:

.. image:: images/model/openmetadesign-answered.svg
   :alt: Activities, messages and a flow in OpenMetaDesign. Carol changes an activity after Alice, Alice mentions Bob, and Bob replies to Alice. Bob deletes activity 02, and the platform deletes flow 01, made by Carol, with it: Bob is linked to Carol, and the platform is linked to Bob and to Carol. A message by Carol that answers nobody has no link.

**Rule.** (a) Who replies to a message is linked to its author. (b) Who mentions a person is linked to that person. (c) Who changes an item is linked to everybody who changed it before. (d) When the platform acts because of a person, it is linked to that person. The platform acts, but it is not a person. (e) When a person deletes something and the platform deletes other things because of it, that person is linked to everybody who had changed those things.

**Took part together** (``took_part``), undirected:

.. image:: images/model/openmetadesign-took-part.svg
   :alt: The same activities, messages and flow. Alice, Bob and Carol are all linked by the discussion, and Alice and Carol by the activity that both changed. Bob deletes activity 02, and the platform deletes flow 01, made by Carol, with it: Bob and Carol are linked by this too, and the platform is linked to both. The links have no direction.

**Rule.** (a) Each person who writes is linked to everybody who wrote before in the same discussion. (b) Who changes an item is linked to everybody who changed it before. (c) When the platform acts because of a person, it is linked to that person. (d) When a person deletes something and the platform deletes other things because of it, that person is linked to everybody who had changed those things.

In the code, the types of (a) and (b) in ``took_part`` are *joined the discussion after* and *changed the same item after*. The type of the last rule, (e) in ``answered`` and (d) in ``took_part``, is *deleted with it*. Who invites a person is linked to that person only in the full network.

**Today: works.** The module ``actions`` reads the list of the actions of a project (who or what did what, on what, and when) and builds the two networks of people and the full network from it. The list is a JSON file in the format ``openmeta-actions``, version 0.1, of OpenMetaPlatform, on which OpenMetaDesign is built. It needs a version of the platform that can give this list, and only the owner and the admins of a project can get it. The code has automatic tests with small invented files. The reader was also tried with the list of one real, small project (13 actions, 2 people).

.. code-block:: python

   from platform_analysis import actions, sna

   data = actions.read_openmeta_actions("actions-example.json")

   # Only people: who answers whom, and who takes part with whom
   answered = actions.people_network(data)
   together = actions.people_network(data, network="took_part")
   # Only a period
   march = actions.people_network(
       data, since="2026-03-01", until="2026-03-31")
   # People and non-humans
   everyone = actions.people_network(
       data, non_humans=True, product="OpenMetaDesign")
   # People, non-humans and things
   full = actions.full_network(data, product="OpenMetaDesign")

   for first, second, link in everyone.edges(data=True):
       print(link["actor"], "-", link["type"], "-", everyone.nodes[second]["Label"])

   series = sna.graph_to_pandas_time_series(full)
   sna.save_graph(full, "full.graphml", self_loops=True)

You can try it with the file ``tests/data/actions-example.json`` of the source code. The last two lines that it prints are::

   OpenMetaDesign Actor (activity deleted) - changed the same item after - ben
   OpenMetaDesign Actor (activity deleted) - acted because of - ben

**Without a file.** If the actions are already in memory, use ``actions.load_openmeta_actions(data)``. It accepts a dict, or JSON as text or bytes (in UTF-8), and gives the same result, with the same checks. It writes no file and does not change the dict. Its errors and warnings say *the actions* in place of the name of the file.

**The networks of people.** To change an item is to create, edit, move or delete it, and the project itself is an item too. What happened stays in the network, also when its item is deleted later. Without ``non_humans=True`` there are only people, and no *acted because of*.

**Deleted with it.** If Carla deletes an activity, the platform also deletes the flows joined to it. If Dora made one of them, Carla is linked to Dora. For the reason, see `When the platform is between two people`_.

* The link goes from who deletes to everybody who had changed what was deleted with it. It has the action and the date of the person's deletion.
* There is one link for each person and deletion, also if many of their things are deleted, and also with ``each_earlier=True``.
* There is no such link to oneself, or to a person already linked by *changed the same item after* for the same deletion.
* The whole chain counts: if the platform deletes a flow, and then a contradiction because of the flow, who made the contradiction is linked too.
* All the actions of the chain must be deletions, and the platform must do all of them after the first. Other automatic actions do not give this link.
* The rule is only for the platform itself, not for bots, things that act or outside services: what they delete because of a person does not give this link.
* It is there with and without ``non_humans=True``. The links of the platform do not change. The full network does not have it, because there you can follow the causes.

**Two links for one automatic action.** With ``non_humans=True``, what the platform does by itself often gives two links to the same person. For example, Bob deletes an activity, and the platform deletes the flow that was joined to it, which Bob had made. The platform is linked to Bob because it *changed the same item after* him, and because it *acted because of* him. Both are right, and they say different things: the first is about the history of the flow, the second about the cause. They can also go to different people: if Alice had made the flow, the first link would go to Alice and the second to Bob, and Bob would also have a link *deleted with it* to Alice. So count the links of each type separately: all together, they make the platform look more active than it is.

**The full network** has people, non-humans, and what they act on (the project, its items and the discussions) as nodes. The type of a link is what was done: *created*, *edited*, *moved*, *deleted*, *commented*, *invited* or *removed*. There are also *mentioned*, *replied to*, *acted because of*, and one link *about* from each discussion to its item.

Nodes have a ``kind`` and a ``Label``:

* The name of a node is its kind and its id, for example ``person:anna`` or ``activity:act1``, so that nodes of different kinds never mix.
* The label of a person is the username, or the code if the file has codes. A deleted account has its id.
* Non-humans are all those who act and are not of kind ``person``: ``system`` (the platform and outside services), ``bot``, and ``thing`` (an object that acts, for example a sensor).
* The label of the platform is the name of the product and *Actor*: *OpenMetaDesign Actor*. The name comes from the option ``product``, or from the field ``product`` of the file. Files do not have this field yet: without both, it is the name of the platform.
* Outside services keep their own name: *Google Actor*.
* The label of a bot or of a thing that acts is its id.
* The project, the items and the discussions only have their id, because the file has no titles.

Links have the name of who acts in ``actor``. For a non-human there is also the context, which is what made it act: *OpenMetaDesign Actor (activity deleted)*, *Google Actor (address changed)*, *helper-1 (activity changed)*. There is no context if the file does not say the cause.

Limits:

* A person who only invites or removes people is not in the networks of people.
* The date of an edit that was saved several times is the date of the last save.
* The platform does not always know who did something. The networks leave these people out, and ``read_openmeta_actions`` and ``load_openmeta_actions`` give a warning.
* A reply to a message that is not in the file gives no *replied to* link.
* OpenMetaPlatform does not have replies in its discussions yet, so today a real file has no *replied to*: ``answered`` has only mentions and changes.
* OpenMetaPlatform does not have bots or things that act yet. The code for them was tested with invented lists.
* A mention is always read as the mention of a person, because the file only gives an id.


When the platform is between two people
---------------------------------------------

The platform often acts by itself because of what a person did. It creates a link between two people only when it carries the action of one person to the work of another person.

**It connects people.** Carla deletes an activity, and the platform deletes Dora's flow with it. Without the platform, Carla never touched Dora's work. There was an interaction between two people, and without a link it would be lost in a network with only people.

**It reads or adds to what a person did**, without connecting anybody new. The platform calculates the level of a contradiction when somebody adds it, or edits it to choose another of its two elements. To edit an activity does not calculate the level again. An outside service finds the place of an address. These give no new link between people. If somebody else had changed the same item before that person, the two are already linked by *changed the same item after*. For example, if Fay made the contradiction and Carla chooses another element for it, Carla has edited Fay's contradiction, so Carla is already linked to Fay.

.. list-table::
   :header-rows: 1
   :widths: 34 33 33

   * - What a person does
     - What happens by itself
     - Link between people
   * - Carla deletes an activity
     - The platform deletes Dora's flow with it
     - Carla to Dora, *deleted with it*
   * - Carla adds a contradiction
     - The platform calculates its level
     - No new link
   * - Carla chooses another element for Fay's contradiction
     - The platform calculates the level again
     - No new link. Carla is already linked to Fay, and to who else changed that contradiction before
   * - Carla changes the address of an activity
     - An outside service finds the place
     - No new link. Carla is already linked to who changed that activity before

In all these cases, who acts by itself is an actor when non-humans are shown, with ``non_humans=True``: the platform, or the outside service.

The rule is only for the platform. If a bot or an outside service deletes something because of a person, there is no link *deleted with it*.


YouTube, GitLab and BitBucket
---------------------------------------------

**Today: planned.** There is no code and no figure for them yet. For a Git repository on GitLab or BitBucket you can use the functions for Git, which only read the commits.


The figures
---------------------------------------------

The figures are drawn by the script ``doc/images/model/make_figures.py``, in the style of the figures of the 2017 article.
