"""Tests for the standalone image clipboard adapter, without a clipboard."""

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

import ctypes
import os
import subprocess
import unittest
from unittest import mock

from PIL import Image

from SignalIntegrity.App import AnnotationClipboard as clipboard


def _result(stdout=b'',stderr=b'',returncode=0):
    return subprocess.CompletedProcess([],returncode,stdout,stderr)


class FakeWindows:
    def __init__(self):
        self.memory={}
        self.formats={}
        self.freed=[]
        self.closed=0
        self.destroyed=0
        self.fail_set=False

    def RegisterClipboardFormatW(self,name):
        return 100

    def CreateWindowExW(self,*args):
        return 123

    def DestroyWindow(self,window):
        assert window == 123
        self.destroyed+=1
        return True

    def OpenClipboard(self,window):
        self.owner=window
        return True

    def CloseClipboard(self):
        self.closed+=1
        return True

    def EmptyClipboard(self):
        assert self.owner == 123
        self.formats.clear()
        return True

    def GlobalAlloc(self,flags,size):
        buffer=ctypes.create_string_buffer(size)
        handle=ctypes.addressof(buffer)
        self.memory[handle]=buffer
        return handle

    def GlobalLock(self,handle):
        return handle

    def GlobalUnlock(self,handle):
        return True

    def GlobalSize(self,handle):
        return ctypes.sizeof(self.memory[handle])

    def GlobalFree(self,handle):
        self.freed.append(handle)
        del self.memory[handle]

    def SetClipboardData(self,format_id,handle):
        if self.fail_set:
            return 0
        self.formats[format_id]=handle
        return handle

    def IsClipboardFormatAvailable(self,format_id):
        return format_id in self.formats

    def GetClipboardData(self,format_id):
        return self.formats[format_id]


class TestAnnotationClipboard(unittest.TestCase):
    def fakeLastError(self):
        for name,value in [('set_last_error',lambda code: None),('get_last_error',lambda: 0)]:
            patcher=mock.patch.object(clipboard.ctypes,name,value,create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_wayland_round_trip_preserves_alpha(self):
        image=Image.new('RGBA',(2,1),(12,34,56,78))
        calls=[]

        def run(command,data=None,capture=True):
            calls.append((command,data,capture))
            if command[0]=='wl-copy':
                return _result()
            if '--list-types' in command:
                return _result(b'text/plain\nimage/png\n')
            return _result(calls[0][1])

        with mock.patch.dict(os.environ,{'WAYLAND_DISPLAY':'wayland-0'}), \
             mock.patch.object(clipboard.shutil,'which',side_effect=lambda name: name), \
             mock.patch.object(clipboard,'_run',side_effect=run):
            os.environ.pop('DISPLAY',None)
            clipboard._copy_linux(image)
            pasted=clipboard._paste_linux()
        self.assertEqual(pasted.mode,'RGBA')
        self.assertEqual(pasted.getpixel((0,0)),(12,34,56,78))
        self.assertEqual(calls[0][0],['wl-copy','--type','image/png'])
        self.assertFalse(calls[0][2])
        self.assertEqual(calls[2][0],['wl-paste','--type','image/png'])

    def test_x11_fallback_and_no_supported_image(self):
        run=mock.Mock(return_value=_result(b'UTF8_STRING\ntext/plain\n'))
        with mock.patch.dict(os.environ,{'WAYLAND_DISPLAY':'wayland-0','DISPLAY':':0'}), \
             mock.patch.object(clipboard.shutil,'which',side_effect=lambda name: name if name=='xclip' else None), \
             mock.patch.object(clipboard,'_run',run):
            self.assertIsNone(clipboard._paste_linux())
            run.assert_called_once_with(['xclip','-selection','clipboard','-t','TARGETS','-o'])
            clipboard._copy_linux(Image.new('RGB',(1,1)))
        self.assertEqual(run.call_args[0][0],['xclip','-selection','clipboard','-t','image/png','-i'])

    def test_empty_selection(self):
        for backend,error in [('wayland',b'No selection'),
                              ('x11',b'Error: target TARGETS not available')]:
            with self.subTest(backend=backend), \
                 mock.patch.object(clipboard,'_linux_backend',return_value=(backend,'copy','paste')), \
                 mock.patch.object(clipboard,'_run',return_value=_result(stderr=error,returncode=1)):
                self.assertIsNone(clipboard._paste_linux())

    def test_linux_errors_are_not_silent(self):
        with mock.patch.dict(os.environ):
            os.environ.pop('DISPLAY',None)
            os.environ.pop('WAYLAND_DISPLAY',None)
            with self.assertRaisesRegex(clipboard.ClipboardUnavailableError,'install'):
                clipboard._linux_backend()
        with mock.patch.object(clipboard,'_linux_backend',return_value=('x11','xclip','xclip')), \
             mock.patch.object(clipboard,'_run',return_value=_result(stderr=b"Can't open display",returncode=1)):
            with self.assertRaisesRegex(clipboard.ClipboardError,'open display'):
                clipboard._paste_linux()
            with self.assertRaisesRegex(clipboard.ClipboardError,'exit 1'):
                clipboard._copy_linux(Image.new('RGB',(1,1)))

    def test_timeout_and_invalid_image(self):
        def timeout(*args,**kwargs):
            raise subprocess.TimeoutExpired(args[0],5)
        with mock.patch.object(clipboard.subprocess,'run',side_effect=timeout):
            with self.assertRaisesRegex(clipboard.ClipboardError,'timed out'):
                clipboard._run(['wl-paste'])
        with self.assertRaisesRegex(clipboard.ClipboardError,'decode'):
            clipboard._decode(b'not an image')

    def test_subprocess_options_and_missing_executable(self):
        run=mock.Mock(return_value=_result())
        with mock.patch.object(clipboard.subprocess,'run',run):
            clipboard._run(['xclip'],b'png bytes',capture=False)
            run.assert_called_once_with(['xclip'],input=b'png bytes',
                                        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                        timeout=clipboard._TIMEOUT)
            run.side_effect=OSError('not found')
            with self.assertRaisesRegex(clipboard.ClipboardUnavailableError,'xclip'):
                clipboard._run(['xclip'])

    def test_png_encoding_handles_non_png_modes_and_palette_transparency(self):
        cmyk=Image.new('CMYK',(1,1),(0,0,0,0))
        self.assertEqual(clipboard._decode(clipboard._png(cmyk)).mode,'RGB')
        palette=Image.new('P',(1,1))
        palette.info['transparency']=0
        self.assertEqual(clipboard._decode(clipboard._png(palette)).getpixel((0,0))[3],0)

    def test_windows_png_and_dib_round_trip(self):
        self.fakeLastError()
        api=FakeWindows()
        image=Image.new('RGBA',(1,1),(12,34,56,78))
        with mock.patch.object(clipboard,'_windows_api',return_value=(api,api)):
            clipboard._copy_windows(image)
            self.assertFalse(api.freed)
            self.assertEqual(clipboard._paste_windows().getpixel((0,0)),(12,34,56,78))
            del api.formats[100]
            self.assertEqual(clipboard._paste_windows().getpixel((0,0)),(12,34,56))
            del api.formats[clipboard._CF_DIB]
            self.assertIsNone(clipboard._paste_windows())
        self.assertEqual(api.closed,4)
        self.assertEqual(api.destroyed,1)

    def test_windows_failed_transfer_frees_memory_and_closes(self):
        self.fakeLastError()
        api=FakeWindows()
        api.fail_set=True
        with mock.patch.object(clipboard,'_windows_api',return_value=(api,api)), \
             mock.patch.object(clipboard,'_win_error',side_effect=lambda action: clipboard.ClipboardError(action)):
            with self.assertRaisesRegex(clipboard.ClipboardError,'SetClipboardData'):
                clipboard._copy_windows(Image.new('RGB',(1,1)))
        self.assertEqual(len(api.freed),1)
        self.assertEqual(api.closed,1)
        self.assertEqual(api.destroyed,1)

    def test_windows_open_failure_destroys_owner(self):
        self.fakeLastError()
        api=FakeWindows()
        api.OpenClipboard=lambda window: False
        with mock.patch.object(clipboard,'_windows_api',return_value=(api,api)), \
             mock.patch.object(clipboard,'_win_error',side_effect=lambda action: clipboard.ClipboardError(action)):
            with self.assertRaisesRegex(clipboard.ClipboardError,'OpenClipboard'):
                clipboard._copy_windows(Image.new('RGB',(1,1)))
        self.assertEqual(api.closed,0)
        self.assertEqual(api.destroyed,1)

    def test_public_dispatch_and_unsupported_platform(self):
        image=Image.new('RGB',(1,1))
        copy=mock.Mock()
        with mock.patch.object(clipboard.sys,'platform','win32'), \
             mock.patch.object(clipboard,'_copy_windows',copy), \
             mock.patch.object(clipboard,'_paste_windows',return_value=image):
            clipboard.CopyImage(image)
            copy.assert_called_once_with(image)
            self.assertIs(clipboard.PasteImage(),image)
            with self.assertRaisesRegex(TypeError,'Pillow Image'):
                clipboard.CopyImage('not an image')
        with mock.patch.object(clipboard.sys,'platform','darwin'):
            with self.assertRaisesRegex(clipboard.ClipboardUnavailableError,'Windows and Linux'):
                clipboard.PasteImage()
