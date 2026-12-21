"""Tests for the ``runexe`` launch prefix of ClawpackTestRunner.run_code
(clawpack/clawutil#210)

The "executable" and the launcher are small shell scripts, so these tests need
no Fortran build.  The executable records its working directory and arguments;
the launcher records that it ran, then execs the command it was given, the way
``mpiexec`` or ``env`` would.
"""

import os
import shutil
import stat
from pathlib import Path

import pytest

from clawpack.clawutil.test import ClawpackTestRunner

pytestmark = pytest.mark.skipif(shutil.which("sh") is None,
                                reason="needs a POSIX shell")


def _write_script(path: Path, body: str) -> Path:
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


@pytest.fixture
def runner(tmp_path):
    run_path = tmp_path / "run"
    run_path.mkdir()
    runner = ClawpackTestRunner(run_path, test_path=tmp_path)
    # Stands in for the compiled solver: note where and how it was run
    _write_script(run_path / runner.executable_name,
                  'pwd > ran_in.txt\necho "$#" > num_args.txt\n')
    return runner


@pytest.fixture
def launcher(tmp_path):
    # Stands in for mpiexec: record the call, then run the wrapped command
    log = tmp_path / "launcher.log"
    script = _write_script(tmp_path / "launch",
                           f'echo "$@" >> "{log}"\nexec "$@"\n')
    return script, log


def test_run_code_without_runexe(runner, launcher):
    _, log = launcher
    runner.run_code()

    assert not log.exists()
    assert (Path((runner.temp_path / "ran_in.txt").read_text().strip())
            .resolve() == runner.temp_path.resolve())
    assert (runner.temp_path / "num_args.txt").read_text().strip() == "0"


def test_run_code_with_runexe(runner, launcher):
    script, log = launcher
    runner.run_code(runexe=str(script))

    # The launcher ran exactly once, wrapping the absolute executable path
    calls = log.read_text().splitlines()
    assert calls == [os.path.abspath(runner.temp_path
                                     / runner.executable_name)]
    # ...and the executable still ran in the output directory with no
    # arguments added by the launcher
    assert (Path((runner.temp_path / "ran_in.txt").read_text().strip())
            .resolve() == runner.temp_path.resolve())
    assert (runner.temp_path / "num_args.txt").read_text().strip() == "0"


def test_run_code_with_multiword_runexe(runner, launcher):
    # A prefix with its own arguments, like "mpiexec -n 2", is split on
    # whitespace before launching
    script, log = launcher
    runner.run_code(runexe=f"{script} env")

    calls = log.read_text().splitlines()
    assert calls == ["env " + os.path.abspath(runner.temp_path
                                              / runner.executable_name)]
    assert (runner.temp_path / "num_args.txt").read_text().strip() == "0"
