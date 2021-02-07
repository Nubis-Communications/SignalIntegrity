"""
ProjectFileBase.py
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
import xml.etree.ElementTree as et
import os
import sys
import platform
import hashlib
from SignalIntegrity.Lib.Encryption import Encryption

def _InVirtualEnvironment():
    return (getattr(sys,'base_prefix',sys.prefix) != sys.prefix) or hasattr(sys,'real_prefix')

def _VirtualEnvironmentTag():
    # Unique-yet-readable folder name for the active venv so different venvs never share a file.
    if not _InVirtualEnvironment():
        return None
    prefix=os.path.abspath(sys.prefix)
    name=os.path.basename(prefix.rstrip('/\\')) or 'venv'
    return name+'_'+hashlib.sha256(prefix.encode('utf-8')).hexdigest()[:8]

def _UserTag():
    # Linux home directories already separate users; only Windows needs an explicit per-user folder.
    if platform.system() == 'Linux':
        return None
    user=None
    try:
        import getpass
        user=getpass.getuser()
    except Exception:
        user=os.environ.get('USERNAME') or os.environ.get('USER')
    if not user:
        return None
    return ''.join(c if (c.isalnum() or c in ('-','_','.')) else '_' for c in user)

def ResolvePreferencesPath(baseWindows,baseLinux,envVar,fileName='preferences.xml'):
    """Resolve the preferences file path: env override wins, else base dir + per-user (Windows)
    + per-venv subfolders. Ensures the parent directory exists."""
    override=os.environ.get(envVar)
    if override:
        path=override
    else:
        directory=os.path.expanduser(baseLinux) if platform.system() == 'Linux' else baseWindows
        userTag=_UserTag()
        if userTag is not None:
            directory=directory+'/'+userTag
        venvTag=_VirtualEnvironmentTag()
        if venvTag is not None:
            directory=directory+'/'+venvTag
        path=directory+'/'+fileName
    try:
        parent=os.path.dirname(path)
        if parent:
            os.makedirs(parent,exist_ok=True)
    except OSError:
        pass
    return path

class XMLProperty(object):
    def __init__(self,propertyName,propertyValue=None,propertyType=None,write=True,arrayType=None,writeDefault=True):
        self.dict={}
        if not propertyValue == None:
            if propertyType == None:
                self.Default(propertyName,propertyValue,'string',write,arrayType,writeDefault)
            else:
                self.Default(propertyName,propertyValue,propertyType,write,arrayType,writeDefault)
    def Default(self,propertyName,propertyValue,propertyType,write,arrayType,writeDefault):
        self.dict['default']=propertyValue
        self.dict['name']=propertyName
        self.dict['type']=propertyType
        self.dict['value']=propertyValue
        self.dict['arrayType']=arrayType
        self.dict['write']=write
        self.dict['writeDefault']=writeDefault
        self.UpdateValue()

    def Changed(self,changed):
        return self.changed or changed

    def SetChanged(self,changed=True):
        self.changed=changed
        return self

    def OutputXML(self,indent):
        lines=[]
        if 'write' in self.dict:
            if not self.dict['write']:
                return lines
        if 'writeDefault' in self.dict and 'value' in self.dict and 'default' in self.dict:
            if not self.dict['writeDefault']:
                if self.dict['value'] == self.dict['default']:
                    return lines
        if 'type' in self.dict:
            elementPropertyType = self.dict['type']
        else:
            elementPropertyType in ['string','file']
        if 'value' in self.dict:
            elementPropertyValue = self.dict['value']
        else:
            elementPropertyValue = None
        if isinstance(elementPropertyValue,list):
            if len(elementPropertyValue) > 0:
                lines=lines+[indent+'<'+self.dict['name']+'>']
                for item in elementPropertyValue:
                    lines=lines+item.OutputXML(indent+ProjectFileBase.indent)
                lines=lines+[indent+'</'+self.dict['name']+'>']
        else:
            try:
                lines=[indent+'<'+self.dict['name']+'>'+str(et._escape_attrib(elementPropertyValue))+'</'+self.dict['name']+'>']
            except Exception as e:
                lines=[indent+'<'+self.dict['name']+'>'+'</'+self.dict['name']+'>']
        return lines

    def InitFromXML(self,element):
        try:
            if 'type' in self.dict and self.dict['type']=='array':
                self.dict['value']=[]
                for child in element:
                    import copy
                    self.dict['value'].append(copy.deepcopy(self.dict['arrayType']).InitFromXML(child))
            else:
                self.dict['value'] = element.text
            return self.UpdateValue()
        except:
            return self
    def UpdateValue(self):
        if not 'value' in self.dict:
            self.value = None
        elif 'type' in self.dict:
            elementPropertyType = self.dict['type']
            elementPropertyValue = self.dict['value']
            isstring = (elementPropertyType in ['string','file'])
            if elementPropertyValue == None or ((elementPropertyType not in ['string','file']) and (elementPropertyValue == 'None')):
                self.value = None
                return self
            if elementPropertyType == 'int':
                self.value = int(float(elementPropertyValue))
            elif elementPropertyType == 'float':
                self.value = float(elementPropertyValue)
            elif elementPropertyType in ['string','file']:
                self.value = str(elementPropertyValue)
            elif elementPropertyType == 'coord':
                self.value = eval(elementPropertyValue)
            elif elementPropertyType == 'bool':
                if isinstance(elementPropertyValue,str):
                    elementPropertyValue = elementPropertyValue == 'True'
                self.value = bool(elementPropertyValue)
            else:
                self.value = elementPropertyValue
        return self
    def Print(self):
        for item in self.dict:
            print(self.dict[item])
    def PrintFullInformation(self,prefix):
        if 'type' in self.dict:
            propertyType=self.dict['type']
        else:
            propertyType='string'

        if propertyType is None:
            propertyType='None'

        if 'value' in self.dict:
            propertyValue=self.dict['value']
        else:
            propertyValue='None'

        if propertyValue is None:
            propertyValue = 'None'

        if isinstance(propertyValue,list):
            for i in range(len(propertyValue)):
                propertyValue[i].PrintFullInformation(prefix+'['+str(i)+']')
        else:
            print(prefix + ' <' + propertyType + '> = ' + propertyValue)

    def GetPropertyValue(self,path):
        if path in self.dict:
            return self.dict[path]
        else:
            return self
    def GetValue(self,path=None):
        if hasattr(self,'configurationField'):
            return self.configurationField.Value()
        if isinstance(self.GetPropertyValue('value'),list):
            return self.GetPropertyValue('value')
        else:
            return self.value

    def SetValue(self,path,value):
        if hasattr(self,'configurationField'):
            return self.configurationField.Assign(value)
        if isinstance(value, list):
            self.dict['value']=value
        else:
            self.dict['value']=str(value)
            self.UpdateValue()
        self.changed=True

    def __getitem__(self,path):
        return self.GetValue(path)

    def __setitem__(self,path,value):
        return self.SetValue(path,value)

    def ToDictionary(self):
        result = self['Value']
        if self.dict['type'] == 'coord':
            result = [result[0],result[1]]
        elif self.dict['type'] == 'float':
            if not result is None:
                result = float('{:0.8e}'.format(result))
        if self.dict['type'] == 'array':
            return {i:result[i].ToDictionary() for i in range(len(result))}
        else:
            return result

class XMLPropertyDefault(XMLProperty):
    def __init__(self,name,typeString,value=None,write=True,arrayType=None,writeDefault=True):
        if value==None:
            strValue='None'
        else:
            strValue = str(value)
        XMLProperty.__init__(self,name,strValue,typeString,write,arrayType,writeDefault)

class XMLPropertyDefaultFloat(XMLPropertyDefault):
    def __init__(self,name,value=None,write=True,arrayType=None,writeDefault=True):
        XMLPropertyDefault.__init__(self,name,'float',value,write,arrayType,writeDefault)

class XMLPropertyDefaultInt(XMLPropertyDefault):
    def __init__(self,name,value=None,write=True,arrayType=None,writeDefault=True):
        XMLPropertyDefault.__init__(self,name,'int',value,write,arrayType,writeDefault)

class XMLPropertyDefaultString(XMLPropertyDefault):
    def __init__(self,name,value=None,write=True,arrayType=None,writeDefault=True):
        XMLPropertyDefault.__init__(self,name,'string',value,write,arrayType,writeDefault)

class XMLPropertyDefaultFile(XMLPropertyDefault):
    def __init__(self,name,value=None,write=True,arrayType=None,writeDefault=True):
        XMLPropertyDefault.__init__(self,name,'file',value,write,arrayType,writeDefault)

class XMLPropertyDefaultBool(XMLPropertyDefault):
    def __init__(self,name,value=None,write=True,arrayType=None,writeDefault=True):
        XMLPropertyDefault.__init__(self,name,'bool',value,write,arrayType,writeDefault)

class XMLPropertyDefaultArray(XMLPropertyDefault):
    def __init__(self,name,value=None,arrayType=None,writeDefault=True):
        XMLPropertyDefault.__init__(self,name,'array',value,arrayType,writeDefault)

class XMLPropertyDefaultCoord(XMLPropertyDefault):
    def __init__(self,name,value=None,write=True,arrayType=None,writeDefault=True):
        XMLPropertyDefault.__init__(self,name,'coord',value,write,arrayType,writeDefault)

class XMLConfiguration(object):
    def __init__(self,name,write=True):
        self.dict={}
        self.name=name
        self.write=write
        self.makeOnRead={}
    def Add(self,property):
        self.dict[property.dict['name']]=property
        return self
    def SubDir(self,config,makeOnRead=False):
        if not makeOnRead:
            self.dict[config.name]=config
        else:
            self.makeOnRead[config.name]=config
    def InterceptProperty(self,element):
        return False
    def OutputXML(self,indent):
        lines=[]
        if self.write:
            lines=lines+[indent+'<'+self.name+'>']
            for item in [key for key in sorted(self.dict.keys())]:
                lines=lines+self.dict[item].OutputXML(indent+ProjectFileBase.indent)
            lines=lines+[indent+'</'+self.name+'>']
        return lines

    def Changed(self,changed):
        for item in self.dict:
            changed=self.dict[item].Changed(changed)
        return changed

    def SetChanged(self,changed=True):
        for item in self.dict:
            self.dict[item].SetChanged(changed)
        return self

    def InitFromXML(self,element):
        if 'ConfigurationFields' in self.dict:
            self.dict['ConfigurationFields'].entries={}
            self.dict['ConfigurationFields'].SetChanged(False)
        for child in element:
            if child.tag=='ConfigurationFields' and child.tag in self.dict:
                self.dict[child.tag].InitFromXML(child)
                continue
            try:
                name=child.tag
                if name[len(name)-len('Configuration'):]=='Configuration':
                    name=name[:-len('Configuration')]
                if name in self.makeOnRead.keys():
                    self.dict[name]=self.makeOnRead[name]
                self.dict[name].InitFromXML(child)
            except:
                pass
        return self

    def Print(self):
        for item in self.dict:
            print (item)
            self.dict[item].Print()

    def PrintFullInformation(self,prefix):
        for item in self.dict:
            self.dict[item].PrintFullInformation(prefix+'.'+item)

    def GetPropertyValue(self,path):
        if path == '':
            return self
        pathList=path.split('.')
        if pathList[0] in self.dict:
            return self.dict[pathList[0]].GetPropertyValue('.'.join(pathList[1:]))
        else:
            return None

    def GetValue(self,path):
        if path == '':
            return self
        pathList=path.split('.')
        if pathList[0] in self.dict:
            return self.dict[pathList[0]].GetValue('.'.join(pathList[1:]))
        else:
            return None

    def SetValue(self,path,value):
        if path == '':
            return self
        pathList=path.split('.')
        if pathList[0] in self.dict:
            return self.dict[pathList[0]].SetValue('.'.join(pathList[1:]),value)
        else:
            return None

    def __getitem__(self,path):
        return self.GetValue(path)

    def __setitem__(self,path,value):
        return self.SetValue(path,value)

    def ToDictionary(self):
        return {key:self.dict[key].ToDictionary() for key in self.dict
                if not getattr(self.dict[key],'presentationOnly',False)}

class ProjectFileBase(object):
    indent='\t'
    def __init__(self,ext='xml'):
        self.dict={}
        self.ext=ext.strip('.')
        self.makeOnRead={}
        self.baseName='Project'

    def Add(self,property):
        self.dict[property.dict['name']]=property
        return self

    def SubDir(self,config,makeOnRead=False):
        if not makeOnRead:
            self.dict[config.name]=config
        else:
            self.makeOnRead[config.name]=config

    def OutputXML(self):
        lines=[]
        lines=lines+[f'<{self.baseName}>']
        for item in [key for key in sorted(self.dict.keys())]:
            lines=lines+self.dict[item].OutputXML(self.indent)
        lines=lines+[f'</{self.baseName}>']
        for line in lines:
            print(line)
        return self

    def Changed(self):
        changed=False
        for item in self.dict:
            changed=self.dict[item].Changed(changed)
        return changed

    def SetChanged(self,changed=True):
        for item in self.dict:
            self.dict[item].SetChanged(changed)
        return self

    def LinesToWrite(self):
        lines=[]
        lines=lines+[f'<{self.baseName}>']
        for item in [key for key in sorted(self.dict.keys())]:
            lines=lines+self.dict[item].OutputXML(self.indent)
        lines=lines+[f'</{self.baseName}>']
        lines=["%s\n" % l for l in lines]
        return lines

    def LinesInFile(self,filename):
        filenamebase,ext=os.path.splitext(filename)
        if ext != '.'+self.ext:
            filename=filenamebase+'.'+self.ext
        lines=Encryption().ReadEncryptedLines(filename,split=True)
        return lines

    def CheckFileChanged(self,filename):
        try:
            linesInFile=self.LinesInFile(filename)
            linesInProject=self.LinesToWrite()
            if len(linesInProject)!=len(linesInFile):
                return True
            # this mess is for the geometry, which also contains the location on the screen which
            # should not be compared
            for (lineInProject,lineInFile) in zip(linesInProject,linesInFile):
                if ('<Geometry>' in lineInProject)\
                    and ('</Geometry>' in lineInProject)\
                    and ('<Geometry>' in lineInFile)\
                    and ('</Geometry>' in lineInFile):
                    GeometryInProject=lineInProject.strip().replace('<Geometry>','').replace('</Geometry>','')
                    GeometryInFile=lineInFile.strip().replace('<Geometry>','').replace('</Geometry>','')
                    if '+' in GeometryInProject and '+' in GeometryInFile:
                        DimInProject=GeometryInProject.split('+')[0]
                        DimInFile=GeometryInFile.split('+')[0]
                        if DimInProject != DimInFile:
                            return True
                    elif GeometryInProject != GeometryInFile:
                        return True
                elif lineInProject != lineInFile:
                    return True
            return False
        except:
            return True


    def Write(self,filename):
        filenamebase,ext=os.path.splitext(filename)
        if ext != '.'+self.ext:
            filename=filenamebase+'.'+self.ext
        Encryption().WriteEncryptedLines(filename,self.LinesToWrite())
        return self

    def FromText(self,text):
        xmlstring=''.join(text)
        tree=et.ElementTree(et.fromstring(xmlstring))
        root=tree.getroot()
        self.Parse(root)
        self.SetChanged(True)
        return self

    def Read(self,filename):
        filenamebase,ext=os.path.splitext(filename)
        if ext != '.'+self.ext:
            filename=filenamebase+'.'+self.ext
        text=Encryption().ReadEncryptedLines(filename,split=False)
        self.FromText(text)
        return self

    def Parse(self,element):
        for child in element:
            try:
                name=child.tag
                if name[len(name)-len('Configuration'):]=='Configuration':
                    name=name[:-len('Configuration')]
                if name in self.makeOnRead.keys():
                    self.dict[name]=self.makeOnRead[name]
                self.dict[name].InitFromXML(child)
            except:
                pass
        return self

    def Print(self):
        for item in self.dict:
            print(item)
            self.dict[item].Print()

    def PrintFullInformation(self):
        for item in self.dict:
            self.dict[item].PrintFullInformation(item)

    def GetPropertyValue(self,path):
        if path == '':
            return self
        pathList=path.split('.')
        if pathList[0] in self.dict:
            return self.dict[pathList[0]].GetPropertyValue('.'.join(pathList[1:])) 
        else:
            return None

    def GetValue(self,path):
        if path == '':
            return self
        pathList=path.split('.')
        if pathList[0] in self.dict:
            return self.dict[pathList[0]].GetValue('.'.join(pathList[1:]))
        else:
            return None

    def SetValue(self,path,value):
        if path == '':
            return self
        pathList=path.split('.')
        if pathList[0] in self.dict:
            return self.dict[pathList[0]].SetValue('.'.join(pathList[1:]),value)
        else:
            return None

    def __getitem__(self,path):
        return self.GetValue(path)

    def __setitem__(self,path,value):
        return self.SetValue(path,value)

    def ToDictionary(self):
        return {key:self.dict[key].ToDictionary() for key in self.dict}