Analysing a network
=============================================

*platform_analysis* rebuilds the networks: who interacts with whom, when, and in which way. Each network follows a rule that is written in :doc:`interactions`, so that you can cite it.

It does not measure them. It has no centralities (for example betweenness or PageRank), no communities and no similarity between people. For those, save the network as a GraphML file, and open it with an established library or program:

* `graph-tool <https://graph-tool.skewed.de/>`_
* `NetworkX <https://networkx.org/>`_
* `igraph <https://igraph.org/>`_
* `Gephi <https://gephi.org/>`_, which has windows and needs no code


Save the network
---------------------------------------------

.. code-block:: python

   from platform_analysis import actions, sna

   data = actions.read_openmeta_actions("actions-example.json")
   graph = actions.people_network(data, network="answered")
   sna.save_graph(graph, "answered.graphml", self_loops=False)

``self_loops=False`` removes the links from a person to themselves, also from ``graph``. The networks of Git and GitHub are saved in the same way.


Open it with graph-tool
---------------------------------------------

graph-tool is not installed with *platform_analysis*, and ``pip install`` is not enough: see `how to install it <https://graph-tool.skewed.de/installation.html>`_. It can be in another Python environment, because it only needs the file.

.. code-block:: python

   from graph_tool.all import betweenness, load_graph, remove_parallel_edges

   graph = load_graph("answered.graphml")
   # One link for each pair of people, in each direction
   remove_parallel_edges(graph)

   between, _ = betweenness(graph)
   for person in graph.vertices():
       print(graph.vp.Label[person], between[person])

With the file ``tests/data/actions-example.json`` of the source code, it prints::

   anna 0.5
   ben 0.0
   carla 0.0


Before you measure
---------------------------------------------

Several links between the same two people
    There is one link for each interaction, so two people can have many. Many measures give other values if you keep all of them. Decide what you need, and write it with your results. In NetworkX, open the file with ``networkx.read_graphml("answered.graphml", force_multigraph=True)`` to keep them all.

Direction
    ``took_part`` is undirected. The other networks are directed, from who acts to who is reached.

The rule of the network
    The networks of the module ``actions``, and ``github_data.discussions_network``, have their rule in the file: ``network``, ``rule`` and ``counting``. NetworkX reads them in ``graph.graph``. graph-tool puts them on one of the links, so read them in the file itself.

What to write
    The version of *platform_analysis*, the network and its options, and the library that you used for the measures, with its version.


Activity over time
---------------------------------------------

The module ``sna`` counts the activity over time, with ``time_analysis`` and ``type_stats``. These functions are there to reproduce the charts of the 2017 article, see :doc:`research`. New analysis is done outside the library.
