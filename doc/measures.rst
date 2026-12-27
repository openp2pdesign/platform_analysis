The measures of a network
=============================================

The module ``measures`` calculates the results for the Networks view: how each person is connected, which communities there are, and which people have similar links. It starts from a list of actions, and uses one of the two networks of people, ``answered`` or ``took_part``: see :doc:`interactions`.

.. code-block:: python

   import json
   from platform_analysis import actions, measures

   data = actions.read_openmeta_actions("actions-example.json")
   result = measures.network_results(data, network="answered")
   print(json.dumps(result, indent=1))


Each person
---------------------------------------------

Links to oneself never count. "Follows the direction" is only about ``answered``: the network ``took_part`` has no direction.

.. list-table::
   :header-rows: 1
   :widths: 18 58 24

   * - Measure
     - What it says
     - Follows the direction?
   * - ``degree``
     - With how many different people a person has a link.
     - No, both directions count
   * - ``given``
     - How many different people this person reached.
     - Yes, only in ``answered``
   * - ``received``
     - How many different people reached this person.
     - Yes, only in ``answered``
   * - ``interactions``
     - How many links a person has in all, also many with the same person.
     - No, both directions count
   * - ``betweenness``
     - How often a person is on the shortest way between two others.
     - Yes
   * - ``pagerank``
     - How much a person is reached by people who are themselves reached by many.
     - Yes
   * - ``closeness``
     - How few steps the others need to reach a person.
     - Yes
   * - ``eigenvector``
     - How much a person is linked to people who have many links themselves.
     - No, never

Some details:

* The number of links between two people changes only ``interactions`` and the communities. For all the other measures, one link or ten are the same.
* The values are those of networkx. Betweenness is between 0 and 1, and the values of PageRank add up to 1.
* If a network has separate parts, ``closeness`` counts less for people in small parts. ``eigenvector`` is above 0 only in the part with the strongest links, or in more than one if they are equal.
* Numbers have six significant digits.

**Who is in the results.** Everybody who acted, was invited or was mentioned in the file. Who was removed and never acted is not there, unless a link reaches them. People without links are in their own list, ``withoutLinks``: they have 0 for what is counted, and ``null`` for the other measures. They do not change the values of the others.


Communities
---------------------------------------------

A community is a group of people who have more links among themselves than with the others. Its number is in ``community``: 1 is the largest group. The direction does not count, and the number of links does.

The method is Louvain. It starts from a random order, which here is always the same, so the same data always give the same communities. **The resolution is the one of Gephi**: 1 is the usual value, a lower one gives more and smaller communities, and a higher one gives fewer and larger ones. In networkx it is the inverse: 2 in Gephi is 0.5 in networkx.


Similarity
---------------------------------------------

Two people are similar if they have links with the same people, also if they have no link with each other. The value is the one of Jaccard: how many people both have a link with, divided by how many at least one of them has a link with. 1 means exactly the same people. The direction does not count. Pairs with 0 are not in the result.


Choices
---------------------------------------------

.. code-block:: python

   result = measures.network_results(
       data,
       network="took_part",       # or "answered", the default
       kinds="discussions",       # or "changes", or "all", the default
       non_humans=False,          # True: also bots, things and the platform
       resolution=1,
       since="2026-03-01", until="2026-03-31",
       periods=[("2026-03-01", "2026-03-04"), ("2026-03-05", None)],
       details_in_periods=False)  # True: also communities and similarity

* ``since`` and ``until`` are the whole period: without them, it is all the history.
* ``periods`` are more periods, calculated in the same request. Each one has its own people and links. They have no communities and no similarity, unless you ask with ``details_in_periods=True``.
* A period only chooses the links by their date: a link can lead to a person who acted before.
* The links *acted because of*, of non-humans, are only in ``kinds="all"``.


The result
---------------------------------------------

The result is a dict, ready for JSON, in the format ``openmeta-network``, version 0.1.

.. list-table::
   :header-rows: 1
   :widths: 28 72

   * - Field
     - Content
   * - ``format``, ``formatVersion``
     - ``openmeta-network`` and ``0.1``
   * - ``network``, ``directed``
     - ``answered`` or ``took_part``, and if it has a direction
   * - ``counting``
     - How links are counted: ``once per person``
   * - ``kinds``, ``nonHumans``, ``resolution``
     - The choices
   * - ``period``
     - ``since`` and ``until``, or ``null`` for no limit
   * - ``people``
     - Who has links: ``node``, ``id``, ``kind``, the measures and ``community``
   * - ``withoutLinks``
     - Who has no links, with the same fields
   * - ``links``
     - One for each pair of people and kind (``discussions``, ``changes`` or ``causes``). ``numbers`` has the links from the first person to the second, and from the second to the first. ``first`` and ``last`` are dates, in UTC
   * - ``similarity``
     - Pairs of ``people``, with their ``value``
   * - ``periods``
     - For each period: ``period``, ``people``, ``withoutLinks``, ``links`` and ``similarity``

* ``id`` is the id, or the code, of the file. Links and similarity use ``node``, for example ``person:anna``, because a person and the platform could have the same id.
* There are never usernames.
* In ``took_part`` the links have no direction. There, ``numbers`` only says who of the two came after the other.
* *Replied to* and *mentioned* are both ``discussions``.
* ``community`` and ``similarity`` are ``null`` when they were not calculated.
