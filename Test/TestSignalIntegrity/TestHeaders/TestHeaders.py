"""
TestHeaders.py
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
import tokenize
import tempfile
from unittest.mock import patch

exclusionList=[
    'doxypy.py','Zoomer.py']

license=[
    '# Copyright (c) 2018-2020 Teledyne LeCroy, Inc.\n',
    '# Copyright (c) 2021-2025 Nubis Communications, Inc.\n',
    '# Copyright (c) 2026 Ciena, Inc.\n',
    '# All rights reserved worldwide.\n',
    '#\n',
    '# This file is part of SignalIntegrity.\n',
    '#\n',
    '# SignalIntegrity is free software: You can redistribute it and/or modify it under the terms\n',
    '# of the GNU General Public License as published by the Free Software Foundation, either\n',
    '# version 3 of the License, or any later version.\n',
    '#\n',
    '# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY;\n',
    '# without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.\n',
    '# See the GNU General Public License for more details.\n',
    '#\n',
    '# You should have received a copy of the GNU General Public License along with this program.\n',
    '# If not, see <https://www.gnu.org/licenses/>\n']

class TestHeadersTest(unittest.TestCase):
    write=False
    test=True
    debugFile=None
    def setUp(self):
        os.chdir(os.path.dirname(os.path.realpath(__file__)))
    def tearDown(self):
        pass
    def __init__(self, methodName='runTest'):
        unittest.TestCase.__init__(self,methodName)
    def testApplicationFoldersAreChecked(self):
        with tempfile.TemporaryDirectory() as rootDir:
            testFile=os.path.join(rootDir,'Test','TestSignalIntegrity','TestHeaders','TestHeaders.py')
            os.makedirs(os.path.dirname(testFile))
            for directory in ('.hidden','environment'):
                path=os.path.join(rootDir,directory)
                os.makedirs(path)
                with open(os.path.join(path,'unlicensed.py'),'w',encoding='utf-8') as f:
                    f.write('value=1\n')
            with open(os.path.join(rootDir,'environment','pyvenv.cfg'),'w',encoding='utf-8') as f:
                f.write('home=python\n')
            with patch(__name__+'.__file__',testFile):
                checker=TestHeadersTest('testFiles')
                for folder in ('App','Lib','Utilities'):
                    with self.subTest(folder=folder):
                        path=os.path.join(rootDir,'SignalIntegrity',folder)
                        os.makedirs(path)
                        filename=os.path.join(path,'HeaderFixture.py')
                        with open(filename,'w',encoding='utf-8') as f:
                            f.write('"""Header fixture."""\n\nvalue=1\n')
                        with self.assertRaises(AssertionError):
                            checker.testFiles()
                        with open(filename,'w',encoding='utf-8') as f:
                            f.write('"""Header fixture."""\n\n'+''.join(license)+'\n')
                        checker.testFiles()
    def testFiles(self):
        errors=[]
        rootDir=os.path.abspath(os.path.join(os.path.dirname(__file__),'..','..','..'))
        for r, d, f in os.walk(rootDir):
            d[:]=[directory for directory in d
                  if not directory.startswith('.') and directory!='__pycache__'
                  and not os.path.isfile(os.path.join(r,directory,'pyvenv.cfg'))]
            for file in f:
                if file in exclusionList:
                    continue
                if not self.debugFile is None:
                    if file != self.debugFile:
                        continue
                pythonFileName=os.path.abspath(os.path.join(r,file))
                if pythonFileName[-3:] != '.py':
                    continue
                if 'Code' in pythonFileName[-8:]:
                    continue
                if 'TestSignalIntegrity' in pythonFileName:
                    if file[:4]!='Test':
                        if len(file.split('_'))>1:
                            continue
                if True:
                    foundone=False
                    newlines=[]
                    with tokenize.open(pythonFileName) as f:
                        lines=f.readlines()

                        for line in lines:
                            if line == '# Copyright (c) 2018 Teledyne LeCroy, Inc.\n':
                                foundone=True
                                newlines.append('# Copyright (c) 2018-2020 Teledyne LeCroy, Inc.\n')
                                newlines.append('# Copyright (c) 2021-2025 Nubis Communications, Inc.\n')
                                newlines.append('# Copyright (c) 2026 Ciena, Inc.\n')
                            else:
                                newlines.append(line)
                    if foundone:
                        with open(pythonFileName,'w') as f:
                            f.writelines(newlines)
                    inquotes=False
                    donequotes=False
                    quotesLineStart=0
                    quotesLineEnd=0
                    lineNum=0
                    for lineNum in range(min(50,len(lines))):
                        if donequotes:
                            break
                        line=lines[lineNum]
                        numQuotes=line.count('"""')
                        if not donequotes:
                            if not inquotes:
                                if numQuotes==2:
                                    donequotes=True
                                    quotesLineStart=lineNum
                                    quotesLineEnd=lineNum
                                elif numQuotes==1:
                                    inquotes=True
                                    quotesLineStart=lineNum
                            else:
                                if numQuotes==1:
                                    donequotes=True
                                    inquotes=False
                                    quotesLineEnd=lineNum
                    if donequotes:
                        quotedLineThreshold=0
                        if quotesLineStart > quotedLineThreshold:
                            quotesLineStart=0
                            quotesLineEnd=0
                            donequotes=False

                    if not donequotes:
                        if inquotes:
                            #error - could not find end of first quoted string
                            errors.append(pythonFileName+' Error: unresolved quoted string')
                        else:
                            #error? no quoted string at beginning
                            print(pythonFileName+' Error: no quoted string')
                            # for now, just print the annoying messages, but don't fail the test
                            #errors=True
                            pass
                    else:
                        # quoted sring at beginning
                        pass
                    #
                    # if a quoted string was found, it is between quotesLineStart and quotesLineEnd
                    # inclusive.  We start looking for the license comments beginnging at quotesLineEnd+1
                    # either way.
                    inLicense=False
                    doneLicense=False
                    licenseLineStart=0
                    licenseLineEnd=0
                    for lineNum in range((quotesLineEnd),len(lines)):
                        if doneLicense:
                            break
                        line=lines[lineNum]
                        if not inLicense:
                            if line[:1] == '#':
                                licenseLineStart=lineNum
                                inLicense=True
                        else:
                            if line[:1] != '#':
                                licenseLineEnd=lineNum-1
                                inLicense=False
                                doneLicense=True
                    if doneLicense:
                        licenseLineThreshold=10
                        licenseLineMinCount=5
                        if licenseLineEnd-licenseLineStart<licenseLineMinCount:
                            doneLicense=False
                        elif licenseLineStart>licenseLineThreshold:
                            doneLicense=False
                    if not doneLicense:
                        # error - no license string
                        errors.append(pythonFileName+' Error: no license')
                    else:
                        if licenseLineEnd-licenseLineStart+1 != len(license):
                            errors.append(
                                pythonFileName+' Error: license length incorrect ('+
                                str(licenseLineEnd-licenseLineStart+1)+' vs. correct length of '+str(len(license))+')')
                        else:
                            for licenseLineNum in range(len(license)):
                                actualLine=lines[licenseLineStart+licenseLineNum]
                                licenseLine=license[licenseLineNum]
                                if len(actualLine)==len(licenseLine)+1:
                                    # thinking maybe it ends in \r\n instead of \n
                                    if actualLine[-2:]=='\r\n':
                                        actualLine=actualLine[:-2]+'\n'
                                if actualLine!=licenseLine:
                                    errors.append(pythonFileName+' Error: license incorrect')
                                    break
                        pass
                    realLines=[]
                    if donequotes:
                        realLines=realLines+lines[quotesLineStart:quotesLineEnd+1]
                    else:
                        realLines=realLines+['"""\n',str(file)+'\n','"""\n']
                    realLines=realLines+['\n']
                    realLines=realLines+license
                    if doneLicense:
                        realLines=realLines+lines[licenseLineEnd+1:]
                    elif donequotes:
                        realLines=realLines+lines[quotesLineEnd+1:]
                    else:
                        realLines=realLines+lines
                    # remove old headers
                    inquotes=False
                    donequotes=False
                    quotesLineStart=0
                    quotesLineEnd=0
                    lineNum=0
                    for lineNum in range(len(realLines)):
                        if donequotes:
                            break
                        line=realLines[lineNum]
                        if line[:3]=="'''":
                            if not donequotes:
                                if not inquotes:
                                    quotesLineStart=lineNum
                                    inquotes=True
                                else:
                                    quotesLineEnd=lineNum
                                    inquotes=False
                                    donequotes=True
                    if donequotes:
                        realLines=realLines[:quotesLineStart]+realLines[quotesLineEnd+1:]

                    if self.write:
                        with open(pythonFileName,'w') as f:
                            f.writelines(realLines)
        if self.test:
            if errors:
                print('\nLicense errors:')
                for error in errors:
                    print(error)
            self.assertFalse(errors,'there were license errors')

if __name__ == "__main__":
    #import sys;sys.argv = ['', 'Test.testFiles']
    unittest.main()
