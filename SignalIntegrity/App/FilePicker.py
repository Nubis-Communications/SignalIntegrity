"""
FilePicker.py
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

import re
import sys
import tkinter as tk
from tkinter import filedialog

from SignalIntegrity.App.Files import FileParts
from SignalIntegrity.App.Dialogs import ThemedFileDialog,UseThemedDialogs

def _ScaledNativeFileDialogGeometry(geometry,requestedWidth,requestedHeight,
                                    displayScale,screenWidth,screenHeight):
    match=re.fullmatch(r'(\d+)x(\d+)([+-]\d+)?([+-]\d+)?',geometry)
    if match is None:
        raise ValueError('Unexpected native file dialog geometry: '+geometry)
    currentWidth,currentHeight=map(int,match.group(1,2))
    x=int(match.group(3) or 0)
    y=int(match.group(4) or 0)
    if match.group(3) and match.group(3).startswith('-'):
        x=screenWidth-currentWidth+x
    if match.group(4) and match.group(4).startswith('-'):
        y=screenHeight-currentHeight+y

    maxWidth=max(1,screenWidth-80)
    maxHeight=max(1,screenHeight-80)
    width=min(round(requestedWidth*displayScale),maxWidth)
    height=min(round(requestedHeight*displayScale),maxHeight)
    x=max(0,min(x,screenWidth-width))
    y=max(0,min(y,screenHeight-height))
    return f'{width}x{height}+{x}+{y}'

def _ConfigureNativeX11FileDialogResize(parent):
    root=parent._root() if parent is not None else tk._default_root
    if root is None or not sys.platform.startswith('linux'):
        return
    if root.tk.call('tk','windowingsystem') != 'x11':
        return
    displayScale=max(1.0,float(root.tk.call('tk','scaling'))/(96.0/72.0))
    if displayScale <= 1.0 or getattr(root,'_nativeFileDialogResizeBinding',False):
        return

    def resizeBeforeExpose(event):
        dialog=str(event.widget)
        if root.tk.call('winfo','class',dialog) != 'TkFDialog':
            return
        geometry=str(root.tk.call('wm','geometry',dialog))
        screenWidth=int(root.tk.call('winfo','screenwidth',dialog))
        screenHeight=int(root.tk.call('winfo','screenheight',dialog))
        geometry=_ScaledNativeFileDialogGeometry(
            geometry,
            int(root.tk.call('winfo','reqwidth',dialog)),
            int(root.tk.call('winfo','reqheight',dialog)),
            max(1.0,float(root.tk.call('tk','scaling'))/(96.0/72.0)),
            screenWidth,
            screenHeight
        )
        root.tk.call('wm','geometry',dialog,geometry)
        root.update_idletasks()

    root.bind_class('TkFDialog','<Map>',resizeBeforeExpose,add='+')
    root._nativeFileDialogResizeBinding=True

def _FileNameChecker(filename):
    if filename is None:
        return None
    if isinstance(filename,tuple):
        return None
    filename=str(filename)
    if filename=='':
        return None
    return filename

def AskSaveAsFilename(**kw):
    if UseThemedDialogs(kw.get('parent')):
        filename=ThemedFileDialog('save',**kw).Show()
    else:
        _ConfigureNativeX11FileDialogResize(kw.get('parent'))
        filename=filedialog.asksaveasfilename(**kw)
    return _FileNameChecker(filename)

def AskOpenFileName(**kw):
    if 'filetypes' in kw:
        if 'initialfile' in kw:
            ext=FileParts(kw['initialfile']).fileext
            filetypes=kw['filetypes']
            filetypeext=[lext for (filetype,lext) in filetypes]
            if ext in filetypeext:
                extindex=filetypeext.index(ext)
                if extindex != 0:
                    kw['filetypes']=[filetypes[extindex]]+filetypes[0:extindex]+filetypes[extindex+1:]
    if UseThemedDialogs(kw.get('parent')):
        filename=ThemedFileDialog('open',**kw).Show()
    else:
        _ConfigureNativeX11FileDialogResize(kw.get('parent'))
        filename=filedialog.askopenfilename(**kw)
    return _FileNameChecker(filename)

def AskOpenDirectory(**kw):
    filedir=ThemedFileDialog('directory',**kw).Show() if UseThemedDialogs(kw.get('parent')) else filedialog.askdirectory(**kw)
    return _FileNameChecker(filedir)
