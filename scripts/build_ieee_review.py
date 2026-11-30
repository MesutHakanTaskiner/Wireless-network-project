"""Format the explicitly AI-generated local review manuscript as an IEEE-style PDF.

This is a review artifact, not a course-compliant student-authored submission.
No generated PDF or measurement artifact is committed to the source repository.
"""
import argparse
import hashlib
import html
import io
import json
import re
import statistics
import subprocess
import zipfile
from pathlib import Path

import pymupdf
from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, NextPageTemplate,
                               PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle)

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/ieee'
TITLE='PuzzleLink-R: Task-Aware Message Scheduling and Retransmission for Wireless Robot Agents'
NOTICE='AI-GENERATED REVIEW DRAFT. The supplied course policy permits AI for grammar only; this is not a submission-ready student-authored report.'

# IEEEtran's standard conference geometry: 43 picas of text, a one-pica
# gutter, a nominal 9.25-inch text height, and a 0.75-inch top margin.
# Convert TeX points to PDF points for the horizontal dimensions.
PAGE_W,PAGE_H=A4
TEXT_W=43*12*72/72.27
GUTTER=12*72/72.27
COL=(TEXT_W-GUTTER)/2
LEFT=(PAGE_W-TEXT_W)/2
TOP=54
TEXT_H=666
BOTTOM=PAGE_H-TOP-TEXT_H


def configure_fonts():
    candidates=[
        ('C:/Windows/Fonts/times.ttf','C:/Windows/Fonts/timesbd.ttf','C:/Windows/Fonts/timesi.ttf'),
        ('/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf',
         '/usr/share/fonts/truetype/liberation2/LiberationSerif-Bold.ttf',
         '/usr/share/fonts/truetype/liberation2/LiberationSerif-Italic.ttf')]
    for normal,bold,italic in candidates:
        if all(Path(p).is_file() for p in (normal,bold,italic)):
            for name,path in [('Paper',normal),('Paper-Bold',bold),('Paper-Italic',italic)]:
                pdfmetrics.registerFont(TTFont(name,path))
            pdfmetrics.registerFontFamily('Paper',normal='Paper',bold='Paper-Bold',italic='Paper-Italic',boldItalic='Paper-Bold')
            return
    raise RuntimeError('Install Times New Roman or Liberation Serif to render the manuscript.')


def styles():
    return {
        'body':ParagraphStyle('body',fontName='Paper',fontSize=10,leading=11.8,
            alignment=TA_JUSTIFY,firstLineIndent=10,spaceAfter=2,allowWidows=0,allowOrphans=0),
        'section':ParagraphStyle('section',fontName='Paper',fontSize=10,leading=12,
            alignment=TA_CENTER,spaceBefore=10,spaceAfter=5,keepWithNext=True),
        'subsection':ParagraphStyle('subsection',fontName='Paper-Italic',fontSize=10,leading=12,
            alignment=TA_LEFT,spaceBefore=6,spaceAfter=3,keepWithNext=True),
        'abstract':ParagraphStyle('abstract',fontName='Paper-Bold',fontSize=9,leading=10.8,
            alignment=TA_JUSTIFY,spaceAfter=7),
        'caption':ParagraphStyle('caption',fontName='Paper',fontSize=8,leading=9.5,
            alignment=TA_CENTER,spaceBefore=4,spaceAfter=5),
        'cell':ParagraphStyle('cell',fontName='Paper',fontSize=8,leading=9.2),
        'reference':ParagraphStyle('reference',fontName='Paper',fontSize=8.3,leading=10,
            leftIndent=11,firstLineIndent=-11,spaceAfter=4,splitLongWords=True),
        'equation':ParagraphStyle('equation',fontName='Paper-Italic',fontSize=8.7,leading=11,
            alignment=TA_CENTER,spaceBefore=5,spaceAfter=5),
    }


def plain(text):
    return html.escape(text).replace('&quot;','"')


def table_block(caption,rows,widths,sty):
    cells=[[Paragraph(plain(str(value)),sty['cell']) for value in row] for row in rows]
    table=Table(cells,colWidths=widths,repeatRows=1,hAlign='CENTER')
    table.setStyle(TableStyle([
        ('VALIGN',(0,0),(-1,-1),'MIDDLE'),('TOPPADDING',(0,0),(-1,-1),3),
        ('BOTTOMPADDING',(0,0),(-1,-1),3),('LEFTPADDING',(0,0),(-1,-1),3),
        ('RIGHTPADDING',(0,0),(-1,-1),3),('LINEABOVE',(0,0),(-1,0),.6,colors.black),
        ('LINEBELOW',(0,0),(-1,0),.4,colors.black),
        ('LINEBELOW',(0,-1),(-1,-1),.6,colors.black)]))
    return KeepTogether([Paragraph(plain(caption),sty['caption']),table,Spacer(1,6)])


def arrow(d,x1,y1,x2,y2):
    d.add(Line(x1,y1,x2,y2,strokeWidth=.7))
    direction=1 if x2>x1 else -1
    if y1==y2:
        d.add(Polygon([x2,y2,x2-4*direction,y2+2,x2-4*direction,y2-2],fillColor=colors.black,strokeColor=None))
    else:
        d.add(Polygon([x2,y2,x2-2,y2-4,x2+2,y2-4],fillColor=colors.black,strokeColor=None))


def architecture(sty):
    d=Drawing(COL,190)
    for x,title,lines in [(0,'Laptop 1',['World and three robots','Independent robot maps','Gateway and emulator']),
                           (COL-96,'Laptop 2',['Recipient queues','Utility and shared budget','ACK history'])]:
        d.add(Rect(x,108,96,70,fillColor=colors.white,strokeWidth=.7))
        d.add(String(x+48,165,title,fontName='Paper-Bold',fontSize=9,textAnchor='middle'))
        for i,label in enumerate(lines):
            d.add(String(x+48,150-i*13,label,fontName='Paper',fontSize=8,textAnchor='middle'))
    mid=COL/2
    arrow(d,96,156,COL-96,156)
    d.add(String(mid,161,'State / ACK',fontName='Paper',fontSize=7.5,textAnchor='middle'))
    arrow(d,COL-96,136,96,136)
    d.add(String(mid,141,'DATA',fontName='Paper',fontSize=7.5,textAnchor='middle'))
    d.add(Line(96,116,COL-96,116,strokeWidth=.6,strokeDashArray=[2,2]))
    d.add(String(mid,121,'Control RPC',fontName='Paper',fontSize=7.5,textAnchor='middle'))
    d.add(Rect(0,32,96,38,fillColor=colors.white,strokeWidth=.7))
    d.add(String(48,54,'Local browser',fontName='Paper',fontSize=9,textAnchor='middle'))
    d.add(String(48,42,'Dashboard and controls',fontName='Paper',fontSize=8,textAnchor='middle'))
    arrow(d,48,70,48,108)
    d.add(String(54,87,'HTTP',fontName='Paper',fontSize=8))
    d.add(String(COL-48,56,'No hidden world map',fontName='Paper-Italic',fontSize=8,textAnchor='middle'))
    return KeepTogether([d,Paragraph('Fig. 1. Remote execution. DATA/ACK and fragmented control traffic cross UDP; HTTP remains local to Laptop 1.',sty['caption'])])


def layout_chart(runs,sty):
    methods=['fifo','single','pair_fixed','puzzlelink']
    labels=['FIFO','Single','Pair/F','PL-R']
    shades=[.87,.67,.43,.10]
    d=Drawing(COL,231)
    x0=68;scale=(COL-x0-27)/60
    for tick in (0,20,40,60):
        x=x0+tick*scale
        d.add(Line(x,28,x,211,strokeColor=colors.Color(.85,.85,.85),strokeWidth=.4))
        d.add(String(x,15,str(tick),fontName='Paper',fontSize=8,textAnchor='middle'))
    for group,layout in enumerate(('warehouse','maze','scattered')):
        top=204-group*61
        d.add(String(0,top-14,layout.capitalize(),fontName='Paper',fontSize=8.5))
        for index,method in enumerate(methods):
            value=statistics.mean(r['penalized_completion_time'] for r in runs if r['layout']==layout and r['method']==method)
            y=top-index*10
            d.add(Rect(x0,y-7,value*scale,7,fillColor=colors.Color(*([shades[index]]*3)),strokeColor=colors.black,strokeWidth=.2))
    for i,label in enumerate(labels):
        x=i*COL/4
        d.add(Rect(x,220,8,7,fillColor=colors.Color(*([shades[i]]*3)),strokeColor=colors.black,strokeWidth=.2))
        d.add(String(x+11,220,label,fontName='Paper',fontSize=8))
    d.add(String(COL/2,1,'Mean completion time (simulation ticks)',fontName='Paper',fontSize=8,textAnchor='middle'))
    return KeepTogether([d,Paragraph('Fig. 2. Completion time by layout. The horizontal axis starts at zero. Most aggregate movement benefit occurs in maze conditions.',sty['caption'])])


def build(manuscript):
    configure_fonts();sty=styles();OUT.mkdir(parents=True,exist_ok=True)
    result=json.loads((ROOT/'results/experiments.json').read_text(encoding='utf-8'))
    model=json.loads((ROOT/'models/metadata.json').read_text(encoding='utf-8'))
    ablation=json.loads((ROOT/'results/ablation.json').read_text(encoding='utf-8'))
    if len(result['runs'])!=1920:raise ValueError('This review text requires the recorded 1920-run experiment')
    if result['metadata']['model']!=model:raise ValueError('Model metadata differs from the experiment artifact')
    if model['selected']['name']!='boosting':raise ValueError('Review text describes the selected boosting model')
    body=manuscript.read_text(encoding='utf-8')
    if 'AI-GENERATED REVIEW DRAFT' not in body:raise ValueError('The review-draft authorship disclosure is required')

    header=[
        (Paragraph(plain(TITLE),ParagraphStyle('title',fontName='Paper',fontSize=24,leading=27,alignment=TA_CENTER)),8),
        (Paragraph('Project team listed in the supplied proposal:<br/>Mesut Hakan Taşkıner, Sertuğ Kumru, Seda Nur Kılıç<br/>Gebze Technical University, CSE 476/575, Fall 2026',
            ParagraphStyle('authors',fontName='Paper',fontSize=10,leading=12,alignment=TA_CENTER)),8),
        (Paragraph(plain(NOTICE),ParagraphStyle('notice',fontName='Paper-Bold',fontSize=8,leading=9.5,alignment=TA_CENTER)),10)]
    header_h=sum(item.wrap(TEXT_W,200)[1]+gap for item,gap in header)

    def page(canvas,doc):
        canvas.saveState()
        if doc.page==1:
            y=PAGE_H-TOP
            for item,gap in header:
                _,height=item.wrap(TEXT_W,200);y-=height;item.drawOn(canvas,LEFT,y);y-=gap
        else:
            canvas.setFont('Paper',7)
            canvas.drawString(LEFT,PAGE_H-28,'PUZZLELINK-R | AI-GENERATED REVIEW DRAFT')
        canvas.setFont('Paper',7)
        canvas.drawString(LEFT,36,'AI-generated review draft; course policy requires student-authored report content.')
        canvas.drawRightString(PAGE_W-LEFT,36,str(doc.page))
        canvas.restoreState()

    def frames(height,top_aligned=False):
        bottom=PAGE_H-TOP-height if top_aligned else BOTTOM
        return [Frame(LEFT,bottom,COL,height,id='left',leftPadding=0,rightPadding=0,topPadding=0,bottomPadding=0),
                Frame(LEFT+COL+GUTTER,bottom,COL,height,id='right',leftPadding=0,rightPadding=0,topPadding=0,bottomPadding=0)]

    draft=OUT/'ieee-layout-temp.pdf'
    target=OUT/'PuzzleLink-R-IEEE-Review-Draft.pdf'
    doc=BaseDocTemplate(str(draft),pagesize=A4,title=TITLE+' [AI-generated review draft]',
        author='AI-generated text; project team attribution from supplied proposal',
        leftMargin=LEFT,rightMargin=LEFT,topMargin=TOP,bottomMargin=BOTTOM)
    doc.addPageTemplates([PageTemplate(id='first',frames=frames(TEXT_H-header_h),onPage=page,autoNextPageTemplate='body'),
                          PageTemplate(id='body',frames=frames(TEXT_H),onPage=page),
                          PageTemplate(id='closing',frames=frames(240,top_aligned=True),onPage=page)])

    summary=result['summary'];short={'fifo':'FIFO','single':'Single','pair_fixed':'Pair/F','puzzlelink':'PL-R'}
    main_rows=[['Method','Time','Total KiB','D+A KiB','Retries']]
    ci_rows=[['Method','Delta ticks','95% interval','Fast/slow']]
    for method,r in summary.items():
        main_rows.append([short[method],f'{r["penalized_completion_time"]:.3f}',f'{r["bytes_total"]/1024:.2f}',
                          f'{(r["data_bytes"]+r["ack_bytes"])/1024:.2f}',f'{r["retransmissions"]:.2f}'])
        if method!='fifo':
            lo,hi=r['penalized_completion_time_delta_ci95']
            ci_rows.append([short[method],f'{r["penalized_completion_time_delta_fifo"]:.3f}',
                            f'[{lo:.3f}, {hi:.3f}]',f'{r["faster_than_fifo_cases"]}/{r["slower_than_fifo_cases"]}'])
    pred_rows=[['Predictor','MAE','RMSE','R-squared'],
        ['Calibrated model',f'{model["test"]["mae"]:.4f}',f'{model["test"]["rmse"]:.4f}',f'{model["test"]["r2"]:.4f}'],
        ['Zero',f'{model["test_zero"]["mae"]:.4f}',f'{model["test_zero"]["rmse"]:.4f}',f'{model["test_zero"]["r2"]:.4f}']]
    ablation_rows=[['Score','Time','Total KiB','Retries','Useful']]+[
        [name.title(),f'{r["penalized_completion_time"]:.3f}',f'{r["bytes_total"]/1024:.2f}',
         f'{r["retransmissions"]:.2f}',f'{r["useful_timely_updates"]:.2f}'] for name,r in ablation['summary'].items()]
    hooks={
        'B. Local and remote execution':[architecture(sty)],
        'A. Main comparison':[
            table_block('TABLE I. MEAN NAVIGATION AND LOGICAL COMMUNICATION COST (480 RUNS PER METHOD)',main_rows,[49,43,56,53,COL-201],sty),
            table_block('TABLE II. MATCHED COMPLETION-TIME DIFFERENCES AGAINST FIFO',ci_rows,[48,47,92,COL-187],sty)],
        'B. Dependence on map structure':[layout_chart(result['runs'],sty)],
        'C. Prediction quality and the ML control':[
            table_block('TABLE III. HELD-OUT PREDICTION METRICS',pred_rows,[75,58,58,COL-191],sty),
            table_block('TABLE IV. UTILITY CONTROL WITH THE SAME PAIR/ADAPTIVE MECHANISM (60 RUNS PER SCORE)',ablation_rows,[54,43,57,46,COL-200],sty)]}

    story=[];section=None;buffer=[];pending_headings=[]
    def add(flowable):
        if pending_headings:
            content=flowable._content if isinstance(flowable,KeepTogether) else [flowable]
            story.append(KeepTogether([*pending_headings,*content]))
            pending_headings.clear()
        else:story.append(flowable)

    def flush():
        if not buffer:return
        text=' '.join(buffer);buffer.clear()
        if section=='Abstract':
            add(Paragraph('<b>Abstract.</b> '+plain(text),sty['abstract']))
        elif section=='Index Terms':
            add(Paragraph('<b>Index Terms.</b> '+plain(text),sty['abstract']))
        elif section=='References':add(Paragraph(plain(text),sty['reference']))
        elif re.search(r'\(\d\)\s*$',text):add(Paragraph(plain(text),sty['equation']))
        else:add(Paragraph(plain(text),sty['body']))
    for line in body.splitlines()+['']:
        if line.startswith('# '):continue
        if line.startswith('>'):continue
        if line.startswith('## '):
            flush();section=line[3:]
            if section=='Reproducibility Note':
                story.extend([NextPageTemplate('closing'),PageBreak()])
            if section not in ('Abstract','Index Terms'):
                pending_headings.append(Paragraph(plain(section.upper()),sty['section']))
        elif line.startswith('### '):
            flush();heading=line[4:]
            pending_headings.append(Paragraph(plain(heading),sty['subsection']))
            for flowable in hooks.get(heading,[]):add(flowable)
        elif not line.strip():flush()
        else:buffer.append(line.strip())
    doc.build(story)

    pdf=pymupdf.open(draft)
    if len(pdf)<3:raise ValueError('The report does not meet the three-page minimum')
    source_zip=io.BytesIO()
    files=subprocess.run(['git','ls-files'],cwd=ROOT,capture_output=True,text=True,check=True).stdout.splitlines()
    with zipfile.ZipFile(source_zip,'w',zipfile.ZIP_DEFLATED) as archive:
        for relative in files:
            file=ROOT/relative
            if file.is_file():archive.write(file,relative)
        relative=Path(__file__).resolve().relative_to(ROOT).as_posix()
        if relative not in files:archive.write(__file__,relative)
    pdf.embfile_add('source-snapshot.zip',source_zip.getvalue(),filename='source-snapshot.zip')
    attachments=[manuscript,ROOT/'results/runs.csv',ROOT/'results/experiments.json',ROOT/'results/ablation.json',
        ROOT/'models/metadata.json',ROOT/'models/utility.pkl',ROOT/'models/training_data.npz',ROOT/'models/training_v2.npz',
        ROOT/'models/holdout_v2.npz',ROOT/'results/test_verification.json',ROOT/'results/remote_run_verification.json',
        ROOT/'results/remote_http_verification.json']
    evidence={}
    for file in attachments:
        pdf.embfile_add(file.name,file.read_bytes(),filename=file.name,desc=str(file.relative_to(ROOT)))
        evidence[str(file.relative_to(ROOT))]=hashlib.sha256(file.read_bytes()).hexdigest()
    meta={'notice':NOTICE,'pages':len(pdf),'format':'IEEE-style two-column A4, Times 10 pt body, numbered references',
        'geometry':{'text_width_pt':TEXT_W,'column_width_pt':COL,'gutter_pt':GUTTER,'text_height_pt':TEXT_H},
        'source_data_sha256':evidence,'not_physical_wifi_validation':True}
    pdf.embfile_add('review-provenance.json',json.dumps(meta,indent=2).encode(),filename='review-provenance.json')
    pdf.save(target,garbage=4,deflate=True);pdf.close()
    draft.unlink()
    (OUT/'review-provenance.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    print(json.dumps({'path':str(target),'pages':meta['pages'],'bytes':target.stat().st_size,'ai_generated_review_draft':True}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Format the disclosed AI-generated IEEE review draft')
    parser.add_argument('--manuscript',type=Path,default=OUT/'PuzzleLink-R-IEEE-Review-Draft.md')
    args=parser.parse_args();build(args.manuscript.resolve())
