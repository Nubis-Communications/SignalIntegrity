"""
Simulator.py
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

from SignalIntegrity.App import MessageBox as messagebox

from SignalIntegrity.App.SParameterViewerWindow import SParametersDialog
from SignalIntegrity.App.ProgressDialog import ProgressDialog
from SignalIntegrity.App.EyeDiagramDialog import EyeDiagramDialog

from SignalIntegrity.App.SimulatorDialog import SimulatorDialog
from SignalIntegrity.App.StatisticalNoiseDialog import StatisticalNoiseDialog
from SignalIntegrity.App.Result import Result

import SignalIntegrity.App.Project

class Simulator(object):
    def __init__(self,parent):
        self.parent=parent
    def DeleteDialogs(self):
        if hasattr(self,'simulatorDialog'):
            if self.simulatorDialog.winfo_exists():
                self.simulatorDialog.destroy()
        if hasattr(self, 'eyeDiagramDialogs'):
            for key in self.eyeDiagramDialogs.keys():
                if self.eyeDiagramDialogs[key].winfo_exists():
                    self.eyeDiagramDialogs[key].destroy()
        if hasattr(self,'noiseDialog'):
            if self.noiseDialog.winfo_exists():
                self.noiseDialog.destroy()
        for dialog in getattr(self,'noiseBreakdownDialogs',{}).values():
            if dialog.winfo_exists():
                dialog.destroy()

    def SimulatorDialog(self):
        if not hasattr(self,'simulatorDialog'):
            self.simulatorDialog=SimulatorDialog(self)
        if self.simulatorDialog == None:
            self.simulatorDialog=SimulatorDialog(self)
        else:
            if not self.simulatorDialog.winfo_exists():
                self.simulatorDialog=SimulatorDialog(self)
        return self.simulatorDialog

    def NoiseDialog(self):
        if not hasattr(self,'noiseDialog'):
            self.noiseDialog=StatisticalNoiseDialog(self)
        if self.noiseDialog == None:
            self.noiseDialog=StatisticalNoiseDialog(self)
        else:
            if not self.noiseDialog.winfo_exists():
                self.noiseDialog=StatisticalNoiseDialog(self)
        return self.noiseDialog

    def EyeDiagramDialog(self,name):
        if not hasattr(self,'eyeDiagramDialogs'):
            self.eyeDiagramDialogs={}
        if self.eyeDiagramDialogs == None:
            self.eyeDiagramDialogs={}
        if name not in self.eyeDiagramDialogs.keys():
            self.eyeDiagramDialogs[name]=EyeDiagramDialog(self,name)
        else:
            if not self.eyeDiagramDialogs[name].winfo_exists():
                self.eyeDiagramDialogs[name]=EyeDiagramDialog(self,name)
        return self.eyeDiagramDialogs[name]

    def UpdateWaveforms(self,outputWaveformList,outputWaveformLabels):
        self.SimulatorDialog().UpdateWaveforms(outputWaveformList,outputWaveformLabels).state('normal')

    def UpdateNoise(self,statistical_noise_analysis):
        self.NoiseDialog().UpdateNoiseSpectralDensities(statistical_noise_analysis).state('normal')
        if not hasattr(self,'noiseBreakdownDialogs'):
            self.noiseBreakdownDialogs={}
        displayNames=statistical_noise_analysis.get('noise_display_output_names',statistical_noise_analysis.get('output_names',[]))
        probeNames=[device['ref'].GetValue() for device in self.parent.Drawing.schematic.CircuitDevices()
                    if device['ref'] is not None and device['noise'] is not None
                    and device['noise'].GetValue() == 'full breakdown'
                    and device['ref'].GetValue() in displayNames
                    and device['ref'].GetValue() in (statistical_noise_analysis.get('contributions') or {})]
        for name in list(self.noiseBreakdownDialogs):
            if name not in probeNames:
                dialog=self.noiseBreakdownDialogs.pop(name)
                if dialog.winfo_exists():
                    dialog.destroy()
        for name in probeNames:
            if name not in self.noiseBreakdownDialogs or not self.noiseBreakdownDialogs[name].winfo_exists():
                self.noiseBreakdownDialogs[name]=StatisticalNoiseDialog(self)
            dialog=self.noiseBreakdownDialogs[name]
            dialog.UpdateNoiseBreakdown(statistical_noise_analysis,name).state('normal')
            dialog.SimulateDoer.Activate(True)

    def UpdateEyeDiagrams(self,eyeDiagramDict):
        import SignalIntegrity.Lib as si
        from SignalIntegrity.App.EyeDiagram import EyeDiagram
        from SignalIntegrity.Lib.CallBacker import CallBacker
        diagrams=[]
        for eye in eyeDiagramDict:
            diagram=EyeDiagram(None,eye['Name'],headless=True)
            diagram.prbswf=eye['Waveform']
            diagram.baudrate=eye['BaudRate']
            diagram.config=eye['Config']
            if 'ExternalNoise' in eye:
                diagram.config.SetExternalNoise(eye['ExternalNoise'])
            callback=CallBacker()
            progressDialog=ProgressDialog(self.parent,"Eye Diagram Processing",callback,
                lambda: diagram.CalculateEyeDiagram(self.parent.fileparts.FileNameTitle(),callback.callback))
            try:
                progressDialog.GetResult()
            except si.SignalIntegrityException as e:
                messagebox.showerror('Eye Diagram',e.parameter+': '+e.message)
                return None
            diagrams.append(diagram)
        return diagrams
    def _ProcessWaveforms(self,callback=None):
        return self.transferMatriceProcessor.ProcessWaveforms(self.inputWaveformList,
                                                              time_before_0=SignalIntegrity.App.Project['CalculationProperties'].TimeBeforeZero())
    def Simulate(self,TransferMatricesOnly=False):
        from SignalIntegrity.App.ConfigurationProperty import ConfigurationError
        self.parent.statusbar.set('Simulating')
        netList=self.parent.Drawing.schematic.NetList()
        import SignalIntegrity.Lib as si
        cacheFileName=None
        if SignalIntegrity.App.Preferences['Cache.CacheResults']:
            cacheFileName=self.parent.fileparts.FileNameTitle()+'_'+SignalIntegrity.App.Project['Projects'][SignalIntegrity.App.Project['Selected']]['Name']
            SignalIntegrity.App.Preferences['Cache'].ApplyPreferences()
        SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()
        # if the schematic can generate transfer parameters, let it run, otherwise, if it can't and there are no other
        # waveforms (i.e. eye waveforms or waveforms), then let it run through and fail.  If it can't generate transfer
        # parameters and there are eye waveforms, just skip over the transfer parameter generation.
        def prepareSimulation(preserveDependentWaveforms=False):
            nonlocal netList
            netList=self.parent.Drawing.schematic.NetList()
            fd=SignalIntegrity.App.Project['CalculationProperties'].FrequencyList()
            snp=si.p.SimulatorNumericParser(fd,
                cacheFileName=None if preserveDependentWaveforms else cacheFileName,
                Z0=SignalIntegrity.App.Project['CalculationProperties.ReferenceImpedance'],
                allowParallel=self.parent.AllowParallelization())
            snp.AddLines(netList.Text())
            progressDialog=ProgressDialog(self.parent,"Transfer Parameters",snp,snp.TransferMatrices, granularity=1.0)
            try:
                self.transferMatrices=progressDialog.GetResult()
            except si.SignalIntegrityException as e:
                self.parent.statusbar.set('Calculation Failed')
                messagebox.showerror('Simulator',e.parameter+': '+e.message)
                return False

            self.outputWaveformLabels = netList.OutputNames()
            self.sourceNames = netList.SourceNames()
            self.noiseSourceNames = netList.NoiseSourceNames()

            if TransferMatricesOnly:
                return True

            calculateInputs=lambda:self.parent.Drawing.schematic.InputWaveforms(
                preserveDependentWaveforms=preserveDependentWaveforms)
            progressDialog=ProgressDialog(self.parent,"Input Waveforms",self.parent.Drawing.schematic,calculateInputs, granularity=1.0)
            try:
                self.inputWaveformList=progressDialog.GetResult()
            except si.SignalIntegrityException as e:
                self.parent.statusbar.set('Calculation Failed')
                messagebox.showerror('Simulator',e.parameter+': '+e.message)
                return False

            diresp=None
            for r in range(len(self.outputWaveformLabels)):
                for c in range(len(self.inputWaveformList)):
                    if self.outputWaveformLabels[r][:3]=='di/' or self.outputWaveformLabels[r][:2]=='d/':
                        if diresp == None:
                            diresp=si.fd.Differentiator(fd).Response()
                        #print 'differentiate: '+self.outputWaveformLabels[r]
                        for n in range(len(self.transferMatrices)):
                            self.transferMatrices[n][r][c]=self.transferMatrices[n][r][c]*diresp[n]

            if not SignalIntegrity.App.Project['CalculationProperties'].IsEvenlySpaced():
                fd=SignalIntegrity.App.Project['CalculationProperties'].FrequencyList(force_evenly_spaced = True)
                self.transferMatrices=self.transferMatrices.Resample(fd)

            self.transferMatriceProcessor=si.td.f.TransferMatricesProcessor(self.transferMatrices)
            SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()

            progressDialog = ProgressDialog(self.parent,"Frequency Responses",self.transferMatriceProcessor.TransferMatrices,self.transferMatriceProcessor.TransferMatrices._FrequencyResponses)
            try:
                result = progressDialog.GetResult()
                if result == None:
                    raise ValueError
            except:
                self.parent.statusbar.set('Calculation Failed')
                messagebox.showerror('Simulator','Frequency responses were not calculated')
                return False

            def _PrecalculateImpulseReseponses():
                from SignalIntegrity.Lib.TimeDomain.Waveform.Waveform import Waveform
                return self.transferMatriceProcessor.TransferMatrices._ImpulseResponses(
                    [wflm.td.Fs if isinstance(wflm,Waveform) and wflm.td is not None else None for wflm in self.inputWaveformList],time_before_0=SignalIntegrity.App.Project['CalculationProperties'].TimeBeforeZero())

            progressDialog = ProgressDialog(self.parent,"Impulse Responses",self.transferMatriceProcessor.TransferMatrices,_PrecalculateImpulseReseponses)
            try:
                result = progressDialog.GetResult()
                if result == None:
                    raise ValueError
            except:
                self.parent.statusbar.set('Calculation Failed')
                messagebox.showerror('Simulator','Impulse responses were not calculated')
                return False
            return True

        if TransferMatricesOnly or self.parent.TransferParametersDoer.active or len(self.parent.Drawing.schematic.OtherWaveforms()) == 0:
            if not prepareSimulation():
                return
            if TransferMatricesOnly:
                self.outputWaveformLabels,self.sourceNames,self.transferMatrices = netList.LinearizeWaveformProcessorTransferMatrices(
                    self.transferMatrices)
                self.outputWaveformLabels,self.sourceNames,self.transferMatrices = self.transferMatrices.Remove(
                    self.outputWaveformLabels,self.sourceNames,[],self.noiseSourceNames)
                self.parent.statusbar.set('Calculation Complete')
                return Result('simulation',{'source names':self.sourceNames,
                    'output waveform labels':self.outputWaveformLabels,'transfer matrices':self.transferMatrices,
                    'variables':SignalIntegrity.App.Project['Variables'].Dictionary()})
        #Outer iterations loop for iterative nonlinear solutions - repeats the processing of waveforms on each
        #iteration and updates the values of the dependent waveforms.
        stopOnConvergence = SignalIntegrity.App.Preferences['Calculation.Processing.StopOnConvergence']
        maximumProcessingIterations = SignalIntegrity.App.Preferences['Calculation.Processing.MaximumProcessingIterations']
        iterations = self.parent.Drawing.schematic.ProcessingIterationCount(stopOnConvergence,maximumProcessingIterations)
        iterationLimit = self.parent.Drawing.schematic.ProcessingIterationCount(True,maximumProcessingIterations)

        AutoShutoff = stopOnConvergence and iterations > 1
        lastOutputWaveformList = None

        systemChanged=False
        i=0
        while i < int(iterations):
            if systemChanged:
                if not prepareSimulation(True):
                    return
                systemChanged=False
            iterationStatus = 'Waveform Processing iteration {0} of {1}'.format(i+1,iterations)
            self.parent.statusbar.set(iterationStatus)
            if TransferMatricesOnly or self.parent.TransferParametersDoer.active or len(self.parent.Drawing.schematic.OtherWaveforms()) == 0:
                progressDialog=ProgressDialog(self.parent,iterationStatus,self.transferMatriceProcessor,self._ProcessWaveforms)
                try:
                    outputWaveformList = progressDialog.GetResult()
                except si.SignalIntegrityException as e:
                    self.parent.statusbar.set('Calculation Failed')
                    messagebox.showerror('Simulator',e.parameter+': '+e.message)
                    return

                for r in range(len(outputWaveformList)):
                    if self.outputWaveformLabels[r][:3]=='di/' or self.outputWaveformLabels[r][:2]=='i/':
                        #print 'integrate: '+self.outputWaveformLabels[r]
                        outputWaveformList[r]=outputWaveformList[r].Integral()
            else:
                outputWaveformList = []
                self.outputWaveformLabels = []

            try:
                otherWaveformsTemp=self.parent.Drawing.schematic.OtherWaveforms()
                otherWaveformLabelsTemp=netList.WaveformNames()
                otherWaveforms=[]
                otherWaveformLabels=[]
                for wi in range(len(otherWaveformsTemp)):
                    if not otherWaveformsTemp[wi] is None:
                        otherWaveforms.append(otherWaveformsTemp[wi])
                        otherWaveformLabels.append(otherWaveformLabelsTemp[wi])
                del otherWaveformsTemp
                del otherWaveformLabelsTemp

                outputWaveformList+=otherWaveforms

                sourceNamesToShow=netList.SourceNamesToShow()
                otherWaveformLabels+=sourceNamesToShow
                outputWaveformList+=[self.inputWaveformList[self.sourceNames.index(snt)] for snt in sourceNamesToShow]
            except si.SignalIntegrityException as e:
                self.parent.statusbar.set('Calculation Failed')
                messagebox.showerror('Simulator',e.parameter+': '+e.message)
                return

            for outputWaveformIndex in range(len(outputWaveformList)):
                outputWaveform=outputWaveformList[outputWaveformIndex]
                outputWaveformLabel = (self.outputWaveformLabels+otherWaveformLabels)[outputWaveformIndex]
                for device in self.parent.Drawing.schematic.CircuitDevices():
                    if device['partname'].GetValue() in ['Output',
                                                         'DifferentialVoltageOutput',
                                                         'CurrentOutput',
                                                         'EyeProbe',
                                                         'DifferentialEyeProbe',
                                                         'EyeWaveform',
                                                         'Waveform']:
                        if device['ref'].GetValue() == outputWaveformLabel:
                            # probes may have different kinds of gain specified
                            gainProperty = device['gain']
                            gain=gainProperty.GetValue()
                            offset=device['offset'].GetValue()
                            delay=device['td'].GetValue()
                            if device['ac_coupled'].GetValue() == 'true':
                                import numpy as np
                                outputWaveform = outputWaveform - np.mean(outputWaveform)
                            if gain != 1.0 or offset != 0.0 or delay != 0.0:
                                outputWaveform = outputWaveform.DelayBy(delay)*gain+offset
                            outputWaveformList[outputWaveformIndex]=outputWaveform
                            break

            #Having calculated intermediate output waveform values, can update all dependent waveforms now.
            try:
                if (iterations > 1):
                    #First check output waveforms to see if they are all empty - implies impulse response too long
                    allOutputsEmpty = True
                    for outputWaveform in outputWaveformList:
                        if (len(outputWaveform) > 1):
                            allOutputsEmpty = False
                            break
                    if (allOutputsEmpty):
                        messagebox.showerror('Simulator', 'Output waveforms empty: Decrease impulse response or increase waveform duration')
                        return
                    #Now if that is fine - update the dependent waveforms
                    systemChanged=self.parent.Drawing.schematic.UpdateDependentWaveforms(
                        self.transferMatrices,self.outputWaveformLabels,outputWaveformList,i,otherWaveformLabels,
                        netlist=netList)
            except si.SignalIntegrityException as e:
                messagebox.showerror('Simulator',e.parameter+': '+e.message)
                return

            if systemChanged:
                if i+1 >= iterationLimit:
                    self.parent.statusbar.set('Calculation Failed')
                    messagebox.showerror('Simulator',
                        'System variables still changing after maximum waveform processing iterations ('+
                        str(iterationLimit)+')')
                    return
                iterations=min(iterations+1,iterationLimit)
                lastOutputWaveformList=None
                i+=1
                continue

            if AutoShutoff and lastOutputWaveformList is not None:
                converged = True
                for j in range(len(outputWaveformList)):
                    import numpy
                    #Calculate magnitude of change for each waveform
                    diffWvfm = outputWaveformList[j] - lastOutputWaveformList[j]
                    magnChange = numpy.sqrt(numpy.mean(numpy.square(diffWvfm)))

                    #Calculate "changed" threshold based on average intensity of old waveform plus a user defined scaling factor
                    threshold = numpy.sqrt(numpy.mean(numpy.square(lastOutputWaveformList[j])))*SignalIntegrity.App.Preferences['Calculation.Processing.ConvergenceThreshold']

                    #Minimum threshold to avoid issue with close to 0 waveforms - kinda arbitrary
                    MIN_THRESHOLD = 1E-7
                    threshold = numpy.max([MIN_THRESHOLD, threshold])

                    #If change bigger than threshold, did not converge, so keep iterating
                    if (magnChange > threshold):
                        converged = False
                        break

                #If converged, can exit out of the iteration loop
                if (converged):
                    #Update iterations to account for the number of iterations actually done
                    iterations = i + 1
                    break

            lastOutputWaveformList = outputWaveformList
            i+=1

        #Resampling happens outside of iterative solver, to keep dependent waveforms in most native time base and avoid unnecessary conversions
        userSampleRate=SignalIntegrity.App.Project['CalculationProperties.UserSampleRate']
        outputWaveformList = [wf.Adapt(
            si.td.wf.TimeDescriptor(wf.td.H,int(wf.td.K*userSampleRate/wf.td.Fs),userSampleRate))
                for wf in outputWaveformList[:len(self.outputWaveformLabels)]]+outputWaveformList[len(self.outputWaveformLabels):]
        outputWaveformLabels=self.outputWaveformLabels+otherWaveformLabels

        transferOutputNames,self.sourceNames,self.transferMatrices = netList.LinearizeWaveformProcessorTransferMatrices(
            self.transferMatrices)
        self.outputWaveformLabels=transferOutputNames
        hiddenWaveformProcessorLabels=set(netList.WaveformProcessorOutputNames()+netList.WaveformProcessorSourceNames())
        visibleWaveformIndices=[i for i,name in enumerate(outputWaveformLabels)
                                if name not in hiddenWaveformProcessorLabels]
        outputWaveformList=[outputWaveformList[i] for i in visibleWaveformIndices]
        outputWaveformLabels=[outputWaveformLabels[i] for i in visibleWaveformIndices]
        processorSourceNamesToShow=netList.WaveformProcessorSourceNamesToShow()
        processorSourceWaveforms=[self.inputWaveformList[netList.SourceNames().index(name)]
                                  for name in processorSourceNamesToShow]

        try:
            from SignalIntegrity.App.StatisticalNoiseAnalysis import StatisticalNoiseAnalysis
            sna = StatisticalNoiseAnalysis(self.parent.Drawing.schematic,
                                           self.transferMatrices,
                                           outputWaveformList,
                                           outputWaveformLabels,
                                           transferOutputNames,
                                           self.sourceNames,
                                           netlist=netList
                                           )
        except ConfigurationError:
            raise
        except:
            self.parent.statusbar.set('Calculation Failed')
            messagebox.showerror('Simulator','Noise analysis failed')
            return

        # gather up the eye probes and create a dialog for each one
        eyeDiagramDict=[]
        for outputWaveformIndex in range(len(outputWaveformList)):
            outputWaveform=(outputWaveformList)[outputWaveformIndex]
            outputWaveformLabel = (outputWaveformLabels)[outputWaveformIndex]
            for device in self.parent.Drawing.schematic.CircuitDevices():
                if device['partname'].GetValue() in ['EyeProbe','DifferentialEyeProbe','EyeWaveform']:
                    matched = device['ref'].GetValue() == outputWaveformLabel
                    if matched:
                        device.configuration.SetExternalNoise(sna.Noise(outputWaveformLabel))
                        if device['eyestate'].GetValue() == 'on':
                            eyeDict={'Name':outputWaveformLabel,
                                     'BaudRate':device['br'].GetValue(),
                                     'Waveform':(outputWaveformList)[(outputWaveformLabels).index(outputWaveformLabel)],
                                     'Config':device.configuration,
                                     'ExternalNoise':sna.Noise(outputWaveformLabel)}
                            eyeDiagramDict.append(eyeDict)
                        break
        eyeDiagrams=self.UpdateEyeDiagrams(eyeDiagramDict)
        if eyeDiagrams is None:
            return
        if any(variable['ReadOnly'] for waveform in self.parent.Drawing.schematic.dependentWaveforms
               for variable in waveform.VariablesList):
            self.parent.Drawing.DrawSchematic(evaluateEquations=False)
        self.parent.root.update()
        self.parent.statusbar.set('Calculation Complete')
        return Result('simulation',{'source names':self.sourceNames,
            'output waveform labels':outputWaveformLabels,
            'transfer output labels':transferOutputNames,
            'transfer matrices':self.transferMatrices,
            'output waveforms':outputWaveformList,
            'other waveform labels':otherWaveformLabels+processorSourceNamesToShow,
            'other waveforms':otherWaveforms+processorSourceWaveforms,
            'display additional waveform labels':processorSourceNamesToShow,
            'display additional waveforms':processorSourceWaveforms,
            'eye diagram labels':[eye['Name'] for eye in eyeDiagramDict],
            'eye diagrams':eyeDiagrams,'noise':sna,
            'variables':SignalIntegrity.App.Project['Variables'].Dictionary()})

    def VirtualProbe(self,TransferMatricesOnly=False):
        self.parent.statusbar.set('Calculating Virtual Probe')
        netList=self.parent.Drawing.schematic.NetList()
        netListText=netList.Text()
        import SignalIntegrity.Lib as si
        cacheFileName=None
        if SignalIntegrity.App.Preferences['Cache.CacheResults']:
            cacheFileName=self.parent.fileparts.FileNameTitle()
            SignalIntegrity.App.Preferences['Cache'].ApplyPreferences()
        SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()
        snp=si.p.VirtualProbeNumericParser(
            SignalIntegrity.App.Project['CalculationProperties'].FrequencyList(),
            cacheFileName=cacheFileName,
            Z0=SignalIntegrity.App.Project['CalculationProperties.ReferenceImpedance'])
        snp.AddLines(netListText)
        progressDialog=ProgressDialog(self.parent,"Transfer Parameters",snp,snp.TransferMatrices, granularity=1.0)
        try:
            self.transferMatrices=progressDialog.GetResult()
        except si.SignalIntegrityException as e:
            self.parent.statusbar.set('Calculation Failed')
            messagebox.showerror('Virtual Probe',e.parameter+': '+e.message)
            return

        self.outputWaveformLabels=netList.OutputNames()
        self.sourceNames=netList.MeasureNames()

        if TransferMatricesOnly:
            self.parent.statusbar.set('Calculation Complete')
            return Result('virtual probe',{'source names':self.sourceNames,
                'output waveform labels':self.outputWaveformLabels,'transfer matrices':self.transferMatrices,
                'variables':SignalIntegrity.App.Project['Variables'].Dictionary()})

        if not SignalIntegrity.App.Project['CalculationProperties'].IsEvenlySpaced():
            fd=SignalIntegrity.App.Project['CalculationProperties'].FrequencyList(force_evenly_spaced = True)
            self.transferMatrices=self.transferMatrices.Resample(fd)

        self.transferMatriceProcessor=si.td.f.TransferMatricesProcessor(self.transferMatrices)
        SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()

        try:
            self.inputWaveformList=self.parent.Drawing.schematic.MeasurementWaveforms(self.sourceNames)
        except si.SignalIntegrityException as e:
            self.parent.statusbar.set('Calculation Failed')
            messagebox.showerror('Virtual Probe',e.parameter+': '+e.message)
            return

        progressDialog=ProgressDialog(self.parent,"Waveform Processing",self.transferMatriceProcessor,self._ProcessWaveforms)
        try:
            outputWaveformList = progressDialog.GetResult()
        except si.SignalIntegrityException as e:
            self.parent.statusbar.set('Calculation Failed')
            messagebox.showerror('Virtual Probe',e.parameter+': '+e.message)
            return

        try:
            otherWaveformsTemp=self.parent.Drawing.schematic.OtherWaveforms()
            otherWaveformLabelsTemp=netList.WaveformNames()
            otherWaveforms=[]
            otherWaveformLabels=[]
            for wi in range(len(otherWaveformsTemp)):
                if not otherWaveformsTemp[wi] is None:
                    otherWaveforms.append(otherWaveformsTemp[wi])
                    otherWaveformLabels.append(otherWaveformLabelsTemp[wi])
            del otherWaveformsTemp
            del otherWaveformLabelsTemp

            outputWaveformList+=otherWaveforms
            sourceNamesToShow=netList.SourceNamesToShow()
            otherWaveformLabels+=sourceNamesToShow
            outputWaveformList+=[self.inputWaveformList[self.sourceNames.index(snt)] for snt in sourceNamesToShow]
        except si.SignalIntegrityException as e:
            self.parent.statusbar.set('Calculation Failed')
            messagebox.showerror('Simulator',e.parameter+': '+e.message)
            return

        for outputWaveformIndex in range(len(outputWaveformList)):
            outputWaveform=outputWaveformList[outputWaveformIndex]
            outputWaveformLabel = (self.outputWaveformLabels+otherWaveformLabels)[outputWaveformIndex]
            for device in self.parent.Drawing.schematic.CircuitDevices():
                if device['partname'].GetValue() in ['Output',
                                                     'DifferentialVoltageOutput',
                                                     'CurrentOutput',
                                                     'EyeProbe',
                                                     'DifferentialEyeProbe',
                                                     'EyeWaveform',
                                                     'Waveform']:
                    if device['ref'].GetValue() == outputWaveformLabel:
                        # probes may have different kinds of gain specified
                        gainProperty = device['gain']
                        gain=gainProperty.GetValue()
                        offset=device['offset'].GetValue()
                        delay=device['td'].GetValue()
                        if device['ac_coupled'].GetValue() == 'true':
                            import numpy as np
                            outputWaveform = outputWaveform - np.mean(outputWaveform)
                        if gain != 1.0 or offset != 0.0 or delay != 0.0:
                            outputWaveform = outputWaveform.DelayBy(delay)*gain+offset
                        outputWaveformList[outputWaveformIndex]=outputWaveform
                        break
        userSampleRate=SignalIntegrity.App.Project['CalculationProperties.UserSampleRate']
        outputWaveformList = [wf.Adapt(
            si.td.wf.TimeDescriptor(wf.td.H,int(wf.td.K*userSampleRate/wf.td.Fs),userSampleRate))
                for wf in outputWaveformList]
        outputWaveformLabels=self.outputWaveformLabels+otherWaveformLabels
        # gather up the eye probes and create a dialog for each one
        eyeDiagramDict=[]
        for outputWaveformIndex in range(len(outputWaveformList)):
            outputWaveform=outputWaveformList[outputWaveformIndex]
            outputWaveformLabel = outputWaveformLabels[outputWaveformIndex]
            for device in self.parent.Drawing.schematic.CircuitDevices():
                if device['partname'].GetValue() in ['EyeProbe','DifferentialEyeProbe']:
                    if device['ref'].GetValue() == outputWaveformLabel:
                        if device['eyestate'].GetValue() == 'on':
                            eyeDict={'Name':outputWaveformLabel,
                                     'BaudRate':device['br'].GetValue(),
                                     'Waveform':outputWaveformList[self.outputWaveformLabels.index(outputWaveformLabel)],
                                     'Config':device.configuration}
                            eyeDiagramDict.append(eyeDict)
                        break
        eyeDiagrams=self.UpdateEyeDiagrams(eyeDiagramDict)
        if eyeDiagrams is None:
            return
        self.parent.statusbar.set('Calculation Complete')
        return Result('virtual probe',{'source names':self.sourceNames,
            'output waveform labels':outputWaveformLabels,
            'transfer output labels':self.outputWaveformLabels,
            'transfer matrices':self.transferMatrices,'output waveforms':outputWaveformList,
            'eye diagram labels':[eye['Name'] for eye in eyeDiagramDict],
            'eye diagrams':eyeDiagrams,'variables':SignalIntegrity.App.Project['Variables'].Dictionary()})

