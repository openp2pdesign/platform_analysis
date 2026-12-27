"""The files used by PyPI and by Read the Docs."""

import os
import re
import runpy
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GITHUB = "https://github.com/openp2pdesign/platform_analysis/blob/master/"
RAW = "https://raw.githubusercontent.com/openp2pdesign/platform_analysis/master/"


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def description(monkeypatch):
    """The description that setup.py gives to PyPI."""
    options = {}
    fake = types.ModuleType("setuptools")
    fake.setup = lambda **kwargs: options.update(kwargs)
    monkeypatch.setitem(sys.modules, "setuptools", fake)
    runpy.run_path(os.path.join(ROOT, "setup.py"))
    return options["long_description"]


def test_all_addresses_on_pypi_are_complete(monkeypatch):
    addresses = re.findall(r"\]\(([^)]*)\)", description(monkeypatch))
    assert addresses
    assert [a for a in addresses if not re.match("https?://", a)] == []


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


def test_read_the_docs_uses_files_that_exist():
    config = read(".readthedocs.yaml")
    assert re.search(r"^version: 2$", config, re.M)
    names = re.findall(r"(?:configuration|requirements): (\S+)", config)
    assert names == ["doc/conf.py", "doc/readthedocs-requirements.txt"]
    for name in names:
        assert os.path.isfile(os.path.join(ROOT, name)), name


def test_read_the_docs_installs_what_the_documentation_needs():
    config = read(".readthedocs.yaml")
    # Sphinx 9.2 needs Python 3.13, and nbsphinx needs pandoc
    assert re.search(r'^    python: "3\.13"$', config, re.M)
    assert re.search(r"^    - pandoc$", config, re.M)
    # conf.py takes the version from the installed package
    assert re.search(r"^    - method: pip\n      path: \.$", config, re.M)
