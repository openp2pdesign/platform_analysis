![](doc/images/platform_analysis_logo_100.png)

[![PyPI version](https://badge.fury.io/py/platform_analysis.svg)](https://badge.fury.io/py/platform_analysis) [![Documentation Status](https://readthedocs.org/projects/platform-analysis/badge/?version=latest)](http://platform-analysis.readthedocs.io/en/latest/?badge=latest)

*platform_analysis* is a Python library for studying (open) collaboration on platforms. It reads what people do together, for example in a Git repository or in a GitHub discussion, and turns it into a network of interactions over time, ready for Social Network Analysis.

**About the name.** *open_platform_analysis* would describe the library better, because it studies open collaboration. The name stays *platform_analysis* because publications cite it.

## What it does, and what it does not

**It rebuilds the networks**: who interacts with whom, when, and in which way. The rules are written in [How interactions are counted](doc/interactions.rst), so that you can cite them.

**It does not measure them.** There are no centralities, communities or similarity between people. For those, save the network as GraphML and open it with an established library: [graph-tool](https://graph-tool.skewed.de/), [NetworkX](https://networkx.org/), [igraph](https://igraph.org/) or [Gephi](https://gephi.org/).

```python
from platform_analysis import actions, sna

data = actions.read_openmeta_actions("actions-example.json")
graph = actions.people_network(data, network="answered")
sna.save_graph(graph, "answered.graphml", self_loops=False)
```

Then, with graph-tool, which is installed separately:

```python
from graph_tool.all import betweenness, load_graph, remove_parallel_edges

graph = load_graph("answered.graphml")
remove_parallel_edges(graph)  # one link for each pair, in each direction
between, _ = betweenness(graph)
for person in graph.vertices():
    print(graph.vp.Label[person], between[person])
```

The page [Analysing a network](doc/analysis.rst) says what to check before you measure.

The activity over time in the module `sna` is there to reproduce the charts of the 2017 article. New analysis is done outside the library.

## How it works

Each person is a node. Each interaction is a link, from the person who acts to the person who is reached.

In **Git**, each person is linked to everyone who changed the same file before:

![Three commits by Alice, Bob and Carol. Each person is linked to who changed the same file before.](doc/images/model/git.svg)

In **GitHub issues**, each person is linked (a) to everyone who wrote before in the discussion, and (b) to the people they mention:

![An issue by Alice and two comments by Bob and Carol, with links to earlier participants and to mentioned people.](doc/images/model/github-issues.svg)

For **OpenMetaDesign** there are two networks of people: `answered` (who answers or mentions whom) and `took_part` (who takes part in the same discussion). The discussions of GitHub can give `took_part` too. **To compare platforms, use `took_part` on both**: see [How interactions are counted](doc/interactions.rst).

## Platforms

| Platform | Today |
|---|---|
| Git | works |
| GitHub issues | works |
| GitHub pull requests | partly: checks are planned |
| Mercurial, Subversion | partly: the history is read, but there are no links yet |
| Discourse | partly: one topic works, a whole site does not |
| Twitter | partly: needs version 1.1 of the Twitter API, not tested with the real service |
| Mailman | planned: the old code does not run on Python 3 |
| OpenMetaDesign | works, from the list of actions that the platform gives for a project |
| YouTube, GitLab, BitBucket | planned: there is no code yet |

The page [How interactions are counted](doc/interactions.rst) explains the rules, the figures and the limits for each platform.

## Install

You need Python 3.12 or later. The published version is on PyPI:

`pip install platform_analysis`

To install the version in this folder:

`pip install .`

## Run the tests

From this folder. The tests use small invented data and no internet, but they need `git`.

```
pip install . -r requirements-dev.txt
python -m pytest
```

## Documentation

[http://platform-analysis.readthedocs.io/en/latest/](http://platform-analysis.readthedocs.io/en/latest/)

To build it on your computer you need Python 3.13 or later (for Sphinx) and [pandoc](https://pandoc.org/):

```
pip install . -r doc/readthedocs-requirements.txt
python -m sphinx doc doc/_build/html
```

## Publish a version

For the maintainer. GitHub publishes the packages on PyPI, with the workflow [publish.yml](.github/workflows/publish.yml). It uses [trusted publishing](https://docs.pypi.org/trusted-publishers/), so there is no password or key.

Only once:

* On PyPI, in the settings of the project, under *Publishing*, add a GitHub publisher: owner `openp2pdesign`, repository `platform_analysis`, workflow `publish.yml`, environment `pypi`.
* On GitHub, in the settings of the repository, create the environment `pypi`. If you add yourself as a required reviewer, nothing is published until you approve it.

For each version:

1. Write the new version in `setup.py` (also in `download_url`), `CITATION.cff`, `CHANGELOG.md`, and in the citations of this file, `doc/research.rst` and `doc/p_a.bib`.
2. Merge into `master`, and publish a release on GitHub with the tag `v` and the version, for example `v0.40`. The workflow starts by itself.

You can also start it by hand, for a tag that already exists: *Actions*, *Publish on PyPI*, *Run workflow*, from `master`. This is needed for `v0.40`, because that tag is older than the workflow.

The workflow stops if the tag is not the version in `setup.py`, if the version is already on PyPI, or if a test fails. A version on PyPI cannot be replaced: to correct it, publish a new one.

Zenodo archives each GitHub release. It takes the metadata from [.zenodo.json](.zenodo.json), not from [CITATION.cff](CITATION.cff), so change both files together. Title, version, date and description are not in `.zenodo.json`, because Zenodo takes them from the release.

Write new funding in `.zenodo.json`, in the *Credits* of this file and in `doc/credits.rst`.

## How to cite

For the method, cite the article:

> Menichinelli, M. (2017). A data-driven approach for understanding Open Design. Mapping social interactions in collaborative processes on GitHub. *The Design Journal*, *20*(sup1), S3643–S3658. https://doi.org/10.1080/14606925.2017.1352869

For the software, cite the version that you used. For version 0.40:

> Menichinelli, M. (2026). platform_analysis (version 0.40) [computer software]. https://doi.org/10.5281/zenodo.598290

This DOI leads to the newest version. Each version also has its own DOI on Zenodo: use that one when the exact version matters.

For version 0.2:

> Menichinelli, M. (2017). openp2pdesign/platform_analysis: v0.2: EAD12|2017 Design for Next - Rome [computer software]. https://doi.org/10.5281/zenodo.399292

BibTeX files: [article](doc/dfn.bib), [software](doc/p_a.bib). Results made with versions 0.2 and 0.31 can differ from the current ones: see [CHANGELOG.md](CHANGELOG.md).

## License

[LGPL-3.0-only](https://www.gnu.org/licenses/lgpl-3.0.en.html): version 3 of the GNU Lesser General Public License, and no other version.

The module `mailman.py` has code from an example of NetworkX, under the [BSD-3-Clause](platform_analysis/NetworkX-LICENSE.txt) license. For this reason the label of the package is `LGPL-3.0-only AND BSD-3-Clause`.

The figures use the font IBM Plex Sans, by IBM, under the [SIL Open Font License 1.1](doc/images/model/IBMPlexSans-LICENSE.txt). The font is inside each figure.

## Credits

From January 2016 to January 2018, this work was part of the project MAKE-IT, at IAAC | Fab City Research Lab, and received funding from the Horizon 2020 Programme of the European Union under grant agreement n° 688241 (https://cordis.europa.eu/project/id/688241). Versions 0.1 and 0.2 are from this period. The work before and after it did not receive this funding. This publication reflects only the author's view and the Union is not liable for any use that may be made of the information contained therein.

[![](doc/images/from_30.png)](https://ec.europa.eu/digital-agenda/en/news/22-new-caps-projects-horizon-2020)
