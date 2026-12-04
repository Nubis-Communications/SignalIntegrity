"""
conftest.py

Isolates test preferences and keeps successful subtest output concise.
"""

# Copyright (c) 2018-2020 Teledyne LeCroy, Inc.
# Copyright (c) 2021-2025 Nubis Communications, Inc.
# Copyright (c) 2026 Ciena, Inc.
# All rights reserved worldwide.
#
# This file is part of SignalIntegrity.
#
# SignalIntegrity is free software: You can redistribute it and/or modify it under the terms
# of the GNU General Public License as published by the Free Software Foundation, either
# version 3 of the License, or any later version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY;
# without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
# See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along with this program.
# If not, see <https://www.gnu.org/licenses/>
import os
import shutil
import tempfile
import pytest

_workerId = os.environ.get('PYTEST_XDIST_WORKER')
_originalPreferences = os.environ.get('SIGNALINTEGRITY_PREFERENCES')

if _workerId is not None:
    # Each xdist worker is a full process, so keep numpy/BLAS and SignalIntegrity's own process
    # pool single-threaded to avoid oversubscribing the CPU. Must run before numpy is imported.
    for _name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS',
                  'NUMEXPR_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS', 'SIGNALINTEGRITY_NUM_WORKERS'):
        os.environ.setdefault(_name, '1')

# Isolate before test collection: serial tests also save changed preferences to disk.
from SignalIntegrity.App.Preferences import Preferences
_sharedPreferences = Preferences.ResolveFileName()
_workerDir = tempfile.mkdtemp(prefix='si_pytest_' + (_workerId or 'serial') + '_')
_workerPreferences = os.path.join(_workerDir, 'preferences.xml')
if os.path.isfile(_sharedPreferences):
    shutil.copy2(_sharedPreferences, _workerPreferences)
os.environ[Preferences.envVar] = _workerPreferences

if _workerId is not None:
    _preferences = Preferences(_workerPreferences)
    _preferences['Calculation.AllowParallelization'] = True
    _preferences['Calculation.AllowMaximumImpulseResponseLength'] = True
    _preferences['Cache.NumberOfFiles'] = 10
    _preferences.SaveToFile()

def pytest_configure(config):
    config.addinivalue_line('markers', 'gui: Tk GUI test from the TestGui package')

@pytest.hookimpl(tryfirst=True)
def pytest_report_teststatus(report,config):
    if (report.when == 'call' and report.passed and
            report.__class__.__name__ == 'SubtestReport' and config.option.verbose <= 0):
        return 'subtests passed','',''

def pytest_collection_modifyitems(config, items):
    # TestAll.py re-exports the TestGui classes, so mark them by their defining module. Tk is not
    # reliable inside pytest-xdist workers on Windows, so run them separately:
    #   python -m pytest -n auto --dist loadscope -m "not gui"
    #   python -m unittest Test.TestSignalIntegrity.TestGui
    for item in items:
        cls = getattr(item, 'cls', None)
        if cls is not None and cls.__module__.split('.')[0] == 'TestGui':
            item.add_marker('gui')

def pytest_unconfigure(config):
    if _originalPreferences is None:
        os.environ.pop(Preferences.envVar,None)
    else:
        os.environ[Preferences.envVar]=_originalPreferences
    shutil.rmtree(_workerDir, ignore_errors=True)
