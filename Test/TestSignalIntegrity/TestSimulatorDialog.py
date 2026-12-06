"""
TestSimulatorDialog.py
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

import unittest

from SignalIntegrity.App.SimulatorDialog import SimulatorDialog

class TestSimulatorDialogPlotLimits(unittest.TestCase):
    def setLimits(self,lower,upper):
        self.limits=(lower,upper)

    def applyLimits(self,lower,upper):
        self.limits=None
        SimulatorDialog.SetPlotLimits(self,self.setLimits,lower,upper)
        return self.limits

    def test_equal_finite_limits_expand_by_five_percent(self):
        self.assertEqual(self.applyLimits(10.,10.),(9.5,10.5))
        self.assertEqual(self.applyLimits(-10.,-10.),(-10.5,-9.5))

    def test_zero_and_tiny_limits_use_default_span(self):
        for value in (0.,1.e-300):
            with self.subTest(value=value):
                self.assertEqual(self.applyLimits(value,value),(-0.05,0.05))

    def test_non_finite_equal_limits_use_default_span(self):
        self.assertEqual(self.applyLimits(float('inf'),float('inf')),(-0.05,0.05))

    def test_non_equal_limits_are_unchanged(self):
        self.assertEqual(self.applyLimits(-2.,8.),(-2.,8.))
