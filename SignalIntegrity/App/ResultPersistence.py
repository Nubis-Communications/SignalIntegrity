"""Data-only serialization of calculation results."""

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

import base64
import ast
import io
import logging
import math
import struct
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

from SignalIntegrity.App.EyeDiagram import EyeDiagram
from SignalIntegrity.App.EyeDiagramConfiguration import EyeDiagramConfiguration
from SignalIntegrity.App.Result import Result
from SignalIntegrity.App.StatisticalNoiseAnalysis import StatisticalNoiseAnalysis
from SignalIntegrity.Lib.FrequencyDomain.FrequencyList import FrequencyList
from SignalIntegrity.Lib.FrequencyDomain.SpectralDensity import SpectralDensity
from SignalIntegrity.Lib.FrequencyDomain.TransferMatrices import TransferMatrices
from SignalIntegrity.Lib.Measurement.Calibration.Calibration import Calibration
from SignalIntegrity.Lib.Measurement.Calibration.ErrorTerms import ErrorTerms
from SignalIntegrity.Lib.SParameters.SParameters import SParameters
from SignalIntegrity.Lib.TimeDomain.Waveform.TimeDescriptor import TimeDescriptor
from SignalIntegrity.Lib.TimeDomain.Waveform.Waveform import Waveform


def _encode(value):
    if isinstance(value,np.generic):
        return _encode(value.item())
    if value is None or isinstance(value,(bool,int,float,str)):
        return value
    if isinstance(value,complex):
        return {'kind':'complex','real':value.real,'imag':value.imag}
    if isinstance(value,np.ndarray):
        if value.dtype.hasobject:
            raise TypeError('Object arrays cannot be saved as results')
        stream=io.BytesIO()
        np.save(stream,value,allow_pickle=False)
        return {'kind':'array','data':base64.b64encode(stream.getvalue()).decode('ascii')}
    if isinstance(value,Image.Image):
        stream=io.BytesIO()
        value.save(stream,format='PNG')
        return {'kind':'image','data':base64.b64encode(stream.getvalue()).decode('ascii')}
    if isinstance(value,FrequencyList):
        return {'kind':'frequencies','data':_encode(list(value)),
                'evenly spaced':value.EvenlySpaced()}
    if isinstance(value,SParameters):
        return {'kind':'sparameters','frequencies':_encode(value.f()),
                'data':_encode([value[n] for n in range(len(value))]),
                'impedance':_encode(value.m_Z0),'header':_encode(value.header),
                'picture':_encode(value.picture)}
    if isinstance(value,TransferMatrices):
        return {'kind':'transfer','frequencies':_encode(value.f),
                'data':_encode(list(value)),'inputs':value.Inputs}
    if isinstance(value,Waveform):
        td=value.td
        return {'kind':'waveform','time':None if td is None else
                [_encode(td.H),_encode(td.K),_encode(td.Fs)],
                'data':_encode(list(value))}
    if isinstance(value,SpectralDensity):
        return {'kind':'spectrum','frequencies':_encode(value.m_f),
                'data':_encode(list(value)),'even':value.Keven}
    if isinstance(value,Calibration):
        if value.ET is None:
            raise ValueError('Calibration error terms have not been calculated')
        return {'kind':'calibration','ports':value.ports,'frequencies':_encode(value.f),
                'terms':_encode([term.ET for term in value.ET])}
    if isinstance(value,EyeDiagram):
        config=''.join(value.config.OutputXML(''))
        return {'kind':'eye','name':value.name,'config':config,
                'external noise':_encode(value.config['JitterNoise.ExternalNoise']),
                'baudrate':_encode(value.baudrate),'waveform':_encode(value.prbswf),
                'sampled':_encode(value.sampledWf),'bitmap':_encode(value.rawBitmap),
                'measurements':_encode(value.measDict),'image':_encode(value.img)}
    if isinstance(value,Result):
        return {'kind':'result','items':_encode(dict(value))}
    if isinstance(value,StatisticalNoiseAnalysis):
        return {'kind':'noise','items':_encode(dict(value))}
    if isinstance(value,dict):
        return {'kind':'dict','items':[[_encode(k),_encode(v)] for k,v in value.items()]}
    if isinstance(value,(list,tuple)):
        return {'kind':'tuple' if isinstance(value,tuple) else 'list',
                'items':[_encode(item) for item in value]}
    raise TypeError('Unsupported result value: '+type(value).__name__)


def _decode(value):
    if not isinstance(value,dict):
        return value
    kind=value['kind']
    if kind == 'complex':
        return complex(value['real'],value['imag'])
    if kind == 'array':
        return np.load(io.BytesIO(base64.b64decode(value['data'],validate=True)),allow_pickle=False)
    if kind == 'image':
        with Image.open(io.BytesIO(base64.b64decode(value['data'],validate=True))) as image:
            return image.copy()
    if kind == 'frequencies':
        frequencies=FrequencyList(_decode(value['data']))
        frequencies.m_EvenlySpaced=value['evenly spaced']
        return frequencies
    if kind == 'dict':
        return {_decode(k):_decode(v) for k,v in value['items']}
    if kind in ('list','tuple'):
        items=[_decode(item) for item in value['items']]
        return tuple(items) if kind == 'tuple' else items
    if kind == 'result':
        items=_decode(value['items'])
        return Result(items['type'],items)
    if kind == 'noise':
        noise=StatisticalNoiseAnalysis.__new__(StatisticalNoiseAnalysis)
        dict.__init__(noise,_decode(value['items']))
        return noise
    if kind == 'sparameters':
        result=SParameters(_decode(value['frequencies']),_decode(value['data']),
                           _decode(value['impedance']),picture=_decode(value['picture']))
        result.header=_decode(value['header'])
        return result
    if kind == 'transfer':
        return TransferMatrices(_decode(value['frequencies']),_decode(value['data']),value['inputs'])
    if kind == 'waveform':
        time=value['time']
        if time is None:
            result=Waveform()
            result.extend(_decode(value['data']))
            return result
        return Waveform(TimeDescriptor(*time),_decode(value['data']))
    if kind == 'spectrum':
        return SpectralDensity(_decode(value['frequencies']),_decode(value['data']),value['even'])
    if kind == 'calibration':
        result=Calibration(value['ports'],_decode(value['frequencies']))
        result.ET=[ErrorTerms(term) for term in _decode(value['terms'])]
        return result
    if kind == 'eye':
        result=EyeDiagram(None,value['name'],headless=True)
        result.config=EyeDiagramConfiguration().InitFromXML(ET.fromstring(value['config']))
        externalNoise=_decode(value['external noise'])
        if externalNoise is not None:
            result.config.SetExternalNoise(externalNoise)
        result.baudrate=_decode(value['baudrate'])
        result.prbswf=_decode(value['waveform'])
        result.sampledWf=_decode(value['sampled'])
        result.rawBitmap=_decode(value['bitmap'])
        result.measDict=_decode(value['measurements'])
        result.img=_decode(value['image'])
        result.annotationBitmap=None
        return result
    raise ValueError('Unknown saved result type: '+str(kind))


_xmlNames={
    'array':'Array','image':'Image','frequencies':'Frequencies',
    'sparameters':'SParameters','transfer':'TransferMatrices','waveform':'Waveform',
    'spectrum':'Spectrum','calibration':'Calibration','eye':'EyeDiagram',
    'result':'Result','noise':'Noise','dict':'Dictionary','list':'List',
    'tuple':'Tuple','complex':'Complex',
}
_xmlKinds={name:kind for kind,name in _xmlNames.items()}


def _xmlText(value):
    if any(not (c in '\t\n\r' or 0x20 <= ord(c) <= 0xd7ff or
                0xe000 <= ord(c) <= 0xfffd or 0x10000 <= ord(c) <= 0x10ffff)
           for c in value):
        raise ValueError('Result text contains a character that cannot be saved in XML')
    return value


def _xmlFields(parent,items):
    for key,value in items:
        if isinstance(key,str):
            field=ET.SubElement(parent,'Field',name=_xmlText(key))
            _xmlValue(field,value)
        else:
            entry=ET.SubElement(parent,'Entry')
            _xmlValue(ET.SubElement(entry,'Key'),key)
            _xmlValue(ET.SubElement(entry,'Value'),value)


def _xmlValue(parent,value):
    if isinstance(value,np.generic):
        value=value.item()
    if parent.tag == 'Field':
        if value is None:
            parent.set('type','None')
            return
        if isinstance(value,(bool,int,float,str)):
            name=('Boolean' if isinstance(value,bool) else
                  'Integer' if isinstance(value,int) else
                  'Float' if isinstance(value,float) else 'String')
            parent.set('type',name)
            parent.text=_xmlText(value) if isinstance(value,str) else repr(value)
            return
        if (isinstance(value,list) and len(value) <= 16 and
                all(isinstance(item,(int,float)) and
                    (not isinstance(item,float) or math.isfinite(item)) for item in value)):
            parent.set('type','Values')
            parent.text=repr(value)
            return
        if isinstance(value,dict) and value.get('kind') in ('list','tuple'):
            packed=_xmlPacked(value['items'])
            if packed is not None:
                parent.set('type',value['kind'].capitalize()+packed[0])
                parent.text=packed[1]
                return
    if value is None:
        ET.SubElement(parent,'None')
    elif isinstance(value,bool):
        ET.SubElement(parent,'Boolean').text=str(value)
    elif isinstance(value,int):
        ET.SubElement(parent,'Integer').text=str(value)
    elif isinstance(value,float):
        ET.SubElement(parent,'Float').text=repr(value)
    elif isinstance(value,str):
        ET.SubElement(parent,'String').text=_xmlText(value)
    elif isinstance(value,list):
        node=ET.SubElement(parent,'Values')
        for item in value:
            _xmlValue(node,item)
    else:
        kind=value['kind']
        node=ET.SubElement(parent,_xmlNames[kind])
        if kind in ('result','noise'):
            _xmlFields(node,value['items']['items'])
        elif kind == 'dict':
            _xmlFields(node,value['items'])
        elif kind in ('list','tuple'):
            items=value['items']
            packed=_xmlPacked(items)
            if packed is not None:
                ET.SubElement(node,packed[0]).text=packed[1]
            else:
                for item in items:
                    _xmlValue(node,item)
        else:
            for key,item in value.items():
                if key == 'kind':
                    continue
                field=ET.SubElement(node,'Field',name=key)
                if kind in ('array','image') and key == 'data':
                    field.set('type','Binary')
                    field.text=item
                else:
                    _xmlValue(field,item)


def _xmlPacked(items):
    if not items:
        return None
    if all(type(item) is float for item in items):
        return 'Floats','['+', '.join(repr(item) for item in items)+']'
    if all(type(item) is int for item in items):
        return 'Integers','['+', '.join(str(item) for item in items)+']'
    if all(isinstance(item,dict) and item.get('kind') == 'complex' for item in items):
        return 'ComplexValues','['+', '.join(
            '('+repr(item['real'])+','+repr(item['imag'])+')' for item in items)+']'
    return None


def _xmlFieldsValue(node):
    items=[]
    for child in node:
        if child.tag == 'Field':
            items.append((child.attrib['name'],_xmlChildValue(child)))
        elif child.tag == 'Entry':
            items.append((_xmlChildValue(child.find('Key')),_xmlChildValue(child.find('Value'))))
        else:
            raise ValueError('Unknown saved result field: '+child.tag)
    return items


def _xmlChildValue(node):
    if node is not None and node.tag == 'Field' and 'type' in node.attrib:
        if len(node):
            raise ValueError('Saved scalar field contains child elements')
        tag=node.attrib['type']
        if tag == 'Values':
            value=ast.literal_eval(node.text or '')
            if not isinstance(value,list) or any(not isinstance(item,(int,float)) for item in value):
                raise ValueError('Invalid saved result values')
            return value
        for kind in ('list','tuple'):
            prefix=kind.capitalize()
            if tag.startswith(prefix):
                return {'kind':kind,'items':_xmlReadPacked(tag[len(prefix):],node.text)}
        scalar=ET.Element(tag)
        scalar.text=node.text
        return _xmlReadValue(scalar)
    if node is None or len(node) != 1:
        raise ValueError('Expected one saved result value')
    return _xmlReadValue(node[0])


def _xmlReadPacked(tag,text):
    text=(text or '').strip()
    if not text.startswith('[') or not text.endswith(']'):
        raise ValueError('Invalid saved result values')
    text=text[1:-1].strip()
    if tag == 'Floats':
        return [float(value) for value in text.split(',')]
    if tag == 'Integers':
        return [int(value) for value in text.split(',')]
    if tag == 'ComplexValues':
        items=[]
        for value in text.split():
            real,imag=value.strip('(),').split(',')
            items.append({'kind':'complex','real':float(real),'imag':float(imag)})
        return items
    raise ValueError('Unknown saved result values: '+tag)


def _xmlReadValue(node):
    tag=node.tag
    if tag == 'None':
        return None
    if tag == 'Boolean':
        if node.text not in ('True','False'):
            raise ValueError('Invalid saved boolean: '+str(node.text))
        return node.text == 'True'
    if tag == 'Integer':
        return int(node.text)
    if tag == 'Float':
        return float(node.text)
    if tag == 'String':
        return node.text or ''
    if tag == 'Binary':
        return ''.join((node.text or '').split())
    if tag == 'Values':
        return [_xmlReadValue(child) for child in node]
    if tag not in _xmlKinds:
        raise ValueError('Unknown saved result element: '+tag)
    kind=_xmlKinds[tag]
    if kind in ('result','noise'):
        return {'kind':kind,'items':{'kind':'dict','items':_xmlFieldsValue(node)}}
    if kind == 'dict':
        return {'kind':kind,'items':_xmlFieldsValue(node)}
    if kind in ('list','tuple'):
        if len(node) == 1 and node[0].tag in ('Floats','Integers','ComplexValues'):
            packed=node[0]
            items=_xmlReadPacked(packed.tag,packed.text)
        else:
            items=[_xmlReadValue(child) for child in node]
        return {'kind':kind,'items':items}
    return dict([('kind',kind)]+_xmlFieldsValue(node))


def FormatResultsXML(root):
    """Format a SavedResults element using the project's tab indentation."""
    def indent(node,level):
        if len(node):
            node.text='\n'+'\t'*(level+1)
            for index,child in enumerate(node):
                indent(child,level+1)
                child.tail='\n'+'\t'*(level if index == len(node)-1 else level+1)
        elif node.text and (node.tag in ('Floats','Integers','ComplexValues','Binary') or
                node.attrib.get('type') in ('Binary','ListFloats','ListIntegers','ListComplexValues',
                                            'TupleFloats','TupleIntegers','TupleComplexValues')):
            if node.tag == 'Binary' or node.attrib.get('type') == 'Binary':
                text=''.join(node.text.split())
                lines=[text[index:index+76] for index in range(0,len(text),76)]
            else:
                values=node.text.split()
                lines=[' '.join(values[index:index+8]) for index in range(0,len(values),8)]
            node.text='\n'+'\n'.join('\t'*(level+1)+line for line in lines)+'\n'+'\t'*level
    root.tail=None
    indent(root,1)
    return ET.tostring(root,encoding='unicode').replace('\r','&#13;')


def EncodeResults(results):
    """Encode results as structured XML without executable object serialization."""
    entries=results if isinstance(results,list) else [results]
    if not entries or any(not isinstance(result,Result) or not result or 'type' not in result
                          for result in entries):
        raise ValueError('Expected one or more successful calculation results')
    root=ET.Element('SavedResults')
    ET.SubElement(root,'Version').text='1'
    _xmlValue(root,_encode(results))
    return FormatResultsXML(root)


def DecodeResults(text):
    """Decode results previously returned by EncodeResults."""
    root=ET.fromstring(text)
    if root.tag != 'SavedResults' or len(root) != 2 or root[0].tag != 'Version':
        raise ValueError('Invalid saved results')
    if root[0].text != '1':
        raise ValueError('Unsupported saved result version: '+str(root[0].text))
    results=_decode(_xmlReadValue(root[1]))
    entries=results if isinstance(results,list) else [results]
    if not entries or any(not isinstance(result,Result) or not result or 'type' not in result
                          for result in entries):
        raise ValueError('Saved data does not contain calculation results')
    return results


ResultReadErrors=(ValueError,TypeError,LookupError,AttributeError,ArithmeticError,
                  EOFError,OSError,SyntaxError,struct.error)


def DiscardProjectResults(project,error):
    logging.getLogger(__name__).warning('Discarding unreadable saved results: %s',error)
    project['SavedResults']=''


def LoadProjectResults(project):
    """Load saved results, discarding data that cannot be decoded."""
    text=project['SavedResults']
    if not text:
        return None
    try:
        return DecodeResults(text)
    except ResultReadErrors as error:
        DiscardProjectResults(project,error)
        return None
