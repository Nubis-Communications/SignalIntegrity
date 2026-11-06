"""
StatisticalNoiseAnalysis.py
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

class StatisticalNoiseAnalysis(dict):
    def __init__(self, schematic,
                 transferMatrices,
                 output_waveforms,
                 output_waveform_names,
                 transfer_output_names=None,
                 transfer_source_names=None,
                 noise_output_names=None,
                 netlist=None):

        dict.__init__(self)
        from SignalIntegrity.App.ConfigurationProperty import ConfigurationError

        try:
            if netlist is None:
                netlist = schematic.NetList()

            if netlist is None:
                return

            if netlist.NoiseSourceNames() is None or len(netlist.NoiseSourceNames()) == 0:
                return

            if transfer_output_names is None:
                transfer_output_names=netlist.OutputNames()
            if transfer_source_names is None:
                transfer_source_names=netlist.SourceNames()
            if noise_output_names is None:
                noise_output_names=netlist.NoiseOutputNames()
            if not noise_output_names:
                return

            outputWaveformLabels,sourceNames,transferMatrices = transferMatrices.Keep(
                transfer_output_names,        # outputs
                transfer_source_names,        # sources
                noise_output_names,           # outputs to keep
                netlist.NoiseSourceNames()     # sources to keep
                )

            # Align the ideal signal waveforms to the kept output labels (by
            # name) so that the signal-power and SNR references line up with the
            # outputs that were kept for the noise measurements.
            keptOutputWaveforms = []
            for output_name in outputWaveformLabels:
                if output_name in output_waveform_names:
                    keptOutputWaveforms.append(output_waveforms[output_waveform_names.index(output_name)])
                else:
                    keptOutputWaveforms.append(None)

            from SignalIntegrity.Lib.FrequencyDomain.FrequencyList import EvenlySpacedFrequencyList
            fl = EvenlySpacedFrequencyList(transferMatrices.f[-1], len(transferMatrices.f)-1)
            devices = schematic.CircuitDevices()

            # determine the 'type' (voltage or current) of each output probe.
            # A CurrentOutput probe measures current, so its noise/signal is
            # reported in current units; every other probe reports voltage.
            output_types = {}
            for output_name in outputWaveformLabels:
                output_types[output_name] = 'voltage'
                for device in devices:
                    if device['ref'] is None:
                        continue
                    if device['ref'].GetValue() == output_name:
                        if device['partname'].GetValue() == 'CurrentOutput':
                            output_types[output_name] = 'current'
                        break

            # A full probe-type map keyed by every available output waveform name
            # (not just the kept labels) so that shot-noise sources can validate
            # that a referenced probe is actually a current probe.
            probe_types = {}
            for output_name in output_waveform_names:
                probe_types[output_name] = 'voltage'
                for device in devices:
                    if device['ref'] is None:
                        continue
                    if device['ref'].GetValue() == output_name:
                        if device['partname'].GetValue() == 'CurrentOutput':
                            probe_types[output_name] = 'current'
                        break

            input_types = {}
            inputNoiseSpectralDensityList = []
            for noise_source_ref in sourceNames:
                for device in devices:
                    if device['partname'].GetValue() in ['VoltageStatisticalNoiseSource','VoltageStatisticalNoiseSourceProject','CurrentStatisticalNoiseSource','CurrentStatisticalNoiseSourceProject']:
                        if device['ref'].GetValue() == noise_source_ref:
                            input_types[noise_source_ref] = 'current' if device['partname'].GetValue().startswith('Current') else 'voltage'
                            sd = device.SpectralDensity(
                                output_waveforms=output_waveforms,
                                output_waveform_names=output_waveform_names,
                                output_types=probe_types).Resample(fl)
                            inputNoiseSpectralDensityList.append(sd)
                            break
                else:
                    raise ValueError('statistical noise source not found: '+noise_source_ref)

            from SignalIntegrity.Lib.Noise.NoiseAnalysis import NoiseAnalysis

            dict.__init__(self,
                          NoiseAnalysis(
                              output_names = outputWaveformLabels,
                              output_waveforms = keptOutputWaveforms,
                              input_names = sourceNames,
                              transfer_matrices = transferMatrices,
                              input_noise_spectral_density = inputNoiseSpectralDensityList,
                              output_types = output_types,
                              input_types = input_types
                              )
                          )

            # The kept outputs (including eye probes whose 'include in noise' is
            # off) remain in the results dictionary above so their external noise
            # stays available to the eye diagrams.  'noise_display_output_names'
            # is the subset that should actually be shown in the spectral density
            # plots and listed in the noise measurements.
            if 'output_names' in self:
                displayNames = netlist.NoiseDisplayOutputNames()
                self['noise_display_output_names'] = [name for name in self['output_names'] if name in displayNames]
        except ConfigurationError:
            raise
        except Exception as e:
            from SignalIntegrity.Lib.Exception import SignalIntegrityExceptionSimulator
            raise SignalIntegrityExceptionSimulator("Error in StatisticalNoiseAnalysis: "+str(e)) from e

    @classmethod
    def WaveformProcessorInputNoise(cls,schematic,transfer_matrices,output_waveforms,
                                    output_waveform_names,dependent_waveforms,netlist=None):
        """Calculate input SpectralDensity objects before each processor update.

        Includes hidden processor probes regardless of noise-display settings.
        Upstream processors use the existing unity-gain linear noise model.
        Source densities are evaluated against this iteration's waveforms.
        """
        from SignalIntegrity.Lib.FrequencyDomain.SpectralDensity import SpectralDensity
        from SignalIntegrity.Lib.Exception import SignalIntegrityExceptionSimulator

        input_names=list(dict.fromkeys(name for waveform in dependent_waveforms
                                       for name in waveform.OutputPortName))
        if not input_names:
            return {}
        if netlist is None:
            netlist=schematic.NetList()
        missing=[name for name in input_names if name not in netlist.OutputNames()]
        if missing:
            raise SignalIntegrityExceptionSimulator(
                'processor noise input probes not found: '+', '.join(missing))
        if not netlist.NoiseSourceNames():
            return {name:SpectralDensity(transfer_matrices.f,[0.]*len(transfer_matrices.f))
                    for name in input_names}
        outputs,sources,matrices=netlist.LinearizeWaveformProcessorTransferMatrices(
            transfer_matrices,includeProcessorInputs=True)
        analysis=cls(schematic,matrices,output_waveforms,output_waveform_names,
                     outputs,sources,noise_output_names=input_names,netlist=netlist)
        return {name:analysis['output_noise_spectral_density'][name]['spectrum']
                for name in input_names}

    def Noise(self,reference):
        try:
            return self['output_noise_spectral_density'][reference]['rms']
        except Exception as e:
            return 0.0