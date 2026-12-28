Installation
=============================================

*platform_analysis* is available as a normal Python module on pypi_ that can be installed with:

:code:`pip install platform_analysis`

Only to read actions
---------------------------------------------

The module ``actions`` needs only NetworkX. To read a list of actions and build its networks, for example in a container, this is enough:

:code:`pip install --no-deps platform_analysis networkx`

The actions can come from a file, with ``actions.read_openmeta_actions``, or from memory, with ``actions.load_openmeta_actions``.

It needs a version of *platform_analysis* later than 0.31, because the module is not in the older ones. The other modules do not work with this installation. This includes ``sna``, which saves the GraphML files and makes the time series, because it needs pandas.


Source code
---------------------------------------------

Source code and development are hosted on GitHub_ under the LGPL-3.0-only license.

.. _pypi: https://pypi.python.org/pypi/platform_analysis/0.20
.. _GitHub: https://github.com/openp2pdesign/platform_analysis
