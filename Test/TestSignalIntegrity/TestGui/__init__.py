"""GUI layout, display scaling, indicator, and theme regression tests."""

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
import sys

if sys.platform.startswith('linux'):
    os.environ['XMODIFIERS'] = '@im=none'

from .TestDisplayScaling import TestDisplayScaling
from .TestTheme import TestTheme
from .TestEquationsDialog import TestEquationsDialog
from .TestSelectionIndicators import TestSelectionIndicators
from .TestSchematicPages import TestResultsDockCascade,TestSchematicPages
