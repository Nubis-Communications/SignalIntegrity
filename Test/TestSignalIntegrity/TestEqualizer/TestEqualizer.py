"""
TestEqualizer.py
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

import os
import unittest

import SignalIntegrity.Lib as si


class TestBlindEqualizerScript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import xml.etree.ElementTree as ET
        from SignalIntegrity.App.WaveformProcessorScript import ParseWaveformProcessorInterface

        cls.projectDirectory=os.path.dirname(os.path.abspath(__file__))
        root=ET.parse(os.path.join(cls.projectDirectory,'TestEqualizer.si'))
        device=next(device for device in root.findall('.//Device')
                    if any(prop.findtext('Keyword') == 'ref' and prop.findtext('Value') == 'WFP1'
                           for prop in device.findall('./PartProperties/PartProperty')))
        cls.script=next(prop.findtext('Value') for prop in device.findall('./PartProperties/PartProperty')
                        if prop.findtext('Keyword') == 'script')
        _,_,variables=ParseWaveformProcessorInterface(cls.script)
        cls.defaults={variable['Name']:int(variable['Value']) if variable['Type'] == 'int'
                      else float(variable['Value']) if variable['Type'] == 'float'
                      else variable['Value'] for variable in variables}
        dfeDevice=next(device for device in root.findall('.//Device')
                       if any(prop.findtext('Keyword') == 'ref' and prop.findtext('Value') == 'DFE'
                              for prop in device.findall('./PartProperties/PartProperty')))
        cls.dfeScript=next(prop.findtext('Value') for prop in dfeDevice.findall('./PartProperties/PartProperty')
                          if prop.findtext('Keyword') == 'script')
        _,_,variables=ParseWaveformProcessorInterface(cls.dfeScript)
        cls.dfeDefaults={variable['Name']:int(variable['Value']) if variable['Type'] == 'int'
                         else float(variable['Value']) if variable['Type'] == 'float'
                         else variable['Value'] for variable in variables}

    def applyDfe(self,waveform,**parameters):
        return self.dfeResult(waveform,**parameters)['output_waveform_1']

    def dfeResult(self,waveform,**parameters):
        from SignalIntegrity.Lib.TimeDomain.Waveform.DependentWaveform import DependentWaveform

        namespace=dict(self.dfeDefaults,input_waveform_1=waveform)
        namespace.update(parameters)
        return DependentWaveform.EvaluateTransformFunctionSafely(
            self.dfeScript,namespace,{'output_waveform_1':None,'sample_time_output':None})

    def assertAlignedDescriptor(self,output,inputDescriptor,delay):
        self.assertEqual(len(output),inputDescriptor.K)
        self.assertEqual(output.td.Fs,inputDescriptor.Fs)
        self.assertAlmostEqual(output.td.H*output.td.Fs,
                               round(output.td.H*output.td.Fs),places=7)
        self.assertLessEqual(abs((output.td.H-inputDescriptor.H-delay)*inputDescriptor.Fs),
                             .5+1.e-7)

    def assertDfeAlignedDescriptor(self,output,inputDescriptor,delay,feedback=True):
        removed=inputDescriptor.K-len(output)
        if feedback:
            self.assertGreater(removed,0)
        else:
            self.assertEqual(removed,0)
        self.assertEqual(output.td.Fs,inputDescriptor.Fs)
        self.assertAlmostEqual(output.td.H*output.td.Fs,
                               round(output.td.H*output.td.Fs),places=7)
        self.assertLessEqual(abs((output.td.H-inputDescriptor.H-delay)*inputDescriptor.Fs-removed),
                             .5+1.e-7)

    def disableSchematicTraining(self,schematic):
        for device in schematic.CircuitDevices():
            for variable in device.variablesList:
                if variable['Name'] in ('train_equalizer','train_sample_time'):
                    variable['Value']='False'

    def testStandaloneDfeCorrectsKnownIsiWithSamplingDelay(self):
        import numpy as np

        rng=np.random.default_rng(42)
        symbols=rng.choice([-1.,1.],400)
        baud=25.e9
        origin=-2.e-9
        for sps,phase,start in [(4.,0.,.25),(4.3,.375,.25),
                                (4.3,.375,52.5),(4.,.75,89.125)]:
            with self.subTest(sps=sps,phase=phase,start=start):
                start=round((start+((-phase)%1))*sps)/sps-((-phase)%1)
                td=si.td.wf.TimeDescriptor(origin+start/baud,1000,baud*sps)
                symbolIndex=np.floor(start+np.arange(td.K)/sps-phase+.5).astype(int)
                desired=symbols[5+symbolIndex]
                normalized=desired+.25*symbols[4+symbolIndex]
                raw=(normalized-.12)*.2+.05
                waveform=si.td.wf.Waveform(td,raw.tolist())
                output=self.applyDfe(
                    waveform,baud_rate=baud,levels=2,amplitude=2.,
                    dfe_taps_input='.25',ffe_taps_input='[.3, 1, -.1]',
                    normalization_offset_input=.05,
                    normalization_scale_input=.2,bias_input=.12,
                    sample_time_input=((-phase)%1)/baud)
                removed=td.K-len(output)
                retained=symbolIndex[removed:]
                interior=(retained>=symbolIndex[0]+5)&(retained<symbolIndex[-1]-4)
                np.testing.assert_allclose(np.asarray(output)[interior],.2*desired[removed:][interior],atol=2.e-14)
                self.assertDfeAlignedDescriptor(output,td,((-phase)%1)/baud)
                repeated=self.applyDfe(
                    waveform,baud_rate=baud,levels=2,amplitude=2.,
                    dfe_taps_input='.25',ffe_taps_input='[.3, 1, -.1]',
                    normalization_offset_input=.05,
                    normalization_scale_input=.2,bias_input=.12,
                    sample_time_input=(((-phase)%1)+1000)/baud)
                np.testing.assert_allclose(output,repeated,rtol=0.,atol=2.e-14)
                self.assertAlmostEqual((repeated.td.H-output.td.H)*baud,0.,places=10)

    def testStandaloneDfeMatchesCombinedEqualizer(self):
        import numpy as np

        rng=np.random.default_rng(17)
        waveform=si.td.wf.Waveform(
            si.td.wf.TimeDescriptor(-1.e-9,4096,100.e9),
            np.repeat(rng.choice([-.5,.5],1024),4).tolist())
        settings=dict(train_equalizer='False',baud_rate=25.e9,levels=2,amplitude=.4,
                      GDC_input=-3.,GDC2_input=-1.,ffe_taps_input='[.2, .9, -.1]',
                      num_precursor_taps=1,normalization_offset_input=.03,
                      normalization_scale_input=.7,bias_input=.05,
                      sample_time_input=.625/25.e9)
        for trim in [0,209]:
            with self.subTest(trim=trim):
                td=si.td.wf.TimeDescriptor(waveform.td.H+trim/waveform.td.Fs,
                                           len(waveform)-trim,waveform.td.Fs)
                trimmed=si.td.wf.Waveform(td,list(waveform)[trim:])
                preDfe=self.equalize(trimmed,dfe_taps_input='[]',**settings)['output_waveform_1']
                result=self.equalize(trimmed,dfe_taps_input='[.2]',**settings)
                self.assertEqual(result['sample_time_output'],settings['sample_time_input'])
                ffeVoltage=np.asarray(preDfe)-.05*.7+.03
                actual=self.applyDfe(
                    si.td.wf.Waveform(preDfe.td.DelayBy(-settings['sample_time_input']),
                                      ffeVoltage.tolist()),
                    baud_rate=25.e9,levels=2,amplitude=.4,
                    dfe_taps_input='[.2]',normalization_offset_input=.03,
                    normalization_scale_input=.7,bias_input=.05,
                    sample_time_input=result['sample_time_output'])
                # The two paths exclude different startup regions.
                expected=result['output_waveform_1'].Adapt(actual.td)
                np.testing.assert_allclose(actual[32:-32],expected[32:-32],
                                           rtol=0.,atol=2.e-15)
                self.assertDfeAlignedDescriptor(
                    actual,preDfe.td.DelayBy(-settings['sample_time_input']),settings['sample_time_input'])

    def testStandaloneDfeUsesAvailableDecisionsAndOwnFeedbackHistory(self):
        import numpy as np

        baud=25.e9
        symbols=np.random.default_rng(42).choice([-1.,1.],11)
        symbolIndex=np.floor(np.arange(40)/4.+.5).astype(int)
        history=np.r_[0.,0.,symbols]
        raw=history[2+symbolIndex]+.25*history[1+symbolIndex]-.1*history[symbolIndex]
        waveform=si.td.wf.Waveform(si.td.wf.TimeDescriptor(0.,40,4*baud),raw.tolist())
        for ffe in ['[1]',repr([1.]*32)]:
            with self.subTest(ffe=ffe):
                output=self.applyDfe(
                    waveform,baud_rate=baud,levels=2,amplitude=2.,
                    dfe_taps_input='[.25,-.1]',ffe_taps_input=ffe)
                removed=len(waveform)-len(output)
                np.testing.assert_allclose(output,symbols[symbolIndex[removed:]],rtol=0.,atol=3.e-16)
                self.assertDfeAlignedDescriptor(output,waveform.td,0.)

    def testStandaloneDfeRemovesStartupArtifactsFromWaveformAndEye(self):
        import numpy as np
        from SignalIntegrity.Lib.Eye.EyeDiagramBitmap import EyeDiagramBitmap

        baud=25.e9
        symbols=np.random.default_rng(42).choice([-1.,1.],257)
        symbols[:8]=-1.
        index=np.floor(np.arange(1024)/4.+.5).astype(int)
        history=np.r_[[-1.]*3,symbols]
        raw=history[3+index]+.25*history[2+index]+.15*history[1+index]+.1*history[index]
        waveform=si.td.wf.Waveform(si.td.wf.TimeDescriptor(0.,1024,4*baud),raw.tolist())
        output=self.applyDfe(
            waveform,baud_rate=baud,levels=2,amplitude=2.,dfe_taps_input='[.25,.15,.1]')
        self.assertGreaterEqual(min(output),-1.-1.e-14)
        removed=len(waveform)-len(output)
        np.testing.assert_allclose(output,symbols[index[removed:]],rtol=0.,atol=3.e-16)
        self.assertDfeAlignedDescriptor(output,waveform.td,0.)
        eye=EyeDiagramBitmap(
            YAxisMode='Fixed',YMin=-1.6,YMax=1.6,Rows=128,Cols=64,
            BaudRate=baud,prbswf=output,EnhancementMode='None',UpsampleMethod='Linear')
        volts=eye.minV+np.arange(128)*(eye.maxV-eye.minV)/128
        self.assertEqual(eye.Bitmap()[volts < -1.1].sum(),0.)

    def testDfeDelayCentersEyeWithoutAutoAlignment(self):
        import numpy as np
        from SignalIntegrity.Lib.Eye.EyeDiagramBitmap import EyeDiagramBitmap

        baud=25.e9
        delay=.31/baud
        rng=np.random.default_rng(42)
        symbols=rng.choice([-1.,1.],700)
        for start in [-37.137,52.3]:
            for feedback in [0.,.25]:
                with self.subTest(start=start,feedback=feedback):
                    td=si.td.wf.TimeDescriptor(start/baud,8192,16*baud)
                    clock=start+np.arange(td.K)/16+delay*baud
                    index=np.floor(clock+.5).astype(int)
                    pulse=symbols[100+index]*np.cos(np.pi*(clock-index))
                    raw=pulse+feedback*symbols[99+index]
                    output=self.applyDfe(
                        si.td.wf.Waveform(td,raw.tolist()),baud_rate=baud,levels=2,
                        amplitude=2.,dfe_taps_input=str([feedback]),sample_time_input=delay)
                    self.assertDfeAlignedDescriptor(output,td,delay,feedback != 0.)
                    interior=si.td.wf.Waveform(
                        si.td.wf.TimeDescriptor(output.td.H+512/output.td.Fs,
                                               len(output)-1024,output.td.Fs),
                        list(output)[512:-512])
                    eye=EyeDiagramBitmap(
                        YAxisMode='Fixed',YMin=-1.2,YMax=1.2,Rows=128,Cols=128,
                        BaudRate=baud,prbswf=interior,EnhancementMode='Fixed',
                        EnhancementSteps=2,Levels=2)
                    volts=eye.minV+np.arange(128)*(eye.maxV-eye.minV)/128
                    opening=np.abs(volts)@eye.Bitmap()
                    self.assertGreater(opening[64],.95)
                    self.assertLess(opening[0],.08+abs(feedback))
                    self.assertLessEqual(abs(int(np.argmax(opening))-64),3)

    def testStandaloneDfeTrainsSampleTimeAndCentersEye(self):
        import numpy as np
        from SignalIntegrity.Lib.Eye.EyeDiagramBitmap import EyeDiagramBitmap

        baud=25.e9
        rng=np.random.default_rng(42)
        for levels,sps,start,feedback,phase in [
                (2,16.,-37.137,.25,.313),(4,9.7,52.3,.15,.313),
                (2,16.,52.3,0.,.313),(2,16.,52.3,.25,.987)]:
            with self.subTest(levels=levels,sps=sps,start=start,feedback=feedback,phase=phase):
                alphabet=np.linspace(-1.,1.,levels)
                alphabet/=np.sqrt(np.mean(alphabet**2))
                symbols=rng.choice(alphabet,1100)
                td=si.td.wf.TimeDescriptor(start/baud,int(600*sps),sps*baud)
                clock=start+np.arange(td.K)/sps+phase
                index=np.floor(clock+.5).astype(int)
                raw=symbols[100+index]*np.cos(np.pi*(clock-index))+feedback*symbols[99+index]
                waveform=si.td.wf.Waveform(td,raw.tolist())
                settings=dict(baud_rate=baud,levels=levels,amplitude=2.*alphabet[-1],
                              dfe_taps_input=str([feedback]),sample_time_input=.85/baud)
                trained=self.dfeResult(waveform,train_sample_time=True,**settings)
                delay=trained['sample_time_output']
                self.assertGreaterEqual(delay,0.)
                self.assertLess(delay,1./baud)
                self.assertLess(abs((delay*baud-phase+.5)%1.-.5),.035)
                output=trained['output_waveform_1']
                self.assertDfeAlignedDescriptor(output,td,delay,feedback != 0.)
                replay=self.dfeResult(waveform,**dict(settings,sample_time_input=delay))
                self.assertEqual(replay['sample_time_output'],delay)
                self.assertEqual(output.td,replay['output_waveform_1'].td)
                np.testing.assert_array_equal(output,replay['output_waveform_1'])
                times=np.arange(int(np.ceil(output.td.H*baud))+32,
                                int(np.floor((output.td.H+(len(output)-1)/output.td.Fs)*baud))-32)
                positions=(times/baud-output.td.H)*output.td.Fs
                measured=np.interp(positions,np.arange(len(output)),output)
                symbolShift=int(round(phase-delay*baud))
                expected=symbols[100+times.astype(int)+symbolShift]
                self.assertLess(np.mean((measured-expected)**2),.001)
                wrong=self.applyDfe(waveform,**settings)
                wrongPositions=(times/baud-wrong.td.H)*wrong.td.Fs
                wrongSamples=np.interp(wrongPositions,np.arange(len(wrong)),wrong)
                wrongError=np.min((wrongSamples[:,None]-alphabet)**2,axis=1).mean()
                trainedError=np.min((measured[:,None]-alphabet)**2,axis=1).mean()
                self.assertLess(trainedError,wrongError*.05)
                if levels == 2:
                    interior=si.td.wf.Waveform(
                        si.td.wf.TimeDescriptor(output.td.H+512/output.td.Fs,
                                               len(output)-1024,output.td.Fs),
                        list(output)[512:-512])
                    eye=EyeDiagramBitmap(
                        YAxisMode='Fixed',YMin=-1.2,YMax=1.2,Rows=128,Cols=128,
                        BaudRate=baud,prbswf=interior,EnhancementMode='Fixed',
                        EnhancementSteps=2,Levels=2)
                    volts=eye.minV+np.arange(128)*(eye.maxV-eye.minV)/128
                    opening=np.abs(volts)@eye.Bitmap()
                    self.assertGreater(opening[64],.95)
                    self.assertLessEqual(abs(int(np.argmax(opening))-64),4)

    def testStandaloneDfeRejectsInvalidSettingsAndHandlesDisabledFeedback(self):
        import numpy as np
        from SignalIntegrity.Lib.Exception import SignalIntegrityExceptionDependentWaveform

        waveform=si.td.wf.Waveform(si.td.wf.TimeDescriptor(0.,8,100.e9),.3)
        for taps in ['[]','[0]','[0,0,0]',0.]:
            with self.subTest(taps=taps):
                output=self.applyDfe(waveform,baud_rate=25.e9,levels=2,amplitude=2.,
                                     dfe_taps_input=taps,normalization_offset_input=.1,
                                     normalization_scale_input=.2,bias_input=.05)
                np.testing.assert_allclose(output,[.21]*8,rtol=0.,atol=3.e-16)
        for parameters in [{'baud_rate':0.},{'levels':1},{'amplitude':0.},
                           {'dfe_taps_input':'[True]'},{'dfe_taps_input':'invalid'},
                           {'dfe_taps_input':[np.inf]},
                           {'normalization_scale_input':0.},{'bias_input':np.nan},
                           {'sample_time_input':np.inf},
                           {'train_sample_time':'maybe'}, {'train_sample_time':1},
                           {'train_sample_time':'True'},
                           {'dfe_taps_input':'[.1,.1,.1]'}]:
            with self.subTest(parameters=parameters):
                settings=dict(baud_rate=25.e9)
                settings.update(parameters)
                with self.assertRaises(SignalIntegrityExceptionDependentWaveform):
                    self.applyDfe(waveform,**settings)

    def testStandaloneDfeSchematicDoesNotNeedFfePrecursorCount(self):
        import ast
        import sys
        from unittest.mock import patch
        import SignalIntegrity.App as siapp
        from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless
        from SignalIntegrity.Lib.TimeDomain.Waveform.DependentWaveform import DependentWaveform

        self.addCleanup(os.chdir,os.getcwd())
        self.addCleanup(setattr,sys,'path',sys.path[:])
        with patch.object(siapp,'Project',getattr(siapp,'Project',None),create=True), \
             patch.object(siapp,'Preferences',getattr(siapp,'Preferences',None),create=True):
            app=SignalIntegrityAppHeadless()
            siapp.Preferences['Cache.CacheResults']=False
            siapp.Preferences['Calculation.Processing.StopOnConvergence']=False
            self.assertTrue(app.OpenProjectFile(
                os.path.join(self.projectDirectory,'TestEqualizer.si')))
            self.disableSchematicTraining(app.Drawing.schematic)
            siapp.Project['CalculationProperties.FrequencyPoints']=212
            byRef={device['ref'].GetValue():device for device in app.Drawing.schematic.CircuitDevices()
                   if device['ref'] is not None}
            variables=siapp.Project['Variables']
            taps=ast.literal_eval(variables.VariableByName('ffe_taps').Value())
            precursorVariable=variables.VariableByName('num_precursor_taps')
            evaluate=DependentWaveform.EvaluateTransformFunctionSafely
            for precursor in [int(precursorVariable.Value()),len(taps)-1]:
                with self.subTest(precursor=precursor):
                    precursorVariable['Value']=str(precursor)
                    records=[]

                    def capture(script,args,outputs):
                        if 'DFE_in1' in args:
                            self.assertFalse('num_precursor_taps' in args,
                                             'DFE should not receive FFE precursor information')
                            records.append(args['sample_time_input'])
                        return evaluate(script,args,outputs)

                    with patch.object(DependentWaveform,'EvaluateTransformFunctionSafely',
                                      side_effect=capture):
                        result=app.Simulate()
                    self.assertIn('output waveforms',result)
                    self.assertTrue(records)
                    self.assertEqual(byRef['FFE']['pre'].GetValue(),precursor)

    def testStandaloneDfeSchematicWiringAndNormalizedOutput(self):
        import sys
        import numpy as np
        import SignalIntegrity.App as siapp
        from unittest.mock import patch
        from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless
        from SignalIntegrity.Lib.TimeDomain.Waveform.DependentWaveform import DependentWaveform

        cwd=os.getcwd()
        searchPath=sys.path[:]
        self.addCleanup(os.chdir,cwd)
        self.addCleanup(setattr,sys,'path',searchPath)
        records=[]
        origins=[]
        clocks=[]
        evaluate=DependentWaveform.EvaluateTransformFunctionSafely

        def capture(script,args,outputs):
            result=evaluate(script,args,outputs)
            if script == self.script and 'WFP1_in1' in args:
                origins.append(args['input_waveform_1'].td.H)
                clocks.append(result['sample_time_output'])
                self.assertEqual(result['sample_time_output'],args['sample_time_input'])
            if script == self.dfeScript:
                self.assertEqual(args['sample_time_input'],
                                 float(siapp.Project['Variables'].VariableByName('sample_time').Value()))
                records.append((si.td.wf.Waveform(args['input_waveform_1']),
                                si.td.wf.Waveform(result['output_waveform_1'])))
            return result

        with patch.object(siapp,'Project',getattr(siapp,'Project',None),create=True), \
             patch.object(siapp,'Preferences',getattr(siapp,'Preferences',None),create=True):
            app=SignalIntegrityAppHeadless()
            siapp.Preferences['Cache.CacheResults']=False
            siapp.Preferences['Calculation.Processing.StopOnConvergence']=False
            self.assertTrue(app.OpenProjectFile(
                os.path.join(self.projectDirectory,'TestEqualizer.si')))
            byRef={device['ref'].GetValue():device for device in app.Drawing.schematic.CircuitDevices()
                   if device['ref'] is not None}
            byRef['WFP1']['element_state']['Value']=''
            for name,value in [('ffe_taps','[0.1,1,-0.1]'),('dfe_taps','[0.15,0.05]'),
                               ('num_precursor_taps','1')]:
                siapp.Project['Variables'].VariableByName(name)['Value']=value
            for ref in ('Vo2','Vo3'):
                self.assertFalse(byRef[ref].configuration['Alignment.AutoAlign'])
            siapp.Project['CalculationProperties.FrequencyPoints']=212
            self.disableSchematicTraining(app.Drawing.schematic)
            text=app.Drawing.schematic.NetList().Text()
            connections=[set(zip(line.split()[1::2],line.split()[2::2]))
                         for line in text if line.startswith('connect ')]
            self.assertIn({('DFE','1'),('FFE','2')},connections)
            self.assertIn({('O2','1'),('DFE','2')},connections)
            self.assertIn({('CTLE','2'),('AGCControl','1'),('AGC','1')},connections)
            self.assertIn({('AGC','2'),('RXADC','1')},connections)
            self.assertIn({('RXADC','2'),('FFE','1')},connections)
            systemChanges=[]
            update=app.Drawing.schematic.UpdateDependentWaveforms

            def captureUpdate(*args,**kwargs):
                changed=update(*args,**kwargs)
                systemChanges.append(changed)
                return changed

            with patch.object(DependentWaveform,'EvaluateTransformFunctionSafely',side_effect=capture), \
                 patch.object(app.Drawing.schematic,'UpdateDependentWaveforms',side_effect=captureUpdate):
                result=app.Simulate()
            self.assertIn('output waveforms',result)
            self.assertEqual(len(records),
                             app.Drawing.schematic.DependentSourceCount()+1+sum(systemChanges))
            self.assertEqual(len(origins),len(records))
            original=si.td.wf.Waveform().ReadFromFile('Vo.txt')
            self.assertNotAlmostEqual((origins[-1]-original.td.H)*self.defaults['baud_rate'],0.)
            self.assertEqual(float(siapp.Project['Variables'].VariableByName('sample_time').Value()),
                             clocks[-1])
            settings={variable['Name']:variable.Value() for variable in byRef['DFE'].variablesList}
            for raw,processed in records:
                expected=self.applyDfe(
                    raw,**{name:int(value) if name == 'levels' else
                           value if name in ('dfe_taps_input','ffe_taps_input','train_sample_time')
                           else float(value)
                           for name,value in settings.items()})
                np.testing.assert_array_equal(processed,expected)
            vo2=result['output waveforms'][result['output waveform labels'].index('Vo2')]
            expected=records[-2][1].Adapt(vo2.td)
            np.testing.assert_allclose(vo2,expected,rtol=1.e-11,atol=1.e-12)
            vo3=result['output waveforms'][result['output waveform labels'].index('Vo3')]
            baud=self.defaults['baud_rate']
            start=max(vo2.td.H,vo3.td.H)+128/baud
            end=min(vo2.td.H+(len(vo2)-1)/vo2.td.Fs,
                    vo3.td.H+(len(vo3)-1)/vo3.td.Fs)-128/baud
            rate=min(vo2.td.Fs,vo3.td.Fs)
            td=si.td.wf.TimeDescriptor(start,int((end-start)*rate),rate)
            difference=np.asarray(vo2.Adapt(td))-np.asarray(vo3.Adapt(td))
            amplitude=float(next(variable for variable in byRef['WFP1'].variablesList
                                 if variable['Name'] == 'amplitude').Value())
            self.assertLess(np.sqrt(np.mean(difference**2)),amplitude*2.5e-4)
            self.assertLess(np.max(np.abs(difference)),amplitude*2.5e-3)
            dfeVariables={variable['Name']:variable for variable in byRef['DFE'].variablesList}
            dfeVariables['train_sample_time']['Value']='True'
            with patch.object(DependentWaveform,'EvaluateTransformFunctionSafely',side_effect=capture):
                trained=app.Simulate()
            self.assertIn('output waveforms',trained)
            delay=float(dfeVariables['sample_time_output'].Value())
            self.assertGreaterEqual(delay,0.)
            self.assertLess(delay,1./baud)
            raw,processed=records[-1]
            replay=self.applyDfe(
                raw,**dict({name:int(value) if name == 'levels' else
                            value if name in ('dfe_taps_input','ffe_taps_input','train_sample_time')
                            else float(value) for name,value in settings.items()},
                           train_sample_time='False',sample_time_input=delay))
            np.testing.assert_array_equal(processed,replay)
            self.assertDfeAlignedDescriptor(processed,raw.td,delay)
            for ref in ('Vo2','Vo3'):
                self.assertFalse(byRef[ref].configuration['Alignment.AutoAlign'])

    def equalize(self,waveform,**parameters):
        from SignalIntegrity.Lib.TimeDomain.Waveform.DependentWaveform import DependentWaveform

        namespace=dict(self.defaults,input_waveform_1=waveform,train_equalizer='True',iteration=0)
        namespace.update(parameters)
        return DependentWaveform.EvaluateTransformFunctionSafely(
            self.script,namespace,{'output_waveform_1':None,'equalizer_result':None,
                                   'GDC_output':None,'GDC2_output':None,
                                   'ffe_taps_output':None,'dfe_taps_output':None,
                                   'normalization_offset_output':None,
                                   'normalization_scale_output':None,
                                   'bias_output':None,'sample_time_output':None,
                                   'ffe_taps_input':None,'dfe_taps_input':None})

    def testFixedSettingsBypassTrainingAndNormalizeTapLists(self):
        import ast
        import numpy as np
        from unittest.mock import patch
        from SignalIntegrity.Lib.SParameters.Devices.EqualizerCTLE import CTLE

        waveform=si.td.wf.Waveform(si.td.wf.TimeDescriptor(0.,32,100.e9),
                                 np.linspace(-1.,1.,32).tolist())
        with patch('scipy.optimize.minimize',side_effect=AssertionError('training called')), \
             patch('scipy.optimize.lsq_linear',side_effect=AssertionError('training called')):
            for ffe,dfe,delay in [('1','0',.25),(1.,0.,-.75),
                                  ([1.],[0.],3.25),('[1.]','[0.]',.25)]:
                with self.subTest(ffe=ffe,dfe=dfe,delay=delay):
                    result=self.equalize(
                        waveform,train_equalizer='False',baud_rate=25.e9,levels=2,
                        amplitude=2.,ffe_taps_input=ffe,dfe_taps_input=dfe,
                        GDC_input=-7.,GDC2_input=-2.,
                        GDC_choices='unused',GDC2_choices='unused',
                        normalization_offset_input=.1,normalization_scale_input=2.,
                        bias_input=.2,sample_time_input=delay/25.e9)
                    padding=1024
                    size=1 << (len(waveform)+2*padding-1).bit_length()
                    frequencies=np.fft.rfftfreq(size,1/waveform.td.Fs)
                    ctle=CTLE([0.],-7.,-2.,10.e9,25.e9/80,10.e9,25.e9)
                    response=ctle._Evaluate(frequencies)
                    response[-1]=response[-1].real
                    reflected=np.pad(waveform,(padding,size-len(waveform)-padding),mode='reflect')
                    filtered=np.fft.irfft(np.fft.rfft(reflected)*response,size)[padding:padding+len(waveform)]
                    np.testing.assert_array_equal(result['output_waveform_1'],
                                                  filtered-.1+.4)
                    self.assertAlignedDescriptor(result['output_waveform_1'],waveform.td,.25/25.e9)
                    self.assertEqual(result['GDC_output'],-7.)
                    self.assertEqual(result['GDC2_output'],-2.)
                    self.assertEqual(ast.literal_eval(result['ffe_taps_output']),[1.])
                    self.assertEqual(ast.literal_eval(result['dfe_taps_output']),[0.])
                    self.assertEqual(result['bias_output'],.2)
                    self.assertAlmostEqual(result['sample_time_output']*25.e9,.25,places=13)
                    self.assertEqual(result['normalization_offset_output'],.1)
                    self.assertEqual(result['normalization_scale_output'],2.)
                    self.assertFalse(result['equalizer_result']['trained'])
                    self.assertEqual(result['equalizer_result']['ctle_candidates'],[])
                    self.assertIsNone(result['equalizer_result']['validation_mse'])

        constant=si.td.wf.Waveform(waveform.td,0.)
        fixed=self.equalize(constant,train_equalizer=False,baud_rate=25.e9)
        self.assertEqual(list(fixed['output_waveform_1']),[0.]*len(constant))

    def testFixedDfeAppliesSuppliedCoefficientsWithoutClipping(self):
        import ast
        import numpy as np

        waveform=si.td.wf.Waveform(si.td.wf.TimeDescriptor(0.,64,100.e9),0.)
        result=self.equalize(waveform,train_equalizer='False',baud_rate=25.e9,
                             levels=2,amplitude=2.,ffe_taps_input='[1]',
                             dfe_taps_input='.4',bias_input=2.,max_dfe_tap=0.)
        # A constant positive decision feeds back 0.4 after the first decision UI.
        np.testing.assert_array_equal(result['output_waveform_1'],[2.]*10+[1.6]*54)
        self.assertEqual(ast.literal_eval(result['dfe_taps_output']),[.4])

    def testInvalidFixedEqualizerInputsRaise(self):
        import numpy as np
        from SignalIntegrity.Lib.Exception import SignalIntegrityExceptionDependentWaveform

        waveform=si.td.wf.Waveform(si.td.wf.TimeDescriptor(0.,64,100.e9),0.)
        for parameters in [
                {'train_equalizer':'not a boolean'}, {'train_equalizer':1},
                {'ffe_taps_input':'not a list'}, {'ffe_taps_input':'[]'}, {'ffe_taps_input':'[2]'},
                {'ffe_taps_input':'[True]'}, {'ffe_taps_input':'[[1]]'},
                {'dfe_taps_input':[np.inf]}, {'ffe_taps_input':[1+2j]},
                {'normalization_scale_input':0.}, {'normalization_offset_input':np.nan},
                {'bias_input':np.inf}, {'sample_time_input':np.inf},
                {'GDC_input':1.}, {'GDC2_input':np.nan},
                {'ffe_taps_input':'[1, 0]', 'num_precursor_taps':2}]:
            with self.subTest(parameters=parameters):
                settings=dict(train_equalizer='False',baud_rate=25.e9)
                settings.update(parameters)
                with self.assertRaises(SignalIntegrityExceptionDependentWaveform):
                    self.equalize(waveform,**settings)

    def testTrainedSettingsReplayExactlyAfterSave(self):
        import ast
        import tempfile
        import numpy as np
        import SignalIntegrity.App as siapp
        from unittest.mock import patch
        from SignalIntegrity.App.Device import DeviceWaveformProcessorVariable
        from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless

        rng=np.random.default_rng(117)
        symbols=rng.choice([-.5,.5],1800)
        channel=np.convolve(symbols,[.2,1.,.45,.12])
        waveform=si.td.wf.Waveform(si.td.wf.TimeDescriptor(0.,4*len(channel),100.e9),
                                 np.repeat(channel,4).tolist())
        cwd=os.getcwd()
        self.addCleanup(os.chdir,cwd)
        with patch.object(siapp,'Project',getattr(siapp,'Project',None),create=True), \
             patch.object(siapp,'Preferences',getattr(siapp,'Preferences',None),create=True):
            app=SignalIntegrityAppHeadless()
            self.assertTrue(app.OpenProjectFile(
                os.path.join(self.projectDirectory,'TestEqualizer.si'),writable=True))
            processor=next(device for device in app.Drawing.schematic.CircuitDevices()
                           if isinstance(device,DeviceWaveformProcessorVariable)
                           and device['ref'].GetValue() == 'WFP1')
            parameters=dict(train_equalizer='True',baud_rate='25000000000',levels='2',
                            GDC_choices='[-10]',GDC2_choices='[-3]',num_ffe_taps='5',
                            num_precursor_taps='2',num_dfe_taps='2')
            byName={variable['Name']:variable for variable in processor.variablesList}
            for name,value in parameters.items():
                byName[name]['Value']=value
            labels=[processor['ref'].GetValue()+'_in1']
            trained=processor.Waveforms()[0]
            trained.UpdateWaveform(labels,[waveform],0)
            delay=float(byName['sample_time_output'].Value())
            self.assertGreaterEqual(delay,0.)
            self.assertLess(delay,1/25.e9)
            self.assertAlignedDescriptor(trained,waveform.td,delay)
            self.assertTrue(any(ast.literal_eval(byName['dfe_taps_output'].Value())))
            for stem in ['ffe_taps','dfe_taps','GDC','GDC2','agc_gain','normalization_offset',
                         'normalization_scale','bias','sample_time']:
                byName[stem+'_input']['Value']=byName[stem+'_output'].Value()
            byName['train_equalizer']['Value']='False'
            # Supplied coefficients, not the training counts/limits, govern fixed mode.
            byName['num_ffe_taps']['Value']='1'
            byName['num_dfe_taps']['Value']='0'
            byName['max_dfe_tap']['Value']='0'
            with tempfile.TemporaryDirectory() as directory:
                try:
                    filename=os.path.join(directory,'fixed-equalizer.si')
                    app.SaveProjectToFile(filename)
                    restored=SignalIntegrityAppHeadless()
                    self.assertTrue(restored.OpenProjectFile(filename))
                    processor=next(device for device in restored.Drawing.schematic.CircuitDevices()
                                   if isinstance(device,DeviceWaveformProcessorVariable)
                                   and device['ref'].GetValue() == 'WFP1')
                    frozen=processor.Waveforms()[0]
                    with patch('scipy.optimize.minimize',side_effect=AssertionError('training called')), \
                         patch('scipy.optimize.lsq_linear',side_effect=AssertionError('training called')):
                        frozen.UpdateWaveform(labels,[waveform],0)
                    np.testing.assert_array_equal(frozen,trained)
                    self.assertEqual(frozen.td,trained.td)
                finally:
                    os.chdir(cwd)

    def testSchematicAppliesFixedSettingsWithoutTraining(self):
        import ast
        import sys
        import SignalIntegrity.App as siapp
        from unittest.mock import patch
        from SignalIntegrity.App.Device import DeviceWaveformProcessorVariable
        from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless

        cwd=os.getcwd()
        searchPath=sys.path[:]
        self.addCleanup(os.chdir,cwd)
        self.addCleanup(setattr,sys,'path',searchPath)
        with patch.object(siapp,'Project',getattr(siapp,'Project',None),create=True), \
             patch.object(siapp,'Preferences',getattr(siapp,'Preferences',None),create=True):
            app=SignalIntegrityAppHeadless()
            siapp.Preferences['Cache.CacheResults']=False
            siapp.Preferences['Calculation.Processing.StopOnConvergence']=False
            self.assertTrue(app.OpenProjectFile(
                os.path.join(self.projectDirectory,'TestEqualizer.si')))
            processor=next(device for device in app.Drawing.schematic.CircuitDevices()
                           if isinstance(device,DeviceWaveformProcessorVariable)
                           and device['ref'].GetValue() == 'WFP1')
            byName={variable['Name']:variable for variable in processor.variablesList}
            self.disableSchematicTraining(app.Drawing.schematic)
            with patch('scipy.optimize.minimize',side_effect=AssertionError('training called')), \
                 patch('scipy.optimize.lsq_linear',side_effect=AssertionError('training called')):
                result=app.Simulate()
            self.assertIn('output waveforms',result)
            for stem in ['ffe_taps','dfe_taps']:
                self.assertEqual(byName[stem+'_output'].Value(),
                                 str([float(value) for value in ast.literal_eval(
                                     byName[stem+'_input'].Value())]))
            self.assertEqual(byName['GDC_output'].Value(),str(float(byName['GDC_input'].Value())))
            self.assertEqual(byName['GDC2_output'].Value(),str(float(byName['GDC2_input'].Value())))

    def testSuppliedWaveformImprovesWithoutReference(self):
        import numpy as np

        waveform=si.td.wf.Waveform().ReadFromFile(os.path.join(self.projectDirectory,'Vo.txt'))
        result=self.equalize(waveform)
        output=result['output_waveform_1']
        metrics=result['equalizer_result']
        self.assertEqual(len(metrics['ctle_candidates']),44)
        refined=[candidate for candidate in metrics['ctle_candidates'] if candidate['refined']]
        self.assertEqual(len(refined),3)
        winner=min(refined,key=lambda item:item['total_mse'])
        self.assertEqual((metrics['GDC'],metrics['GDC2']),(winner['GDC'],winner['GDC2']))
        self.assertEqual(metrics['validation_mse'],winner['validation_mse'])
        self.assertLessEqual(max(abs(tap) for tap in metrics['dfe']),.3+1.e-12)
        self.assertLess(metrics['validation_mse'],.2*metrics['unequalized_mse'])
        delay=result['sample_time_output']
        self.assertGreaterEqual(delay,0.)
        self.assertLess(delay,1/self.defaults['baud_rate'])
        self.assertAlignedDescriptor(output,waveform.td,delay)
        self.assertEqual(len(output),len(waveform))
        self.assertTrue(np.all(np.isfinite(output)))
        # Check the emitted waveform, not just the internal training objective.
        first=(output.td.H-waveform.td.H)*waveform.td.Fs
        sps=waveform.td.Fs/self.defaults['baud_rate']
        last_symbol=int((len(waveform)-1)/sps)-self.defaults['num_precursor_taps']-1
        symbols=np.arange(int(.75*len(waveform)/sps),
                          last_symbol-1)+metrics['phase_ui']
        values=np.interp(symbols*sps+delay*waveform.td.Fs-first,np.arange(len(output)),output)
        alphabet=np.linspace(-1.,1.,self.defaults['levels'])
        alphabet*=metrics['normalization_scale']/np.sqrt(np.mean(alphabet**2))
        errors=np.min(np.abs(values[:,None]-alphabet),axis=1)
        self.assertLess(np.mean(errors**2)/(alphabet[1]-alphabet[0])**2,.025)
        self.assertGreater(np.std(errors),1.e-4)

    def testBlindPamRecoveryAndFractionalSamplesPerUI(self):
        import numpy as np

        for levels,sps,dfe in [(2,4.,0),(4,4.,3),(6,4.3,3)]:
            with self.subTest(levels=levels,samplesPerUI=sps,dfe=dfe):
                rng=np.random.default_rng(117)
                symbols=rng.choice(np.linspace(-.5,.5,levels),5000)
                channel=np.convolve(symbols,[.2,1.,.45,.12])
                indices=np.floor(np.arange(int(len(channel)*sps))/sps).astype(int)
                values=channel[indices]+rng.normal(0,.002,len(indices))
                baud=25.e9
                waveform=si.td.wf.Waveform(
                    si.td.wf.TimeDescriptor(-2.e-9,len(values),sps*baud),values.tolist())
                result=self.equalize(waveform,levels=levels,baud_rate=baud,GDC_choices=[0.],GDC2_choices=[0.],
                                     num_ffe_taps=7,num_precursor_taps=2,num_dfe_taps=dfe,amplitude=1.)
                output=result['output_waveform_1']
                phase=result['equalizer_result']['phase_ui']
                first=(output.td.H-waveform.td.H)*waveform.td.Fs
                n=np.arange(3000,4800)
                sampleDelay=result['sample_time_output']
                recovered=np.interp((n+phase)*sps+sampleDelay*waveform.td.Fs-first,np.arange(len(output)),output)
                alphabet=np.linspace(-1.,1.,levels)
                alphabet*=result['equalizer_result']['normalization_scale']/np.sqrt(np.mean(alphabet**2))
                decisions=np.argmin(abs(recovered[:,None]-alphabet),axis=1)
                bestError=1.
                for delay in range(-7,8):
                    for polarity in [-1,1]:
                        target=np.rint((polarity*symbols[n+delay]+.5)*(levels-1)).astype(int)
                        bestError=min(bestError,np.mean(decisions != target))
                self.assertLess(bestError,.01)
                self.assertAlignedDescriptor(output,waveform.td,sampleDelay)
                self.assertEqual(len(output),len(waveform))
                self.assertTrue(np.all(np.isfinite(output)))

    def testCtleSearchMatchesIndependentFitsAndBoundsDfe(self):
        import ast
        import numpy as np

        rng=np.random.default_rng(117)
        symbols=rng.choice([-.5,.5],1800)
        channel=np.convolve(symbols,[1.,.55])
        waveform=si.td.wf.Waveform(
            si.td.wf.TimeDescriptor(0.,4*len(channel),100.e9),
            np.repeat(channel,4).tolist())
        parameters=dict(baud_rate=25.e9,levels=2,num_ffe_taps=1,num_precursor_taps=0,num_dfe_taps=1)
        independent=[]
        for gdc in [0.,-10.]:
            for gdc2 in [0.,-3.]:
                result=self.equalize(waveform,GDC_choices=[gdc],GDC2_choices=[gdc2],**parameters)
                independent.append(result['equalizer_result'])
        result=self.equalize(waveform,GDC_choices='[0, -10]',GDC2_choices='[0, -3]',**parameters)
        metrics=result['equalizer_result']
        winner=min(independent,key=lambda item:item['validation_mse'])
        self.assertEqual((metrics['GDC'],metrics['GDC2']),(winner['GDC'],winner['GDC2']))
        self.assertAlmostEqual(metrics['validation_mse'],winner['validation_mse'],places=12)
        refined=[candidate for candidate in metrics['ctle_candidates'] if candidate['refined']]
        self.assertEqual(len(refined),3)
        for candidate,fit in zip(metrics['ctle_candidates'],independent):
            if candidate['refined']:
                self.assertAlmostEqual(candidate['validation_mse'],fit['validation_mse'],places=12)
        self.assertEqual(metrics['gdc_db'],metrics['GDC'])
        self.assertEqual(metrics['gdc2_db'],metrics['GDC2'])
        self.assertEqual(result['GDC_output'],metrics['gdc_db'])
        self.assertEqual(result['GDC2_output'],metrics['gdc2_db'])
        self.assertEqual(ast.literal_eval(result['ffe_taps_output']),metrics['ffe'])
        self.assertEqual([(item['GDC'],item['GDC2']) for item in metrics['ctle_candidates']],
                         [(0.,0.),(0.,-3.),(-10.,0.),(-10.,-3.)])
        fits=[]
        for limit in [0.,.05,.3,1.]:
            fit=self.equalize(waveform,GDC_choices=[0.],GDC2_choices=[0.],
                              max_dfe_tap=limit,**parameters)['equalizer_result']
            self.assertLessEqual(max(abs(tap) for tap in fit['dfe']),limit+1.e-12)
            fits.append(fit)
        self.assertGreater(abs(fits[-1]['dfe'][0]),.3)
        self.assertLess(fits[-2]['validation_mse'],fits[0]['validation_mse'])

    def testRepeatedExecutionPreservesSamplesAndAppliesDelay(self):
        import numpy as np

        waveform=si.td.wf.Waveform().ReadFromFile(os.path.join(self.projectDirectory,'Vo.txt'))
        for iteration in range(3):
            with self.subTest(iteration=iteration):
                previous=waveform.td
                result=self.equalize(waveform,GDC_choices=[-10.],GDC2_choices=[-3.])
                waveform=result['output_waveform_1']
                delay=result['sample_time_output']
                self.assertGreaterEqual(delay,0.)
                self.assertLess(delay,1/self.defaults['baud_rate'])
                self.assertAlignedDescriptor(waveform,previous,delay)
                self.assertEqual(len(waveform),previous.K)
                self.assertTrue(np.all(np.isfinite(waveform)))

    def testSchematicProcessorInputDoesNotShrinkAcrossIterations(self):
        import sys
        import numpy as np
        from unittest.mock import patch
        import SignalIntegrity.App as siapp
        from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless
        from SignalIntegrity.Lib.TimeDomain.Waveform.DependentWaveform import DependentWaveform

        cwd=os.getcwd()
        searchPath=sys.path[:]
        self.addCleanup(os.chdir,cwd)
        self.addCleanup(setattr,sys,'path',searchPath)
        inputs=[]
        outputSettings=[]
        evaluate=DependentWaveform.EvaluateTransformFunctionSafely

        def capture(equations,sendargs,returnargs):
            if equations != self.script or 'WFP1_in1' not in sendargs:
                return evaluate(equations,sendargs,returnargs)
            waveform=sendargs['input_waveform_1']
            inputs.append(si.td.wf.Waveform(waveform))
            sendargs=dict(sendargs,GDC_choices='[-10]',GDC2_choices='[-3]',train_equalizer='True')
            result=evaluate(equations,sendargs,returnargs)
            self.assertAlignedDescriptor(result['output_waveform_1'],
                                          waveform.td,result['sample_time_output'])
            outputSettings.append((result['ffe_taps_output'],result['GDC_output'],
                                   result['GDC2_output']))
            return result

        with patch.object(siapp,'Project',getattr(siapp,'Project',None),create=True), \
             patch.object(siapp,'Preferences',getattr(siapp,'Preferences',None),create=True):
            app=SignalIntegrityAppHeadless()
            siapp.Preferences['Cache.CacheResults']=False
            siapp.Preferences['Calculation.Processing.StopOnConvergence']=False
            self.assertTrue(app.OpenProjectFile(
                os.path.join(self.projectDirectory,'TestEqualizer.si')))
            self.disableSchematicTraining(app.Drawing.schematic)
            next(device for device in app.Drawing.schematic.CircuitDevices()
                 if device['ref'].GetValue() == 'WFP1')['element_state']['Value']=''
            with patch.object(DependentWaveform,'EvaluateTransformFunctionSafely',
                              side_effect=capture):
                result=app.Simulate()
            self.assertIn('output waveforms',result)
            self.assertEqual(
                tuple(siapp.Project['Variables'].VariableByName(name)['Value']
                      for name in ['ffe_taps','GDC','GDC2']),
                tuple(str(value) for value in outputSettings[-1]))
        self.assertGreaterEqual(len(inputs),2)
        for waveform in inputs[1:]:
            self.assertEqual(waveform.td,inputs[0].td)
            self.assertEqual(len(waveform),len(inputs[0]))
            np.testing.assert_array_equal(waveform,inputs[0])

    def testInvalidEqualizerInputsRaise(self):
        import numpy as np
        from SignalIntegrity.Lib.Exception import SignalIntegrityExceptionDependentWaveform

        waveform=si.td.wf.Waveform(si.td.wf.TimeDescriptor(0.,4096,425.e9),
                                 np.random.default_rng(17).normal(size=4096).tolist())
        for parameters in [{'baud_rate':0.},{'levels':1},{'amplitude':0.},
                           {'num_ffe_taps':2,'num_precursor_taps':2},{'num_dfe_taps':-1},
                           {'GDC_choices':float('nan')},{'GDC_choices':[]},{'GDC_choices':[1.]},{'GDC2_choices':[1.]},
                           {'GDC2_choices':'[0, float("nan")]'},{'GDC2_choices':[float('inf')]},
                           {'GDC_choices':'[True]'},{'GDC_choices':'not a list'},
                           {'max_dfe_tap':-0.1},{'max_dfe_tap':float('nan')},
                           {'baud_rate':300.e9}]:
            with self.subTest(parameters=parameters):
                with self.assertRaises(SignalIntegrityExceptionDependentWaveform):
                    self.equalize(waveform,**parameters)
        for invalid in [si.td.wf.Waveform(waveform.td,0.),
                        si.td.wf.Waveform(si.td.wf.TimeDescriptor(0.,0,425.e9),[]),
                        si.td.wf.Waveform(si.td.wf.TimeDescriptor(0.,128,425.e9),[1.,-1.]*64),
                        si.td.wf.Waveform(waveform.td,[float('nan')]*4096)]:
            with self.assertRaises(SignalIntegrityExceptionDependentWaveform):
                self.equalize(invalid)

    def expectedDecisionNoiseMse(self,waveform,noise,fit,precursors,levels=2):
        import numpy as np
        from SignalIntegrity.Lib.SParameters.Devices.EqualizerCTLE import CTLE
        from SignalIntegrity.Lib.FrequencyDomain.SpectralDensity import SpectralDensity

        baud=25.e9
        sps=waveform.td.Fs/baud
        frequency=np.asarray(noise.Frequencies())
        omega=2*np.pi*frequency/waveform.td.Fs
        transfer=CTLE([0.],fit['GDC'],fit['GDC2'],.4*baud,baud/80,.4*baud,baud)._Evaluate(frequency)
        ffe=np.zeros(len(frequency),dtype=complex)
        for index,tap in enumerate(fit['ffe']):
            shift=(precursors-index)*sps
            whole=int(np.floor(shift))
            fraction=shift-whole
            ffe+=tap*np.exp(1j*omega*whole)*((1-fraction)+fraction*np.exp(1j*omega))
        first=128+len(fit['ffe'])-precursors-1+len(fit['dfe'])
        last=int((len(waveform)-1)/sps)-precursors-1
        symbols=np.arange(first,last)
        ntrain=fit['training_ui']
        positions=(symbols[ntrain:ntrain+fit['validation_ui']]+fit['phase_ui'])*sps
        positions=positions[len(fit['dfe']):]
        fraction=positions%1
        interpolation=np.sqrt(np.mean(np.abs(
            (1-fraction[:,None])+fraction[:,None]*np.exp(1j*omega))**2,axis=0))
        adc_rms=.4/(2*np.sqrt(2.))/10**((6.02*6.3+1.76)/20)
        adc_density=adc_rms/np.sqrt(100.e9)
        density=np.sqrt((np.asarray(noise.Values())*np.abs(transfer)*fit['agc_gain'])**2
                        +adc_density**2)*np.abs(ffe)*interpolation
        filtered=SpectralDensity(noise.FrequencyList(),density.tolist(),noise.Keven)
        alphabet=np.linspace(-1.,1.,levels)
        alphabet/=np.sqrt(np.mean(alphabet**2))
        spacing=alphabet[1]-alphabet[0]
        return (filtered.TotalRMS()/fit['normalization_scale']/spacing)**2

    def testNoiseAwareTrainingCostMatchesFilteredSpectrum(self):
        import numpy as np
        from SignalIntegrity.Lib.FrequencyDomain.SpectralDensity import SpectralDensity

        for sps,levels in ((4.,2),(4.3,4)):
            with self.subTest(sps=sps,levels=levels):
                symbols=np.random.default_rng(16).choice(np.linspace(-.5,.5,levels),1800)
                channel=np.convolve(symbols,[.2,1.,.4])
                samples=np.interp(np.arange(int(len(channel)*sps))/sps,
                                  np.arange(len(channel)),channel)
                waveform=si.td.wf.Waveform(
                    si.td.wf.TimeDescriptor(0.,len(samples),sps*25.e9),samples.tolist())
                frequency=si.fd.EvenlySpacedFrequencyList(waveform.td.Fs/2,128)
                noise=SpectralDensity(frequency,(3.e-7*(1+np.asarray(frequency)/frequency[-1])).tolist())
                result=self.equalize(
                    waveform,baud_rate=25.e9,levels=levels,amplitude=.4,consider_noise='True',
                    input_noise_1=noise,GDC_choices='[-7]',GDC2_choices='[-2]',
                    num_ffe_taps=3,num_precursor_taps=1,num_dfe_taps=1)
                fit=result['equalizer_result']
                expected=self.expectedDecisionNoiseMse(waveform,noise,fit,1,levels)
                self.assertGreater(expected,0.)
                self.assertAlmostEqual(fit['noise_mse']/expected,1.,places=10)
                self.assertAlmostEqual(fit['total_mse'],
                                       fit['validation_mse']+expected,places=12)
                alphabet=np.linspace(-1.,1.,levels)
                spacing=(alphabet[1]-alphabet[0])/np.sqrt(np.mean(alphabet**2))
                self.assertAlmostEqual(fit['output_noise_rms'],
                                       np.sqrt(expected)*spacing*fit['normalization_scale'],places=12)
                candidate=fit['ctle_candidates'][0]
                self.assertEqual(candidate['total_mse'],fit['total_mse'])

    def testNoiseAwareTrainingPreservesDisabledAndZeroNoiseResults(self):
        import numpy as np
        from SignalIntegrity.Lib.FrequencyDomain.SpectralDensity import SpectralDensity

        symbols=np.random.default_rng(19).choice([-.5,.5],1500)
        samples=np.repeat(np.convolve(symbols,[.2,1.,.3]),4)
        waveform=si.td.wf.Waveform(si.td.wf.TimeDescriptor(0.,len(samples),100.e9),samples.tolist())
        frequency=si.fd.EvenlySpacedFrequencyList(50.e9,128)
        parameters=dict(baud_rate=25.e9,levels=2,GDC_choices='[-7]',GDC2_choices='[0]',
                        num_ffe_taps=3,num_precursor_taps=1,num_dfe_taps=0)
        baseline=self.equalize(waveform,**parameters)
        for consider,noise in [(False,object())]:
            with self.subTest(consider_noise=consider):
                result=self.equalize(waveform,consider_noise=consider,input_noise_1=noise,**parameters)
                np.testing.assert_array_equal(result['output_waveform_1'],baseline['output_waveform_1'])
                self.assertEqual(result['output_waveform_1'].td,baseline['output_waveform_1'].td)
                for name in ('ffe','dfe','GDC','GDC2','sample_time','validation_mse','total_mse'):
                    self.assertEqual(result['equalizer_result'][name],baseline['equalizer_result'][name])
                self.assertEqual(result['equalizer_result']['noise_mse'],0.)
        adcOnly=self.equalize(waveform,consider_noise=True,
                              input_noise_1=SpectralDensity(frequency,[0.]*129),**parameters)
        self.assertGreater(adcOnly['equalizer_result']['noise_mse'],0.)

    def testNoiseAwareTrainingReducesTotalError(self):
        import numpy as np
        from SignalIntegrity.Lib.FrequencyDomain.SpectralDensity import SpectralDensity

        symbols=np.random.default_rng(21).choice([-.5,.5],1800)
        samples=np.repeat(np.convolve(symbols,[.2,1.,.65]),4)
        waveform=si.td.wf.Waveform(si.td.wf.TimeDescriptor(0.,len(samples),100.e9),samples.tolist())
        frequency=si.fd.EvenlySpacedFrequencyList(50.e9,128)
        noise=SpectralDensity(frequency,[1.e-6]*129)
        parameters=dict(baud_rate=25.e9,levels=2,amplitude=.4,input_noise_1=noise,
                        GDC_choices='[-10, 0]',GDC2_choices='[0]',num_ffe_taps=5,
                        num_precursor_taps=2,num_dfe_taps=0)
        signal=self.equalize(waveform,consider_noise=False,**parameters)['equalizer_result']
        aware=self.equalize(waveform,consider_noise=True,**parameters)['equalizer_result']
        previousNoise=self.expectedDecisionNoiseMse(waveform,noise,signal,2)
        self.assertLess(aware['total_mse'],.8*(signal['validation_mse']+previousNoise))
        self.assertLess(aware['noise_mse'],.5*previousNoise)
        self.assertGreater(aware['validation_mse'],signal['validation_mse'])
        winner=min(aware['ctle_candidates'],key=lambda candidate:candidate['total_mse'])
        self.assertEqual((aware['GDC'],aware['GDC2']),(winner['GDC'],winner['GDC2']))

    def testNoiseAwareTrainingRejectsInvalidInputs(self):
        import numpy as np
        from SignalIntegrity.Lib.FrequencyDomain.SpectralDensity import SpectralDensity
        from SignalIntegrity.Lib.Exception import SignalIntegrityExceptionDependentWaveform

        samples=np.repeat(np.random.default_rng(9).choice([-.5,.5],1500),4)
        waveform=si.td.wf.Waveform(si.td.wf.TimeDescriptor(0.,len(samples),100.e9),samples.tolist())
        for parameters in [
                {'consider_noise':'maybe'}, {'consider_noise':1},
                {}, {'input_noise_1':None},
                {'input_noise_1':SpectralDensity([0.,25.e9,50.e9],[0.,-1.,0.])},
                {'input_noise_1':SpectralDensity([0.,25.e9,50.e9],[0.,np.nan,0.])},
                {'input_noise_1':SpectralDensity([0.,25.e9,50.e9],[0.,1.j,0.])},
                {'input_noise_1':SpectralDensity([0.,1.e9,50.e9],[0.,0.,0.])},
                {'input_noise_1':SpectralDensity([0.,60.e9],[0.,1.])}]:
            with self.subTest(parameters=parameters):
                settings=dict(baud_rate=25.e9,levels=2,consider_noise=True,
                              GDC_choices='[0]',GDC2_choices='[0]',num_ffe_taps=3,
                              num_precursor_taps=1,num_dfe_taps=0)
                settings.update(parameters)
                with self.assertRaises(SignalIntegrityExceptionDependentWaveform):
                    self.equalize(waveform,**settings)

    def testTrainingAndValidationUseSeparateBoundedSegments(self):
        import numpy as np
        from SignalIntegrity.Lib.Exception import SignalIntegrityExceptionDependentWaveform
        from SignalIntegrity.Lib.TimeDomain.Waveform.DependentWaveform import DependentWaveform

        symbols=np.random.default_rng(102).choice([-.5,.5],3000)
        samples=np.repeat(np.convolve(symbols,[.2,1.,.3]),4)
        waveform=si.td.wf.Waveform(si.td.wf.TimeDescriptor(0.,len(samples),100.e9),
                                   samples.tolist())
        settings=dict(self.defaults,input_waveform_1=waveform,iteration=0,train_equalizer=True,
                      baud_rate=25.e9,levels=2,GDC_choices='[0]',GDC2_choices='[0]',
                      num_ffe_taps=3,num_precursor_taps=1,num_dfe_taps=1,
                      training_ui=512,validation_ui=256)
        script=(self.script+'\ntrain_symbols_result = symbol_indices[:ntrain].copy()\n'
                'valid_symbols_result = symbol_indices[ntrain:ntrain+nvalid].copy()\n')
        result=DependentWaveform.EvaluateTransformFunctionSafely(
            script,settings,{'train_symbols_result':None,'valid_symbols_result':None,
                             'equalizer_result':None,'output_waveform_1':None})
        train=result['train_symbols_result']
        valid=result['valid_symbols_result']
        self.assertEqual((len(train),len(valid)),(512,256))
        self.assertEqual(valid[0],train[-1]+1)
        self.assertEqual((result['equalizer_result']['training_ui'],
                          result['equalizer_result']['validation_ui']),(512,256))
        self.assertEqual(len(result['output_waveform_1']),len(waveform))
        for limits in [(255,256),(512,127),(0,256),(512,0)]:
            with self.subTest(limits=limits):
                with self.assertRaises(SignalIntegrityExceptionDependentWaveform):
                    self.equalize(waveform,**dict(settings,training_ui=limits[0],
                                                   validation_ui=limits[1]))

    def testTrainingSchematicRunsWithAgcAndAdcNoise(self):
        import sys
        import numpy as np
        import SignalIntegrity.App as siapp
        from unittest.mock import patch
        from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless
        from SignalIntegrity.Lib.TimeDomain.Waveform.DependentWaveform import DependentWaveform

        self.addCleanup(os.chdir,os.getcwd())
        self.addCleanup(setattr,sys,'path',sys.path[:])
        evaluate=DependentWaveform.EvaluateTransformFunctionSafely
        trained=[]
        agc=[]
        dfeNoise=[]

        def capture(script,args,outputs):
            requested=dict(outputs)
            if 'WFP3_in1' in args:
                requested['equalizer_result']=None
            result=evaluate(script,args,requested)
            if 'WFP3_in1' in args:
                trained.append((args['iteration'],result['equalizer_result']))
            if 'AGCControl_in1' in args:
                agc.append((np.ptp(args['input_waveform_1']),result['agc_gain_output']))
            if 'DFE_in1' in args:
                dfeNoise.append(np.asarray(args['input_noise_1']).copy())
            return result

        with patch.object(siapp,'Project',getattr(siapp,'Project',None),create=True), \
             patch.object(siapp,'Preferences',getattr(siapp,'Preferences',None),create=True):
            app=SignalIntegrityAppHeadless()
            siapp.Preferences['Cache.CacheResults']=False
            self.assertTrue(app.OpenProjectFile(os.path.join(self.projectDirectory,'TestEqualizer.si')))
            variables=siapp.Project['Variables']
            for name,value in [('training_ui','512'),('validation_ui','256'),
                               ('num_ffe_taps','5'),('num_precursor_taps','2'),
                               ('adc_enob','3.0')]:
                variables.VariableByName(name)['Value']=value
            byRef={d['ref'].GetValue():d for d in app.Drawing.schematic.CircuitDevices()
                   if d['ref'] is not None}
            with patch.object(DependentWaveform,'EvaluateTransformFunctionSafely',side_effect=capture):
                result=app.Simulate()
                self.assertIn('output waveforms',result)
                self.assertTrue(trained[0][1]['trained'])
                self.assertGreater(len(trained),1)
                self.assertTrue(all(not fit['trained'] for _,fit in trained[1:]))
                self.assertEqual((trained[0][1]['training_ui'],trained[0][1]['validation_ui']),
                                 (512,256))
                self.assertGreater(trained[0][1]['noise_mse'],0.)
                self.assertAlmostEqual(agc[-1][0]*agc[-1][1],.4,places=12)
                withAdc=dfeNoise[-1]
                variables.VariableByName('train')['Value']='False'
                byRef['RXADC'].configuration['Enable']=False
                result=app.Simulate()
                self.assertIn('output waveforms',result)
                withoutAdc=dfeNoise[-1]
                self.assertGreater(np.linalg.norm(withAdc),np.linalg.norm(withoutAdc))


if __name__ == "__main__":
    unittest.main()
