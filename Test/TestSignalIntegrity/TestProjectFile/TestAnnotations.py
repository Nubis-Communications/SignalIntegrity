"""Non-GUI tests for page-local schematic annotation persistence."""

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

import base64
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import Mock,patch

import SignalIntegrity.App
from SignalIntegrity.App.PreferencesFile import PreferencesFile
from SignalIntegrity.App.ProjectFile import (
    AnnotationConfiguration, ProjectFile, SchematicConfiguration,
    SchematicPageConfiguration,
)


class TestAnnotations(unittest.TestCase):
    def setUp(self):
        preferences=patch.object(SignalIntegrity.App,'Preferences',PreferencesFile(),
                                 create=True)
        preferences.start()
        self.addCleanup(preferences.stop)

    def test_selection_is_transient(self):
        annotation=AnnotationConfiguration()
        annotation['Selected']=True
        xml='\n'.join(annotation.OutputXML(''))
        self.assertNotIn('Selected',xml)
        restored=AnnotationConfiguration().InitFromXML(ET.fromstring(xml))
        self.assertFalse(restored['Selected'])

    def test_external_canvas_skips_images_without_a_tk_canvas(self):
        from SignalIntegrity.App.Drawing import Drawing
        project=ProjectFile()
        annotation=AnnotationConfiguration()
        annotation['Kind']='image'
        annotation['Data']='not image data'
        project['Drawing.Schematic.Annotations']=[annotation]
        drawing=Drawing.__new__(Drawing)
        drawing.parent=Mock()
        drawing.parent.ReadOnly.return_value=False
        drawing.schematic=Mock()
        drawing.schematic.deviceList=[]
        drawing.schematic.DevicePinConnectedList.return_value=[]
        drawing.schematic.CircuitDevices.return_value=[]
        drawing.schematic.DotList.return_value=[]
        canvas=Mock(displayScale=1.0,textSpacing=12)
        with patch.object(SignalIntegrity.App,'Project',project), \
             patch('SignalIntegrity.App.SchematicAnnotation.DecodeImage') as decode:
            self.assertIs(drawing.DrawSchematic(canvas,evaluateEquations=False),canvas)
        decode.assert_not_called()

    def test_exact_text_round_trip(self):
        for text in ('', ' \t\r\n ', '\n\nUnicode: α 日本語 🙂\r\n'
                     '<tag a="quoted"> & \'single\' </tag>\r'
                     'literal &#10; and ]]> \t\n\n'):
            with self.subTest(text=text):
                project=ProjectFile()
                annotation=AnnotationConfiguration()
                annotation['Kind']='text'
                annotation['Text']=text
                annotation['FontFamily']='Font & <Family>'
                annotation['FontSize']=17.5
                annotation['FontBold']=True
                annotation['FontItalic']=True
                annotation['Color']='#123abc'
                project['Drawing.Schematic.Annotations']=[annotation]
                lines=project.LinesToWrite()
                restored=ProjectFile().FromText(lines)
                result=restored['Drawing.Schematic.Annotations'][0]
                for name in ('Kind','Text','FontFamily','FontSize','FontBold',
                             'FontItalic','Color','Data'):
                    self.assertEqual(result[name],annotation[name])
                self.assertEqual(restored.LinesToWrite(),lines)

    def test_image_data_and_grid_geometry_round_trip(self):
        data=bytes(range(256))
        annotation=AnnotationConfiguration()
        annotation['Data']=base64.b64encode(data).decode('ascii')
        annotation['Coord']=(-3,7)
        annotation['Width']=10.25
        annotation['Height']=2.5
        project=ProjectFile()
        project['Drawing.Schematic.Annotations']=[annotation]
        restored=ProjectFile().FromText(project.LinesToWrite())
        result=restored['Drawing.Schematic.Annotations'][0]
        self.assertEqual(base64.b64decode(result['Data']),data)
        self.assertEqual(result['Kind'],'image')
        self.assertEqual(result['Coord'],(-3,7))
        self.assertEqual(result['Width'],10.25)
        self.assertEqual(result['Height'],2.5)
        self.assertEqual(result['Text'],'')

    def test_empty_legacy_schematic_serialization_is_unchanged(self):
        schematic=SchematicConfiguration()
        self.assertEqual(schematic['Annotations'],[])
        self.assertEqual(schematic.OutputXML(''),['<Schematic>','</Schematic>'])
        project=ProjectFile()
        lines=project.LinesToWrite()
        self.assertNotIn('Annotations',''.join(lines))
        restored=ProjectFile().FromText(lines)
        self.assertEqual(restored['Drawing.Schematic.Annotations'],[])
        self.assertEqual(restored.LinesToWrite(),lines)

    def test_annotations_are_independent_and_page_local(self):
        project=ProjectFile()
        project['Pages']=[SchematicPageConfiguration(),SchematicPageConfiguration()]
        for index,drawing in enumerate(project.PageDrawings()):
            annotation=AnnotationConfiguration()
            annotation['Text']='page '+str(index)
            drawing['Schematic.Annotations'].append(annotation)
        project.activePage=1
        self.assertEqual(project['Drawing.Schematic.Annotations'][0]['Text'],'page 1')
        restored=ProjectFile().FromText(project.LinesToWrite())
        for index,drawing in enumerate(restored.PageDrawings()):
            self.assertEqual(len(drawing['Schematic.Annotations']),1)
            self.assertEqual(drawing['Schematic.Annotations'][0]['Text'],
                             'page '+str(index))
        restored.activePage=2
        restored['Drawing.Schematic.Annotations'][0]['Text']='changed'
        self.assertEqual(restored.PageDrawings()[1]['Schematic.Annotations'][0]['Text'],
                         'page 1')
        self.assertEqual(project.PageDrawings()[2]['Schematic.Annotations'][0]['Text'],
                         'page 2')
        self.assertEqual(SchematicConfiguration()['Annotations'],[])
        self.assertEqual(ProjectFile()['Drawing.Schematic.Annotations'],[])

    def test_from_text_resets_annotations_when_project_has_none(self):
        project=ProjectFile()
        project['Drawing.Schematic.Annotations']=[AnnotationConfiguration()]
        project['Pages']=[SchematicPageConfiguration()]
        project.activePage=1
        project['Drawing.Schematic.Annotations']=[AnnotationConfiguration()]
        project.FromText(ProjectFile().LinesToWrite())
        self.assertEqual(project.activePage,0)
        self.assertEqual(project['Pages'],[])
        self.assertEqual(project['Drawing.Schematic.Annotations'],[])
        # Even a minimal legacy file that omits Drawing must clear the old list.
        project['Drawing.Schematic.Annotations']=[AnnotationConfiguration()]
        project.FromText('<Project />')
        self.assertEqual(project['Drawing.Schematic.Annotations'],[])

    def test_undo_xml_snapshots_restore_each_page_without_selection(self):
        project=ProjectFile()
        project['Pages']=[SchematicPageConfiguration()]
        empty=project.LinesToWrite()
        for drawing in project.PageDrawings():
            annotation=AnnotationConfiguration()
            annotation['Kind']='text'
            annotation['Text']='original\n<&>'
            annotation['Selected']=True
            drawing['Schematic.Annotations']=[annotation]
        before=project.LinesToWrite()
        project.activePage=1
        project['Drawing.Schematic.Annotations'][0]['Text']='edited'
        after=project.LinesToWrite()
        for snapshot,text in ((before,'original\n<&>'),(after,'edited'),
                              (before,'original\n<&>')):
            project.FromText(snapshot)
            self.assertEqual(project.activePage,1)
            self.assertEqual(project['Drawing.Schematic.Annotations'][0]['Text'],text)
            for drawing in project.PageDrawings():
                self.assertFalse(drawing['Schematic.Annotations'][0]['Selected'])
        project.FromText(empty)
        self.assertTrue(all(drawing['Schematic.Annotations']==[]
                            for drawing in project.PageDrawings()))


if __name__ == '__main__':
    unittest.main()
