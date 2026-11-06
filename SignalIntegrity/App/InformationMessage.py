"""
InformationDialog.py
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

import sys
import time
import tkinter as tk

import SignalIntegrity.App.Project
from SignalIntegrity.App.MenuSystemHelpers import ToolBarElement

class InformationMessage(tk.Toplevel):
    def __init__(self, parent, title, message, atPointer=False, topmost=False):
        tk.Toplevel.__init__(self, parent)
        self.withdraw()
        self.parent=parent
        self.title(title)
        if topmost:
            self.attributes('-topmost', True)
        self.info=ToolBarElement(self,iconfile=SignalIntegrity.App.IconsDir+'dialog-information-4.gif',
                                borderwidth=0).button
        self.info.pack(side=tk.LEFT,fill=tk.BOTH,expand=tk.YES)
        self.label=tk.Label(self,height=3,width=50,text=message)
        self.label.pack(side=tk.LEFT,expand=tk.YES, fill=tk.BOTH)
        if atPointer:
            self.PlaceAtPointer()
        self.deiconify()
        self.lift(self.parent)
        self.update_idletasks()
        self.grab_set()

    def PlaceAtPointer(self):
        self.update_idletasks()
        width,height=self.winfo_reqwidth(),self.winfo_reqheight()
        x,y=self.winfo_pointerxy()
        x=max(0,min(x-width//2,self.winfo_screenwidth()-width))
        y=max(0,min(y-height//2,self.winfo_screenheight()-height))
        self.geometry('%+d%+d' % (x,y))

class DelayedInformationMessage(object):
    """Context manager that shows an InformationMessage only when the enclosed work is slow.

    The enclosed work blocks the Tk event loop, so a Tk timer cannot fire while it runs.  Instead,
    a profile hook on the calling thread watches the clock and creates (and keeps repainting) the
    message once the delay expires.  Poll() can be called directly from long-running loops."""
    active=False
    repaintInterval=0.2
    def __init__(self,parent,title,message,delay=0.5):
        self.parent=parent
        self.title=title
        self.text=message
        self.delay=delay
        self.message=None
        self.nested=False
        self.hooked=False
    def __enter__(self):
        self.nested=DelayedInformationMessage.active
        if self.nested:
            return self
        DelayedInformationMessage.active=True
        self.message=None
        self.deadline=time.perf_counter()+self.delay
        self.hooked=sys.getprofile() is None
        if self.hooked:
            sys.setprofile(self.Profile)
        return self
    def __exit__(self,excType,excValue,traceback):
        if self.nested:
            return False
        if self.hooked:
            sys.setprofile(None)
            self.hooked=False
        DelayedInformationMessage.active=False
        if self.message is not None:
            try:
                if self.message.winfo_exists():
                    self.message.destroy()
            except tk.TclError:
                pass
            self.message=None
        return False
    def Profile(self,frame,event,arg):
        if event == 'call' and time.perf_counter() >= self.deadline:
            self.Poll()
    def Poll(self):
        if self.nested or time.perf_counter() < self.deadline:
            return
        try:
            if self.message is None:
                self.message=InformationMessage(self.parent,self.title,self.text,atPointer=True)
            else:
                self.message.update_idletasks()
        except tk.TclError:
            if self.hooked:
                sys.setprofile(None)
                self.hooked=False
        self.deadline=time.perf_counter()+self.repaintInterval
