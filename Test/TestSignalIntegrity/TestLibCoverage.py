"""
TestLibCoverage.py
"""

# Copyright (c) 2021 Nubis Communications, Inc.
# Copyright (c) 2018-2020 Teledyne LeCroy, Inc.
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

import importlib
import ntpath
import os
import posixpath
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import SignalIntegrity.Lib.Exception as si_exceptions
import SignalIntegrity.Lib.FileNameMangling as file_name_mangling
from SignalIntegrity.Lib.CallBacker import CallBacker
from SignalIntegrity.Lib.FileNameMangling import (
    IsMangledFileName,
    MangleableFileName,
    MangledFileName,
    ResolveFileName,
)
from SignalIntegrity.Lib.ToSI import (
    FromSI,
    ToSI,
    nextHigher,
    nextHigher1245,
    nextHigher12458,
    nextHigher125,
    nextHigherInteger,
    nextLower,
    nextLower1245,
    nextLower12458,
    nextLower125,
    nextLowerInteger,
)


class TestLibCoverage(unittest.TestCase):
    def testCallBackerInstallRemoveAndAbort(self):
        callback = CallBacker()
        self.assertFalse(callback.HasACallBack())
        self.assertTrue(callback.CallBack(25))

        progress = []
        callback.InstallCallback(lambda value: progress.append(value) or False)
        self.assertTrue(callback.HasACallBack())
        self.assertFalse(callback.CallBack(50))
        self.assertEqual(progress, [50])

        callback.RemoveCallback()
        self.assertFalse(callback.HasACallBack())
        self.assertTrue(callback.CallBack(75))

    def testSignalIntegrityExceptionsConstructAndCompare(self):
        for name, exception_type in vars(si_exceptions).items():
            if name.startswith('SignalIntegrityException') and name != 'SignalIntegrityException':
                with self.subTest(exception=name):
                    self.assertIsInstance(exception_type('detail'), si_exceptions.SignalIntegrityException)

        self.assertEqual(
            si_exceptions.SignalIntegrityException('SystemDescription'),
            si_exceptions.SignalIntegrityExceptionSystemDescription,
        )
        self.assertEqual(si_exceptions.SignalIntegrityException('value'), 'value')
        self.assertNotEqual(si_exceptions.SignalIntegrityException('value'), object())

    def testNextEngineeringValueHelpers(self):
        self.assertEqual(nextHigher(0., [1., 2., 5.]), 0.)
        self.assertEqual(nextLower(0., [1., 2., 5.]), 0.)
        self.assertEqual(nextHigher(2.5, [1., 2., 5.]), 5.)
        self.assertEqual(nextHigher(8., [1., 2., 5.]), 10.)
        self.assertEqual(nextHigher(1.5, [.2, .5]), 10.)
        self.assertEqual(nextHigher(-2.5, [1., 2., 5.]), -5.)
        self.assertEqual(nextLower(2.5, [1., 2., 5.]), 2.)
        self.assertEqual(nextLower(1.5, [2., 3.]), 0.1)
        self.assertEqual(nextLower(-2.5, [1., 2., 5.]), -2.)

        self.assertEqual(nextHigher125(2.5), 5.)
        self.assertEqual(nextHigher1245(2.5), 4.)
        self.assertEqual(nextHigher12458(2.5), 4.)
        self.assertEqual(nextLower125(2.5), 2.)
        self.assertEqual(nextLower1245(2.5), 2.)
        self.assertEqual(nextLower12458(2.5), 2.)
        self.assertGreaterEqual(nextHigherInteger(2.5), 2.5)
        self.assertLessEqual(nextLowerInteger(2.5), 2.5)

    def testToSIEngineeringAndExponentFormatting(self):
        class NonNumericString:
            def __str__(self):
                return 'not-numeric'

            def __float__(self):
                return 1.

            def __mul__(self, other):
                return 1.e-6

        self.assertEqual(ToSI(0., 'V'), '0 V')
        self.assertEqual(ToSI(0., 'V', letterPrefixes=False), '0')
        self.assertEqual(ToSI(1., None), '1.0 ')
        self.assertEqual(ToSI(1000., 'V'), '1.0 kV')
        self.assertEqual(ToSI(.001, 'in'), '1.0 mil')
        self.assertTrue(ToSI(1.e40, 'V').endswith('YV'))
        self.assertTrue(ToSI(1.e-40, 'V').endswith('yV'))
        self.assertEqual(ToSI(1000., 'dB'), '1000.0 dB')
        self.assertEqual(ToSI(1000.), '1000.0 ')
        self.assertEqual(ToSI(1.e6, 'Hz', letterPrefixes=False), '1.0e6')
        self.assertEqual(ToSI(1., 'e-6', letterPrefixes=False), '1.0e-6')
        self.assertEqual(ToSI(1., 'e+3', letterPrefixes=False), '1.0e+3')
        self.assertEqual(ToSI(NonNumericString(), 'e-6', letterPrefixes=False), '1.0e-6')

    def testFromSIParsesUnitsPrefixesAndInvalidInputs(self):
        self.assertEqual(FromSI('2.5'), 2.5)
        self.assertEqual(FromSI('3 kHz', 'Hz'), 3000.)
        self.assertEqual(FromSI('3m'), .003)
        self.assertEqual(FromSI(''), 0.)
        self.assertEqual(FromSI('   '), 0.)
        self.assertIsNone(FromSI('not a number'))
        self.assertIsNone(FromSI('abcM'))
        self.assertIsNone(FromSI('3q'))

    def testFileNameManglingAndResolution(self):
        importlib.reload(file_name_mangling)
        self.assertFalse(MangleableFileName(None))
        self.assertTrue(MangleableFileName('capture.S12P'))
        self.assertFalse(MangleableFileName('capture.sxp'))
        self.assertEqual(MangledFileName('capture.txt'), '')
        with patch.object(file_name_mangling, 'os', SimpleNamespace(path=ntpath)):
            self.assertEqual(MangledFileName(r'Z:\t4_ic_files\foo.s3p'),
                             '#z#t4_ic_files#foo.s3p')
        with patch.object(file_name_mangling, 'os', SimpleNamespace(path=posixpath)):
            self.assertEqual(MangledFileName('/t4_ic_files/foo.s3p'),
                             '##t4_ic_files#foo.s3p')
        with patch('SignalIntegrity.Lib.FileNameMangling.MangleableFileName',
                   return_value=True):
            self.assertEqual(MangledFileName(''), '')

        self.assertFalse(IsMangledFileName(None))
        self.assertTrue(IsMangledFileName(r'folder\#z#capture.s2p'))
        self.assertFalse(IsMangledFileName('capture.s2p'))

        with tempfile.TemporaryDirectory() as search_dir:
            source = os.path.join(search_dir, 'source.s2p')
            mangled = MangledFileName(source)
            mangled_path = os.path.join(search_dir, mangled)
            self.assertIsNone(ResolveFileName(None, search_dir))
            self.assertEqual(ResolveFileName('', search_dir), '')
            self.assertEqual(ResolveFileName('relative.s2p', search_dir), 'relative.s2p')
            self.assertEqual(ResolveFileName(os.path.join(search_dir, 'source.txt'), search_dir),
                             os.path.join(search_dir, 'source.txt'))
            self.assertEqual(ResolveFileName(source, search_dir), source)
            self.assertEqual(ResolveFileName(source), source)

            with open(mangled_path, 'w') as f:
                f.write('')
            self.assertEqual(ResolveFileName(source, search_dir), mangled_path)
            os.remove(mangled_path)

            upper_entry = mangled.upper()
            with patch('SignalIntegrity.Lib.FileNameMangling.os.path.exists',
                       return_value=False), \
                    patch('SignalIntegrity.Lib.FileNameMangling.os.listdir',
                          return_value=[upper_entry]):
                self.assertEqual(ResolveFileName(source, search_dir),
                                 os.path.join(search_dir, upper_entry))

            with patch('SignalIntegrity.Lib.FileNameMangling.os.listdir',
                       side_effect=OSError('not readable')):
                self.assertEqual(ResolveFileName(source, search_dir), source)

