"""Drawing and editing helpers for schematic annotations."""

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
import io
import math
import tkinter as tk
from tkinter import colorchooser, font, simpledialog, ttk

from PIL import Image, ImageTk

from SignalIntegrity.App import MessageBox as messagebox


def ImageAnnotation(image):
    from SignalIntegrity.App.ProjectFile import AnnotationConfiguration
    image.load()
    stream=io.BytesIO()
    image.save(stream,format='PNG')
    annotation=AnnotationConfiguration()
    annotation['Kind']='image'
    annotation['Data']=base64.b64encode(stream.getvalue()).decode('ascii')
    annotation['Width']=8.0
    annotation['Height']=8.0*image.height/image.width
    return annotation


def DecodeImage(annotation):
    data=base64.b64decode(annotation['Data'],validate=True)
    image=Image.open(io.BytesIO(data))
    image.load()
    return image


def TextFont(annotation,canvas,grid):
    return font.Font(root=canvas,family=annotation['FontFamily'],
                     size=-max(1,round(annotation['FontSize']*grid/16.0)),
                     weight='bold' if annotation['FontBold'] else 'normal',
                     slant='italic' if annotation['FontItalic'] else 'roman')


def WrappedLines(text,textFont,width):
    result=[]
    for paragraph in text.split('\n'):
        if not paragraph:
            result.append('')
            continue
        while paragraph:
            end=1
            while end<len(paragraph) and textFont.measure(paragraph[:end+1])<=width:
                end+=1
            if end<len(paragraph):
                lastSpace=paragraph.rfind(' ',0,end+1)
                if lastSpace>0:
                    end=lastSpace+1
            result.append(paragraph[:end])
            paragraph=paragraph[end:]
    return result


def TextLayout(annotation,canvas,grid):
    textFont=TextFont(annotation,canvas,grid)
    lines=WrappedLines(annotation['Text'] or '',textFont,max(1,annotation['Width']*grid))
    return textFont,lines,textFont.metrics('linespace')


def FitText(annotation,canvas,grid):
    _,lines,spacing=TextLayout(annotation,canvas,grid)
    annotation['Height']=max(1.0,math.ceil(len(lines)*spacing/grid*1000)/1000.0)


def DrawAnnotation(annotation,canvas,grid,origin,imageCache,onScreen):
    x=(annotation['Coord'][0]+origin[0])*grid
    y=(annotation['Coord'][1]+origin[1])*grid
    width=annotation['Width']*grid
    height=annotation['Height']*grid
    if annotation['Kind']=='image':
        if not onScreen:
            return
        size=(max(1,round(width)),max(1,round(height)))
        key=(annotation['Data'],size)
        if key not in imageCache:
            image=DecodeImage(annotation)
            resampling=getattr(Image,'Resampling',Image)
            imageCache[key]=ImageTk.PhotoImage(image.resize(size,resampling.LANCZOS),master=canvas)
        canvas.create_image(x,y,image=imageCache[key],anchor='nw')
    elif annotation['Kind']=='text':
        textFont,lines,spacing=TextLayout(annotation,canvas if onScreen else canvas.textCanvas,grid)
        for index,line in enumerate(lines):
            options={'text':line,'anchor':'nw','fill':annotation['Color']}
            if onScreen:
                styles=('bold ' if annotation['FontBold'] else '')+('italic' if annotation['FontItalic'] else '')
                options['font']=(annotation['FontFamily'],-max(1,round(annotation['FontSize']*grid/16.0)),styles)
            else:
                options['annotation']=True
                options['rgb']=tuple(value//257 for value in canvas.textCanvas.winfo_rgb(annotation['Color']))
                options['fontsize']=annotation['FontSize']*grid/16.0
                options['bold']=annotation['FontBold']
                options['italic']=annotation['FontItalic']
            canvas.create_text(x,y+index*spacing,**options)
    if onScreen and annotation['Selected']:
        canvas.create_rectangle(x,y,x+width,y+height,outline='blue',dash=(3,3))
        radius=4
        canvas.create_rectangle(x+width-radius,y+height-radius,x+width+radius,y+height+radius,
                                fill='white',outline='blue')


class TextAnnotationDialog(simpledialog.Dialog):
    def __init__(self,parent,annotation):
        self.annotation=annotation
        super().__init__(parent,title='Text Box')

    def body(self,master):
        self.text=tk.Text(master,width=48,height=8,wrap='word')
        self.text.grid(row=0,column=0,columnspan=4,sticky='nsew')
        self.text.insert('1.0',self.annotation['Text'] or '')
        self.family=tk.StringVar(value=self.annotation['FontFamily'])
        self.size=tk.StringVar(value=str(self.annotation['FontSize']))
        self.bold=tk.BooleanVar(value=self.annotation['FontBold'])
        self.italic=tk.BooleanVar(value=self.annotation['FontItalic'])
        self.color=tk.StringVar(value=self.annotation['Color'])
        ttk.Label(master,text='Font').grid(row=1,column=0,sticky='w')
        ttk.Entry(master,textvariable=self.family,width=18).grid(row=1,column=1,sticky='ew')
        ttk.Label(master,text='Size').grid(row=1,column=2,sticky='w')
        ttk.Entry(master,textvariable=self.size,width=7).grid(row=1,column=3,sticky='ew')
        ttk.Checkbutton(master,text='Bold',variable=self.bold).grid(row=2,column=0,sticky='w')
        ttk.Checkbutton(master,text='Italic',variable=self.italic).grid(row=2,column=1,sticky='w')
        ttk.Button(master,text='Color...',command=self.ChooseColor).grid(row=2,column=2,sticky='w')
        ttk.Label(master,textvariable=self.color).grid(row=2,column=3,sticky='w')
        return self.text

    def ChooseColor(self):
        color=colorchooser.askcolor(color=self.color.get(),parent=self)[1]
        if color is not None:
            self.color.set(color)

    def validate(self):
        try:
            size=float(self.size.get())
            if not math.isfinite(size) or size<=0 or size>200:
                raise ValueError('Font size must be between 0 and 200.')
            if not self.family.get().strip():
                raise ValueError('Enter a font family.')
            self.winfo_rgb(self.color.get())
        except (ValueError,tk.TclError) as error:
            messagebox.showerror('Text Box',str(error),parent=self)
            return False
        return True

    def apply(self):
        self.result={'Text':self.text.get('1.0','end-1c'),'FontFamily':self.family.get().strip(),
                     'FontSize':float(self.size.get()),'FontBold':self.bold.get(),
                     'FontItalic':self.italic.get(),'Color':self.color.get()}
