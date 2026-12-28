import re

from setuptools import setup

# read the contents of your README file
from pathlib import Path
this_directory = Path(__file__).parent
long_description = (this_directory / "README.md").read_text(
    encoding="utf-8")

# PyPI does not have the files of the repository: images and links in the
# README need complete addresses there
project = "openp2pdesign/platform_analysis"
long_description = re.sub(
    r"(!\[[^\]]*\]\()(?!https?://)",
    rf"\1https://raw.githubusercontent.com/{project}/master/",
    long_description)
long_description = re.sub(
    r"(\]\()(?!https?://)",
    rf"\1https://github.com/{project}/blob/master/",
    long_description)

setup(
    name='platform_analysis',
    packages=['platform_analysis'],
    python_requires='>=3.12',
    install_requires=[
        "PyGithub>=2.11.0",
        "networkx>=3.7",
        "python-dateutil>=4.0.0",
        "xmltodict>=1.1.1",
        "pandas>=3.1.2",
        "pydiscourse>=1.7.0",
        "ratelimit>=2.2.1",
        "twitter>=1.19.6"
    ],
    version='0.40',
    description='A Python library that rebuilds the networks of (open) collaboration on platforms like Git and GitHub, for Social Network Analysis',
    long_description=long_description,
    long_description_content_type='text/markdown',
    # The library is LGPL-3.0-only. mailman.py has code from an example of
    # NetworkX, which is BSD-3-Clause
    license_expression='LGPL-3.0-only AND BSD-3-Clause',
    license_files=['LICENSE.md', 'platform_analysis/NetworkX-LICENSE.txt'],
    author='Massimo Menichinelli',
    author_email='info@openp2pdesign.org',
    url='https://github.com/openp2pdesign/platform_analysis',
    download_url='https://github.com/openp2pdesign/platform_analysis/releases/tag/v0.40',
    keywords=['Git', 'Hg', 'Mercurial', 'SVN', 'Subversion',
              'GitHub', 'Twitter', 'Social Network Analysis', 'SNA'],
    classifiers=["Development Status :: 3 - Alpha",
                 "Topic :: Utilities",
                 "Environment :: Web Environment",
                 "Operating System :: OS Independent",
                 "Intended Audience :: Science/Research",
                 "Programming Language :: Python",
                 "Programming Language :: Python :: 3", ],
)
