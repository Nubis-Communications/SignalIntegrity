"""
DrawingStateMachineReadOnly.py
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

import tkinter as tk

from SignalIntegrity.App.MenuSystemHelpers import Doer
from SignalIntegrity.App.DrawingStateMachine import DrawingStateMachine
from SignalIntegrity.App.Archive import Archive

class DrawingStateMachineReadOnly(DrawingStateMachine):
    """state machine for a project opened read-only.

    Only the NoProject and Nothing states exist - every other state of the base class
    exists solely to edit, so they all redirect to Nothing.
    """
    def ActivateDoers(self):
        app=self.parent.parent
        app.NewProjectDoer.Activate(True)
        app.OpenProjectDoer.Activate(True)
        app.CloseProjectDoer.Activate(True)
        canSave=not app.saveBlockedByArgs
        app.SaveProjectDoer.Activate(canSave)
        app.SaveAsProjectDoer.Activate(canSave)
        app.ClearProjectDoer.Activate(False)
        app.ExportNetListDoer.Activate(True)
        app.ExportTpXDoer.Activate(True)
        app.ExportPngDoer.Activate(True)
        app.ArchiveDoer.Activate(True)
        app.ExtractArchiveDoer.Activate(True)
        # neither of these edits the project, so read-only does not restrict them
        inAnArchive=Archive.InAnArchive(app.fileparts.FullFilePathExtension())
        app.FreshenArchiveDoer.Activate(inAnArchive)
        app.UnExtractArchiveDoer.Activate(inAnArchive)
        app.UndoDoer.Activate(False)
        app.RedoDoer.Activate(False)
        app.DeleteSelectedDoer.Activate(False)
        app.DuplicateSelectedDoer.Activate(False)
        app.CutSelectedDoer.Activate(False)
        app.PasteAnnotationDoer.Activate(False)
        app.AddTextAnnotationDoer.Activate(False)
        app.AddImageAnnotationDoer.Activate(False)
        app.AddPartDoer.Activate(False)
        app.AddNetNameDoer.Activate(False)
        app.AddPortDoer.Activate(False)
        app.AddMeasureProbeDoer.Activate(False)
        app.AddOutputProbeDoer.Activate(False)
        app.AddStimDoer.Activate(False)
        app.AddUnknownDoer.Activate(False)
        app.AddSystemDoer.Activate(False)
        app.DeletePartDoer.Activate(False)
        app.EditPropertiesDoer.Activate(False)
        app.DuplicatePartDoer.Activate(False)
        app.RotatePartDoer.Activate(False)
        app.FlipPartHorizontallyDoer.Activate(False)
        app.FlipPartVerticallyDoer.Activate(False)
        app.ConvertPartDoer.Activate(False)
        app.AddWireDoer.Activate(False)
        app.DeleteVertexDoer.Activate(False)
        app.DuplicateVertexDoer.Activate(False)
        app.DeleteWireDoer.Activate(False)
        # pan and zoom write the grid and origin into the project
        app.ZoomInDoer.Activate(False)
        app.ZoomOutDoer.Activate(False)
        app.PanDoer.Activate(False)
        app.ViewPictureDoer.Activate(False)
        app.CalculationPropertiesDoer.Activate(False)
        app.PostProcessingDoer.Activate(False)
        app.SParameterViewerDoer.Activate(True)
        app.VariablesDoer.Activate(False)
        app.EquationsDoer.Activate(False)
        app.ParameterizeDoer.Activate(False)
        app.HelpDoer.Activate(True)
        app.ControlHelpDoer.Activate(True)
        app.EscapeDoer.Activate(False)
        app.MakeWritableDoer.Activate(True)
        app.MakeReadOnlyDoer.Activate(False)

    def Nothing(self,force=False):
        if getattr(self,'state',None)=='Calculating':
            return
        if not hasattr(self,'state'):
            self.state=''
        if self.state != 'Nothing' or force:
            self.parent.canvas.config(cursor='left_ptr')
            self.state='Nothing'
            self.UnselectAllDevices()
            self.UnselectAllWires()
            self.UnselectAllAnnotations()
            Doer.inHelp = False
            self.parent.parent.config(cursor='left_ptr')
            for sequence in ['<Button-1>','<Shift-Button-1>','<Shift-B1-Motion>',
                             '<Shift-ButtonRelease-1>','<Control-Button-1>','<Control-B1-Motion>',
                             '<Control-ButtonRelease-1>','<Button-3>','<Control-Button-3>','<B1-Motion>',
                             '<ButtonRelease-1>','<ButtonRelease-3>','<Double-Button-1>',
                             '<Motion>','<Right>','<Left>','<Up>','<Down>','<Escape>']:
                self.parent.canvas.unbind(sequence)
            self.parent.canvas.bind('<Button-3>',self.onMouseButton3_Nothing)
            self.parent.canvas.bind('<Control-Button-3>',self.onControlMouseButton3_Nothing)
            self.parent.focus_set()
            self.ActivateDoers()
            self.parent.parent.PanDoer.toolBarElement.button.config(relief=tk.RAISED)
            self.parent.parent.statusbar.set('Read Only')
            self.parent.DrawSchematic()

    def onMouseButton3_Nothing(self,event):
        if getattr(event,'state',0) & 0x0004:
            return 'break'
        if not self.Locked():
            self.SaveButton2Coordinates(event)
            for device in self.parent.schematic.deviceList:
                if device.IsAt(self.parent.Button2Coord,self.parent.Button2Augmentor,0.1):
                    from SignalIntegrity.App.DeviceProperties import DeviceViewMenuActions
                    actions=DeviceViewMenuActions(device,editable=False)
                    if len(actions) > 0:
                        self.SelectDeviceForView(device)
                        menu=tk.Menu(self.parent,tearoff=0)
                        for label,action in actions:
                            menu.add_command(label=label,command=lambda action=action: self.ViewDevice(device,action))
                        self.parent.tk.call('tk_popup',menu,event.x_root,event.y_root)
                    break
            self.Unlock()

    def onControlMouseButton3_Nothing(self,event):
        if not self.Locked():
            self.SaveButton2Coordinates(event)
            for device in self.parent.schematic.deviceList:
                if device.IsAt(self.parent.Button2Coord,self.parent.Button2Augmentor,0.1):
                    from SignalIntegrity.App.DeviceProperties import DeviceViewMenuActions
                    actions=DeviceViewMenuActions(device,editable=False)
                    if len(actions) > 0:
                        # ctrl-right-click prefers opening the associated project over other view actions
                        actionKeys=[action for label,action in actions]
                        action='openproject' if 'openproject' in actionKeys else actions[0][1]
                        self.SelectDeviceForView(device)
                        self.ViewDevice(device,action)
                    break
            self.Unlock()
        return 'break'

    def SelectDeviceForView(self,device):
        self.UnselectAllDevices()
        device.selected=True
        self.parent.DrawSchematic()
        self.parent.update_idletasks()

    def ViewDevice(self,device,action):
        from SignalIntegrity.App.DeviceProperties import PerformDeviceViewAction
        PerformDeviceViewAction(self.parent.parent,device,action)
        if action == 'file':
            self.UnselectAllDevices()
            self.parent.DrawSchematic()

    def DeviceSelected(self,force=False):
        self.Nothing(True)
    def WireSelected(self,force=False):
        self.Nothing(True)
    def AnnotationSelected(self,force=False):
        self.Nothing(True)
    def PartLoaded(self,force=False):
        self.Nothing(True)
    def WireLoaded(self,force=False):
        self.Nothing(True)
    def Panning(self,force=False):
        self.Nothing(True)
    def Selecting(self,force=False):
        self.Nothing(True)
    def MultipleSelections(self,force=False):
        self.Nothing(True)
    def SelectingMore(self,force=False):
        self.Nothing(True)
    def MultipleItemsOnClipboard(self,force=False):
        self.Nothing(True)

    def DispatchBasedOnSelections(self,nothingSelectedState=None):
        self.Nothing(True)

    def MoveSelectedObjects(self,x,y):
        pass
    def MoveDrawingOrigin(self,x,y):
        pass
