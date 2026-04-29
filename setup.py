from setuptools import setup, find_packages
from pathlib import Path


HERE = Path(__file__).parent
README = (HERE / "README.md").read_text(encoding="utf-8") \
    if (HERE / "README.md").is_file() else ""


setup(
    name="pyprocontroller",
    version="0.1.0",
    description=(
        "Virtual Nintendo Switch Pro Controller library with pluggable "
        "backends (real nxbt on Linux, mock elsewhere)."
    ),
    long_description=README,
    long_description_content_type="text/markdown",
    author="AndrSator",
    license="MIT",
    python_requires=">=3.10",
    packages=find_packages(exclude=("tests", "tests.*", "examples", "examples.*")),
    include_package_data=True,
    install_requires=[
        # The adapter (live USB controller → virtual Switch controller)
        # is Linux-only by design — nxbt itself is Linux-only, so the
        # whole thing is moot on Windows/macOS. The marker keeps
        # `pip install` working on those platforms (evdev would fail
        # to build); the adapter just isn't usable there.
        'evdev; sys_platform == "linux"',
        # Used by adapter.py (the bundled CLI) for the live recording
        # UI and prettier log output. Pure Python, every platform.
        'rich',
    ],
    extras_require={
        # nxbt + its dbus stack only install on Linux. On other
        # platforms the mock backend is the only thing that runs, and
        # it has no extra deps.
        "linux": [
            'nxbt; sys_platform == "linux"',
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Operating System :: POSIX :: Linux",
        "Operating System :: Microsoft :: Windows",
        "Topic :: Games/Entertainment",
    ],
)
