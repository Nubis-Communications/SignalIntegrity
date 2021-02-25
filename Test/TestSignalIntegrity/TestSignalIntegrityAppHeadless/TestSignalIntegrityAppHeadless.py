"""
TestSignalIntegrityAppHeadless.py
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

import unittest
import os
import math
import tempfile
from unittest.mock import patch

class TestSchematicPageLookups(unittest.TestCase):
    def setUp(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless
        from SignalIntegrity.App.ProjectFile import ProjectFile,SchematicPageConfiguration
        self.addCleanup(setattr,SignalIntegrity.App,'Project',SignalIntegrity.App.Project)
        self.addCleanup(setattr,SignalIntegrity.App,'Preferences',SignalIntegrity.App.Preferences)
        self.app=SignalIntegrityAppHeadless()
        self.project=ProjectFile()
        SignalIntegrity.App.Project=self.project
        self.project['Pages']=[SchematicPageConfiguration()]

    def test_saved_results_are_structured_xml_and_round_trip(self):
        import xml.etree.ElementTree as ET
        import numpy as np
        from PIL import Image
        from SignalIntegrity.App.ProjectFile import ProjectFile
        from SignalIntegrity.App.ProjectFileBase import ProjectFileBase
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.App.ResultPersistence import EncodeResults,DecodeResults
        from SignalIntegrity.Lib.TimeDomain.Waveform.TimeDescriptor import TimeDescriptor
        from SignalIntegrity.Lib.TimeDomain.Waveform.Waveform import Waveform

        samples=[float(index)/10 for index in range(20)]
        waveform=Waveform(TimeDescriptor(0.,len(samples),1e9),samples)
        metadata={'text':'<&> "quoted"\nsecond line\rthird line',42:(1,2),
                  'complex':[1+2j,complex(float('inf'),float('-inf'))],
                  'nonfinite':[float('nan'),float('inf'),float('-inf')],
                  'integers':[1,2,3], 'float tuple':(0.25,1.5),
                  'numpy scalars':[np.float64(0.1909),np.int64(3),np.complex128(1+2j)],
                  'array':np.array([[1.,2.],[3.,4.]]),
                  'image':Image.new('RGB',(2,1),(10,20,30)), 'empty':'',
                  'values':[None,True,False,0,1.5]}
        result=Result('simulation',{'output waveforms':[waveform],
                                    'output waveform labels':['Vout'],'metadata':metadata})
        self.project['SavedResults']=EncodeResults(result)
        with tempfile.TemporaryDirectory() as directory:
            filename=os.path.join(directory,'results.si')
            ProjectFileBase.Write(self.project,filename)
            with open(filename,encoding='utf-8') as projectFile:
                text=projectFile.read()
            root=ET.fromstring(text)
            saved=root.find('SavedResults')
            self.assertIsNotNone(saved.find('Result'))
            samplesField=saved.find(".//Waveform/Field[@name='data']")
            self.assertEqual(samplesField.get('type'),'ListFloats')
            self.assertIn('[0.0, 0.1, 0.2',samplesField.text)
            self.assertIn('\n',samplesField.text)
            reopened=ProjectFile().Read(filename)
            self.assertFalse(reopened.CheckFileChanged(filename))
            restored=DecodeResults(reopened['SavedResults'])
            self.assertEqual(restored['output waveforms'][0],waveform)
            self.assertEqual(restored['metadata']['text'],metadata['text'])
            self.assertEqual(restored['metadata'][42],(1,2))
            self.assertEqual(restored['metadata']['complex'],metadata['complex'])
            self.assertTrue(math.isnan(restored['metadata']['nonfinite'][0]))
            self.assertEqual(restored['metadata']['nonfinite'][1:],metadata['nonfinite'][1:])
            self.assertEqual(restored['metadata']['integers'],metadata['integers'])
            self.assertEqual(restored['metadata']['float tuple'],metadata['float tuple'])
            self.assertEqual(restored['metadata']['numpy scalars'],metadata['numpy scalars'])
            self.assertEqual(restored['metadata']['values'],metadata['values'])
            self.assertEqual(restored['metadata']['empty'],'')
            np.testing.assert_array_equal(restored['metadata']['array'],metadata['array'])
            np.testing.assert_array_equal(restored['metadata']['image'],metadata['image'])
            self.assertEqual(len(DecodeResults(EncodeResults([result,result]))),2)
        with self.assertRaises(ValueError):
            EncodeResults(Result('simulation',{'text':'invalid\x00character'}))

    def test_old_json_saved_results_are_discarded(self):
        from SignalIntegrity.App.ProjectFile import ProjectFile
        with self.assertLogs('SignalIntegrity.App.ResultPersistence',level='WARNING'):
            project=ProjectFile().FromText(
                '<Project><FirstPageName>Custom</FirstPageName>'
                '<SavedResults>{&quot;version&quot;:1}</SavedResults></Project>')
        self.assertEqual(project['FirstPageName'],'Custom')
        self.assertEqual(project['SavedResults'],'')
        self.assertNotIn('<SavedResults>', ''.join(project.LinesToWrite()))

    def test_headless_discards_unreadable_saved_results(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ResultPersistence import DecodeResults
        payloads=[
            '<SavedResults><Version>2</Version><Result /></SavedResults>',
            '<SavedResults><Version>1</Version><FutureResult /></SavedResults>',
            '<SavedResults><Version>1</Version><Result>'
            '<Field name="type" type="Float">not-a-number</Field></Result></SavedResults>',
            '<SavedResults><Version>1</Version><Result><Field name="type" type="String">simulation</Field>'
            '<Field name="image"><Image><Field name="data" type="Binary">invalid!</Field>'
            '</Image></Field></Result></SavedResults>',
        ]
        cwd=os.getcwd()
        self.addCleanup(os.chdir,cwd)
        with tempfile.TemporaryDirectory() as directory:
            try:
                original=''.join(self.project.LinesToWrite())
                for index,payload in enumerate(payloads):
                    with self.subTest(payload=index):
                        filename=os.path.join(directory,'unreadable-'+str(index)+'.si')
                        with open(filename,'w',encoding='utf-8') as projectFile:
                            projectFile.write(original.replace('</Project>',payload+'\n</Project>'))
                        self.assertTrue(self.app.OpenProjectFile(filename))
                        with self.assertRaises((ValueError,TypeError)):
                            DecodeResults(SignalIntegrity.App.Project['SavedResults'])
                        with self.assertLogs('SignalIntegrity.App.ResultPersistence',level='WARNING'):
                            self.assertIsNone(self.app.GetSavedResults())
                        self.assertEqual(SignalIntegrity.App.Project['SavedResults'],'')
                        self.assertIsNone(self.app.GetSavedResults())
                        with self.assertRaises(ValueError):
                            self.app.SaveProjectToFile(filename,saveResults=True)
            finally:
                os.chdir(cwd)

    def test_waveform_processor_scripts_use_readable_xml_and_read_legacy(self):
        import xml.etree.ElementTree as ET
        from SignalIntegrity.App.Device import DeviceWaveformProcessorVariable
        from SignalIntegrity.App.ProjectFile import DeviceConfiguration,ProjectFile
        from SignalIntegrity.App.ProjectFileBase import ProjectFileBase

        script="# processor <input> & output\r\nif True:\r\n\ttext = ']]>'\n\tanswer = text  "
        processor=DeviceWaveformProcessorVariable()
        processor['script']['Value']=script
        self.project.WritePageDevices(self.project.PageDrawings()[0],[processor])
        text=''.join(self.project.LinesToWrite())
        self.assertIn('<Value xml:space="preserve"><![CDATA[# processor <input> & output',text)
        self.assertIn('\n\ttext = ',text)
        self.assertIn(']]]]><![CDATA[>',text)
        self.assertNotIn('&#10;',text)
        parsed=ProjectFile().FromText(text)
        part=parsed['Drawing.Schematic.Devices'][0].Property('script')
        self.assertEqual(part['Value'],script)
        context={}
        exec(part['Value'],context)
        self.assertEqual(context['answer'],']]>')

        start=text.index('<Value xml:space="preserve"><![CDATA[')
        end=text.index(']]></Value>',start)+len(']]></Value>')
        legacy=text[:start]+'<Value>'+ET._escape_attrib(script)+'</Value>'+text[end:]
        self.assertIn('&#10;',legacy)
        parsed=ProjectFile().FromText(legacy)
        self.assertEqual(parsed['Drawing.Schematic.Devices'][0].Property('script')['Value'],script)
        self.assertIn('<Value xml:space="preserve"><![CDATA[',''.join(parsed.LinesToWrite()))

        other=DeviceConfiguration()
        other['ClassName']='DeviceVoltageScriptedSource'
        other['PartProperties']=[processor['script']]
        self.assertIn('&#10;','\n'.join(other.OutputXML('\t')))

        cwd=os.getcwd()
        self.addCleanup(os.chdir,cwd)
        with tempfile.TemporaryDirectory() as directory:
            try:
                filename=os.path.join(directory,'processor.si')
                ProjectFileBase.Write(self.project,filename)
                self.assertFalse(ProjectFile().Read(filename).CheckFileChanged(filename))
                self.assertTrue(self.app.OpenProjectFile(filename))
                restored=next(device for device in self.app.Drawing.schematic.deviceList
                              if isinstance(device,DeviceWaveformProcessorVariable))
                self.assertEqual(restored['script']['Value'],script)
                self.app.SaveProjectToFile(filename)
                self.assertTrue(self.app.OpenProjectFile(filename))
                restored=next(device for device in self.app.Drawing.schematic.deviceList
                              if isinstance(device,DeviceWaveformProcessorVariable))
                self.assertEqual(restored['script']['Value'],script)
            finally:
                os.chdir(cwd)

    def test_waveform_processor_script_line_boundaries(self):
        from SignalIntegrity.App.Device import DeviceWaveformProcessorVariable
        from SignalIntegrity.App.ProjectFile import ProjectFile
        processor=DeviceWaveformProcessorVariable()
        for script in ('\n\n  indented\n\n','output_waveform_1 = input_waveform_1\n',
                       'output_waveform_1 = input_waveform_1'):
            with self.subTest(script=script):
                processor['script']['Value']=script
                self.project.WritePageDevices(self.project.PageDrawings()[0],[processor])
                text=''.join(self.project.LinesToWrite())
                reopened=ProjectFile().FromText(text)
                self.assertEqual(reopened['Drawing.Schematic.Devices'][0].Property('script')['Value'],script)
                self.assertEqual('<![CDATA[' in text,'\n' in script)

    def test_waveform_processor_script_rejects_invalid_xml_characters(self):
        from SignalIntegrity.App.Device import DeviceWaveformProcessorVariable
        processor=DeviceWaveformProcessorVariable()
        processor['script']['Value']='first line\ninvalid\x00character'
        self.project.WritePageDevices(self.project.PageDrawings()[0],[processor])
        with self.assertRaises(ValueError):
            self.project.LinesToWrite()

    def resistor(self,name):
        import copy
        from SignalIntegrity.App.Device import DeviceList,DeviceResistor
        device=copy.deepcopy(next(device for device in DeviceList
                                 if isinstance(device,DeviceResistor) and device['ports'].GetValue()==1))
        device['ref']['Value']=name
        device.partPicture.current.SetOrigin((5,5))
        return device

    def test_equations_find_devices_on_other_pages_without_changing_active_page(self):
        from SignalIntegrity.App.ProjectFile import SchematicConfiguration
        drawings=self.project.PageDrawings()
        self.project.WritePageDevices(drawings[0],[self.resistor('R1')])
        self.project.WritePageDevices(drawings[1],[self.resistor('R2')])
        self.project['Equations'].PutTextString(
            "import SignalIntegrity.App.Project\n"
            "schematic=SignalIntegrity.App.Project['Drawing.Schematic']\n"
            "schematic.Device('R1').Property('r')['Value']='75'\n"
            "schematic.Device('R2').Property('r')['Value']='100'")
        for page in (0,1):
            with self.subTest(page=page):
                self.project.activePage=page
                self.assertIsNone(self.project.EvaluateEquations(force=True))
                self.assertTrue(self.project['Equations.Valid'])
                self.assertEqual(self.project.activePage,page)
                self.assertEqual(drawings[0]['Schematic'].Device('R1').Property('r')['Value'],'75')
                self.assertEqual(drawings[1]['Schematic'].Device('R2').Property('r')['Value'],'100')
                self.assertIsNone(self.project['Drawing.Schematic'].Device('missing'))
        self.assertIsNone(SchematicConfiguration().Device('R1'))

    def test_save_read_only_headless_project_with_arguments(self):
        from SignalIntegrity.App.ProjectFileBase import ProjectFileBase
        cwd=os.getcwd()
        self.addCleanup(os.chdir,cwd)
        with tempfile.TemporaryDirectory() as directory:
            try:
                source=os.path.join(directory,'source.si')
                destination=os.path.join(directory,'saved.si')
                ProjectFileBase.Write(self.project,source)
                self.assertTrue(self.app.OpenProjectFile(source,args={'EndFrequency':1e9}))
                self.assertTrue(self.app.ReadOnly())
                self.app.SaveProjectToFile(destination)
                saved=ProjectFileBase('si').Read(destination)
                self.assertIn('<EndFrequency>1000000000.0</EndFrequency>',
                              ''.join(saved.LinesInFile(destination)))
            finally:
                os.chdir(cwd)

    def test_save_legacy_waveform_processor_picture(self):
        from SignalIntegrity.App.Device import DeviceWaveformProcessorVariable
        cwd=os.getcwd()
        source=os.path.abspath(os.path.join(os.path.dirname(__file__),'..',
            'TestWaveformProcessor','WaveformProcessorTestTwoProbe_nonlin_source_parameterized.si'))
        with tempfile.TemporaryDirectory() as directory:
            try:
                self.assertTrue(self.app.OpenProjectFile(source,args={'NLS1_scale':8}))
                processor=next(device for device in self.app.Drawing.schematic.deviceList
                               if isinstance(device,DeviceWaveformProcessorVariable))
                self.assertEqual(processor.partPicture.partPictureSelected,0)
                origin=processor.partPicture.current.origin
                script=processor['script'].GetValue()
                destination=os.path.join(directory,'saved.si')
                self.app.SaveProjectToFile(destination)
                self.assertTrue(self.app.OpenProjectFile(destination))
                processor=next(device for device in self.app.Drawing.schematic.deviceList
                               if isinstance(device,DeviceWaveformProcessorVariable))
                self.assertEqual(processor.partPicture.partPictureSelected,0)
                self.assertEqual(processor.partPicture.current.origin,origin)
                self.assertEqual(processor['script'].GetValue(),script)
            finally:
                os.chdir(cwd)

    def test_stimulus_attachment_is_page_local_on_shared_named_net(self):
        import copy
        from SignalIntegrity.App.Device import DeviceStim,DeviceNetName
        from SignalIntegrity.App.Schematic import Schematic
        resistor=self.resistor('R1')
        pin=resistor.PinCoordinates()[0]
        stim=DeviceStim()
        stim['ref']['Value']='M1'
        stimPin=next(coord for coord,partPin in zip(stim.PinCoordinates(),stim.partPicture.current.pinList)
                     if partPin['Number']==1)
        stim.partPicture.current.SetOrigin((pin[0]-stimPin[0],pin[1]-stimPin[1]))
        net=DeviceNetName()
        net['netname']['Value']='shared'
        netPin=net.PinCoordinates()[0]
        net.partPicture.current.SetOrigin((pin[0]-netPin[0],pin[1]-netPin[1]))
        drawings=self.project.PageDrawings()
        self.project.WritePageDevices(drawings[0],[resistor,stim,net])
        self.project.WritePageDevices(drawings[1],[self.resistor('R2'),copy.deepcopy(net)])
        schematic=Schematic()
        schematic.InitFromProject()
        for offset in (0,20):
            if offset:
                for device in schematic.CircuitPages()[1][0].deviceList:
                    x,y=device.partPicture.current.origin
                    device.partPicture.current.SetOrigin((x+offset,y))
            for page in (0,1):
                with self.subTest(offset=offset,page=page):
                    schematic.SelectPage(page)
                    lines=schematic.NetList().Text()
                    self.assertEqual([line for line in lines if line.startswith('stim ')],['stim m1 R1 1'])
                    self.assertTrue(any(line.startswith('connect ') and 'R1 1' in line and 'R2 1' in line
                                        for line in lines))
class TestSignalIntegrityAppHeadlessTest(unittest.TestCase):
    """tests of the headless (scripted) application calculations

    These use the example and test projects that ship with SignalIntegrity, with the frequency list
    made logarithmic, where needed, through the project arguments.
    """
    logarithmicFrequencies={'UnderlyingType':'Logarithmic',
                            'LogarithmicStartFrequency':1e6,
                            'LogarithmicEndFrequency':20e9,
                            'LogarithmicPointsPerDecade':20}
    virtualProbeProject='SignalIntegrity/App/Examples/VirtualProbingExample/VirtualProbeExample.si'
    networkAnalyzerModelProject='Test/TestSignalIntegrity/TestVNACalibrationObject/Load1.si'
    deembedProject='SignalIntegrity/App/Examples/DeembedCableFilter.si'

    def setUp(self):
        unittest.TestCase.setUp(self)
        self.cwd=os.getcwd()
        self.path=os.path.dirname(os.path.realpath(__file__))
        self.root=os.path.abspath(os.path.join(self.path,'..','..','..'))
    def tearDown(self):
        os.chdir(self.cwd)
        unittest.TestCase.tearDown(self)

    def OpenProject(self,project,args={}):
        from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless
        app=SignalIntegrityAppHeadless()
        filename=os.path.join(self.root,project)
        self.assertTrue(app.OpenProjectFile(filename,args),filename+' could not be opened')
        return app
    def Calculate(self,app,method,**kwargs):
        """performs a calculation, failing the test (rather than erroring) if the calculation raises"""
        try:
            return getattr(app,method)(**kwargs)
        except Exception as e:
            self.fail(method+str(kwargs)+' raised '+type(e).__name__+': '+str(e))
    def assertWaveformsFinite(self,result,message):
        for label,wf in zip(result['output waveform labels'],result['output waveforms']):
            self.assertTrue(len(wf) > 0 and all(math.isfinite(v) for v in wf.Values()),message+': '+label+' is not finite')

    def test_in_file_subproject_sparameters(self):
        import copy
        import tempfile
        from pathlib import Path
        import numpy as np
        import SignalIntegrity.App
        from SignalIntegrity.App.Device import DeviceFile,DeviceList,DeviceResistor,Port
        from SignalIntegrity.App.ProjectFile import ProjectFile
        from SignalIntegrity.App.ProjectFileBase import ProjectFileBase
        from SignalIntegrity.App.SignalIntegrityAppHeadless import ProjectModificationTime,SignalIntegrityAppHeadless

        def place(device):
            x,y=device.PinCoordinates()[0]
            ox,oy=device.partPicture.current.origin
            device.partPicture.current.SetOrigin((ox+4-x,oy+4-y))
            return device

        previousProject=SignalIntegrity.App.Project
        cwd=os.getcwd()
        try:
            with tempfile.TemporaryDirectory() as directory:
                try:
                    filename=str(Path(directory)/'projects.si')
                    project=ProjectFile()
                    index=project.AddProject('Termination')
                    project.SelectProject(index)
                    resistor=copy.deepcopy(next(device for device in DeviceList
                        if isinstance(device,DeviceResistor) and device['ports'].GetValue()==1))
                    resistor['ref']['Value']='R1'
                    project.WritePageDevices(project.PageDrawings()[0],[place(resistor),place(Port(1))])
                    project.SelectProject(0)
                    fileDevice=copy.deepcopy(next(device for device in DeviceList
                        if isinstance(device,DeviceFile) and device['ports'].GetValue()==1))
                    fileDevice['ref']['Value']='D1'
                    fileDevice['filetype']['Value']='TabInCurrent'
                    fileDevice['subproject']['Value']='Termination'
                    fileDevice['file']['Hidden']=True
                    fileDevice['subproject']['Hidden']=False
                    project.WritePageDevices(project.PageDrawings()[0],[place(fileDevice),place(Port(1))])
                    project['CalculationProperties.FrequencyPoints']=8
                    ProjectFileBase.Write(project,filename)
                    app=SignalIntegrityAppHeadless()
                    self.assertTrue(app.OpenProjectFile(filename))
                    self.assertTrue(any('subproject Termination' in line for line in app.NetListText()))
                    nested=app.CalculateSParameters()['s-parameters']
                    dependencies=ProjectModificationTime([],filename,{})
                    self.assertIsNotNone(dependencies)
                    self.assertEqual({entry['subproject'] for entry in dependencies if entry['name']==filename},
                                     {None,'Termination'})
                    self.assertFalse(app.OpenProjectFile('',subproject='Missing'))
                    previous=SignalIntegrity.App.Project
                    self.assertFalse(app.OpenProjectFile(filename,subproject='Missing'))
                    self.assertIs(SignalIntegrity.App.Project,previous)
                    self.assertTrue(app.OpenProjectFile(filename,subproject='Termination'))
                    app.Drawing.DrawSchematic()
                    result=app.CalculateSParameters()
                    self.assertIn('s-parameters',result,repr((result,app.NetListText())))
                    direct=result['s-parameters'].Resample(nested.m_f)
                    np.testing.assert_allclose(nested.m_d,direct.m_d)
                finally:
                    os.chdir(cwd)
        finally:
            SignalIntegrity.App.Project=previousProject

    def testHeadlessPictureIgnoresGuiTextSpacing(self):
        from SignalIntegrity.App.PartPicture import PartPicture
        from SignalIntegrity.App.TpX import TpX
        from SignalIntegrity.App.TikZ import TikZ
        for directory,name in (('TestSignalIntegrityApp','TestWaveformGood'),
                               ('TestSystemVariables','RelayTest1')):
            with self.subTest(project=name),patch.object(PartPicture,'textSpacing',14):
                path=os.path.join('Test','TestSignalIntegrity',directory,name)
                app=self.OpenProject(path+'.si')
                picture=app.Drawing.DrawSchematic(TpX()).Finish().lineList
                picture+=app.Drawing.DrawSchematic(TikZ()).Finish().lineList
                with open(os.path.join(self.root,path+'.TpX')) as reference:
                    self.assertEqual(picture,reference.readlines())

    def testVirtualProbeMeasurementWaveformsFollowMatrixColumnOrder(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        import SignalIntegrity.App
        import SignalIntegrity.Lib as si
        from SignalIntegrity.App.Simulator import Simulator

        project=os.path.join('Test','TestSignalIntegrity','TestSignalIntegrityApp',
                             'VirtualProbeTests','comparison.si')
        for gui in (False,True):
            with self.subTest(gui=gui):
                app=self.OpenProject(project)
                schematic=app.Drawing.schematic
                measures=[(i,device) for i,device in enumerate(schematic.deviceList)
                          if device['partname'].GetValue() == 'Measure']
                for _,device in measures:
                    value=1. if device['ref'].GetValue() == 'PM' else 2.
                    device.SetWaveform(si.td.wf.Waveform(
                        si.td.wf.TimeDescriptor(0.,256,16.e9),value))
                (first,_),(second,_)=measures
                schematic.deviceList[first],schematic.deviceList[second]=(
                    schematic.deviceList[second],schematic.deviceList[first])
                netlist=schematic.NetList()
                self.assertEqual(netlist.MeasureNames(),['PM','MM'])
                self.assertEqual([device['ref'].GetValue() for device in schematic.deviceList
                                  if device['partname'].GetValue() == 'Measure'],['MM','PM'])
                SignalIntegrity.App.Preferences['Cache.CacheResults']=False
                properties=SignalIntegrity.App.Project['CalculationProperties']
                properties['EndFrequency']=8.e9
                properties['FrequencyPoints']=16
                properties['UserSampleRate']=16.e9
                app.Drawing.DrawSchematic()
                frequencies=properties.FrequencyList()
                matrices=si.fd.TransferMatrices(frequencies,
                    [[[1.,0.] for _ in netlist.OutputNames()] for _ in frequencies])
                with patch.object(si.p.VirtualProbeNumericParser,'TransferMatrices',return_value=matrices):
                    if gui:
                        app.statusbar=Mock()
                        simulator=Simulator(app)
                        simulator.UpdateEyeDiagrams=Mock(return_value=[])
                        simulator.SimulatorDialog=Mock(return_value=Mock())
                        simulator.UpdateWaveforms=Mock()
                        outputWaveforms=[]
                        processWaveforms=simulator._ProcessWaveforms
                        def captureWaveforms():
                            waveforms=processWaveforms()
                            outputWaveforms.extend(waveforms)
                            return waveforms
                        simulator._ProcessWaveforms=Mock(side_effect=captureWaveforms)
                        progress=lambda parent,title,owner,calculate,**kwargs:SimpleNamespace(GetResult=calculate)
                        with patch('SignalIntegrity.App.Simulator.ProgressDialog',side_effect=progress):
                            simulator.VirtualProbe()
                        self.assertEqual(simulator.sourceNames,['PM','MM'])
                        self.assertAlmostEqual(outputWaveforms[0][100],1.)
                    else:
                        result=app.VirtualProbe()
                        self.assertTrue(result)
                        self.assertEqual(result['source names'],['PM','MM'])
                        self.assertAlmostEqual(result['output waveforms'][0][100],1.)

    def testTransferMatricesUseSameNetlistAsLabels(self):
        import SignalIntegrity.App
        projects=[('SignalIntegrity\\App\\Examples\\RC.si','Simulate'),
                  (self.virtualProbeProject,'VirtualProbe')]
        for project,method in projects:
            with self.subTest(method=method):
                app=self.OpenProject(project)
                SignalIntegrity.App.Preferences['Cache.CacheResults']=False
                SignalIntegrity.App.Project['CalculationProperties.EndFrequency']=8.e9
                SignalIntegrity.App.Project['CalculationProperties.FrequencyPoints']=16
                with patch.object(app,'NetListText',side_effect=AssertionError('unexpected netlist rebuild')):
                    result=getattr(app,method)(TransferMatricesOnly=True)
                self.assertTrue(result)
                self.assertEqual(result['transfer matrices'].Outputs,len(result['output waveform labels']))
                self.assertEqual(result['transfer matrices'].Inputs,len(result['source names']))

    def testVirtualProbeEyeDiagrams(self):
        """VirtualProbe with EyeDiagrams=True calculates the eye diagrams of the eye probes that are on"""
        result=self.Calculate(self.OpenProject(self.virtualProbeProject),'VirtualProbe',EyeDiagrams=True)
        self.assertNotEqual(result,{},'virtual probe with eye diagrams produced nothing')
        self.assertEqual(result['type'],'virtual probe')
        self.assertEqual(result['eye diagram labels'],['Vout2'])
        eye=result.EyeDiagram('Vout2')
        self.assertIsNotNone(eye.Image(),'eye diagram has no image')
        # measurements are calculated only when they are enabled for the eye probe
        app=self.OpenProject(self.virtualProbeProject)
        if app.Device('Vout2').configuration['Measure.Measure']:
            self.assertTrue(isinstance(eye.Measurements(),dict) and len(eye.Measurements()) > 0,'eye diagram has no measurements')
        else:
            self.assertIsNone(eye.Measurements(),'eye diagram has measurements that are not enabled')
        # calculating the eye diagrams does not change the waveforms
        withoutEyes=self.OpenProject(self.virtualProbeProject).VirtualProbe()
        self.assertEqual(result['output waveform labels'],withoutEyes['output waveform labels'])
        for wf,reference in zip(result['output waveforms'],withoutEyes['output waveforms']):
            self.assertEqual(wf,reference,'calculating eye diagrams changed the waveforms')

    def testSavedVirtualProbeResults(self):
        import numpy as np
        from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless
        app=self.OpenProject(self.virtualProbeProject)
        result=app.VirtualProbe(EyeDiagrams=True)
        self.assertTrue(result)
        with tempfile.TemporaryDirectory() as directory:
            try:
                filename=os.path.join(directory,'results.si')
                app.SaveProjectToFile(filename,saveResults=True)
                reopened=SignalIntegrityAppHeadless()
                self.assertTrue(reopened.OpenProjectFile(filename))
                restored=reopened.GetSavedResults()
                self.assertEqual(restored['type'],'virtual probe')
                self.assertEqual(restored['output waveform labels'],result['output waveform labels'])
                self.assertEqual(restored['output waveforms'],result['output waveforms'])
                self.assertEqual(list(restored['transfer matrices'].f),list(result['transfer matrices'].f))
                self.assertEqual(restored['transfer matrices'].f.EvenlySpaced(),
                                 result['transfer matrices'].f.EvenlySpaced())
                np.testing.assert_array_equal(restored['transfer matrices'],result['transfer matrices'])
                originalEye=result.EyeDiagram('Vout2')
                restoredEye=restored.EyeDiagram('Vout2')
                np.testing.assert_array_equal(restoredEye.BitMap(),originalEye.BitMap())
                np.testing.assert_array_equal(np.asarray(restoredEye.Image()),np.asarray(originalEye.Image()))
                self.assertEqual(restoredEye.sampledWf,originalEye.sampledWf)
                self.assertTrue(reopened.OpenProjectFile(filename,args={'EndFrequency':1e9}))
                self.assertIsNone(reopened.GetSavedResults())
                reopened.SaveProject()
                self.assertTrue(reopened.OpenProjectFile(filename))
                self.assertIsNone(reopened.GetSavedResults())
            finally:
                os.chdir(self.cwd)

    def testOptionalSavedCalculationResults(self):
        app=self.OpenProject(self.virtualProbeProject)
        result=app.VirtualProbe()
        self.assertTrue(result)
        with tempfile.TemporaryDirectory() as directory:
            try:
                filename=os.path.join(directory,'results.si')
                app.SaveProjectToFile(filename,saveResults=False)
                self.assertIsNone(app.GetSavedResults())
                app.SaveProject(saveResults=True)
                self.assertEqual(app.GetSavedResults()['output waveforms'],result['output waveforms'])
                self.assertTrue(app.OpenProjectFile(filename))
                app.SaveProject(saveResults=True)
                self.assertEqual(app.GetSavedResults()['output waveforms'],result['output waveforms'])
                app.SaveProject()
                self.assertIsNone(app.GetSavedResults())
                self.assertTrue(app.OpenProjectFile(os.path.join(self.root,self.virtualProbeProject)))
                self.assertTrue(app.VirtualProbe())
                app.SaveProjectToFile(filename)
                self.assertIsNone(app.GetSavedResults())
                app.SaveProject(True)
                self.assertIsNotNone(app.GetSavedResults())
                app.SaveProject(saveResults=False)
                self.assertTrue(app.OpenProjectFile(filename))
                self.assertIsNone(app.GetSavedResults())
                with self.assertRaises(ValueError):
                    app.SaveProject(saveResults=True)
                with self.assertRaises(ValueError):
                    app.SaveProject(results=result,saveResults=True)
                with self.assertRaises(TypeError):
                    app.SaveProject(saveResults='yes')
            finally:
                os.chdir(self.cwd)

    def testRetainedCalculationResultsInvalidated(self):
        app=self.OpenProject(self.virtualProbeProject)
        with tempfile.TemporaryDirectory() as directory:
            try:
                filename=os.path.join(directory,'results.si')
                for change in ('variables','open','arguments','failure','exception'):
                    with self.subTest(change=change):
                        self.assertTrue(app.VirtualProbe())
                        app.SaveProjectToFile(filename,saveResults=True)
                        if change == 'variables':
                            app.SetVariables({'EndFrequency':1e9})
                        elif change == 'open':
                            self.assertTrue(app.OpenProjectFile(os.path.join(self.root,self.virtualProbeProject)))
                        elif change == 'arguments':
                            self.assertTrue(app.OpenProjectFile(filename,args={'EndFrequency':1e9}))
                        elif change == 'failure':
                            with patch.object(app,'CheckEquations',return_value=False):
                                self.assertFalse(app.VirtualProbe())
                        else:
                            with patch.object(app,'CheckEquations',side_effect=RuntimeError('test failure')):
                                with self.assertRaises(RuntimeError):
                                    app.VirtualProbe()
                        self.assertIsNone(app.GetSavedResults())
                        with self.assertRaises(ValueError):
                            app.SaveProject(saveResults=True)
                        self.assertTrue(app.OpenProjectFile(os.path.join(self.root,self.virtualProbeProject)))
            finally:
                os.chdir(self.cwd)

    def testSaveLatestCalculationType(self):
        examples='SignalIntegrity/App/Examples/'
        cases=[(examples+'RC.si','Simulate',{}),
               (self.virtualProbeProject,'TransferParameters',{}),
               (self.networkAnalyzerModelProject,'CalculateSParameters',{}),
               (self.networkAnalyzerModelProject,'SimulateNetworkAnalyzerModel',{}),
               (self.deembedProject,'Deembed',{}),
               ('Test/TestSignalIntegrity/TestVNACalibrationObject/TDRCalibration.si',
                'CalculateErrorTerms',{})]
        for project,method,kwargs in cases:
            with self.subTest(method=method),tempfile.TemporaryDirectory() as directory:
                try:
                    app=self.OpenProject(project)
                    result=self.Calculate(app,method,**kwargs)
                    self.assertTrue(result)
                    filename=os.path.join(directory,'results.si')
                    app.SaveProjectToFile(filename,True)
                    self.assertTrue(app.OpenProjectFile(filename))
                    restored=app.GetSavedResults()
                    self.assertEqual(restored['type'],result['type'])
                    self.assertEqual(set(restored),set(result))
                    if 'output waveforms' in result:
                        self.assertEqual(restored['output waveforms'],result['output waveforms'])
                    if 's-parameters' in result:
                        original=result['s-parameters']
                        actual=restored['s-parameters']
                        if not isinstance(original,list):
                            original,actual=[original],[actual]
                        for expected,loaded in zip(original,actual):
                            self.assertEqual([loaded[n] for n in range(len(loaded))],
                                             [expected[n] for n in range(len(expected))])
                    if 'error terms' in result:
                        self.assertEqual([terms.ET for terms in restored['error terms'].ET],
                                         [terms.ET for terms in result['error terms'].ET])
                finally:
                    os.chdir(self.cwd)

    def testSavedFrequencyMetadata(self):
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.App.ResultPersistence import EncodeResults,DecodeResults
        from SignalIntegrity.Lib.FrequencyDomain.FrequencyList import EvenlySpacedFrequencyList,FrequencyList
        from SignalIntegrity.Lib.FrequencyDomain.SpectralDensity import SpectralDensity
        from SignalIntegrity.Lib.FrequencyDomain.TransferMatrices import TransferMatrices
        from SignalIntegrity.Lib.SParameters.SParameters import SParameters
        for frequencies in (EvenlySpacedFrequencyList(1e9,1),FrequencyList([0.,1e9])):
            with self.subTest(even=frequencies.EvenlySpaced()):
                data=[[[0.1]],[[0.2]]]
                result=Result('simulation',{'s-parameters':SParameters(frequencies,data),
                    'transfer matrices':TransferMatrices(frequencies,data),
                    'spectrum':SpectralDensity(frequencies,[0.1,0.2])})
                restored=DecodeResults(EncodeResults(result))
                for actual in (restored['s-parameters'].f(),restored['transfer matrices'].f,
                               restored['spectrum'].m_f):
                    self.assertEqual(list(actual),list(frequencies))
                    self.assertEqual(actual.EvenlySpaced(),frequencies.EvenlySpaced())

    def testSavedSParameterResults(self):
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless
        from SignalIntegrity.Lib.SParameters.SParameters import SParameters
        sp=SParameters([0.,1e9],[[[0.1+0.2j]],[[0.3-0.4j]]],75.,picture='picture')
        result=Result('s-parameters',{'s-parameters':sp,'file names':'example.s1p'})
        with tempfile.TemporaryDirectory() as directory:
            try:
                filename=os.path.join(directory,'results.si')
                self.OpenProject(self.virtualProbeProject).SaveProjectToFile(filename,results=result)
                reopened=SignalIntegrityAppHeadless()
                self.assertTrue(reopened.OpenProjectFile(filename))
                restored=reopened.GetSavedResults()
                self.assertEqual(restored['type'],'s-parameters')
                self.assertEqual(restored['file names'],'example.s1p')
                self.assertEqual(restored['s-parameters'].m_Z0,75.)
                self.assertEqual(restored['s-parameters'].picture,'picture')
                self.assertEqual(restored['s-parameters'][1],sp[1])
                with self.assertRaises(ValueError):
                    reopened.SaveProject(results=[])
                self.assertIsNotNone(reopened.GetSavedResults())
                reopened.SetVariables({'EndFrequency':2e9})
                self.assertIsNone(reopened.GetSavedResults())
                self.assertTrue(reopened.OpenProjectFile(filename))
                self.assertTrue(reopened.OpenProjectFile(filename,writable=True))
                self.assertIsNotNone(reopened.GetSavedResults())
                reopened.SaveProject()
                self.assertTrue(reopened.OpenProjectFile(filename))
                self.assertIsNone(reopened.GetSavedResults())
            finally:
                os.chdir(self.cwd)

    def testVirtualProbeLogarithmicFrequencies(self):
        """VirtualProbe resamples the transfer matrices when the frequency list is not evenly spaced"""
        result=self.Calculate(self.OpenProject(self.virtualProbeProject,self.logarithmicFrequencies),'VirtualProbe')
        self.assertNotEqual(result,{},'virtual probe with logarithmic frequencies produced nothing')
        linear=self.OpenProject(self.virtualProbeProject).VirtualProbe()
        self.assertEqual(result['output waveform labels'],linear['output waveform labels'])
        self.assertWaveformsFinite(result,'virtual probe with logarithmic frequencies')

    def testSimulateLogarithmicFrequencies(self):
        """Simulate already handles a frequency list that is not evenly spaced - the behavior that
        VirtualProbe and SimulateNetworkAnalyzerModel must match"""
        result=self.Calculate(self.OpenProject('SignalIntegrity/App/Examples/RC.si',self.logarithmicFrequencies),'Simulate')
        self.assertNotEqual(result,{},'simulation with logarithmic frequencies produced nothing')
        self.assertWaveformsFinite(result,'simulation with logarithmic frequencies')

    def testNetworkAnalyzerModelWithoutDrawing(self):
        """SimulateNetworkAnalyzerModel draws the schematic (running the equations) if it has not been drawn,
        like every other calculation

        The network analyzer model's waveforms differ from run to run, so the results are compared with
        those calculated after drawing the schematic in their structure, not their values."""
        for sParameters in [False,True]:
            result=self.Calculate(self.OpenProject(self.networkAnalyzerModelProject),'SimulateNetworkAnalyzerModel',SParameters=sParameters)
            self.assertNotEqual(result,{},'network analyzer model (SParameters='+str(sParameters)+') produced nothing without drawing first')
            drawn=self.OpenProject(self.networkAnalyzerModelProject)
            drawn.Drawing.DrawSchematic()
            reference=drawn.SimulateNetworkAnalyzerModel(SParameters=sParameters)
            if sParameters:
                sp=result['s-parameters']; spReference=reference['s-parameters']
                self.assertEqual(sp.m_P,spReference.m_P,'number of ports differs from that calculated after drawing')
                self.assertEqual(list(sp.f()),list(spReference.f()),'frequencies differ from those calculated after drawing')
            else:
                self.assertEqual(result['output waveform labels'],reference['output waveform labels'])
                for wf,ref in zip(result['output waveforms'],reference['output waveforms']):
                    self.assertEqual(wf.td,ref.td,'waveform time descriptors differ from those calculated after drawing')

    def testNetworkAnalyzerModelLogarithmicFrequencies(self):
        """SimulateNetworkAnalyzerModel resamples the transfer matrices when the frequency list is not evenly spaced"""
        for sParameters in [False,True]:
            app=self.OpenProject(self.networkAnalyzerModelProject,self.logarithmicFrequencies)
            app.Drawing.DrawSchematic()
            result=self.Calculate(app,'SimulateNetworkAnalyzerModel',SParameters=sParameters)
            self.assertNotEqual(result,{},'network analyzer model (SParameters='+str(sParameters)+') with logarithmic frequencies produced nothing')
            if sParameters:
                sp=result['s-parameters']
                self.assertTrue(all(math.isfinite(abs(sp[n][r][c])) for n in range(len(sp)) for r in range(sp.m_P) for c in range(sp.m_P)),
                                'network analyzer model s-parameters with logarithmic frequencies are not finite')
            else:
                self.assertWaveformsFinite(result,'network analyzer model with logarithmic frequencies')

    def testDeembedFileNames(self):
        """Deembed returns the file names that SignalIntegrityApp saves the de-embedded s-parameters to"""
        result=self.Calculate(self.OpenProject(self.deembedProject),'Deembed')
        self.assertNotEqual(result,{},'de-embedding produced nothing')
        self.assertEqual(result['unknown names'],['Filter'])
        self.assertIn('file names',result,'de-embedding result has no file names')
        self.assertEqual(result['file names'],['DeembedCableFilter_Filter.s'+str(result['s-parameters'][0].m_P)+'p'])

if __name__ == '__main__':
    unittest.main()
