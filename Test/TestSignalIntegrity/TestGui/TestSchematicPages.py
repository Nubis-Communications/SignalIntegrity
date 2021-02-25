"""Tests for schematic page import and export."""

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

import copy
import os
import re
import shutil
import tempfile
import time
import tkinter as tk
import unittest
import warnings
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch


class TestResultsDockCascade(unittest.TestCase):
    def setUp(self):
        from SignalIntegrity.App.ResultsDock import ResultsDock
        self.ResultsDock=ResultsDock
        root=Mock()
        root.winfo_rootx.return_value=200
        root.winfo_rooty.return_value=200
        self.dock=SimpleNamespace(app=SimpleNamespace(root=root),cascadeAfterId=None,
                                  after=Mock(return_value='timer'),after_cancel=Mock())
        self.dock.CancelCascade=lambda:ResultsDock.CancelCascade(self.dock)

    def window(self,width,height,screenWidth,screenHeight):
        window=Mock()
        window.winfo_exists.return_value=True
        window.winfo_reqwidth.return_value=width
        window.winfo_reqheight.return_value=height
        window.winfo_screenwidth.return_value=screenWidth
        window.winfo_screenheight.return_value=screenHeight
        window.winfo_x.return_value=-1
        window.winfo_y.return_value=-1
        return window

    def test_cascade_requests_normal_and_wrapped_positions(self):
        windows=[self.window(100,100,1000,1000),
                 self.window(200,120,260,180),
                 self.window(300,100,260,1000)]
        self.ResultsDock.Cascade(self.dock,windows)
        for window,geometry in zip(windows,('+230+230','+0+0','+0+290')):
            window.geometry.assert_called_once_with(geometry)
        self.dock.after.assert_called_once()

    def test_cascade_retries_until_placed_without_raising_windows(self):
        window=self.window(100,100,1000,1000)
        self.ResultsDock.Cascade(self.dock,[window])
        callback,args=self.dock.after.call_args.args[1:]
        callback(args)
        self.assertEqual(window.geometry.call_count,2)
        window.winfo_x.return_value=230
        window.winfo_y.return_value=230
        callback,args=self.dock.after.call_args.args[1:]
        callback(args)
        self.assertEqual(window.geometry.call_count,2)
        self.assertIsNone(self.dock.cascadeAfterId)
        window.lift.assert_not_called()


class TestSchematicPages(unittest.TestCase):
    def setUp(self):
        try:
            root=tk.Tk()
        except tk.TclError:
            if os.environ.get('SIGNALINTEGRITY_REQUIRE_GUI_TESTS') == '1':
                raise
            self.skipTest('No Tk display available')
        root.update_idletasks()
        root.destroy()
        import SignalIntegrity.App
        from SignalIntegrity.App.SignalIntegrityApp import SignalIntegrityApp
        self.previousProject=SignalIntegrity.App.Project
        self.previousPreferences=SignalIntegrity.App.Preferences
        self.cwd=os.getcwd()
        self.directory=tempfile.TemporaryDirectory()
        from SignalIntegrity.App.Preferences import Preferences
        preferences=os.path.join(self.directory.name,'preferences.xml')
        sourcePreferences=Preferences.ResolveFileName()
        if os.path.isfile(sourcePreferences):
            shutil.copy2(sourcePreferences,preferences)
        environment=patch.dict(os.environ,{Preferences.envVar:preferences})
        environment.start()
        self.addCleanup(environment.stop)
        self.addCleanup(self.cleanup)
        self.app=SignalIntegrityApp('',runMainLoop=False)
        options=patch.object(self.app,'SelectPageImportOptions',return_value=(False,False))
        self.options=options.start()
        self.addCleanup(options.stop)
        self.sourceDir=Path(self.directory.name)/'source'
        self.targetDir=Path(self.directory.name)/'target'
        self.sourceDir.mkdir()
        self.targetDir.mkdir()
        self.makeProjects()

    def cleanup(self):
        import SignalIntegrity.App
        if hasattr(self,'app'):
            self.app.root.update_idletasks()
            self.app.root.destroy()
        os.chdir(self.cwd)
        self.directory.cleanup()
        SignalIntegrity.App.Project=self.previousProject
        SignalIntegrity.App.Preferences=self.previousPreferences

    def makeProjects(self):
        from SignalIntegrity.App.Device import DeviceList,DeviceResistor,DeviceFile,Port
        from SignalIntegrity.App.ProjectFile import ProjectFile,SchematicPageConfiguration,VariableConfiguration
        from SignalIntegrity.App.ProjectFileBase import ProjectFileBase
        from SignalIntegrity.App.Wire import Vertex,Wire

        resistor=copy.deepcopy(next(device for device in DeviceList
                                     if isinstance(device,DeviceResistor) and device['ports'].GetValue()==1))
        resistor['ref']['Value']='R1'
        resistor.partPicture.current.SetOrigin((6,7))
        fileDevice=copy.deepcopy(next(device for device in DeviceList if isinstance(device,DeviceFile)))
        fileDevice['ref']['Value']='D1'
        fileDevice['file']['Value']='channel.s2p'
        fileDevice.partPicture.current.SetOrigin((12,7))
        source=ProjectFile()
        source.WritePageDevices(source.PageDrawings()[0],[resistor,Port(1),fileDevice])
        source['Drawing.Schematic.Wires']=[Wire([Vertex((6,7)),Vertex((9,7))])]
        variable=VariableConfiguration()
        variable['Name']='newvar'
        variable['Value']='3'
        fileVariable=VariableConfiguration()
        fileVariable['Name']='sourcefile'
        fileVariable['Type']='file'
        fileVariable['Value']='other.s2p'
        source['Variables.Items']=[variable,fileVariable]
        source['Equations'].PutTextString('newvar=3')
        page=SchematicPageConfiguration()
        page['Name']='Not imported'
        source['Pages']=[page]
        self.source=str(self.sourceDir/'source.si')
        ProjectFileBase.Write(source,self.source)

        target=ProjectFile()
        target.WritePageDevices(target.PageDrawings()[0],[resistor,Port(1)])
        variable=VariableConfiguration()
        variable['Name']='x'
        variable['Value']='2'
        fileVariable=VariableConfiguration()
        fileVariable['Name']='channel'
        fileVariable['Type']='file'
        fileVariable['Value']='shared.s2p'
        target['Variables.Items']=[variable,fileVariable]
        target['Equations'].PutTextString('x=2')
        self.target=str(self.targetDir/'target.si')
        ProjectFileBase.Write(target,self.target)
        self.app.OpenProjectFile(self.target,showError=False,readOnly=False)
        self.app.root.update()
        self.assertEqual(self.app.fileparts.filename,'target')

    def addPage(self):
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName',return_value=self.source), \
             patch('tkinter.simpledialog.askstring',return_value='Imported'):
            self.app.onAddSchematicPageFromProject()

    def test_project_picture_is_available_from_view_menu_not_toolbar(self):
        doer=self.app.ViewPictureDoer
        self.assertIsNone(doer.toolBarElement)
        self.assertIsNotNone(self.app.AddImageAnnotationDoer.toolBarElement)
        menu=doer.menuElement.menu
        self.assertEqual(doer.menuElement.label,'View Embedded Picture')
        with patch.object(doer,'command') as viewPicture:
            menu.invoke('View Embedded Picture')
        viewPicture.assert_called_once_with()

    def test_annotation_placement_alpha_resize_export_and_history(self):
        import SignalIntegrity.App
        from PIL import Image,ImageTk
        from SignalIntegrity.App.ProjectFile import AnnotationConfiguration
        from SignalIntegrity.App.SchematicAnnotation import DecodeImage,FitText,ImageAnnotation
        from SignalIntegrity.App.TikZ import TikZ
        from SignalIntegrity.App.TpX import TpX

        drawing=self.app.Drawing
        project=SignalIntegrity.App.Project
        netlist=self.app.NetListText()
        text=AnnotationConfiguration()
        text['Kind']='text'
        text['Text']='Line & one\nLine # two'
        text['Color']='#1278ab'
        FitText(text,drawing.canvas,drawing.DisplayGrid())
        self.app.PlaceAnnotation(text)
        grid=drawing.DisplayGrid()
        props=project['Drawing.DrawingProperties']
        def event(x,y):
            return SimpleNamespace(x=(x+props['Originx'])*grid,y=(y+props['Originy'])*grid)
        drawing.stateMachine.onMouseButton1_MultipleItemsOnClipboard(event(18,3))
        self.assertEqual(drawing.stateMachine.state,'AnnotationSelected')
        image=ImageAnnotation(Image.new('RGBA',(4,2),(255,0,0,64)))
        self.app.PlaceAnnotation(image)
        drawing.stateMachine.onMouseButton1_MultipleItemsOnClipboard(event(22,8))
        annotations=project['Drawing.Schematic.Annotations']
        self.assertEqual(len(annotations),2)
        self.assertEqual(DecodeImage(annotations[1]).getpixel((0,0)),(255,0,0,64))
        drawn=next(iter(drawing.annotationImages.values()))
        self.assertEqual(ImageTk.getimage(drawn).getpixel((0,0))[3],64)
        selected=annotations[1]
        start=event(selected['Coord'][0]+selected['Width'],selected['Coord'][1]+selected['Height'])
        drawing.stateMachine.onMouseButton1_AnnotationSelected(start)
        drawing.stateMachine.onMouseButton1Motion_AnnotationSelected(event(34,14))
        drawing.stateMachine.onMouseButton1Release_AnnotationSelected(event(34,14))
        self.assertAlmostEqual(selected['Width'],12.0)
        self.assertAlmostEqual(selected['Height'],6.0)
        self.assertEqual(self.app.NetListText(),netlist)
        tikz=''.join(drawing.DrawSchematic(TikZ()).Finish().lineList)
        tpx=''.join(drawing.DrawSchematic(TpX()).Finish().lineList)
        self.assertIn(r'Line \& one',tikz)
        self.assertIn(r'Line \# two',tikz)
        self.assertIn('Line &amp; one',tpx)
        self.assertNotIn('includegraphics',tikz)
        drawing.DeleteSelected()
        self.assertEqual(len(project['Drawing.Schematic.Annotations']),1)
        self.app.onUndo()
        self.assertEqual(len(project['Drawing.Schematic.Annotations']),2)
        self.assertAlmostEqual(project['Drawing.Schematic.Annotations'][1]['Width'],12.0)
        self.app.onRedo()
        self.assertEqual(len(project['Drawing.Schematic.Annotations']),1)

    def test_annotation_mixed_selection_and_external_clipboard(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProjectFile import AnnotationConfiguration
        from SignalIntegrity.App.SchematicAnnotation import FitText
        project=SignalIntegrity.App.Project
        drawing=self.app.Drawing
        annotation=AnnotationConfiguration()
        annotation['Kind']='text'
        annotation['Text']='first'
        annotation['Coord']=(20,4)
        FitText(annotation,drawing.canvas,drawing.DisplayGrid())
        project['Drawing.Schematic.Annotations']=[annotation]
        drawing.schematic.deviceList[0].selected=True
        annotation['Selected']=True
        drawing.Button1Coord=(20,4)
        drawing.Button1Augmentor=(0,0)
        drawing.stateMachine.DispatchBasedOnSelections()
        self.assertEqual(drawing.stateMachine.state,'Multiple Selections')
        with patch.object(self.app,'CopyAnnotationToSystemClipboard',return_value=True):
            drawing.DuplicateMultipleSelections()
        self.assertEqual(len(drawing.annotationsToDuplicate),1)
        self.assertEqual(len(drawing.devicesToDuplicate),1)
        with patch.object(self.app.root,'clipboard_get',return_value='external text'), \
             patch.object(self.app.root,'focus_get',return_value=drawing.canvas), \
             patch('SignalIntegrity.App.AnnotationClipboard.PasteImage',return_value=None):
            self.app.onPasteAnnotation()
        self.assertEqual(drawing.annotationsToDuplicate[0]['Text'],'external text')
        self.assertEqual(drawing.devicesToDuplicate,[])

    def test_annotation_only_page_import_and_read_only_commands(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProjectFile import AnnotationConfiguration,ProjectFile
        from SignalIntegrity.App.ProjectFileBase import ProjectFileBase
        source=ProjectFile()
        annotation=AnnotationConfiguration()
        annotation['Kind']='text'
        annotation['Text']='annotation only'
        annotation['Coord']=(3,4)
        source['Drawing.Schematic.Annotations']=[annotation]
        ProjectFileBase.Write(source,self.source)
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName',return_value=self.source):
            self.app.onImportSchematicPage(0)
        self.assertEqual(self.app.Drawing.stateMachine.state,'MultipleItemsOnClipboard')
        self.assertEqual(self.app.Drawing.annotationsToDuplicate[0]['Coord'],(0,0))
        grid=self.app.Drawing.DisplayGrid()
        props=SignalIntegrity.App.Project['Drawing.DrawingProperties']
        self.app.Drawing.stateMachine.onMouseButton1_MultipleItemsOnClipboard(
            SimpleNamespace(x=(15+props['Originx'])*grid,y=(4+props['Originy'])*grid))
        self.assertEqual(SignalIntegrity.App.Project['Drawing.Schematic.Annotations'][0]['Coord'],(15,4))
        self.app.onMakeReadOnly()
        self.assertFalse(self.app.AddTextAnnotationDoer.active)
        self.assertFalse(self.app.AddImageAnnotationDoer.active)
        self.assertFalse(self.app.PasteAnnotationDoer.active)

    def test_annotation_image_import_survives_source_removal_and_save(self):
        import SignalIntegrity.App
        from PIL import Image
        from SignalIntegrity.App.SchematicAnnotation import DecodeImage
        imagePath=self.targetDir/'transparent.png'
        Image.new('RGBA',(3,5),(10,20,30,70)).save(str(imagePath))
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName',return_value=str(imagePath)):
            self.app.onAddImageAnnotation()
        imagePath.unlink()
        drawing=self.app.Drawing
        grid=drawing.DisplayGrid()
        props=SignalIntegrity.App.Project['Drawing.DrawingProperties']
        event=SimpleNamespace(x=(15+props['Originx'])*grid,y=(3+props['Originy'])*grid)
        drawing.stateMachine.onMouseButton1_MultipleItemsOnClipboard(event)
        filename=str(self.targetDir/'embedded.si')
        self.assertTrue(self.app.SaveProjectToFile(filename))
        self.app.OpenProjectFile(filename,showError=False,readOnly=False)
        annotation=SignalIntegrity.App.Project['Drawing.Schematic.Annotations'][0]
        self.assertEqual(DecodeImage(annotation).getpixel((0,0)),(10,20,30,70))

    def test_annotation_cut_failure_preserves_source_and_native_paste(self):
        import SignalIntegrity.App
        from PIL import Image
        from SignalIntegrity.App.AnnotationClipboard import ClipboardError
        from SignalIntegrity.App.SchematicAnnotation import DecodeImage,ImageAnnotation
        drawing=self.app.Drawing
        annotation=ImageAnnotation(Image.new('RGBA',(2,2),(4,5,6,80)))
        annotation['Selected']=True
        SignalIntegrity.App.Project['Drawing.Schematic.Annotations']=[annotation]
        drawing.Button1Coord=(0,0)
        drawing.Button1Augmentor=(0,0)
        drawing.stateMachine.DispatchBasedOnSelections()
        with patch('SignalIntegrity.App.AnnotationClipboard.CopyImage',side_effect=ClipboardError('unavailable')), \
             patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.showerror') as error:
            drawing.CutMultipleSelections()
        error.assert_called_once()
        self.assertEqual(len(SignalIntegrity.App.Project['Drawing.Schematic.Annotations']),1)
        with patch.object(self.app.root,'clipboard_get',side_effect=tk.TclError('not text')), \
             patch.object(self.app.root,'focus_get',return_value=drawing.canvas), \
             patch('SignalIntegrity.App.AnnotationClipboard.PasteImage',
                   return_value=Image.new('RGBA',(2,2),(3,4,5,60))):
            self.app.onPasteAnnotation()
        self.assertEqual(DecodeImage(drawing.annotationsToDuplicate[0]).getpixel((0,0)),(3,4,5,60))

    def test_text_selection_resize_reflow_and_keyboard_undo(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProjectFile import AnnotationConfiguration
        from SignalIntegrity.App.SchematicAnnotation import FitText
        drawing=self.app.Drawing
        project=SignalIntegrity.App.Project
        text=AnnotationConfiguration()
        text['Kind']='text'
        text['Text']='One two three four five six seven eight'
        text['Coord']=(18,2)
        FitText(text,drawing.canvas,drawing.DisplayGrid())
        project['Drawing.Schematic.Annotations']=[text]
        self.app.history.Event('add text')
        grid=drawing.DisplayGrid()
        props=project['Drawing.DrawingProperties']
        def event(x,y):
            return SimpleNamespace(x=(x+props['Originx'])*grid,y=(y+props['Originy'])*grid)
        drawing.stateMachine.Nothing(True)
        drawing.stateMachine.onMouseButton1_Nothing(event(18.5,2.2))
        self.assertEqual(drawing.stateMachine.state,'AnnotationSelected')
        height=text['Height']
        drawing.stateMachine.onMouseButton1_AnnotationSelected(
            event(text['Coord'][0]+text['Width'],text['Coord'][1]+text['Height']))
        drawing.stateMachine.onMouseButton1Motion_AnnotationSelected(event(21,3))
        drawing.stateMachine.onMouseButton1Release_AnnotationSelected(event(21,3))
        self.assertAlmostEqual(text['Width'],3)
        self.assertGreater(text['Height'],height)
        drawing.stateMachine.onRightKey_MultipleSelections(None)
        self.assertEqual(text['Coord'],(19,2))
        self.app.onUndo()
        restored=project['Drawing.Schematic.Annotations'][0]
        self.assertEqual(restored['Coord'],(18,2))
        self.assertAlmostEqual(restored['Width'],3)

    def test_annotation_selection_does_not_override_circuit_device(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProjectFile import AnnotationConfiguration
        drawing=self.app.Drawing
        device=drawing.schematic.deviceList[0]
        picture=device.partPicture.current
        x=picture.origin[0]+(picture.innerBox[0][0]+picture.innerBox[1][0])/2
        y=picture.origin[1]+(picture.innerBox[0][1]+picture.innerBox[1][1])/2
        annotation=AnnotationConfiguration()
        annotation['Kind']='text'
        annotation['Coord']=(x-1,y-1)
        SignalIntegrity.App.Project['Drawing.Schematic.Annotations']=[annotation]
        drawing.stateMachine.Nothing(True)
        grid=drawing.DisplayGrid()
        props=SignalIntegrity.App.Project['Drawing.DrawingProperties']
        with patch.object(drawing,'EditTextAt',return_value=False):
            drawing.stateMachine.onMouseButton1_Nothing(
                SimpleNamespace(x=(x+props['Originx'])*grid,y=(y+props['Originy'])*grid))
        self.assertTrue(device.selected)
        self.assertFalse(annotation['Selected'])
        drawing.stateMachine.Nothing(True)
        annotation['Selected']=True
        drawing.Button1Coord=annotation['Coord']
        drawing.Button1Augmentor=(0,0)
        drawing.stateMachine.DispatchBasedOnSelections()
        with patch.object(drawing,'EditTextAt',return_value=False):
            drawing.stateMachine.onMouseButton1_AnnotationSelected(
                SimpleNamespace(x=(x+props['Originx'])*grid,y=(y+props['Originy'])*grid))
        self.assertTrue(device.selected)
        self.assertFalse(annotation['Selected'])

    def test_selected_annotation_is_deselected_when_made_read_only(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProjectFile import AnnotationConfiguration
        drawing=self.app.Drawing
        annotation=AnnotationConfiguration()
        annotation['Kind']='text'
        annotation['Selected']=True
        SignalIntegrity.App.Project['Drawing.Schematic.Annotations']=[annotation]
        drawing.Button1Coord=(0,0)
        drawing.Button1Augmentor=(0,0)
        drawing.stateMachine.DispatchBasedOnSelections()
        self.assertEqual(drawing.stateMachine.state,'AnnotationSelected')
        self.app.onMakeReadOnly()
        self.assertEqual(drawing.stateMachine.state,'Nothing')
        self.assertFalse(annotation['Selected'])
        self.assertFalse(self.app.DeleteSelectedDoer.active)
        self.assertFalse(self.app.CutSelectedDoer.active)

    def test_text_copy_preserves_style_internally_but_honors_external_changes(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProjectFile import AnnotationConfiguration
        drawing=self.app.Drawing
        annotation=AnnotationConfiguration()
        annotation['Kind']='text'
        annotation['Text']='copied'
        annotation['Color']='#123456'
        annotation['Coord']=(15,4)
        annotation['Selected']=True
        SignalIntegrity.App.Project['Drawing.Schematic.Annotations']=[annotation]
        drawing.Button1Coord=(15,4)
        drawing.Button1Augmentor=(0,0)
        drawing.stateMachine.DispatchBasedOnSelections()
        clipboard=[]
        with patch.object(self.app.root,'clipboard_clear',side_effect=lambda: clipboard.clear()), \
             patch.object(self.app.root,'clipboard_append',side_effect=lambda value: clipboard.append(value)), \
             patch.object(self.app.root,'clipboard_get',side_effect=lambda: clipboard[0]), \
             patch.object(self.app.root,'focus_get',return_value=drawing.canvas), \
             patch.object(self.app,'AnnotationClipboardToken',
                          side_effect=[('owner',1),('owner',1),('owner',2),('owner',3)]), \
             patch('SignalIntegrity.App.AnnotationClipboard.PasteImage',return_value=None):
            drawing.DuplicateSelected()
            self.assertEqual(clipboard,['copied'])
            self.app.onPasteAnnotation()
            self.assertEqual(drawing.annotationsToDuplicate[0]['Color'],'#123456')
            self.app.onPasteAnnotation()
            self.assertEqual(drawing.annotationsToDuplicate[0]['Text'],'copied')
            self.assertEqual(drawing.annotationsToDuplicate[0]['Color'],'black')
            clipboard[0]='external'
            self.app.onPasteAnnotation()
            self.assertEqual(drawing.annotationsToDuplicate[0]['Text'],'external')
            self.assertEqual(drawing.annotationsToDuplicate[0]['Color'],'black')

    def test_annotation_page_duplicate_and_save(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProjectFile import AnnotationConfiguration,ProjectFile
        project=SignalIntegrity.App.Project
        annotation=AnnotationConfiguration()
        annotation['Kind']='text'
        annotation['Text']='page text'
        project['Drawing.Schematic.Annotations']=[annotation]
        with patch('tkinter.simpledialog.askstring',return_value='Copy'):
            self.app.onDuplicateSchematicPage(0)
        self.assertEqual(project.PageDrawings()[1]['Schematic.Annotations'][0]['Text'],'page text')
        project.PageDrawings()[1]['Schematic.Annotations'][0]['Text']='copy text'
        self.assertEqual(project.PageDrawings()[0]['Schematic.Annotations'][0]['Text'],'page text')
        destination=str(self.targetDir/'page.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskSaveAsFilename',return_value=destination):
            self.app.onSaveSchematicPage(1)
        saved=ProjectFile().Read(destination)
        self.assertEqual(saved['Drawing.Schematic.Annotations'][0]['Text'],'copy text')

    def test_project_opens_when_saved_results_cannot_be_read(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.App.ResultPersistence import EncodeResults

        payloads=[
            '<SavedResults><Version>2</Version><Result /></SavedResults>',
            '<SavedResults><Version>1</Version><FutureResult /></SavedResults>',
            '<SavedResults><Version>1</Version><Result>'
            '<Field name="type" type="Float">not-a-number</Field></Result></SavedResults>',
            '<SavedResults><Version>1</Version><Result><Field name="type" type="String">simulation</Field>'
            '<Field name="image"><Image><Field name="data" type="Binary">invalid!</Field>'
            '</Image></Field></Result></SavedResults>',
            EncodeResults(Result('simulation',{'noise':{'unexpected':'data'}})),
        ]
        original=Path(self.target).read_text(encoding='utf-8')
        for index,payload in enumerate(payloads):
            with self.subTest(payload=index):
                filename=self.targetDir/('unreadable-results-'+str(index)+'.si')
                filename.write_text(original.replace('</Project>',payload+'\n</Project>'),encoding='utf-8')
                self.app.InstallResults([Result('s-parameters',{})])
                with self.assertLogs('SignalIntegrity.App.ResultPersistence',level='WARNING') as log, \
                     patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.showerror') as error:
                    self.app.OpenProjectFile(str(filename),showError=True,readOnly=False)
                self.assertIn('Discarding unreadable saved results',log.output[0])
                error.assert_not_called()
                self.assertEqual(self.app.fileparts.filename,filename.stem)
                self.assertEqual(SignalIntegrity.App.Project['SavedResults'],'')
                self.assertEqual(self.app.resultsDock.results,[])
                self.assertTrue(any(device['ref'] is not None and device['ref'].GetValue() == 'R1'
                                    for device in self.app.Drawing.schematic.CircuitDevices()))

    def selectResultAboveSchematic(self,item):
        dock=self.app.resultsDock
        action=dock.actions[item]
        opened=[]
        def openWithSchematicRaised():
            window=action()
            self.assertIsNotNone(window)
            opened.append(window)
            self.app.root.update_idletasks()
            self.app.root.lift()
            return window
        with patch.dict(dock.actions,{item:openWithSchematicRaised}), \
             patch.object(dock.tree,'selection',return_value=(item,)), \
             patch.object(dock.tree,'selection_remove'):
            dock.OnSelect(None)
        stack=self.waitForResultAboveSchematic([opened[-1]])
        self.assertGreater(stack.index(str(opened[-1])),stack.index(str(self.app.root)))
        return opened[-1]

    def waitForResultAboveSchematic(self,windows):
        deadline=time.monotonic()+1.0
        while True:
            self.app.root.update()
            stack=[str(path) for path in self.app.root.tk.call('wm','stackorder','.')]
            rootIndex=stack.index(str(self.app.root))
            if all(stack.index(str(window)) > rootIndex for window in windows):
                return stack
            if time.monotonic() >= deadline:
                return stack
            # X11 window managers can apply a raise after Tk returns.
            time.sleep(0.01)

    def test_saved_results_respect_project_open_read_only_settings(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Result import Result

        SignalIntegrity.App.Preferences['ProjectFiles.OpenProjectsReadOnly']=False
        self.app.InstallResults([Result('simulation',{'output waveforms':[0.5],
                                                      'output waveform labels':['output']})])
        filename=str(self.targetDir/'open-results.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True):
            self.assertTrue(self.app.SaveProjectToFile(filename))
        for preference,explicit,expected in ((False,None,False),(True,None,True),
                                              (True,False,False),(False,True,True)):
            with self.subTest(preference=preference,explicit=explicit):
                SignalIntegrity.App.Preferences['ProjectFiles.OpenProjectsReadOnly']=preference
                self.app.OpenProjectFile(filename,showError=False,readOnly=explicit)
                self.assertEqual(self.app.ReadOnly(),expected)
                self.assertEqual(len(self.app.resultsDock.results),1)
        SignalIntegrity.App.Project['ProjectProperties.ReadOnly']=True
        readOnlyFile=str(self.targetDir/'read-only-results.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True):
            self.assertTrue(self.app.SaveProjectToFile(readOnlyFile))
        SignalIntegrity.App.Preferences['ProjectFiles.OpenProjectsReadOnly']=False
        self.app.OpenProjectFile(readOnlyFile,showError=False)
        self.assertTrue(self.app.ReadOnly())
        self.app.OpenProjectFile(readOnlyFile,showError=False,readOnly=False)
        self.assertFalse(self.app.ReadOnly())
        self.assertEqual(len(self.app.resultsDock.results),1)

    def test_read_only_project_without_arguments_can_be_saved(self):
        destination=str(self.targetDir/'read-only-copy.si')
        self.app.OpenProjectFile(self.target,showError=False,readOnly=True)
        self.assertTrue(self.app.SaveProjectDoer.active)
        self.assertTrue(self.app.SaveAsProjectDoer.active)
        self.assertTrue(self.app.SaveProjectToFile(destination))
        self.assertTrue(Path(destination).is_file())
        self.assertTrue(self.app.ReadOnly())
        self.assertIn('(Read Only)',self.app.root.title())

    def test_read_only_project_with_arguments_cannot_be_saved(self):
        destination=str(self.targetDir/'arguments-copy.si')
        self.app.OpenProjectFile(self.target,showError=False,args={'x':'2'},readOnly=True)
        self.assertFalse(self.app.SaveProjectDoer.active)
        self.assertFalse(self.app.SaveAsProjectDoer.active)
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.showerror') as error:
            self.assertFalse(self.app.SaveProjectToFile(destination))
        error.assert_called_once()
        self.assertFalse(Path(destination).exists())

    def test_saving_project_shows_message_during_encoding_and_write(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.InformationMessage import InformationMessage
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.App.ResultPersistence import EncodeResults

        for includeResults in (False,True):
            with self.subTest(includeResults=includeResults):
                if includeResults:
                    self.app.InstallResults([Result('simulation',{})])
                messages=[]
                def makeMessage(*args):
                    message=InformationMessage(*args)
                    messages.append(message)
                    return message
                def checkMessage():
                    self.assertEqual(len(messages),1)
                    self.assertTrue(messages[0].winfo_ismapped())
                    self.assertEqual(messages[0].label.cget('text'),'Saving Project - please wait')
                    self.app.root.tk.call(messages[0].protocol('WM_DELETE_WINDOW'))
                    self.assertTrue(messages[0].winfo_exists())
                def encode(results):
                    checkMessage()
                    return EncodeResults(results)
                project=SignalIntegrity.App.Project
                write=project.Write
                def save(*args):
                    checkMessage()
                    return write(*args)
                destination=str(self.targetDir/('save-message-'+str(includeResults)+'.si'))
                with patch('SignalIntegrity.App.SignalIntegrityApp.InformationMessage',side_effect=makeMessage), \
                     patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True), \
                     patch('SignalIntegrity.App.ResultPersistence.EncodeResults',side_effect=encode) as encoder, \
                     patch.object(project,'Write',side_effect=save):
                    self.assertTrue(self.app.SaveProjectToFile(destination))
                self.assertEqual(encoder.call_count,int(includeResults))
                self.assertFalse(messages[0].winfo_exists())
                self.assertTrue(Path(destination).is_file())

    def test_saving_project_closes_message_on_failure_and_cancel(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.InformationMessage import InformationMessage
        from SignalIntegrity.App.Result import Result

        messages=[]
        def makeMessage(*args):
            message=InformationMessage(*args)
            messages.append(message)
            return message
        destination=str(self.targetDir/'save-error.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.InformationMessage',side_effect=makeMessage):
            with patch.object(SignalIntegrity.App.Project,'Write',side_effect=OSError('write failed')):
                with self.assertRaisesRegex(OSError,'write failed'):
                    self.app.SaveProjectToFile(destination)
            self.assertFalse(messages[-1].winfo_exists())

            self.app.InstallResults([Result('simulation',{})])
            with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=None):
                self.assertFalse(self.app.SaveProjectToFile(destination))
            self.assertEqual(len(messages),1)

            def showError(*args):
                self.assertFalse(messages[-1].winfo_exists())
            with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True), \
                 patch('SignalIntegrity.App.ResultPersistence.EncodeResults',side_effect=ValueError('bad results')), \
                 patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.showerror',side_effect=showError) as error:
                self.assertFalse(self.app.SaveProjectToFile(destination))
            error.assert_called_once_with('Save Results','bad results')
            self.assertEqual(len(messages),2)

    def test_close_all_results_keeps_docked_results(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.Lib.FrequencyDomain.TransferMatrices import TransferMatrices
        from SignalIntegrity.Lib.TimeDomain.Waveform.TimeDescriptor import TimeDescriptor
        from SignalIntegrity.Lib.TimeDomain.Waveform.Waveform import Waveform

        waveform=Waveform(TimeDescriptor(0.,2,1.),[0.,0.5])
        result=Result('simulation',{'output waveforms':[waveform],'output waveform labels':['output'],
            'source names':['input'],'transfer matrices':TransferMatrices([0.,1.],[[[0.]],[[1.]]])})
        self.app.InstallResults([result])
        filename=str(self.targetDir/'close-results.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True):
            self.assertTrue(self.app.SaveProjectToFile(filename))
        self.app.OpenProjectFile(filename,showError=False)
        dock=self.app.resultsDock
        results=dock.results[:]
        savedResults=SignalIntegrity.App.Project['SavedResults']
        items=dock.tree.get_children()
        dock.UndockAll()
        dock.windows[0].onExamineTransferMatrices()
        windows=dock.windows[:]
        self.assertGreaterEqual(len(windows),3)
        unrelated=tk.Toplevel(self.app)
        dock.CancelCascade()
        dock.CancelLift()
        dock.cascadeAfterId=dock.after(10000,lambda:None)
        dock.liftAfterId=dock.after(10000,lambda:None)
        callbacks=(dock.cascadeAfterId,dock.liftAfterId)
        with patch('SignalIntegrity.App.ResultsDock.messagebox.askyesno') as confirm:
            dock.closeAllButton.invoke()
        confirm.assert_not_called()
        self.assertTrue(all(not window.winfo_exists() for window in windows))
        self.assertTrue(unrelated.winfo_exists())
        self.assertEqual(dock.windows,[])
        self.assertEqual(dock.results,results)
        self.assertEqual(dock.tree.get_children(),items)
        self.assertEqual(SignalIntegrity.App.Project['SavedResults'],savedResults)
        self.assertTrue(dock.winfo_manager())
        for callback in callbacks:
            self.assertNotIn(callback,self.app.root.tk.call('after','info'))
        reopened=self.selectResultAboveSchematic(items[0])
        self.assertTrue(reopened.winfo_exists())
        dock.closeAllButton.invoke()
        dock.closeAllButton.invoke()
        self.assertEqual(dock.results,results)
        unrelated.destroy()

    def test_clear_all_results_requires_confirmation(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Result import Result

        result=Result('simulation',{'output waveforms':[0.5],'output waveform labels':['output']})
        self.app.InstallResults([result])
        filename=str(self.targetDir/'clear-results.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True):
            self.assertTrue(self.app.SaveProjectToFile(filename))
        self.app.OpenProjectFile(filename,showError=False)
        dock=self.app.resultsDock
        savedResults=SignalIntegrity.App.Project['SavedResults']
        self.assertTrue(savedResults)
        originalFile=Path(filename).read_bytes()
        resultWindow=dock.Track(tk.Toplevel(self.app))
        simulatorWindow=tk.Toplevel(self.app)
        self.app.simulator.simulatorDialog=simulatorWindow
        with patch('SignalIntegrity.App.ResultsDock.messagebox.askyesno',return_value=False) as confirm:
            dock.clearAllButton.invoke()
        confirm.assert_called_once()
        self.assertEqual(len(dock.results),1)
        self.assertEqual(SignalIntegrity.App.Project['SavedResults'],savedResults)
        self.assertTrue(resultWindow.winfo_exists())
        self.assertTrue(simulatorWindow.winfo_exists())
        self.assertTrue(dock.winfo_manager())
        with patch('SignalIntegrity.App.ResultsDock.messagebox.askyesno',return_value=True) as confirm:
            dock.clearAllButton.invoke()
        confirm.assert_called_once()
        self.assertEqual(dock.results,[])
        self.assertEqual(SignalIntegrity.App.Project['SavedResults'],'')
        self.assertFalse(resultWindow.winfo_exists())
        self.assertFalse(simulatorWindow.winfo_exists())
        self.assertFalse(dock.winfo_manager())
        self.assertEqual(Path(filename).read_bytes(),originalFile)
        with patch('SignalIntegrity.App.ResultsDock.messagebox.askyesno') as confirm:
            dock.OnClearAll()
        confirm.assert_not_called()
        self.assertTrue(self.app.SaveProjectToFile(filename))
        self.app.OpenProjectFile(filename,showError=False)
        self.assertEqual(dock.results,[])

    def test_results_tree_expansion_controls(self):
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.Lib.FrequencyDomain.TransferMatrices import TransferMatrices
        eye=SimpleNamespace(measDict={'Probabilities':{},'Optical':{}},
                            prbswf=object(),sampledWf=object())
        result=Result('simulation',{'output waveforms':[0.5],'output waveform labels':['output'],
            'transfer matrices':TransferMatrices([0.,1.],[[[0.]],[[1.]]]),
            'eye diagram labels':['E1'],'eye diagrams':[eye]})
        self.app.InstallResults([result])
        dock=self.app.resultsDock
        tree=dock.tree
        dock.SetWidth(260)
        self.app.root.update()
        eyeItem=next(item for item in tree.get_children() if tree.item(item,'text') == 'Eye Diagram: E1')
        measurements=next(item for item in tree.get_children(eyeItem)
                          if tree.item(item,'text') == 'Eye Measurements')
        self.assertTrue(tree.item(eyeItem,'open'))
        self.assertTrue(tree.item(measurements,'open'))
        self.assertEqual(dock.expandAllButton.cget('text'),'Collapse All')
        invoked=[]
        dock.actions={item:(lambda selected=item:invoked.append(selected)) for item in dock.actions}

        def click_indicator(item):
            tree.see(item)
            self.app.root.update()
            x0,y0,width,height=tree.bbox(item)
            y=y0+height//2
            x=next(x for x in range(x0,x0+width) if 'indicator' in tree.identify_element(x,y))
            tree.event_generate('<ButtonPress-1>',x=x,y=y)
            tree.event_generate('<ButtonRelease-1>',x=x,y=y)
            self.app.root.update()

        click_indicator(measurements)
        self.assertFalse(tree.item(measurements,'open'))
        self.assertTrue(tree.item(eyeItem,'open'))
        self.assertEqual(invoked,[])
        self.assertEqual(dock.expandAllButton.cget('text'),'Expand All')
        dock.expandAllButton.invoke()
        self.assertTrue(tree.item(measurements,'open'))
        self.assertEqual(dock.expandAllButton.cget('text'),'Collapse All')
        dock.expandAllButton.invoke()
        self.assertFalse(tree.item(eyeItem,'open'))
        self.assertFalse(tree.item(measurements,'open'))
        self.assertEqual(invoked,[])
        click_indicator(eyeItem)
        self.assertTrue(tree.item(eyeItem,'open'))
        self.assertFalse(tree.item(measurements,'open'))
        click_indicator(measurements)
        self.assertTrue(tree.item(measurements,'open'))
        self.assertEqual(invoked,[])
        leaf=tree.get_children(measurements)[0]
        tree.see(leaf)
        self.app.root.update()
        x0,y0,width,height=tree.bbox(leaf)
        y=y0+height//2
        x=next(x for x in range(x0,x0+width) if tree.identify_element(x,y) == 'text')
        tree.event_generate('<ButtonPress-1>',x=x,y=y)
        tree.event_generate('<ButtonRelease-1>',x=x,y=y)
        self.app.root.update()
        self.assertEqual(invoked,[leaf])
        dock.SetWidth(64)
        self.assertEqual(dock.expandAllButton.cget('text'),'[+]')
        dock.expandAllButton.invoke()
        self.assertEqual(dock.expandAllButton.cget('text'),'[-]')
        dock.expandAllButton.invoke()
        self.assertEqual(dock.expandAllButton.cget('text'),'[+]')

    def test_make_read_only_is_available_after_making_writable(self):
        from SignalIntegrity.App.Result import Result
        self.app.InstallResults([Result('s-parameters',{})])
        self.app.onMakeReadOnly()
        self.assertFalse(self.app.MakeReadOnlyDoer.active)
        self.app.onMakeWritable()
        self.assertTrue(self.app.MakeReadOnlyDoer.active)
        import SignalIntegrity.App
        SignalIntegrity.App.Project['Equations'].PutTextString('x=5')
        self.assertTrue(self.app.ProjectChanged())
        self.app.onMakeReadOnly()
        self.assertTrue(self.app.ReadOnly())
        self.assertEqual(self.app.statusbar.label.cget('text'),'Schematic is now read only')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=None) as ask:
            self.assertFalse(self.app.CheckSaveCurrentProject())
        ask.assert_called_once()

    def test_result_and_project_loading_messages_are_immediate_and_topmost(self):
        import sys
        from SignalIntegrity.App.InformationMessage import InformationMessage
        from SignalIntegrity.App.ProjectFile import ProjectFile
        from SignalIntegrity.App.Result import Result

        probe=tk.Toplevel(self.app.root)
        try:
            probe.withdraw()
            probe.attributes('-topmost',True)
            probe.deiconify()
            probe.update_idletasks()
            topmostSupported=bool(int(probe.attributes('-topmost')))
        finally:
            probe.destroy()
        topmostRequests=set()
        attributes=InformationMessage.attributes
        def recordAttributes(window,*args):
            if args==('-topmost',True):
                topmostRequests.add(window)
            return attributes(window,*args)
        attributePatch=patch.object(InformationMessage,'attributes',recordAttributes)
        attributePatch.start()
        self.addCleanup(attributePatch.stop)

        def messageWindows(widget=None):
            widget=self.app.root if widget is None else widget
            found=[widget] if isinstance(widget,InformationMessage) else []
            for child in widget.winfo_children():
                found.extend(messageWindows(child))
            return found

        def messages():
            return [message.title() for message in messageWindows()]

        self.app.InstallResults([Result('s-parameters',{})])
        dock=self.app.resultsDock
        item=dock.Add('Result','sparameters',lambda:None)
        seen=[]
        def checkResultMessage():
            found=messageWindows()
            self.assertEqual([message.title() for message in found],['Opening Results'])
            message=found[0]
            self.assertTrue(message.winfo_ismapped())
            self.assertIn(message,topmostRequests)
            if topmostSupported:
                self.assertTrue(bool(int(message.attributes('-topmost'))))
            self.app.root.tk.call(message.protocol('WM_DELETE_WINDOW'))
            self.assertTrue(message.winfo_exists())
            message.update_idletasks()
            width,height=message.winfo_reqwidth(),message.winfo_reqheight()
            seen.append(tuple(int(value) for value in message.geometry().split('+')[1:3])==(400-width//2,300-height//2))
        dock.actions[item]=checkResultMessage
        dock.tree.selection_set(item)
        with patch.object(InformationMessage,'winfo_pointerxy',return_value=(400,300)):
            dock.OnSelect(None)
        self.assertEqual(seen,[True])
        self.assertEqual(messages(),[])
        seen.clear()
        with patch.object(InformationMessage,'winfo_pointerxy',return_value=(400,300)):
            dock.UndockAll()
        self.assertEqual(seen,[True])
        self.assertEqual(messages(),[])

        resultWindow=tk.Toplevel(self.app)
        resultWindow.withdraw()
        showWindow=resultWindow.deiconify
        def showWhileLoading():
            checkResultMessage()
            showWindow()
        dock.actions[item]=lambda:resultWindow
        with patch.object(InformationMessage,'winfo_pointerxy',return_value=(400,300)), \
             patch.object(resultWindow,'deiconify',side_effect=showWhileLoading) as show, \
             patch.object(dock.tree,'selection',return_value=(item,)), \
             patch.object(dock,'Cascade'), patch.object(dock,'LiftResults'):
            dock.OnSelect(None)
            dock.UndockAll()
        self.assertEqual(show.call_count,2)
        self.assertEqual(messages(),[])
        dock.CancelLift()
        resultWindow.destroy()

        def failLoading():
            checkResultMessage()
            raise ValueError('result loading failed')
        dock.actions[item]=failLoading
        with patch.object(InformationMessage,'winfo_pointerxy',return_value=(400,300)), \
             patch.object(dock.tree,'selection',return_value=(item,)):
            with self.assertRaisesRegex(ValueError,'result loading failed'):
                dock.OnSelect(None)
        self.assertEqual(messages(),[])
        self.assertIsNone(sys.getprofile())

        self.app.onMakeWritable()
        readProject=ProjectFile.Read
        initFromProject=self.app.Drawing.InitFromProject
        projectSeen=[]
        def checkOpeningMessage(phase):
            found=messageWindows()
            self.assertEqual([message.title() for message in found],['Opening Project'])
            self.assertTrue(found[0].winfo_ismapped())
            self.assertIn(found[0],topmostRequests)
            if topmostSupported:
                self.assertTrue(bool(int(found[0].attributes('-topmost'))))
            projectSeen.append(phase)
        def observedRead(projectFile,*args,**kwargs):
            checkOpeningMessage('read')
            return readProject(projectFile,*args,**kwargs)
        def observedInit(*args,**kwargs):
            checkOpeningMessage('initialize')
            return initFromProject(*args,**kwargs)
        with patch.object(ProjectFile,'Read',observedRead), \
             patch.object(self.app.Drawing,'InitFromProject',side_effect=observedInit):
            self.app.OpenProjectFile(self.target,showError=False,readOnly=False)
        self.assertEqual(projectSeen,['read','initialize'])
        self.assertEqual(messages(),[])
        self.assertIsNone(sys.getprofile())
        self.assertEqual(self.app.fileparts.filename,'target')

    def test_recalled_waveform_appears_above_schematic(self):
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.Lib.TimeDomain.Waveform.TimeDescriptor import TimeDescriptor
        from SignalIntegrity.Lib.TimeDomain.Waveform.Waveform import Waveform

        self.app.InstallResults([Result('simulation', {
            'output waveforms': [0.5], 'output waveform labels': ['output']})])
        dock=self.app.resultsDock
        item=dock.tree.get_children()[0]
        openWaveform=dock.actions[item]

        def openWithSchematicRaised():
            result=openWaveform()
            self.app.root.update_idletasks()
            self.app.root.lift()
            return result

        dock.actions[item]=openWithSchematicRaised
        with patch.object(dock.tree,'selection',return_value=(item,)), \
             patch.object(dock.tree,'selection_remove'):
            dock.OnSelect(None)
        self.app.root.update()
        window=dock.windows[-1]
        stack=[str(path) for path in self.app.root.tk.call('wm','stackorder','.')]
        self.assertGreater(stack.index(str(window)),stack.index(str(self.app.root)))
        for value in (0.5,0.0,-0.5):
            window.ZoomsInitialized=False
            window.UpdateWaveforms([value],['output'])
            lower,upper=window.plt.get_ylim()
            self.assertLess(lower,value)
            self.assertGreater(upper,value)
        window.ZoomsInitialized=False
        window.UpdateWaveforms([Waveform(TimeDescriptor(0.,1,1.e9),[0.5])],['output'])
        left,right=window.plt.get_xlim()
        self.assertLess(left,0.)
        self.assertGreater(right,0.)
        window.destroy()

    def test_waveform_result_tree_opens_all_or_one_waveform(self):
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.Lib.FrequencyDomain.TransferMatrices import TransferMatrices

        for kind in ('simulation','virtual probe','network analyzer'):
            with self.subTest(kind=kind):
                result=Result(kind,{'output waveforms':[0.5,1.5],
                    'output waveform labels':['output','output'],
                    'display additional waveforms':[2.5],
                    'display additional waveform labels':['source'],
                    'source names':['input'],
                    'transfer matrices':TransferMatrices([0.,1.],[[[0.]],[[1.]]])})
                self.app.InstallResults([result])
                dock=self.app.resultsDock
                tree=dock.tree
                items=tree.get_children()
                self.assertEqual([tree.item(item,'text') for item in items][1:],['Transfer Parameters'])
                waveform=items[0]
                children=tree.get_children(waveform)
                self.assertEqual([tree.item(item,'text') for item in children],
                                 ['output','output','source'])
                self.assertTrue(tree.item(waveform,'open'))
                allWindow=self.selectResultAboveSchematic(waveform)
                self.assertEqual(allWindow.totalwaveformList,[0.5,1.5,2.5])
                self.assertEqual(allWindow.totalwaveformNamesList,['output','output','source'])
                for item,value,name in zip(children,[0.5,1.5,2.5],['output','output','source']):
                    window=self.selectResultAboveSchematic(item)
                    self.assertEqual(window.totalwaveformList,[value])
                    self.assertEqual(window.totalwaveformNamesList,[name])
                self.selectResultAboveSchematic(items[1])
                self.assertTrue(dock.windows[-1].title().startswith('Transfer Parameters'))
                dock.Clear()

    def test_transfer_parameter_plots_honor_preferences_and_align(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.Lib.FrequencyDomain.TransferMatrices import TransferMatrices

        result=Result('simulation',{'source names':['input'],
            'output waveform labels':['output'],
            'transfer matrices':TransferMatrices([0.,1.],[[[0.]],[[1.]]])})
        dock=self.app.resultsDock
        window=dock.ShowTransfer(result)
        self.app.root.update()

        self.assertEqual(len(dock.windows),1)
        self.assertTrue(window.title().startswith('Transfer Parameters'))
        self.assertIs(window.plotControlsFrame.master,
                      window.topRightCanvas.get_tk_widget().master)
        self.assertLess(window.topRightToolbar.winfo_y(),window.plotControlsFrame.winfo_y())
        canvases=[window.topLeftCanvas.get_tk_widget(),window.topRightCanvas.get_tk_widget(),
                  window.bottomLeftCanvas.get_tk_widget(),window.bottomRightCanvas.get_tk_widget()]
        self.assertEqual(len({canvas.winfo_width() for canvas in canvases}),1)
        heights=[canvas.winfo_height() for canvas in canvases]
        self.assertLessEqual(max(heights)-min(heights),1)
        expectedSize=(SignalIntegrity.App.Preferences['Appearance.PlotWidth'],
                      SignalIntegrity.App.Preferences['Appearance.PlotHeight'])
        for figure in (window.topLeftFigure,window.topRightFigure,
                       window.bottomLeftFigure,window.bottomRightFigure):
            for actual,expected in zip(figure.get_size_inches(),expectedSize):
                self.assertAlmostEqual(actual,expected,delta=0.01)

        initialWindowSize=(min(window.winfo_width(),window.winfo_screenwidth()-200),
                           min(window.winfo_height(),window.winfo_screenheight()-200))
        window.geometry('%dx%d' % initialWindowSize)
        self.app.root.update()
        initialWindowSize=(window.winfo_width(),window.winfo_height())
        initialCanvasSize=(canvases[0].winfo_width(),canvases[0].winfo_height())
        window.geometry('%dx%d' % (initialWindowSize[0]-120,initialWindowSize[1]-120))
        self.app.root.update()
        resizedCanvasSizes=[(canvas.winfo_width(),canvas.winfo_height()) for canvas in canvases]
        self.assertEqual(len({size[0] for size in resizedCanvasSizes}),1)
        self.assertLessEqual(max(size[1] for size in resizedCanvasSizes)-
                             min(size[1] for size in resizedCanvasSizes),1)
        self.assertLess(resizedCanvasSizes[0][0],initialCanvasSize[0])
        self.assertLess(resizedCanvasSizes[0][1],initialCanvasSize[1])

        window.geometry('%dx%d' % (initialWindowSize[0]+120,initialWindowSize[1]+120))
        self.app.root.update()
        expandedCanvasSizes=[(canvas.winfo_width(),canvas.winfo_height()) for canvas in canvases]
        self.assertEqual(len({size[0] for size in expandedCanvasSizes}),1)
        self.assertLessEqual(max(size[1] for size in expandedCanvasSizes)-
                             min(size[1] for size in expandedCanvasSizes),1)
        self.assertGreater(expandedCanvasSizes[0][0],initialCanvasSize[0])
        self.assertGreater(expandedCanvasSizes[0][1],initialCanvasSize[1])
        dock.Clear()

    def test_transfer_parameter_log_frequency_limits(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.Lib.FrequencyDomain.TransferMatrices import TransferMatrices

        SignalIntegrity.App.Preferences['SParameterProperties.Plot.LogScale']=True
        SignalIntegrity.App.Preferences['SParameterProperties.Plot.VariableLineWidth']=False
        dock=self.app.resultsDock
        for frequencies in ([0.,1.e9],[0.,1.e9,2.e9]):
            with self.subTest(frequencies=frequencies):
                matrices=[[[float(index)]] for index in range(len(frequencies))]
                result=Result('simulation',{'source names':['input'],
                    'output waveform labels':['output'],
                    'transfer matrices':TransferMatrices(frequencies,matrices)})
                with warnings.catch_warnings():
                    warnings.filterwarnings('error',message='Attempting to set identical low and high xlims')
                    window=dock.ShowTransfer(result)
                    window.onDelayEntered(None)
                    window.onTopLeftHome()
                    window.onTopRightHome()
                for plot in (window.topLeftPlot,window.topRightPlot):
                    left,right=plot.get_xlim()
                    self.assertGreater(left,0.)
                    self.assertLess(left,right)
                    self.assertLessEqual(left,1.)
                    self.assertGreaterEqual(right,frequencies[-1]/1.e9)
                if len(frequencies)>2:
                    self.assertAlmostEqual(window.topLeftPlot.get_xlim()[0],1.)
                    self.assertAlmostEqual(window.topLeftPlot.get_xlim()[1],2.)
                    window.topLeftPlot.set_xlim(1.1,1.8)
                    window.PlotSParameter()
                    self.assertAlmostEqual(window.topLeftPlot.get_xlim()[1],1.8)
                dock.Clear()

    def test_single_docked_waveform_preserves_combined_plot_color(self):
        import matplotlib
        from cycler import cycler
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.Lib.TimeDomain.Waveform.TimeDescriptor import TimeDescriptor
        from SignalIntegrity.Lib.TimeDomain.Waveform.Waveform import Waveform

        td=TimeDescriptor(0.,64,1.e9)
        waveforms=[Waveform(td,[float(i+1)]+[0.]*63) for i in range(3)]
        result=Result('simulation',{'output waveforms':waveforms[:2],
            'output waveform labels':['same','same'],
            'display additional waveforms':waveforms[2:],
            'display additional waveform labels':['extra']})
        with matplotlib.rc_context({'axes.prop_cycle':cycler(color=['#123456','#abcdef'])}):
            self.app.InstallResults([result])
            dock=self.app.resultsDock
            parent=dock.tree.get_children()[0]
            children=dock.tree.get_children(parent)
            combined=self.selectResultAboveSchematic(parent)
            singles=[self.selectResultAboveSchematic(item) for item in children]
            for view in ('time','content','density'):
                for window in [combined]+singles:
                    window.ViewTimeDomainDoer.Set(view == 'time')
                    window.ViewSpectralContentDoer.Set(view == 'content')
                    window.ViewSpectralDensityDoer.Set(view == 'density')
                    window.ZoomsInitialized=False
                    window.onSelection()
                colors=[line.get_color() for line in combined.plt.lines]
                self.assertEqual(colors,['#123456','#abcdef','#123456'])
                self.assertEqual([window.plt.lines[0].get_color() for window in singles],colors)
            combined.SelectionDoerList[0].Set(False)
            combined.onSelection()
            self.assertEqual([line.get_color() for line in combined.plt.lines],colors[1:])
            singles[1].UpdateWaveforms([waveforms[1]],['same'])
            self.assertEqual(singles[1].plt.lines[0].get_color(),colors[0])

    def test_selecting_results_keeps_other_results_above_schematic(self):
        from SignalIntegrity.App.Result import Result
        self.app.InstallResults([Result('simulation',{})])
        dock=self.app.resultsDock
        firstItem=dock.Add('First','waveform',lambda:dock.Track(tk.Toplevel(self.app)))
        secondItem=dock.Add('Second','waveform',lambda:dock.Track(tk.Toplevel(self.app)))
        hidden=dock.Track(tk.Toplevel(self.app))
        hidden.withdraw()
        first=self.selectResultAboveSchematic(firstItem)
        child=tk.Toplevel(first)
        self.app.root.update()
        second=self.selectResultAboveSchematic(secondItem)
        stack=self.waitForResultAboveSchematic((first,child,second))
        for window in (first,child,second):
            self.assertGreater(stack.index(str(window)),stack.index(str(self.app.root)))
        self.assertEqual(stack[-1],str(second))
        self.assertEqual(hidden.state(),'withdrawn')
        for window in (first,child,second):
            self.assertFalse(window.attributes('-topmost'))
        first.destroy()
        second.destroy()

    def test_result_window_callbacks_cancel_when_cleared_or_destroyed(self):
        dock=self.app.resultsDock
        self.app.root.geometry('+100+100')
        self.app.root.update()
        for destroy in (False,True):
            window=dock.Track(tk.Toplevel(self.app.root))
            self.app.root.update()
            with patch.object(window,'winfo_x',return_value=-1), \
                 patch.object(window,'winfo_y',return_value=-1):
                dock.Cascade([window])
            dock.liftAfterId=dock.after_idle(dock.LiftResults,window)
            callbacks=(dock.cascadeAfterId,dock.liftAfterId)
            for callback in callbacks:
                self.assertIsNotNone(callback)
                self.assertIn(callback,self.app.root.tk.call('after','info'))
            if destroy:
                dock.destroy()
                window.destroy()
            else:
                dock.Clear()
            for callback in callbacks:
                self.assertNotIn(callback,self.app.root.tk.call('after','info'))

    def test_virtual_probe_results_dock_round_trip(self):
        import numpy as np
        import SignalIntegrity.App
        from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless
        self.assertFalse(self.app.resultsDock.winfo_manager())
        example=Path(__file__).resolve().parents[3]/'SignalIntegrity'/'App'/'Examples'/'VirtualProbingExample'/'VirtualProbeExample.si'
        self.app.OpenProjectFile(str(example),showError=False,readOnly=False)
        SignalIntegrity.App.Preferences['Appearance.ProgressDialog']=False
        SignalIntegrity.App.Preferences['Cache.CacheResults']=False
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.showerror') as error:
            self.app.onCalculate()
        error.assert_not_called()
        self.assertFalse(self.app.ReadOnly())
        self.assertEqual(self.app.statusbar.label.cget('text'),'Calculation Complete')
        results=self.app.resultsDock.results
        self.assertEqual(len(results),1)
        self.assertEqual(results[0]['type'],'virtual probe')
        labels=[self.app.resultsDock.tree.item(item,'text') for item in self.app.resultsDock.tree.get_children()]
        self.assertIn('Transfer Parameters',labels)
        self.assertIn('Eye Diagram: Vout2',labels)
        eyeItem=next(item for item in self.app.resultsDock.tree.get_children()
                     if self.app.resultsDock.tree.item(item,'text') == 'Eye Diagram: Vout2')
        self.assertEqual([self.app.resultsDock.tree.item(item,'text')
                          for item in self.app.resultsDock.tree.get_children(eyeItem)],
                         ['Sampled Waveforms'])
        self.assertTrue(self.app.resultsDock.expanded)
        self.app.root.update()
        self.assertGreater(self.app.resultsDock.winfo_width(),64)
        self.app.resultsDock.SetWidth(64)
        self.app.root.update()
        self.assertLessEqual(self.app.resultsDock.winfo_width(),64)
        self.app.resultsDock.StartResize(SimpleNamespace(x_root=300))
        self.app.resultsDock.Resize(SimpleNamespace(x_root=150))
        self.assertTrue(self.app.resultsDock.expanded)
        self.app.showResultsDock.set(False)
        self.app.onViewDockedResults()
        self.assertFalse(self.app.resultsDock.winfo_ismapped())
        self.app.showResultsDock.set(True)
        self.app.onViewDockedResults()
        self.app.root.update()
        self.assertTrue(self.app.resultsDock.winfo_ismapped())
        filename=str(self.targetDir/'results.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True):
            self.assertTrue(self.app.SaveProjectToFile(filename))
        headless=SignalIntegrityAppHeadless()
        self.assertTrue(headless.OpenProjectFile(filename))
        saved=headless.GetSavedResults()
        self.assertEqual(saved['type'],'virtual probe')
        np.testing.assert_array_equal(saved['transfer matrices'],results[0]['transfer matrices'])
        self.app.resultsDock.SetWidth(64)
        self.app.OpenProjectFile(filename,showError=False,readOnly=False)
        self.assertFalse(self.app.ReadOnly())
        self.assertTrue(self.app.resultsDock.expanded)
        self.assertEqual(len(self.app.resultsDock.results),1)
        dock=self.app.resultsDock
        dock.UndockAll()
        self.app.root.update()
        self.assertEqual(len(self.app.resultsDock.windows),len(labels))
        self.assertTrue(all(window.winfo_exists() for window in self.app.resultsDock.windows))
        waveform=self.app.resultsDock.windows[0]
        eye=self.app.resultsDock.windows[labels.index('Eye Diagram: Vout2')]
        dock.UndockAll()
        self.app.root.update()
        self.assertIn(eye,dock.windows)
        with patch.object(eye,'CalculateEyeDiagram') as calculate:
            eye.UpdateWaveforms()
        calculate.assert_called_once()
        waveform.onExamineTransferMatrices()
        child=self.app.resultsDock.windows[-1]
        self.assertTrue(child.winfo_exists())
        self.app.onMakeWritable()
        self.assertFalse(self.app.ReadOnly())
        self.assertTrue(self.app.resultsDock.results)
        self.assertTrue(child.winfo_exists())
        with patch.object(self.app.simulator,'Simulate',return_value=None):
            self.app.onSimulate()
        self.assertEqual(self.app.resultsDock.results,[])
        self.assertEqual(self.app.resultsDock.windows,[])
        self.assertFalse(child.winfo_exists())
        self.assertFalse(self.app.resultsDock.winfo_manager())

    def test_eye_result_tree_opens_available_views_and_tabs(self):
        import numpy as np
        import SignalIntegrity.App
        from SignalIntegrity.Lib.Eye.EyeDiagramBitmap import EyeDiagramBitmap
        from SignalIntegrity.Lib.TimeDomain.Waveform.TimeDescriptor import TimeDescriptor
        from SignalIntegrity.Lib.TimeDomain.Waveform.Waveform import Waveform
        project=Path(__file__).resolve().parents[3]/'SignalIntegrity'/'App'/'Examples'/'VirtualProbingExample'/'VirtualProbeExample.si'
        self.app.OpenProjectFile(str(project),showError=False,readOnly=False)
        SignalIntegrity.App.Preferences['Appearance.ProgressDialog']=False
        SignalIntegrity.App.Preferences['Cache.CacheResults']=False
        for device in self.app.Drawing.schematic.CircuitDevices():
            if device['ref'] is not None and device['ref'].GetValue() == 'Vout2':
                device.configuration['Measure.Measure']=True
                device.configuration['Bathtub.Measure']=True
        self.app.onCalculate()
        filename=str(self.targetDir/'eye-tree.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True):
            self.assertTrue(self.app.SaveProjectToFile(filename))
        self.app.OpenProjectFile(filename,showError=False)
        dock=self.app.resultsDock
        tree=dock.tree

        def children(parent=''):
            return {tree.item(item,'text'):item for item in tree.get_children(parent)}

        def select(item):
            self.selectResultAboveSchematic(item)

        waveformItem=next(item for label,item in children().items() if label.startswith('Virtual Probe: '))
        tree.item(waveformItem,open=True)
        self.assertEqual(list(children(waveformItem)),
                         dock.results[0]['output waveform labels'])
        self.assertEqual(dock.itemIcons[waveformItem],'waveform')
        firstLabel=dock.results[0]['output waveform labels'][0]
        select(children(waveformItem)[firstLabel])
        self.assertEqual(dock.windows[-1].totalwaveformNamesList,[firstLabel])
        self.assertIs(dock.windows[-1].totalwaveformList[0],dock.results[0]['output waveforms'][0])
        select(children()['Transfer Parameters'])
        self.assertTrue(dock.windows[-1].title().startswith('Transfer Parameters'))
        self.assertTrue(dock.windows[-1].winfo_viewable())
        eyeItem=children()['Eye Diagram: Vout2']
        self.assertTrue(tree.item(eyeItem,'open'))
        eyeChildren=children(eyeItem)
        self.assertIn('Bathtub Curve',eyeChildren)
        self.assertIn('Sampled Waveforms',eyeChildren)
        self.assertEqual(dock.itemIcons[eyeChildren['Bathtub Curve']],'bathtub')
        self.assertEqual(dock.itemIcons[eyeChildren['Sampled Waveforms']],'sampled-waveform')
        measurementItem=eyeChildren['Eye Measurements']
        self.assertTrue(tree.item(measurementItem,'open'))
        tabs=children(measurementItem)
        self.assertEqual(set(tabs),{'Vertical/Horizontal','Error Rates'})
        select(tabs['Error Rates'])
        eye=dock.eyeWindows[id(dock.results[0]['eye diagrams'][0])]
        measurements=eye.eyeDiagramMeasurementsDialog
        self.assertEqual(measurements.tabControl.index(measurements.tabControl.select()),1)
        self.assertTrue(measurements.winfo_viewable())
        self.assertFalse(eye.winfo_viewable())
        select(tabs['Vertical/Horizontal'])
        self.assertIs(eye.eyeDiagramMeasurementsDialog,measurements)
        self.assertEqual(measurements.tabControl.index(measurements.tabControl.select()),0)
        select(eyeChildren['Bathtub Curve'])
        self.assertTrue(eye.bathtubCurveDialog.winfo_viewable())
        select(eyeChildren['Sampled Waveforms'])
        self.assertTrue(eye.simulatorDialog.winfo_viewable())
        select(eyeChildren['Sampled Waveforms'])
        select(eyeItem)
        dock.closeAllButton.invoke()
        self.assertFalse(eye.winfo_exists())
        self.assertFalse(measurements.winfo_exists())
        select(tabs['Error Rates'])
        eye=dock.eyeWindows[id(dock.results[0]['eye diagrams'][0])]
        measurements=eye.eyeDiagramMeasurementsDialog
        self.assertTrue(measurements.winfo_viewable())
        self.assertEqual(measurements.tabControl.index(measurements.tabControl.select()),1)

        waveform=Waveform(TimeDescriptor(0.,1024,4.e9),
                          np.repeat(np.random.default_rng(42).choice([1.e-3,2.e-3,3.e-3,4.e-3],256),4).tolist())
        bitmap=EyeDiagramBitmap(Rows=64,Cols=16,BaudRate=1.e9,prbswf=waveform,
                                Levels=4,EnhancementMode='None',UpsampleMethod='Linear')
        bitmap.Measure(WaveformType='W')
        bitmap.OpticalMeasure('W',PinW=.01)
        result=dock.results[0]
        result['eye diagrams'][0].measDict=bitmap.measDict
        dock.Clear()
        self.assertFalse(measurements.winfo_exists())
        dock.SetResults([result])
        eyeItem=children()['Eye Diagram: Vout2']
        measurementItem=children(eyeItem)['Eye Measurements']
        optical=children(measurementItem)['Optical']
        select(optical)
        eye=dock.eyeWindows[id(result['eye diagrams'][0])]
        self.assertEqual(eye.eyeDiagramMeasurementsDialog.tabControl.index(
            eye.eyeDiagramMeasurementsDialog.tabControl.select()),2)
        self.assertTrue(eye.eyeDiagramMeasurementsDialog.winfo_viewable())
        self.app.onMakeWritable()
        self.assertTrue(eye.winfo_exists())
        with patch.object(self.app.simulator,'Simulate',return_value=None):
            self.app.onSimulate()
        self.assertFalse(eye.winfo_exists())

    def test_noise_result_tree_opens_measurements_and_transfer(self):
        import SignalIntegrity.App
        project=Path(__file__).resolve().parents[3]/'Test'/'TestSignalIntegrity'/'TestStatisticalNoise'/'StatisticalNoise.si'
        self.app.OpenProjectFile(str(project),showError=False,readOnly=False)
        SignalIntegrity.App.Preferences['Appearance.ProgressDialog']=False
        SignalIntegrity.App.Preferences['Cache.CacheResults']=False
        probe=next(device for device in self.app.Drawing.schematic.CircuitDevices()
                   if device['ref'] is not None and device['ref'].GetValue() == 'Uncomp')
        probe['noise']['Value']='full breakdown'
        self.app.onCalculate()
        filename=str(self.targetDir/'noise-tree.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True):
            self.assertTrue(self.app.SaveProjectToFile(filename))
        self.app.OpenProjectFile(filename,showError=False)
        dock=self.app.resultsDock
        tree=dock.tree
        noiseItem=next(item for item in tree.get_children()
                       if tree.item(item,'text').startswith('Noise: ') and 'Full Breakdown' not in tree.item(item,'text'))
        self.assertEqual(dock.itemIcons[noiseItem],'noise')
        tree.item(noiseItem,open=True)
        children={tree.item(item,'text'):item for item in tree.get_children(noiseItem)}
        self.assertEqual(set(children),{'Noise Measurements','Noise Transfer Parameters'})
        self.selectResultAboveSchematic(children['Noise Measurements'])
        noise=dock.noiseWindows[(id(dock.results[0]),None)]
        self.assertTrue(noise.noiseMeasurementsDialog.winfo_viewable())
        self.assertFalse(noise.winfo_viewable())
        measurements=noise.noiseMeasurementsDialog
        dock.closeAllButton.invoke()
        self.assertFalse(noise.winfo_exists())
        self.assertFalse(measurements.winfo_exists())
        self.selectResultAboveSchematic(children['Noise Measurements'])
        noise=dock.noiseWindows[(id(dock.results[0]),None)]
        self.assertTrue(noise.noiseMeasurementsDialog.winfo_viewable())
        self.selectResultAboveSchematic(children['Noise Transfer Parameters'])
        self.assertTrue(dock.windows[-1].title().startswith('Noise Transfer Parameters'))
        self.assertTrue(dock.windows[-1].winfo_viewable())
        breakdown=next(item for item in tree.get_children()
                       if tree.item(item,'text') == 'Noise: Uncomp - Full Breakdown')
        breakdownMeasurements=tree.get_children(breakdown)
        self.assertEqual([tree.item(item,'text') for item in breakdownMeasurements],['Noise Measurements'])
        self.selectResultAboveSchematic(breakdownMeasurements[0])
        breakdownWindow=dock.noiseWindows[(id(dock.results[0]),'Uncomp')]
        self.assertTrue(breakdownWindow.noiseMeasurementsDialog.winfo_viewable())
        self.selectResultAboveSchematic(noiseItem)
        self.selectResultAboveSchematic(breakdown)
        self.app.onMakeWritable()
        self.assertTrue(noise.winfo_exists())
        self.assertTrue(breakdownWindow.winfo_exists())
        with patch.object(self.app.simulator,'Simulate',return_value=None):
            self.app.onSimulate()
        self.assertFalse(noise.winfo_exists())
        self.assertFalse(breakdownWindow.winfo_exists())

    def test_writable_project_opened_with_arguments_can_save_results(self):
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.Lib.SParameters.SParameters import SParameters
        self.app.OpenProjectFile(self.target,showError=False,args={'x':'3'},readOnly=False)
        sp=SParameters([0.,1e9],[[[0.]],[[0.]]])
        self.app.InstallResults([Result('s-parameters',{'s-parameters':sp,'file names':'result.s1p'})])
        self.assertFalse(self.app.ReadOnly())
        self.assertTrue(self.app.SaveProjectDoer.active)
        filename=str(self.targetDir/'arguments-result.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True):
            self.assertTrue(self.app.SaveProjectToFile(filename))

    def test_network_analyzer_scattering_from_complex_waves(self):
        import numpy as np
        from SignalIntegrity.App.NetworkAnalyzer import ScatteringFromWaves
        incident=[[1,1j],[0,1]]
        reflected=[[2,1+2j],[3,4+3j]]
        np.testing.assert_allclose(ScatteringFromWaves(incident,reflected),[[2,1],[3,4]])
        with self.assertRaises(np.linalg.LinAlgError):
            ScatteringFromWaves([[1,0],[0,0]],reflected)

    def test_network_analyzer_docks_both_calculation_results(self):
        import SignalIntegrity.App
        root=Path(__file__).resolve().parents[3]
        project=root/'Test'/'TestSignalIntegrity'/'TestVNACalibrationObject'/'Load1.si'
        self.app.OpenProjectFile(str(project),showError=False,readOnly=False)
        SignalIntegrity.App.Preferences['Appearance.ProgressDialog']=False
        SignalIntegrity.App.Preferences['Cache.CacheResults']=False
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.showerror') as error:
            self.app.onCalculate()
        error.assert_not_called()
        self.assertEqual([result['type'] for result in self.app.resultsDock.results],
                         ['network analyzer','s-parameters'])
        labels=[self.app.resultsDock.tree.item(item,'text') for item in self.app.resultsDock.tree.get_children()]
        self.assertIn('Transfer Parameters',labels)
        filename=str(self.targetDir/'network-results.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True):
            self.assertTrue(self.app.SaveProjectToFile(filename))
        self.app.OpenProjectFile(filename,showError=False)
        self.assertEqual(len(self.app.resultsDock.results),2)
        self.app.resultsDock.UndockAll()
        self.assertEqual(len(self.app.resultsDock.windows),len(labels))

    def test_headless_results_open_in_dock(self):
        from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless
        root=Path(__file__).resolve().parents[3]
        project=root/'SignalIntegrity'/'App'/'Examples'/'VirtualProbingExample'/'VirtualProbeExample.si'
        headless=SignalIntegrityAppHeadless()
        self.assertTrue(headless.OpenProjectFile(str(project)))
        result=headless.VirtualProbe(EyeDiagrams=True)
        filename=str(self.targetDir/'headless-results.si')
        headless.SaveProjectToFile(filename,results=result)
        self.app.OpenProjectFile(filename,showError=False,readOnly=False)
        self.assertFalse(self.app.ReadOnly())
        labels=[self.app.resultsDock.tree.item(item,'text') for item in self.app.resultsDock.tree.get_children()]
        self.assertIn('Transfer Parameters',labels)
        self.assertIn('Eye Diagram: Vout2',labels)
        self.app.resultsDock.UndockAll()
        self.assertEqual(len(self.app.resultsDock.windows),len(labels))

    def test_save_without_results_keeps_current_dock(self):
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.Lib.SParameters.SParameters import SParameters
        sp=SParameters([0.,1e9],[[[0.]],[[0.]]])
        self.app.InstallResults([Result('s-parameters',{'s-parameters':sp,'file names':'result.s1p'})])
        filename=str(self.targetDir/'without-results.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=None):
            self.assertFalse(self.app.SaveProjectToFile(filename))
        self.assertFalse(Path(filename).exists())
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=False):
            self.assertTrue(self.app.SaveProjectToFile(filename))
        self.assertEqual(len(self.app.resultsDock.results),1)
        self.app.resultsDock.SetWidth(64)
        self.app.OpenProjectFile(filename,showError=False,readOnly=False)
        self.assertFalse(self.app.ReadOnly())
        self.assertEqual(self.app.resultsDock.results,[])
        self.assertFalse(self.app.resultsDock.expanded)
        self.assertFalse(self.app.resultsDock.winfo_manager())

    def test_undo_after_making_results_writable_keeps_results_until_calculation(self):
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.Lib.SParameters.SParameters import SParameters
        sp=SParameters([0.,1e9],[[[0.]],[[0.]]])
        self.app.InstallResults([Result('s-parameters',{'s-parameters':sp,'file names':'result.s1p'})])
        filename=str(self.targetDir/'saved-results.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True):
            self.assertTrue(self.app.SaveProjectToFile(filename))
        self.app.resultsDock.SetWidth(64)
        self.assertFalse(self.app.resultsDock.expanded)
        self.app.OpenProjectFile(filename,showError=False,readOnly=True)
        self.assertTrue(self.app.resultsDock.expanded)
        self.app.onMakeWritable()
        self.app.onUndo()
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True):
            self.assertTrue(self.app.SaveProjectToFile(filename))
        self.app.OpenProjectFile(filename,showError=False)
        self.assertEqual(len(self.app.resultsDock.results),1)
        with patch.object(self.app.simulator,'Simulate',return_value=None):
            self.app.onSimulate()
        self.assertEqual(self.app.resultsDock.results,[])

    def test_calculation_entry_points_clear_previous_results_before_work(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Result import Result

        methods=[('onSimulate',self.app.simulator,'Simulate'),
                 ('onVirtualProbe',self.app.simulator,'VirtualProbe'),
                 ('onCalculateSParameters',self.app,'CalculateSParameters'),
                 ('onDeembed',self.app,'CheckEquations'),
                 ('onCalculateErrorTerms',self.app,'CalculateErrorTerms'),
                 ('onCalculate',self.app.SimulateDoer,'Execute')]
        for method,owner,work in methods:
            with self.subTest(method=method):
                result=Result('simulation',{})
                self.app.InstallResults([result])
                SignalIntegrity.App.Project['SavedResults']='old results'
                self.app.onMakeWritable()
                self.assertEqual(self.app.resultsDock.results,[result])
                self.assertEqual(SignalIntegrity.App.Project['SavedResults'],'old results')
                def checkCleared(*args,**kwargs):
                    self.assertEqual(self.app.resultsDock.results,[])
                    self.assertEqual(SignalIntegrity.App.Project['SavedResults'],'')
                    return None
                with patch.object(owner,work,side_effect=checkCleared), \
                     patch.object(self.app.CalculateSParametersDoer,'Execute'), \
                     patch.object(self.app.VirtualProbeDoer,'Execute'), \
                     patch.object(self.app.DeembedDoer,'Execute'), \
                     patch.object(self.app.CalculateErrorTermsDoer,'Execute'):
                    getattr(self.app,method)()

    def test_restoring_default_arguments_preserves_result_windows(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.Lib.TimeDomain.Waveform.TimeDescriptor import TimeDescriptor
        from SignalIntegrity.Lib.TimeDomain.Waveform.Waveform import Waveform

        self.app.OpenProjectFile(self.target,showError=False,args={'x':'7'},readOnly=True)
        result=Result('simulation',{'output waveform labels':['output'],
            'output waveforms':[Waveform(TimeDescriptor(0.,64,1.e9),[0.]*64)]})
        self.app.InstallResults([result])
        dock=self.app.resultsDock
        window=dock.ShowWaveforms(result)
        with patch.object(self.app,'MakeWritableChoice',return_value=None):
            self.app.onMakeWritable()
        self.assertTrue(self.app.ReadOnly())
        self.assertTrue(window.winfo_exists())
        with patch.object(self.app,'MakeWritableChoice',return_value='default'):
            self.app.onMakeWritable()
        self.assertFalse(self.app.ReadOnly())
        self.assertEqual(SignalIntegrity.App.Project['Variables'].VariableByName('x')['Value'],'2')
        self.assertEqual(dock.results,[result])
        self.assertTrue(window.winfo_exists())
        with patch.object(self.app.simulator,'Simulate',return_value=None):
            self.app.onSimulate()
        self.assertFalse(window.winfo_exists())
        self.assertEqual(dock.results,[])

    def test_calculating_does_not_lose_unsaved_schematic_changes(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.Lib.SParameters.SParameters import SParameters
        SignalIntegrity.App.Preferences['ProjectFiles.AskToSaveCurrentFile']=True
        SignalIntegrity.App.Project['Variables'].VariableByName('x')['Value']='3'
        self.app.history.Event('edit variable')
        sp=SParameters([0.,1e9],[[[0.]],[[0.]]])
        self.app.InstallResults([Result('s-parameters',{'s-parameters':sp,'file names':'result.s1p'})])
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=False) as prompt:
            self.assertTrue(self.app.CheckSaveCurrentProject())
        prompt.assert_called_once()

    def test_partial_calculation_failure_status_survives_result_installation(self):
        from SignalIntegrity.App.Result import Result

        def successfulCalculation():
            self.app.statusbar.set('Calculation Complete')
            self.app.RecordResult(Result('simulation',{}))

        def failedCalculation():
            self.app.statusbar.set('%s','Calculation Failed: 50%')

        with patch.object(self.app.SimulateDoer,'Execute',side_effect=successfulCalculation), \
             patch.object(self.app.CalculateSParametersDoer,'Execute',side_effect=failedCalculation), \
             patch.object(self.app.VirtualProbeDoer,'Execute'), \
             patch.object(self.app.DeembedDoer,'Execute'), \
             patch.object(self.app.CalculateErrorTermsDoer,'Execute'):
            self.app.onCalculate()
        self.assertFalse(self.app.ReadOnly())
        self.assertEqual(self.app.statusbar.label.cget('text'),'Calculation Failed: 50%')

    def test_calculation_blocks_commands_but_allows_abort(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProgressDialog import ProgressDialog

        class Work:
            def InstallCallback(self,callback):
                self.callback=callback
            def RemoveCallback(self):
                self.callback=None

        for progressWindow in (False,True):
            with self.subTest(progressWindow=progressWindow):
                SignalIntegrity.App.Preferences['Appearance.ProgressDialog']=progressWindow
                canvas=self.app.Drawing.canvas
                originalCanvasTags=canvas.bindtags()
                originalTabTags=self.app.pageTabs.bindtags()
                originalProjectTabTags=self.app.projectTabs.bindtags()
                inputEvents=[]
                canvas.bind('<<CalculationInputProbe>>',lambda event:inputEvents.append('canvas'))
                self.app.pageTabs.bind('<<CalculationInputProbe>>',lambda event:inputEvents.append('tabs'))
                self.app.projectTabs.bind('<<CalculationInputProbe>>',lambda event:inputEvents.append('projects'))
                calculate=self.app.CalculateDoer
                commands=(calculate,self.app.SParameterViewerDoer,self.app.HelpDoer,
                          self.app.SaveProjectDoer,self.app.OpenProjectDoer,self.app.AddPartDoer)
                initialStates=[doer.active for doer in commands]
                work=Work()
                def simulate(**kwargs):
                    def perform():
                        self.assertTrue(self.app.calculationDepth)
                        self.assertEqual(self.app.Drawing.stateMachine.state,'Calculating')
                        self.assertEqual(canvas.bindtags(),('CalculationBlocked',))
                        self.assertEqual(self.app.pageTabs.bindtags(),('CalculationBlocked',))
                        self.assertEqual(self.app.projectTabs.bindtags(),('CalculationBlocked',))
                        canvas.event_generate('<<CalculationInputProbe>>')
                        self.app.pageTabs.event_generate('<<CalculationInputProbe>>')
                        self.app.projectTabs.event_generate('<<CalculationInputProbe>>')
                        self.app.root.update()
                        self.assertEqual(inputEvents,[])
                        for doer in commands:
                            if doer.toolBarElement is not None:
                                self.assertEqual(doer.toolBarElement.button.cget('state'),'disabled')
                            if doer.menuElement is not None:
                                self.assertEqual(doer.menuElement.menu.entrycget(doer.menuElement.label,'state'),
                                                 'disabled')
                            if doer.keyBindElement is not None:
                                self.assertFalse(doer.keyBindElement.active)
                        for index in range(self.app.mainMenu.index('end')+1):
                            if self.app.mainMenu.type(index)=='cascade':
                                self.assertEqual(self.app.mainMenu.entrycget(index,'state'),'disabled')
                        self.app.Drawing.stateMachine.Nothing(True)
                        self.assertEqual(self.app.Drawing.stateMachine.state,'Calculating')
                        calculate.Activate(False)
                        calculate.Activate(True)
                        self.assertEqual(calculate.toolBarElement.button.cget('state'),'disabled')
                        with patch.object(calculate,'command') as repeat, \
                             patch.object(self.app,'CheckSaveCurrentProject') as close:
                            calculate.toolBarElement.button.invoke()
                            self.app.onClosing()
                            repeat.assert_not_called()
                            close.assert_not_called()
                        if progressWindow:
                            dialog.stopButton.invoke()
                        else:
                            self.app.statusbar.abortButton.invoke()
                        self.assertTrue(dialog.stopCommand)
                        self.assertFalse(work.callback(10))
                        return None
                    dialog=ProgressDialog(self.app,'Test Calculation',work,perform)
                    return dialog.GetResult()
                with patch.object(self.app.simulator,'Simulate',side_effect=simulate):
                    self.app.onSimulate()
                self.assertEqual(self.app.calculationDepth,0)
                self.assertEqual(self.app.Drawing.stateMachine.state,'Nothing')
                self.assertEqual(canvas.bindtags(),originalCanvasTags)
                self.assertEqual(self.app.pageTabs.bindtags(),originalTabTags)
                self.assertEqual(self.app.projectTabs.bindtags(),originalProjectTabTags)
                canvas.event_generate('<<CalculationInputProbe>>')
                self.app.pageTabs.event_generate('<<CalculationInputProbe>>')
                self.app.projectTabs.event_generate('<<CalculationInputProbe>>')
                self.assertEqual(inputEvents,['canvas','tabs','projects'])
                self.assertEqual([doer.active for doer in commands],initialStates)
                for doer in commands:
                    if doer.toolBarElement is not None:
                        self.assertEqual(doer.toolBarElement.button.cget('state'),
                                         'normal' if doer.active else 'disabled')
                inputEvents.clear()
                simulate()
                self.assertEqual(self.app.calculationDepth,0)
                self.assertEqual(self.app.Drawing.stateMachine.state,'Nothing')
                self.assertEqual(canvas.bindtags(),originalCanvasTags)
                self.assertEqual(self.app.pageTabs.bindtags(),originalTabTags)

    def test_calculation_restores_commands_after_failure_and_nested_calls(self):
        canvas=self.app.Drawing.canvas
        canvasTags=canvas.bindtags()
        tabTags=self.app.pageTabs.bindtags()
        calculate=self.app.CalculateDoer
        seen=[]
        def simulate(**kwargs):
            seen.append(self.app.calculationDepth)
            self.assertEqual(calculate.toolBarElement.button.cget('state'),'disabled')
            raise RuntimeError('calculation failed')
        with patch.object(self.app.simulator,'Simulate',side_effect=simulate), \
             patch.object(self.app.SimulateDoer,'Execute',side_effect=self.app.onSimulate), \
             patch.object(self.app.CalculateSParametersDoer,'Execute'), \
             patch.object(self.app.VirtualProbeDoer,'Execute'), \
             patch.object(self.app.DeembedDoer,'Execute'), \
             patch.object(self.app.CalculateErrorTermsDoer,'Execute'):
            with self.assertRaisesRegex(RuntimeError,'calculation failed'):
                self.app.onCalculate()
        self.assertEqual(seen,[2])
        self.assertEqual(self.app.calculationDepth,0)
        self.assertEqual(canvas.bindtags(),canvasTags)
        self.assertEqual(self.app.pageTabs.bindtags(),tabTags)
        self.assertEqual(calculate.toolBarElement.button.cget('state'),
                         'normal' if calculate.active else 'disabled')
        self.assertEqual(self.app.mainMenu.entrycget(1,'state'),'normal')

    def test_simulation_preserves_schematic_editability(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Result import Result

        result=Result('simulation',{'output waveforms':[0.5],'output waveform labels':['output']})
        for readOnly in (False,True):
            with self.subTest(readOnly=readOnly):
                self.app.OpenProjectFile(self.target,showError=False,readOnly=readOnly)
                stateMachine=self.app.Drawing.stateMachine
                def simulate(**kwargs):
                    self.assertEqual(stateMachine.state,'Calculating')
                    return result
                with patch.object(self.app.simulator,'Simulate',side_effect=simulate):
                    self.app.onSimulate()
                self.assertEqual(self.app.ReadOnly(),readOnly)
                self.assertIs(self.app.Drawing.stateMachine,stateMachine)
                self.assertEqual(stateMachine.state,'Nothing')
                self.assertEqual(self.app.resultsDock.results,[result])
                with patch('tkinter.simpledialog.askstring',return_value='After simulation') as prompt:
                    self.app.onAddSchematicPage()
                if readOnly:
                    prompt.assert_not_called()
                    self.assertNotIn('After simulation',SignalIntegrity.App.Project.PageNames())
                else:
                    prompt.assert_called_once()
                    self.assertIn('After simulation',SignalIntegrity.App.Project.PageNames())
                self.assertEqual(self.app.resultsDock.results,[result])

    def test_calculation_expands_dock_without_overriding_view_or_width(self):
        from SignalIntegrity.App.Result import Result

        dock=self.app.resultsDock
        self.assertFalse(dock.expanded)
        with patch.object(self.app.simulator,'Simulate',return_value=None):
            self.app.onSimulate()
        self.assertFalse(dock.expanded)
        self.assertEqual(dock.results,[])

        self.app.showResultsDock.set(False)
        self.app.onViewDockedResults()
        result=Result('simulation',{'output waveforms':[0.5],'output waveform labels':['output']})
        with patch.object(self.app.simulator,'Simulate',return_value=result):
            self.app.onSimulate()
            self.app.root.update()
            self.assertTrue(dock.expanded)
            self.assertEqual(int(dock.cget('width')),round(260*dock.DisplayScale()))
            self.assertFalse(dock.winfo_ismapped())
            self.assertFalse(self.app.showResultsDock.get())
            dock.SetWidth(375)
            self.app.onSimulate()
            self.assertEqual(int(dock.cget('width')),375)
            dock.SetWidth(64)
            self.app.onSimulate()
            self.assertTrue(dock.expanded)
            self.assertEqual(int(dock.cget('width')),round(260*dock.DisplayScale()))

    def test_calibration_result_round_trip(self):
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.Lib.Measurement.Calibration.Calibration import Calibration
        from SignalIntegrity.Lib.Measurement.Calibration.ErrorTerms import ErrorTerms
        calibration=Calibration(1,[0.,1e9])
        calibration.ET=[ErrorTerms([[[0.1,0.9,0.05]]]),ErrorTerms([[[0.2,0.8,0.06]]])]
        self.app.InstallResults([Result('error terms',{'error terms':calibration,'file names':'result.cal'})])
        filename=str(self.targetDir/'calibration.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True):
            self.assertTrue(self.app.SaveProjectToFile(filename))
        self.app.OpenProjectFile(filename,showError=False)
        restored=self.app.resultsDock.results[0]['error terms']
        self.assertEqual(restored.ET[1].ET,calibration.ET[1].ET)
        self.selectResultAboveSchematic(self.app.resultsDock.tree.get_children()[0])
        self.assertEqual(len(self.app.resultsDock.windows),1)

    def test_calculation_results_are_docked_and_saved(self):
        import SignalIntegrity.App
        root=Path(__file__).resolve().parents[3]
        projects=[
            (root/'SignalIntegrity'/'App'/'Examples'/'RC.si','simulation'),
            (root/'SignalIntegrity'/'App'/'Examples'/'telegrapherTestTwoPort.si','s-parameters'),
            (root/'SignalIntegrity'/'App'/'Examples'/'DeembedCableFilter.si','de-embed'),
            (root/'Test'/'TestSignalIntegrity'/'TestStatisticalNoise'/'StatisticalNoise.si','simulation'),
        ]
        SignalIntegrity.App.Preferences['Appearance.ProgressDialog']=False
        SignalIntegrity.App.Preferences['Cache.CacheResults']=False
        for index,(project,kind) in enumerate(projects):
            with self.subTest(project=project.name):
                self.app.OpenProjectFile(str(project),showError=False,readOnly=False)
                with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.showerror') as error:
                    self.app.onCalculate()
                error.assert_not_called()
                self.assertFalse(self.app.ReadOnly())
                self.assertEqual(self.app.statusbar.label.cget('text'),'Calculation Complete')
                self.assertTrue(self.app.resultsDock.expanded)
                if project.name == 'RC.si':
                    self.app.onCalculate()
                    self.assertEqual(self.app.statusbar.label.cget('text'),'Calculation Complete')
                    self.app.onMakeWritable()
                    self.app.onSimulate()
                    self.assertFalse(self.app.ReadOnly())
                    self.assertEqual(self.app.statusbar.label.cget('text'),'Calculation Complete')
                self.assertEqual(self.app.resultsDock.results[0]['type'],kind)
                labels=[self.app.resultsDock.tree.item(item,'text') for item in self.app.resultsDock.tree.get_children()]
                if kind == 'simulation':
                    self.assertIn('Transfer Parameters',labels)
                if project.name == 'StatisticalNoise.si':
                    self.assertTrue(any(label.startswith('Noise: ') for label in labels))
                filename=str(self.targetDir/('result'+str(index)+'.si'))
                with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True), \
                     patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.showerror') as error:
                    self.assertTrue(self.app.SaveProjectToFile(filename))
                error.assert_not_called()
                self.app.OpenProjectFile(filename,showError=False,readOnly=False)
                self.assertFalse(self.app.ReadOnly())
                self.app.resultsDock.UndockAll()
                self.assertEqual(len(self.app.resultsDock.windows),len(labels))
    def test_project_tabs_keep_pages_and_variables_independent(self):
        import SignalIntegrity.App
        self.addPage()
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName',return_value=self.source):
            self.app.onImportProjectTab()
        project=SignalIntegrity.App.Project
        self.assertEqual(self.app.projectTabs.cget('style'),'Project.TNotebook')
        self.app.root.update()
        self.assertLess(self.app.projectTabs.winfo_rootx(),self.app.Drawing.canvas.winfo_rootx())
        self.assertEqual(project.PageNames(),['Main','Not imported'])
        self.assertEqual(project['Variables'].Names(),['newvar','sourcefile'])
        self.assertEqual(project['Equations'].GetTextString(),'newvar=3')
        self.assertEqual(len(self.app.Drawing.schematic.CircuitDevices()),3)
        value=project['Variables.Items'][1]['Value']
        self.assertEqual(os.path.normcase(os.path.abspath(os.path.join(self.targetDir,value))),
                         os.path.normcase(str(self.sourceDir/'other.s2p')))
        project['Variables.Items'][0]['Value']='7'
        project['Equations'].PutTextString('newvar=7')
        self.app.projectTabs.select(0)
        self.app.root.update()
        self.assertEqual(project.PageNames(),['Main','Imported'])
        self.assertEqual(project['Variables'].Names(),['x','channel'])
        self.assertEqual(project['Equations'].GetTextString(),'x=2')
        self.assertEqual(len(self.app.Drawing.schematic.CircuitDevices()),5)
        self.app.SaveProjectToFile(self.target)
        self.app.OpenProjectFile(self.target,showError=False,readOnly=False)
        project=SignalIntegrity.App.Project
        self.app.projectTabs.select(1)
        self.app.root.update()
        self.assertEqual(project.PageNames(),['Main','Not imported'])
        self.assertEqual(project['Variables.Items'][0]['Value'],'7')
        self.assertEqual(project['Equations'].GetTextString(),'newvar=7')
        output=str(self.targetDir/'single-page.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskSaveAsFilename',return_value=output):
            self.app.onSaveSchematicPage(0)
        from SignalIntegrity.App.ProjectFile import ProjectFile
        exported=ProjectFile().Read(output)
        self.assertEqual(len(exported['Projects']),1)
        self.assertEqual(exported.PageNames(),['Main'])
        self.assertEqual(exported['Variables'].Names(),['newvar','sourcefile'])

    def test_project_tabs_keep_results_independent(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Result import Result
        from SignalIntegrity.App.ResultPersistence import DecodeResults
        from SignalIntegrity.Lib.SParameters.SParameters import SParameters

        def result(value):
            return Result('s-parameters',{'s-parameters':SParameters([0.,1.],[[[value]],[[value]]])})

        def value():
            return self.app.resultsDock.results[0]['s-parameters'][0][0][0]

        self.app.InstallResults([result(0.1)])
        with patch('tkinter.simpledialog.askstring',return_value='Second'):
            self.app.onAddProjectTab()
        self.assertEqual(self.app.resultsDock.results,[])
        self.app.InstallResults([result(0.2)])
        self.app.projectTabs.select(0)
        self.app.root.update()
        self.assertEqual(value(),0.1)
        self.app.projectTabs.select(1)
        self.app.root.update()
        self.assertEqual(value(),0.2)
        self.app.history.Undo()
        self.assertEqual(value(),0.1)
        self.app.history.Redo()
        self.assertEqual(value(),0.2)
        filename=str(self.targetDir/'tab-results.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesnocancel',return_value=True):
            self.assertTrue(self.app.SaveProjectToFile(filename))
        from SignalIntegrity.App.SignalIntegrityAppHeadless import SignalIntegrityAppHeadless
        headless=SignalIntegrityAppHeadless()
        self.assertTrue(headless.OpenProjectFile(filename,subproject='Main'))
        self.assertEqual(headless.GetSavedResults()['s-parameters'][0][0][0],0.1)
        self.assertTrue(headless.OpenProjectFile(filename,subproject='Second'))
        self.assertEqual(headless.GetSavedResults()['s-parameters'][0][0][0],0.2)
        self.app.OpenProjectFile(filename,showError=False)
        project=SignalIntegrity.App.Project
        self.assertEqual(DecodeResults(project['Projects'][0]['SavedResults'])['s-parameters'][0][0][0],0.1)
        self.assertEqual(project['Selected'],1)
        self.assertEqual(value(),0.2)
        self.app.projectTabs.select(0)
        self.app.root.update()
        self.assertEqual(project['Selected'],0)
        self.assertEqual(value(),0.1)

    def test_project_tab_add_delete_undo_redo(self):
        import SignalIntegrity.App
        with patch('tkinter.simpledialog.askstring',return_value='Second'):
            self.app.onAddProjectTab()
        project=SignalIntegrity.App.Project
        self.assertEqual([p['Name'] for p in project['Projects']],['Main','Second'])
        self.assertEqual(project['Variables'].Names(),[])
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesno',return_value=True):
            self.app.onDeleteProjectTab(1)
        self.assertEqual([p['Name'] for p in project['Projects']],['Main'])
        self.app.history.Undo()
        self.assertEqual([p['Name'] for p in project['Projects']],['Main','Second'])
        self.assertEqual(len(self.app.projectTabs.tabs()),2)
        self.app.history.Redo()
        self.assertEqual([p['Name'] for p in project['Projects']],['Main'])
        self.assertEqual(len(self.app.projectTabs.tabs()),1)

    def test_read_only_project_tabs_allow_navigation_but_not_edits(self):
        import SignalIntegrity.App
        with patch('tkinter.simpledialog.askstring',return_value='Second'):
            self.app.onAddProjectTab()
        self.app.SetReadOnly(True)
        self.app.projectTabs.select(0)
        self.app.root.update()
        self.assertEqual(SignalIntegrity.App.Project['Selected'],0)
        with patch('tkinter.simpledialog.askstring') as name, \
             patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName') as picker, \
             patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.askyesno') as confirm:
            self.app.onAddProjectTab()
            self.app.onImportProjectTab()
            self.app.onDeleteProjectTab(1)
        name.assert_not_called()
        picker.assert_not_called()
        confirm.assert_not_called()
        self.assertEqual(len(SignalIntegrity.App.Project['Projects']),2)

    def test_import_multiple_project_tabs(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProjectFile import ProjectFile
        from SignalIntegrity.App.ProjectFileBase import ProjectFileBase
        source=ProjectFile().Read(self.source)
        source.AddProject(name='Other')
        ProjectFileBase.Write(source,self.source)
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName',return_value=self.source), \
             patch('SignalIntegrity.App.SignalIntegrityApp.ProjectImportOptionsDialog',
                   return_value=SimpleNamespace(result=[0,1])):
            self.app.onImportProjectTab()
        project=SignalIntegrity.App.Project
        self.assertEqual([item['Name'] for item in project['Projects']],['Main','source','Other'])
        self.assertEqual(project['Selected'],2)
        self.assertEqual(project['Variables'].Names(),[])
        self.app.projectTabs.select(1)
        self.app.root.update()
        self.assertEqual(project['Variables'].Names(),['newvar','sourcefile'])

    def test_save_project_tab_preserves_all_pages_and_settings(self):
        from SignalIntegrity.App.ProjectFile import ProjectFile
        self.addPage()
        output=str(self.sourceDir/'project-tab.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskSaveAsFilename',return_value=output):
            self.app.onSaveProjectTab(0)
        exported=ProjectFile().Read(output)
        self.assertEqual(exported.PageNames(),['Main','Imported'])
        self.assertEqual(exported['Variables'].Names(),['x','channel'])
        self.assertEqual(exported['Equations'].GetTextString(),'x=2')
        value=exported['Variables.Items'][1]['Value']
        self.assertEqual(os.path.normcase(os.path.abspath(os.path.join(self.sourceDir,value))),
                         os.path.normcase(str(self.targetDir/'shared.s2p')))

    def test_file_type_selection_keeps_internal_enum_value(self):
        from SignalIntegrity.App.Device import DeviceFile,DeviceList
        from SignalIntegrity.App.DeviceProperties import DeviceProperty
        device=copy.deepcopy(next(item for item in DeviceList if isinstance(item,DeviceFile)))
        parent=SimpleNamespace(device=device,UpdatePicture=lambda:None)
        frame=tk.Frame(self.app.root)
        self.addCleanup(frame.destroy)
        control=DeviceProperty(frame,parent,device['filetype'])
        for label,value,hiddenFile,hiddenSubproject in (
                ('Project file','SelectedProjectFile',False,True),
                ('Multi-project project file','ProjectFile',False,False),
                ('Tab in current file','TabInCurrent',True,False),
                ('S-parameter file','SParameterFile',False,True)):
            with self.subTest(value=value):
                control.propertyString.set(label)
                control.onEntered(None)
                control.onUntouched(None)
                self.assertEqual(device['filetype']['Value'],value)
                self.assertEqual(control.propertyString.get(),label)
                self.assertEqual(device['file']['Hidden'],hiddenFile)
                self.assertEqual(device['subproject']['Hidden'],hiddenSubproject)

    def test_view_in_file_subproject_uses_side_tabs(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Device import DeviceFile,DeviceList
        from SignalIntegrity.App.DeviceProperties import ViewDeviceSubproject
        with patch('tkinter.simpledialog.askstring',return_value='Second'):
            self.app.onAddProjectTab()
        self.app.projectTabs.select(0)
        self.app.root.update()
        device=copy.deepcopy(next(item for item in DeviceList if isinstance(item,DeviceFile)))
        device['filetype']['Value']='TabInCurrent'
        device['subproject']['Value']='Second'
        ViewDeviceSubproject(self.app,device)
        self.assertEqual(SignalIntegrity.App.Project['Selected'],1)
        self.assertEqual(self.app.projectTabs.index(self.app.projectTabs.select()),1)

    def test_add_and_save_page_project(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProjectFile import ProjectFile

        self.addPage()
        project=SignalIntegrity.App.Project
        self.assertEqual(project.PageNames(),['Main','Imported'])
        devices=self.app.Drawing.schematic.deviceList
        self.assertEqual([device['ref'].GetValue() for device in devices if device['ref'] is not None],
                         ['R2','D1'])
        self.assertEqual(devices[1]['pn'].GetValue(),2)
        self.assertEqual(os.path.normcase(os.path.abspath(os.path.join(self.targetDir,devices[2]['file']['Value']))),
                         os.path.normcase(str(self.sourceDir/'channel.s2p')))
        vertices=[vertex['Coord'] for wire in project['Drawing.Schematic.Wires'] for vertex in wire['Vertices']]
        self.assertIn((6,7),vertices)
        self.assertIn((9,7),vertices)

        # The inactive page can contain unsaved live edits.
        original=self.app.Drawing.schematic.CircuitPages()[0][0].deviceList[0]
        original['r']['Value']='75'
        output=str(self.sourceDir/'export.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskSaveAsFilename',return_value=output):
            self.app.onSaveSchematicPage(0)
        exported=ProjectFile().Read(output)
        self.assertEqual(exported.PageNames(),['Main'])
        self.assertEqual(exported['Variables.Items'][0]['Name'],'x')
        self.assertEqual(exported['Equations'].GetTextString(),'x=2')
        value=exported['Variables.Items'][1]['Value']
        self.assertEqual(os.path.normcase(os.path.abspath(os.path.join(self.sourceDir,value))),
                         os.path.normcase(str(self.targetDir/'shared.s2p')))
        props=exported['Drawing.Schematic.Devices'][0]['PartProperties']
        self.assertEqual(next(prop['Value'] for prop in props if prop['Keyword']=='r'),'75')
        self.assertEqual(project.PageNames(),['Main','Imported'])
        output=str(self.targetDir/'export-imported.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskSaveAsFilename',return_value=output):
            self.app.onSaveSchematicPage(1)
        exported=ProjectFile().Read(output)
        props=exported['Drawing.Schematic.Devices'][2]['PartProperties']
        filename=next(prop['Value'] for prop in props if prop['Keyword']=='file')
        self.assertEqual(os.path.normcase(os.path.abspath(os.path.join(self.targetDir,filename))),
                         os.path.normcase(str(self.sourceDir/'channel.s2p')))
        self.app.history.Undo()
        self.assertEqual(project.PageNames(),['Main'])
        self.app.history.Redo()
        self.assertEqual(project.PageNames(),['Main','Imported'])

    def test_import_uses_clipboard_and_can_undo_placement(self):
        import SignalIntegrity.App
        self.addPage()
        project=SignalIntegrity.App.Project
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName',return_value=self.source):
            self.app.onImportSchematicPage(0)
        drawing=self.app.Drawing
        self.assertEqual(project.activePage,0)
        self.assertEqual(drawing.stateMachine.state,'MultipleItemsOnClipboard')
        self.assertEqual(len(drawing.schematic.deviceList),2)
        self.assertEqual(len(drawing.wiresToDuplicate),1)
        drawing.stateMachine.onMouseButton1_MultipleItemsOnClipboard(SimpleNamespace(x=400,y=300))
        self.assertEqual(len(drawing.schematic.deviceList),5)
        self.assertEqual(drawing.schematic.deviceList[2]['ref'].GetValue(),'R3')
        self.assertEqual(drawing.schematic.deviceList[3]['pn'].GetValue(),3)
        self.assertEqual(len(project['Drawing.Schematic.Wires']),1)
        self.app.history.Undo()
        self.assertEqual(len(drawing.schematic.deviceList),2)
        self.assertEqual(len(project['Drawing.Schematic.Wires']),0)

    def test_cancel_and_invalid_project_do_not_change_pages(self):
        import SignalIntegrity.App
        project=SignalIntegrity.App.Project
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName',return_value=None):
            self.app.onAddSchematicPageFromProject()
        bad=str(self.sourceDir/'invalid.si')
        Path(bad).write_text('<NotProject/>',encoding='utf-8')
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName',return_value=bad), \
             patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.showerror') as error:
            self.app.onImportSchematicPage(0)
        error.assert_called_once()
        self.assertEqual(project.PageNames(),['Main'])

    def test_import_into_empty_page_undoes_all_items(self):
        import SignalIntegrity.App
        self.app.Drawing.schematic.deviceList=[]
        self.app.history.Event('clear page')
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName',return_value=self.source):
            self.app.onImportSchematicPage(0)
        drawing=self.app.Drawing
        drawing.stateMachine.onMouseButton1_MultipleItemsOnClipboard(SimpleNamespace(x=400,y=300))
        self.assertEqual(len(drawing.schematic.deviceList),3)
        self.app.history.Undo()
        self.assertEqual(len(drawing.schematic.deviceList),0)
        self.assertEqual(len(SignalIntegrity.App.Project['Drawing.Schematic.Wires']),0)

    def test_import_renames_noise_probe_reference(self):
        from SignalIntegrity.App.Device import DeviceList,DeviceOutput,DeviceVoltageStatisticalNoiseSource
        probe=DeviceOutput()
        probe['ref']['Value']='VO1'
        self.app.Drawing.schematic.deviceList.append(copy.deepcopy(probe))
        noise=copy.deepcopy(next(device for device in DeviceList
                                 if isinstance(device,DeviceVoltageStatisticalNoiseSource)))
        noise.configuration['Crosstalk.ProbeName']='VO1'
        self.app.AssignImportedPageIdentifiers([probe,noise])
        self.assertNotEqual(probe['ref'].GetValue(),'VO1')
        self.assertEqual(noise.configuration['Crosstalk.ProbeName'],probe['ref'].GetValue())

    def test_tab_context_menu_requires_writable_project(self):
        self.app.root.update()
        self.app.UpdatePagesMenu()
        self.assertEqual([self.app.pagesMenu.entrycget(i,'label')
                          for i in range(self.app.pagesMenu.index('end')+1)],
                         ['Add Page','Add Page from Project...','Rename Page','Delete Page','Duplicate Page'])
        event=SimpleNamespace(widget=self.app.pageTabs,x=20,y=5,x_root=10,y_root=10)
        with patch.object(self.app.pageMenu,'tk_popup') as popup:
            self.app.onSchematicTabMenu(event)
            labels=[self.app.pageMenu.entrycget(i,'label')
                    for i in range(self.app.pageMenu.index('end')+1)]
            self.assertEqual(labels,['Rename Page','Delete Page','Duplicate Page',
                                     'Import Page from Project...','Save Page to Project...'])
            self.assertEqual([self.app.pageMenu.entrycget(i,'state') for i in range(len(labels))],
                             ['normal','disabled','normal','normal','normal'])
            self.app.SetReadOnly(True)
            popup.reset_mock()
            self.app.onSchematicTabMenu(event)
            empty=SimpleNamespace(widget=self.app.pageTabSpace,x=5,y=5,x_root=10,y_root=10)
            self.app.onSchematicTabMenu(empty)
            popup.assert_not_called()
            self.app.UpdatePagesMenu()
            self.assertTrue(all(self.app.pagesMenu.entrycget(i,'state')=='disabled'
                                for i in range(self.app.pagesMenu.index('end')+1)))
        output=str(self.sourceDir/'readonly.si')
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskSaveAsFilename',return_value=output) as picker:
            self.app.onSaveSchematicPage(0)
            picker.assert_not_called()
        self.assertFalse(Path(output).exists())

    def test_save_cannot_overwrite_current_project(self):
        before=Path(self.target).read_bytes()
        withoutExtension=str(Path(self.target).with_suffix(''))
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskSaveAsFilename',return_value=withoutExtension), \
             patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.showerror') as error:
            self.app.onSaveSchematicPage(0)
        error.assert_called_once()
        self.assertEqual(Path(self.target).read_bytes(),before)

    def test_add_page_with_variables_and_equations_undoes_together(self):
        import SignalIntegrity.App
        self.options.return_value=(True,True)
        self.addPage()
        project=SignalIntegrity.App.Project
        self.assertEqual(project['Variables'].Names(),['x','channel','newvar','sourcefile'])
        self.assertEqual(project['Equations'].GetTextString(),'x=2\nnewvar=3')
        value=project['Variables.Items'][-1]['Value']
        self.assertEqual(os.path.normcase(os.path.abspath(os.path.join(self.targetDir,value))),
                         os.path.normcase(str(self.sourceDir/'other.s2p')))
        self.app.history.Undo()
        self.assertEqual(project.PageNames(),['Main'])
        self.assertEqual(project['Variables'].Names(),['x','channel'])
        self.assertEqual(project['Equations'].GetTextString(),'x=2')
        self.app.history.Redo()
        self.assertEqual(project.PageNames(),['Main','Imported'])
        self.assertEqual(project['Variables'].Names(),['x','channel','newvar','sourcefile'])
        self.assertEqual(project['Equations'].GetTextString(),'x=2\nnewvar=3')

    def test_clipboard_import_applies_options_only_on_placement(self):
        import SignalIntegrity.App
        self.options.return_value=(True,True)
        project=SignalIntegrity.App.Project
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName',return_value=self.source):
            self.app.onImportSchematicPage(0)
        self.assertEqual(project['Variables'].Names(),['x','channel'])
        self.assertEqual(project['Equations'].GetTextString(),'x=2')
        self.app.Drawing.stateMachine.onMouseButton1_MultipleItemsOnClipboard(SimpleNamespace(x=400,y=300))
        self.assertEqual(project['Variables'].Names(),['x','channel','newvar','sourcefile'])
        self.assertEqual(project['Equations'].GetTextString(),'x=2\nnewvar=3')
        self.app.history.Undo()
        self.assertEqual(project['Variables'].Names(),['x','channel'])
        self.assertEqual(project['Equations'].GetTextString(),'x=2')
        self.assertEqual(len(self.app.Drawing.schematic.deviceList),2)
        self.app.history.Redo()
        self.assertEqual(project['Variables'].Names(),['x','channel','newvar','sourcefile'])
        self.assertEqual(len(self.app.Drawing.schematic.deviceList),5)

    def test_clipboard_cancellation_discards_selected_project_data(self):
        import SignalIntegrity.App
        self.options.return_value=(True,True)
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName',return_value=self.source):
            self.app.onImportSchematicPage(0)
        self.app.Drawing.stateMachine.onEscapeKey_MultipleItemsOnClipboard(None)
        project=SignalIntegrity.App.Project
        self.assertIsNone(self.app.Drawing.pendingPageImport)
        self.assertEqual(project['Variables'].Names(),['x','channel'])
        self.assertEqual(project['Equations'].GetTextString(),'x=2')
        self.assertEqual(len(self.app.Drawing.schematic.deviceList),2)
        drawing=self.app.Drawing
        drawing.schematic.deviceList[0].selected=True
        drawing.Button1Coord=(0,0)
        drawing.stateMachine.MultipleSelections()
        drawing.DuplicateMultipleSelections()
        drawing.stateMachine.onMouseButton1_MultipleItemsOnClipboard(SimpleNamespace(x=400,y=300))
        self.assertEqual(len(drawing.schematic.deviceList),3)
        self.assertEqual(project['Variables'].Names(),['x','channel'])
        self.assertEqual(project['Equations'].GetTextString(),'x=2')

    def test_cut_selected_device_and_place_it(self):
        drawing=self.app.Drawing
        device=drawing.schematic.deviceList[0]
        reference=device['ref'].GetValue()
        device.selected=True
        drawing.Button1Coord=device.partPicture.current.origin
        drawing.stateMachine.DeviceSelected()

        self.app.CutSelectedDoer.Execute()

        self.assertEqual(drawing.stateMachine.state,'MultipleItemsOnClipboard')
        self.assertEqual(len(drawing.schematic.deviceList),1)
        self.assertEqual(drawing.devicesToDuplicate[0]['ref'].GetValue(),reference)
        self.assertEqual(drawing.devicesToDuplicate[0].partPicture.current.origin,(0,0))
        drawing.stateMachine.onMouseButton1_MultipleItemsOnClipboard(SimpleNamespace(x=400,y=300))
        self.assertEqual(len(drawing.schematic.deviceList),2)
        self.assertEqual(drawing.schematic.deviceList[-1]['ref'].GetValue(),reference)
        self.app.history.Undo()
        self.assertEqual(len(drawing.schematic.deviceList),1)
        self.app.history.Undo()
        self.assertEqual(len(drawing.schematic.deviceList),2)

    def test_cut_multiple_devices_and_wire(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Wire import Vertex,Wire

        drawing=self.app.Drawing
        for device in drawing.schematic.deviceList:
            device.selected=True
        SignalIntegrity.App.Project['Drawing.Schematic.Wires']=[
            Wire([Vertex((20,20),True),Vertex((23,20),True)])]
        drawing.Button1Coord=(0,0)
        drawing.stateMachine.MultipleSelections()
        self.app.CutSelectedDoer.Execute()

        self.assertEqual(drawing.stateMachine.state,'MultipleItemsOnClipboard')
        self.assertEqual(len(drawing.schematic.deviceList),0)
        self.assertEqual(len(SignalIntegrity.App.Project['Drawing.Schematic.Wires']),0)
        self.assertEqual(len(drawing.devicesToDuplicate),2)
        self.assertEqual(len(drawing.wiresToDuplicate),1)
        drawing.stateMachine.onMouseButton1_MultipleItemsOnClipboard(SimpleNamespace(x=400,y=300))
        self.assertEqual(len(drawing.schematic.deviceList),2)
        self.assertEqual(len(SignalIntegrity.App.Project['Drawing.Schematic.Wires']),1)

    def test_device_context_menu_cuts_selected_device(self):
        drawing=self.app.Drawing
        device=drawing.schematic.deviceList[0]
        device.selected=True
        drawing.Button1Coord=device.partPicture.current.origin
        drawing.stateMachine.DeviceSelected()
        with patch('SignalIntegrity.App.DrawingStateMachine.tk.Menu') as menuType, \
             patch.object(drawing,'tk'):
            drawing.stateMachine.onMouseButton3Release_DeviceSelected(SimpleNamespace(x_root=100,y_root=100))
        commands={call.kwargs['label']:call.kwargs['command']
                  for call in menuType.return_value.add_command.call_args_list}
        self.assertIn('Cut',commands)
        commands['Cut']()
        self.assertEqual(drawing.stateMachine.state,'MultipleItemsOnClipboard')
        self.assertEqual(len(drawing.schematic.deviceList),1)
        self.assertEqual(len(drawing.devicesToDuplicate),1)

    def clickOnText(self,source):
        drawing=self.app.Drawing
        item=next(item for item,(itemSource,device) in drawing.editableTextItems.items() if itemSource is source)
        x0,y0,x1,y1=drawing.canvas.bbox(item)
        drawing.stateMachine.onMouseButton1_Nothing(SimpleNamespace(x=(x0+x1)//2,y=(y0+y1)//2))
        return drawing.textEditor

    def editText(self,source,string):
        editor=self.clickOnText(source)
        self.assertIsNotNone(editor)
        editor[0].delete(0,tk.END)
        editor[0].insert(0,string)
        self.app.Drawing.CommitTextEdit()

    def test_click_on_system_variable_text_edits_it_in_place(self):
        import SignalIntegrity.App
        drawing=self.app.Drawing
        variable=SignalIntegrity.App.Project['Variables'].VariableByName('x')

        editor=self.clickOnText(variable)
        self.assertEqual(editor[0].get(),'2.0')
        self.assertIn('x',[child.cget('text') for child in editor[5].winfo_children()
                           if child.winfo_class() == 'TLabel'])
        drawing.CancelTextEdit()
        self.assertIsNone(drawing.textEditor)
        self.assertEqual(variable['Value'],'2')

        self.editText(variable,'5k')
        variable=SignalIntegrity.App.Project['Variables'].VariableByName('x')
        self.assertEqual(variable['Value'],'5000.0')
        self.assertIsNone(drawing.textEditor)
        self.assertIn('x 5000.0',[drawing.canvas.itemcget(item,'text').strip() for item in drawing.editableTextItems])
        self.editText(variable,'bad')
        self.assertEqual(variable['Value'],'5000.0')
        self.app.history.Undo()
        self.assertEqual(SignalIntegrity.App.Project['Variables'].VariableByName('x')['Value'],'2')

    def test_click_on_device_text_edits_properties_and_variables_in_place(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProjectFile import VariableConfiguration
        drawing=self.app.Drawing
        device=drawing.schematic.deviceList[0]
        gain=VariableConfiguration()
        gain['Name'],gain['Value']='gain','1'
        device.variablesList.append(gain)
        drawing.DrawSchematic()

        self.editText(device['r'],'75')
        device=drawing.schematic.deviceList[0]
        self.assertEqual(device['r'].GetValue(),75.0)
        self.editText(device.variablesList[0],'=x')
        self.assertEqual(drawing.schematic.deviceList[0].variablesList[0]['Value'],'=x')
        self.app.history.Undo()
        self.assertEqual(drawing.schematic.deviceList[0].variablesList[0]['Value'],'1')
        self.assertEqual(drawing.schematic.deviceList[0]['r'].GetValue(),75.0)

        picture=device.partPicture.current
        properties=SignalIntegrity.App.Project['Drawing.DrawingProperties']
        grid=drawing.DisplayGrid()
        drawing.stateMachine.onMouseButton1_Nothing(SimpleNamespace(
            x=(properties['Originx']+picture.origin[0]+(picture.innerBox[0][0]+picture.innerBox[1][0])/2)*grid,
            y=(properties['Originy']+picture.origin[1]+(picture.innerBox[0][1]+picture.innerBox[1][1])/2)*grid))
        self.assertIsNone(drawing.textEditor)
        self.assertEqual(drawing.stateMachine.state,'DeviceSelected')

    def configurationDevice(self,eye=False,current=False):
        from SignalIntegrity.App.Device import DeviceList
        part='CurrentStatisticalNoiseSource' if current else 'VoltageStatisticalNoiseSource'
        if eye:
            device=copy.deepcopy(next(device for device in DeviceList
                                      if getattr(device.configuration,'name',None)=='EyeDiagram'))
        else:
            device=copy.deepcopy(next(device for device in DeviceList if device['partname'].GetValue()==part))
        device['ref']['Value']='CFG1'
        device.partPicture.current.SetOrigin((18,18))
        if not eye:
            device.configuration['Enable']=True
            device.configuration['WhiteNoise.NoiseBandwidth']=2.e9
        self.app.Drawing.schematic.deviceList.append(device)
        self.app.Drawing.DrawSchematic()
        return device

    def test_configuration_text_is_below_device_properties(self):
        drawing=self.app.Drawing
        for options,path in (({},'WhiteNoise.NoiseBandwidth'),
                             ({'current':True},'WhiteNoise.NoiseBandwidth'),
                             ({'eye':True},'Rows')):
            with self.subTest(options=options):
                device=self.configurationDevice(**options)
                device['ref']['Visible']=True
                field=device.configuration.configurationFields[path]
                field.visible=True
                drawing.DrawSchematic()
                picture=device.partPicture.current
                positions={id(source):drawing.canvas.coords(item)[1]
                           for source,item in zip(picture.visiblePartPropertySources,
                                                  picture.visiblePartPropertyItems)}
                propertyPositions=[positions[id(prop)] for prop in device.propertiesList
                                   if id(prop) in positions]
                self.assertEqual(positions[id(device['ref'])],min(propertyPositions))
                self.assertGreater(positions[id(field)],max(propertyPositions))

    def test_configuration_visibility_inline_binding_and_undo(self):
        drawing=self.app.Drawing
        device=self.configurationDevice()
        configuration=device.configuration
        field=configuration.configurationFields['WhiteNoise.NoiseBandwidth']
        self.assertNotIn(field,[source for source,_ in drawing.editableTextItems.values()])
        field.visible=True
        drawing.DrawSchematic()
        self.app.history.Event('show configuration')
        self.assertIn(field,[source for source,_ in drawing.editableTextItems.values()])
        editor=self.clickOnText(field)
        self.assertIn(field.label,[child.cget('text') for child in editor[5].winfo_children()
                                  if child.winfo_class()=='TLabel'])
        drawing.CancelTextEdit()
        self.editText(field,'=x')
        self.assertEqual(configuration['WhiteNoise.NoiseBandwidth'],2.)
        self.assertEqual(field.reference,'x')
        self.assertTrue(any('=x' in drawing.canvas.itemcget(item,'text')
                            for item in drawing.editableTextItems))
        self.app.history.Undo()
        restored=next(d for d in drawing.schematic.deviceList if d['ref'] is not None and d['ref'].GetValue()=='CFG1')
        self.assertEqual(restored.configuration['WhiteNoise.NoiseBandwidth'],2.e9)
        self.assertTrue(restored.configuration.configurationFields[field.path].visible)

    def test_configuration_invalid_edit_stays_open_and_inactive_fields_hide(self):
        drawing=self.app.Drawing
        device=self.configurationDevice()
        field=device.configuration.configurationFields['WhiteNoise.NoiseBandwidth']
        field.visible=True
        drawing.DrawSchematic()
        editor=self.clickOnText(field)
        editor[0].delete(0,tk.END)
        editor[0].insert(0,'nonsense')
        with patch('SignalIntegrity.App.MessageBox.showerror') as error:
            drawing.CommitTextEdit()
        self.assertIs(drawing.textEditor,editor)
        self.assertEqual(device.configuration[field.path],2.e9)
        error.assert_called_once()
        drawing.CancelTextEdit()
        device.configuration['Type']='WaveformFile'
        drawing.DrawSchematic()
        self.assertNotIn(field,[source for source,_ in drawing.editableTextItems.values()])
        self.assertTrue(field.visible)
        device.configuration['Type']='WhiteNoise'
        drawing.DrawSchematic()
        self.assertIn(field,[source for source,_ in drawing.editableTextItems.values()])

    def test_configuration_dialog_checkbox_and_enum_validation(self):
        from SignalIntegrity.App.CalculationPropertiesProject import CalculationPropertyChoices,CalculationPropertyTrueFalseButton
        from SignalIntegrity.App.ConfigurationPropertiesDialog import ConfigurationPropertiesDialog
        device=self.configurationDevice()
        dialog=ConfigurationPropertiesDialog(device.configuration,self.app.Drawing)
        self.addCleanup(lambda:dialog.destroy() if dialog.winfo_exists() else None)
        self.app.root.update()
        path='WhiteNoise.NoiseBandwidth'
        self.assertIsInstance(dialog.NoiseType.control,CalculationPropertyChoices)
        self.assertIsInstance(dialog.Enable.control,CalculationPropertyTrueFalseButton)
        dialog.SelectPropertyRow(dialog.rows[path])
        dialog.showSelectedButton.invoke()
        self.assertTrue(device.configuration.configurationFields[path].visible)
        numeric=dialog.rows[path]
        numeric.nativeEntry.focus_force()
        self.app.root.update()
        numeric.BeginBinding()
        self.app.root.update()
        self.assertEqual(numeric.entry,numeric.bindingEntry)
        self.assertEqual(numeric.focus_get(),numeric.bindingEntry)
        numeric.Cancel()
        row=dialog.rows['Type']
        row.BeginBinding()
        entry=row.bindingEntry
        entry.delete(0,tk.END)
        entry.insert(0,'InvalidMode')
        row.Commit()
        self.assertEqual(device.configuration['Type'],'WhiteNoise')
        self.assertEqual(row.entry,entry)
        self.assertIn('allowed keywords',dialog.error.cget('text'))
        entry.delete(0,tk.END)
        entry.insert(0,'SpectralDensityFile')
        row.Commit()
        self.assertEqual(row.entry,row.nativeEntry)
        self.assertTrue(dialog.rows['SpectralDensityFile.FileName'].shown)
        self.assertFalse(dialog.rows[path].shown)
        self.assertTrue(device.configuration.configurationFields[path].visible)

    def test_eye_configuration_compact_controls_and_selection_actions(self):
        from SignalIntegrity.App.ConfigurationPropertiesDialog import ConfigurationPropertiesDialog
        device=self.configurationDevice(eye=True)
        dialog=ConfigurationPropertiesDialog(device.configuration,self.app.Drawing)
        try:
            self.app.root.update()
            order=dialog.GeneralFrame.pack_slaves()
            row=dialog.rows['Color']
            self.assertTrue(all(propertyRow.show is None and propertyRow.bindingButton is None
                                for propertyRow in dialog.rows.values()))
            self.assertTrue(all(propertyRow.bindingEntry is None
                                for propertyRow in dialog.rows.values()
                                if not propertyRow.field.reference))
            self.assertIn('* shown on schematic',dialog.propertyListFrame.winfo_children()[1].cget('text'))
            row.control.label.event_generate('<Button-1>')
            self.app.root.update()
            self.assertEqual(dialog.selectedRows,[row])
            self.assertEqual(row.control.label.cget('relief'),tk.SOLID)
            other=dialog.rows['Alignment.Levels']
            dialog.SelectPropertyRow(other,SimpleNamespace(state=0x0004))
            self.assertEqual(set(dialog.selectedRows),{row,other})
            with patch.object(dialog,'Notify') as notify:
                dialog.showSelectedButton.invoke()
                self.assertTrue(row.field.visible)
                self.assertTrue(other.field.visible)
                self.assertIn('*',row.control.label.cget('text'))
                dialog.contextRow=row
                dialog.SetContextVisibility(False)
                self.assertFalse(row.field.visible)
                self.assertTrue(other.field.visible)
                self.assertEqual(notify.call_count,2)
            dialog.SelectPropertyRow(row)
            row.nativeEntry.focus_force()
            self.app.root.update()
            entryString=row.field.EntryString()
            dialog.textEntrySelectedButton.invoke()
            self.assertIsNotNone(row.bindingEntry)
            self.assertEqual(row.entry,row.bindingEntry)
            self.assertEqual(row.bindingString.get(),entryString)
            self.assertFalse(row.bindingString.get().startswith('='))
            self.app.root.update()
            self.assertEqual(row.focus_get(),row.bindingEntry)
            self.assertEqual(dialog.GeneralFrame.pack_slaves(),order)
            row.Cancel()
            self.assertEqual(dialog.GeneralFrame.pack_slaves(),order)
            row.control.label.event_generate('<Button-1>')
            self.app.root.update()
            with patch.object(dialog.propertyMenu,'tk_popup'):
                dialog.ShowPropertyMenu(SimpleNamespace(x_root=0,y_root=0),row)
            dialog.BeginContextTextEntry()
            self.assertEqual(row.entry,row.bindingEntry)
            self.assertEqual(row.bindingString.get(),entryString)
            dialog.SaveToPreferencesButton.focus_force()
            self.app.root.update()
            self.assertEqual(dialog.GeneralFrame.pack_slaves(),order)
        finally:
            dialog.destroy()

    def test_eye_configuration_mode_changes_restore_rows_in_original_positions(self):
        from SignalIntegrity.App.ConfigurationPropertiesDialog import ConfigurationPropertiesDialog
        device=self.configurationDevice(eye=True)
        configuration=device.configuration
        configuration['Measure.Measure']=True
        configuration['Measure.WaveformType']='W'
        configuration['Measure.RxTx']='Tx'
        configuration['Measure.TxInputPowerAvailable']=True
        dialog=ConfigurationPropertiesDialog(configuration,self.app.Drawing)
        try:
            self.app.root.update()
            order=dialog.MeasurementsFrame.pack_slaves()
            dialog.RxTx.control.Set('Rx')
            self.assertFalse(dialog.TxInputPowerW.shown)
            dialog.RxTx.control.Set('Tx')
            self.assertTrue(dialog.TxInputPowerW.shown)
            self.assertEqual(dialog.MeasurementsFrame.pack_slaves(),order)
        finally:
            dialog.destroy()

    def test_configuration_dialogs_use_compact_controls_and_preserve_binding(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ConfigurationPropertiesDialog import ConfigurationPropertiesDialog
        from SignalIntegrity.App.ProjectFile import VariableConfiguration
        for name,value in [('enabled','False'),('noise_model','WhiteNoise'),('eye_mode','ISI'),('paint','#112233')]:
            variable=VariableConfiguration()
            variable['Name'],variable['Value'],variable['Type']=name,value,'string'
            SignalIntegrity.App.Project['Variables.Items'].append(variable)
        for options in ({},{'current':True},{'eye':True}):
            with self.subTest(options=options):
                device=self.configurationDevice(**options)
                dialog=ConfigurationPropertiesDialog(device.configuration,self.app.Drawing)
                try:
                    self.app.root.update()
                    self.assertIsInstance(dialog.GeneralFrame,tk.LabelFrame)
                    self.assertTrue(dialog.compactPropertyControls)
                    self.assertTrue(all(propertyRow.show is None and
                                        propertyRow.bindingButton is None
                                        for propertyRow in dialog.rows.values()))
                    self.assertTrue(all(propertyRow.bindingEntry is None
                                        for propertyRow in dialog.rows.values()
                                        if not propertyRow.field.reference))
                    if options.get('eye'):
                        self.assertEqual(dialog.GeneralFrame.master,dialog.LeftFrame)
                        self.assertEqual(dialog.MeasurementsFrame.master,dialog.RightFrame)
                        choices=[('Invert','enabled','True'),('Mode','eye_mode','JitterNoise'),('Color','paint','red')]
                        with patch('SignalIntegrity.App.CalculationPropertiesProject.colorchooser.askcolor',
                                   return_value=((51,102,153),'#336699')) as picker:
                            dialog.Color.nativeEntry.invoke()
                        picker.assert_called_once()
                        self.assertEqual(device.configuration['Color'],'#336699')
                    else:
                        choices=[('Enable','enabled','True'),('Type','noise_model','WhiteNoise')]
                        dialog.Enable.nativeEntry.invoke()
                        self.assertFalse(device.configuration['Enable'])
                        dialog.Enable.nativeEntry.invoke()
                        self.assertTrue(device.configuration['Enable'])
                    for path,name,literal in choices:
                        row=dialog.rows[path]
                        self.assertEqual(row.entry,row.nativeEntry)
                        row.BeginBinding()
                        row.bindingString.set('='+name)
                        row.Commit()
                        self.assertEqual(row.field.reference,name)
                        self.assertEqual(row.bindingString.get(),'='+name)
                        self.assertEqual(row.entry,row.bindingEntry)
                        self.assertFalse(row.nativeEntry.winfo_manager())
                        row.bindingString.set(literal)
                        row.Commit()
                        self.assertFalse(row.field.reference)
                        self.assertEqual(row.entry,row.nativeEntry)
                        self.assertEqual(row.nativeEntry.winfo_manager(),'pack')
                finally:
                    dialog.destroy()

    def test_property_help_uses_fixed_height_dialog_footer_without_tooltip(self):
        from SignalIntegrity.App.ConfigurationPropertiesDialog import ConfigurationPropertiesDialog
        for options in ({},{'current':True},{'eye':True}):
            with self.subTest(options=options):
                device=self.configurationDevice(**options)
                dialog=ConfigurationPropertiesDialog(device.configuration,self.app.Drawing)
                try:
                    self.app.root.update()
                    row=dialog.RecoverClock if options.get('eye') else dialog.Enable
                    button=row.nativeEntry
                    initialHelpHeight=dialog.help.winfo_height()
                    initialDialogHeight=dialog.winfo_height()
                    initialStatusText=self.app.statusbar.label.cget('text')
                    def tooltipCount(widget):
                        return (int(isinstance(widget,tk.Toplevel))+
                                sum(tooltipCount(child) for child in widget.winfo_children()))
                    initialTooltipCount=tooltipCount(self.app.root)
                    x,y=button.winfo_width()//2,button.winfo_height()//2
                    initial=device.configuration[row.projectPath]
                    button.event_generate('<Enter>',x=x,y=y)
                    self.app.root.update()
                    self.assertIn(row.field.path,dialog.help.cget('text'))
                    self.assertEqual(dialog.help.winfo_height(),initialHelpHeight)
                    self.assertEqual(dialog.winfo_height(),initialDialogHeight)
                    self.assertEqual(self.app.statusbar.label.cget('text'),initialStatusText)
                    self.assertEqual(tooltipCount(self.app.root),initialTooltipCount)
                    if options.get('eye'):
                        longest=dialog.rows['UpsampleMethod']
                        longest.control.label.event_generate('<Enter>')
                        self.app.root.update()
                        measure=tk.Label(dialog,text=dialog.help.cget('text'),anchor='w',
                                         justify=tk.LEFT,
                                         wraplength=int(dialog.help.cget('wraplength')),
                                         font=dialog.help.cget('font'))
                        self.assertGreaterEqual(dialog.help.winfo_height(),measure.winfo_reqheight())
                        self.assertEqual(dialog.winfo_height(),initialDialogHeight)
                        measure.destroy()
                    other=next(candidate for candidate in dialog.rows.values()
                               if candidate is not row and candidate.shown)
                    other.control.label.event_generate('<Enter>')
                    self.app.root.update()
                    self.assertIn(other.field.path,dialog.help.cget('text'))
                    self.assertEqual(dialog.help.winfo_height(),initialHelpHeight)
                    self.assertEqual(dialog.winfo_height(),initialDialogHeight)
                    self.assertEqual(self.app.statusbar.label.cget('text'),initialStatusText)
                    self.assertEqual(tooltipCount(self.app.root),initialTooltipCount)
                    for expected in (not initial,initial):
                        button.invoke()
                        self.app.root.update()
                        self.assertEqual(device.configuration[row.projectPath],expected)
                        self.assertEqual(button.cget('text'),str(expected))
                finally:
                    dialog.destroy()

    def test_configuration_dialog_read_only_disables_native_and_visibility_controls(self):
        from SignalIntegrity.App.ConfigurationPropertiesDialog import ConfigurationPropertiesDialog
        device=self.configurationDevice(eye=True)
        with patch.object(self.app,'ReadOnly',return_value=True):
            dialog=ConfigurationPropertiesDialog(device.configuration,self.app.Drawing)
        try:
            row=dialog.rows['Color']
            value=device.configuration['Color']
            self.assertEqual(row.nativeEntry.cget('state'),'disabled')
            self.assertIsNone(row.show)
            self.assertIsNone(row.bindingButton)
            dialog.SelectPropertyRow(row)
            self.assertEqual(dialog.showSelectedButton.cget('state'),'disabled')
            self.assertEqual(dialog.hideSelectedButton.cget('state'),'disabled')
            self.assertEqual(dialog.textEntrySelectedButton.cget('state'),'disabled')
            dialog.SetSelectedVisibility(True)
            self.assertFalse(row.field.visible)
            self.assertFalse(row.field.reference)
            self.assertEqual(device.configuration['Color'],value)
        finally:
            dialog.destroy()

    def test_bound_file_in_grouped_dialog_can_browse_without_editing_system_variable(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ConfigurationPropertiesDialog import ConfigurationPropertiesDialog
        device=self.configurationDevice()
        device.configuration['Type']='SpectralDensityFile'
        device.configuration['SpectralDensityFile.FileName']='=channel'
        dialog=ConfigurationPropertiesDialog(device.configuration,self.app.Drawing)
        try:
            row=dialog.rows['SpectralDensityFile.FileName']
            self.assertEqual(row.entry,row.bindingEntry)
            with patch('SignalIntegrity.App.FilePicker.AskOpenFileName',return_value=None):
                row.browseButton.invoke()
            self.assertEqual(row.field.reference,'channel')
            with patch('SignalIntegrity.App.FilePicker.AskOpenFileName',
                       return_value=str(self.targetDir/'noise.csv')) as picker:
                row.browseButton.invoke()
            self.assertEqual(picker.call_args.kwargs['initialdir'],str(self.targetDir))
            self.assertFalse(row.field.reference)
            self.assertEqual(row.field.Value(),'noise.csv')
            self.assertEqual(row.entry,row.nativeEntry)
            self.assertEqual(SignalIntegrity.App.Project['Variables'].VariableByName('channel')['Value'],'shared.s2p')
        finally:
            dialog.destroy()

    def test_configuration_spectral_file_browse_cancellation_and_reference_replacement(self):
        import SignalIntegrity.App
        drawing=self.app.Drawing
        device=self.configurationDevice()
        configuration=device.configuration
        configuration['Type']='SpectralDensityFile'
        configuration['SpectralDensityFile.FileName']='=channel'
        field=configuration.configurationFields['SpectralDensityFile.FileName']
        field.visible=True
        drawing.DrawSchematic()
        editor=self.clickOnText(field)
        browse=[child for child in editor[5].winfo_children() if hasattr(child,'toolbarElement')]
        self.assertTrue(browse)
        browse[0].focus_force()
        self.app.root.update()
        self.assertIs(drawing.textEditor,editor)
        with patch('SignalIntegrity.App.FilePicker.AskOpenFileName',return_value=None):
            drawing.BrowseTextEditFile()
        self.assertIs(drawing.textEditor,editor)
        self.assertEqual(field.reference,'channel')
        chosen=str(self.targetDir/'noise.csv')
        with patch('SignalIntegrity.App.FilePicker.AskOpenFileName',return_value=chosen) as picker:
            drawing.BrowseTextEditFile()
        self.assertEqual(picker.call_args.kwargs['initialdir'],str(self.targetDir))
        self.assertFalse(field.reference)
        self.assertEqual(configuration['SpectralDensityFile.FileName'],'noise.csv')
        self.assertEqual(SignalIntegrity.App.Project['Variables'].VariableByName('channel')['Value'],'shared.s2p')

    def test_configuration_computed_fields_and_read_only_project(self):
        drawing=self.app.Drawing
        device=self.configurationDevice(eye=True)
        device.configuration['Mode']='JitterNoise'
        field=device.configuration.configurationFields['JitterNoise.TotalNoise']
        field.visible=True
        drawing.DrawSchematic()
        self.assertNotIn(field,[source for source,_ in drawing.editableTextItems.values()])
        self.assertIn(field,device.partPicture.current.visiblePartPropertySources)
        editable=device.configuration.configurationFields['JitterNoise.Noise']
        editable.visible=True
        drawing.DrawSchematic()
        with patch.object(self.app,'ReadOnly',return_value=True):
            self.clickOnText(editable)
        self.assertIsNone(drawing.textEditor)

    def test_import_preserves_bound_probe_and_configuration_file_reference(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Device import DeviceOutput
        from SignalIntegrity.App.ProjectFile import VariableConfiguration
        probe=DeviceOutput()
        probe['ref']['Value']='VO1'
        self.app.Drawing.schematic.deviceList.append(copy.deepcopy(probe))
        noise=self.configurationDevice()
        self.app.Drawing.schematic.deviceList.remove(noise)
        noise.configuration['Type']='Crosstalk'
        noise.configuration['Crosstalk.ProbeName']='=source_probe'
        noise.configuration['SpectralDensityFile.FileName']='=source_file'
        self.app.RebasePageFilePaths(noise.configuration,str(self.sourceDir),str(self.targetDir))
        variables=[]
        for name,value in [('source_probe','VO1'),('source_file','noise.csv')]:
            variable=VariableConfiguration()
            variable['Name'],variable['Type'],variable['Value']=name,'string',value
            variables.append(variable)
        self.assertTrue(self.app.ApplyPageImport([probe,noise],variables,''))
        self.assertNotEqual(probe['ref'].GetValue(),'VO1')
        self.assertEqual(noise.configuration['Crosstalk.ProbeName'],probe['ref'].GetValue())
        self.assertEqual(noise.configuration.configurationFields['Crosstalk.ProbeName'].reference,'source_probe')
        self.assertEqual(noise.configuration.configurationFields['SpectralDensityFile.FileName'].reference,'source_file')
        self.assertEqual(SignalIntegrity.App.Project['Variables'].VariableByName('source_probe')['Value'],
                         probe['ref'].GetValue())

    def test_missing_selector_binding_still_draws_and_dialog_remains_usable(self):
        from SignalIntegrity.App.ConfigurationPropertiesDialog import ConfigurationPropertiesDialog
        device=self.configurationDevice()
        device.configuration['Type']='=missing_noise_model'
        self.app.Drawing.DrawSchematic()
        self.assertTrue(any(text.startswith('Invalid:') for text in
                            device.partPicture.current.visiblePartPropertyList))
        dialog=ConfigurationPropertiesDialog(device.configuration,self.app.Drawing)
        self.addCleanup(lambda:dialog.destroy() if dialog.winfo_exists() else None)
        self.app.root.update()
        row=dialog.rows['Type']
        self.assertEqual(row.bindingString.get(),'=missing_noise_model')
        self.assertIn('missing_noise_model',dialog.error.cget('text'))
        row.bindingString.set('WhiteNoise')
        row.Commit()
        self.assertEqual(device.configuration['Type'],'WhiteNoise')

    def test_variable_rename_preserves_dormant_configuration_binding(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.Device import DeviceList
        from SignalIntegrity.App.VariablesDialog import VariablePropertyDialog
        device=copy.deepcopy(next(device for device in DeviceList
                                 if device['partname'].GetValue()=='CurrentStatisticalNoiseSource'))
        device.configuration['ShotNoise.MeanCurrent']='=x'
        device.configuration['ShotNoise.CurrentSource']='TimeVarying'
        self.app.Drawing.schematic.deviceList.append(device)
        SignalIntegrity.App.Project['Variables'].VariableByName('x')['Name']='renamed_x'
        dialog=SimpleNamespace(add=False,project={'Name':'renamed_x'},SavedName='x',top=self.app)
        VariablePropertyDialog.onEnteredName(dialog,None)
        field=device.configuration.configurationFields['ShotNoise.MeanCurrent']
        self.assertEqual(field.reference,'renamed_x')
        device.configuration['ShotNoise.CurrentSource']='Mean'
        self.app.Drawing.DrawSchematic()
        self.assertEqual(device.configuration['ShotNoise.MeanCurrent'],2.)

    def test_configuration_context_refreshes_after_nested_project_restore(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProjectFile import ProjectFile
        from SignalIntegrity.App.SignalIntegrityAppHeadless import ProjectStack
        device=self.configurationDevice(eye=True)
        device.configuration['Rows']='=x'
        original=SignalIntegrity.App.Project
        stack=ProjectStack()
        level=stack.Push()
        SignalIntegrity.App.Project=ProjectFile()
        stack.Pull(level)
        SignalIntegrity.App.Project['Variables'].VariableByName('x')['Value']='64'
        self.assertEqual(device.configuration['Rows'],2)
        self.app.Drawing.schematic.CircuitDevices()
        self.assertEqual(device.configuration['Rows'],64)
        self.assertEqual(original['Variables'].VariableByName('x')['Value'],'2')

    def test_gui_simulation_reports_specific_configuration_errors(self):
        from SignalIntegrity.App.ConfigurationProperty import ConfigurationError
        with patch.object(self.app.SimulateNetworkAnalyzerModelDoer,'active',False), \
             patch.object(self.app.simulator,'Simulate',side_effect=ConfigurationError('VN1: missing =noise')), \
             patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.showerror') as error:
            self.app.onSimulate()
        self.assertIn('VN1: missing =noise',error.call_args.args)

    def test_waveform_project_name_is_text_in_both_editors(self):
        from SignalIntegrity.App.Device import DeviceFromProject,DeviceList
        from SignalIntegrity.App.DeviceProperties import DeviceProperty
        from SignalIntegrity.App.ProjectFile import ProjectFile
        from SignalIntegrity.App.ProjectFileBase import ProjectFileBase

        device=copy.deepcopy(next(device for device in DeviceList
                                  if device['wffile'] is not None
                                  and device['wfprojname'] is not None))
        device['wffile']['Value']='child.si'
        name=device['wfprojname']
        name['Value']='VO1'
        name['Visible']=True
        name['Hidden']=False
        device.partPicture.current.SetOrigin((24,15))
        drawing=self.app.Drawing
        drawing.schematic.deviceList.append(device)
        drawing.DrawSchematic()

        frame=tk.Frame(self.app.root)
        parent=SimpleNamespace(device=device,UpdatePicture=lambda:None)
        try:
            row=DeviceProperty(frame,parent,name)
            fileRow=DeviceProperty(frame,parent,device['wffile'])
            self.assertFalse(hasattr(row,'propertyFileBrowseButton'))
            self.assertTrue(hasattr(fileRow,'propertyFileBrowseButton'))
            row.propertyString.set('VO2')
            row.onUntouched(None)
            self.assertEqual(name.GetValue(),'VO2')

            drawing.DrawSchematic()
            editor=self.clickOnText(name)
            self.assertEqual(editor[0].get(),'VO2')
            self.assertFalse([child for child in editor[5].winfo_children()
                              if hasattr(child,'toolbarElement')])
            editor[0].delete(0,tk.END)
            editor[0].insert(0,'VO1')
            drawing.CommitTextEdit()
            self.assertEqual(name.GetValue(),'VO1')

            project=ProjectFile()
            project.WritePageDevices(project.PageDrawings()[0],[device])
            filename=str(self.targetDir/'waveform-name.si')
            ProjectFileBase.Write(project,filename)
            saved=ProjectFile().Read(filename)['Drawing.Schematic.Devices'][0]
            restored=DeviceFromProject(saved).result
            self.assertEqual(restored['wfprojname']['Type'],'string')
            self.assertEqual(restored['wfprojname'].GetValue(),'VO1')
            self.assertEqual(restored['wffile'].GetValue(),'child.si')
        finally:
            frame.destroy()

    def test_file_text_editor_browses_for_the_file(self):
        import SignalIntegrity.App
        drawing=self.app.Drawing
        variables=SignalIntegrity.App.Project['Variables']
        editor=self.clickOnText(variables.VariableByName('x'))
        self.assertFalse([child for child in editor[5].winfo_children() if hasattr(child,'toolbarElement')])
        drawing.CancelTextEdit()

        editor=self.clickOnText(variables.VariableByName('channel'))
        browse=next(child for child in editor[5].winfo_children() if hasattr(child,'toolbarElement'))
        chosen=str(self.targetDir/'chosen.s2p')
        with patch('SignalIntegrity.App.VariablesDialog.AskOpenFileName',return_value=None) as ask:
            browse.invoke()
        self.assertEqual(ask.call_args.kwargs['filetypes'][0],('s-parameters',('.s2p','.S2P')))
        self.assertIs(drawing.textEditor,editor)
        with patch('SignalIntegrity.App.VariablesDialog.AskOpenFileName',return_value=chosen):
            browse.invoke()
        self.assertIsNone(drawing.textEditor)
        from SignalIntegrity.App.Files import FileParts
        self.assertEqual(variables.VariableByName('channel')['Value'],FileParts(chosen).FullFilePathExtension())

    def test_file_browse_starts_in_current_file_directory(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.VariablesDialog import AskVariableFileName,VariablesDialog
        project=SignalIntegrity.App.Project
        path=self.targetDir/'data'/'channel.s2p'
        path.parent.mkdir()
        channel=project['Variables'].VariableByName('channel')
        channel['Value']=str(path)
        drawing=self.app.Drawing
        drawing.DrawSchematic()
        editor=self.clickOnText(channel)
        browse=next(child for child in editor[5].winfo_children() if hasattr(child,'toolbarElement'))
        with patch('SignalIntegrity.App.VariablesDialog.AskOpenFileName',return_value=None) as ask:
            browse.invoke()
        self.assertEqual(os.path.normcase(ask.call_args.kwargs['initialdir']),os.path.normcase(str(path.parent)))
        self.assertEqual(ask.call_args.kwargs['initialfile'],'channel.s2p')
        drawing.CancelTextEdit()

        device=drawing.schematic.deviceList[0]
        from SignalIntegrity.App.ProjectFile import VariableConfiguration
        variable=VariableConfiguration()
        variable['Name'],variable['Type'],variable['Value']='datafile','file','=channel'
        device.variablesList.append(variable)
        drawing.DrawSchematic()
        editor=self.clickOnText(variable)
        browse=next(child for child in editor[5].winfo_children() if hasattr(child,'toolbarElement'))
        with patch('SignalIntegrity.App.VariablesDialog.AskOpenFileName',return_value=None) as ask:
            browse.invoke()
        self.assertEqual(os.path.normcase(ask.call_args.kwargs['initialdir']),os.path.normcase(str(path.parent)))
        self.assertEqual(ask.call_args.kwargs['initialfile'],'channel.s2p')
        self.assertEqual(ask.call_args.kwargs['filetypes'][0],('s-parameters',('.s2p','.S2P')))
        self.assertEqual(editor[0].get(),'=channel')
        drawing.CancelTextEdit()

        dialog=VariablesDialog(self.app,project=device.variablesList,top=self.app)
        try:
            with patch('SignalIntegrity.App.VariablesDialog.AskOpenFileName',return_value=None) as ask:
                dialog.onFileBrowse(0)
            self.assertEqual(os.path.normcase(ask.call_args.kwargs['initialdir']),os.path.normcase(str(path.parent)))
        finally:
            dialog.destroy()
        os.chdir(str(self.sourceDir))
        with patch('SignalIntegrity.App.VariablesDialog.AskOpenFileName',return_value=None) as ask:
            AskVariableFileName(os.path.join('data','channel.s2p'),
                                SimpleNamespace(AbsoluteFilePath=lambda: str(self.targetDir)),self.app)
        self.assertEqual(os.path.normcase(ask.call_args.kwargs['initialdir']),os.path.normcase(str(path.parent)))
        for value in ('','=missing'):
            with patch('SignalIntegrity.App.VariablesDialog.AskOpenFileName',return_value=None) as ask:
                AskVariableFileName(value,SimpleNamespace(AbsoluteFilePath=lambda: str(self.targetDir)),self.app)
            self.assertEqual(os.path.normcase(ask.call_args.kwargs['initialdir']),os.path.normcase(str(self.targetDir)))
            self.assertEqual(ask.call_args.kwargs['initialfile'],'')

    def test_edited_output_variable_is_overwritten_by_the_equations(self):
        import SignalIntegrity.App
        variable=SignalIntegrity.App.Project['Variables'].VariableByName('x')
        variable['ReadOnly']=True
        self.app.Drawing.DrawSchematic()
        self.editText(variable,'5k')
        self.assertEqual(SignalIntegrity.App.Project['Variables'].VariableByName('x')['Value'],'2')

    def test_variables_dialog_updates_equations_and_schematic_on_value_changes(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProjectFile import VariableConfiguration
        from SignalIntegrity.App.VariablesDialog import VariablesDialog
        project=SignalIntegrity.App.Project
        output=VariableConfiguration()
        output['Name'],output['Value'],output['ReadOnly']='result','0',True
        project['Variables.Items'].append(output)
        project['Equations'].PutTextString('result=x*2')
        self.app.Drawing.DrawSchematic()
        dialog=VariablesDialog(self.app)
        try:
            self.assertTrue(dialog.SetVariableFromString(0,'5'))
            self.assertEqual(float(output['Value']),10)
            self.assertEqual(dialog.tree.item('2','values')[2],output.EntryString())
            text=[self.app.Drawing.canvas.itemcget(item,'text')
                  for item in self.app.Drawing.editableTextItems]
            self.assertTrue(any(value.startswith('result 10') for value in text))
            self.assertTrue(dialog.SetVariableFromString(2,'99'))
            self.assertEqual(float(output['Value']),10)
            self.assertEqual(dialog.tree.item('2','values')[2],output.EntryString())
            project['Variables.Items'][0]['Value']='7'
            dialog.AddVariable(project['Variables.Items'][0],False)
            self.assertEqual(float(output['Value']),14)
            self.assertEqual(dialog.tree.item('2','values')[2],output.EntryString())
            project['Equations'].PutTextString('result=len(channel)')
            with patch('SignalIntegrity.App.VariablesDialog.AskVariableFileName',return_value='new.s2p'):
                dialog.onFileBrowse(1)
            self.assertEqual(float(output['Value']),7)
            self.assertEqual(dialog.tree.item('2','values')[2],output.EntryString())
        finally:
            dialog.destroy()

    def test_text_is_not_editable_in_a_read_only_project(self):
        import SignalIntegrity.App
        variable=SignalIntegrity.App.Project['Variables'].VariableByName('x')
        with patch.object(self.app,'ReadOnly',return_value=True):
            self.assertIsNone(self.clickOnText(variable))

    def test_duplicate_variable_aborts_before_page_or_script_changes(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProjectFile import ProjectFile
        from SignalIntegrity.App.ProjectFileBase import ProjectFileBase
        source=ProjectFile().Read(self.source)
        source['Variables.Items'][0]['Name']='x'
        ProjectFileBase.Write(source,self.source)
        self.options.return_value=(True,True)
        project=SignalIntegrity.App.Project
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.showerror') as error:
            self.addPage()
        error.assert_called_once()
        self.assertIn('x',error.call_args.args[1])
        self.assertEqual(project.PageNames(),['Main'])
        self.assertEqual(project['Variables'].Names(),['x','channel'])
        self.assertEqual(project['Equations'].GetTextString(),'x=2')
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.showerror') as error, \
             patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName',return_value=self.source):
            self.app.onImportSchematicPage(0)
        error.assert_called_once()
        self.assertNotEqual(self.app.Drawing.stateMachine.state,'MultipleItemsOnClipboard')

    def test_project_options_cancel_and_independent_choices(self):
        import SignalIntegrity.App
        project=SignalIntegrity.App.Project
        self.options.return_value=None
        self.addPage()
        self.assertEqual(project.PageNames(),['Main'])
        self.options.return_value=(False,True)
        self.addPage()
        self.assertEqual(project['Variables'].Names(),['x','channel'])
        self.assertEqual(project['Equations'].GetTextString(),'x=2\nnewvar=3')

    def test_import_only_variables_does_not_append_equations(self):
        import SignalIntegrity.App
        self.options.return_value=(True,False)
        self.addPage()
        project=SignalIntegrity.App.Project
        self.assertEqual(project['Variables'].Names(),['x','channel','newvar','sourcefile'])
        self.assertEqual(project['Equations'].GetTextString(),'x=2')

    def test_duplicate_added_before_placement_aborts_without_partial_import(self):
        import SignalIntegrity.App
        from SignalIntegrity.App.ProjectFile import VariableConfiguration
        self.options.return_value=(True,True)
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName',return_value=self.source):
            self.app.onImportSchematicPage(0)
        project=SignalIntegrity.App.Project
        variable=VariableConfiguration()
        variable['Name']='newvar'
        variable['Value']='1'
        project['Variables.Items']=project['Variables.Items']+[variable]
        with patch('SignalIntegrity.App.SignalIntegrityApp.messagebox.showerror') as error:
            self.app.Drawing.stateMachine.onMouseButton1_MultipleItemsOnClipboard(SimpleNamespace(x=400,y=300))
        error.assert_called_once()
        self.assertEqual(project['Variables'].Names(),['x','channel','newvar'])
        self.assertEqual(project['Equations'].GetTextString(),'x=2')
        self.assertEqual(len(self.app.Drawing.schematic.deviceList),2)
        self.assertIsNone(self.app.Drawing.pendingPageImport)
        self.assertNotEqual(self.app.Drawing.stateMachine.state,'MultipleItemsOnClipboard')

    def test_import_options_follow_clipboard_when_switching_pages(self):
        import SignalIntegrity.App
        self.addPage()
        self.options.return_value=(True,True)
        with patch('SignalIntegrity.App.SignalIntegrityApp.AskOpenFileName',return_value=self.source):
            self.app.onImportSchematicPage(0)
        self.app.ShowSchematicPage(1)
        project=SignalIntegrity.App.Project
        self.assertEqual(self.app.Drawing.stateMachine.state,'MultipleItemsOnClipboard')
        self.assertEqual(project['Variables'].Names(),['x','channel'])
        self.app.Drawing.stateMachine.onMouseButton1_MultipleItemsOnClipboard(SimpleNamespace(x=400,y=300))
        self.assertEqual(project['Variables'].Names(),['x','channel','newvar','sourcefile'])
        self.assertEqual(project['Equations'].GetTextString(),'x=2\nnewvar=3')
        self.assertEqual(len(self.app.Drawing.schematic.deviceList),6)

    def test_undo_restores_empty_variables_and_equations(self):
        import SignalIntegrity.App
        project=SignalIntegrity.App.Project
        project['Variables.Items']=[]
        project['Equations'].PutTextString('')
        self.app.history.Event('clear settings')
        self.options.return_value=(True,True)
        self.addPage()
        self.app.history.Undo()
        self.assertEqual(project['Variables'].Names(),[])
        self.assertEqual(project['Equations'].GetTextString(),'')
        self.app.history.Redo()
        self.assertEqual(project['Variables'].Names(),['newvar','sourcefile'])
        self.assertEqual(project['Equations'].GetTextString(),'newvar=3')

    def test_import_options_dialog_checkboxes_and_cancel(self):
        from tkinter import ttk
        from SignalIntegrity.App.SignalIntegrityApp import PageImportOptionsDialog

        def findDialog():
            return next(child for child in self.app.root.winfo_children()
                        if isinstance(child,PageImportOptionsDialog))

        def selectBoth():
            dialog=findDialog()
            self.assertFalse(dialog.importVariables.get())
            self.assertFalse(dialog.importEquations.get())
            checkboxes=[child for frame in dialog.winfo_children() for child in frame.winfo_children()
                        if isinstance(child,ttk.Checkbutton)]
            self.assertEqual(len(checkboxes),2)
            for checkbox in checkboxes:
                checkbox.invoke()
            dialog.ok()

        self.app.root.after(50,selectBoth)
        result=PageImportOptionsDialog(self.app.root,title='Import Page').result
        self.assertEqual(result,(True,True))
        self.app.root.after(50,lambda:findDialog().cancel())
        self.assertIsNone(PageImportOptionsDialog(self.app.root,title='Import Page').result)

