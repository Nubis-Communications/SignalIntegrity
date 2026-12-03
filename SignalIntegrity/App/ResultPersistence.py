"""Data-only serialization of calculation results."""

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

import base64
import io
import json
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
    if value is None or isinstance(value,(bool,int,float,str)):
        return value
    if isinstance(value,np.generic):
        return _encode(value.item())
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
        return {'kind':'waveform','time':None if td is None else [td.H,td.K,td.Fs],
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


def EncodeResults(results):
    """Encode results without executable object serialization."""
    entries=results if isinstance(results,list) else [results]
    if not entries or any(not isinstance(result,Result) or not result or 'type' not in result
                          for result in entries):
        raise ValueError('Expected one or more successful calculation results')
    return json.dumps({'version':1,'results':_encode(results)},separators=(',',':'))


def DecodeResults(text):
    """Decode results previously returned by EncodeResults."""
    document=json.loads(text)
    if document['version'] != 1:
        raise ValueError('Unsupported saved result version: '+str(document['version']))
    results=_decode(document['results'])
    entries=results if isinstance(results,list) else [results]
    if not entries or any(not isinstance(result,Result) or not result or 'type' not in result
                          for result in entries):
        raise ValueError('Saved data does not contain calculation results')
    return results
