"""
ProjectFile.py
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
from SignalIntegrity.App.ProjectFileBase import XMLConfiguration,XMLPropertyDefaultFloat,XMLPropertyDefaultString,XMLPropertyDefaultInt,XMLPropertyDefaultBool,XMLPropertyDefaultCoord
from SignalIntegrity.App.ProjectFileBase import ProjectFileBase,XMLProperty
from SignalIntegrity.Lib.ToSI import ToSI,FromSI
import SignalIntegrity.Lib as si

import copy
import logging
import os
import uuid

#: (referencing project directory, absolute path) of files declared by equations via
#: ArchiveFile(); consumed while archiving
EquationArchiveFiles = []
#: ArchiveFile() only records while an archive is being built
RecordingArchiveFiles = False

def ArchiveFile(path):
    """Declares a file the equations depend on so the archiver includes it.
    @return path unchanged, so it can wrap open(): open(ArchiveFile('x.csv')).
    """
    if RecordingArchiveFiles:
        from SignalIntegrity.Lib.FileNameMangling import ResolveFileName
        # the current directory is the directory of the project being descended into
        EquationArchiveFiles.append((os.getcwd(),ResolveFileName(os.path.abspath(str(path)))))
    return path

def _DevicePreferences():
    import SignalIntegrity.App
    preferences=getattr(SignalIntegrity.App,'Preferences',None)
    if preferences is not None and not hasattr(preferences,'__spec__'):
        return preferences['Devices']
    from SignalIntegrity.App.PreferencesFile import DeviceConfigurations
    return DeviceConfigurations()

class DeviceNetListKeywordConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'DeviceNetListKeyword',write=False)
        self.Add(XMLPropertyDefaultString('Keyword'))
        self.Add(XMLPropertyDefaultBool('ShowKeyword',True))

class DeviceNetListConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'DeviceNetList',write=False)
        self.Add(XMLPropertyDefaultString('DeviceName'))
        self.Add(XMLPropertyDefaultString('PartName'))
        self.Add(XMLPropertyDefaultBool('ShowReference',True))
        self.Add(XMLPropertyDefaultBool('ShowPorts',True))
        self.Add(XMLProperty('Values',[DeviceNetListKeywordConfiguration() for _ in range(0)],'array',arrayType=DeviceNetListKeywordConfiguration()))

class PartPropertyConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'PartProperty')
        self.Add(XMLPropertyDefaultString('Keyword'))
        self.Add(XMLPropertyDefaultString('PropertyName',write=False))
        self.Add(XMLPropertyDefaultString('Description',write=False))
        self.Add(XMLPropertyDefaultString('Value'))
        self.Add(XMLPropertyDefaultBool('Hidden',write=False))
        self.Add(XMLPropertyDefaultBool('Visible'))
        self.Add(XMLPropertyDefaultBool('KeywordVisible'))
        self.Add(XMLPropertyDefaultString('Type',write=False))
        self.Add(XMLPropertyDefaultString('Unit',write=False))
        self.Add(XMLPropertyDefaultBool('InProjectFile',True,False))
    def OutputXML(self,indent):
        if self['InProjectFile']:
            return XMLConfiguration.OutputXML(self, indent)
        else:
            return []

    def OutputWaveformProcessorScriptXML(self,indent):
        script=self['Value']
        if not self['InProjectFile'] or not self.write or not isinstance(script,str) or not any(
                character in script for character in '\r\n'):
            return self.OutputXML(indent)
        if any(not (character in '\t\n\r' or 0x20 <= ord(character) <= 0xd7ff or
                    0xe000 <= ord(character) <= 0xfffd or 0x10000 <= ord(character) <= 0x10ffff)
               for character in script):
            raise ValueError('Waveform processor script contains a character that cannot be saved in XML')
        # Split CDATA where necessary; XML character references preserve carriage returns.
        text=script.replace(']]>',']]]]><![CDATA[>').replace('\r',']]>&#13;<![CDATA[')
        lines=[indent+'<'+self.name+'>']
        for key in sorted(self.dict):
            if key == 'Value':
                lines.extend((indent+ProjectFileBase.indent+
                              '<Value xml:space="preserve"><![CDATA['+text+']]></Value>').split('\n'))
            else:
                lines.extend(self.dict[key].OutputXML(indent+ProjectFileBase.indent))
        lines.append(indent+'</'+self.name+'>')
        return lines

class PartPinConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'PartPin',write=False)
        self.Add(XMLPropertyDefaultInt('Number'))
        self.Add(XMLPropertyDefaultCoord('ConnectionPoint'))
        self.Add(XMLPropertyDefaultString('Orientation'))
        self.Add(XMLPropertyDefaultBool('NumberVisible'))
        self.Add(XMLPropertyDefaultBool('Visible'))
        self.Add(XMLPropertyDefaultBool('NumberingMatters'))
        self.Add(XMLPropertyDefaultString('NumberSide','n'))

class PartPictureConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'PartPicture')
        self.Add(XMLPropertyDefaultInt('Index',None))
        self.Add(XMLPropertyDefaultString('ClassName',write=False))
        self.Add(XMLPropertyDefaultCoord('Origin'))
        self.Add(XMLPropertyDefaultInt('Orientation'))
        self.Add(XMLPropertyDefaultBool('MirroredVertically',False))
        self.Add(XMLPropertyDefaultBool('MirroredHorizontally',False))

class DeviceConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'Device')
        self.Add(XMLPropertyDefaultString('ClassName'))
        self.SubDir(PartPictureConfiguration())
        self.Add(XMLProperty('PartProperties',[PartPropertyConfiguration() for _ in range(0)],'array',arrayType=PartPropertyConfiguration()))
        self.SubDir(VariablesConfiguration())
        self.SubDir(DeviceNetListConfiguration())
        devices=_DevicePreferences()
        for key in devices.dict.keys():
            self.SubDir(copy.deepcopy(devices[key]),makeOnRead=True)
        # backwards compatibility: legacy projects stored the (voltage) noise
        # configuration under the <Noise> tag before the voltage/current split.
        # Register a read-only alias so those files still load; on save the
        # device writes the configuration under its new <VoltageNoise> tag.
        if 'VoltageNoise' in devices.dict.keys():
            legacyNoise=copy.deepcopy(devices['VoltageNoise'])
            legacyNoise.name='Noise'
            legacyNoise.write=False
            self.SubDir(legacyNoise,makeOnRead=True)
    def OutputXML(self,indent):
        if not self.write or self['ClassName'] != 'DeviceWaveformProcessorVariable':
            return XMLConfiguration.OutputXML(self,indent)
        lines=[indent+'<'+self.name+'>']
        for key in sorted(self.dict):
            if key == 'PartProperties' and self['PartProperties']:
                lines.append(indent+ProjectFileBase.indent+'<PartProperties>')
                for partProperty in self['PartProperties']:
                    propertyIndent=indent+2*ProjectFileBase.indent
                    if partProperty['Keyword'] == 'script':
                        lines.extend(partProperty.OutputWaveformProcessorScriptXML(propertyIndent))
                    else:
                        lines.extend(partProperty.OutputXML(propertyIndent))
                lines.append(indent+ProjectFileBase.indent+'</PartProperties>')
            else:
                lines.extend(self.dict[key].OutputXML(indent+ProjectFileBase.indent))
        lines.append(indent+'</'+self.name+'>')
        return lines

    def Property(self,name):
        for part_property in self['PartProperties']:
            if part_property.dict['Keyword']['value'] == name:
                return part_property
        return None

class VertexConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'Vertex')
        self.Add(XMLPropertyDefaultCoord('Coord'))
        self.Add(XMLPropertyDefaultBool('Selected',False,False))
#     def OutputXML(self,indent):
#         return [indent+'<Vertex>'+str(self.dict['Coord'].dict['value'])+'</Vertex>']

class WireConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'Wire')
        self.Add(XMLProperty('Vertices',[VertexConfiguration() for _ in range(0)],'array',arrayType=VertexConfiguration()))

class DrawingPropertiesConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'DrawingProperties')
        self.Add(XMLPropertyDefaultFloat('Grid',16.))
        self.Add(XMLPropertyDefaultInt('Originx',1))
        self.Add(XMLPropertyDefaultInt('Originy',4))
        self.Add(XMLPropertyDefaultString('Geometry','711x363+27+56'))

class AnnotationConfiguration(XMLConfiguration):
    """Page-local image or text; position and dimensions are in grid units."""
    def __init__(self):
        XMLConfiguration.__init__(self,'Annotation')
        self.Add(XMLPropertyDefaultString('Kind','image'))
        self.Add(XMLPropertyDefaultCoord('Coord',(0,0)))
        self.Add(XMLPropertyDefaultFloat('Width',8.0))
        self.Add(XMLPropertyDefaultFloat('Height',4.0))
        self.Add(XMLPropertyDefaultString('Data',''))
        self.Add(XMLPropertyDefaultString('Text',''))
        self.Add(XMLPropertyDefaultString('FontFamily','Arial'))
        self.Add(XMLPropertyDefaultFloat('FontSize',12.0))
        self.Add(XMLPropertyDefaultBool('FontBold',False))
        self.Add(XMLPropertyDefaultBool('FontItalic',False))
        self.Add(XMLPropertyDefaultString('Color','black'))
        self.Add(XMLPropertyDefaultBool('Selected',False,write=False))

    def InitFromXML(self,element):
        XMLConfiguration.InitFromXML(self,element)
        # ElementTree reads empty string elements as None.
        for name,property in self.dict.items():
            if property.dict['type'] == 'string' and self[name] is None:
                self[name]=''
        return self

class SchematicConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'Schematic')
        self.Add(XMLProperty('Devices',[DeviceConfiguration() for _ in range(0)],'array',arrayType=DeviceConfiguration()))
        self.Add(XMLProperty('Wires',[WireConfiguration() for _ in range(0)],'array',arrayType=WireConfiguration()))
        self.Add(XMLProperty('Annotations',[],'array',arrayType=AnnotationConfiguration()))
    def Device(self,name):
        """Find a device locally, then on other pages of the current project.

        Standalone schematic configurations remain local to their own devices.
        """
        import SignalIntegrity.App
        schematics=[self]
        project=SignalIntegrity.App.Project
        if project is not None:
            pages=[drawing['Schematic'] for drawing in project.PageDrawings()]
            if any(page is self for page in pages):
                schematics.extend(page for page in pages if page is not self)
        for schematic in schematics:
            for device in schematic['Devices']:
                for part_property in device.dict['PartProperties']['value']:
                    if part_property.dict['Keyword']['value'] == 'ref':
                        if part_property.dict['Value']['value'] == name:
                            return device
        return None

class DrawingConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'Drawing')
        self.SubDir(DrawingPropertiesConfiguration())
        self.SubDir(SchematicConfiguration())

class CalculationPropertiesBase(XMLConfiguration):
    defaultLogarithmicStartFrequency=1e6
    defaultLogarithmicEndFrequency=20e9
    defaultLogarithmicPointsPerDecade=10
    defaultTimeBefore0=1e-9
    def __init__(self,Name,preferences=False):
        self.preferences=preferences
        XMLConfiguration.__init__(self,Name)
        if not self.preferences:
            self.Add(XMLPropertyDefaultFloat('EndFrequency',20e9))
            self.Add(XMLPropertyDefaultInt('FrequencyPoints',2000))
            self.Add(XMLPropertyDefaultFloat('UserSampleRate',40e9))
            # Retained to read legacy projects; runtime iteration counts are derived from preferences and dependent sources.
            self.Add(XMLPropertyDefaultInt('ProcessingIterations', 2))
            self.Add(XMLPropertyDefaultFloat('UserSamplePeriod',write=False))
            self.Add(XMLPropertyDefaultFloat('BaseSampleRate',write=False))
            self.Add(XMLPropertyDefaultFloat('BaseSamplePeriod',write=False))
            self.Add(XMLPropertyDefaultInt('TimePoints',write=False))
            self.Add(XMLPropertyDefaultFloat('FrequencyResolution',write=False))
            self.Add(XMLPropertyDefaultFloat('ImpulseResponseLength',write=False))
            self.Add(XMLPropertyDefaultFloat('ReferenceImpedance',50.)) 
            self.Add(XMLPropertyDefaultString('UnderlyingType','Linear')) # will be 'Linear' or 'Logarithmic'
            self.Add(XMLPropertyDefaultFloat('LogarithmicStartFrequency',self.defaultLogarithmicStartFrequency))
            self.Add(XMLPropertyDefaultFloat('LogarithmicEndFrequency',self.defaultLogarithmicEndFrequency))
            self.Add(XMLPropertyDefaultInt('LogarithmicPointsPerDecade',self.defaultLogarithmicPointsPerDecade))
            self.Add(XMLPropertyDefaultString('TimeBeforeZeroMode','legacy')) # 'legacy' or 'custom'
            self.Add(XMLPropertyDefaultFloat('TimeBeforeZeroSpecified',self.defaultTimeBefore0))
            self.Add(XMLPropertyDefaultBool('AllowParallelization',False))
            self.Add(XMLPropertyDefaultBool('LimitImpulseResponseLength',False))
            self.Add(XMLPropertyDefaultFloat('MaximumImpulseResponseLength',1.))
            self.CalculateOthersFromBaseInformation()
    def InitFromXML(self,element):
        XMLConfiguration.InitFromXML(self,element)
        self.CalculateOthersFromBaseInformation()
        return self

    def CalculateOthersFromBaseInformation(self,evenly_spaced=True):
        self['BaseSampleRate']=self['EndFrequency']*2
        self['BaseSamplePeriod']=1./self['BaseSampleRate']
        self['UserSamplePeriod']=1./self['UserSampleRate']
        if evenly_spaced:
            self['TimePoints']=self['FrequencyPoints']*2
            self['FrequencyResolution']=self['EndFrequency']/self['FrequencyPoints']
            self['ImpulseResponseLength']=1./self['FrequencyResolution']
        else:
            self['TimePoints']=None
            self['FrequencyResolution']=None
            self['ImpulseResponseLength']=None

    def _FrequencyPointsFromImpulseResponseLength(self,ImpulseResponseLength):
        # convert a desired impulse response length into a frequency point count,
        # keeping the number of points integer to the end frequency (the resulting
        # length is approximately - not strictly - the requested length).
        import math
        frequency_resolution=1./ImpulseResponseLength
        return int(max(2,math.ceil(self['EndFrequency']/frequency_resolution)))

    def _EffectiveFrequencyPoints(self):
        # return the number of frequency points to actually use, applying the
        # maximum impulse response length cap if enabled.  This does NOT modify any
        # of the stored CalculationProperties values - it only computes the value to
        # be used by FrequencyList/Dictionary.  The cap is approximate (points stay
        # integer to the end frequency), matching _FrequencyPointsFromImpulseResponseLength.
        frequency_points=self['FrequencyPoints']
        import SignalIntegrity.App.Project
        if self.preferences or not self['LimitImpulseResponseLength'] or not SignalIntegrity.App.Preferences['Calculation.AllowMaximumImpulseResponseLength']:
            return frequency_points
        current_impulse_response_length=frequency_points/self['EndFrequency']
        if current_impulse_response_length>self['MaximumImpulseResponseLength']:
            frequency_points=self._FrequencyPointsFromImpulseResponseLength(self['MaximumImpulseResponseLength'])
        return frequency_points

    def InitFromXml(self,calculationPropertiesElement):
        endFrequency=20e9
        frequencyPoints=400
        userSampleRate=40e9
        for calculationProperty in calculationPropertiesElement:
            if calculationProperty.tag == 'end_frequency':
                endFrequency=float(calculationProperty.text)
            elif calculationProperty.tag == 'frequency_points':
                frequencyPoints=int(calculationProperty.text)
            elif calculationProperty.tag == 'user_samplerate':
                userSampleRate = float(calculationProperty.text)
        self['EndFrequency']=endFrequency
        self['FrequencyPoints']=frequencyPoints
        self['UserSampleRate']=userSampleRate
        self.CalculateOthersFromBaseInformation()
        return self
    def Dictionary(self):
        calc_dict = {name:self[name] for name in ['EndFrequency',
                                             'FrequencyPoints',
                                             'UserSampleRate']}
        # Apply the maximum impulse response length cap to the returned FrequencyPoints
        # only (without modifying any stored CalculationProperties value).
        calc_dict['FrequencyPoints']=self._EffectiveFrequencyPoints()
        if self['UnderlyingType'] != 'Linear':
            calc_dict.update({name:self[name] for name in ['UnderlyingType',
                                                  'LogarithmicStartFrequency',
                                                 'LogarithmicEndFrequency',
                                                 'LogarithmicPointsPerDecade']})
        calc_dict.update({'ReferenceImpedance':self['ReferenceImpedance']})
        # Note: 'AllowParallelization' is deliberately NOT included here.  This dictionary is
        # merged into a sub-project's arguments to pass the parent's calculation properties
        # down into the sub-project.  Parallelization must remain a per-project decision, so the
        # parent's AllowParallelization value is never allowed to override the sub-project's own.
        return calc_dict
    def KeywordPairs(self):
        # Return the calculation properties formatted as a string of space-separated
        # 'keyword value' pairs (leading space included) suitable for netlist lines and
        # command-line arguments.  Concentrates the keyword-pair string generation here so
        # callers (e.g. Device and DeviceProperties) don't duplicate the formatting logic.
        calc_dict=self.Dictionary()
        return ''.join([' '+propertyName+' '+str(calc_dict[propertyName]) for propertyName in calc_dict.keys()])
    def IsEvenlySpaced(self):
        return (self['UnderlyingType'] == 'Linear')
    def FrequencyList(self,force_evenly_spaced=False):
        if (self['UnderlyingType'] == 'Linear') or force_evenly_spaced:
            return si.fd.EvenlySpacedFrequencyList(
                self['EndFrequency'],
                self._EffectiveFrequencyPoints())
        else:
            return si.fd.LogarithmicallySpacedFrequencyList(
                    self['LogarithmicStartFrequency'],
                    self['LogarithmicEndFrequency'],
                    self['LogarithmicPointsPerDecade'])
    def OutputXML(self,indent):
        if not self.preferences:
            is_default_linear = all([self['UnderlyingType'] == 'Linear',
                    self['LogarithmicStartFrequency'] == self.defaultLogarithmicStartFrequency,
                    self['LogarithmicEndFrequency'] == self.defaultLogarithmicEndFrequency,
                    self['LogarithmicPointsPerDecade'] == self.defaultLogarithmicPointsPerDecade])
            self.dict['UnderlyingType'].dict['write'] = not is_default_linear
            self.dict['LogarithmicStartFrequency'].dict['write'] = not is_default_linear
            self.dict['LogarithmicEndFrequency'].dict['write'] = not is_default_linear
            self.dict['LogarithmicPointsPerDecade'].dict['write'] = not is_default_linear
            self.dict['ReferenceImpedance'].dict['write'] = self['ReferenceImpedance'] != 50.
            self.dict['AllowParallelization'].dict['write'] = bool(self['AllowParallelization'])
            self.dict['LimitImpulseResponseLength'].dict['write'] = bool(self['LimitImpulseResponseLength'])
            self.dict['MaximumImpulseResponseLength'].dict['write'] = bool(self['LimitImpulseResponseLength'])
            is_default_time_before_zero = all([self['TimeBeforeZeroMode'] == 'legacy',
                    self['TimeBeforeZeroSpecified'] == self.defaultTimeBefore0])
            self.dict['TimeBeforeZeroMode'].dict['write'] = not is_default_time_before_zero
            self.dict['TimeBeforeZeroSpecified'].dict['write'] = not is_default_time_before_zero
        return XMLConfiguration.OutputXML(self,indent)
    def TimeBeforeZero(self):
        if self['TimeBeforeZeroMode'] == 'legacy':
            return None
        else:
            return self['TimeBeforeZeroSpecified']

    def SetImpulseResponseLength(self,ImpulseResponseLength):
        self['FrequencyPoints']=self._FrequencyPointsFromImpulseResponseLength(ImpulseResponseLength)
        self.CalculateOthersFromBaseInformation()

class CalculationProperties(CalculationPropertiesBase):
    def __init__(self):
        CalculationPropertiesBase.__init__(self,'CalculationProperties')

class PostProcessingLineConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'PostProcessingLine')
        self.Add(XMLPropertyDefaultString('Line',''))

class PostProcessingConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'PostProcessing')
        self.Add(XMLProperty('Lines',[PostProcessingLineConfiguration() for _ in range(0)],'array',arrayType=PostProcessingLineConfiguration()))
    def GetTextString(self):
        try:
            lines=[ppline['Line'] for ppline in self['Lines']]
            goodlines=[]
            for line in lines:
                if not line is None:
                    goodlines.append(line)
            textstr='\n'.join(goodlines)
        except:
            textstr=''
        return textstr
    def PutTextString(self,textstr):
        lines=textstr.split('\n')
        lines=[str(line) for line in lines]
        goodlines=[]
        for line in lines:
            if line != '':
                goodlines.append(line)
        pplines=[PostProcessingLineConfiguration() for line in goodlines]
        for l in range(len(goodlines)):
            pplines[l]['Line']=lines[l]
        self['Lines']=pplines
    def NetListLines(self):
        try:
            lines=[ppline['Line'] for ppline in self['Lines']]
            goodlines=[]
            for line in lines:
                if not line is None:
                    goodlines.append('post '+line)
        except:
            goodlines=[]
        return goodlines
    def OutputXML(self,indent):
        if len(self['Lines']) > 0:
            return XMLConfiguration.OutputXML(self, indent)
        else:
            return []

class VariableConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'Variable')
        self.Add(XMLPropertyDefaultString('Description',''))
        self.Add(XMLPropertyDefaultBool('Visible',True))
        self.Add(XMLPropertyDefaultString('Name',''))
        self.Add(XMLPropertyDefaultString('Type','float'))
        self.Add(XMLPropertyDefaultString('Value','0'))
        self.Add(XMLPropertyDefaultString('Units',''))
        self.Add(XMLPropertyDefaultBool('ReadOnly',False))
        self.Add(XMLPropertyDefaultBool('InCache',True,writeDefault=False))
    def InitFromPartProperty(self,variableName,partProperty):
        self['Visible']=partProperty['Visible']
        self['Description']=partProperty['Description']
        self['Name']=variableName
        self['Type']=partProperty['Type']
        self['Value']=partProperty['Value']
        self['Units']=partProperty['Unit']
        if self['Units']==None:
            self['Units']=''
        self['ReadOnly']=False
        self['InCache']=True
        return self
    def CheckValidity(self):
        if not isinstance(self['Description'],str): return False
        if not isinstance(self['Name'],str): return False
        if len(self['Name']) == 0: return False
        if not isinstance(self['Type'],str): return False
        if not self['Type'] in ['int','float','string','enum','file']: return False
        if not isinstance(self['Value'],str): return False
        if (len(self['Value'])>0) and (self['Value'][0]== '=') and (len(self['Value']) == 1): return False
        if not isinstance(self['Units'],str): return False
        return True
    def EntryString(self):
        """the string used to edit the value, with floats in SI notation"""
        value=self.GetValue('Value')
        if value is None:
            return ''
        if self.GetValue('Type') == 'float' and not value.startswith('='):
            try:
                return ToSI(float(value),self.GetValue('Units'),round=12).strip()
            except ValueError:
                return ''
        return str(value)
    def SetValueFromEntryString(self,string):
        """sets the value from an edited string, returning False if it is not valid"""
        string=string.strip()
        if string.startswith('='):
            if len(string) == 1:
                return False
            self['Value']=string
            return True
        if self.GetValue('Type') == 'float':
            value=FromSI(string,self.GetValue('Units'))
            if value is None:
                return False
            string=str(value)
        elif self.GetValue('Type') == 'int':
            try:
                string=str(int(string))
            except ValueError:
                return False
        self['Value']=string
        return True
    def Value(self,forDisplay=False,resolveVariable=True):
        value=self.GetValue('Value')
        type=self.GetValue('Type')
        if value is None and type == 'string':
            value = ''
        if resolveVariable and (len(value)>0) and (value[0]=='='):
            import SignalIntegrity.App.Project
            if value[1:] in SignalIntegrity.App.Project['Variables'].Names():
                value=SignalIntegrity.App.Project['Variables'].VariableByName(value[1:]).Value(forDisplay,False)
        if type=='file':
            value=('/'.join(str(value).split('\\')))
        if forDisplay and (type=='float'):
            value = str(ToSI(float(value),self.GetValue('Units')))
        return value
    def NetListLine(self):
        value=str(self.GetValue('Value'))
        if (self['Type'] == 'float'):
            try:
                value = str(ToSI(float(value),self.GetValue('Unit'),letterPrefixes=False))
            except ValueError:
                value = ''
        elif self['Type'] == 'int':
            try:
                value = str(int(value))
            except ValueError:
                value = ''
        elif self['Type'] == 'file':
            value=('/'.join(str(os.path.abspath(value.replace('"',''))).split('\\')))
            if ' ' in value:
                value="'"+value+"'"
        elif self['Type'] == 'string':
            if ' ' in value:
                value="'"+value+"'"
        noCacheString = '' if self['InCache']  else ' nocache'
        if value != '':
            return '$'+self['Name']+'$ '+ value + noCacheString
        else:
            return '$'+self['Name']+'$ '+ 'None' + noCacheString
    def DisplayString(self,displayVariable=True,resolveVariable=True,visible=True):
        result=''
        if visible or self.GetValue('Visible'):
            if displayVariable and (self.GetValue('Name') != None) and (self.GetValue('Name') != 'None'):
                result=result+self.GetValue('Name')
            value=self.GetValue('Value')
            type=self.GetValue('Type')
            if value is None and type == 'string':
                value=''
            prefix,suffix='',''
            if (len(value)>0) and (value[0]=='='):
                if resolveVariable and displayVariable:
                    result=result+value+' '
                    import SignalIntegrity.App.Project
                    if value[1:] in SignalIntegrity.App.Project['Variables'].Names():
                        value = SignalIntegrity.App.Project['Variables'].VariableByName(value[1:]).DisplayString(False,False)
                        if (len(value)>0) and (value[0]=='='):
                            value=value[1:]
                        result=result+'('+value+')'
                        return result
            elif displayVariable:
                result=result+' '
            if (len(value)>0) and (value[0]=='='):
                value=value[1:]
                prefix,suffix='(',')'
                result=result+' ('+value+')'
                return result
            elif type == 'file':
                value=('/'.join(str(self.GetValue('Value')).split('\\'))).split('/')[-1]
            elif type == 'float':
                import SignalIntegrity.App.Project
                try:
                    value = str(ToSI(float(self.GetValue('Value')),self.GetValue('Units'),round=SignalIntegrity.App.Preferences['Appearance.RoundDisplayedValues']))
                except ValueError:
                    value = 'Invalid'
            if not value == None:
                result=result+prefix+value+suffix
        return result

class VariablesConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'Variables')
        self.Add(XMLProperty('Items',[VariableConfiguration() for _ in range(0)],'array',arrayType=VariableConfiguration()))
    def NetListLines(self):
        return ['var '+variable.NetListLine() for variable in self['Items']]
    def Names(self):
        return [variable['Name'] for variable in self['Items']]
    def VariableByName(self,name):
        return self['Items'][self.Names().index(name)]
    def OutputXML(self,indent):
        if len(self['Items']) > 0:
            return XMLConfiguration.OutputXML(self, indent)
        else:
            return []
    def DisplayStrings(self,displayVariable=True,resolveVariable=True,visible=True):
        return [displayString for _,displayString in self.DisplayItems(displayVariable,resolveVariable,visible)]
    def DisplayItems(self,displayVariable=True,resolveVariable=True,visible=True):
        """(variable,display string) for each variable that displays"""
        import SignalIntegrity.App.Project
        textLimit = SignalIntegrity.App.Preferences['Appearance.LimitText']
        result=[]
        for variable in self['Items']:
            displayString=variable.DisplayString(displayVariable,resolveVariable,visible)
            if displayString != '':
                if len(displayString) > textLimit:
                    displayString = displayString[:textLimit]+'...'
                result.append((variable,displayString))
        return result
    def Dictionary(self,variableList=None):
        if variableList == None:
            variableList=self['Items']
        args={}
        for variable in variableList:
            name=variable['Name']
            value=variable.Value()
            if variable['Type'] == 'file':
                value=os.path.abspath(value).replace('\\','/')
            args[name]=value
        return args

class EquationLineConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'EquationLine')
        self.Add(XMLPropertyDefaultString('Line',''))

class EquationsConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'Equations')
        self.Add(XMLPropertyDefaultBool('AutoDebug',True))
        self.Add(XMLPropertyDefaultBool('Valid',False,write=False))
        self.Add(XMLProperty('Lines',[EquationLineConfiguration() for _ in range(0)],'array',arrayType=EquationLineConfiguration()))
    def GetTextString(self):
        try:
            lines=[ppline['Line'] for ppline in self['Lines']]
            goodlines=[]
            for line in lines:
                if not line is None:
                    goodlines.append(line)
                else:
                    goodlines.append('') #None corresponds to newline
            textstr='\n'.join(goodlines)
        except:
            textstr=''
        return textstr
    def PutTextString(self,textstr):
        lines=textstr.split('\n')
        lines=[str(line) for line in lines]
        # remove trailing blank lines (text widgets always append a newline at the end,
        # which would otherwise cause the equations to grow a blank line on each edit)
        while len(lines) > 0 and lines[-1].strip() == '':
            lines=lines[:-1]
        pplines=[EquationLineConfiguration() for line in lines]
        for l in range(len(lines)):
            pplines[l]['Line']=lines[l]
        self['Lines']=pplines

class PictureLineConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'PictureLine')
        self.Add(XMLPropertyDefaultString('Line',''))

class PictureConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'Picture')
        self.Add(XMLProperty('Lines',[PictureLineConfiguration() for _ in range(0)],'array',arrayType=PictureLineConfiguration()))
    def GetPicture(self):
        from SignalIntegrity.App.Picture import PictureDialog
        pil_image = PictureDialog.uudecode_to_photoimage_from_text('\n'.join(self.GetTextString()))
        return pil_image
    def GetTextString(self):
        try:
            lines=[ppline['Line'] for ppline in self['Lines']]
            goodlines=[]
            for line in lines:
                if not line is None:
                    goodlines.append(line)
            textstr='\n'.join(goodlines)
        except:
            textstr=''
        return textstr
    def PutLines(self,lines):
        pplines=[PictureLineConfiguration() for line in lines]
        for l in range(len(lines)):
            pplines[l]['Line']=lines[l].strip()
        self['Lines']=pplines
    def OutputXML(self,indent):
        if len(self['Lines']) > 0:
            return XMLConfiguration.OutputXML(self, indent)
        else:
            return []

class ProjectPropertiesConfiguration(XMLConfiguration):
    def __init__(self):
        XMLConfiguration.__init__(self,'ProjectProperties')
        self.Add(XMLPropertyDefaultBool('ReadOnly',False))
    def OutputXML(self,indent):
        # written only when read-only, so ordinary projects stay identical to files written before this existed
        if not self.dict['ReadOnly'].value:
            return []
        return XMLConfiguration.OutputXML(self,indent)
class SchematicPageConfiguration(XMLConfiguration):
    def __init__(self):
        super().__init__('Page')
        self.Add(XMLPropertyDefaultString('Name','Page'))
        self.SubDir(DrawingConfiguration())
        from SignalIntegrity.App.Wire import WireList
        self['Drawing.Schematic'].dict['Wires']=WireList()

class SavedResultsProperty(XMLPropertyDefaultString):
    def __init__(self):
        super().__init__('SavedResults','',writeDefault=False)

    def OutputXML(self,indent):
        if not self.value:
            return []
        return (indent+self.value).split('\n')

    def InitFromXML(self,element):
        if not len(element):
            if element.text and element.text.strip():
                logging.getLogger('SignalIntegrity.App.ResultPersistence').warning(
                    'Discarding unsupported saved results format')
            self.dict['value']=''
        else:
            from SignalIntegrity.App.ResultPersistence import FormatResultsXML
            self.dict['value']=FormatResultsXML(element)
        return self.UpdateValue()

class ProjectConfiguration(XMLConfiguration):
    def __init__(self):
        super().__init__('Project')
        self.resultsSessionId=uuid.uuid4().hex
        self.Add(XMLPropertyDefaultString('Name','Main'))
        self.SubDir(DrawingConfiguration())
        from SignalIntegrity.App.Wire import WireList
        self['Drawing.Schematic'].dict['Wires']=WireList()
        self.Add(XMLPropertyDefaultString('FirstPageName','Main',writeDefault=False))
        self.Add(XMLProperty('Pages',[],'array',arrayType=SchematicPageConfiguration()))
        self.Add(XMLPropertyDefaultInt('Selected',0))
        self.Add(XMLPropertyDefaultBool('GeometryIncludesTabs',False,writeDefault=False))
        self.Add(SavedResultsProperty())
        self.SubDir(CalculationProperties())
        self.SubDir(PostProcessingConfiguration())
        self.SubDir(VariablesConfiguration())
        self.SubDir(EquationsConfiguration())
        self.SubDir(PictureConfiguration())

    def InitFromXML(self,element):
        self.resultsSessionId=uuid.uuid4().hex
        return super().InitFromXML(element)

class ProjectFile(ProjectFileBase):
    projectFields=('Drawing','FirstPageName','Pages','GeometryIncludesTabs','SavedResults',
                   'CalculationProperties','PostProcessing','Variables','Equations','Picture')

    def __init__(self):
        ProjectFileBase.__init__(self,'si')
        self.SubDir(ProjectPropertiesConfiguration())
        self.SubDir(DrawingConfiguration())
        self.Add(XMLPropertyDefaultString('FirstPageName','Main',writeDefault=False))
        self.Add(XMLProperty('Pages',[],'array',arrayType=SchematicPageConfiguration()))
        self.Add(XMLPropertyDefaultBool('GeometryIncludesTabs',False,writeDefault=False))
        self.Add(SavedResultsProperty())
        self.activePage=0
        self.SubDir(CalculationProperties())
        self.SubDir(PostProcessingConfiguration())
        self.SubDir(VariablesConfiguration())
        self.SubDir(EquationsConfiguration())
        self.SubDir(PictureConfiguration())
        self.Add(XMLProperty('Projects',[ProjectConfiguration() for _ in range(0)],'array',arrayType=ProjectConfiguration()))
        self.Add(XMLPropertyDefaultInt('Selected',0))
        self.Add(XMLPropertyDefaultString('FileName',write=False))
        # for backwards compatibility with projects with global eye diagram configurations, allow for these projects to be
        # read properly - the eye diagram configuration will then be assigned to each device, and when the project file is
        # saved, the global eye diagram configuration will be removed
        self.SubDir(copy.deepcopy(_DevicePreferences()['EyeDiagram']),makeOnRead=True)
        # end of backward compatibility to be removed some day
        from SignalIntegrity.App.Wire import WireList
        self['Drawing.Schematic'].dict['Wires']=WireList()
        self._createInitialProject()

    def _createInitialProject(self):
        project=ProjectConfiguration()
        for field in self.projectFields:
            project.dict[field]=self.dict[field]
        self['Projects']=[project]
        self['Selected']=0

    def New(self):
        self.__init__()
        return self

    def _captureProject(self):
        project=self['Projects'][self['Selected']]
        for field in self.projectFields:
            project.dict[field]=self.dict[field]
        project['Selected']=self.activePage

    def _bindProject(self,index):
        project=self['Projects'][index]
        self['Selected']=index
        for field in self.projectFields:
            self.dict[field]=project.dict[field]
        self.activePage=max(0,min(project['Selected'] or 0,len(project['Pages'])))
        for name in ('variablesDefinition','equationsDefinition'):
            self.__dict__.pop(name,None)

    def SelectProject(self,index):
        """Select a project by zero-based index, retaining its current page."""
        if not isinstance(index,int) or index < 0 or index >= len(self['Projects']):
            raise IndexError('project index out of range')
        self._captureProject()
        self._bindProject(index)
        return self

    def AddProject(self,name=None,source=None,sourceIndex=None):
        """Append a blank project or a deep copy from a ProjectFile; return its index."""
        if source is None:
            project=ProjectConfiguration()
        else:
            if not isinstance(source,ProjectFile):
                raise TypeError('source must be a ProjectFile')
            source._captureProject()
            index=source['Selected'] if sourceIndex is None else sourceIndex
            if not isinstance(index,int) or index < 0 or index >= len(source['Projects']):
                raise IndexError('source project index out of range')
            project=copy.deepcopy(source['Projects'][index])
            project.resultsSessionId=uuid.uuid4().hex
        if name is not None:
            project['Name']=name
        self['Projects'].append(project)
        return len(self['Projects'])-1

    def ImportProject(self,source,sourceIndex=None,name=None):
        """Append an independent copy of a project from another ProjectFile."""
        return self.AddProject(name=name,source=source,sourceIndex=sourceIndex)

    def ExtractProject(self,index):
        """Return an independent ProjectFile containing only the indexed project."""
        if not isinstance(index,int) or index < 0 or index >= len(self['Projects']):
            raise IndexError('project index out of range')
        self._captureProject()
        extracted=copy.deepcopy(self)
        extracted['Projects']=[extracted['Projects'][index]]
        extracted._bindProject(0)
        return extracted

    def DeleteProject(self,index):
        """Delete a project, selecting a surviving project if necessary."""
        if not isinstance(index,int) or index < 0 or index >= len(self['Projects']):
            raise IndexError('project index out of range')
        if len(self['Projects']) == 1:
            raise ValueError('cannot delete the last project')
        self._captureProject()
        selected=self['Selected']
        del self['Projects'][index]
        self._bindProject(min(selected-(index < selected),len(self['Projects'])-1))
        return self

    def PageDrawings(self):
        return [self.dict['Drawing']]+[page['Drawing'] for page in self['Pages']]

    def PageNames(self):
        return [self['FirstPageName']]+[page['Name'] for page in self['Pages']]

    def MovePage(self,source,destination):
        order=list(range(len(self['Pages'])+1))
        order.insert(destination,order.pop(source))
        names=self.PageNames()
        drawings=self.PageDrawings()
        pages=[]
        for index in order[1:]:
            page=self['Pages'][index-1] if index else SchematicPageConfiguration()
            page['Name']=names[index]
            page.dict['Drawing']=drawings[index]
            pages.append(page)
        self.dict['Drawing']=drawings[order[0]]
        self['FirstPageName']=names[order[0]]
        self['Pages']=pages
        self.activePage=order.index(self.activePage)

    def DrawingPath(self,path):
        key,_,suffix=path.partition('.')
        if key == 'Drawing' and self.activePage:
            return self['Pages'][self.activePage-1]['Drawing'],suffix
        return None,suffix

    def GetValue(self,path):
        drawing,suffix=self.DrawingPath(path)
        return super().GetValue(path) if drawing is None else drawing.GetValue(suffix)

    def GetPropertyValue(self,path):
        drawing,suffix=self.DrawingPath(path)
        return super().GetPropertyValue(path) if drawing is None else drawing.GetPropertyValue(suffix)

    def SetValue(self,path,value):
        drawing,suffix=self.DrawingPath(path)
        return super().SetValue(path,value) if drawing is None else drawing.SetValue(suffix,value)

    def LinesToWrite(self):
        self._captureProject()
        snapshot=copy.copy(self)
        snapshot.dict=self.dict.copy()
        if len(self['Projects']) == 1 and self['Projects'][0]['Name'] == 'Main':
            del snapshot.dict['Projects']
            del snapshot.dict['Selected']
        return ProjectFileBase.LinesToWrite(snapshot)

    def ToDictionary(self):
        self._captureProject()
        result=super().ToDictionary()
        if len(self['Projects']) == 1 and self['Projects'][0]['Name'] == 'Main':
            del result['Projects']
            del result['Selected']
        return result

    def FromText(self,text):
        import xml.etree.ElementTree as ET
        root=ET.fromstring(''.join(text))
        candidate=ProjectFile()
        ProjectFileBase.Parse(candidate,root)
        candidate['FileName']=self['FileName']
        projectsElement=root.find('Projects')
        if projectsElement is None:
            candidate._captureProject()
            candidate.activePage=min(self.activePage,len(candidate['Pages']))
        else:
            elements=list(projectsElement)
            projects=candidate['Projects']
            if not elements or len(elements) != len(projects):
                raise ValueError('invalid project list')
            for project,element in zip(projects,elements):
                if element.find('Drawing') is None:
                    pages=project['Pages']
                    if not pages:
                        raise ValueError('legacy project has no pages')
                    project.dict['Drawing']=pages[0].dict['Drawing']
                    project['FirstPageName']=pages[0]['Name']
                    project['Pages']=pages[1:]
                    for field in ('Variables','Equations','Picture','GeometryIncludesTabs'):
                        if element.find(field) is None:
                            project.dict[field]=copy.deepcopy(candidate.dict[field])
            index=candidate['Selected']
            if not isinstance(index,int) or index < 0 or index >= len(projects):
                raise ValueError('invalid selected project')
            if elements[index].find('SavedResults') is None:
                projects[index].dict['SavedResults']=candidate.dict['SavedResults']
            candidate._bindProject(index)
        candidate._inferFileTypes()
        candidate.SetChanged(True)
        self.__dict__.update(candidate.__dict__)
        return self

    def Read(self,filename=None):
        if not filename is None:
            ProjectFileBase.Read(self, filename)
            base,ext=os.path.splitext(filename)
            self['FileName']=filename if ext == '.si' else base+'.si'
        return self

    def Select(self,subProjectName):
        """Select a named project, or return None if it does not exist."""
        if subProjectName in (None,'','None'):
            return self
        for index,project in enumerate(self['Projects']):
            if project['Name'] == subProjectName:
                return self.SelectProject(index)
        return None

    def _inferFileTypes(self):
        from SignalIntegrity.App.PartProperty import PartPropertyFileType,PartPropertySubprojectName
        for project in self['Projects']:
            drawings=[project['Drawing']]+[page['Drawing'] for page in project['Pages']]
            for drawing in drawings:
                for device in drawing['Schematic.Devices']:
                    file=device.Property('file')
                    if file is None:
                        continue
                    if device.Property('filetype') is None:
                        value=file['Value']
                        kind='SelectedProjectFile' if isinstance(value,str) and value.lower().endswith('.si') else 'SParameterFile'
                        prop=PartPropertyFileType(kind)
                        prop['InProjectFile']=False
                        device['PartProperties'].append(prop)
                    if device.Property('subproject') is None:
                        prop=PartPropertySubprojectName()
                        prop['InProjectFile']=False
                        device['PartProperties'].append(prop)

    def SnapshotLines(self,app):
        """Capture the live circuit pages and all independent projects for history."""
        if app is not None:
            self.Write(app)
        return self.LinesToWrite()

    def WriteTab(self,app,index,filename):
        """Export one complete project, rebasing file references to the destination."""
        if not isinstance(index,int) or index < 0 or index >= len(self['Projects']):
            raise IndexError('project index out of range')
        if app is not None:
            self.Write(app)
        project=self.ExtractProject(index)
        sourceName=self['FileName']
        if app is not None and getattr(app,'fileparts',None) is not None:
            sourceDirectory=app.fileparts.AbsoluteFilePath()
            appName=app.fileparts.FullFilePathExtension()
            if appName:
                sourceName=appName
        else:
            sourceDirectory=os.path.dirname(os.path.abspath(sourceName)) if sourceName not in (None,'','None') else os.getcwd()
        sourcePath=None
        if sourceName not in (None,'','None'):
            sourcePath=os.path.abspath(sourceName)
            if os.path.splitext(sourcePath)[1].lower() != '.si':
                sourcePath=os.path.splitext(sourcePath)[0]+'.si'
        destinationDirectory=os.path.dirname(os.path.abspath(filename))

        def rebase(path):
            if not isinstance(path,str) or path in ('','None') or path.startswith('=') or os.path.isabs(path):
                return path
            absolute=os.path.normpath(os.path.join(sourceDirectory,path))
            try:
                return os.path.relpath(absolute,destinationDirectory).replace('\\','/')
            except ValueError:
                return absolute.replace('\\','/')

        def rebaseVariables(variables):
            for variable in variables:
                if variable['Type'] == 'file':
                    variable['Value']=rebase(variable['Value'])

        from SignalIntegrity.App.Device import DeviceFromProject
        rebaseVariables(project['Variables.Items'])
        for drawing in project.PageDrawings():
            for device in drawing['Schematic.Devices']:
                filetype=device.Property('filetype')
                if filetype is not None and filetype['Value'] == 'TabInCurrent':
                    if sourcePath is None or not os.path.isfile(sourcePath):
                        raise ValueError('cannot export a current-tab reference without a saved source file')
                    destinationPath=os.path.splitext(os.path.abspath(filename))[0]+'.si'
                    if os.path.normcase(sourcePath) == os.path.normcase(destinationPath):
                        raise ValueError('cannot overwrite the source of a current-tab reference')
                    file=device.Property('file')
                    if file is None:
                        raise ValueError('current-tab reference has no file property')
                    filetype['Value']='ProjectFile'
                    filetype['InProjectFile']=True
                    file['Value']=sourcePath.replace('\\','/')
                live=DeviceFromProject(device).result
                for prop in live.propertiesList:
                    if prop['Type'] == 'file':
                        stored=device.Property(prop['Keyword'])
                        if stored is not None:
                            stored['Value']=rebase(stored['Value'])
                rebaseVariables(device['Variables.Items'])
        ProjectFileBase.Write(project,filename)
        return project

    def Write(self,app,filename=None):
        if app is not None:
            for drawing,(schematic,_) in zip(self.PageDrawings(),app.Drawing.schematic.CircuitPages()):
                self.WritePageDevices(drawing,schematic.deviceList)
        if filename is not None:
            ProjectFileBase.Write(self,filename)
            base,ext=os.path.splitext(filename)
            self['FileName']=filename if ext == '.si' else base+'.si'
        return self

    @staticmethod
    def WritePageDevices(drawing,devices):
        drawing['Schematic.Devices']=[DeviceConfiguration() for _ in devices]
        for deviceProject,device in zip(drawing['Schematic.Devices'],devices):
            if not device.configuration is None:
                if isinstance(device.configuration,list):
                    for config in device.configuration:
                        deviceProject.SubDir(config)
                else:
                    deviceProject.SubDir(device.configuration)
            deviceProject['ClassName']=device.__class__.__name__
            partPictureProject=deviceProject['PartPicture']
            partPicture=device.partPicture
            partPictureProject['Index']=partPicture.partPictureSelected
            partPictureProject['ClassName']=partPicture.partPictureClassList[partPicture.partPictureSelected]
            partPictureProject['Origin']=partPicture.current.origin
            partPictureProject['Orientation']=partPicture.current.orientation
            partPictureProject['MirroredVertically']=partPicture.current.mirroredVertically
            partPictureProject['MirroredHorizontally']=partPicture.current.mirroredHorizontally
            deviceProject['PartProperties']=device.propertiesList
            deviceProject['Variables']['Items']=device.variablesList
            deviceNetListProject=deviceProject['DeviceNetList']
            deviceNetList=device.netlist
            for n in deviceNetList.dict:
                deviceNetListProject[n]=deviceNetList[n]
    @staticmethod
    def EvaluateSafely(equations,sendargs,returnargs):
        # proposed solution Sam McD-S:
        # _globals = {**sendargs, **returnargs} # We will pass this as the globals namespace used in the exec function
        # exec(equations, _globals) # Since __builtins__ isn't defined, the equation will be run with __builtins__ from this process
        # return {key:_globals[key] for key in returnargs.keys()}
        #
        # I ran into what might have been the problem that he was seeing, and I did verify that his code works, but before doing that
        # I was able to fix the problem by simply using a raw string.
        namespace=globals().copy()
        namespace.update(sendargs)
        namespace.update(returnargs)
        exec(equations,namespace)
        return {key:namespace.get(key) for key in returnargs}

    def EvaluateEquations(self,equations=None,force=False):
        if (equations != None) or (self['Equations.Lines'] != []):
            variablesDefinition=[(variable['Name'],variable['Value']) for variable in self['Variables.Items']]
            equationsDefinition=self['Equations'].GetTextString() if equations == None else equations
            try:
                calculate = force or (variablesDefinition != self.variablesDefinition) or (equationsDefinition != self.equationsDefinition)
            except:
                calculate=True
            if calculate:
                self['Equations.Valid']=True
                self.variablesDefinition = variablesDefinition
                self.equationsDefinition = equationsDefinition
                self['Equations.Valid']=False
                sendargs={}; returnargs={}
                try:
                    # Build the send/return argument sets and evaluate.  Coercing a variable
                    # to its declared type can fail (e.g. an unresolved or self-referential
                    # equation), so this is kept inside the try: such an error marks the
                    # equations invalid and is returned rather than raised, so it never
                    # aborts the schematic render (and therefore opening the project).
                    for variable in self['Variables.Items']:
                        if variable['ReadOnly']:
                            returnargs[variable['Name']]=None
                        if not variable['ReadOnly']:
                            if variable['Type'] in ['file','string','enum']:
                                sendargs[variable['Name']]=str(variable.Value())
                            elif variable['Type'] == 'float':
                                sendargs[variable['Name']]=float(variable.Value())
                            elif variable['Type'] == 'int':
                                sendargs[variable['Name']]=int(variable.Value())
                    if equations == None:
                        equations=self['Equations'].GetTextString()
                    returnargs=self.EvaluateSafely(equations,sendargs,returnargs)
                except Exception as e:
                    # print(e)
                    return e
                for variable in self['Variables.Items']:
                    if variable['ReadOnly'] and returnargs[variable['Name']] != None:
                        variable['Value']=returnargs[variable['Name']]
                self['Equations.Valid']=True
        else:
            self['Equations.Valid']=True
        return None
