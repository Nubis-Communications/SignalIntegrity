"""
TestResultsCache.py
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
import os
import pickle
import shutil
import tempfile
from unittest.mock import patch

from SignalIntegrity.Lib.ResultsCache import ResultsCache
from SignalIntegrity.Lib.ResultsCache import LinesCache
from SignalIntegrity.Lib.Parsers.SimulatorNumericParser import SimulatorNumericParser
from SignalIntegrity.Lib.Parsers.VirtualProbeNumericParser import VirtualProbeNumericParser
from SignalIntegrity.Lib.FrequencyDomain.FrequencyList import EvenlySpacedFrequencyList
from SignalIntegrity.Lib.TimeDomain.Filters.TransferMatricesProcessor import TransferMatricesProcessor
from SignalIntegrity.Lib.TimeDomain.Waveform.DependentWaveform import DependentWaveform
from SignalIntegrity.Lib.TimeDomain.Waveform.TimeDescriptor import TimeDescriptor
from SignalIntegrity.Lib.TimeDomain.Waveform.Waveform import Waveform

class _CacheProbe(ResultsCache):
    """minimal ResultsCache used to exercise the cache versioning behavior"""
    check_times = False
    keep_extra_file_for_archive = False
    def __init__(self, filename):
        ResultsCache.__init__(self, 'Probe', filename)
    def HashValue(self, stuffToHash=''):
        return ResultsCache.HashValue(self, 'probe')

class TestResultsCache(unittest.TestCase):
    def setUp(self):
        self.tempDir = tempfile.mkdtemp()
        self.base = os.path.join(self.tempDir, 'proj')
    def tearDown(self):
        shutil.rmtree(self.tempDir, ignore_errors=True)
    def testCurrentCacheRoundTrips(self):
        """A cache written and read by the current code must round-trip."""
        writer = _CacheProbe(self.base)
        self.assertFalse(writer.CheckCache(), 'no cache should exist yet')
        writer.payload = [1, 2, 3]
        writer.CacheResult(['payload'])
        reader = _CacheProbe(self.base)
        self.assertTrue(reader.CheckCache(), 'current cache should load')
        self.assertEqual(reader.payload, [1, 2, 3])
    def testUnstampedOldCacheIgnored(self):
        """An old cache file with no version stamp must be ignored, not loaded."""
        writer = _CacheProbe(self.base)
        self.assertFalse(writer.CheckCache())
        writer.payload = [1, 2, 3]
        writer.CacheResult(['payload'])
        fileName = writer._FileName()
        # re-write the file in the legacy format: hash then dict, with no
        # leading version stamp.
        with open(fileName, 'rb') as f:
            pickle.load(f)                     # discard the version stamp
            legacyHash = pickle.load(f)
            legacyDict = pickle.load(f)
        with open(fileName, 'wb') as f:
            pickle.dump(legacyHash, f, 2)
            pickle.dump(legacyDict, f, 2)
        reader = _CacheProbe(self.base)
        self.assertFalse(reader.CheckCache(),
                         'an unstamped legacy cache must be treated as a miss')
    def testWrongVersionCacheIgnored(self):
        """A cache file stamped with a different version must be ignored."""
        writer = _CacheProbe(self.base)
        self.assertFalse(writer.CheckCache())
        writer.payload = [1, 2, 3]
        writer.CacheResult(['payload'])
        fileName = writer._FileName()
        with open(fileName, 'rb') as f:
            pickle.load(f)
            goodHash = pickle.load(f)
            goodDict = pickle.load(f)
        with open(fileName, 'wb') as f:
            pickle.dump(ResultsCache.cacheStructureVersion + 1000, f, 2)
            pickle.dump(goodHash, f, 2)
            pickle.dump(goodDict, f, 2)
        reader = _CacheProbe(self.base)
        self.assertFalse(reader.CheckCache(),
                         'a cache with a mismatched version must be treated as a miss')

    def testTransferMatrixCacheTracksProbeAndSourceOrder(self):
        lines = [
            'voltagesource V1 1', 'currentsource V2 1',
            'device R 2 R 50', 'connect V1 1 R 1', 'connect V2 1 R 2',
            'voltageoutput A R 1', 'eyeprobe B R 2']
        original = SimulatorNumericParser([0.], cacheFileName=self.base).AddLines(lines)
        originalMatrix = original.TransferMatrices()[0]
        same = SimulatorNumericParser([0.], cacheFileName=self.base).AddLines(lines)
        self.assertTrue(same.CheckCache())
        reorderedDevices = lines[:2] + [lines[3], lines[2]] + lines[4:]
        same = SimulatorNumericParser([0.], cacheFileName=self.base).AddLines(reorderedDevices)
        self.assertTrue(same.CheckCache())
        for reordered in (lines[:-2] + lines[-2:][::-1],
                          lines[1::-1] + lines[2:]):
            with self.subTest(lines=reordered):
                cached = SimulatorNumericParser([0.], cacheFileName=self.base).AddLines(reordered)
                self.assertFalse(cached.CheckCache())
                actual = cached.TransferMatrices()[0]
                expected = SimulatorNumericParser([0.]).AddLines(reordered).TransferMatrices()[0]
                self.assertNotEqual(actual, originalMatrix)
                for actualRow, expectedRow in zip(actual, expected):
                    for actualValue, expectedValue in zip(actualRow, expectedRow):
                        self.assertAlmostEqual(actualValue, expectedValue)
                original.TransferMatrices()

    def testVirtualProbeCacheTracksMeasurementAndOutputOrder(self):
        lines = [
            'device R 2 R 50', 'device L1 1 R 50', 'device L2 1 R 50',
            'connect R 1 L1 1', 'connect R 2 L2 1',
            'stim m1 L1 1', 'stim m2 L2 1',
            'meas R 1', 'meas R 2', 'voltageoutput A R 1', 'eyeprobe B R 2']
        for reordered in (lines[:-2] + lines[-2:][::-1],
                          lines[:7] + lines[7:9][::-1] + lines[9:]):
            with self.subTest(lines=reordered):
                original = VirtualProbeNumericParser([0.], cacheFileName=self.base).AddLines(lines)
                originalMatrix = original.TransferMatrices()[0]
                same = VirtualProbeNumericParser([0.], cacheFileName=self.base).AddLines(lines)
                self.assertTrue(same.CheckCache())
                cached = VirtualProbeNumericParser([0.], cacheFileName=self.base).AddLines(reordered)
                self.assertFalse(cached.CheckCache())
                actual = cached.TransferMatrices()[0]
                expected = VirtualProbeNumericParser([0.]).AddLines(reordered).TransferMatrices()[0]
                self.assertTrue((actual != originalMatrix).any())
                for actualRow, expectedRow in zip(actual, expected):
                    for actualValue, expectedValue in zip(actualRow, expectedRow):
                        self.assertAlmostEqual(actualValue, expectedValue)

    def testOldTransferMatrixHashIsIgnored(self):
        lines = ['voltagesource V 1', 'device R 1 R 50',
                 'connect V 1 R 1', 'voltageoutput A R 1']
        writer = SimulatorNumericParser([0.], cacheFileName=self.base).AddLines(lines)
        oldHash = ResultsCache.HashValue(
            writer, repr(sorted(lines)) + repr(writer.m_f) + repr(writer.m_Z0) + repr(writer.m_args))
        with patch.object(LinesCache, 'HashValue', return_value=oldHash):
            writer.TransferMatrices()
        reader = SimulatorNumericParser([0.], cacheFileName=self.base).AddLines(lines)
        self.assertFalse(reader.CheckCache())

    def testSimulatorCacheIsNotUsedForVirtualProbe(self):
        lines = ['voltagesource V 1', 'device R 1 R 50',
                 'connect V 1 R 1', 'voltageoutput A R 1']
        SimulatorNumericParser([0.],cacheFileName=self.base).AddLines(lines).TransferMatrices()
        reader = VirtualProbeNumericParser([0.],cacheFileName=self.base).AddLines(lines)
        self.assertFalse(reader.CheckCache())

    def testTransferMatrixCacheTracksSequentialVariableDefinitions(self):
        circuit = ['voltagesource V 1', 'device R 2 R $r$', 'device L 1 R 50',
                   'connect V 1 R 1', 'connect R 2 L 1', 'voltageoutput A R 2']
        lines = ['var $r$ 25'] + circuit + ['var $r$ 100']
        reordered = ['var $r$ 100'] + circuit + ['var $r$ 25']
        original = SimulatorNumericParser([0.], cacheFileName=self.base).AddLines(lines)
        originalValue = original.TransferMatrices()[0][0][0]
        cached = SimulatorNumericParser([0.], cacheFileName=self.base).AddLines(reordered)
        self.assertFalse(cached.CheckCache())
        self.assertEqual(cached.m_vars, {})
        actual = cached.TransferMatrices()[0][0][0]
        expected = SimulatorNumericParser([0.]).AddLines(reordered).TransferMatrices()[0][0][0]
        self.assertNotAlmostEqual(actual, originalValue)
        self.assertAlmostEqual(actual, expected)

    def testTransferMatrixCachePreservesNoCacheVariables(self):
        lines = ['var $unused$ 1 nocache', 'voltagesource V 1', 'device R 1 R 50',
                 'connect V 1 R 1', 'voltageoutput A R 1']
        writer = SimulatorNumericParser([0.], cacheFileName=self.base).AddLines(lines)
        writer.TransferMatrices()
        lines[0] = 'var $unused$ 2 nocache'
        reader = SimulatorNumericParser([0.], cacheFileName=self.base).AddLines(lines)
        self.assertTrue(reader.CheckCache())

    def testReorderedCachedProbesFeedCorrectProcessorInputs(self):
        circuit = ['voltagesource V 1', 'device R 2 R 50', 'device L 1 R 50',
                   'connect V 1 R 1', 'connect R 2 L 1']
        probes = ['voltageoutput P_in1 R 1', 'eyeprobe P_in2 R 2']
        frequencies = EvenlySpacedFrequencyList(5.e9, 64)
        inputWaveform = Waveform(TimeDescriptor(0.,512,10.e9),1.)
        script = 'outputWaveform = input_waveform_1 - input_waveform_2'

        def process(probeLines, labels):
            parser = SimulatorNumericParser(frequencies,cacheFileName=self.base).AddLines(circuit+probeLines)
            matrices = parser.TransferMatrices()
            waveforms = TransferMatricesProcessor(matrices).ProcessWaveforms([inputWaveform])
            processor = DependentWaveform(['P_in1','P_in2'],script=script)
            processor.UpdateWaveform(labels,waveforms)
            return processor[len(processor)//2]

        self.assertAlmostEqual(process(probes,['P_in1','P_in2']),0.5)
        self.assertAlmostEqual(process(probes[::-1],['P_in2','P_in1']),0.5)

if __name__ == '__main__':
    unittest.main()
