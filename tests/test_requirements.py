"""The requirements are the packages that the code imports, and no others."""

import ast
import configparser
import os
import re
from glob import glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Packages whose name is not the name of the module they provide
MODULES = {"PyGithub": "github", "python-dateutil": "dateutil"}

# Modules that come with Python and are used here
STANDARD = {
    "collections", "datetime", "email", "io", "json", "mailbox", "os", "re",
    "shutil", "string", "subprocess", "sys", "time", "unicodedata", "urllib",
    "uuid"}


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


def test_minimum_versions():
    config = configparser.ConfigParser()
    config.read(os.path.join(ROOT, "setup.cfg"))
    # The first versions that work with numpy 2
    for minimum in ("pandas>=2.2.2", "networkx>=3.2"):
        assert minimum in read("requirements.txt").splitlines()
        assert minimum in config["options"]["install_requires"].split()
    assert config["options"]["python_requires"] == ">=3.9"
    assert "python_requires='>=3.9'" in read("setup.py")
