"""The requirements are the packages that the code imports, and no others."""

import ast
import configparser
import os
import re
import sys
from glob import glob

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Packages whose name is not the name of the module they provide
MODULES = {"PyGithub": "github", "python-dateutil": "dateutil"}

# Modules that come with Python and are used here
STANDARD = {
    "collections", "copy", "datetime", "email", "io", "json", "mailbox", "os",
    "re",
    "shutil", "string", "subprocess", "sys", "tempfile", "time", "types",
    "unicodedata", "urllib",
    "uuid", "warnings"}


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def modules(lines):
    names = [re.split(r"[<>=]", line.strip())[0] for line in lines]
    return sorted(MODULES.get(name, name) for name in names if name)


def imported():
    found = set()
    for path in glob(os.path.join(ROOT, "platform_analysis", "*.py")):
        for node in ast.walk(ast.parse(read(path))):
            if isinstance(node, ast.Import):
                found.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                found.add(node.module.split(".")[0])
    return sorted(found - STANDARD)


def test_actions_needs_only_networkx():
    # For a light installation: pip install --no-deps platform_analysis networkx
    for name in ("__init__.py", "actions.py"):
        found = set()
        for node in ast.walk(ast.parse(read(
                os.path.join("platform_analysis", name)))):
            if isinstance(node, ast.Import):
                found.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                # The other modules of the library need more packages
                found.add("." * node.level + (node.module or "").split(".")[0])
        assert found - sys.stdlib_module_names <= {"networkx"}, name


@pytest.mark.usefixtures("repository")
def test_requirements_txt():
    assert modules(read("requirements.txt").splitlines()) == imported()


def test_setup_cfg():
    config = configparser.ConfigParser()
    config.read(os.path.join(ROOT, "setup.cfg"))
    lines = config["options"]["install_requires"].splitlines()
    assert modules(lines) == imported()


def test_setup_py():
    for node in ast.walk(ast.parse(read("setup.py"))):
        if isinstance(node, ast.keyword) and node.arg == "install_requires":
            assert modules(ast.literal_eval(node.value)) == imported()
            return
    raise AssertionError("install_requires not found")


MINIMUM = [
    "PyGithub>=2.11.0", "networkx>=3.7", "pandas>=3.1.2",
    "pydiscourse>=1.7.0", "python-dateutil>=4.0.0", "ratelimit>=2.2.1",
    "twitter>=1.19.6", "xmltodict>=1.1.1"]


def options_of_setup_py():
    for node in ast.walk(ast.parse(read("setup.py"))):
        if isinstance(node, ast.Call) and getattr(
                node.func, "id", None) == "setup":
            return {k.arg: k.value for k in node.keywords}


@pytest.mark.usefixtures("repository")
def test_minimum_versions_are_the_same_everywhere():
    config = configparser.ConfigParser()
    config.read(os.path.join(ROOT, "setup.cfg"))
    options = options_of_setup_py()
    assert sorted(read("requirements.txt").split()) == MINIMUM
    assert sorted(config["options"]["install_requires"].split()) == MINIMUM
    assert sorted(ast.literal_eval(options["install_requires"])) == MINIMUM
    assert config["options"]["python_requires"] == ">=3.12"
    assert ast.literal_eval(options["python_requires"]) == ">=3.12"
    assert read("requirements-dev.txt").split() == ["pytest>=9.2.0"]


def test_no_outdated_packaging_options():
    config = configparser.ConfigParser()
    config.read(os.path.join(ROOT, "setup.cfg"))
    assert "wheel" not in config
    assert "bdist_wheel" not in config
    assert "metadata" not in config
    assert "distutils" not in read("setup.py")
    # The README is the description of the package
    options = options_of_setup_py()
    assert options["long_description"].id == "long_description"
    assert options["long_description_content_type"].value == "text/markdown"
