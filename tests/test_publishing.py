"""The files used by PyPI and by Read the Docs."""

import json
import os
import re
import runpy
import sys
import types
from glob import glob

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GITHUB = "https://github.com/openp2pdesign/platform_analysis/blob/master/"
RAW = "https://raw.githubusercontent.com/openp2pdesign/platform_analysis/master/"


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def options_of_setup(monkeypatch):
    """The options that setup.py gives to setuptools."""
    options = {}
    fake = types.ModuleType("setuptools")
    fake.setup = lambda **kwargs: options.update(kwargs)
    monkeypatch.setitem(sys.modules, "setuptools", fake)
    runpy.run_path(os.path.join(ROOT, "setup.py"))
    return options


def description(monkeypatch):
    """The description that setup.py gives to PyPI."""
    return options_of_setup(monkeypatch)["long_description"]


def test_all_addresses_on_pypi_are_complete(monkeypatch):
    addresses = re.findall(r"\]\(([^)]*)\)", description(monkeypatch))
    assert addresses
    assert [a for a in addresses if not re.match("https?://", a)] == []


@pytest.mark.usefixtures("repository")
def test_images_and_links_on_pypi_lead_to_files_that_exist(monkeypatch):
    text = description(monkeypatch)
    images = re.findall(r"!\[[^\]]*\]\(" + re.escape(RAW) + r"([^)]*)\)", text)
    links = re.findall(r"\]\(" + re.escape(GITHUB) + r"([^)]*)\)", text)
    assert "doc/images/model/git.svg" in images
    assert "CHANGELOG.md" in links
    for name in images + links:
        assert os.path.isfile(os.path.join(ROOT, name)), name


def test_only_the_addresses_change_on_pypi(monkeypatch):
    text = description(monkeypatch)
    assert text.replace(RAW, "").replace(GITHUB, "") == read("README.md")


@pytest.mark.usefixtures("repository")
def test_read_the_docs_uses_files_that_exist():
    config = read(".readthedocs.yaml")
    assert re.search(r"^version: 2$", config, re.M)
    names = re.findall(r"(?:configuration|requirements): (\S+)", config)
    assert names == ["doc/conf.py", "doc/readthedocs-requirements.txt"]
    for name in names:
        assert os.path.isfile(os.path.join(ROOT, name)), name


@pytest.mark.usefixtures("repository")
def test_read_the_docs_installs_what_the_documentation_needs():
    config = read(".readthedocs.yaml")
    # Sphinx 9.2 needs Python 3.13, and nbsphinx needs pandoc
    assert re.search(r'^    python: "3\.13"$', config, re.M)
    assert re.search(r"^    - pandoc$", config, re.M)
    # conf.py takes the version from the installed package
    assert re.search(r"^    - method: pip\n      path: \.$", config, re.M)


@pytest.mark.usefixtures("repository")
def test_the_version_is_the_same_everywhere(monkeypatch):
    options = options_of_setup(monkeypatch)
    version = options["version"]
    assert options["download_url"].endswith("/releases/tag/v" + version)
    citation = read("CITATION.cff")
    assert '\nversion: "%s"\n' % version in citation
    released = re.search(r"^date-released: (\S+)$", citation, re.M).group(1)
    assert "\n## %s - %s\n" % (version, released) in read("CHANGELOG.md")
    for name in ("README.md", "doc/p_a.bib"):
        assert "(version %s)" % version in read(name), name


@pytest.mark.usefixtures("repository")
def test_zenodo_has_the_same_metadata_as_the_citation():
    zenodo = json.loads(read(".zenodo.json"))
    # Only the part about the software, not the article in the references
    citation = read("CITATION.cff").split("\nreferences:\n")[0]
    authors = re.findall(
        r'^  - family-names: "(.+)"\n    given-names: "(.+)"\n'
        r'    orcid: "https://orcid\.org/(.+)"$', citation, re.M)
    assert len(authors) == citation.count("family-names:") > 0
    assert zenodo["creators"] == [
        {"name": "%s, %s" % (family, given), "orcid": orcid}
        for family, given, orcid in authors]
    license_name = re.search(r"^license: (\S+)$", citation, re.M).group(1)
    assert zenodo["license"] == license_name
    keywords = re.search(r"^keywords:\n((?:  - .+\n?)+)", citation, re.M)
    assert zenodo["keywords"] == re.findall(
        r"^  - (.+)$", keywords.group(1), re.M)


@pytest.mark.usefixtures("repository")
def test_zenodo_has_the_grant_and_takes_the_rest_from_the_release():
    zenodo = json.loads(read(".zenodo.json"))
    # Zenodo refuses a new version without the grant of the European Union
    assert {"id": "10.13039/501100000780::688241"} in zenodo["grants"]
    from_the_release = {
        "title", "version", "date", "publication_date", "description",
        "communities", "related_identifiers"}
    assert from_the_release & set(zenodo) == set()


def test_the_license_is_the_same_everywhere(monkeypatch):
    options = options_of_setup(monkeypatch)
    # The library, and the code of NetworkX in mailman.py
    assert options["license_expression"] == "LGPL-3.0-only AND BSD-3-Clause"
    # The old labels cannot be used together with license_expression
    assert "license" not in options
    assert [c for c in options["classifiers"] if "License" in c] == []
    section = read("README.md").split("## License")[1].split("##")[0]
    assert "LGPL-3.0-only" in section
    assert "BSD-3-Clause" in section
    assert "mailman.py" in section


def test_the_package_has_all_the_licenses(monkeypatch):
    # mailman.py has code from an example of NetworkX
    names = options_of_setup(monkeypatch)["license_files"]
    assert names == ["LICENSE.md", "platform_analysis/NetworkX-LICENSE.txt"]
    for name in names:
        assert os.path.isfile(os.path.join(ROOT, name)), name


def test_no_empty_raw_blocks_in_the_documentation():
    for path in glob(os.path.join(ROOT, "doc", "*.rst")):
        for block in re.findall(r"^\.\. raw:: html\n+(.*)", read(path), re.M):
            assert block.startswith(" "), path


@pytest.mark.usefixtures("repository")
def test_the_license_has_the_same_words_in_the_files():
    headers = [path for path in glob(
        os.path.join(ROOT, "platform_analysis", "*.py")) if read(path)]
    assert len(headers) >= 8
    for path in headers:
        assert "\n# License: LGPL-3.0-only\n" in read(path), path
    for name in ("install.rst", "tutorial.rst"):
        assert "LGPL-3.0-only" in read(os.path.join("doc", name)), name
