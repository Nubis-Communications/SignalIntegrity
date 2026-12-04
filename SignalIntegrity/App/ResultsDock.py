"""
ResultsDock.py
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

import copy
import os
import tkinter as tk
from contextlib import contextmanager
from tkinter import ttk
from tkinter import font as tkfont

import SignalIntegrity.App
from SignalIntegrity.App import MessageBox as messagebox
from PIL import ImageTk
from SignalIntegrity.App.EyeDiagramDialog import EyeDiagramDialog
from SignalIntegrity.App.InformationMessage import InformationMessage
from SignalIntegrity.App.MenuSystemHelpers import ToolTip
from SignalIntegrity.App.Simulator import Simulator
from SignalIntegrity.App.SimulatorDialog import SimulatorDialog
from SignalIntegrity.App.SParameterViewerWindow import SParametersDialog
from SignalIntegrity.App.StatisticalNoiseDialog import StatisticalNoiseDialog
from SignalIntegrity.App.ToolbarIcons import RenderToolbarIcon


class ResultsDock(ttk.Frame):
    def __init__(self,parent):
        ttk.Frame.__init__(self,parent,padding=(2,6),width=64)
        self.pack_propagate(False)
        self.app=parent
        displayScale=self.DisplayScale()
        self.configure(width=round(64*displayScale))
        self.results=[]
        self.windows=[]
        self.eyeWindows={}
        self.noiseWindows={}
        self.cascadeAfterId=None
        self.liftAfterId=None
        self.bind('<Destroy>',self.OnDestroy,add='+')
        self.actions={}
        self.itemIcons={}
        self.expanded=False
        self.resizeHandle=tk.Frame(self,width=round(5*displayScale),cursor='sb_h_double_arrow')
        self.resizeHandle.pack(side=tk.LEFT,fill=tk.Y)
        self.resizeHandle.bind('<ButtonPress-1>',self.StartResize)
        self.resizeHandle.bind('<B1-Motion>',self.Resize)
        self.toggle=ttk.Button(self,text='>',width=2,command=self.Toggle)
        self.toggle.pack(anchor=tk.W)
        self.body=ttk.Frame(self)
        self.body.pack(fill=tk.BOTH,expand=True)
        ttk.Label(self.body,text='Results').pack(anchor=tk.W)
        self.treeStyle=ttk.Style(self)
        self.treeFont=tkfont.nametofont('TkDefaultFont')
        self.UpdateTreeStyle()
        self.tree=ttk.Treeview(self.body,show='tree',height=10,selectmode='browse',
                               style='ResultsDock.Treeview')
        self.scroll=ttk.Scrollbar(self.body,orient=tk.VERTICAL,command=self.tree.yview)
        self.tree.configure(yscrollcommand=self.scroll.set)
        self.tree.pack(fill=tk.BOTH,expand=True)
        self.tree.bind('<<ThemeChanged>>',self.UpdateTreeStyle)
        self.tree.bind('<Button-1>',self.OnTreeClick)
        self.tree.bind('<Double-1>',self.OnTreeClick)
        self.tree.bind('<<TreeviewSelect>>',self.OnSelect)
        self.tree.bind('<<TreeviewOpen>>',self.OnTreeExpansion)
        self.tree.bind('<<TreeviewClose>>',self.OnTreeExpansion)
        self.expandAllButton=ttk.Button(self.body,command=self.ToggleAll)
        self.expandAllButton.pack(fill=tk.X,pady=(3,0))
        ToolTip.createToolTip(self.expandAllButton,'Expand or collapse all result branches')
        ttk.Button(self.body,text='Open All Results',command=self.UndockAll).pack(fill=tk.X,pady=(3,0))
        self.closeAllButton=ttk.Button(self.body,text='Close All Results',command=self.CloseAll)
        self.closeAllButton.pack(fill=tk.X,pady=(3,0))
        self.clearAllButton=ttk.Button(self.body,text='Clear All Results',command=self.OnClearAll)
        self.clearAllButton.pack(fill=tk.X,pady=(3,0))
        self.UpdateExpandAllButton()
        self.UpdateIcons()

    def UpdateTreeStyle(self,event=None):
        displayScale=self.DisplayScale()
        self.treeStyle.configure('ResultsDock.Treeview',font=self.treeFont,
                                 rowheight=self.treeFont.metrics('linespace')+round(4*displayScale))

    def DisplayScale(self):
        return max(1.0,float(self.tk.call('tk','scaling'))/(96.0/72.0),
                   float(getattr(self.app,'displayScale',1.0)))

    def UpdateIcons(self):
        foreground=ttk.Style(self).lookup('Treeview','foreground') or 'black'
        color=tuple(component//257 for component in self.winfo_rgb(foreground))
        size=round(16*self.DisplayScale())
        self.icons={name:ImageTk.PhotoImage(RenderToolbarIcon(icon,color,size),master=self)
                    for name,icon in (('waveform','waveform'),('sampled-waveform','sampled-waveform'),
                                      ('transfer','sp-view'),('eye','eye'),('noise','sigma'),
                                      ('bathtub','bathtub'),
                                      ('sparameters','sp-view'),('calibration','tooloptions'))}
        for item,icon in self.itemIcons.items():
            self.tree.item(item,image=self.icons[icon])

    def Toggle(self):
        scale=self.DisplayScale()
        self.SetWidth(round((64 if self.expanded else 260)*scale))

    def StartResize(self,event):
        self.resizeStart=(event.x_root,self.winfo_width())

    def Resize(self,event):
        scale=self.DisplayScale()
        self.SetWidth(max(round(64*scale),
                          min(round(600*scale),self.resizeStart[1]+self.resizeStart[0]-event.x_root)))

    def SetWidth(self,width):
        self.configure(width=width)
        self.expanded=width > round(64*self.DisplayScale())
        self.toggle.configure(text='<' if self.expanded else '>')
        if self.expanded:
            self.scroll.pack(side=tk.RIGHT,fill=tk.Y,before=self.tree)
        else:
            self.scroll.pack_forget()
        self.UpdateExpandAllButton()

    def Add(self,label,icon,action,parent=''):
        item=self.tree.insert(parent,tk.END,text=label,image=self.icons[icon],open=True)
        self.actions[item]=action
        self.itemIcons[item]=icon
        return item

    def SetResults(self,results):
        self.results=list(results)
        self.tree.delete(*self.tree.get_children())
        self.actions={}
        self.itemIcons={}
        project=self.app.fileparts.FileNameTitle()
        for result in self.results:
            kind=result['type']
            if kind in ('simulation','virtual probe','network analyzer'):
                if 'output waveforms' in result:
                    prefix='Virtual Probe: ' if kind == 'virtual probe' else 'Sim: '
                    waveform=self.Add(prefix+project,'waveform',lambda r=result:self.ShowWaveforms(r))
                    labels=result.get('output waveform labels',[])+result.get('display additional waveform labels',[])
                    for index,label in enumerate(labels):
                        self.Add(label,'waveform',lambda r=result,i=index:self.ShowWaveforms(r,i),waveform)
                matrices=result.get('transfer matrices')
                if matrices is not None and matrices.Inputs and matrices.Outputs:
                    self.Add('Transfer Parameters','transfer',lambda r=result:self.ShowTransfer(r))
                for name,eye in zip(result.get('eye diagram labels',[]),result.get('eye diagrams',[])):
                    eyeItem=self.Add('Eye Diagram: '+name,'eye',lambda e=eye:self.ShowEye(e))
                    measurements=eye.measDict
                    if measurements is not None:
                        measurementItem=self.Add('Eye Measurements','eye',
                                                 lambda e=eye:self.ShowEyeMeasurements(e),eyeItem)
                        self.Add('Vertical/Horizontal','eye',
                                 lambda e=eye:self.ShowEyeMeasurements(e,0),measurementItem)
                        if 'Probabilities' in measurements:
                            self.Add('Error Rates','eye',
                                     lambda e=eye:self.ShowEyeMeasurements(e,1),measurementItem)
                        if 'Optical' in measurements:
                            self.Add('Optical','eye',
                                     lambda e=eye:self.ShowEyeMeasurements(e,2),measurementItem)
                        if 'Bathtub' in measurements:
                            self.Add('Bathtub Curve','bathtub',lambda e=eye:self.ShowBathtub(e),eyeItem)
                    if eye.prbswf is not None and eye.sampledWf is not None:
                        self.Add('Sampled Waveforms','sampled-waveform',
                                 lambda e=eye:self.ShowSampledWaveforms(e),eyeItem)
                if result.get('noise'):
                    noise=result['noise']
                    display=noise.get('noise_display_output_names',noise.get('output_names',[]))
                    noiseItem=self.Add('Noise: '+project,'noise',lambda r=result:self.ShowNoise(r))
                    if any(name in display for name in noise['output_names']):
                        self.Add('Noise Measurements','noise',
                                 lambda r=result:self.ShowNoiseMeasurements(r),noiseItem)
                    noiseMatrices=noise.get('transfer_matrices')
                    if noiseMatrices is not None and noiseMatrices.Inputs and noiseMatrices.Outputs:
                        self.Add('Noise Transfer Parameters','transfer',
                                 lambda r=result:self.ShowNoiseTransfer(r),noiseItem)
                    for device in self.app.Drawing.schematic.CircuitDevices():
                        if device['ref'] is None or device['noise'] is None:
                            continue
                        name=device['ref'].GetValue()
                        if (device['noise'].GetValue() == 'full breakdown' and name in display
                                and name in (noise.get('contributions') or {})):
                            breakdown=self.Add('Noise: '+name+' - Full Breakdown','noise',
                                               lambda r=result,n=name:self.ShowNoise(r,n))
                            self.Add('Noise Measurements','noise',
                                     lambda r=result,n=name:self.ShowNoiseMeasurements(r,n),breakdown)
            if kind in ('s-parameters','de-embed','network analyzer') and 's-parameters' in result:
                data=result['s-parameters']
                data=data if isinstance(data,list) else [data]
                names=result.get('file names',[])
                names=names if isinstance(names,list) else [names]
                for index,sp in enumerate(data):
                    filename=names[index] if index < len(names) else self.app.fileparts.FullFilePathExtension('s'+str(sp.m_P)+'p')
                    self.Add('S-parameters: '+os.path.splitext(os.path.basename(filename))[0],'sparameters',
                             lambda s=sp,f=filename:self.ShowSParameters(s,f))
            if kind == 'error terms' and result.get('error terms') is not None:
                self.Add('Calibration','calibration',
                         lambda r=result:self.ShowSParameters(
                             r['error terms'],self.app.fileparts.FullFilePathExtension(
                                 's'+str(r['error terms'].ports)+'p'),title='Calibration'))
        self.UpdateExpandAllButton()
        self.app.onViewDockedResults()

    def Branches(self,parent=''):
        for item in self.tree.get_children(parent):
            if self.tree.get_children(item):
                yield item
                yield from self.Branches(item)

    def UpdateExpandAllButton(self):
        branches=list(self.Branches())
        self.allBranchesExpanded=bool(branches) and all(self.tree.item(item,'open') for item in branches)
        if self.expanded:
            label='Collapse All' if self.allBranchesExpanded else 'Expand All'
        else:
            label='[-]' if self.allBranchesExpanded else '[+]'
        self.expandAllButton.configure(text=label,state=tk.NORMAL if branches else tk.DISABLED)

    def ToggleAll(self):
        branches=list(self.Branches())
        openAll=not all(self.tree.item(item,'open') for item in branches)
        for item in branches:
            self.tree.item(item,open=openAll)
        self.UpdateExpandAllButton()

    def OnTreeClick(self,event):
        item=self.tree.identify_row(event.y)
        if (item and self.tree.get_children(item) and
                'indicator' in self.tree.identify_element(event.x,event.y)):
            self.tree.item(item,open=not self.tree.item(item,'open'))
            self.UpdateExpandAllButton()
            return 'break'

    def OnTreeExpansion(self,event):
        self.after_idle(self.UpdateExpandAllButton)

    @contextmanager
    def LoadingMessage(self):
        message=InformationMessage(self.app,'Opening Results','Opening results\n Please wait.....',
                                   atPointer=True,topmost=True)
        try:
            message.protocol('WM_DELETE_WINDOW',lambda:None)
            yield message
        finally:
            message.destroy()

    def OnSelect(self,event):
        selection=self.tree.selection()
        if selection:
            self.CancelCascade()
            self.CancelLift()
            with self.LoadingMessage():
                window=self.actions[selection[0]]()
                if window is not None:
                    window.deiconify()
                    window.update_idletasks()
            if window is not None:
                self.liftAfterId=self.after_idle(self.LiftResults,window)
            self.tree.selection_remove(selection)

    def LiftResults(self,selected=None):
        self.liftAfterId=None
        tracked=set(self.windows)
        # Preserve the order of visible results, including their measurement dialogs.
        for path in self.tk.call('wm','stackorder',str(self.app.root)):
            window=self.app.root.nametowidget(str(path))
            owner=window
            while owner is not None and owner not in tracked:
                owner=owner.master
            if owner is not None and window is not selected:
                window.lift()
        if selected is not None and selected.winfo_exists():
            selected.lift()

    def CancelLift(self):
        if self.liftAfterId is not None:
            self.after_cancel(self.liftAfterId)
            self.liftAfterId=None

    def UndockAll(self):
        self.CancelLift()
        with self.LoadingMessage():
            windows=[]
            for item in self.tree.get_children():
                window=self.actions[item]()
                if window is not None and window not in windows:
                    windows.append(window)
            for window in windows:
                if window.winfo_exists():
                    window.deiconify()
                    window.update_idletasks()
        self.LiftResults()
        self.Cascade(windows)

    def Cascade(self,windows,step=30):
        self.CancelCascade()
        root=self.app.root
        left,top=root.winfo_rootx(),root.winfo_rooty()
        placements=[]
        for index,window in enumerate(windows):
            if not window.winfo_exists():
                continue
            window.update_idletasks()
            width,height=window.winfo_reqwidth(),window.winfo_reqheight()
            screenWidth,screenHeight=window.winfo_screenwidth(),window.winfo_screenheight()
            # wrap back toward the top-left when the cascade would run off the screen
            x=left+step*(index+1)
            y=top+step*(index+1)
            if x+width > screenWidth:
                x=step*(index+1)%max(step,screenWidth-width)
            if y+height > screenHeight:
                y=step*(index+1)%max(step,screenHeight-height)
            placements.append((window,x,y))
        def place(attempts):
            self.cascadeAfterId=None
            pending=False
            for window,x,y in placements:
                if window.winfo_exists() and (window.winfo_x(),window.winfo_y()) != (x,y):
                    window.geometry('%+d%+d' % (x,y))
                    pending=True
            # windows that are still being mapped can snap back to their initial placement
            if pending and attempts:
                self.cascadeAfterId=self.after(100,place,attempts-1)
        place(20)

    def CancelCascade(self):
        if self.cascadeAfterId is not None:
            self.after_cancel(self.cascadeAfterId)
            self.cascadeAfterId=None

    def OnDestroy(self,event):
        if event.widget is self:
            self.CancelCascade()
            self.CancelLift()

    def Track(self,window):
        if window not in self.windows:
            self.windows.append(window)
        return window

    def OnClearAll(self):
        if self.results and messagebox.askyesno('Clear All Results',
                'Clear all results and close their windows? Saved project files will not change until you save.',
                parent=self.app):
            self.app.ClearResults()

    def CloseAll(self):
        self.CancelCascade()
        self.CancelLift()
        for window in self.windows:
            if window.winfo_exists():
                window.destroy()
        self.windows=[]
        self.eyeWindows={}
        self.noiseWindows={}

    def Clear(self):
        self.CloseAll()
        self.SetResults([])

    def Owner(self,result):
        owner=Simulator(self.app)
        owner.resultDock=self
        owner.transferMatrices=result.get('transfer matrices')
        owner.outputWaveformLabels,owner.sourceNames=self.TransferLabels(result)
        return owner

    def TransferLabels(self,result):
        matrices=result.get('transfer matrices')
        if matrices is None:
            return [],[]
        outputs=list(result.get('transfer output labels',result.get('output waveform labels',[])))[:matrices.Outputs]
        sources=list(result.get('source names',[]))[:matrices.Inputs]
        outputs.extend('Output '+str(index+1) for index in range(len(outputs),matrices.Outputs))
        sources.extend('Input '+str(index+1) for index in range(len(sources),matrices.Inputs))
        return outputs,sources

    def ShowWaveforms(self,result,index=None):
        owner=self.Owner(result)
        dialog=self.Track(SimulatorDialog(owner))
        dialog.title(('Virtual Probe: ' if result['type'] == 'virtual probe' else 'Sim: ')+self.app.fileparts.FileNameTitle())
        dialog.ExamineTransferMatricesDoer.Activate(bool(owner.outputWaveformLabels and owner.sourceNames))
        dialog.SimulateDoer.Activate(True)
        if result.get('simulation type') == 'CW':
            dialog.ViewTimeDomainDoer.Set(False)
            dialog.ViewTimeDomainDoer.Activate(False)
            dialog.ViewSpectralContentDoer.Set(True)
        waveforms=result['output waveforms']+result.get('display additional waveforms',[])
        labels=result['output waveform labels']+result.get('display additional waveform labels',[])
        if index is not None:
            waveforms=[waveforms[index]]
            labels=[labels[index]]
        dialog.UpdateWaveforms(waveforms,labels,
                               waveformColorIndices=None if index is None else [index]).state('normal')
        return dialog

    def ShowTransfer(self,result):
        matrices=result['transfer matrices']
        outputs,sources=self.TransferLabels(result)
        labels=[[out+' due to '+source for source in sources] for out in outputs]
        if labels and any(labels):
            width=max(len(label) for row in labels for label in row)
            labels=[[label.ljust(width) for label in row] for row in labels]
        sp=matrices.SParameters()
        from SignalIntegrity.App import Project
        return self.Track(SParametersDialog(self.app,sp,self.app.fileparts.FullFilePathExtension('s'+str(sp.m_P)+'p'),
                                    'Transfer Parameters',labels,time_before_0=Project['CalculationProperties'].TimeBeforeZero()))

    def ShowSParameters(self,sp,filename,title=None):
        return self.Track(SParametersDialog(self.app,sp,filename=filename,title=title))

    def EyeWindow(self,eye):
        key=id(eye)
        dialog=self.eyeWindows.get(key)
        if dialog is not None and dialog.winfo_exists():
            return dialog
        eye=copy.copy(eye)
        eye.config=copy.deepcopy(eye.config)
        owner=Simulator(self.app)
        owner.resultDock=self
        dialog=self.Track(EyeDiagramDialog(owner,eye.name))
        dialog.eyeDiagram=eye
        eye.parent=dialog
        eye.headless=False
        dialog.eyeArgs={'Name':eye.name,'Waveform':eye.prbswf,'BaudRate':eye.baudrate,
                        'Config':eye.config,'ExternalNoise':eye.config['JitterNoise.ExternalNoise']}
        dialog.RenderEyeDiagram()
        self.eyeWindows[key]=dialog
        return dialog

    def ShowEye(self,eye):
        dialog=self.EyeWindow(eye)
        dialog.deiconify()
        dialog.lift()
        return dialog

    def ShowEyeMeasurements(self,eye,tab=None):
        dialog=self.EyeWindow(eye)
        dialog.onEyeMeasurements()
        if tab is not None:
            dialog.eyeDiagramMeasurementsDialog.tabControl.select(tab)
        return dialog.eyeDiagramMeasurementsDialog

    def ShowBathtub(self,eye):
        dialog=self.EyeWindow(eye)
        dialog.onBathtubCurve()
        return dialog.bathtubCurveDialog

    def ShowSampledWaveforms(self,eye):
        dialog=self.EyeWindow(eye)
        dialog.onSimulatorDialog()
        return dialog.simulatorDialog

    def NoiseWindow(self,result,probe=None):
        key=(id(result),probe)
        dialog=self.noiseWindows.get(key)
        if dialog is not None and dialog.winfo_exists():
            return dialog
        dialog=self.Track(StatisticalNoiseDialog(self.Owner(result)))
        dialog.SimulateDoer.Activate(True)
        if probe is None:
            dialog.title('Noise: '+self.app.fileparts.FileNameTitle())
            dialog.ExamineTransferMatricesDoer.Activate(True)
            dialog.UpdateNoiseSpectralDensities(result['noise'])
        else:
            dialog.UpdateNoiseBreakdown(result['noise'],probe)
        self.noiseWindows[key]=dialog
        return dialog

    def ShowNoise(self,result,probe=None):
        dialog=self.NoiseWindow(result,probe)
        dialog.state('normal')
        dialog.lift()
        return dialog

    def ShowNoiseMeasurements(self,result,probe=None):
        dialog=self.NoiseWindow(result,probe)
        dialog.onNoiseMeasurements()
        return dialog.noiseMeasurementsDialog

    def ShowNoiseTransfer(self,result):
        return self.NoiseWindow(result).onExamineTransferMatrices()
