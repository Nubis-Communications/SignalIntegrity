"""
SignalIntegrityAppHeadless.py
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
import sys
import os
import math
from functools import wraps

from SignalIntegrity.App.Files import FileParts
from SignalIntegrity.App.Schematic import Schematic
from SignalIntegrity.App.Preferences import Preferences
from SignalIntegrity.App.ProjectFile import ProjectFile
from SignalIntegrity.App.TikZ import TikZ
from SignalIntegrity.App.EyeDiagram import EyeDiagram
from SignalIntegrity.App.PartPicture import PartPicture
from SignalIntegrity.App.Archive import Archive,SignalIntegrityExceptionArchive
from SignalIntegrity.Lib.Exception import SignalIntegrityException
import SignalIntegrity.App.Project
from SignalIntegrity.App.Result import Result

def _RetainCalculationResults(calculate):
    @wraps(calculate)
    def run(self,*args,**kwargs):
        self.calculationResults=None
        self.savedResultsStale=True
        result=None
        try:
            result=calculate(self,*args,**kwargs)
            return result
        finally:
            self.calculationResults=result if result else None
    return run

class ProjectStack(object):
    def __init__(self):
        self.stack=[]
    def Push(self):
        import copy
        ProjectCopy=copy.deepcopy(SignalIntegrity.App.Project)
        cwdCopy=os.getcwd()
        self.stack.append((ProjectCopy,cwdCopy))
        #print('pushed - stack depth: ',len(self.stack))
        return len(self.stack)
    def Pull(self,level=0):
        import copy
        ProjectCopy,cwdCopy=self.stack[level-1]
        SignalIntegrity.App.Project=copy.deepcopy(ProjectCopy)
        os.chdir(cwdCopy)
        self.stack=self.stack[:level-1]
        #print('pulled - stack depth: ',len(self.stack))
        return self

class DrawingHeadless(object):
    def __init__(self,parent):
        self.parent=parent
        self.canvas = TikZ()
        self.schematic = Schematic()
    def DrawSchematic(self,canvas=None,evaluateEquations=True):
        if canvas==None:
            canvas=self.canvas
        if SignalIntegrity.App.Project is None:
            return
        canvas.textSpacing=PartPicture.defaultTextSpacing
        drawingPropertiesProject=SignalIntegrity.App.Project['Drawing.DrawingProperties']
        grid=drawingPropertiesProject['Grid']
        originx=drawingPropertiesProject['Originx']
        originy=drawingPropertiesProject['Originy']
        if evaluateEquations:
            SignalIntegrity.App.Project.EvaluateEquations()
        schematicPropertiesList=SignalIntegrity.App.Project['Variables'].DisplayStrings(True,False,False)
        V=len(schematicPropertiesList)
        locations=[(0+7,0+canvas.textSpacing*(v+1)+3) for v in range(V)]

        for v in range(V):
            canvas.create_text(locations[v][0],locations[v][1],text=schematicPropertiesList[v],anchor='sw',fill='black')

        devicePinConnectedList=self.schematic.DevicePinConnectedList()
        foundAPort=False
        foundASource=False
        foundAnOutput=False
        foundSomething=False
        foundAMeasure=False
        foundAStim=False
        foundAnUnknown=False
        foundASystem=False
        foundACalibration=False
        foundANetworkAnalyzerModel=False
        foundAWaveform=False
        foundDependentSource = False
        visible={id(device):connected for device,connected in zip(self.schematic.deviceList,devicePinConnectedList)}
        for device in self.schematic.CircuitDevices():
            foundSomething=True
            if id(device) in visible:
                device.DrawDevice(canvas,grid,originx,originy,visible[id(device)])
            deviceType = device['partname'].GetValue()
            if deviceType == 'WaveformProcessorVariable' and not device.IsProcessingEnabled():
                continue
            if deviceType == 'WaveformProcessorVariable' and device['outputports'].GetValue() == 0:
                foundAnOutput = True
            if  deviceType == 'Port':
                foundAPort = True
            elif deviceType in ['Output','DifferentialVoltageOutput','CurrentOutput','EyeProbe','DifferentialEyeProbe']:
                foundAnOutput = True
            elif deviceType in ['EyeWaveform','Waveform']:
                foundAWaveform = True
            elif deviceType == 'Stim':
                foundAStim = True
            elif deviceType == 'Measure':
                foundAMeasure = True
            elif deviceType == 'System':
                foundASystem = True
            elif deviceType == 'Unknown':
                foundAnUnknown = True
            elif device.netlist['DeviceName'] in ['networkanalyzerport','voltagesource','currentsource','voltagenoisesource','currentnoisesource','waveformprocessorsource']:
                foundASource = True
                if device['wftype'] != None and device['wftype'].GetValue() == 'Dependent':
                    foundDependentSource = True
            elif device.netlist['DeviceName'] == 'calibration':
                foundACalibration=True
            elif deviceType == 'NetworkAnalyzerModel':
                foundANetworkAnalyzerModel=True
        for wireProject in SignalIntegrity.App.Project['Drawing.Schematic.Wires']:
            foundSomething=True
            wireProject.DrawWire(canvas,grid,originx,originy)
        for dot in self.schematic.DotList():
            size=grid/8
            canvas.create_oval((dot[0]+originx)*grid-size,(dot[1]+originy)*grid-size,
                                    (dot[0]+originx)*grid+size,(dot[1]+originy)*grid+size,
                                    fill='black',outline='black')
        self.foundSomething=foundSomething
        self.canSimulate = ((foundASource and foundAnOutput) or foundAWaveform) and not foundAPort and not foundAStim and not foundAMeasure and not foundAnUnknown and not foundASystem and not foundACalibration
        self.canCalculateSParameters = foundAPort and not foundAnOutput and not foundAMeasure and not foundAStim and not foundAnUnknown and not foundASystem and not foundACalibration and not foundAWaveform and not foundDependentSource
        self.canVirtualProbe = foundAStim and foundAnOutput and foundAMeasure and not foundAPort and not foundASource and not foundAnUnknown and not foundASystem and not foundACalibration
        self.canDeembed = foundAPort and foundAnUnknown and foundASystem and not foundAStim and not foundAMeasure and not foundAnOutput and not foundACalibration and not foundAWaveform
        self.canCalculateErrorTerms = foundACalibration and not foundASource and not foundAnOutput and not foundAPort and not foundAStim and not foundAMeasure and not foundAnUnknown and not foundASystem and not foundAWaveform
        self.canSimulateNetworkAnalyzerModel = foundANetworkAnalyzerModel and not foundAPort and not foundAnOutput and not foundAMeasure and not foundAStim and not foundAnUnknown and not foundASystem and not foundACalibration and not foundAWaveform and not foundDependentSource
        self.canCalculateSParametersFromNetworkAnalyzerModel = self.canSimulateNetworkAnalyzerModel
        self.canCalculate = self.canSimulate or self.canCalculateSParameters or self.canVirtualProbe or self.canDeembed or self.canCalculateErrorTerms or self.canSimulateNetworkAnalyzerModel or self.canCalculateSParametersFromNetworkAnalyzerModel
        self.canGenerateTransferMatrices = (self.canSimulate and foundASource and foundAnOutput) or self.canVirtualProbe
        return canvas
    def InitFromProject(self):
        self.schematic = Schematic()
        self.schematic.InitFromProject()
        for capability in ('canCalculate','canGenerateTransferMatrices'):
            if hasattr(self,capability):
                delattr(self,capability)

class SignalIntegrityAppHeadless(object):
    projectStack = ProjectStack()
    def __init__(self):
        # make absolutely sure the directory of this file is the first in the
        # python path
        thisFileDir=os.path.dirname(os.path.realpath(__file__))
        sys.path=[thisFileDir]+sys.path
        SignalIntegrity.App.Preferences=Preferences()
        SignalIntegrity.App.InstallDir=os.path.dirname(os.path.abspath(__file__))
        self.Drawing=DrawingHeadless(self)
        self.readOnly=False
        self.openArgs={}
        self.openWritable=False
        self.savedResultsStale=False
        self.calculationResults=None

    def ReadOnly(self):
        return self.readOnly

    def NullCommand(self):
        pass

    def SetVariables(self,args,reportMissing=False):
        if args:
            self.savedResultsStale=True
            self.calculationResults=None
        variableNames = SignalIntegrity.App.Project['Variables'].Names()
        calculationProperties = SignalIntegrity.App.Project['CalculationProperties']
        calculationPropertyNames = calculationProperties.dict.keys()
        for key in args.keys():
            if key in variableNames:
                SignalIntegrity.App.Project['Variables.Items'][variableNames.index(key)]['Value']=args[key]
            elif key in calculationPropertyNames:
                calculationProperties.SetValue(key,args[key])
            elif reportMissing:
                print('variable '+key+' not in project')
        calculationProperties.CalculateOthersFromBaseInformation()

    def OpenProjectFile(self,filename,args={},writable=False,subproject=None):
        self.calculationResults=None
        self.savedResultsStale=True
        if filename is None:
            filename=''
        if isinstance(filename,tuple):
            filename=''
        filename=str(filename)
        # the subproject is threaded through its own parameter; it is never a
        # project variable, so route it out of args (using it as the subproject
        # when one was not supplied explicitly) to avoid misapplying it as a
        # missing project variable.
        if 'subproject' in args:
            if subproject is None:
                subproject=args['subproject']
            args={key:value for key,value in args.items() if key != 'subproject'}
        subprojectOnly = filename in ['',None,'None']
        if subprojectOnly and subproject==None:
            return False
        self.readOnly=not writable
        self.openWritable=writable
        try:
            if subprojectOnly:
                self.fileparts=FileParts(SignalIntegrity.App.Project['FileName'])
                if SignalIntegrity.App.Project.Select(subproject) is None:
                    return False
            else:
                self.fileparts=FileParts(filename)
                os.chdir(self.fileparts.AbsoluteFilePath())
                self.fileparts=FileParts(filename)
                project=ProjectFile().Read(self.fileparts.FullFilePathExtension('.si')).Select(subproject)
                if project is None:
                    return False
                SignalIntegrity.App.Project=project
            self.openArgs=dict(args)
            self.savedResultsStale=False
            self.SetVariables(args, True)
            self.Drawing.InitFromProject()
        except:
            return False
        if writable:
            # consolidation exists to clean up edits, so it is skipped when read-only
            self.Drawing.schematic.Consolidate()
        for device in self.Drawing.schematic.CircuitDevices():
            device.selected=False
        for wireProject in SignalIntegrity.App.Project['Drawing.Schematic.Wires']:
            for vertexProject in wireProject['Vertices']:
                vertexProject['Selected']=False
        return True

    def OpenDevice(self,device,filename):
        try:
            args=SignalIntegrity.App.Project['Variables'].Dictionary(device.variablesList)
            if device['calcprop'].GetValue() == 'true':
                args.update(SignalIntegrity.App.Project['CalculationProperties'].Dictionary())
            app=SignalIntegrityAppHeadless()
            if app.OpenProjectFile(os.path.realpath(filename),args):
                return app
        except:
            return None

    def GetSavedResults(self):
        """Return saved results in their original headless Result format, or None.

        Results from the file do not apply after variables or calculation properties
        have been supplied through SetVariables or the open arguments.
        """
        text=SignalIntegrity.App.Project['SavedResults']
        if not text or self.savedResultsStale:
            return None
        from SignalIntegrity.App.ResultPersistence import LoadProjectResults
        return LoadProjectResults(SignalIntegrity.App.Project)

    def SaveProjectToFile(self,filename,saveResults=False,results=None):
        """Save the project, optionally including retained calculation results.

        saveResults=True includes the latest successful calculation, or valid results
        loaded from the project. It raises ValueError when no results are available.
        False excludes results without clearing the retained calculation in memory.
        The default is False, so an ordinary save excludes all results.
        The legacy results= argument accepts an explicit Result or nonempty list;
        it cannot be combined with saveResults=True. Headless read-only projects can save.
        """
        if not isinstance(saveResults,bool):
            raise TypeError('saveResults must be True or False')
        if results is not None and saveResults:
            raise ValueError('Specify saveResults or results, not both')
        if saveResults is True:
            results=self.calculationResults
            if results is None:
                results=self.GetSavedResults()
            if results is None:
                raise ValueError('No calculation results are available to save')
        if results is not None:
            from SignalIntegrity.App.ResultPersistence import EncodeResults
            text=EncodeResults(results)
        else:
            text=''
        SignalIntegrity.App.Project['SavedResults']=text
        self.fileparts=FileParts(filename)
        os.chdir(self.fileparts.AbsoluteFilePath())
        self.fileparts=FileParts(filename)
        SignalIntegrity.App.Project.Write(self,filename)
        self.openArgs={}
        self.savedResultsStale=False

    def SaveProject(self,saveResults=False,results=None):
        """Save to the current file; see SaveProjectToFile for result options."""
        if self.fileparts.filename=='':
            return
        filename=os.path.join(self.fileparts.AbsoluteFilePath(),self.fileparts.FileNameWithExtension(ext='.si'))
        self.SaveProjectToFile(filename,results=results,saveResults=saveResults)

    def NetListText(self):
        return self.Drawing.schematic.NetList().Text()

    def config(self,cursor=None):
        pass

    def CheckEquations(self):
        if not SignalIntegrity.App.Project['Equations.Valid']:
            return False
        else:
            return True

    def AllowParallelization(self):
        # Every project - whether it is the top-level solve or a sub-project in a hierarchy -
        # honors its own AllowParallelization calculation property.  The parent's value is never
        # passed down into a sub-project: AllowParallelization is deliberately excluded from
        # CalculationProperties.Dictionary() (see ProjectFile.py), which is the mechanism used to
        # push the parent's calculation properties into sub-projects.  This way a sub-project's
        # own AllowParallelization property is preserved and used for its own solve.
        #
        # Parallelization is only permitted when BOTH the global preference and the per-project
        # calculation property allow it.  Disabling the preference acts as a hard override that
        # prevents any solve from running in parallel, regardless of the project property.
        return bool(SignalIntegrity.App.Preferences['Calculation.AllowParallelization']) \
            and bool(SignalIntegrity.App.Project['CalculationProperties.AllowParallelization'])

    @_RetainCalculationResults
    def CalculateSParameters(self,callback=None,calculate_impedance_profiles=False):
        """calculates the s-parameters of the project
        @param callback (optional) function called with progress
        @param calculate_impedance_profiles (optional) boolean whether to also return the impedance
        profile of each port under the key 'impedance profiles' (defaults to False)
        @return Result dictionary, empty on failure
        """
        import SignalIntegrity.Lib as si
        if not hasattr(self.Drawing,'canCalculate'):
            self.Drawing.DrawSchematic()
        if not self.CheckEquations(): return Result('s-parameters',None)
        if self.Drawing.canCalculateSParametersFromNetworkAnalyzerModel:
            try:
                sp=self.SimulateNetworkAnalyzerModel(callback,SParameters=True)['s-parameters']
            except si.SignalIntegrityException as e:
                return Result('s-parameters',None)
            return self._SParametersResult(sp,calculate_impedance_profiles)
        elif not self.Drawing.canCalculateSParameters:
            return Result('s-parameters',None)
        netListText=self.NetListText()
        cacheFileName=None
        if SignalIntegrity.App.Preferences['Cache.CacheResults']:
            cacheFileName=self.fileparts.FileNameTitle()+'_'+SignalIntegrity.App.Project['Projects'][SignalIntegrity.App.Project['Selected']]['Name']
            SignalIntegrity.App.Preferences['Cache'].ApplyPreferences()
        SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()
        efl=None if SignalIntegrity.App.Project['CalculationProperties'].IsEvenlySpaced() else SignalIntegrity.App.Project['CalculationProperties'].FrequencyList(force_evenly_spaced=True)
        spnp=si.p.SystemSParametersNumericParser(
                SignalIntegrity.App.Project['CalculationProperties'].FrequencyList(),
                cacheFileName=cacheFileName,
                efl=efl,
                Z0=SignalIntegrity.App.Project['CalculationProperties.ReferenceImpedance'],
                allowParallel=self.AllowParallelization())
        if not callback == None:
            spnp.InstallCallback(callback)
        spnp.AddLines(netListText)
        try:
            sp=spnp.SParameters()
        except si.SignalIntegrityException as e:
            return Result('s-parameters',None)
        sp.picture = SignalIntegrity.App.Project['Picture'].GetTextString()
        return self._SParametersResult(sp,calculate_impedance_profiles)

    def _SParametersResult(self,sp,calculate_impedance_profiles):
        import SignalIntegrity.Lib as si
        result={'s-parameters':sp,
                'file names':self.fileparts.FullFilePathExtension('s'+str(sp.m_P)+'p'),
                'variables':SignalIntegrity.App.Project['Variables'].Dictionary()}
        if calculate_impedance_profiles:
            # list index p is port p+1
            result['impedance profiles']=[si.ip.ImpedanceProfileWaveform(
                sp,port=p+1,method='estimated',align='middle',includePortZ=True)
                for p in range(sp.m_P)]
        return Result('s-parameters',result)

    @_RetainCalculationResults
    def Simulate(self,callback=None,TransferMatricesOnly=False,EyeDiagrams=False):
        from SignalIntegrity.App.ConfigurationProperty import ConfigurationError
        if not hasattr(self.Drawing,'canCalculate'):
            self.Drawing.DrawSchematic()
        if self.Drawing.canSimulateNetworkAnalyzerModel:
            return self.SimulateNetworkAnalyzerModel(callback,SParameters=False)
        elif not self.Drawing.canSimulate:
            return Result('simulation',None)
        netList=self.Drawing.schematic.NetList()
        if not self.CheckEquations(): return Result('simulation',None)
        import SignalIntegrity.Lib as si
        cacheFileName=None
        if SignalIntegrity.App.Preferences['Cache.CacheResults']:
            cacheFileName=self.fileparts.FileNameTitle()+'_'+SignalIntegrity.App.Project['Projects'][SignalIntegrity.App.Project['Selected']]['Name']
            SignalIntegrity.App.Preferences['Cache'].ApplyPreferences()
        SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()
        # if the schematic can generate transfer parameters, let it run, otherwise, if it can't and there are no other
        # waveforms (i.e. eye waveforms or waveforms), then let it run through and fail.  If it can't generate transfer
        # parameters and there are eye waveforms, just skip over the transfer parameter generation.
        def prepareSimulation(preserveDependentWaveforms=False):
            netList=self.Drawing.schematic.NetList()
            fd=SignalIntegrity.App.Project['CalculationProperties'].FrequencyList()
            snp=si.p.SimulatorNumericParser(fd,
                cacheFileName=None if preserveDependentWaveforms else cacheFileName,
                Z0=SignalIntegrity.App.Project['CalculationProperties.ReferenceImpedance'],
                allowParallel=self.AllowParallelization())
            if not callback == None:
                snp.InstallCallback(callback)
            snp.AddLines(netList.Text())
            transferMatrices=snp.TransferMatrices()

            outputWaveformLabels=netList.OutputNames()
            sourceNames=netList.SourceNames()
            noiseSourceNames = netList.NoiseSourceNames()

            if TransferMatricesOnly:
                return (netList,outputWaveformLabels,sourceNames,noiseSourceNames,
                        transferMatrices,None,None)

            self.Drawing.schematic.InstallCallback(callback)
            inputWaveformList=self.Drawing.schematic.InputWaveforms(
                preserveDependentWaveforms=preserveDependentWaveforms)

            diresp=None
            for r in range(len(outputWaveformLabels)):
                for c in range(len(inputWaveformList)):
                    if outputWaveformLabels[r][:3]=='di/' or outputWaveformLabels[r][:2]=='d/':
                        if diresp == None:
                            diresp=si.fd.Differentiator(fd).Response()
                        #print 'differentiate: '+outputWaveformLabels[r]
                        for n in range(len(transferMatrices)):
                            transferMatrices[n][r][c]=transferMatrices[n][r][c]*diresp[n]

            if not SignalIntegrity.App.Project['CalculationProperties'].IsEvenlySpaced():
                fd=SignalIntegrity.App.Project['CalculationProperties'].FrequencyList(force_evenly_spaced = True)
                transferMatrices=transferMatrices.Resample(fd)

            transferMatricesProcessor=si.td.f.TransferMatricesProcessor(transferMatrices)
            SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()
            return (netList,outputWaveformLabels,sourceNames,noiseSourceNames,
                    transferMatrices,inputWaveformList,transferMatricesProcessor)

        if TransferMatricesOnly or self.Drawing.canGenerateTransferMatrices or len(self.Drawing.schematic.OtherWaveforms()) == 0:
            try:
                (netList,outputWaveformLabels,sourceNames,noiseSourceNames,transferMatrices,
                 inputWaveformList,transferMatricesProcessor)=prepareSimulation()
            except si.SignalIntegrityException as e:
                return Result('simulation',None)
            if TransferMatricesOnly:
                outputWaveformLabels,sourceNames,transferMatrices = netList.LinearizeWaveformProcessorTransferMatrices(
                    transferMatrices)
                outputWaveformLabels,sourceNames,transferMatrices = transferMatrices.Remove(
                    outputWaveformLabels,sourceNames,[],noiseSourceNames)
                return Result('simulation',
                              {'source names':sourceNames,
                               'output waveform labels':outputWaveformLabels,
                               'transfer matrices':transferMatrices,
                               'variables':SignalIntegrity.App.Project['Variables'].Dictionary()})
        else:
            outputWaveformList = [] #Todo - this exception case is not handled well at the moment
            outputWaveformLabels = []
            sourceNames = []
            transferMatrices = []

        # Determine the number of iterations for the dependent-source iterative solution
        stopOnConvergence = SignalIntegrity.App.Preferences['Calculation.Processing.StopOnConvergence']
        maximumProcessingIterations = SignalIntegrity.App.Preferences['Calculation.Processing.MaximumProcessingIterations']
        iterations = self.Drawing.schematic.ProcessingIterationCount(stopOnConvergence,maximumProcessingIterations)
        iterationLimit = self.Drawing.schematic.ProcessingIterationCount(True,maximumProcessingIterations)

        AutoShutoff = stopOnConvergence and iterations > 1
        lastOutputWaveformList=None
        systemChanged=False
        i=0
        while i < int(iterations):
            if systemChanged:
                try:
                    (netList,outputWaveformLabels,sourceNames,noiseSourceNames,transferMatrices,
                     inputWaveformList,transferMatricesProcessor)=prepareSimulation(True)
                except si.SignalIntegrityException as e:
                    return Result('simulation',None)
                systemChanged=False
            if TransferMatricesOnly or self.Drawing.canGenerateTransferMatrices or len(self.Drawing.schematic.OtherWaveforms()) == 0:
                try:
                    outputWaveformList = transferMatricesProcessor.ProcessWaveforms(inputWaveformList,
                            time_before_0=SignalIntegrity.App.Project['CalculationProperties'].TimeBeforeZero())
                except si.SignalIntegrityException as e:
                    return Result('simulation',None)

                for r in range(len(outputWaveformList)):
                    if outputWaveformLabels[r][:3]=='di/' or outputWaveformLabels[r][:2]=='i/':
                        #print 'integrate: '+outputWaveformLabels[r]
                        outputWaveformList[r]=outputWaveformList[r].Integral()

            try:
                otherWaveformsTemp=self.Drawing.schematic.OtherWaveforms()
                otherWaveformLabelsTemp=netList.WaveformNames()
                otherWaveforms=[]
                otherWaveformLabels=[]
                for wi in range(len(otherWaveformsTemp)):
                    if not otherWaveformsTemp[wi] is None:
                        otherWaveforms.append(otherWaveformsTemp[wi])
                        otherWaveformLabels.append(otherWaveformLabelsTemp[wi])
                del otherWaveformsTemp
                del otherWaveformLabelsTemp

                sourceNamesToShow=netList.SourceNamesToShow()
                otherWaveformLabels+=sourceNamesToShow
                otherWaveformList=otherWaveforms+[inputWaveformList[sourceNames.index(snt)]
                                                  for snt in sourceNamesToShow]
                outputWaveformList+=otherWaveformList
            except si.SignalIntegrityException as e:
                return Result('simulation',None)

            for outputWaveformIndex in range(len(outputWaveformList)):
                outputWaveform=outputWaveformList[outputWaveformIndex]
                outputWaveformLabel = (outputWaveformLabels+otherWaveformLabels)[outputWaveformIndex]
                for device in self.Drawing.schematic.CircuitDevices():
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
                if (iterations > 1): #only update if iterations > 1 i.e. you have dependent sources
                    #First check output waveforms to see if they are all empty - implies impulse response too long
                    allOutputsEmpty = True
                    for outputWaveform in outputWaveformList:
                        if (len(outputWaveform) > 1):
                            allOutputsEmpty = False
                            break
                    if (allOutputsEmpty):
                        raise si.SignalIntegrityExceptionSimulator('Output waveforms empty: Decrease impulse response or increase waveform duration')

                    systemChanged=self.Drawing.schematic.UpdateDependentWaveforms(
                        transferMatrices,outputWaveformLabels,outputWaveformList,i,otherWaveformLabels,
                        netlist=netList)
            except si.SignalIntegrityException as e:
                return Result('simulation',None)

            if systemChanged:
                if i+1 >= iterationLimit:
                    raise si.SignalIntegrityExceptionSimulator(
                        'system variables still changing after maximum waveform processing iterations ('+
                        str(iterationLimit)+')')
                iterations=min(iterations+1,iterationLimit)
                lastOutputWaveformList=None
                i+=1
                continue

            if (AutoShutoff): #If not on first iteration, compare to previous iteration to see if reached the end
                if lastOutputWaveformList is not None:
                    fullLabels = outputWaveformLabels+otherWaveformLabels
                    converged = True
                    for j in range(len(outputWaveformList)):
                        import numpy
                        #Go through each waveform and calculate magnitude of change
                        diffWvfm = outputWaveformList[j] - lastOutputWaveformList[j]
                        if (len(diffWvfm) > 0):
                            magnChange = numpy.sqrt(numpy.mean(numpy.square(diffWvfm)))
                            #Calculate "changed" threshold based on average intensity of old waveform plus a user defined scaling factor
                            threshold = numpy.sqrt(numpy.mean(numpy.square(lastOutputWaveformList[j])))*SignalIntegrity.App.Preferences['Calculation.Processing.ConvergenceThreshold']
                        else:
                            #Edge case handling empty waveforms - just assume they are converged
                            magnChange = 0
                            threshold = 1

                        #Minimum threshold to avoid issue with close to 0 waveforms - kinda arbitrary
                        MIN_THRESHOLD = 1E-7
                        threshold = numpy.max([MIN_THRESHOLD, threshold])

                        #If change bigger than threshold, did not converge, so exit out
                        if (magnChange > threshold):
                            converged = False
                            break

                    #If converged, can exit out of the iteration loop
                    if (converged):
                        #Update iterations to account for number of iterations actually done now
                        iterations = i + 1
                        break
                lastOutputWaveformList = outputWaveformList
            i+=1

        userSampleRate=SignalIntegrity.App.Project['CalculationProperties.UserSampleRate']
        outputWaveformList = [wf.Adapt(
            si.td.wf.TimeDescriptor(wf.td.H,int(wf.td.K*userSampleRate/wf.td.Fs),userSampleRate))
                for wf in outputWaveformList[:len(outputWaveformLabels)]]+outputWaveformList[len(outputWaveformLabels):]
        outputWaveformLabels=outputWaveformLabels+otherWaveformLabels
        processorSourceNamesToShow=netList.WaveformProcessorSourceNamesToShow()
        processorSourceWaveforms=[inputWaveformList[sourceNames.index(name)]
                                  for name in processorSourceNamesToShow]
        resultOtherWaveformLabels=otherWaveformLabels+processorSourceNamesToShow
        resultOtherWaveforms=otherWaveformList+processorSourceWaveforms

        transferOutputNames,sourceNames,transferMatrices = netList.LinearizeWaveformProcessorTransferMatrices(
            transferMatrices)
        hiddenWaveformProcessorLabels = set(netList.WaveformProcessorOutputNames()+netList.WaveformProcessorSourceNames())
        visibleWaveformIndices=[i for i,name in enumerate(outputWaveformLabels)
                                if name not in hiddenWaveformProcessorLabels]
        outputWaveformList=[outputWaveformList[i] for i in visibleWaveformIndices]
        outputWaveformLabels=[outputWaveformLabels[i] for i in visibleWaveformIndices]

        try:
            from SignalIntegrity.App.StatisticalNoiseAnalysis import StatisticalNoiseAnalysis
            sna = StatisticalNoiseAnalysis(self.Drawing.schematic,
                                           transferMatrices,
                                           outputWaveformList,
                                           outputWaveformLabels,
                                           transferOutputNames,
                                           sourceNames,
                                           netlist=netList)
        except ConfigurationError:
            raise
        except:
            return Result('simulation',None)

        if not EyeDiagrams:
            return Result('simulation',{'source names':sourceNames,
                          'output waveform labels':outputWaveformLabels,
                          'transfer matrices':transferMatrices,
                          'output waveforms':outputWaveformList,
                          'other waveform labels':resultOtherWaveformLabels,
                          'other waveforms':resultOtherWaveforms,
                          'variables':SignalIntegrity.App.Project['Variables'].Dictionary(),
                          'noise':sna})
        # gather up the eye probes and create a dialog for each one
        eyeDiagramDict=[]
        for outputWaveformIndex in range(len(outputWaveformList)):
            outputWaveform=outputWaveformList[outputWaveformIndex]
            outputWaveformLabel = outputWaveformLabels[outputWaveformIndex]
            for device in self.Drawing.schematic.CircuitDevices():
                if device['partname'].GetValue() in ['EyeProbe','DifferentialEyeProbe','EyeWaveform']:
                    if device['ref'].GetValue() == outputWaveformLabel:
                        if device['eyestate'].GetValue() == 'on':
                            eyeDict={'Name':outputWaveformLabel,
                                     'BaudRate':device['br'].GetValue(),
                                     'Waveform':(outputWaveformList)[(outputWaveformLabels).index(outputWaveformLabel)],
                                     'Config':device.configuration,
                                     'ExternalNoise':sna.Noise(outputWaveformLabel)}
                            eyeDiagramDict.append(eyeDict)
                        break

        eyeDiagramLabels=[eye['Name'] for eye in eyeDiagramDict]
        eyeDiagrams=[]
        for eye in eyeDiagramDict:
            eyeDiagram=EyeDiagram(None,eye['Name'],headless=True)
            eyeDiagram.prbswf=eye['Waveform']
            eyeDiagram.baudrate=eye['BaudRate']
            eyeDiagram.config=eye['Config']
            eyeDiagram.config.SetExternalNoise(eye['ExternalNoise'])
            # label the progress with the eye name, ignored by callbacks that take no message
            if callback is not None:
                try: callback(0,'+Eye Diagram: '+eye['Name'])
                except TypeError: pass
            eyeDiagram.CalculateEyeDiagram(self.fileparts.FileNameTitle(),callback)
            if callback is not None:
                try: callback(0,'-')
                except TypeError: pass
            eyeDiagrams.append(eyeDiagram)

        if sna == '{}':
            sna = None

        return Result('simulation',{'source names':sourceNames,
                                    'output waveform labels':outputWaveformLabels,
                                    'transfer matrices':transferMatrices,
                                    'output waveforms':outputWaveformList,
                                    'other waveform labels':resultOtherWaveformLabels,
                                    'other waveforms':resultOtherWaveforms,
                                    'eye diagram labels':eyeDiagramLabels,
                                    'eye diagrams':eyeDiagrams,
                                    'variables':SignalIntegrity.App.Project['Variables'].Dictionary(),
                                    'noise':sna})

    @_RetainCalculationResults
    def VirtualProbe(self,callback=None,TransferMatricesOnly=False,EyeDiagrams=False):
        if not hasattr(self.Drawing,'canCalculate'):
            self.Drawing.DrawSchematic()
        netList=self.Drawing.schematic.NetList()
        if not self.CheckEquations(): return Result('virtual probe',None)
        netListText=netList.Text()
        import SignalIntegrity.Lib as si
        cacheFileName=None
        if SignalIntegrity.App.Preferences['Cache.CacheResults']:
            cacheFileName=self.fileparts.FileNameTitle()
            SignalIntegrity.App.Preferences['Cache'].ApplyPreferences()
        SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()
        snp=si.p.VirtualProbeNumericParser(
            SignalIntegrity.App.Project['CalculationProperties'].FrequencyList(),
            cacheFileName=cacheFileName,
            Z0=SignalIntegrity.App.Project['CalculationProperties.ReferenceImpedance'],
            allowParallel=self.AllowParallelization())
        if not callback == None:
            snp.InstallCallback(callback)
        snp.AddLines(netListText)
        try:
            transferMatrices=snp.TransferMatrices()
        except si.SignalIntegrityException as e:
            return Result('virtual probe',None)

        sourceNames=netList.MeasureNames()
        outputWaveformLabels=netList.OutputNames()

        if TransferMatricesOnly:
            return Result('virtual probe',
                          {'source names':sourceNames,
                           'output waveform labels':outputWaveformLabels,
                           'transfer matrices':transferMatrices,
                           'variables':SignalIntegrity.App.Project['Variables'].Dictionary()})

        if not SignalIntegrity.App.Project['CalculationProperties'].IsEvenlySpaced():
            fd=SignalIntegrity.App.Project['CalculationProperties'].FrequencyList(force_evenly_spaced = True)
            transferMatrices=transferMatrices.Resample(fd)

        transferMatricesProcessor=si.td.f.TransferMatricesProcessor(transferMatrices)
        SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()

        try:
            inputWaveformList=self.Drawing.schematic.MeasurementWaveforms(sourceNames)
            outputWaveformList = transferMatricesProcessor.ProcessWaveforms(inputWaveformList)
        except si.SignalIntegrityException as e:
            return Result('virtual probe',None)

        try:
            otherWaveformsTemp=self.Drawing.schematic.OtherWaveforms()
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
            outputWaveformList+=[inputWaveformList[sourceNames.index(snt)] for snt in sourceNamesToShow]
        except si.SignalIntegrityException as e:
            return Result('virtual probe',None)

        for outputWaveformIndex in range(len(outputWaveformList)):
            outputWaveform=outputWaveformList[outputWaveformIndex]
            outputWaveformLabel = (outputWaveformLabels+otherWaveformLabels)[outputWaveformIndex]
            for device in self.Drawing.schematic.CircuitDevices():
                if device['partname'].GetValue() in ['Output','DifferentialVoltageOutput','CurrentOutput','EyeProbe','DifferentialEyeProbe']:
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
        outputWaveformLabels=outputWaveformLabels+otherWaveformLabels
        if not EyeDiagrams:
            return Result('virtual probe',{'source names':sourceNames,
                                        'output waveform labels':outputWaveformLabels,
                                        'transfer matrices':transferMatrices,
                                        'output waveforms':outputWaveformList,
                                        'variables':SignalIntegrity.App.Project['Variables'].Dictionary()})

        # gather up the eye probes and create a dialog for each one
        eyeDiagramDict=[]
        for outputWaveformIndex in range(len(outputWaveformList)):
            outputWaveform=outputWaveformList[outputWaveformIndex]
            outputWaveformLabel = outputWaveformLabels[outputWaveformIndex]
            for device in self.Drawing.schematic.CircuitDevices():
                if device['partname'].GetValue() in ['EyeProbe','DifferentialEyeProbe']:
                    if device['ref'].GetValue() == outputWaveformLabel:
                        if device['eyestate'].GetValue() == 'on':
                            eyeDict={'Name':outputWaveformLabel,
                                     'BaudRate':device['br'].GetValue(),
                                     'Waveform':outputWaveformList[outputWaveformLabels.index(outputWaveformLabel)],
                                     'Config':device.configuration}
                            eyeDiagramDict.append(eyeDict)
                        break

        eyeDiagramLabels=[eye['Name'] for eye in eyeDiagramDict]
        eyeDiagrams=[]
        for eye in eyeDiagramDict:
            eyeDiagram=EyeDiagram(None,eye['Name'],headless=True)
            eyeDiagram.prbswf=eye['Waveform']
            eyeDiagram.baudrate=eye['BaudRate']
            eyeDiagram.config=eye['Config']
            # label the progress with the eye name, ignored by callbacks that take no message
            if callback is not None:
                try: callback(0,'+Eye Diagram: '+eye['Name'])
                except TypeError: pass
            eyeDiagram.CalculateEyeDiagram(self.fileparts.FileNameTitle(),callback)
            if callback is not None:
                try: callback(0,'-')
                except TypeError: pass
            eyeDiagrams.append(eyeDiagram)
        return Result('virtual probe',{'source names':sourceNames,
                                    'output waveform labels':outputWaveformLabels,
                                    'transfer matrices':transferMatrices,
                                    'output waveforms':outputWaveformList,
                                    'eye diagram labels':eyeDiagramLabels,
                                    'eye diagrams':eyeDiagrams,
                                    'variables':SignalIntegrity.App.Project['Variables'].Dictionary()})

    @_RetainCalculationResults
    def TransferParameters(self,callback=None,):
        if not hasattr(self.Drawing,'canGenerateTransferMatrices'):
            self.Drawing.DrawSchematic()
        if not self.CheckEquations(): return Result('simulation',None)
        if not self.Drawing.canGenerateTransferMatrices:
            return Result('simulation',None)
        if self.Drawing.canSimulate:
            return self.Simulate(callback,TransferMatricesOnly=True)
        elif self.Drawing.canVirtualProbe:
            return self.VirtualProbe(callback,TransferMatricesOnly=True)
        else:
            return Result('simulation',None)

    @_RetainCalculationResults
    def Deembed(self,callback=None):
        if not hasattr(self.Drawing,'canCalculate'):
            self.Drawing.DrawSchematic()
        netListText=self.NetListText()
        if not self.CheckEquations(): return Result('de-embed',None)
        import SignalIntegrity.Lib as si
        cacheFileName=None
        if SignalIntegrity.App.Preferences['Cache.CacheResults']:
            cacheFileName=self.fileparts.FileNameTitle()+'_'+SignalIntegrity.App.Project['Projects'][SignalIntegrity.App.Project['Selected']]['Name']
            SignalIntegrity.App.Preferences['Cache'].ApplyPreferences()
        SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()
        dnp=si.p.DeembedderNumericParser(
            SignalIntegrity.App.Project['CalculationProperties'].FrequencyList(),
            cacheFileName=cacheFileName,
            Z0=SignalIntegrity.App.Project['CalculationProperties.ReferenceImpedance'],
            allowParallel=self.AllowParallelization())
        if not callback == None:
            dnp.InstallCallback(callback)
        dnp.AddLines(netListText)

        try:
            sp=dnp.Deembed()
        except si.SignalIntegrityException as e:
            return Result('de-embed',None)

        unknownNames=dnp.m_sd.UnknownNames()
        if len(unknownNames)==1:
            sp=[sp]

        # the file names that SignalIntegrityApp saves the de-embedded s-parameters to
        fileNames=[]
        for u in range(len(unknownNames)):
            fileName=unknownNames[u]+'.s'+str(sp[u].m_P)+'p'
            if self.fileparts.filename != '':
                fileName=self.fileparts.filename+'_'+fileName
            fileNames.append(fileName)
        return Result('de-embed',{'unknown names':unknownNames,
                                  's-parameters':sp,
                                  'file names':fileNames,
                                  'variables':SignalIntegrity.App.Project['Variables'].Dictionary()})

    @_RetainCalculationResults
    def CalculateErrorTerms(self,callback=None):
        if not hasattr(self.Drawing,'canCalculate'):
            self.Drawing.DrawSchematic()
        if not self.CheckEquations(): return Result('error terms',None)
        if not self.Drawing.canCalculateErrorTerms:
            return Result('error terms',None)
        netList=self.Drawing.schematic.NetList()
        netListText=self.NetListText()
        import SignalIntegrity.Lib as si
        cacheFileName=None
        if SignalIntegrity.App.Preferences['Cache.CacheResults']:
            cacheFileName=self.fileparts.FileNameTitle()
            SignalIntegrity.App.Preferences['Cache'].ApplyPreferences()
        SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()
        etnp=si.p.CalibrationNumericParser(
            SignalIntegrity.App.Project['CalculationProperties'].FrequencyList(),
            cacheFileName=cacheFileName)
        if not callback == None:
            etnp.InstallCallback(callback)
        etnp.AddLines(netListText)
        try:
            cal=etnp.CalculateCalibration()
        except si.SignalIntegrityException as e:
            return Result('error terms',None)
        return Result('error terms',{'error terms':cal,
                                     'file names':self.fileparts.FullFilePathExtension('cal'),
                                     'variables':SignalIntegrity.App.Project['Variables'].Dictionary()})

    def Device(self,ref):
        """
        accesses a device by it's reference string
        @param ref string reference designator
        @return device if found otherwise None

        Some examples of how to use this (proj is a project name)
        gain=proj.Device('U1')['gain']['Value']
        proj.Device('U1')['gain']['Value']=gain
        """
        devices=self.Drawing.schematic.CircuitDevices()
        for device in devices:
            if device['ref'] != None:
                if device['ref']['Value'] == ref:
                    return device
        return None

    @_RetainCalculationResults
    def SimulateNetworkAnalyzerModel(self,callback=None,SParameters=False):
        if not hasattr(self.Drawing,'canCalculate'):
            self.Drawing.DrawSchematic()
        netList=self.Drawing.schematic.NetList().Text()
        if not self.CheckEquations(): return Result('network analyzer',None)
        import SignalIntegrity.Lib as si
        fd=SignalIntegrity.App.Project['CalculationProperties'].FrequencyList()
        cacheFileName=None
        if SignalIntegrity.App.Preferences['Cache.CacheResults']:
            cacheFileName=self.fileparts.FileNameTitle()+'_DUTSParameters'
            SignalIntegrity.App.Preferences['Cache'].ApplyPreferences()
        SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()
        spnp=si.p.DUTSParametersNumericParser(fd,cacheFileName=cacheFileName)
        if not callback == None:
            spnp.InstallCallback(callback)
        spnp.AddLines(netList)
        try:
            (DUTSp,NetworkAnalyzerProjectFile)=spnp.SParameters()
        except si.SignalIntegrityException as e:
            return Result('network analyzer',None)
        netListText=None
        if NetworkAnalyzerProjectFile != None:
            level=SignalIntegrityAppHeadless.projectStack.Push()
            try:
                app=SignalIntegrityAppHeadless()
                for device in self.Drawing.schematic.CircuitDevices():
                    if device['partname']['Value']=='NetworkAnalyzerModel':
                        variablesList=device.variablesList
                        break
                args=SignalIntegrity.App.Project['Variables'].Dictionary(variablesList)
                if device['calcprop'].GetValue() == 'true':
                    args.update(SignalIntegrity.App.Project['CalculationProperties'].Dictionary())
                if app.OpenProjectFile(os.path.realpath(NetworkAnalyzerProjectFile),args=args):
                    app.Drawing.DrawSchematic()
                    netList=app.Drawing.schematic.NetList()
                    netListText=netList.Text()
                else:
                    pass
            except:
                pass
            finally:
                SignalIntegrityAppHeadless.projectStack.Pull(level)
        else:
            netList=self.Drawing.schematic.NetList()
            netListText=self.NetListText()

        if netListText==None:
            return Result('network analyzer',None)
        cacheFileName=None
        if SignalIntegrity.App.Preferences['Cache.CacheResults']:
            cacheFileName=self.fileparts.FileNameTitle()+'_TransferMatrices'
            SignalIntegrity.App.Preferences['Cache'].ApplyPreferences()
        SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()
        snp=si.p.NetworkAnalyzerSimulationNumericParser(fd,DUTSp,spnp.NetworkAnalyzerPortConnectionList,cacheFileName=cacheFileName)
        if not callback == None:
            snp.InstallCallback(callback)
        snp.AddLines(netListText)
        level=SignalIntegrityAppHeadless.projectStack.Push()
        try:
            os.chdir(FileParts(os.path.abspath(NetworkAnalyzerProjectFile)).AbsoluteFilePath())
            transferMatrices=snp.TransferMatrices()
        except si.SignalIntegrityException as e:
            return Result('network analyzer',None)
        finally:
            SignalIntegrityAppHeadless.projectStack.Pull(level)

        sourceNames=snp.m_sd.SourceVector()

        gdoDict={}

        if NetworkAnalyzerProjectFile != None:
            level=SignalIntegrityAppHeadless.projectStack.Push()
            try:
                app=SignalIntegrityAppHeadless()
                for device in self.Drawing.schematic.CircuitDevices():
                    if device['partname']['Value']=='NetworkAnalyzerModel':
                        variablesList=device.variablesList
                        break
                args=SignalIntegrity.App.Project['Variables'].Dictionary(variablesList)
                if device['calcprop'].GetValue() == 'true':
                    args.update(SignalIntegrity.App.Project['CalculationProperties'].Dictionary())
                if app.OpenProjectFile(os.path.realpath(NetworkAnalyzerProjectFile),args=args):
                    app.Drawing.DrawSchematic()
                    # get output gain, offset, delay
                    for name in [rdn[2] for rdn in snp.m_sd.pOutputList]:
                        gdoDict[name]={'gain':float(app.Device(name)['gain']['Value']),
                            'offset':float(app.Device(name)['offset']['Value']),'delay':float(app.Device(name)['td']['Value'])}
                    stateList=[app.Device(sourceNames[port])['state']['Value'] for port in range(snp.simulationNumPorts)]
                    self.wflist=[]
                    for driven in range(snp.simulationNumPorts):
                        thiswflist=[]
                        for port in range(snp.simulationNumPorts):
                            app.Device(sourceNames[port])['state']['Value']='on' if port==driven else 'off'
                        for wfIndex in range(len(sourceNames)):
                            thiswflist.append(app.Device(sourceNames[wfIndex]).Waveform())
                        self.wflist.append(thiswflist)
                    for port in range(snp.simulationNumPorts):
                        app.Device(sourceNames[port])['state']['Value']=stateList[port]
                else:
                    pass
            except:
                pass
            finally:
                SignalIntegrityAppHeadless.projectStack.Pull(level)
        else:
            stateList=[app.Device(sourceNames[port])['state']['Value'] for port in range(snp.simulationNumPorts)]
            self.wflist=[]
            for name in [rdn[2] for rdn in snp.m_sd.pOutputList]:
                gdoDict[name]={'gain':float(app.Device()[name]['gain']['Value']),
                    'offset':float(app.Device()[name]['offset']['Value']),'delay':float(app.Device()[name]['td']['Value'])}
            for driven in range(snp.simulationNumPorts):
                thiswflist=[]
                for port in range(snp.simulationNumPorts):
                    app.Device(sourceNames[port])['state']['Value']='on' if port==driven else 'off'
                for wfIndex in range(len(sourceNames)):
                    thiswflist.append(app.Device(sourceNames[wfIndex]).Waveform())
                self.wflist.append(thiswflist)
            for port in range(snp.simulationNumPorts):
                app.Device(sourceNames[port])['state']['Value']=stateList[port]

        if not SignalIntegrity.App.Project['CalculationProperties'].IsEvenlySpaced():
            fd=SignalIntegrity.App.Project['CalculationProperties'].FrequencyList(force_evenly_spaced = True)
            transferMatrices=transferMatrices.Resample(fd)

        self.transferMatricesProcessor=si.td.f.TransferMatricesProcessor(transferMatrices)
        SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()

        try:
            outputwflist=[]
            for port in range(len(self.wflist)):
                outputwflist.append(self.transferMatricesProcessor.ProcessWaveforms(self.wflist[port],adaptToLargest=True))
        except si.SignalIntegrityException as e:
            return Result('network analyzer',None)
        #
        # The list of list of input waveforms have been processed processed, generating a list of list of output waveforms in 
        # self.outputwflist.  The names of the output waveforms are in snp.m_sd.pOutputList.
        #
        outputwflist = [[wf.Adapt(si.td.wf.TimeDescriptor(wf.td[wf.td.IndexOfTime(-5e-9)],fd.TimeDescriptor().K,wf.td.Fs)) for wf in driven] for driven in outputwflist]

        # The port connection list, which is a list of True or False for each port on the network analyzer, is
        # converted to a list of network port indices corresponding to the driven ports.
        #
        portConnections=[]
        for pci in range(len(snp.PortConnectionList)):
            if snp.PortConnectionList[pci]: portConnections.append(pci)

        outputWaveformList=[]
        outputWaveformLabels=[]
        for r in range(len(outputwflist)):
            wflist=outputwflist[r]
            for c in range(len(wflist)):
                wf=wflist[c]; wfName=snp.m_sd.pOutputList[c][2]
                gain=gdoDict[wfName]['gain']; offset=gdoDict[wfName]['offset']; delay=gdoDict[wfName]['delay']
                if gain != 1.0 or offset != 0.0 or delay != 0.0:
                    wf = wf.DelayBy(delay)*gain+offset
                outputWaveformList.append(wf)
                outputWaveformLabels.append(snp.m_sd.pOutputList[c][2]+str(portConnections[r]+1))

        userSampleRate=SignalIntegrity.App.Project['CalculationProperties.UserSampleRate']
        outputWaveformList = [wf.Adapt(
            si.td.wf.TimeDescriptor(wf.td.H,int(wf.td.K*userSampleRate/wf.td.Fs),userSampleRate))
                for wf in outputWaveformList]

        td=si.td.wf.TimeDescriptor(-5e-9,
           SignalIntegrity.App.Project['CalculationProperties.TimePoints'],
           SignalIntegrity.App.Project['CalculationProperties.BaseSampleRate'])

        if snp.simulationType != 'CW':
            # note this matrix is transposed from what is normally expected
            Vmat=[[outputWaveformList[outputWaveformLabels.index('V'+str(portConnections[r]+1)+str(portConnections[c]+1))]
                for r in range(len(portConnections))]
                    for c in range(len(portConnections))]

            for vli in range(len(Vmat)):
                tdr=si.m.tdr.TDRWaveformToSParameterConverter(
                    WindowForwardHalfWidthTime=200e-12,
                    WindowReverseHalfWidthTime=200e-12,
                    WindowRaisedCosineDuration=50e-12,
                    Step=(snp.simulationType=='TDRStep'),
                    Length=0,
                    Denoise=True,
                    DenoisePercent=20.,
                    Inverted=False,
                    fd=td.FrequencyList()
                 )

                tdr.Convert(Vmat[vli],vli)
                for r in range(len(portConnections)):
                    outputWaveformList.append(tdr.IncidentWaveform if r==vli else si.td.wf.Waveform(td))
                    outputWaveformLabels.append('A'+str(portConnections[r]+1)+str(portConnections[vli]+1))
                for r in range(len(portConnections)):
                    outputWaveformList.append(tdr.ReflectWaveforms[r])
                    outputWaveformLabels.append('B'+str(portConnections[r]+1)+str(portConnections[vli]+1))

        if not SParameters:
            return Result('network analyzer',{'source names':sourceNames,
                          'output waveform labels':outputWaveformLabels,
                          'transfer matrices':transferMatrices,
                          'output waveforms':outputWaveformList,
                          'variables':SignalIntegrity.App.Project['Variables'].Dictionary()})
        else:
            # waveforms are adapted this way to give the horizontal offset that it already has closest to
            #-5 ns, with the correct number of points without resampling the waveform in any way.
            frequencyContentList=[]
            for wf in outputWaveformList:
                td=si.td.wf.TimeDescriptor(-5e-9,
                                       SignalIntegrity.App.Project['CalculationProperties.TimePoints'],
                                       SignalIntegrity.App.Project['CalculationProperties.BaseSampleRate'])
                td.H=wf.TimeDescriptor()[wf.TimeDescriptor().IndexOfTime(td.H)]
                fc=wf.Adapt(td).FrequencyContent()
                frequencyContentList.append(fc)

            Afc=[[frequencyContentList[outputWaveformLabels.index('A'+str(portConnections[r]+1)+str(portConnections[c]+1))]
                for c in range(len(portConnections))] 
                    for r in range(len(portConnections))]
            Bfc=[[frequencyContentList[outputWaveformLabels.index('B'+str(portConnections[r]+1)+str(portConnections[c]+1))]
                for c in range(len(portConnections))] 
                    for r in range(len(portConnections))]

            from numpy import array
            from numpy.linalg import inv

            frequencyList=td.FrequencyList()
            data=[None for _ in range(len(frequencyList))]
            for n in range(len(frequencyList)):
                B=[[Bfc[r][c][n] for c in range(snp.simulationNumPorts)] for r in range(snp.simulationNumPorts)]
                A=[[Afc[r][c][n] for c in range(snp.simulationNumPorts)] for r in range(snp.simulationNumPorts)]
                data[n]=(array(B).dot(inv(array(A)))).tolist()
            sp=si.sp.SParameters(frequencyList,data)
            return Result('network analyzer',{'s-parameters':sp,
                                              'variables':SignalIntegrity.App.Project['Variables'].Dictionary()})

    def Archive(self,overrideExistance=True,archiveNonRelativeFiles=None):
        """Archives the project.
        @param overrideExistance bool (optional, defaults to True) whether to overwrite an existing archive.
        @param archiveNonRelativeFiles bool (optional, defaults to None) whether to archive
        files that no relative path can be formed to; None uses the preference.
        @return bool True if the archive was created.
        """
        self.fileparts.fileext='.si' # this is to fix a bug in case the extension gets changed from '.si' to something else, which I've seen
        fp=self.fileparts
        if os.path.exists(fp.AbsoluteFilePath()+'/'+fp.FileNameTitle()+'.siz'):
            if not overrideExistance:
                return False
        if archiveNonRelativeFiles is None:
            archiveNonRelativeFiles=SignalIntegrity.App.Preferences['ProjectFiles.ArchiveNonRelativeFiles']
        archiveDict=Archive(archiveNonRelativeFiles)
        try:
            # build archive dictionary
            archiveDict.BuildArchiveDictionary(self,SignalIntegrity.App.Project['Variables'].Dictionary())
            if not archiveDict:
                return False
            # archive dictionary exists.  copy all of the files in the archive to a directory underneath the project with the name postpended with '_Archive'
            archiveDir=os.path.join(self.fileparts.AbsoluteFilePath(),self.fileparts.filename+'_Archive')
            archiveDict.CopyArchiveFilesToDestination(archiveDir)
            SignalIntegrity.App.Project.Write(self,os.path.join(archiveDir,self.fileparts.FullFilePathExtension('.si')))
            archiveDict.ZipArchive(archiveName=os.path.join(self.fileparts.AbsoluteFilePath(),self.fileparts.filename+'.siz'), archiveDir=self.fileparts.filename+'_Archive')
        except SignalIntegrityExceptionArchive as e:
            return False
        except Exception as e:
            return False
        return True

    def GenerateRegression(self,regressionArchiveFile=None,archiveNonRelativeFiles=None,args=None,artifacts=None,callback=None):
        """Generates the regression archive for the open project.
        @param regressionArchiveFile string (optional) explicit archive path; when
        omitted, it is derived as '<project>_regression.siz'.
        @return string generated regression archive path.
        """
        from SignalIntegrity.App.Regression import GenerateRegression
        projectFile=self.fileparts.FullFilePathExtension('.si')
        if regressionArchiveFile is None:
            regressionArchiveFile=os.path.splitext(projectFile)[0]+'_regression.siz'
        return GenerateRegression(projectFile,regressionArchiveFile,
                                  archiveNonRelativeFiles=archiveNonRelativeFiles,
                                  args=args,artifacts=artifacts,callback=callback)

    def RunRegression(self,regressionArchiveFile=None,archiveNonRelativeFiles=None,args=None,artifacts=None,callback=None,openDiffTool=None):
        """Runs the regression archive for the open project.
        @param regressionArchiveFile string (optional) explicit archive path; when
        omitted, it is derived as '<project>_regression.siz'.
        @param openDiffTool bool (optional) whether to open meld on failure; defaults
        to the Regression.OpenDiffToolOnFailure preference.
        @return list of regression results.
        """
        from SignalIntegrity.App.Regression import CheckRegressionByDiff
        projectFile=self.fileparts.FullFilePathExtension('.si')
        if regressionArchiveFile is None:
            regressionArchiveFile=os.path.splitext(projectFile)[0]+'_regression.siz'
        return CheckRegressionByDiff(projectFile,regressionArchiveFile,
                                     archiveNonRelativeFiles=archiveNonRelativeFiles,
                                     args=args,artifacts=artifacts,callback=callback,
                                     openDiffTool=openDiffTool)

    def ExtractArchive(self,filename,args={}):
        if filename is None:
            return False

        try:
            Archive.ExtractArchive(filename)
        except:
            return False

        fp=FileParts(filename)

        if os.path.exists(fp.AbsoluteFilePath()+'/'+fp.FileNameTitle()+'_Archive'+'/'+fp.FileNameTitle()+'.si'):
            filename=fp.AbsoluteFilePath()+'/'+fp.FileNameTitle()+'_Archive'+'/'+fp.FileNameTitle()+'.si'

        if filename is None:
            return False

        return self.OpenProjectFile(filename,args)

    def FreshenArchive(self):
        try:
            Archive.Freshen(self.fileparts.FileNameWithExtension())
        except:
            return False
        return True

    def UnExtractArchive(self):
        if not Archive.InAnArchive(self.fileparts.FullFilePathExtension()):
            return False

        try:
#             self.onCloseProject()
            Archive.UnExtractArchive(self.fileparts.AbsoluteFilePath())
        except:
            return False
        return True

def ProjectSParameters(filename,callback=None,subproject=None,**kwargs):
    # push a descriptive title onto the progress dialog's title stack so the
    # user can see what is being traversed.  Sub-projects (tabs in the current
    # file) have no filename, so without this their name was never shown and the
    # trailing pop below was unbalanced.
    pushedTitle=False
    if callback != None:
        titleName=None
        if filename not in ['',None,'None']:
            titleName=FileParts(filename).FileNameTitle()
            if subproject not in [None,'','None']:
                titleName=titleName+':'+str(subproject)
        elif subproject not in [None,'','None']:
            titleName=str(subproject)
        if titleName != None:
            pushedTitle=True
            if not callback(0,'+'+titleName):
                return None
    level=SignalIntegrityAppHeadless.projectStack.Push()
    sp=None
    try:
        app=SignalIntegrityAppHeadless()
        if filename in ['',None,'None']:
            fullFileName=filename
        else:
            fullFileName=os.path.realpath(filename)
        if app.OpenProjectFile(fullFileName,kwargs,subproject=subproject):
            app.Drawing.DrawSchematic()
            try:
                from SignalIntegrity.Lib.Test.RegressionFiles import RegressionContext
                RegressionContext.RecordProjectArtifacts(filename,app,kwargs)
            except Exception:
                pass
            if app.Drawing.canCalculateSParametersFromNetworkAnalyzerModel:
                result = app.SimulateNetworkAnalyzerModel(callback,SParameters=True)
                if result != {}:
                    sp=result['s-parameters']
            if app.Drawing.canCalculateSParameters:
                result=app.CalculateSParameters(callback)
                if result != {}:
                    sp=result['s-parameters']
            elif app.Drawing.canDeembed:
                result=app.Deembed(callback)
                if result != {}:
                    sp=result['s-parameters'][0]
    except:
        pass
    try:
        from SignalIntegrity.Lib.Test.RegressionFiles import RegressionContext
        RegressionContext.RecordSParameters(filename,sp,kwargs)
    except Exception:
        pass
    SignalIntegrityAppHeadless.projectStack.Pull(level)
    if callback != None and pushedTitle:
        if not callback(0,'-'):
            return None
    return sp

def ProjectWaveform(filename,wfname,callback,**kwargs):
    if callback != None:
        if not callback(0,'+'+FileParts(filename).FileNameTitle()):
            return None
    level=SignalIntegrityAppHeadless.projectStack.Push()
    wf=None
    try:
        app=SignalIntegrityAppHeadless()
        if app.OpenProjectFile(os.path.realpath(filename),kwargs):
            app.Drawing.DrawSchematic()
            try:
                from SignalIntegrity.Lib.Test.RegressionFiles import RegressionContext
                RegressionContext.RecordProjectArtifacts(filename,app,kwargs)
            except Exception:
                pass
            result={}
            if app.Drawing.canSimulate:
                result=app.Simulate(callback)
            elif app.Drawing.canVirtualProbe:
                result=app.VirtualProbe(callback)
            if result != {}:
                wf = result.OutputWaveform(wfname)
    except:
        pass
    try:
        from SignalIntegrity.Lib.Test.RegressionFiles import RegressionContext
        RegressionContext.RecordWaveform(filename,wf,wfname,kwargs)
    except Exception:
        pass
    SignalIntegrityAppHeadless.projectStack.Pull(level)
    if callback != None:
        if not callback(0,'-'):
            return None
    return wf

def ProjectNoise(filename,noise_name,callback,lanes=1.,**kwargs):
    if callback != None:
        if not callback(0,'+'+FileParts(filename).FileNameTitle()):
            return None
    level=SignalIntegrityAppHeadless.projectStack.Push()
    sd=None
    try:
        app=SignalIntegrityAppHeadless()
        if app.OpenProjectFile(os.path.realpath(filename),kwargs):
            app.Drawing.DrawSchematic()
            try:
                from SignalIntegrity.Lib.Test.RegressionFiles import RegressionContext
                RegressionContext.RecordProjectArtifacts(filename,app,kwargs)
            except Exception:
                pass
            result={}
            if app.Drawing.canSimulate:
                result=app.Simulate(callback)
            elif app.Drawing.canVirtualProbe:
                result=app.VirtualProbe(callback)
            if result != {}:
                try:
                    sd = result['noise']['output_noise_spectral_density'][noise_name]['spectrum']
                except:
                    sd = result['output waveforms'][result['output waveform labels'].index(noise_name)].SpectralDensity()
                lane_scale = math.sqrt(max(float(lanes),0.))
                if lane_scale != 1. and not sd is None:
                    try:
                        sd = type(sd)(sd.FrequencyList(),[value*lane_scale for value in sd.Values()],sd.Keven)
                    except:
                        sd = type(sd)(sd.FrequencyList(),[value*lane_scale for value in sd.Values()])
    except:
        pass
    try:
        from SignalIntegrity.Lib.Test.RegressionFiles import RegressionContext
        RegressionContext.RecordNoise(filename,sd,noise_name,kwargs)
    except Exception:
        pass
    SignalIntegrityAppHeadless.projectStack.Pull(level)
    if callback != None:
        if not callback(0,'-'):
            return None
    return sd

def ProjectCalibration(filename,callback,**kwargs):
    if callback != None:
        if not callback(0,'+'+FileParts(filename).FileNameTitle()):
            return None
    level=SignalIntegrityAppHeadless.projectStack.Push()
    result=None
    try:
        app=SignalIntegrityAppHeadless()
        if app.OpenProjectFile(os.path.realpath(filename),kwargs):
            app.Drawing.DrawSchematic()
            if app.Drawing.canCalculateErrorTerms:
                result=app.CalculateErrorTerms(callback)['error terms']
    except:
        pass
    SignalIntegrityAppHeadless.projectStack.Pull(level)
    if callback != None:
        if not callback(0,'-'):
            return None
    return result

#: process-level memo for the expensive sub-project open+walk performed while
#: checking cache modification times.  Keyed by (absolute .si path, its mtime,
#: canonical resolved args) -> (projectDir, refs) where refs is the list of
#: file references discovered in the project.  Only the *structure* (which files
#: a project references) is cached; modification times and cache-file existence
#: are always re-read on use, so edits to any referenced file are still
#: detected.  Keying on the .si's own mtime invalidates the entry when the .si
#: is edited; keying on args keeps parameterized projects (whose args can change
#: which files they reference) from being conflated.
_pmtEnumerateCache = {}
_PMT_MISS = object()

def _pmtArgsKey(args):
    """Canonical, order-independent, hashable key for an args dict."""
    if args is None:
        return None
    try:
        return tuple(sorted((str(k), str(v)) for k, v in args.items()))
    except Exception:
        return repr(args)

def ClearProjectModificationTimeCache():
    """Clears the process-level sub-project enumeration memo (mainly for tests)."""
    _pmtEnumerateCache.clear()

def _EnumerateProjectRefs(fileName,args,subproject=None):
    """Opens a ``.si`` project and returns ``(projectDir, refs)`` without
    recursing.  ``refs`` is a list of ``(kind, referencedFileName, subproject, deviceArgs)``
    where ``kind`` is ``'si'`` or ``'leaf'`` and ``referencedFileName`` is the
    file reference exactly as the original time-check used it (resolved relative
    to ``projectDir``).  Returns ``None`` if the project cannot be opened or
    evaluated.  This is the expensive, deep-copy-heavy step; callers memoize it.
    """
    # Save/restore the current global project by reference (and the cwd) instead
    # of using projectStack, which deep-copies the whole project.  OpenProjectFile
    # rebinds SignalIntegrity.App.Project to a freshly read object rather than
    # mutating the current one, so restoring the saved reference is sufficient and
    # avoids two large deepcopies per sub-project open.
    import SignalIntegrity.App
    savedProject=SignalIntegrity.App.Project
    savedcwd=os.getcwd()
    refs=[]
    projDir=None
    result=0
    try:
        app=SignalIntegrityAppHeadless()
        if not app.OpenProjectFile(os.path.realpath(fileName),args,subproject=subproject):
            raise ValueError
        projDir=os.getcwd()
        app.Drawing.DrawSchematic()
        import SignalIntegrity.App.Project
        SignalIntegrity.App.Project.EvaluateEquations()
        if not app.CheckEquations():
            raise ValueError
        if not app.Drawing.canCalculate:
            raise ValueError
        deviceList=app.Drawing.schematic.CircuitDevices()
        for device in deviceList:

            # skip only devices removed or bypassed in the netlist (see NetList.py);
            # any other element state (including None or '') keeps the device
            if device['element_state'] != None and device.PartPropertyByKeyword('element_state').GetValue() in ['disabled','thru','thru_wires']:
                continue

            deviceArgs={}
            for variable in device.variablesList:
                name=variable['Name']
                value=variable.Value()
                if variable['Type'] == 'file':
                    value=os.path.abspath(value)
                deviceArgs[name]=value
            subproj=None
            if device['subproject'] != None:
                subproj=device['subproject']['Value']
            # the subproject is threaded through the dedicated subproject argument,
            # not as a project variable; keep it out of deviceArgs (and fall back
            # to it when the device carries no subproject part property) so it is
            # not misapplied as a missing project variable.
            if 'subproject' in deviceArgs:
                if subproj in [None,'']:
                    subproj=deviceArgs['subproject']
                del deviceArgs['subproject']
            propertiesList = device.propertiesList
            for property in propertiesList:
                if property['Type']=='file':
                    filename=property['Value']
                    if (filename != None) and (len(filename)>0) and (filename[0]=='='):
                        if filename[1:] in SignalIntegrity.App.Project['Variables'].Names():
                            variable = SignalIntegrity.App.Project['Variables'].VariableByName(filename[1:])
                            filename=variable['Value']
                        else:
                            raise ValueError
                    if (filename in [None,'','None'] and subproj not in [None,'','None']
                            and device['filetype'] is not None
                            and device['filetype']['Value'] == 'TabInCurrent'):
                        filename=SignalIntegrity.App.Project['FileName']
                    if filename != None and filename.endswith('.si'):
                        refs.append(('si',filename,subproj,deviceArgs))
                    else:
                        if filename != None and '.' in filename:
                            refs.append(('leaf',filename,subproj,deviceArgs))
    except:
        result=None
    SignalIntegrity.App.Project=savedProject
    os.chdir(savedcwd)
    if result==None:
        return None
    return (projDir,refs)

def _CachedEnumerateProjectRefs(fileName,args,subproject=None):
    """Memoized wrapper around :func:`_EnumerateProjectRefs`.  Only successful
    enumerations are cached; failures are retried (and thus keep returning the
    legacy ``None`` -> cache-invalid behavior)."""
    try:
        keyPath=os.path.abspath(fileName)
        mtime=os.path.getmtime(keyPath)
    except OSError:
        return None
    key=(keyPath,mtime,_pmtArgsKey(args),subproject)
    cached=_pmtEnumerateCache.get(key,_PMT_MISS)
    if cached is not _PMT_MISS:
        return cached
    enum=_EnumerateProjectRefs(fileName,args,subproject)
    if enum is not None:
        _pmtEnumerateCache[key]=enum
    return enum

def ProjectModificationTime(modificationTimeDict,fileName,args=None,subproject=None):
    #print(os.path.abspath(fileName))
    if modificationTimeDict == None:
        return None

    for entry in modificationTimeDict:
        if entry['name'] == os.path.abspath(fileName) and entry['subproject'] == subproject:
            if entry['traversed'] == False:
                # this is a recursion problem
                return None
            else:
                return(modificationTimeDict)

#     if os.path.abspath(fileName) in [file['name'] for file in modificationTimeDict]:
#         if modificationTimeDict[[file['name'] for file in modificationTimeDict].index(os.path.abspath(fileName))]['traversed']==False:
#             # this is a recursion problem
#             return None
#         else:
#             return(modificationTimeDict)
    if not fileName.endswith('.si'):
        modificationTimeDict.append({'name':os.path.abspath(fileName),
                                     'subproject':subproject,
                                     'time':os.path.getmtime(os.path.abspath(fileName)),
                                     'traversed':True})
    else:
        modificationTimeDict.append({'name':os.path.abspath(fileName),
                                     'subproject':subproject,
                                     'time':os.path.getmtime(os.path.abspath(fileName)),
                                     'traversed':False})
        filenamenoext=FileParts(fileName).FileNameTitle()
        if subproject == None:
            subprojectname=''
        else:
            subprojectname='_'+subproject
        for postfix in ['','_DUTSParameters','_TransferMatrices']:
            for cacheName in ['SParameters','TransferMatrices','Calibration']:
                cacheFileName=FileParts(filenamenoext+subprojectname+postfix+'_cached'+cacheName).FileNameWithExtension('.p')
                if os.path.exists(cacheFileName):
                    modificationTimeDict=ProjectModificationTime(modificationTimeDict,cacheFileName,None)
        enum=_CachedEnumerateProjectRefs(fileName,args,subproject)
        result=0
        if enum is None:
            result=None
        else:
            projDir,refs=enum
            savedcwd=os.getcwd()
            try:
                # replay the recursion at the sub-project's own directory so the
                # CWD-relative resolution of child references and sibling cache
                # files matches the original (un-memoized) behavior exactly.
                os.chdir(projDir)
                for refKind,refFileName,refSubproj,refArgs in refs:
                    if refKind=='si':
                        modificationTimeDict=ProjectModificationTime(modificationTimeDict,refFileName,refArgs,refSubproj)
                        if modificationTimeDict==None:
                            result=None
                            break
                        filenamenoext=FileParts(refFileName).FileNameTitle()
                        for postfix in ['','_DUTSParameters','_TransferMatrices']:
                            for cacheName in ['SParameters','TransferMatrices','Calibration']:
                                cacheFileName=FileParts(filenamenoext+postfix+'_cached'+cacheName).FileNameWithExtension('.p')
                                if os.path.exists(cacheFileName):
                                    modificationTimeDict=ProjectModificationTime(modificationTimeDict,cacheFileName,None)
                        if modificationTimeDict==None:
                            result=None
                            break
                    else:
                        modificationTimeDict.append({'name':os.path.abspath(refFileName),
                                                     'subproject':refSubproj,
                                                     'time':os.path.getmtime(os.path.abspath(refFileName)),
                                                     'traversed':True})
            except:
                result=None
            finally:
                os.chdir(savedcwd)
        if result==None:
            return result
    for entry in modificationTimeDict:
        if entry['name'] == os.path.abspath(fileName) and entry['subproject'] == subproject:
            entry['traversed'] = True
            return modificationTimeDict
