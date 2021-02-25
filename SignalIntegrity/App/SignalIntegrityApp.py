"""
SignalIntegrityApp.py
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

import tkinter as tk
from tkinter import simpledialog, ttk
from tkinter import font
from contextlib import contextmanager
from functools import wraps
from SignalIntegrity.App import MessageBox as messagebox

from PIL import Image, ImageDraw, ImageTk

import sys
import copy
import os
import io
import base64
import uuid
import xml.etree.ElementTree as ET

# import matplotlib
# matplotlib.use('TkAgg')
from SignalIntegrity.App.DeviceExtendedConfiguration import DeviceExtendedConfiguration
DeviceExtendedConfiguration.headless=False
from SignalIntegrity.App.PartPicture import PartPicture
from SignalIntegrity.App.Device import DeviceList,DeviceListUnknown,DeviceListSystem
from SignalIntegrity.App.Device import DeviceOutput,DeviceMeasurement,Port,DeviceStim,DeviceNetName,DeviceWaveformProcessorPythonScriptPicker
from SignalIntegrity.App.DeviceProperties import DevicePropertiesDialog
from SignalIntegrity.App.DevicePicker import DevicePickerDialog
from SignalIntegrity.App.Drawing import Drawing
from SignalIntegrity.App.Simulator import Simulator
from SignalIntegrity.App.NetworkAnalyzer import NetworkAnalyzerSimulator
from SignalIntegrity.App.ResultsDock import ResultsDock
from SignalIntegrity.App.Result import Result
from SignalIntegrity.App.NetListDialog import NetListDialog
from SignalIntegrity.App.SParameterViewerWindow import SParametersDialog
from SignalIntegrity.App.PostProcessingDialog import PostProcessingDialog
from SignalIntegrity.App.EquationsDialog import EquationsDialog
from SignalIntegrity.App.Files import FileParts,ConvertFileNameToRelativePath
from SignalIntegrity.App.History import History
from SignalIntegrity.App.MenuSystemHelpers import Doer,StatusBar,IconLabel,ConfigureDisplayScaling
from SignalIntegrity.App.BuildHelpSystem import HelpSystemKeys
from SignalIntegrity.App.ProgressDialog import ProgressDialog
from SignalIntegrity.App.About import AboutDialog
from SignalIntegrity.App.Preferences import Preferences
from SignalIntegrity.App.PreferencesDialog import PreferencesDialog
from SignalIntegrity.App.Theme import ApplyTheme, ContrastRatio
from SignalIntegrity.App.FilePicker import AskSaveAsFilename,AskOpenFileName
from SignalIntegrity.App.ProjectFile import ProjectFile
from SignalIntegrity.App.CalculationPropertiesDialog import CalculationPropertiesDialog,CalculationProperty
from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless
from SignalIntegrity.App.PartProperty import *
from SignalIntegrity.App.Archive import Archive,SignalIntegrityExceptionArchive
from SignalIntegrity.App.InformationMessage import InformationMessage
from SignalIntegrity.App.VariablesDialog import VariablesDialog
from SignalIntegrity.App.ProjectFile import VariableConfiguration
from SignalIntegrity.Lib.Encryption import Encryption

from SignalIntegrity.__about__ import __version__,__project__
import SignalIntegrity.App.Project

def CalculationCommand(method):
    @wraps(method)
    def run(self,*args,**kwargs):
        with self.CalculationInteraction():
            return method(self,*args,**kwargs)
    return run

class PageImportOptionsDialog(simpledialog.Dialog):
    def body(self,master):
        ttk.Label(master,text='The first schematic page will be imported.').pack(anchor='w',pady=(0,8))
        self.importVariables=tk.BooleanVar(master=self,value=False)
        self.importEquations=tk.BooleanVar(master=self,value=False)
        ttk.Checkbutton(master,text='System variables',variable=self.importVariables).pack(anchor='w')
        ttk.Checkbutton(master,text='Equations script',variable=self.importEquations).pack(anchor='w')

    def apply(self):
        self.result=(self.importVariables.get(),self.importEquations.get())

class ProjectImportOptionsDialog(simpledialog.Dialog):
    def __init__(self,parent,names):
        self.names=names
        super().__init__(parent,title='Import Project Tabs')

    def body(self,master):
        self.selected=[]
        for name in self.names:
            variable=tk.BooleanVar(master=self,value=False)
            self.selected.append(variable)
            ttk.Checkbutton(master,text=name,variable=variable).pack(anchor='w')

    def apply(self):
        self.result=[index for index,variable in enumerate(self.selected) if variable.get()]

class SignalIntegrityApp(tk.Frame):
    def __init__(self,projectFileName=None,pwd=None,runMainLoop=True,external=False,args={},readOnly=None):
        thisFileDir=os.path.dirname(os.path.realpath(__file__))
        sys.path=[thisFileDir]+sys.path

        # read-only state must exist before the Drawing is built - it asks for it
        self.readOnly=False
        self.readOnlyRequested=readOnly
        self.openArgs={}
        self.saveBlockedByArgs=False
        self.argsChangedProject=False
        self.pendingResults=None
        self.dirtyBeforeResults=False
        self.projectResults={}
        self.calculationDepth=0

        SignalIntegrity.App.Preferences=Preferences()
        self.external=external
        self.root = tk.Tk()
        self.displayScale=self.ConfigureDisplayScaling()
        self.root.withdraw()

        self.root.protocol("WM_DELETE_WINDOW", self.onClosing)

        self.UpdateColorsAndFonts()
        self.UpdateFeatures()

        tk.Frame.__init__(self, self.root)
        self.pack(fill=tk.BOTH, expand=tk.YES)

        self.root.title(__project__+' - '+__version__)

        self.img = tk.PhotoImage(file=SignalIntegrity.App.IconsBaseDir+'AppIcon2.gif')
        self.root.tk.call('wm', 'iconphoto', self.root._w, '-default', self.img)

        Doer.helpKeys = HelpSystemKeys(SignalIntegrity.App.Preferences['OnlineHelp.RebuildHelpKeys'])

        HelpSystemKeys.InstallHelpURLBase(SignalIntegrity.App.Preferences['OnlineHelp.UseOnlineHelp'],
                                          SignalIntegrity.App.Preferences['OnlineHelp.URL'])

        # status bar
        self.statusbar=StatusBar(self,displayScale=self.displayScale)
        self._regressionProgressStack=[]

        # the Doers - the holder of the commands, menu elements, toolbar elements, and key bindings
        self.RecentProject0Doer = Doer(self.onRecentProject0).Activate(False)
        self.RecentProject1Doer = Doer(self.onRecentProject1).Activate(False)
        self.RecentProject2Doer = Doer(self.onRecentProject2).Activate(False)
        self.RecentProject3Doer = Doer(self.onRecentProject3).Activate(False)
        self.NewProjectDoer = Doer(self.onNewProject).AddKeyBindElement(self.root,'<Control-n>').AddHelpElement('Control-Help:New-Project').AddToolTip('Creates a new project')
        self.OpenProjectDoer = Doer(self.onReadProjectFromFile).AddKeyBindElement(self.root,'<Control-o>').AddHelpElement('Control-Help:Open-Project').AddToolTip('Open an existing project')
        self.CloseProjectDoer = Doer(self.onCloseProject).AddHelpElement('Control-Help:Close-Project').AddToolTip('Close the current project')
        self.SaveProjectDoer = Doer(self.onSaveProject).AddKeyBindElement(self.root,'<Control-s>').AddHelpElement('Control-Help:Save-Project').AddToolTip('Save the project with existing file name')
        self.SaveAsProjectDoer = Doer(self.onSaveAsProject).AddKeyBindElement(self.root,'<Control-Shift-s>').AddHelpElement('Control-Help:Save-As-Project').AddToolTip('Save the project with a new file name')
        self.ClearProjectDoer = Doer(self.onClearSchematic).AddHelpElement('Control-Help:Clear-Schematic').AddToolTip('Clear the schematic')
        self.ExportNetListDoer = Doer(self.onExportNetlist).AddHelpElement('Control-Help:Export-Netlist').AddToolTip('Export the netlist')
        self.ExportTpXDoer = Doer(self.onExportTpX).AddHelpElement('Control-Help:Export-LaTeX').AddToolTip('Export schematic as LaTeX')
        self.ExportPngDoer = Doer(self.onExportPng).AddHelpElement('Control-Help:Export-Png').AddToolTip('Export schematic as Png')
        self.ArchiveDoer = Doer(self.onArchive).AddHelpElement('Control-Help:Archive').AddToolTip('Archive project')
        self.ExtractArchiveDoer = Doer(self.onExtractArchive).AddHelpElement('Control-Help:Extract-Archive').AddToolTip('Extract archived project')
        self.FreshenArchiveDoer = Doer(self.onFreshenArchive).AddHelpElement('Control-Help:Freshen-Archive').AddToolTip('Freshen archived project')
        self.UnExtractArchiveDoer = Doer(self.onUnExtractArchive).AddHelpElement('Control-Help:Unextract-Archive').AddToolTip('Unextract archived project')
        regressionEnabled=SignalIntegrity.App.Preferences['Features.Regression']
        self.GenerateRegressionDoer = Doer(self.onGenerateRegression,regressionEnabled).AddToolTip('Generate regression archive')
        self.RunRegressionDoer = Doer(self.onRunRegression,regressionEnabled).AddToolTip('Run regression test')
        self.MakeWritableDoer = Doer(self.onMakeWritable).AddHelpElement('Control-Help:Make-Writable').AddToolTip('Make the read-only schematic writable')
        self.MakeReadOnlyDoer = Doer(self.onMakeReadOnly).AddHelpElement('Control-Help:Make-Read-Only').AddToolTip('Make the schematic read-only')
        # ------
        self.UndoDoer = Doer(self.onUndo).AddKeyBindElement(self.root,'<Control-z>').AddHelpElement('Control-Help:Undo').AddToolTip('Undo last edit')
        self.RedoDoer = Doer(self.onRedo).AddKeyBindElement(self.root,'<Control-Z>').AddHelpElement('Control-Help:Redo').AddToolTip('Redo undid edit')
        self.DeleteSelectedDoer = Doer(self.onDeleteSelected).AddKeyBindElement(self.root,'Delete').AddHelpElement('Control-Help:Delete-Selected').AddToolTip('Delete selected elements')
        self.DuplicateSelectedDoer = Doer(self.onDuplicateSelected).AddKeyBindElement(self.root,'<Control-c>').AddHelpElement('Control-Help:Duplicate-Selected').AddToolTip('Duplicate selected elements')
        self.CutSelectedDoer = Doer(self.onCutMultipleSelections).AddKeyBindElement(self.root,'<Control-x>').AddHelpElement('Control-Help:Cut-Selected').AddToolTip('Cut selected elements')
        self.PasteAnnotationDoer = Doer(self.onPasteAnnotation).AddKeyBindElement(self.root,'<Control-v>').DisableHelp().AddToolTip('Paste a schematic selection, image or text')
        self.AddTextAnnotationDoer = Doer(self.onAddTextAnnotation).DisableHelp().AddToolTip('Add a text box')
        self.AddImageAnnotationDoer = Doer(self.onAddImageAnnotation).DisableHelp().AddToolTip('Add an image')
        self.annotationClipboardFingerprint=None
        self.annotationClipboardItems=None
        self.annotationClipboardToken=None
        self.annotationClipboardMixed=False
        # ------
        self.AddPartDoer = Doer(self.onAddPart).AddHelpElement('Control-Help:Add-Part').AddToolTip('Add a part to the schematic')
        self.AddNetNameDoer = Doer(self.onAddNetName).AddHelpElement('Control-Help:Add-Net-Name').AddToolTip('Add a net name to the schematic')
        self.AddPortDoer = Doer(self.onAddPort).AddHelpElement('Control-Help:Add-Port').AddToolTip('Add a port to the schematic')
        self.AddMeasureProbeDoer = Doer(self.onAddMeasureProbe).AddHelpElement('Control-Help:Add-Measure-Probe').AddToolTip('Add a measure probe to the schematic')
        self.AddOutputProbeDoer = Doer(self.onAddOutputProbe).AddHelpElement('Control-Help:Add-Output-Probe').AddToolTip('Add an output probe to the schematic')
        self.AddStimDoer = Doer(self.onAddStim).AddHelpElement('Control-Help:Add-Stim').AddToolTip('Add a stim to the schematic')
        self.AddUnknownDoer = Doer(self.onAddUnknown).AddHelpElement('Control-Help:Add-Unknown').AddToolTip('Add an unknown to the schematic')
        self.AddSystemDoer = Doer(self.onAddSystem).AddHelpElement('Control-Help:Add-System').AddToolTip('Add a system to the schematic')
        self.DeletePartDoer = Doer(self.onDeletePart).AddHelpElement('Control-Help:Delete-Part').AddToolTip('Delete parts from the schematic')
        self.EditPropertiesDoer = Doer(self.onEditProperties).AddHelpElement('Control-Help:Edit-Properties').AddToolTip('Edit the part properties')
        self.DuplicatePartDoer = Doer(self.onDuplicate).AddHelpElement('Control-Help:Duplicate-Part').AddToolTip('Duplicate parts in the schematic')
        self.RotatePartDoer = Doer(self.onRotatePart).AddHelpElement('Control-Help:Rotate-Part').AddToolTip('Rotate a part 90 degrees')
        self.FlipPartHorizontallyDoer = Doer(self.onFlipPartHorizontally).AddHelpElement('Control-Help:Flip-Horizontally').AddToolTip('Flip part horizontally')
        self.FlipPartVerticallyDoer = Doer(self.onFlipPartVertically).AddHelpElement('Control-Help:Flip-Vertically').AddToolTip('Flip part vertically')
        self.ConvertPartDoer = Doer(self.onConvertPart).AddHelpElement('Control-Help:Convert-Part').AddToolTip('Convert part to different part')
        # ------
        self.AddWireDoer = Doer(self.onAddWire).AddHelpElement('Control-Help:Add-Wire').AddToolTip('Add wires to the schematic')
        self.DeleteVertexDoer = Doer(self.onDeleteSelectedVertex).AddHelpElement('Control-Help:Delete-Vertex').AddToolTip('Delete wire vertices from the schematic')
        self.DuplicateVertexDoer = Doer(self.onDuplicateSelectedVertex).AddHelpElement('Control-Help:Duplicate-Vertex').AddToolTip('Duplicate wire vertices')
        self.DeleteWireDoer = Doer(self.onDeleteSelectedWire).AddHelpElement('Control-Help:Delete-Wire').AddToolTip('Delete wire from the schematic')
        # ------
        self.ZoomInDoer = Doer(self.onZoomIn).AddHelpElement('Control-Help:Zoom-In').AddToolTip('Zoom in')
        self.ZoomOutDoer = Doer(self.onZoomOut).AddHelpElement('Control-Help:Zoom-Out').AddToolTip('Zoom out')
        self.PanDoer = Doer(self.onPan).AddHelpElement('Control-Help:Pan').AddToolTip('Pan the schematic')
        self.ViewPictureDoer = Doer(self.onViewPicture).AddHelpElement('Control-Help:ViewPicture').AddToolTip('View picture')
        # ------
        self.CalculationPropertiesDoer = Doer(self.onCalculationProperties).AddHelpElement('Control-Help:Calculation-Properties').AddToolTip('Edit calculation properties')
        self.PostProcessingDoer = Doer(self.onPostProcessing).AddHelpElement('Control-Help:Post-Processing').AddToolTip('Edit calculation post processing')
        self.SParameterViewerDoer = Doer(self.onSParameterViewer).AddHelpElement('Control-Help:S-parameter-Viewer').AddToolTip('View s-parameters')
        self.CalculateDoer = Doer(self.onCalculate).AddHelpElement('Control-Help:Calculate-tk.Button').AddToolTip('Calculate the schematic')
        self.CalculateSParametersDoer = Doer(self.onCalculateSParameters).AddHelpElement('Control-Help:Calculate-S-parameters').AddToolTip('Calculate s-parameters')
        self.SimulateDoer = Doer(self.onSimulate).AddHelpElement('Control-Help:Simulate').AddToolTip('Simulate')
        self.TransferParametersDoer = Doer(self.onTransferParameters).AddHelpElement('Control-Help:Transfer-Parameters').AddToolTip('Generate transfer parameters')
        self.VirtualProbeDoer = Doer(self.onVirtualProbe).AddHelpElement('Control-Help:Virtual-Probe').AddToolTip('Simulate with virtual probe')
        self.DeembedDoer = Doer(self.onDeembed).AddHelpElement('Control-Help:Deembed').AddToolTip('Calculate de-embedding solution')
        self.RLGCDoer = Doer(self.onRLGC).AddHelpElement('Control-Help:RLGC-Fit').AddToolTip('Fit the element to a RLGC model')
        self.CalculateErrorTermsDoer = Doer(self.onCalculateErrorTerms).AddHelpElement('Control-Help:Calculate-Error-Terms')
        self.SimulateNetworkAnalyzerModelDoer = Doer(self.onSimulateNetworkAnalyzerModel).AddHelpElement('Control-Help:Simulate-Network-Analyzer-Model')
        self.CalculateSParametersFromNetworkAnalyzerModelDoer = Doer(self.onCalculateSParametersFromNetworkAnalyzerModel).AddHelpElement('Control-Help:Calculate-S-Parameters-From-Network-Analyzer-Model').AddToolTip('Calculate s-parameters from a netowrk analyzer')
        # ------
        self.VariablesDoer = Doer(self.onVariables).AddHelpElement('Control-Help:Schematic-Variables').AddToolTip('Edit Schematic Variables')
        self.EquationsDoer = Doer(self.onEquations).AddHelpElement('Control-Help:Edit-Schematic-Equations').AddToolTip('Edit Schematic Equations')
        self.ParameterizeDoer = Doer(self.onParameterizeProject).AddHelpElement('Control-Help:Parameterize-Project').AddToolTip('Parameterize Project')
        # ------
        self.HelpDoer = Doer(self.onHelp).AddHelpElement('Control-Help:Open-Help-File').AddToolTip('Open the help system in a browser')
        self.PreferencesDoer=Doer(self.onPreferences).AddHelpElement('Control-Help:Preferences').AddToolTip('Edit the preferences')
        self.ControlHelpDoer = Doer(self.onControlHelp).AddHelpElement('Control-Help:Control-Help').AddToolTip('Get help on a control')
        self.SoftwareDocumentationDoer = Doer(self.onSoftwareDocumentation).AddHelpElement('Control-Help:Software-Documentation').AddToolTip('Open the online software documentation')
        self.AboutDoer = Doer(self.onAbout).AddHelpElement('Control-Help:About').AddToolTip('Find out about SignalIntegrity')
        # ------
        self.EscapeDoer = Doer(self.onEscape).AddKeyBindElement(self.root, '<Escape>').DisableHelp()

        # this is a secret key binding to build the help keys for the help system
        self.BuildHelpKeysDoer = Doer(self.onBuildHelpKeys).AddKeyBindElement(self.root,'<Control-Alt-h>').Activate(True)

        # The menu system
        TheMenu=tk.Menu(self.root)
        self.mainMenu=TheMenu
        self.root.config(menu=TheMenu)
        self.FileMenu=tk.Menu(self)
        TheMenu.add_cascade(label='File',menu=self.FileMenu,underline=0)
        self.RecentsMenu=tk.Menu(self.FileMenu)
        self.FileMenu.add_cascade(label='Open Recent Projects',menu=self.RecentsMenu,underline=5)
        # Menu indices depend on whether there is a tear-off entry (Tk 8 default) or not (Tk 9).
        self.recentProjectsMenuIndex=self.FileMenu.index('end')
        self.RecentProject0Doer.AddMenuElement(self.RecentsMenu,label='')
        self.RecentProject1Doer.AddMenuElement(self.RecentsMenu,label='')
        self.RecentProject2Doer.AddMenuElement(self.RecentsMenu,label='')
        self.RecentProject3Doer.AddMenuElement(self.RecentsMenu,label='')
        self.recentProjectsFirstIndex=self.RecentsMenu.index('end')-3
        self.FileMenu.add_separator()
        self.NewProjectDoer.AddMenuElement(self.FileMenu,label="New Project",accelerator='Ctrl+N',underline=0)
        self.OpenProjectDoer.AddMenuElement(self.FileMenu,label="Open Project",accelerator='Ctrl+O',underline=0)
        self.CloseProjectDoer.AddMenuElement(self.FileMenu,label='Close Project',underline=0)
        self.SaveProjectDoer.AddMenuElement(self.FileMenu,label="Save Project",accelerator='Ctrl+S',underline=0)
        self.SaveAsProjectDoer.AddMenuElement(self.FileMenu,label="Save Project As...",accelerator='Ctrl+Shift-S',underline=1)
        self.FileMenu.add_separator()
        self.MakeWritableDoer.AddMenuElement(self.FileMenu,label='Make Writable',underline=5)
        self.MakeReadOnlyDoer.AddMenuElement(self.FileMenu,label='Make Read Only',underline=5)
        self.FileMenu.add_separator()
        self.ClearProjectDoer.AddMenuElement(self.FileMenu,label="Clear Schematic",underline=1)
        self.FileMenu.add_separator()
        self.ExportNetListDoer.AddMenuElement(self.FileMenu,label="Export NetList",underline=0)
        self.ExportTpXDoer.AddMenuElement(self.FileMenu,label="Export LaTeX (TikZ)",underline=7)
        self.ExportPngDoer.AddMenuElement(self.FileMenu,label='Export Bitmap Image',underline=7)
        self.FileMenu.add_separator()
        self.ArchiveDoer.AddMenuElement(self.FileMenu,label='Archive Project',underline=5)
        self.ExtractArchiveDoer.AddMenuElement(self.FileMenu,label='Extract Archived Project',underline=1)
        self.FreshenArchiveDoer.AddMenuElement(self.FileMenu,label='Freshen Archived Project',underline=0)
        self.UnExtractArchiveDoer.AddMenuElement(self.FileMenu,label='Unextract Archived Project',underline=0)
        # the Regression submenu is omitted entirely when the feature is disabled
        if SignalIntegrity.App.Preferences['Features.Regression']:
            self.RegressionMenu=tk.Menu(self.FileMenu)
            self.FileMenu.add_cascade(label='Regression',menu=self.RegressionMenu,underline=0)
            self.GenerateRegressionDoer.AddMenuElement(self.RegressionMenu,label='Generate Regression Archive',underline=0)
            self.RunRegressionDoer.AddMenuElement(self.RegressionMenu,label='Run Regression Test',underline=0)
        # ------
        EditMenu=tk.Menu(self)
        TheMenu.add_cascade(label='Edit',menu=EditMenu,underline=0)
        self.UndoDoer.AddMenuElement(EditMenu,label="Undo",accelerator='Ctrl+Z', underline=0)
        self.RedoDoer.AddMenuElement(EditMenu,label="Redo",accelerator='Ctrl+Shift+Z',underline=0)
        EditMenu.add_separator()
        # ------
        self.DeleteSelectedDoer.AddMenuElement(EditMenu,label='Delete Selected',accelerator='Del',underline=0)
        self.DuplicateSelectedDoer.AddMenuElement(EditMenu,label='Duplicate Selected',accelerator='Ctrl+C',underline=1)
        self.CutSelectedDoer.AddMenuElement(EditMenu,label='Cut Selected',accelerator='Ctrl+tk.X',underline=0)
        self.PasteAnnotationDoer.AddMenuElement(EditMenu,label='Paste',accelerator='Ctrl+V',underline=0)
        # ------
        PartsMenu=tk.Menu(self)
        TheMenu.add_cascade(label='Parts',menu=PartsMenu,underline=0)
        self.AddPartDoer.AddMenuElement(PartsMenu,label='Add Part',underline=0)
        self.AddNetNameDoer.AddMenuElement(PartsMenu, label='Add Net Name',underline=4)
        self.AddPortDoer.AddMenuElement(PartsMenu,label='Add Port',underline=6)
        self.AddOutputProbeDoer.AddMenuElement(PartsMenu,label='Add Output Probe',underline=4)
        self.AddMeasureProbeDoer.AddMenuElement(PartsMenu,label='Add Measure Probe',underline=4)
        self.AddStimDoer.AddMenuElement(PartsMenu,label='Add Stim',underline=5)
        self.AddUnknownDoer.AddMenuElement(PartsMenu,label='Add Unknown',underline=4)
        self.AddSystemDoer.AddMenuElement(PartsMenu,label='Add System',underline=4)
        PartsMenu.add_separator()
        self.AddTextAnnotationDoer.AddMenuElement(PartsMenu,label='Add Text Box',underline=4)
        self.AddImageAnnotationDoer.AddMenuElement(PartsMenu,label='Add Image',underline=4)
        PartsMenu.add_separator()
        self.DeletePartDoer.AddMenuElement(PartsMenu,label='Delete Part',underline=0)
        PartsMenu.add_separator()
        self.EditPropertiesDoer.AddMenuElement(PartsMenu,label='Edit Properties',underline=0)
        self.DuplicatePartDoer.AddMenuElement(PartsMenu,label='Duplicate Part',accelerator='Ctrl+C',underline=0)
        self.RotatePartDoer.AddMenuElement(PartsMenu,label='Rotate Part',underline=0)
        self.FlipPartHorizontallyDoer.AddMenuElement(PartsMenu,label='Flip Horizontally',underline=5)
        self.FlipPartVerticallyDoer.AddMenuElement(PartsMenu,label='Flip Vertically',underline=5)
        self.ConvertPartDoer.AddMenuElement(PartsMenu,label='Convert Part',underline=0)
        # ------
        WireMenu=tk.Menu(self)
        TheMenu.add_cascade(label='Wires',menu=WireMenu,underline=0)
        self.AddWireDoer.AddMenuElement(WireMenu,label='Add Wire',underline=0)
        WireMenu.add_separator()
        self.DeleteVertexDoer.AddMenuElement(WireMenu,label='Delete Vertex',underline=7)
        self.DuplicateVertexDoer.AddMenuElement(WireMenu,label='Duplicate Vertex',underline=1)
        self.DeleteWireDoer.AddMenuElement(WireMenu,label='Delete Wire',underline=0)
        # ------
        ViewMenu=tk.Menu(self)
        TheMenu.add_cascade(label='View',menu=ViewMenu,underline=0)
        self.ZoomInDoer.AddMenuElement(ViewMenu,label='Zoom In',underline=5)
        self.ZoomOutDoer.AddMenuElement(ViewMenu,label='Zoom Out',underline=5)
        self.PanDoer.AddMenuElement(ViewMenu,label='Pan',underline=0)
        ViewMenu.add_separator()
        self.ViewPictureDoer.AddMenuElement(ViewMenu,label='View Embedded Picture',underline=0)
        self.showResultsDock=tk.BooleanVar(master=self,value=True)
        ViewMenu.add_checkbutton(label='View Docked Results',variable=self.showResultsDock,
                                 command=self.onViewDockedResults)
        # ------
        CalcMenu=tk.Menu(self)
        TheMenu.add_cascade(label='Calculate',menu=CalcMenu,underline=0)
        self.CalculationPropertiesDoer.AddMenuElement(CalcMenu,label='Calculation Properties',underline=12)
        self.PostProcessingDoer.AddMenuElement(CalcMenu,label='Post-Processing',underline=1)
        self.SParameterViewerDoer.AddMenuElement(CalcMenu,label='S-parameter Viewer',underline=12)
        CalcMenu.add_separator()
        self.CalculateSParametersDoer.AddMenuElement(CalcMenu,label='Calculate S-parameters',underline=0)
        self.SimulateDoer.AddMenuElement(CalcMenu,label='Simulate',underline=0)
        self.TransferParametersDoer.AddMenuElement(CalcMenu,label='Generate Transfer Parameters',underline=0)
        self.VirtualProbeDoer.AddMenuElement(CalcMenu,label='Virtual Probe',underline=9)
        self.DeembedDoer.AddMenuElement(CalcMenu,label='Deembed',underline=0)
        self.RLGCDoer.AddMenuElement(CalcMenu,label='RLGC Fit',underline=5)
        self.CalculateErrorTermsDoer.AddMenuElement(CalcMenu,label='Calculate Error Terms',underline=10)
        #self.CalculateSParametersFromNetworkAnalyzerModelDoer.AddMenuElement(CalcMenu,label='Calculate S-parameters from VNA Model')
        #self.SimulateNetworkAnalyzerModelDoer.AddMenuElement(CalcMenu,label='Simulate VNA Model')
        # ------
        VariablesMenu=tk.Menu(self)
        TheMenu.add_cascade(label='Variables',menu=VariablesMenu,underline=2)
        self.VariablesDoer.AddMenuElement(VariablesMenu,label='Schematic Variables',underline=10)
        self.EquationsDoer.AddMenuElement(VariablesMenu,label='Schematic Equations',underline=10)
        VariablesMenu.add_separator()
        self.ParameterizeDoer.AddMenuElement(VariablesMenu,label='Parameterize Schematic',underline=0)
        # ------
        self.pagesMenu=tk.Menu(TheMenu,tearoff=False,postcommand=self.UpdatePagesMenu)
        TheMenu.add_cascade(label='Pages',menu=self.pagesMenu,underline=2)
        self.pagesMenu.add_command(label='Add Page',underline=0,command=self.onAddSchematicPage)
        self.pagesMenu.add_command(label='Add Page from Project...',command=self.onAddSchematicPageFromProject)
        self.pagesMenu.add_command(label='Rename Page',underline=0,
                                   command=lambda:self.onRenameSchematicPage(SignalIntegrity.App.Project.activePage))
        self.pagesMenu.add_command(label='Delete Page',underline=0,
                                   command=lambda:self.onDeleteSchematicPage(SignalIntegrity.App.Project.activePage))
        self.pagesMenu.add_command(label='Duplicate Page',underline=1,
                                   command=lambda:self.onDuplicateSchematicPage(SignalIntegrity.App.Project.activePage))
        # ------
        HelpMenu=tk.Menu(self)
        TheMenu.add_cascade(label='Help',menu=HelpMenu,underline=0)
        self.HelpDoer.AddMenuElement(HelpMenu,label='Open Help File',underline=0)
        self.ControlHelpDoer.AddMenuElement(HelpMenu,label='Control Help',underline=0)
        self.SoftwareDocumentationDoer.AddMenuElement(HelpMenu,label='Software Documentation',underline=0)
        HelpMenu.add_separator()
        self.PreferencesDoer.AddMenuElement(HelpMenu,label='Preferences',underline=0)
        self.AboutDoer.AddMenuElement(HelpMenu,label='About',underline=0)
        # The Toolbar
        ToolBarFrame = tk.Frame(self)
        self.toolbarFrame=ToolBarFrame
        ToolBarFrame.pack(side=tk.TOP,fill=tk.X,expand=tk.NO)
        iconsdir=SignalIntegrity.App.IconsDir+''
        self.NewProjectDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'document-new-3.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.OpenProjectDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'document-open-2.gif',).Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.SaveProjectDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'document-save-2.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.MakeWritableDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'edit-3.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.MakeReadOnlyDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'eye.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        tk.Frame(ToolBarFrame,bd=2,relief=tk.SUNKEN).pack(side=tk.LEFT,fill=tk.X,padx=5,pady=5)
        self.AddPartDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'edit-add-2.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.DeleteSelectedDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'edit-delete-6.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.AddWireDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'draw-line-3.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.AddTextAnnotationDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'text-box.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.AddImageAnnotationDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'photo.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.DuplicateSelectedDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'edit-copy-3.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.PasteAnnotationDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'edit-paste.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.RotatePartDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'object-rotate-left-4.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.FlipPartHorizontallyDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'object-flip-horizontal-3.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.FlipPartVerticallyDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'object-flip-vertical-3.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        tk.Frame(ToolBarFrame,height=2,bd=2,relief=tk.RAISED).pack(side=tk.LEFT,fill=tk.X,padx=5,pady=5)
        self.ZoomInDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'zoom-in-3.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.ZoomOutDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'zoom-out-3.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.PanDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'edit-move.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        tk.Frame(ToolBarFrame,height=2,bd=2,relief=tk.RAISED).pack(side=tk.LEFT,fill=tk.X,padx=5,pady=5)
        self.CalculationPropertiesDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'tooloptions.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.CalculateDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'system-run-3.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        tk.Frame(ToolBarFrame,height=2,bd=2,relief=tk.RAISED).pack(side=tk.LEFT,fill=tk.X,padx=5,pady=5)
        self.SParameterViewerDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'sp-view.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        tk.Frame(ToolBarFrame,height=2,bd=2,relief=tk.RAISED).pack(side=tk.LEFT,fill=tk.X,padx=5,pady=5)
        self.VariablesDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'variables-view.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.EquationsDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'equations-view.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        tk.Frame(ToolBarFrame,height=2,bd=2,relief=tk.RAISED).pack(side=tk.LEFT,fill=tk.X,padx=5,pady=5)
        self.HelpDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'help-contents-5.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        self.ControlHelpDoer.AddToolBarElement(ToolBarFrame,iconfile=iconsdir+'help-3.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO)
        # ------
        UndoFrame=tk.Frame(ToolBarFrame)
        UndoFrame.pack(side=tk.RIGHT,fill=tk.NONE,expand=tk.NO,anchor=tk.E)
        self.UndoDoer.AddToolBarElement(UndoFrame,iconfile=iconsdir+'edit-undo-3.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO,anchor=tk.E)
        self.RedoDoer.AddToolBarElement(UndoFrame,iconfile=iconsdir+'edit-redo-3.gif').Pack(side=tk.LEFT,fill=tk.NONE,expand=tk.NO,anchor=tk.E)

        SignalIntegrity.App.Project=ProjectFile().New()

        style=ttk.Style(self.root)
        style.configure('Project.TNotebook',tabposition='wn')
        self.projectTabs=ttk.Notebook(self,style='Project.TNotebook',width=1)
        self.projectTabs.pack(side=tk.LEFT,fill=tk.Y)
        self.projectTabs.bind('<<NotebookTabChanged>>',self.onSelectProjectTab)
        self.projectTabs.bind('<Button-3>',self.onProjectTabMenu)
        self.projectTabMenu=tk.Menu(self.projectTabs,tearoff=False)
        self.refreshingProjectTabs=False

        # The Drawing (which contains the schecmatic)
        self.pageBar=ttk.Frame(self,padding=(8,0))
        self.pageBar.pack(side=tk.TOP,fill=tk.X)
        self.StyleSchematicTabs()
        self.pageTabs=ttk.Notebook(self.pageBar,style='Schematic.TNotebook',height=1)
        self.pageTabs.bind('<<NotebookTabChanged>>',self.onSelectSchematicPage)
        self.pageTabs.bind('<ButtonPress-1>',self.onSchematicTabPress)
        self.pageTabs.bind('<B1-Motion>',self.onSchematicTabDrag)
        self.pageTabs.bind('<ButtonRelease-1>',self.onSchematicTabRelease)
        self.pageTabs.bind('<Button-3>',self.onSchematicTabMenu)
        self.pageTabPress=None
        self.pageTabSpace=ttk.Frame(self.pageBar,width=24)
        self.pageTabSpace.pack(side=tk.RIGHT,fill=tk.BOTH,expand=True)
        self.pageTabSpace.bind('<Button-3>',self.onSchematicTabMenu)
        self.pageMenu=tk.Menu(self.pageBar,tearoff=False)
        self.pageTabs.pack(side=tk.LEFT)
        self.statusbar.pack(side=tk.BOTTOM,fill=tk.X)
        self.resultsDock=ResultsDock(self)
        self.Drawing=Drawing(self,self)
        self.Drawing.pack(side=tk.TOP,fill=tk.BOTH,expand=tk.YES)
        self.Drawing.InitFromProject()

        self.root.bind('<Key>',self.onKey)


        if pwd == None:
            pwd = SignalIntegrity.App.Preferences['ProjectFiles.Encryption.Password']
            if pwd in ['','None',None]:
                pwd = None
        ending = SignalIntegrity.App.Preferences['ProjectFiles.Encryption.Ending']
        if ending in ['','None',None]:
            ending = '$'
            SignalIntegrity.App.Preferences['ProjectFiles.Encryption.Ending'] = ending
            SignalIntegrity.App.Preferences.SaveToFile()

        Encryption(pwd=pwd,ending=ending)

        # The Simulator Dialog
        self.simulator = Simulator(self)
        self.networkanalyzersimulator = NetworkAnalyzerSimulator(self)
        self.fileparts=FileParts()

        # The edit history (for undo)
        self.history=History(self)

        self.bind('<Configure>',self.onResize)

        CalculationProperty.labelWidth=40

        if projectFileName is None:
            projectFileName = SignalIntegrity.App.Preferences.GetLastFileOpened()

        if not projectFileName == None:
            try:
                fileparts=FileParts(projectFileName)
                ext=fileparts.fileext
                if ext in ['.si','']:
                    self.OpenProjectFile(projectFileName,False,args)
                elif ext in ['.siz']:
                    self.ExtractArchive(projectFileName,args)
            except:
                self.onClearSchematic()
                self.Drawing.stateMachine.NoProject(True)

        self.UpdateRecentProjectsMenu()

        # if a project was not opened and a file was supplied, try to open as an s-parameter file
        deiconify=True # assume s-parameter viewer will not run standalone
        if not projectFileName == None:
            if self.Drawing.stateMachine.state == 'NoProject':
                fileparts=FileParts(projectFileName)
                ext=fileparts.fileext
                if ext=='.cal':
                    self.calibration=self.OpenCalibrationFile(fileparts.FullFilePathExtension())
                    self.ViewCalibration(self.calibration)
                elif len(ext) >= 4: # for '.sXp' at the minimum
                    isSpFile=False
                    if (ext[0:2] == '.s') and (ext[-1] == 'p'):
                        try:
                            int(ext[2:-1])
                            isSpFile=True
                        except:
                            pass
                    if isSpFile:
                        deiconify=False # since running standalone
                        import SignalIntegrity.Lib as si
                        try:
                            sp=si.sp.SParameterFile(fileparts.FullFilePathExtension())
                        except:
                            messagebox.showerror('S-parameters','s-parameters cannot be viewed')
                            return
                        spd=SParametersDialog(self,sp,fileparts.FullFilePathExtension(),standalone=True)

        if deiconify:
            self.root.deiconify()

        if self.external:
# originally, I wanted this as a dialog or tool window.  This means that the dialog appears, it is resizable
# but unfortunately not maximizable, and could not be minimized.  This had a bad side effect of not appearing
# as an icon in the system tray, and sometimes I simply could no longer find the dialog.  This really sucked
# so I now do something that has annoying, but tolerable side effects.  Now, if the window is external (meaning
# another application is waiting for it to close to continue), the window appears like a normal window (can be
# resized, maximized, and closed.  It looks like it can be minimized, but I try to catch the minimization.  An
# unfortunate side effect is that I catch the window minimization after it has been minimized!  So, if the window
# has been minimized, I simply restore it.  It's a bit weird, but works okay on windows.
            import platform
            thisOS=platform.system()
            if thisOS == 'Linux':
                self.root.attributes('-type','dialog')
                self.root.attributes('-topmost',True)
            elif thisOS == 'Windows':
                self.root.bind('<Unmap>', self.onMinimize)
                self.root.attributes('-topmost',True)
                self.root.lift()
                self.root.focus_force()
                self.root.after(100,lambda: self.root.attributes('-topmost',False))

        if runMainLoop:
            self.root.mainloop()

    def onMinimize(self,event):
        if not self.root.winfo_viewable():
            self.root.deiconify()

    def onResize(self,event):
        if SignalIntegrity.App.Project is not None:
            SignalIntegrity.App.Project['Drawing.DrawingProperties.Geometry']=self.Drawing.ProjectGeometry()

    def onKey(self,event):
        if self.calculationDepth:
            return
#       print "pressed", repr(event.keycode), repr(event.keysym)
        if self.readOnly:
            return
        if event.keysym == 'Delete': # delete
            self.Drawing.DeleteSelected()

    def onUndo(self):
        self.history.Undo()
        self.Drawing.DrawSchematic()

    def onRedo(self):
        self.history.Redo()
        self.Drawing.DrawSchematic()

    def onReadProjectFromFile(self):
        if not self.CheckSaveCurrentProject():
            return

        filename=AskOpenFileName(filetypes=[('si', '.si')],
                                 initialdir=self.fileparts.AbsoluteFilePath(),
                                 initialfile=self.fileparts.FileNameWithExtension('.si'))
        if filename is None:
            return
        self.OpenProjectFile(filename)

    @staticmethod
    def SameValue(one,other):
        """compares values that may be strings or numbers, so '1e9' and 1000000000.0 match"""
        try:
            return float(one)==float(other)
        except (TypeError,ValueError):
            return str(one)==str(other)

    def SetVariables(self,args,reportMissing=False):
        variableNames = SignalIntegrity.App.Project['Variables'].Names()
        calculationProperties = SignalIntegrity.App.Project['CalculationProperties']
        calculationPropertyNames = calculationProperties.dict.keys()
        # if an end frequency and frequency points are passed in, but not an underlying type, then assume the underlying
        # type is linear
        if all([prop in args.keys() for prop in ['EndFrequency','FrequencyPoints']]) and not 'UnderlyingType' in args.keys():
            args['UnderlyingType'] = 'Linear'
        self.argsChangedProject=False
        for key in args.keys():
            if key in variableNames:
                variable=SignalIntegrity.App.Project['Variables.Items'][variableNames.index(key)]
                if not self.SameValue(variable['Value'],args[key]):
                    self.argsChangedProject=True
                variable['Value']=args[key]
            elif key in calculationPropertyNames:
                if not self.SameValue(calculationProperties[key],args[key]):
                    self.argsChangedProject=True
                calculationProperties.SetValue(key,args[key])
            elif reportMissing:
                print('variable '+key+' not in project')
        calculationProperties.CalculateOthersFromBaseInformation()

    def ReadOnly(self):
        return self.readOnly

    def ProjectChanged(self):
        """whether the project in memory differs from the file on disk"""
        if self.fileparts.filename=='':
            return True
        filename=os.path.join(self.fileparts.AbsoluteFilePath(),self.fileparts.FileNameWithExtension(ext='.si'))
        return SignalIntegrity.App.Project.CheckFileChanged(filename)

    def ResolveReadOnly(self,explicit):
        """an explicit request wins over the project's own setting, which wins over the preference"""
        if explicit is not None:
            return bool(explicit)
        if SignalIntegrity.App.Project['ProjectProperties.ReadOnly']:
            return True
        return bool(SignalIntegrity.App.Preferences['ProjectFiles.OpenProjectsReadOnly'])

    def SetTitle(self):
        if self.fileparts.filename=='':
            self.root.title('SignalIntegrity')
            return
        self.root.title('SignalIntegrity: '+self.fileparts.FileNameTitle()+
                        (' (Archive)' if Archive.InAnArchive(self.fileparts.FullFilePathExtension()) else '')+
                        (' (Read Only)' if self.readOnly else ''))

    def SetReadOnly(self,readOnly):
        self.readOnly=bool(readOnly)
        self.Drawing.InstallStateMachine()
        self.RefreshSchematicPages()
        self.SetTitle()
        self.Drawing.stateMachine.Nothing(True)

    def onMakeWritable(self):
        if not self.readOnly:
            return
        # only offer the choice when the passed-in arguments actually differ from the schematic's defaults
        if self.argsChangedProject:
            choice=self.MakeWritableChoice()
            if choice is None:
                return
            if choice == 'default':
                self.OpenProjectFile(self.fileparts.FullFilePathExtension('.si'),args={},readOnly=False,
                                     discardResults=True,preserveResults=True)
                return
        self.saveBlockedByArgs=False
        self.readOnly=False
        self.Drawing.InstallStateMachine()
        self.RefreshSchematicPages()
        self.SetTitle()
        self.Drawing.stateMachine.Nothing(True)
        self.history.Event('make writable')
        self.statusbar.set('Schematic is now writable')

    def MakeWritableChoice(self):
        dialog=tk.Toplevel(self.root)
        dialog.title('Make Writable')
        dialog.transient(self.root)
        dialog.resizable(False,False)
        choice=[None]
        message=tk.Frame(dialog)
        message.pack(padx=15,pady=(15,8))
        IconLabel(message,iconfile=SignalIntegrity.App.IconsDir+'dialog-question.png').pack(side=tk.LEFT,padx=(0,10))
        tk.Label(message,text='Choose the schematic to edit:').pack(side=tk.LEFT)
        buttons=tk.Frame(dialog)
        buttons.pack(padx=15,pady=(0,15))
        def select(value):
            choice[0]=value
            dialog.destroy()
        tk.Button(buttons,text='Keep Arguments Passed In\n(for temporary changes)',command=lambda: select('keep')).pack(side=tk.LEFT,padx=3)
        tk.Button(buttons,text='Restore Schematic to Default\n(for permanent changes)',command=lambda: select('default')).pack(side=tk.LEFT,padx=3)
        tk.Button(buttons,text='Cancel',command=dialog.destroy).pack(side=tk.LEFT,padx=3)
        dialog.protocol('WM_DELETE_WINDOW',dialog.destroy)
        dialog.grab_set()
        dialog.wait_window()
        return choice[0]

    def onMakeReadOnly(self):
        if self.readOnly:
            return
        # unsaved edits still prompt for saving after making the project read-only
        self.dirtyBeforeResults=self.ProjectChanged()
        self.SetReadOnly(True)
        self.statusbar.set('Schematic is now read only')

    @contextmanager
    def OpeningProjectMessage(self):
        message=InformationMessage(self,'Opening Project',
            'Opening project file: '+self.fileparts.FileNameWithExtension()+'\n Please wait.....',
            topmost=True)
        try:
            yield message
        finally:
            message.destroy()

    def OpenProjectFile(self,filename,showError=True,args={},readOnly=None,discardResults=False,preserveResults=False):
        if filename is None:
            filename=''
        if isinstance(filename,tuple):
            filename=''
        filename=str(filename)
        if filename=='':
            return

        if not preserveResults:
            self.simulator.DeleteDialogs()

        try:
            cd=os.getcwd()
            self.fileparts=FileParts(filename)
            os.chdir(self.fileparts.AbsoluteFilePath())
            self.fileparts=FileParts(filename)
            with self.OpeningProjectMessage():
                SignalIntegrity.App.Project=ProjectFile().Read(self.fileparts.FullFilePathExtension('.si'))
                if not preserveResults:
                    self.projectResults={}
                if discardResults:
                    SignalIntegrity.App.Project['SavedResults']=''
                self.openArgs=dict(args)
                self.SetVariables(args, reportMissing=True)
                self.readOnly=self.ResolveReadOnly(self.readOnlyRequested if readOnly is None else readOnly)
                self.saveBlockedByArgs=self.readOnly and bool(self.openArgs)
                savedResults=SignalIntegrity.App.Project['SavedResults']
                if savedResults and not self.argsChangedProject:
                    from SignalIntegrity.App.ResultPersistence import LoadProjectResults
                    savedResults=LoadProjectResults(SignalIntegrity.App.Project)
                    if isinstance(savedResults,Result):
                        savedResults=[savedResults]
                    elif savedResults is None:
                        savedResults=[]
                else:
                    savedResults=[]
                if not preserveResults:
                    self.resultsDock.Clear()
                self.dirtyBeforeResults=False
                project=SignalIntegrity.App.Project
                # Older multipage files already included the strip, even without the flag.
                legacyGeometry=not (project['GeometryIncludesTabs'] or project['Pages'] or
                                    project['FirstPageName']!='Main')
                self.Drawing.InitFromProject(addTabHeight=legacyGeometry)
                if not preserveResults:
                    if savedResults:
                        from SignalIntegrity.App.ResultPersistence import ResultReadErrors,DiscardProjectResults
                        try:
                            self.resultsDock.SetResults(savedResults)
                        except ResultReadErrors as error:
                            DiscardProjectResults(project,error)
                            self.resultsDock.Clear()
                            savedResults=[]
                    else:
                        self.resultsDock.SetResults([])
                    if savedResults and not self.resultsDock.expanded:
                        self.resultsDock.Toggle()
                    self.RememberProjectResults()
            self.AnotherFileOpened(self.fileparts.FullFilePathExtension('.si'))
            self.Drawing.stateMachine.Nothing()
            self.history.Event('read project')
            self.SetTitle()
        except:
            os.chdir(cd)
            if showError:
                messagebox.showerror('Project File:',self.fileparts.FileNameWithExtension()+' could not be opened')

    def onNewProject(self):
        if not self.CheckSaveCurrentProject():
            return
        filename=AskSaveAsFilename(filetypes=[('si', '.si')],
                                   defaultextension='.si',
                                   initialdir=self.fileparts.AbsoluteFilePath(),
                                   title='new project file')
        if filename is None:
            return

        self.simulator.DeleteDialogs()
        self.resultsDock.Clear()
        self.dirtyBeforeResults=False
        self.projectResults={}

        SignalIntegrity.App.Project=ProjectFile().New()
        SignalIntegrity.App.Project['Drawing.DrawingProperties.Grid']=SignalIntegrity.App.Preferences['Appearance.InitialGrid']
        self.readOnly=False
        self.openArgs={}
        self.saveBlockedByArgs=False
        self.argsChangedProject=False
        self.Drawing.InstallStateMachine()
        self.Drawing.InitFromProject()
        self.Drawing.DrawSchematic()
        self.history.Event('new project')
        self.SaveProjectToFile(filename)

    def UpdatePagesMenu(self):
        project=SignalIntegrity.App.Project
        editable=project is not None and bool(self.fileparts.filename) and not self.ReadOnly()
        state='normal' if editable else 'disabled'
        self.pagesMenu.entryconfigure('Add Page',state=state)
        self.pagesMenu.entryconfigure('Add Page from Project...',state=state)
        self.pagesMenu.entryconfigure('Rename Page',state=state)
        self.pagesMenu.entryconfigure('Duplicate Page',state=state)
        self.pagesMenu.entryconfigure('Delete Page',
                                      state='normal' if editable and project['Pages'] else 'disabled')

    def RefreshProjectTabs(self):
        project=SignalIntegrity.App.Project
        names=[item['Name'] for item in project['Projects']]
        self.refreshingProjectTabs=True
        try:
            tabs=self.projectTabs.tabs()
            if [self.projectTabs.tab(tab,'text') for tab in tabs] != names:
                for tab in tabs:
                    self.projectTabs.nametowidget(tab).destroy()
                for name in names:
                    self.projectTabs.add(ttk.Frame(self.projectTabs),text=name)
            self.projectTabs.select(project['Selected'])
        finally:
            self.refreshingProjectTabs=False

    def onSelectProjectTab(self,event):
        if self.refreshingProjectTabs:
            return
        selected=self.projectTabs.select()
        project=SignalIntegrity.App.Project
        if not selected or project is None or self.Drawing.stateMachine is None:
            return
        index=self.projectTabs.index(selected)
        if index == project['Selected'] or index >= len(project['Projects']):
            return
        self.Drawing.stateMachine.Nothing()
        self.Drawing.pendingPageImport=None
        self.RememberProjectResults()
        project.Write(self)
        project.SelectProject(index)
        self.Drawing.InitFromProject(resize=False)
        self.RestoreProjectResults()
        self.Drawing.stateMachine.Nothing(force=True)

    def onProjectTabMenu(self,event):
        if self.ReadOnly() or not self.fileparts.filename:
            return
        clicked=self.projectTabs.tk.call(self.projectTabs._w,'identify','tab',event.x,event.y)
        self.projectTabMenu.delete(0,tk.END)
        self.projectTabMenu.add_command(label='New Project Tab...',command=self.onAddProjectTab)
        self.projectTabMenu.add_command(label='Import Project Tab...',command=self.onImportProjectTab)
        if clicked != '':
            index=int(clicked)
            self.projectTabMenu.add_command(label='Save Project Tab to File...',
                command=lambda:self.onSaveProjectTab(index))
            self.projectTabMenu.add_command(label='Delete Project Tab',
                command=lambda:self.onDeleteProjectTab(index),
                state='normal' if len(SignalIntegrity.App.Project['Projects']) > 1 else 'disabled')
        try:
            self.projectTabMenu.tk_popup(event.x_root,event.y_root)
        finally:
            self.projectTabMenu.grab_release()

    def onSaveProjectTab(self,index):
        if self.ReadOnly() or not self.fileparts.filename:
            return
        project=SignalIntegrity.App.Project
        name=project['Projects'][index]['Name']
        filename=AskSaveAsFilename(parent=self.root,filetypes=[('si','.si')],defaultextension='.si',
                                   initialdir=self.fileparts.AbsoluteFilePath(),initialfile=name+'.si',
                                   title='Save project tab')
        if filename is None:
            return
        filename=os.path.abspath(filename)
        current=os.path.abspath(self.fileparts.FullFilePathExtension('.si'))
        if os.path.normcase(os.path.realpath(filename)) == os.path.normcase(os.path.realpath(current)):
            messagebox.showerror('Save Project Tab','Choose a different file from the current project.',parent=self.root)
            return
        try:
            project.WriteTab(self,index,filename)
        except (OSError,ValueError,TypeError) as error:
            messagebox.showerror('Save Project Tab','Could not save project:\n'+str(error),parent=self.root)
            return
        self.statusbar.set('Project tab saved')

    def onAddProjectTab(self):
        if self.ReadOnly() or not self.fileparts.filename:
            return
        name=simpledialog.askstring('New Project Tab','Project name:',parent=self.root)
        if name is None or not name.strip():
            return
        project=SignalIntegrity.App.Project
        self.Drawing.stateMachine.Nothing()
        self.Drawing.pendingPageImport=None
        self.RememberProjectResults()
        project.Write(self)
        index=project.AddProject(name=name.strip())
        project.SelectProject(index)
        self.Drawing.InitFromProject(resize=False)
        self.RestoreProjectResults()
        self.Drawing.stateMachine.Nothing(force=True)
        self.history.Event('add project tab')

    def onImportProjectTab(self):
        if self.ReadOnly() or not self.fileparts.filename:
            return
        filename=AskOpenFileName(parent=self.root,filetypes=[('si','.si')],
                                 initialdir=self.fileparts.AbsoluteFilePath(),title='Import project tab')
        if filename is None:
            return
        try:
            filename=os.path.abspath(filename)
            text=Encryption().ReadEncryptedLines(filename,split=False)
            if ET.fromstring(''.join(text)).tag not in ('Project','SignalIntegrity'):
                raise ValueError('not a SignalIntegrity project')
            source=ProjectFile().FromText(text)
            sourceIndexes=[0]
            if len(source['Projects']) > 1:
                sourceIndexes=ProjectImportOptionsDialog(
                    self.root,[item['Name'] for item in source['Projects']]).result
            if not sourceIndexes:
                return
            prepared=[]
            for sourceIndex in sourceIndexes:
                item=source.ExtractProject(sourceIndex)
                self.RebasePageFilePaths(item['Projects'][0],os.path.dirname(filename),
                                         self.fileparts.AbsoluteFilePath())
                name=item['Projects'][0]['Name']
                if name == 'Main':
                    name=os.path.splitext(os.path.basename(filename))[0]
                prepared.append((item,name))
        except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError,NameError,ET.ParseError) as error:
            messagebox.showerror('Import Project','Could not import project:\n'+str(error),parent=self.root)
            return
        project=SignalIntegrity.App.Project
        self.Drawing.stateMachine.Nothing()
        self.Drawing.pendingPageImport=None
        self.RememberProjectResults()
        project.Write(self)
        for item,name in prepared:
            index=project.ImportProject(item,name=name)
        project.SelectProject(index)
        self.Drawing.InitFromProject(resize=False)
        self.RestoreProjectResults()
        self.Drawing.stateMachine.Nothing(force=True)
        self.history.Event('import project tab')

    def onDeleteProjectTab(self,index):
        if self.ReadOnly() or not self.fileparts.filename:
            return
        project=SignalIntegrity.App.Project
        if len(project['Projects']) <= 1:
            return
        name=project['Projects'][index]['Name']
        if not messagebox.askyesno('Delete Project Tab','Delete project "'+name+'"?',parent=self.root):
            return
        self.Drawing.stateMachine.Nothing()
        self.Drawing.pendingPageImport=None
        self.RememberProjectResults()
        project.Write(self)
        project.DeleteProject(index)
        self.Drawing.InitFromProject(resize=False)
        self.RestoreProjectResults()
        self.Drawing.stateMachine.Nothing(force=True)
        self.history.Event('delete project tab')

    def RefreshSchematicPages(self):
        project=SignalIntegrity.App.Project
        names=project.PageNames()
        tabs=self.pageTabs.tabs()
        if [self.pageTabs.tab(tab,'text') for tab in tabs] != names:
            for tab in tabs:
                self.pageTabs.nametowidget(tab).destroy()
            for name in names:
                self.pageTabs.add(ttk.Frame(self.pageTabs),text=name)
        self.pageTabs.select(project.activePage)

    def onSelectSchematicPage(self,event):
        selected=self.pageTabs.select()
        project=SignalIntegrity.App.Project
        if not selected or project is None or self.Drawing.stateMachine is None:
            return
        index=self.pageTabs.index(selected)
        if index != project.activePage and index < len(project.PageNames()):
            self.ShowSchematicPage(index)

    def SchematicTabAt(self,event):
        index=self.pageTabs.tk.call(self.pageTabs._w,'identify','tab',event.x,event.y)
        return int(index) if index != '' else None

    def onSchematicTabMenu(self,event):
        if self.ReadOnly() or not self.fileparts.filename:
            return
        index=self.SchematicTabAt(event) if event.widget is self.pageTabs else None
        self.pageMenu.delete(0,tk.END)
        if index is None:
            self.pageMenu.add_command(label='Add Page',command=self.onAddSchematicPage)
            self.pageMenu.add_command(label='Add Page from Project...',command=self.onAddSchematicPageFromProject)
        else:
            self.pageMenu.add_command(label='Rename Page',command=lambda:self.onRenameSchematicPage(index))
            self.pageMenu.add_command(label='Delete Page',command=lambda:self.onDeleteSchematicPage(index),
                                      state='normal' if len(self.pageTabs.tabs()) > 1 else 'disabled')
            self.pageMenu.add_command(label='Duplicate Page',command=lambda:self.onDuplicateSchematicPage(index))
            self.pageMenu.add_command(label='Import Page from Project...',command=lambda:self.onImportSchematicPage(index))
            self.pageMenu.add_command(label='Save Page to Project...',command=lambda:self.onSaveSchematicPage(index))
        try:
            self.pageMenu.tk_popup(event.x_root,event.y_root)
        finally:
            self.pageMenu.grab_release()

    def onSchematicTabPress(self,event):
        index=self.SchematicTabAt(event)
        if not self.ReadOnly() and index is not None and len(self.pageTabs.tabs()) > 1:
            self.pageTabPress=(index,event.x)
            return 'break'

    def onSchematicTabDrag(self,event):
        if self.pageTabPress is not None:
            if abs(event.x-self.pageTabPress[1]) >= 5:
                self.pageTabs.configure(cursor='fleur')
            return 'break'

    def onSchematicTabRelease(self,event):
        if self.pageTabPress is None:
            return
        source,startX=self.pageTabPress
        self.pageTabPress=None
        self.pageTabs.configure(cursor='')
        if self.ReadOnly():
            return 'break'
        destination=self.SchematicTabAt(event)
        space=self.pageTabSpace
        x=event.x_root-space.winfo_rootx()
        y=event.y_root-space.winfo_rooty()
        if destination is None and 0 <= x < space.winfo_width() and 0 <= y < space.winfo_height():
            destination=len(self.pageTabs.tabs())-1
        if destination is not None:
            if abs(event.x-startX) < 5 or destination == source:
                if destination == source:
                    self.pageTabs.select(source)
            else:
                project=SignalIntegrity.App.Project
                project.Write(self)
                project.MovePage(source,destination)
                self.ShowSchematicPage(project.activePage,save=False)
                self.history.Event('reorder pages')
        return 'break'

    def ShowSchematicPage(self,index,save=True,newPage=None):
        project=SignalIntegrity.App.Project
        clipboardState=None if self.ReadOnly() else self.Drawing.stateMachine.ClipboardState()
        if save and newPage is None:
            stateMachine=self.Drawing.stateMachine
            if not self.ReadOnly() and stateMachine.state != 'Nothing':
                self.Drawing.schematic.Consolidate()
            stateMachine.UnselectAllDevices()
            stateMachine.UnselectAllWires()
            self.Drawing.schematic.SelectPage(index)
            self.RefreshSchematicPages()
        else:
            if save and not self.ReadOnly():
                self.Drawing.stateMachine.Nothing()
                project.Write(self)
            if newPage is not None:
                pages=project['Pages'][:]
                pages.insert(index-1,newPage)
                project['Pages']=pages
            project.activePage=index
            self.Drawing.InitFromProject(resize=False)
        self.Drawing.stateMachine.Nothing(force=True)
        if clipboardState is not None:
            self.Drawing.stateMachine.state=clipboardState
            self.Drawing.stateMachine.ForceIntializeState()

    def onAddSchematicPage(self):
        if self.ReadOnly() or not self.fileparts.filename:
            return
        from SignalIntegrity.App.ProjectFile import SchematicPageConfiguration
        project=SignalIntegrity.App.Project
        name=simpledialog.askstring('Add Page','Page name:',parent=self.root,
                                    initialvalue='Page '+str(len(project.PageNames())+1))
        if name is None or not name.strip():
            return
        page=SchematicPageConfiguration()
        page['Name']=name.strip()
        page['Drawing.DrawingProperties.Grid']=SignalIntegrity.App.Preferences['Appearance.InitialGrid']
        page['Drawing.DrawingProperties.Geometry']=self.Drawing.ProjectGeometry()
        self.ShowSchematicPage(len(project['Pages'])+1,newPage=page)
        self.history.Event('add page')

    @staticmethod
    def RebasePageFilePaths(node,sourceDir,targetDir):
        from SignalIntegrity.App.ProjectFileBase import XMLConfiguration,XMLProperty

        def rebase(value):
            if not isinstance(value,str) or not value or value == 'None' or value.startswith('='):
                return value
            absolute=os.path.abspath(os.path.join(sourceDir,value))
            try:
                return os.path.relpath(absolute,targetDir)
            except ValueError:
                return absolute

        if isinstance(node,XMLConfiguration):
            if 'Type' in node.dict and 'Value' in node.dict and node['Type']=='file' and node['Keyword']!='wfprojname':
                node['Value']=rebase(node['Value'])
            for child in node.dict.values():
                SignalIntegrityApp.RebasePageFilePaths(child,sourceDir,targetDir)
        elif isinstance(node,XMLProperty):
            field=getattr(node,'configurationField',None)
            if field is not None and field.reference:
                return
            if node.dict.get('type') == 'file':
                node['value']=rebase(node.GetValue())
            elif isinstance(node.GetValue(),list):
                for child in node.GetValue():
                    SignalIntegrityApp.RebasePageFilePaths(child,sourceDir,targetDir)

    def ReadSchematicPageFromProject(self):
        from SignalIntegrity.App.Device import DeviceFromProject
        filename=AskOpenFileName(parent=self.root,filetypes=[('si','.si')],
                                 initialdir=self.fileparts.AbsoluteFilePath(),title='Import page from project')
        if filename is None:
            return None
        try:
            filename=os.path.abspath(filename)
            text=Encryption().ReadEncryptedLines(filename,split=False)
            if ET.fromstring(''.join(text)).tag not in ('Project','SignalIntegrity'):
                raise ValueError('not a SignalIntegrity project')
            source=ProjectFile().FromText(text)
            options=self.SelectPageImportOptions()
            if options is None:
                return None
            drawing=copy.deepcopy(source.PageDrawings()[0])
            self.RebasePageFilePaths(drawing,os.path.dirname(filename),
                                     self.fileparts.AbsoluteFilePath())
            devices=[DeviceFromProject(device).result for device in drawing['Schematic.Devices']]
            for device in devices:
                for prop in device.propertiesList:
                    self.RebasePageFilePaths(prop,os.path.dirname(filename),self.fileparts.AbsoluteFilePath())
            variables=copy.deepcopy(source['Variables.Items']) if options[0] else []
            for variable in variables:
                self.RebasePageFilePaths(variable,os.path.dirname(filename),self.fileparts.AbsoluteFilePath())
            equations=source['Equations'].GetTextString() if options[1] else ''
        except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError,NameError,ET.ParseError) as error:
            messagebox.showerror('Import Page','Could not import project:\n'+str(error),parent=self.root)
            return None
        if not self.ValidatePageImportVariables(variables):
            return None
        return drawing,devices,variables,equations

    def SelectPageImportOptions(self):
        return PageImportOptionsDialog(self.root,title='Import Page').result

    def ValidatePageImportVariables(self,variables):
        names={variable['Name'] for variable in SignalIntegrity.App.Project['Variables.Items']}
        duplicates=set()
        for variable in variables:
            name=variable['Name']
            if name in names:
                duplicates.add(name)
            names.add(name)
        if duplicates:
            messagebox.showerror('Import Page',
                                 'Duplicate system variable names: '+', '.join(sorted(duplicates)),
                                 parent=self.root)
            return False
        return True

    def ApplyPageImport(self,devices,variables,equations):
        if not self.ValidatePageImportVariables(variables):
            return False
        project=SignalIntegrity.App.Project
        original=project['Variables.Items'][:]
        project['Variables.Items']=original+variables
        from SignalIntegrity.App.ConfigurationProperty import DeviceConfigurations,BindConfiguration
        try:
            for device in devices:
                for configuration in DeviceConfigurations(device):
                    if hasattr(configuration,'configurationFields'):
                        BindConfiguration(configuration,project['Variables'],device['ref'].GetValue())
            self.AssignImportedPageIdentifiers(devices,{variable['Name'] for variable in variables})
        except (ValueError,TypeError) as error:
            project['Variables.Items']=original
            messagebox.showerror('Import Page','Could not assign imported identifiers:\n'+str(error),parent=self.root)
            return False
        if equations:
            current=project['Equations'].GetTextString()
            project['Equations'].PutTextString(current+'\n'+equations if current else equations)
        for device in devices:
            for configuration in DeviceConfigurations(device):
                if hasattr(configuration,'configurationFields'):
                    BindConfiguration(configuration,project['Variables'],device['ref'].GetValue())
        return True

    def AssignImportedPageIdentifiers(self,devices,importedVariableNames=None):
        from SignalIntegrity.App.ProjectFileBase import XMLConfiguration,XMLProperty
        existing=self.Drawing.schematic.CircuitDevices()
        refs={device['ref'].GetValue() for device in existing if device['ref'] is not None}
        reserved=refs | {device['ref'].GetValue() for device in devices if device['ref'] is not None}
        ports={kind:{int(device['pn'].GetValue()) for device in existing
                     if device['partname'].GetValue()==kind}
               for kind in ('Port','NetworkAnalyzerStimulus')}
        renamed={}
        for device in devices:
            ref=device['ref']
            if ref is not None:
                original=ref.GetValue()
                if original not in (None,'') and original in refs:
                    default=device['defref']
                    pattern=default.GetValue() if default is not None else None
                    if not pattern or '?' not in pattern:
                        pattern=original+'_copy?'
                    number=1
                    while pattern.replace('?',str(number)) in reserved:
                        number+=1
                    ref.SetValueFromString(pattern.replace('?',str(number)))
                    renamed[original]=ref.GetValue()
                    reserved.add(ref.GetValue())
                refs.add(ref.GetValue())
            kind=device['partname'].GetValue()
            if kind in ports:
                number=int(device['pn'].GetValue())
                if number in ports[kind]:
                    number=1
                    while number in ports[kind]:
                        number+=1
                    device['pn'].SetValueFromString(str(number))
                ports[kind].add(number)

        def updateProbeNames(node):
            if isinstance(node,XMLConfiguration):
                if 'ProbeName' in node.dict and node['ProbeName'] in renamed:
                    value=renamed[node['ProbeName']]
                    field=getattr(node.dict['ProbeName'],'configurationField',None)
                    if field is not None and field.reference:
                        variables=SignalIntegrity.App.Project['Variables']
                        name=field.reference
                        while True:
                            if importedVariableNames is None or name not in importedVariableNames:
                                raise field.Error('renaming a bound probe requires importing its system variable ='+name)
                            variable=variables.VariableByName(name)
                            entry=variable['Value']
                            if not entry.startswith('='):
                                variable['Value']=value
                                break
                            name=entry[1:]
                    else:
                        node['ProbeName']=value
                for child in node.dict.values():
                    updateProbeNames(child)
            elif isinstance(node,XMLProperty) and isinstance(node.GetValue(),list):
                for child in node.GetValue():
                    updateProbeNames(child)

        if renamed:
            for device in devices:
                configs=device.configuration if isinstance(device.configuration,list) else [device.configuration]
                for config in configs:
                    updateProbeNames(config)

    def onAddSchematicPageFromProject(self):
        if self.ReadOnly() or not self.fileparts.filename:
            return
        imported=self.ReadSchematicPageFromProject()
        if imported is None:
            return
        drawing,devices,variables,equations=imported
        project=SignalIntegrity.App.Project
        name=simpledialog.askstring('Add Page from Project','Page name:',parent=self.root,
                                    initialvalue='Page '+str(len(project.PageNames())+1))
        if name is None:
            return
        if not name.strip():
            messagebox.showerror('Add Page from Project','Enter a name for the new page.',parent=self.root)
            return
        if not self.ApplyPageImport(devices,variables,equations):
            return
        from SignalIntegrity.App.ProjectFile import SchematicPageConfiguration
        page=SchematicPageConfiguration()
        page['Name']=name.strip()
        page.dict['Drawing']=drawing
        project.WritePageDevices(drawing,devices)
        self.ShowSchematicPage(len(project['Pages'])+1,newPage=page)
        self.history.Event('add page from project')

    def onImportSchematicPage(self,index):
        if self.ReadOnly() or not self.fileparts.filename:
            return
        imported=self.ReadSchematicPageFromProject()
        if imported is None:
            return
        drawing,devices,variables,equations=imported
        wires=copy.deepcopy(drawing['Schematic.Wires'])
        annotations=copy.deepcopy(drawing['Schematic.Annotations'])
        coordinates=[device.partPicture.current.origin for device in devices]
        coordinates.extend(vertex['Coord'] for wire in wires for vertex in wire['Vertices'])
        coordinates.extend(annotation['Coord'] for annotation in annotations)
        if not coordinates:
            messagebox.showinfo('Import Page','The source page is empty.',parent=self.root)
            return
        originx=min(coord[0] for coord in coordinates)
        originy=min(coord[1] for coord in coordinates)
        for device in devices:
            x,y=device.partPicture.current.origin
            device.partPicture.current.SetOrigin((x-originx,y-originy))
        for wire in wires:
            for vertex in wire['Vertices']:
                x,y=vertex['Coord']
                vertex['Coord']=(x-originx,y-originy)
        for annotation in annotations:
            x,y=annotation['Coord']
            annotation['Coord']=(x-originx,y-originy)
        if SignalIntegrity.App.Project.activePage != index:
            self.ShowSchematicPage(index)
        self.Drawing.devicesToDuplicate=devices
        self.Drawing.wiresToDuplicate=wires
        self.Drawing.annotationsToDuplicate=annotations
        self.Drawing.pendingPageImport=(variables,equations)
        self.Drawing.stateMachine.MultipleItemsOnClipboard(force=True)

    def onSaveSchematicPage(self,index):
        if self.ReadOnly() or not self.fileparts.filename:
            return
        filename=AskSaveAsFilename(parent=self.root,filetypes=[('si','.si')],defaultextension='.si',
                                   initialdir=self.fileparts.AbsoluteFilePath(),title='Save page to project')
        if filename is None:
            return
        filename=os.path.abspath(filename)
        if os.path.splitext(filename)[1] != '.si':
            filename=os.path.splitext(filename)[0]+'.si'
        current=os.path.abspath(self.fileparts.FullFilePathExtension('.si'))
        if os.path.normcase(os.path.realpath(filename))==os.path.normcase(os.path.realpath(current)):
            messagebox.showerror('Save Page','Choose a different file from the current project.',parent=self.root)
            return
        project=SignalIntegrity.App.Project
        exported=project.ExtractProject(project['Selected'])
        exported['Projects'][0]['Name']='Main'
        exported.dict['Drawing']=copy.deepcopy(project.PageDrawings()[index])
        devices=self.Drawing.schematic.CircuitPages()[index][0].deviceList
        exported.WritePageDevices(exported.dict['Drawing'],copy.deepcopy(devices))
        exported['Pages']=[]
        exported['FirstPageName']='Main'
        exported.activePage=0
        for key,item in exported.dict.items():
            if key != 'Projects':
                self.RebasePageFilePaths(item,self.fileparts.AbsoluteFilePath(),os.path.dirname(filename))
        from SignalIntegrity.App.ProjectFileBase import ProjectFileBase
        try:
            ProjectFileBase.Write(exported,filename)
        except (OSError,ValueError,TypeError) as error:
            messagebox.showerror('Save Page','Could not save project:\n'+str(error),parent=self.root)
            return
        self.statusbar.set('Page saved to project')

    def onRenameSchematicPage(self,index):
        if self.ReadOnly() or not self.fileparts.filename:
            return
        project=SignalIntegrity.App.Project
        name=simpledialog.askstring('Rename Page','Page name:',parent=self.root,
                                    initialvalue=project.PageNames()[index])
        if name is None or not name.strip() or name.strip() == project.PageNames()[index]:
            return
        if index:
            project['Pages'][index-1]['Name']=name.strip()
        else:
            project['FirstPageName']=name.strip()
        self.RefreshSchematicPages()
        self.history.Event('rename page')

    def onDuplicateSchematicPage(self,index):
        if self.ReadOnly() or not self.fileparts.filename:
            return
        from SignalIntegrity.App.ProjectFile import SchematicPageConfiguration
        project=SignalIntegrity.App.Project
        schematic=self.Drawing.schematic
        names=project.PageNames()
        baseName=names[index]+' Copy'
        name=baseName
        suffix=2
        while name in names:
            name=baseName+' '+str(suffix)
            suffix+=1
        name=simpledialog.askstring('Duplicate Page','New page name:',parent=self.root,initialvalue=name)
        if name is None:
            return
        name=name.strip()
        if not name:
            messagebox.showerror('Duplicate Page','Enter a name for the new page.',parent=self.root)
            return

        usedRefs=set()
        usedPorts={'Port':set(),'NetworkAnalyzerStimulus':set()}
        for device in schematic.CircuitDevices():
            if device['ref'] is not None:
                usedRefs.add(device['ref'].GetValue())
            kind=device['partname'].GetValue()
            if kind in usedPorts:
                usedPorts[kind].add(int(device['pn'].GetValue()))

        source,_=schematic.CircuitPages()[index]
        devices=copy.deepcopy(source.deviceList)
        for device in devices:
            ref=device['ref']
            if ref is not None and ref.GetValue() not in (None,''):
                original=ref.GetValue()
                default=device['defref']
                pattern=default.GetValue() if default is not None else None
                if not pattern or '?' not in pattern:
                    pattern=original+'_copy?'
                number=1
                while pattern.replace('?',str(number)) in usedRefs:
                    number+=1
                newRef=pattern.replace('?',str(number))
                ref.SetValueFromString(newRef)
                usedRefs.add(newRef)
            kind=device['partname'].GetValue()
            if kind in usedPorts:
                number=1
                while number in usedPorts[kind]:
                    number+=1
                device['pn'].SetValueFromString(str(number))
                usedPorts[kind].add(number)

        page=SchematicPageConfiguration()
        page['Name']=name
        page.dict['Drawing']=copy.deepcopy(project.PageDrawings()[index])
        project.WritePageDevices(page['Drawing'],devices)
        self.ShowSchematicPage(index+1,newPage=page)
        self.history.Event('duplicate page')

    def onDeleteSchematicPage(self,index):
        if self.ReadOnly() or not self.fileparts.filename:
            return
        project=SignalIntegrity.App.Project
        active=project.activePage
        pages=project['Pages'][:]
        if not pages or not messagebox.askyesno('Delete Page',
                'Delete the schematic page "'+project.PageNames()[index]+'"?',parent=self.root):
            return
        self.Drawing.stateMachine.Nothing()
        project.Write(self)
        if index:
            del pages[index-1]
        else:
            first=pages.pop(0)
            project.dict['Drawing']=first['Drawing']
            project['FirstPageName']=first['Name']
        project['Pages']=pages
        destination=active-1 if index < active else min(active,len(pages))
        self.ShowSchematicPage(destination,save=False)
        self.history.Event('delete page')

    def onCloseProject(self):
        if not self.CheckSaveCurrentProject():
            return
        self.simulator.DeleteDialogs()
        self.resultsDock.Clear()
        self.dirtyBeforeResults=False
        self.projectResults={}
        SignalIntegrity.App.Project=ProjectFile()
        self.readOnly=False
        self.openArgs={}
        self.saveBlockedByArgs=False
        self.argsChangedProject=False
        self.Drawing.InstallStateMachine()
        self.Drawing.stateMachine.Nothing()
        self.Drawing.schematic.Clear()
        self.RefreshSchematicPages()
        self.RefreshProjectTabs()
        self.Drawing.DrawSchematic()
        self.fileparts=FileParts()
        self.root.title('SignalIntegrity')
        self.Drawing.stateMachine.NoProject(True)

    def SaveProjectToFile(self,filename):
        if self.readOnly and self.saveBlockedByArgs:
            messagebox.showerror('Save Project','A read-only project opened with arguments cannot be saved.')
            return False
        self.RememberProjectResults()
        project=SignalIntegrity.App.Project
        saveResults=False
        if any(self.projectResults.get(item.resultsSessionId) or item['SavedResults']
               for item in project['Projects']):
            saveResults=messagebox.askyesnocancel('Save Results','Save the calculation results with the project?')
            if saveResults is None:
                return False

        message=InformationMessage(self,'Saving Project','Saving Project - please wait')
        try:
            message.protocol('WM_DELETE_WINDOW',lambda:None)
            if saveResults:
                from SignalIntegrity.App.ResultPersistence import EncodeResults
                try:
                    encoded=[]
                    for item in project['Projects']:
                        results=self.projectResults.get(item.resultsSessionId)
                        if results:
                            encoded.append(EncodeResults(results[0] if len(results)==1 else results))
                        elif results is None:
                            encoded.append(item['SavedResults'])
                        else:
                            encoded.append('')
                except (TypeError,ValueError) as error:
                    message.destroy()
                    message=None
                    messagebox.showerror('Save Results',str(error))
                    return False
            else:
                encoded=['']*len(project['Projects'])
            for item,savedResults in zip(project['Projects'],encoded):
                item['SavedResults']=savedResults
            self.Drawing.stateMachine.Nothing()
            self.fileparts=FileParts(filename)
            os.chdir(self.fileparts.AbsoluteFilePath())
            self.fileparts=FileParts(filename)
            SignalIntegrity.App.Project['GeometryIncludesTabs']=True
            SignalIntegrity.App.Project.Write(self,filename)
            self.dirtyBeforeResults=False
            filename=ConvertFileNameToRelativePath(filename)
            self.AnotherFileOpened(filename)
            self.SetTitle()
            self.MakeReadOnlyDoer.Activate(not self.readOnly)
            self.statusbar.set('Project Saved')
        finally:
            if message is not None:
                message.destroy()
        return True

    def onSaveProject(self):
        if self.fileparts.filename=='':
            return
        filename=os.path.join(self.fileparts.AbsoluteFilePath(),self.fileparts.FileNameWithExtension(ext='.si'))
        self.SaveProjectToFile(filename)

    def onSaveAsProject(self):
        filename=AskSaveAsFilename(filetypes=[('si', '.si')],
                                   defaultextension='.si',
                                   initialfile=self.fileparts.FileNameWithExtension('.si'),
                                   initialdir=self.fileparts.AbsoluteFilePath())
        if filename is None:
            return False
        return self.SaveProjectToFile(filename)

    def onClearSchematic(self):
        self.Drawing.stateMachine.Nothing()
        self.Drawing.schematic.Clear()
        SignalIntegrity.App.Project['Variables'].__init__()
        SignalIntegrity.App.Project['PostProcessing'].__init__()
        self.history.Event('clear project')
        self.Drawing.DrawSchematic()
        #self.fileparts=FileParts()
        #self.root.title('SignalIntegrity')

    def AnotherFileOpened(self,filename):
        SignalIntegrity.App.Preferences.AnotherFileOpened(filename,not self.external)
        self.UpdateRecentProjectsMenu()

    def UpdateRecentProjectsMenu(self):
        recentFileList=SignalIntegrity.App.Preferences.GetRecentFileList()
        if recentFileList is None:
            recentFileList=[None,None,None,None]
        if all(r is None for r in recentFileList):
            self.FileMenu.entryconfigure(self.recentProjectsMenuIndex,state='disabled')
        else:
            self.FileMenu.entryconfigure(self.recentProjectsMenuIndex,state='normal')

        if recentFileList[0] is None:
            self.RecentsMenu.entryconfig(self.recentProjectsFirstIndex+0, label='')
            self.RecentProject0Doer.menuElement.label=''
            self.RecentProject0Doer.Activate(False)
        else:
            self.RecentsMenu.entryconfig(self.recentProjectsFirstIndex+0, label=recentFileList[0])
            self.RecentProject0Doer.menuElement.label=recentFileList[0]
            self.RecentProject0Doer.Activate(True)
        if recentFileList[1] is None:
            self.RecentsMenu.entryconfig(self.recentProjectsFirstIndex+1, label='')
            self.RecentProject1Doer.menuElement.label=''
            self.RecentProject1Doer.Activate(False)
        else:
            self.RecentsMenu.entryconfig(self.recentProjectsFirstIndex+1, label=recentFileList[1])
            self.RecentProject1Doer.menuElement.label=recentFileList[1]
            self.RecentProject1Doer.Activate(True)
        if recentFileList[2] is None:
            self.RecentsMenu.entryconfig(self.recentProjectsFirstIndex+2, label='')
            self.RecentProject2Doer.menuElement.label=''
            self.RecentProject2Doer.Activate(False)
        else:
            self.RecentsMenu.entryconfig(self.recentProjectsFirstIndex+2, label=recentFileList[2])
            self.RecentProject2Doer.menuElement.label=recentFileList[2]
            self.RecentProject2Doer.Activate(True)
        if recentFileList[3] is None:
            self.RecentsMenu.entryconfig(self.recentProjectsFirstIndex+3, label='')
            self.RecentProject3Doer.menuElement.label=''
            self.RecentProject3Doer.Activate(False)
        else:
            self.RecentsMenu.entryconfig(self.recentProjectsFirstIndex+3, label=recentFileList[3])
            self.RecentProject3Doer.menuElement.label=recentFileList[3]
            self.RecentProject3Doer.Activate(True)

    def onRecentProject0(self):
        if not self.CheckSaveCurrentProject():
            return False
        self.OpenProjectFile(SignalIntegrity.App.Preferences.GetLastFileOpened(0))

    def onRecentProject1(self):
        if not self.CheckSaveCurrentProject():
            return False
        self.OpenProjectFile(SignalIntegrity.App.Preferences.GetLastFileOpened(1))

    def onRecentProject2(self):
        if not self.CheckSaveCurrentProject():
            return False
        self.OpenProjectFile(SignalIntegrity.App.Preferences.GetLastFileOpened(2))

    def onRecentProject3(self):
        if not self.CheckSaveCurrentProject():
            return False
        self.OpenProjectFile(SignalIntegrity.App.Preferences.GetLastFileOpened(3))

    def NetListText(self):
        return self.Drawing.schematic.NetList().Text()

    def onExportNetlist(self):
        self.Drawing.stateMachine.Nothing()
        NetListDialog(self,self.NetListText())

    def onExportTpX(self):
        from SignalIntegrity.App.TpX import TpX
        from SignalIntegrity.App.TikZ import TikZ
        self.Drawing.stateMachine.Nothing()
        filename=AskSaveAsFilename(filetypes=[('tpx', '.TpX')],
                                   defaultextension='.TpX',
                                   initialdir=self.fileparts.AbsoluteFilePath(),
                                   initialfile=self.fileparts.filename+'.TpX')
        if filename is None:
            return
        try:
            tpx=self.Drawing.DrawSchematic(TpX()).Finish()
            tikz=self.Drawing.DrawSchematic(TikZ()).Finish()
            #tikz.Document()
            tpx.lineList=tpx.lineList+tikz.lineList
            tpx.WriteToFile(filename)
        except:
            messagebox.showerror('Export LaTeX','LaTeX could not be generated or written ')

    def onExportPng(self):
        self.Drawing.stateMachine.Nothing()
        filename=AskSaveAsFilename(filetypes=[('png', '.png')],
                                   defaultextension='.png',
                                   initialdir=self.fileparts.AbsoluteFilePath(),
                                   initialfile=self.fileparts.filename+'.png')
        if filename is None:
            return
        try:
            from PIL import ImageGrab
            borderwidth=4
            x=self.root.winfo_rootx()+self.Drawing.winfo_x()+borderwidth
            y=self.root.winfo_rooty()+self.Drawing.winfo_y()+borderwidth
            x1=x+self.Drawing.winfo_width()-2*borderwidth
            y1=y+self.Drawing.winfo_height()-2*borderwidth
            ImageGrab.grab().crop((x,y,x1,y1)).save(filename)
        except:
            messagebox.showerror('Export Bitmap Image','Image could not be generated or written ')

    def PlaceAnnotation(self,annotation):
        if self.ReadOnly() or self.Drawing.stateMachine.state=='NoProject':
            return
        self.Drawing.pendingPageImport=None
        self.Drawing.devicesToDuplicate=[]
        self.Drawing.wiresToDuplicate=[]
        self.Drawing.annotationsToDuplicate=[annotation]
        self.Drawing.stateMachine.MultipleItemsOnClipboard(force=True)

    def onAddTextAnnotation(self):
        if self.ReadOnly() or self.Drawing.stateMachine.state=='NoProject':
            return
        from SignalIntegrity.App.ProjectFile import AnnotationConfiguration
        from SignalIntegrity.App.SchematicAnnotation import FitText,TextAnnotationDialog
        annotation=AnnotationConfiguration()
        annotation['Kind']='text'
        dialog=TextAnnotationDialog(self.root,annotation)
        if dialog.result is None:
            return
        for key,value in dialog.result.items():
            annotation[key]=value
        FitText(annotation,self.Drawing.canvas,self.Drawing.DisplayGrid())
        self.PlaceAnnotation(annotation)

    def onAddImageAnnotation(self):
        if self.ReadOnly() or self.Drawing.stateMachine.state=='NoProject':
            return
        filename=AskOpenFileName(parent=self.root,title='Add Image',
                                 filetypes=[('Images','*.png *.jpg *.jpeg *.gif *.bmp *.tif *.tiff'),
                                            ('All files','*')])
        if filename is None:
            return
        try:
            with open(filename,'rb') as source:
                data=source.read()
            with Image.open(io.BytesIO(data)) as image:
                image.load()
                width,height=image.size
            from SignalIntegrity.App.ProjectFile import AnnotationConfiguration
            annotation=AnnotationConfiguration()
            annotation['Kind']='image'
            annotation['Data']=base64.b64encode(data).decode('ascii')
            annotation['Width']=8.0
            annotation['Height']=8.0*height/width
        except (OSError,ValueError,Image.DecompressionBombError) as error:
            messagebox.showerror('Add Image','Could not open image:\n'+str(error),parent=self.root)
            return
        self.PlaceAnnotation(annotation)

    @staticmethod
    def ImageClipboardFingerprint(image):
        image=image.convert('RGBA')
        return ('image',image.size,image.tobytes())

    def AnnotationClipboardToken(self,kind):
        if sys.platform=='win32':
            import ctypes
            sequence=ctypes.windll.user32.GetClipboardSequenceNumber()
            return ('windows',sequence) if sequence else None
        if sys.platform.startswith('linux') and kind=='text':
            try:
                owner=self.root.tk.call('selection','own','-selection','CLIPBOARD')
            except tk.TclError:
                return None
            return ('tk-owner',str(owner)) if owner else None
        return None

    def CopyAnnotationToSystemClipboard(self,annotations,mixed):
        from SignalIntegrity.App.SchematicAnnotation import DecodeImage
        from SignalIntegrity.App.AnnotationClipboard import CopyImage,ClipboardError
        try:
            if len(annotations)==1 and not mixed and annotations[0]['Kind']=='image':
                image=DecodeImage(annotations[0])
                CopyImage(image)
                self.annotationClipboardFingerprint=self.ImageClipboardFingerprint(image)
                self.annotationClipboardMixed=False
            else:
                text=(annotations[0]['Text'] if len(annotations)==1 and not mixed else
                      'SignalIntegrity selection '+str(uuid.uuid4()))
                self.root.clipboard_clear()
                self.root.clipboard_append(text)
                self.root.update_idletasks()
                self.annotationClipboardFingerprint=('text',text)
                self.annotationClipboardMixed=len(annotations)!=1 or mixed
            self.annotationClipboardToken=self.AnnotationClipboardToken(self.annotationClipboardFingerprint[0])
        except (ClipboardError,OSError,ValueError,tk.TclError) as error:
            messagebox.showerror('Copy','Could not copy to clipboard:\n'+str(error),parent=self.root)
            return False
        return True

    def RememberSchematicClipboard(self,devices,wires,annotations):
        self.annotationClipboardItems=copy.deepcopy((devices,wires,annotations))

    def onPasteAnnotation(self):
        if self.ReadOnly() or self.Drawing.stateMachine.state=='NoProject':
            return
        focus=self.root.focus_get()
        if isinstance(focus,(tk.Entry,tk.Text,ttk.Entry)):
            return
        from SignalIntegrity.App.AnnotationClipboard import PasteImage,ClipboardError,ClipboardUnavailableError
        from SignalIntegrity.App.SchematicAnnotation import ImageAnnotation,FitText
        from SignalIntegrity.App.ProjectFile import AnnotationConfiguration
        try:
            try:
                text=self.root.clipboard_get()
            except tk.TclError:
                text=None
            try:
                image=PasteImage()
            except ClipboardUnavailableError:
                if text is None:
                    raise
                image=None
            fingerprint=(self.ImageClipboardFingerprint(image) if image is not None else
                         ('text',text) if text is not None else None)
            if fingerprint is None:
                raise ValueError('The clipboard does not contain supported text or an image.')
            token=self.AnnotationClipboardToken(fingerprint[0])
            owned=(self.annotationClipboardMixed or
                   (token is not None and token==self.annotationClipboardToken))
            if owned and fingerprint==self.annotationClipboardFingerprint and self.annotationClipboardItems is not None:
                devices,wires,annotations=copy.deepcopy(self.annotationClipboardItems)
                self.Drawing.pendingPageImport=None
                self.Drawing.devicesToDuplicate=devices
                self.Drawing.wiresToDuplicate=wires
                self.Drawing.annotationsToDuplicate=annotations
                self.Drawing.stateMachine.MultipleItemsOnClipboard(force=True)
            elif image is not None:
                self.PlaceAnnotation(ImageAnnotation(image))
            else:
                annotation=AnnotationConfiguration()
                annotation['Kind']='text'
                annotation['Text']=text
                FitText(annotation,self.Drawing.canvas,self.Drawing.DisplayGrid())
                self.PlaceAnnotation(annotation)
        except (ClipboardError,OSError,ValueError,tk.TclError) as error:
            messagebox.showerror('Paste','Could not paste clipboard contents:\n'+str(error),parent=self.root)

    def onAddPart(self):
        deviceList=DeviceList+DeviceListUnknown+DeviceListSystem+[DeviceWaveformProcessorPythonScriptPicker()]
        self.onAddPartFromSpecificList(deviceList)

    def onAddUnknown(self):
        self.onAddPartFromSpecificList(DeviceListUnknown)

    def onAddSystem(self):
        self.onAddPartFromSpecificList(DeviceListSystem)

    def onAddPartFromSpecificList(self,deviceList):
        self.Drawing.stateMachine.Nothing()
        dpd=DevicePickerDialog(self,deviceList)
        if dpd.result != None:
            devicePicked=copy.deepcopy(deviceList[dpd.result]).InitializeFromPreferences()
            if getattr(devicePicked,'isWaveformProcessorScriptPicker',False):
                self.onAddWaveformProcessorPythonScript()
                return
            self.AddSpecificPart(devicePicked)
    def onAddWaveformProcessorPythonScript(self):
        from SignalIntegrity.App.FilePicker import AskOpenFileName
        from SignalIntegrity.App.WaveformProcessorScript import CreateWaveformProcessorFromScript

        filename=AskOpenFileName(parent=self,
                                 filetypes=[('Python scripts','*.py'),('all','.*')],
                                 initialdir=self.fileparts.AbsoluteFilePath())
        if filename is None:
            return
        try:
            with open(filename,'r',encoding='utf-8-sig') as scriptFile:
                script=scriptFile.read()
            device=CreateWaveformProcessorFromScript(script)
        except (OSError,UnicodeError,ValueError) as error:
            messagebox.showerror('Waveform Processor Script',str(error),parent=self)
            return
        self.AddSpecificPart(device)
    def onDeletePart(self):
        self.Drawing.DeleteSelectedDevice()
    def onDeleteSelected(self):
        self.Drawing.DeleteSelected()
    def onEditProperties(self):
        self.Drawing.EditSelectedDevice()
    def onRotatePart(self):
        if self.Drawing.stateMachine.state == 'DeviceSelected':
            self.Drawing.deviceSelected.partPicture.current.Rotate()
            self.Drawing.DrawSchematic()
            self.history.Event('rotate')
    def onFlipPartHorizontally(self):
        if self.Drawing.stateMachine.state == 'DeviceSelected':
            orientation = self.Drawing.deviceSelected.partPicture.current.orientation
            mirroredHorizontally = self.Drawing.deviceSelected.partPicture.current.mirroredHorizontally
            mirroredVertically = self.Drawing.deviceSelected.partPicture.current.mirroredVertically
            self.Drawing.deviceSelected.partPicture.current.ApplyOrientation(orientation,not mirroredHorizontally,mirroredVertically)
            self.Drawing.DrawSchematic()
            self.history.Event('flip horizontally')
    def onFlipPartVertically(self):
        if self.Drawing.stateMachine.state == 'DeviceSelected':
            orientation = self.Drawing.deviceSelected.partPicture.current.orientation
            mirroredHorizontally = self.Drawing.deviceSelected.partPicture.current.mirroredHorizontally
            mirroredVertically = self.Drawing.deviceSelected.partPicture.current.mirroredVertically
            self.Drawing.deviceSelected.partPicture.current.ApplyOrientation(orientation,mirroredHorizontally,not mirroredVertically)
            self.Drawing.DrawSchematic()
            self.history.Event('flip vertically')
    def onConvertPart(self):
        if self.Drawing.stateMachine.state == 'DeviceSelected':
            deviceCopy=copy.deepcopy(self.Drawing.deviceSelected)
            deviceList=DeviceList+DeviceListUnknown+DeviceListSystem
            self.Drawing.stateMachine.Nothing()
            dpd=DevicePickerDialog(self,deviceList)
            if dpd.result != None:
                self.onDeletePart()
                devicePicked=copy.deepcopy(deviceList[dpd.result])
                for propertyInNew in devicePicked.propertiesList:
                    if not isinstance(propertyInNew,PartPropertyReadOnly):
                        for propertyInOld in deviceCopy.propertiesList:
                            if (not isinstance(propertyInOld,PartPropertyPorts)) and (type(propertyInNew) is type(propertyInOld)):
                                for key in propertyInNew.dict:
                                    if key in propertyInOld.dict and propertyInOld.dict[key].dict['write']:
                                        propertyInNew.dict[key].dict['value']=propertyInOld.dict[key].dict['value']
                                        propertyInNew.dict[key].value=propertyInOld.dict[key].value
                if not devicePicked.configuration is None:
                    if isinstance(devicePicked.configuration,list):
                        for i in range(len(devicePicked.configuration)):
                            if not deviceCopy.configuration is None:
                                if isinstance(deviceCopy.configuration,list):
                                    for j in range(len(deviceCopy.configuration)):
                                        if devicePicked.configuration[i].name == deviceCopy.configuration[j].name:
                                            devicePicked.configuration[i] = copy.deepcopy(deviceCopy.configuration[j])
                                            break
                                else:
                                    if devicePicked.configuration[i].name == deviceCopy.configuration.name:
                                        devicePicked.configuration[i] = copy.deepcopy(deviceCopy.configuration)
                                        break
                    else:
                        if not deviceCopy.configuration is None:
                            if isinstance(deviceCopy.configuration,list):
                                for j in range(len(deviceCopy.configuration)):
                                    if devicePicked.configuration.name == deviceCopy.configuration[j].name:
                                        devicePicked.configuration = copy.deepcopy(deviceCopy.configuration[j])
                                        break
                            else:
                                if devicePicked.configuration.name == deviceCopy.configuration.name:
                                    devicePicked.configuration = copy.deepcopy(deviceCopy.configuration)
                self.AddSpecificPart(devicePicked,updateRef=False)
    def onDuplicateSelected(self):
        self.Drawing.DuplicateSelected()
    def onCutMultipleSelections(self):
        self.Drawing.CutMultipleSelections()
    def onDuplicate(self):
        self.Drawing.DuplicateSelectedDevice()
    def onAddWire(self):
        if self.readOnly:
            return
        from SignalIntegrity.App.Wire import Vertex,Wire
        wireProject=Wire()
        wireProject['Vertices']=[Vertex((0,0),False)]
        self.Drawing.wireLoaded=wireProject
        wireListProject=SignalIntegrity.App.Project['Drawing.Schematic.Wires']
        wireListProject.append(self.Drawing.wireLoaded)
        self.Drawing.stateMachine.WireLoaded()
    def onAddPort(self):
        self.Drawing.stateMachine.Nothing()
        portNumber=1
        for device in self.Drawing.schematic.CircuitDevices():
            if device['partname'].GetValue() == 'Port':
                if portNumber <= int(device['pn'].GetValue()):
                    portNumber = int(device['pn'].GetValue())+1
        dpe=DevicePropertiesDialog(self,Port(portNumber))
        if dpe.result != None:
            self.Drawing.partLoaded = dpe.result
            self.Drawing.stateMachine.PartLoaded()

    def onAddNetName(self):
        self.AddSpecificPart(DeviceNetName())

    def onAddOutputProbe(self):
        self.AddSpecificPart(DeviceOutput())

    def onAddMeasureProbe(self):
        self.AddSpecificPart(DeviceMeasurement())

    def onAddStim(self):
        self.AddSpecificPart(DeviceStim())

    def AddSpecificPart(self,part,popDialog=True,updateRef=True):
        if self.readOnly:
            return
        self.Drawing.stateMachine.Nothing()
        devicePicked=part
        defaultProperty = devicePicked['defref']
        if updateRef:
            if defaultProperty != None:
                defaultPropertyValue = defaultProperty.GetValue()
                uniqueReferenceDesignator = self.Drawing.schematic.NewUniqueReferenceDesignator(defaultPropertyValue)
                if uniqueReferenceDesignator != None:
                    devicePicked.AddPartProperty(PartPropertyReferenceDesignator(''))
                    devicePicked['ref'].SetValueFromString(uniqueReferenceDesignator)
        if popDialog:
            dpe=DevicePropertiesDialog(self,devicePicked)
            if dpe.result != None:
                part=dpe.result
            else:
                part=None
        if not part is None:
            self.Drawing.partLoaded = part
            self.Drawing.stateMachine.PartLoaded()

    def onZoomIn(self):
        drawingPropertiesProject=SignalIntegrity.App.Project['Drawing.DrawingProperties']
        drawingPropertiesProject['Grid']=drawingPropertiesProject['Grid']+1.
        self.Drawing.DrawSchematic()
        self.statusbar.set('Zoomed to grid: '+str(drawingPropertiesProject['Grid']))

    def onZoomOut(self):
        drawingPropertiesProject=SignalIntegrity.App.Project['Drawing.DrawingProperties']
        drawingPropertiesProject['Grid'] = max(1,drawingPropertiesProject['Grid']-1.)
        self.Drawing.DrawSchematic()
        self.statusbar.set('Zoomed to grid: '+str(drawingPropertiesProject['Grid']))

    def onPan(self):
        self.Drawing.stateMachine.Panning()

    def onDeleteSelectedVertex(self):
        self.Drawing.DeleteSelectedVertex()

    def onDuplicateSelectedVertex(self):
        self.Drawing.DuplicateSelectedVertex()

    def onDeleteSelectedWire(self):
        self.Drawing.DeleteSelectedWire()

    def CheckEquations(self):
        if not SignalIntegrity.App.Project['Equations.Valid']:
            messagebox.showerror('Project','Equations Are Invalid')
            return False
        else:
            return True

    def AllowParallelization(self):
        # Parallelization is only permitted when BOTH the global preference and the per-project
        # calculation property allow it.  Disabling the preference acts as a hard override that
        # prevents any solve from running in parallel, regardless of the project property.
        return bool(SignalIntegrity.App.Preferences['Calculation.AllowParallelization']) \
            and bool(SignalIntegrity.App.Project['CalculationProperties.AllowParallelization'])

    def CalculateSParameters(self,netList=None):
        if netList==None:
            self.Drawing.stateMachine.Nothing()
            netList=self.Drawing.schematic.NetList().Text()
        if not self.CheckEquations(): return None
        import SignalIntegrity.Lib as si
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
        spnp.AddLines(netList)
        self.statusbar.set('Calculating S-parameters')
        progressDialog = ProgressDialog(self,"Calculating S-parameters",spnp,spnp.SParameters,granularity=1.0)
        try:
            sp=progressDialog.GetResult()
            sp.picture = SignalIntegrity.App.Project['Picture'].GetTextString()
        except si.SignalIntegrityException as e:
            self.statusbar.set('Calculation Failed')
            messagebox.showerror('S-parameter Calculator',e.parameter+': '+e.message)
            return None
        self.statusbar.set('Calculation Complete')
        return sp

    @CalculationCommand
    def onCalculateSParameters(self):
        self.BeginCalculation()
        self.Drawing.stateMachine.Nothing()
        if self.CalculateSParametersFromNetworkAnalyzerModelDoer.active:
            sp=self.networkanalyzersimulator.Simulate(SParameters=True)
        else:
            sp=self.CalculateSParameters()
        if sp is None:
            return
        self.RecordResult(Result('s-parameters',{'s-parameters':sp,
            'file names':copy.copy(self.fileparts).FullFilePathExtension('s'+str(sp.m_P)+'p'),
            'variables':SignalIntegrity.App.Project['Variables'].Dictionary()}))

    def onPostProcessing(self):
        PostProcessingDialog(self)

    def onEquations(self):
        EquationsDialog(self)

    def onDeletePicture(self):
        SignalIntegrity.App.Project['Picture'].PutLines([])

    def onViewPicture(self):
        if self.readOnly:
            return
        from SignalIntegrity.App.Picture import PictureDialog
        try:
            pil_image = PictureDialog.uudecode_to_photoimage_from_text(SignalIntegrity.App.Project['Picture'].GetTextString())
        except:
            pil_image = None
        title_name = self.fileparts.FileNameTitle()+self.fileparts.fileext

        try:
            if not hasattr(self, 'pictureDialog'):
                self.pictureDialog = PictureDialog(self,pil_image,title_name)
            if self.pictureDialog == None:
                self.pictureDialog = PictureDialog(self,pil_image,title_name)
            else:
                if not self.pictureDialog.winfo_exists():
                    self.pictureDialog = PictureDialog(self,pil_image,title_name)
            self.pictureDialog.lift(self)
        except:
            pass

    def onEmbedPicture(self):
        fp=self.fileparts
        filename = AskOpenFileName(filetypes=[('pictures', ('*.png', '*.jpg','*.bmp'))],
                                     initialdir=fp.AbsoluteFilePath(),
                                     initialfile=None,
                                     parent=self)
        from SignalIntegrity.App.Picture import PictureDialog
        try:
            lines = PictureDialog.encode_image_file_to_base64_lines(filename)
        except:
            messagebox.showerror('picture', 'cannot open or encode picture')
            return

        SignalIntegrity.App.Project['Picture'].PutLines(lines)
        self.onViewPicture()

    def onPastePicture(self):
        from SignalIntegrity.App.Picture import PictureDialog
        try:
            import pyperclipimg
            image_data = pyperclipimg.paste()
            #image.show()
            if isinstance(image_data,Image.Image):
                byte_stream = io.BytesIO()
                image_data.save(byte_stream,format='PNG')
                image_bytes=byte_stream.getvalue()
                lines=PictureDialog.encode_image_to_base64_lines(image_bytes)
                SignalIntegrity.App.Project['Picture'].PutLines(lines)
                self.onViewPicture()
        except:
            messagebox.showerror('picture', 'could not be pasted from clipboard')

    def PrintProgress(self,iteration):
        self.statusbar.set('Fitting - iteration:'+str(self.m_fitter.ccm._IterationsTaken)+' mse:'+str(self.m_fitter.m_mse))

    def PlotResult(self,iteration):
        self.PrintProgress(iteration)
        return

    @CalculationCommand
    def onRLGC(self):
        self.Drawing.stateMachine.Nothing()
        import SignalIntegrity.Lib as si
        sp=self.CalculateSParameters()
        if sp is None:
            return
        self.statusbar.set('Calculating RLGC Fit')
        stepResponse=sp.FrequencyResponse(2,1).ImpulseResponse().Integral()
        threshold=(stepResponse[len(stepResponse)-1]+stepResponse[0])/2.0
        for k in range(len(stepResponse)):
            if stepResponse[k]>threshold: break
        dly=stepResponse.Times()[k]
        rho=sp.FrequencyResponse(1,1).ImpulseResponse().Integral(scale=False).Measure(dly)
        Z0=sp.m_Z0*(1.+rho)/(1.-rho)
        if sp.m_f[0]==0:
            S11_0=sp[0][0][0]; R=(2*S11_0*sp.m_Z0/(1.-S11_0)).real
        else:
            R=0
        L=dly*Z0; C=dly/Z0; guess=[R,L,0.,C,0.,0.]
        #pragma: silent exclude
        self.plotInitialized=False
        #pragma: include
        self.m_fitter=si.fit.RLGCFitter(sp,guess,self.PlotResult)
        #print(self.m_fitter.Results())
        (R,L,G,C,Rse,df)=self.m_fitter.Solve().Results()
#         print "series resistance: "+ToSI(R,'ohm')
#         print "series inductance: "+ToSI(L,'H')
#         print "shunt conductance: "+ToSI(G,'S')
#         print "shunt capacitance: "+ToSI(C,'F')
#         print "skin-effect resistance: "+ToSI(Rse,'ohm/sqrt(Hz)')
#         print "dissipation factor: "+ToSI(df,'')
        fitsp=si.sp.SParameters(sp.f(),[s for s in si.sp.dev.TLineTwoPortRLGC(sp.f(),R,Rse,L,G,C,df,sp.m_Z0)],sp.m_Z0)
        SParametersDialog(self,fitsp,filename=self.fileparts.FullFilePathExtension('s'+str(sp.m_P)+'p'))

        for deviceToCheck in DeviceList:
            if deviceToCheck['partname'].GetValue()=='Telegrapher':
                if deviceToCheck['ports'].GetValue()==2:
                    device=copy.deepcopy(deviceToCheck)
                    break

        device['r'].SetValueFromString(str(R)); device['r']['KeywordVisible']=True; device['r']['Visible']=True
        device['l'].SetValueFromString(str(L)); device['l']['KeywordVisible']=True; device['l']['Visible']=True
        device['g'].SetValueFromString(str(G)); device['g']['KeywordVisible']=True; device['g']['Visible']=True
        device['c'].SetValueFromString(str(C)); device['c']['KeywordVisible']=True; device['c']['Visible']=True
        device['rse'].SetValueFromString(str(Rse)); device['rse']['KeywordVisible']=True; device['rse']['Visible']=True
        device['df'].SetValueFromString(str(df)); device['df']['KeywordVisible']=True; device['df']['Visible']=True
        device['sect']['KeywordVisible']=False; device['sect']['Visible']=False
        self.AddSpecificPart(device,popDialog=False)
        self.statusbar.set('Calculation Complete')

    def onCalculationProperties(self):
        self.Drawing.stateMachine.Nothing()
        if not hasattr(self, 'calculationPropertiesDialog'):
            self.calculationPropertiesDialog = CalculationPropertiesDialog(self)
        if self.calculationPropertiesDialog == None:
            self.calculationPropertiesDialog= CalculationPropertiesDialog(self)
        else:
            if not self.calculationPropertiesDialog.winfo_exists():
                self.calculationPropertiesDialog=CalculationPropertiesDialog(self)
        self.calculationPropertiesDialog.grab_set()

    @CalculationCommand
    def onSimulate(self,TransferMatricesOnly=False):
        from SignalIntegrity.App.ConfigurationProperty import ConfigurationError
        self.BeginCalculation()
        self.Drawing.stateMachine.Nothing()
        try:
            if self.SimulateNetworkAnalyzerModelDoer.active:
                result=self.networkanalyzersimulator.Simulate()
            else:
                result=self.simulator.Simulate(TransferMatricesOnly=TransferMatricesOnly)
            self.RecordResult(result)
        except ConfigurationError as error:
            self.statusbar.set('Calculation Failed')
            messagebox.showerror('Configuration',str(error),parent=self.root)

    @CalculationCommand
    def onVirtualProbe(self,TransferMatricesOnly=False):
        from SignalIntegrity.App.ConfigurationProperty import ConfigurationError
        self.BeginCalculation()
        self.Drawing.stateMachine.Nothing()
        if not self.CheckEquations(): return None
        try:
            self.RecordResult(self.simulator.VirtualProbe(TransferMatricesOnly=TransferMatricesOnly))
        except ConfigurationError as error:
            self.statusbar.set('Calculation Failed')
            messagebox.showerror('Configuration',str(error),parent=self.root)


    @CalculationCommand
    def onTransferParameters(self):
        if self.SimulateDoer.active:
            self.onSimulate(TransferMatricesOnly=True)
        elif self.VirtualProbeDoer.active:
            self.onVirtualProbe(TransferMatricesOnly=True)

    @CalculationCommand
    def onDeembed(self):
        self.BeginCalculation()
        self.Drawing.stateMachine.Nothing()
        netList=self.Drawing.schematic.NetList().Text()
        if not self.CheckEquations(): return None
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
        dnp.AddLines(netList)

        self.statusbar.set('Calculating De-embedded S-parameters')
        progressDialog = ProgressDialog(self,"Calculating De-embedded S-parameters",dnp,dnp.Deembed,granularity=1.0)
        try:
            sp=progressDialog.GetResult()
        except si.SignalIntegrityException as e:
            self.statusbar.set('Calculation Failed')
            messagebox.showerror('Deembedder',e.parameter+': '+e.message)
            return
        unknownNames=dnp.m_sd.UnknownNames()
        if len(unknownNames)==1:
            sp=[sp]
        fileNames=[]
        for u in range(len(unknownNames)):
            extension='.s'+str(sp[u].m_P)+'p'
            filename=unknownNames[u]+extension
            if self.fileparts.filename != '':
                filename=self.fileparts.filename+'_'+filename
            fileNames.append(filename)
        self.statusbar.set('Calculation Complete')
        self.RecordResult(Result('de-embed',{'unknown names':unknownNames,'s-parameters':sp,
            'file names':fileNames,'variables':SignalIntegrity.App.Project['Variables'].Dictionary()}))

    @CalculationCommand
    def onCalculate(self):
        self.BeginCalculation()
        self.Drawing.stateMachine.Nothing()
        self.Drawing.DrawSchematic()
        self.pendingResults=[]
        try:
            self.SimulateDoer.Execute()
            self.CalculateSParametersDoer.Execute()
            self.VirtualProbeDoer.Execute()
            self.DeembedDoer.Execute()
            self.CalculateErrorTermsDoer.Execute()
        finally:
            results=self.pendingResults
            self.pendingResults=None
            if results:
                self.InstallResults(results)

    def onViewDockedResults(self):
        if self.showResultsDock.get() and self.resultsDock.results:
            self.resultsDock.pack(side=tk.RIGHT,fill=tk.Y,before=self.Drawing)
        else:
            self.resultsDock.pack_forget()

    def RecordResult(self,result):
        if not result:
            return
        if self.pendingResults is not None:
            self.pendingResults.append(result)
        else:
            self.InstallResults([result])

    @contextmanager
    def CalculationInteraction(self):
        if self.calculationDepth:
            self.calculationDepth+=1
            try:
                yield
            finally:
                self.calculationDepth-=1
            return
        doers=[(value,value.uiEnabled) for value in vars(self).values() if isinstance(value,Doer)]
        menuStates=[(index,self.mainMenu.entrycget(index,'state'))
                    for index in range(self.mainMenu.index('end')+1)
                    if self.mainMenu.type(index)=='cascade']
        widgets=(self.projectTabs,self.pageTabs,self.pageTabSpace)
        bindtags=[widget.bindtags() for widget in widgets]
        stateMachine=self.Drawing.stateMachine
        self.calculationDepth=1
        try:
            for doer,_ in doers:
                doer.SetUIEnabled(False)
            for index,_ in menuStates:
                self.mainMenu.entryconfigure(index,state='disabled')
            for widget in widgets:
                widget.bindtags(('CalculationBlocked',))
            stateMachine.BeginCalculating()
            try:
                yield
            finally:
                stateMachine.EndCalculating()
        finally:
            for widget,tags in zip(widgets,bindtags):
                widget.bindtags(tags)
            for index,state in menuStates:
                self.mainMenu.entryconfigure(index,state=state)
            for doer,enabled in doers:
                doer.SetUIEnabled(enabled)
            self.calculationDepth=0

    def BeginCalculation(self):
        if self.pendingResults is None:
            self.ClearResults()

    def ClearResults(self):
        self.simulator.DeleteDialogs()
        self.resultsDock.Clear()
        SignalIntegrity.App.Project['SavedResults']=''
        self.RememberProjectResults()

    def InstallResults(self,results):
        self.resultsDock.Clear()
        self.resultsDock.SetResults(results)
        if results and not self.resultsDock.expanded:
            self.resultsDock.Toggle()
        SignalIntegrity.App.Project['SavedResults']=''
        self.RememberProjectResults()

    def RememberProjectResults(self):
        project=SignalIntegrity.App.Project
        if project is not None and project['Projects']:
            item=project['Projects'][project['Selected']]
            self.projectResults[item.resultsSessionId]=self.resultsDock.results[:]

    def RestoreProjectResults(self):
        project=SignalIntegrity.App.Project
        item=project['Projects'][project['Selected']]
        results=self.projectResults.get(item.resultsSessionId)
        if results is None:
            from SignalIntegrity.App.ResultPersistence import LoadProjectResults
            results=LoadProjectResults(project)
            if isinstance(results,Result):
                results=[results]
            elif results is None:
                results=[]
        self.resultsDock.Clear()
        if results:
            from SignalIntegrity.App.ResultPersistence import ResultReadErrors,DiscardProjectResults
            try:
                self.resultsDock.SetResults(results)
            except ResultReadErrors as error:
                DiscardProjectResults(project,error)
                self.resultsDock.Clear()
                results=[]
        self.RememberProjectResults()

    def onSParameterViewer(self):
        import SignalIntegrity.Lib as si
        filename=AskOpenFileName(filetypes=[('s-parameter files', ('*.s*p','*.S*P')),('calibration files', ('*.cal'))],
                                 parent=self,
                                 initialdir=self.fileparts.AbsoluteFilePath())
        if filename is None:
            return
        fileparts=FileParts(filename)
        if fileparts.fileext is None or fileparts.fileext == '':
            return
        elif fileparts.fileext == '.cal':
            self.calibration=self.OpenCalibrationFile(fileparts.FullFilePathExtension())
            self.ViewCalibration(self.calibration)
        else:
            try:
                sp=si.sp.SParameterFile(fileparts.FullFilePathExtension())
            except:
                messagebox.showerror('S-parameters','s-parameters cannot be viewed')
                return
            SParametersDialog(self,sp,fileparts.FullFilePathExtension())

    def onVariables(self):
        self.Drawing.stateMachine.Nothing()
        if not hasattr(self, 'variablesDialog'):
            self.variablesDialog = VariablesDialog(self)
        if self.variablesDialog == None:
            self.variablesDialog= VariablesDialog(self)
        else:
            if not self.variablesDialog.winfo_exists():
                self.variablesDialog=VariablesDialog(self)
        self.variablesDialog.grab_set()

    def onParameterizeProject(self):
        self.history.Event('parameterize project')
        self.Drawing.stateMachine.Nothing()
        variables=SignalIntegrity.App.Project['Variables']
        for device in self.Drawing.schematic.CircuitDevices():
            ref=device['ref']
            if ref != None:
                prefix=ref['Value']
                if prefix == None:
                    prefix=''
                else:
                    prefix += '_'
                for prop in device.propertiesList:
                    if (not SignalIntegrity.App.Preferences['Variables.ParameterizeOnlyVisible'] or prop['Visible']) and (not prop['Hidden']) and prop['InProjectFile'] and (not prop['Keyword'] in ['ref','ports','file']):
                        varName=prefix+prop['Keyword']
                        varValue=prop['Value']
                        if (not ((len(varValue)>1) and (varValue[0]=='='))):
                            if not (varName in variables.Names()):
                                variable=VariableConfiguration().InitFromPartProperty(varName,prop)
                                variables['Items'].append(variable)
                            prop.SetValueFromString('='+varName)
                for variable in device.variablesList:
                    varName=prefix+variable['Name']
                    varValue=variable['Value']
                    if (not ((len(varValue)>1) and (varValue[0]=='='))):
                        if not (varName in variables.Names()):
                            newVariable=copy.deepcopy(variable)
                            newVariable['Name']=varName
                            newVariable['Value']=varValue
                            variables['Items'].append(newVariable)
                        variable['Value']=('='+varName)
            self.Drawing.DrawSchematic()

    def onHelp(self):
        if Doer.helpKeys is None:
            messagebox.showerror('Help System','Cannot find or open this help element')
            return
        Doer.helpKeys.Open('sec:Introduction')

    def onSoftwareDocumentation(self):
        if Doer.helpKeys is None:
            messagebox.showerror('Help System','Cannot find or open the software documentation')
            return
        try:
            import webbrowser
            url=Doer.helpKeys.controlHelpUrlBase+Doer.helpKeys['SoftwareDocumentation']
            webbrowser.open(url)
        except:
            messagebox.showerror('Help System','Cannot find or open the software documentation')
            return

    def onControlHelp(self):
        Doer.inHelp = not Doer.inHelp
        if Doer.inHelp:
            self.NewProjectDoer.Activate(True)
            self.OpenProjectDoer.Activate(True)
            self.CloseProjectDoer.Activate(True)
            self.SaveProjectDoer.Activate(True)
            self.SaveAsProjectDoer.Activate(True)
            self.ClearProjectDoer.Activate(True)
            self.ExportNetListDoer.Activate(True)
            self.ExportTpXDoer.Activate(True)
            self.ExportPngDoer.Activate(True)
            self.ArchiveDoer.Activate(True)
            self.ExtractArchiveDoer.Activate(True)
            self.FreshenArchiveDoer.Activate(True)
            self.UnExtractArchiveDoer.Activate(True)
            # ------
            self.UndoDoer.Activate(True)
            self.RedoDoer.Activate(True)
            # ------
            self.AddPartDoer.Activate(True)
            self.AddNetNameDoer.Activate(True)
            self.AddPortDoer.Activate(True)
            self.AddMeasureProbeDoer.Activate(True)
            self.AddOutputProbeDoer.Activate(True)
            self.AddStimDoer.Activate(True)
            self.AddUnknownDoer.Activate(True)
            self.AddSystemDoer.Activate(True)
            self.DeletePartDoer.Activate(True)
            self.DeleteSelectedDoer.Activate(True)
            self.EditPropertiesDoer.Activate(True)
            self.DuplicatePartDoer.Activate(True)
            self.DuplicateSelectedDoer.Activate(True)
            self.CutSelectedDoer.Activate(True)
            self.RotatePartDoer.Activate(True)
            self.FlipPartHorizontallyDoer.Activate(True)
            self.FlipPartVerticallyDoer.Activate(True)
            self.ConvertPartDoer.Activate(True)
            # ------
            self.AddWireDoer.Activate(True)
            self.DeleteVertexDoer.Activate(True)
            self.DuplicateVertexDoer.Activate(True)
            self.DeleteWireDoer.Activate(True)
            # ------
            self.ZoomInDoer.Activate(True)
            self.ZoomOutDoer.Activate(True)
            self.PanDoer.Activate(True)
            self.ViewPictureDoer.Activate(True)
            # ------
            self.CalculationPropertiesDoer.Activate(True)
            self.PostProcessingDoer.Activate(True)
            self.SParameterViewerDoer.Activate(True)
            self.CalculateDoer.Activate(True)
            self.CalculateSParametersDoer.Activate(True)
            self.VirtualProbeDoer.Activate(True)
            self.SimulateDoer.Activate(True)
            self.TransferParametersDoer.Activate(True)
            self.DeembedDoer.Activate(True)
            self.RLGCDoer.Activate(True)
            self.CalculateSParametersFromNetworkAnalyzerModelDoer.Activate(True)
            self.SimulateNetworkAnalyzerModelDoer.Activate(True)
            # ------
            self.VariablesDoer.Activate(True)
            self.EquationsDoer.Activate(True)
            self.ParameterizeDoer.Activate(True)
            # ------
            self.HelpDoer.Activate(True)
            self.ControlHelpDoer.Activate(True)
            # ------
            self.EscapeDoer.Activate(True)

            self.config(cursor='question_arrow')

            self.statusbar.set('Control Help')

    def onEscape(self):
        if self.Drawing.stateMachine.state != 'NoProject':
            self.Drawing.stateMachine.Nothing(True)
        else:
            self.Drawing.stateMachine.NoProject(True)
        self.config(cursor='left_ptr')

    def onAbout(self):
        AboutDialog(self)

    def onPreferences(self):
        if not hasattr(self, 'preferencesDialog'):
            self.preferencesDialog = PreferencesDialog(self,SignalIntegrity.App.Preferences)
        if self.preferencesDialog == None:
            self.preferencesDialog= PreferencesDialog(self,SignalIntegrity.App.Preferences)
        else:
            if not self.preferencesDialog.winfo_exists():
                self.preferencesDialog=PreferencesDialog(self,SignalIntegrity.App.Preferences)

    def ConfigureDisplayScaling(self):
        return ConfigureDisplayScaling(self.root)

    def StyleSchematicTabs(self):
        style=ttk.Style(self.root)
        palette=self.root.appearanceTheme.palette
        background=self.root.winfo_rgb(palette['background'])
        foreground=self.root.winfo_rgb(palette['foreground'])

        def shade(weight):
            return tuple(round((back+(front-back)*weight)/257) for back,front in zip(background,foreground))

        def hexColor(rgb):
            return '#{:02x}{:02x}{:02x}'.format(*rgb)

        def readableText(fill,preferred):
            if ContrastRatio(self.root,preferred,fill) >= 4.5:
                return preferred
            return max(('#000000','#ffffff'),key=lambda color:ContrastRatio(self.root,color,fill))

        normalRgb=shade(.08)
        normalFill=hexColor(normalRgb)
        normalText=readableText(normalFill,palette['foreground'])
        accentRgb=self.root.winfo_rgb(palette['selectbackground'])
        selectedRgb=tuple(round(.7*normal+.3*accent/257) for normal,accent in zip(normalRgb,accentRgb))
        selectedFill=hexColor(selectedRgb)
        selectedText=readableText(selectedFill,normalText)

        if not hasattr(self.root,'schematicTabImages'):
            self.root.schematicTabImages=[ImageTk.PhotoImage('RGBA',(16,12),master=self.root) for _ in range(2)]
        normal,selected=self.root.schematicTabImages
        for photo,fill in ((normal,normalRgb),(selected,selectedRgb)):
            image=Image.new('RGBA',(16,12))
            # Extend the shape below the image so only the top corners are rounded.
            ImageDraw.Draw(image).rounded_rectangle((0,0,15,16),radius=4,fill=fill,outline=shade(.32))
            photo.paste(image)

        element='Schematic.roundedTab'
        if element not in style.element_names():
            # Keep the corner slices without using their height as label padding.
            style.element_create(element,'image',normal,('selected',selected),
                                 border=(5,5,5,1),padding=(5,1,5,1),sticky='nsew')
        _,layout=style.layout('TNotebook.Tab')[0]
        style.layout('Schematic.TNotebook.Tab',[(element,layout)])
        tabPadding=(12,0)
        style.configure('Schematic.TNotebook.Tab',padding=tabPadding,foreground=normalText)
        # Some Tk themes (such as clam) add extra padding to selected tabs.
        style.map('Schematic.TNotebook.Tab',padding=[('selected',tabPadding)],
                  foreground=[('selected',selectedText)])
        style.configure('Schematic.TNotebook',tabposition='nw',tabmargins=0)

    def UpdateColorsAndFonts(self):
        fontSizeDesired = SignalIntegrity.App.Preferences['Appearance.FontSize']
        if not fontSizeDesired is None:
            default_font = font.nametofont("TkDefaultFont")
            default_font.configure(size=fontSizeDesired)
            self.root.option_add("*Font", default_font)
            PartPicture.textSpacing=round(fontSizeDesired+5)

        ApplyTheme(self.root,SignalIntegrity.App.Preferences)
        if hasattr(self,'pageTabs'):
            self.StyleSchematicTabs()
        if hasattr(self,'resultsDock'):
            self.resultsDock.UpdateTreeStyle()
            self.resultsDock.UpdateIcons()

    def UpdateFeatures(self):
        networkAnalyzerModelEnabled = SignalIntegrity.App.Preferences['Features.NetworkAnalyzerModel']
        from SignalIntegrity.App.Device import DeviceList
        DeviceList.Enable('NetworkAnalyzerStimulus',networkAnalyzerModelEnabled)
        DeviceList.Enable('NetworkAnalyzerModel',networkAnalyzerModelEnabled)
        DeviceList.Enable('DeviceUnderTest',networkAnalyzerModelEnabled)
        statisticalNoiseEnabled = SignalIntegrity.App.Preferences['Features.StatisticalNoise']
        DeviceList.Enable('VoltageStatisticalNoiseSource',statisticalNoiseEnabled)
        DeviceList.Enable('VoltageStatisticalNoiseSourceProject',statisticalNoiseEnabled)
        DeviceList.Enable('CurrentStatisticalNoiseSource',statisticalNoiseEnabled)
        DeviceList.Enable('CurrentStatisticalNoiseSourceProject',statisticalNoiseEnabled)

    def CheckSaveCurrentProject(self):
        if self.Drawing.stateMachine.state == 'NoProject':
            return True
        # a read-only project cannot have been edited, and args applied at open always differ from disk
        if self.readOnly and not self.dirtyBeforeResults:
            return True
        if not SignalIntegrity.App.Preferences['ProjectFiles.AskToSaveCurrentFile']:
            return True

        filename=os.path.join(self.fileparts.AbsoluteFilePath(),self.fileparts.FileNameWithExtension(ext='.si'))
        if not SignalIntegrity.App.Project.CheckFileChanged(filename):
            return True

        doit = messagebox.askyesnocancel('Wait....','Do you want to save the current project first?')

        if doit is None:
            return False
        else:
            if doit:
                return self.onSaveAsProject()
        return True

    def onClosing(self):
        if self.calculationDepth:
            return
        if self.CheckSaveCurrentProject():
            self.root.withdraw()
            self.root.destroy()

    def onBuildHelpKeys(self):
        if Doer.helpKeys:
            Doer.helpKeys.Build()
            Doer.helpKeys.SaveToFile()
            self.statusbar.set('help keys updated')

    def OpenCalibrationFile(self,filename):
        import SignalIntegrity.Lib as si
        calibration=si.m.cal.Calibration(0,0)
        try:
            calibration.ReadFromFile(filename)
        except:
            calibration=None
        return calibration

    def onOpenCalibrationFile(self):
        self.calibration=None
        filename=AskOpenFileName(filetypes=[('calibration files', ('*.cal'))],
                                 parent=self,
                                 initialdir=self.fileparts.AbsoluteFilePath())
        if filename is None:
            return
        fileparts=FileParts(filename)
        if fileparts.fileext is None or fileparts.fileext == '':
            return
        self.calibration=self.OpenCalibrationFile(fileparts.FullFilePathExtension())

    def onSaveCalibrationFile(self):
        extension='.cal'
        filename=AskSaveAsFilename(filetypes=[('calibration file', '.cal')],
                    defaultextension=extension,
                    initialdir=self.fileparts.AbsoluteFilePath(),
                    initialfile=self.fileparts.FileNameWithExtension(extension),
                    parent=self)
        if filename is None:
            return
        self.fileparts=FileParts(filename)
        self.calibration.WriteToFile(filename)

    def ViewCalibration(self,calibration):
        if self.calibration != None:
            self.spd=SParametersDialog(self,self.calibration,title='Calibration',filename=self.fileparts.FullFilePathExtension('s'+str(self.calibration.ports)+'p'))

    def onViewCalibrationFile(self):
        self.ViewCalibration(self.calibration)

    def CalculateErrorTerms(self):
        self.Drawing.stateMachine.Nothing()
        netList=self.Drawing.schematic.NetList().Text()
        if not self.CheckEquations(): return None
        import SignalIntegrity.Lib as si
        cacheFileName=None
        if SignalIntegrity.App.Preferences['Cache.CacheResults']:
            cacheFileName=self.fileparts.FileNameTitle()
            SignalIntegrity.App.Preferences['Cache'].ApplyPreferences()
        SignalIntegrity.App.Preferences['Calculation'].ApplyPreferences()
        etnp=si.p.CalibrationNumericParser(
            SignalIntegrity.App.Project['CalculationProperties'].FrequencyList(),
            cacheFileName=cacheFileName)
        etnp.AddLines(netList)
        self.statusbar.set('Calculating Error Terms')
        progressDialog = ProgressDialog(self,"Calculating Error Terms",etnp,etnp.CalculateCalibration,granularity=1.0)
        try:
            cal=progressDialog.GetResult()
        except si.SignalIntegrityException as e:
            self.statusbar.set('Calculation Failed')
            messagebox.showerror('Error Terms Calculator',e.parameter+': '+e.message)
            return None
        self.statusbar.set('Calculation Complete')
        return cal

    @CalculationCommand
    def onCalculateErrorTerms(self):
        self.BeginCalculation()
        self.calibration=self.CalculateErrorTerms()
        if self.calibration is not None:
            self.RecordResult(Result('error terms',{'error terms':self.calibration,
                'file names':self.fileparts.FullFilePathExtension('cal'),
                'variables':SignalIntegrity.App.Project['Variables'].Dictionary()}))

    def onSimulateNetworkAnalyzerModel(self):
        self.onSimulate()

    def onCalculateSParametersFromNetworkAnalyzerModel(self):
        self.onCalculateSParameters()

    def onArchive(self):
        self.Drawing.stateMachine.Nothing()
        self.fileparts.fileext='.si' # this is to fix a bug in case the extension gets changed from '.si' to something else, which I've seen
        fp=self.fileparts
        if os.path.exists(fp.AbsoluteFilePath()+'/'+fp.FileNameTitle()+'.siz'):
            if not messagebox.askokcancel('Archive', 'Are you sure.  The archive file exists?\nThis will overwrite the contents of the archive.'):
                return
        msg=InformationMessage(self,'Archiving','Archiving: '+self.fileparts.filename+'.siz\n Please wait.....')
        archiveDict=Archive(SignalIntegrity.App.Preferences['ProjectFiles.ArchiveNonRelativeFiles'])
        try:
            # build archive dictionary
            archiveDict.BuildArchiveDictionary(self,SignalIntegrity.App.Project['Variables'].Dictionary())
            if not archiveDict:
                msg.destroy()
                messagebox.showerror('Archiving','Nothing to archive')
                return
            self.update()
            # archive dictionary exists.  copy all of the files in the archive to a directory underneath the project with the name postpended with '_Archive'
            archiveDir=os.path.join(self.fileparts.AbsoluteFilePath(),self.fileparts.filename+'_Archive')
            archiveDict.CopyArchiveFilesToDestination(archiveDir)
            SignalIntegrity.App.Project.Write(self,os.path.join(archiveDir,self.fileparts.FullFilePathExtension('.si')))
            archiveDict.ZipArchive(archiveName=os.path.join(self.fileparts.AbsoluteFilePath(),self.fileparts.filename+'.siz'), archiveDir=self.fileparts.filename+'_Archive')
        except SignalIntegrityExceptionArchive as e:
            msg.destroy()
            messagebox.showerror('During archiving:',e.message)
            return
        except Exception as e:
            msg.destroy()
            messagebox.showerror('During archiving:','An unknown error occurred')
            return
        msg.destroy()
        msg=messagebox.showinfo('Archive complete','Archive created: '+os.path.join(self.fileparts.AbsoluteFilePath(),self.fileparts.filename+'.siz'))

    def RegressionArchiveFile(self):
        # the regression archive is derived from the project name, so it follows the project
        return os.path.splitext(self.fileparts.FullFilePathExtension('.si'))[0]+'_regression.siz'

    def onAbortRegression(self):
        self._regressionAborted=True

    def _StartRegressionProgress(self):
        self._regressionAborted=False
        self._regressionProgressStack=[]
        self.statusbar.ShowAbort(self.onAbortRegression)

    def _FinishRegressionProgress(self):
        self.statusbar.HideAbort()

    def onGenerateRegression(self):
        from SignalIntegrity.App.Regression import GenerateRegression
        projectFile=self.fileparts.FullFilePathExtension('.si')
        if not projectFile:
            return
        archiveFile=self.RegressionArchiveFile()
        if os.path.exists(archiveFile) and not messagebox.askyesno(
                'Generate Regression','The regression archive exists. Overwrite it?',parent=self):
            return
        self._StartRegressionProgress()
        try:
            result=GenerateRegression(projectFile,archiveFile,
                               callback=self._RegressionProgress)
            if self._regressionAborted:
                messagebox.showinfo('Regression','Regression archive generation aborted',parent=self)
            else:
                messagebox.showinfo('Regression','Regression archive generated: '+archiveFile,parent=self)
        except Exception as e:
            messagebox.showerror('Regression','Regression archive generation failed: '+str(e),parent=self)
        finally:
            self._FinishRegressionProgress()

    def onRunRegression(self):
        projectFile=self.fileparts.FullFilePathExtension('.si')
        if not projectFile:
            return
        archiveFile=self.RegressionArchiveFile()
        if not os.path.exists(archiveFile):
            messagebox.showerror('Regression',
                                 'No regression archive for this project.\nGenerate one first.',parent=self)
            return
        self._StartRegressionProgress()
        try:
            from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless
            app=SignalIntegrityAppHeadless()
            if not app.OpenProjectFile(projectFile):
                raise ValueError('project could not be opened')
            results=app.RunRegression(archiveFile,callback=self._RegressionProgress)
            if self._regressionAborted:
                messagebox.showinfo('Regression','Regression run aborted',parent=self)
            else:
                failures=[result for result in results if not result.ok]
                if failures:
                    messagebox.showerror('Regression',str(len(failures))+' regression checks failed:\n\n'+
                                         '\n'.join(str(result) for result in failures),parent=self)
                else:
                    messagebox.showinfo('Regression','Regression passed: '+str(len(results))+' checks',parent=self)
        except Exception as e:
            messagebox.showerror('Regression','Regression run failed: '+str(e),parent=self)
        finally:
            self._FinishRegressionProgress()
            self.OpenProjectFile(self.fileparts.FullFilePathExtension('.si'),showError=False)

    def _RegressionProgress(self,percent,message=None,name=None):
        """Updates the status bar with nested file names and percentage."""
        # a pressed abort button stops the traversal by returning False downstream
        if getattr(self,'_regressionAborted',False):
            return False
        if name is not None:
            message=name
        if message is not None and 'complete' in str(message).lower():
            self.statusbar.set('%s',str(message))
            self.update()
            return True
        if message is not None:
            message=str(message)
            if message.startswith('+'):
                self._regressionProgressStack.append(message[1:])
            elif message == '-':
                if self._regressionProgressStack:
                    self._regressionProgressStack.pop()
            elif message:
                if self._regressionProgressStack:
                    self._regressionProgressStack[-1]=message
                else:
                    self._regressionProgressStack.append(message)
        path=' / '.join(self._regressionProgressStack)
        statusText=str(int(percent))+'%'+((' '+path) if path else '')
        self.statusbar.set('%s',statusText)
        self.update()
        return True

    def ExtractArchive(self,filename,args={}):
        if filename is None:
            return

        msg=InformationMessage(self,'Extracting Archive','Extracting Archive: '+self.fileparts.filename+'.siz\n Please wait.....')

        try:
            Archive.ExtractArchive(filename)
        except:
            msg.destroy()
            messagebox.showerror('During archive extraction:','Extraction Failed.')
            return

        msg.destroy()

        fp=FileParts(filename)

        if os.path.exists(fp.AbsoluteFilePath()+'/'+fp.FileNameTitle()+'_Archive'+'/'+fp.FileNameTitle()+'.si'):
            filename=fp.AbsoluteFilePath()+'/'+fp.FileNameTitle()+'_Archive'+'/'+fp.FileNameTitle()+'.si'
            msg=messagebox.showinfo('Archive Extraction','Archive Extraction Complete')
        else:
            filename=AskOpenFileName(title='Archive Extraction Complete',
                                     filetypes=[('si', '.si')],
                                     initialdir=fp.AbsoluteFilePath()+'/'+fp.FileNameTitle()+'_Archive',
                                     initialfile=fp.FileNameTitle()+'.si')
        if filename is None:
            return

        self.OpenProjectFile(filename,args=args)

    def onExtractArchive(self):
        if not self.CheckSaveCurrentProject():
            return

        filename=AskOpenFileName(filetypes=[('siz', '.siz')],
                                 initialdir=self.fileparts.AbsoluteFilePath(),
                                 initialfile=self.fileparts.FileNameWithExtension('.siz'))

        self.ExtractArchive(filename)

    def onFreshenArchive(self):
        if not self.CheckSaveCurrentProject():
            return

        if not messagebox.askokcancel('Freshen Archive', 'Are you sure?\nThis will overwrite the contents of the archive.'):
            return

        msg=InformationMessage(self,'Archive Freshening','Freshening Archive. Please wait.....')
        try:
            Archive.Freshen(self.fileparts.FileNameWithExtension())
        except:
            msg.destroy()
            messagebox.showerror('Archive Freshening','Freshening Failed')
            return
        msg.destroy()
        msg=messagebox.showinfo('Archive Freshening','Archive Freshened')


    def onUnExtractArchive(self):
        if not Archive.InAnArchive(self.fileparts.FullFilePathExtension()):
            return

        if not messagebox.askokcancel('Unexctract Archive', 'Are you absolutely sure?\nThis will delete all of the files in current directory'):
            return
        msg=InformationMessage(self,'Archive Unextract','Unextracting Archive. Please wait.....')
        try:
            self.onCloseProject()
            Archive.UnExtractArchive(self.fileparts.AbsoluteFilePath())
        except:
            msg.destroy()
            messagebox.showerror('Archive Unextract','Unextraction Failed')
            return
        msg.destroy()
        msg=messagebox.showinfo('Archive Unextract','Archive Unextracted')

def main():
    import argparse
    parser = argparse.ArgumentParser(
                    prog='SignalIntegrity',
                    description='Signal and Power Integrity Tools',
                    epilog='SignalIntegrity')
    parser.add_argument('filename',nargs='?',default=None)           # positional argument
    parser.add_argument('-pwd', '--pwd')      # option that takes a value
    parser.add_argument('-e', '--external', action='store_true')  # on/off flag
    readOnlyGroup = parser.add_mutually_exclusive_group()
    readOnlyGroup.add_argument('-r', '--readonly', dest='readOnly', action='store_true', default=None)
    readOnlyGroup.add_argument('-w', '--writable', dest='readOnly', action='store_false', default=None)
    args, unknown = parser.parse_known_args()

    argsDict=dict(zip(unknown[0::2],unknown[1::2]))
    SignalIntegrityApp(args.filename,pwd=args.pwd,external=args.external,args=argsDict,readOnly=args.readOnly)
 
if __name__ == '__main__': # pragma: no cover
    runProfiler=False

    if runProfiler:
        import cProfile
        cProfile.run('main()','stats')

        import pstats
        p = pstats.Stats('stats')
        p.strip_dirs().sort_stats('cumulative').print_stats(100)
    else:
        main()
