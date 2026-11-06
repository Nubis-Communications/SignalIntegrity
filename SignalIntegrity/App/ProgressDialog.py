"""
ProgressDialog.py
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

import SignalIntegrity.App.Project
import SignalIntegrity.App.Preferences

from math import floor

class ProgressDialog(tk.Toplevel):
    def __init__(self, parent, title, classOfThing, thingToDo, granularity=1.0):
        tk.Toplevel.__init__(self, parent)
        self.withdraw()
        self.parent=parent
        self.transient(parent)
        self.attributes('-topmost',True)
        self.title(title)
        self.img = tk.PhotoImage(file=SignalIntegrity.App.IconsBaseDir+'AppIcon2.gif')
        self.tk.call('wm', 'iconphoto', self._w, self.img)
        self.useProgressDialog = SignalIntegrity.App.Preferences['Appearance.ProgressDialog']
        if self.useProgressDialog:
            self.protocol("WM_DELETE_WINDOW", self.destroy)
            self.barFrame=tk.Frame(self)
            self.barFrame.pack(side=tk.TOP)
            self.bar = tk.Canvas(self.barFrame,relief=tk.SUNKEN,borderwidth=1,width=600,height=10)
            self.bar.pack(side=tk.TOP,fill=tk.BOTH,expand=tk.YES)
            self.buttonFrame=tk.Frame(self)
            self.buttonFrame.pack(side=tk.TOP)
            self.stopButton = tk.Button(self.buttonFrame,text='Stop',command=self.onStop)
            self.stopButton.pack(side=tk.TOP,fill=tk.BOTH,expand=tk.NO)
        else:
            self.protocol("WM_DELETE_WINDOW", self.onStop)
        self.stopCommand=False
        self.isShowing=False
        self.titleList=[title]
        self.thingToDo = thingToDo
        self.classOfThing = classOfThing
        self.currentPercent = -1
        self.granularity = granularity
        self.geometry("%+d%+d" % (self.parent.root.winfo_x()+self.parent.root.winfo_width()/2-self.winfo_width()/2,
            self.parent.root.winfo_y()+self.parent.root.winfo_height()/2-self.winfo_height()/2))
        self.resizable(False, False)
        if self.useProgressDialog:
            self.deiconify()
            self.wait_visibility(self)
            self.grab_set()
        else:
            self.parent.statusbar.ShowAbort(self.onStop)
    def destroy(self):
        if not self.useProgressDialog:
            self.parent.statusbar.HideAbort()
        tk.Toplevel.destroy(self)
    def onStop(self):
        self.stopCommand=True
    def Callback(self,number,name=None):
        if not self.isShowing:
            if self.stopCommand:
                self.destroy()
                return False
        self.isShowing=True
        if name != None and len(name) > 0:
            if name[0] == '+':
                self.titleList.append(name[1:])
            elif name[0] == '-':
                self.titleList=self.titleList[:-1]
            if len(self.titleList) > 0:
                self.title(self.titleList[-1])
        percent = floor(number/self.granularity)
        if percent != self.currentPercent or name != None:
            self.currentPercent = percent
            if self.useProgressDialog:
                self.bar.create_rectangle(0,0,600*number/100.0,10,fill='blue')
                self.bar.create_rectangle(600*number/100.0,0,600,10,fill='white',outline='white')
            else:
                statusText = self.titleList[-1] if len(self.titleList) > 0 else ''
                self.parent.statusbar.set('%s', statusText+' '+str(percent)+'%')
            self.update()
        if self.stopCommand:
            self.destroy()
            return False
        return True
    def GetResult(self):
        interaction=getattr(self.parent,'CalculationInteraction',None)
        if interaction is not None:
            with interaction():
                return self._GetResult()
        return self._GetResult()

    def _GetResult(self):
        self.classOfThing.InstallCallback(self.Callback)
        # Disable interaction with the schematic while the calculation runs by
        # temporarily removing the canvas widget's own bind tag - the drawing state
        # machine's mouse/keyboard bindings live on that tag, so removing it stops
        # the user from selecting or editing the schematic mid-calculation.  The
        # progress dialog and the status-bar abort button are separate widgets and
        # remain active.  The bind tags are restored when the calculation finishes
        # or is aborted.
        canvas=None
        canvasBindtags=None
        drawing=getattr(self.parent,'Drawing',None)
        canvas=getattr(drawing,'canvas',None)
        if canvas is not None:
            canvasBindtags=canvas.bindtags()
            widgetBindtag=str(canvas)
            if widgetBindtag in canvasBindtags:
                canvas.bindtags(tuple(tag for tag in canvasBindtags if tag != widgetBindtag))
        try:
            self.Callback(0)
            self.result = self.thingToDo()
        except:
            raise
        finally:
            if canvas is not None and canvasBindtags is not None:
                canvas.bindtags(canvasBindtags)
            self.destroy()
            self.classOfThing.RemoveCallback()
        return self.result
