"""Build the self-contained report: methods, real results, all runs and code.

ReportLab handles pagination; PyMuPDF embeds machine-readable reproduction artifacts.
"""
import html
import hashlib
import json
import math
import re
import sys
import textwrap
import zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pymupdf
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, PageBreak,
    Table, TableStyle, Preformatted, Image, KeepTogether)
from reportlab.graphics.shapes import Drawing, Rect, String

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/pdf'
OUT.mkdir(parents=True,exist_ok=True)
pdfmetrics.registerFont(TTFont('Arial','C:/Windows/Fonts/arial.ttf'))
pdfmetrics.registerFont(TTFont('Arial-Bold','C:/Windows/Fonts/arialbd.ttf'))
pdfmetrics.registerFont(TTFont('Consolas','C:/Windows/Fonts/consola.ttf'))
pdfmetrics.registerFontFamily('Arial',normal='Arial',bold='Arial-Bold',italic='Arial',boldItalic='Arial-Bold')
styles=getSampleStyleSheet()
styles.add(ParagraphStyle('ReportBody',fontName='Arial',fontSize=9,leading=14,spaceAfter=7,textColor=colors.HexColor('#243447')))
styles.add(ParagraphStyle('ReportH1',fontName='Arial-Bold',fontSize=20,leading=25,spaceAfter=15,keepWithNext=True,textColor=colors.HexColor('#133443')))
styles.add(ParagraphStyle('ReportH2',fontName='Arial-Bold',fontSize=13,leading=18,spaceBefore=14,spaceAfter=8,keepWithNext=True,textColor=colors.HexColor('#1b6674')))
styles.add(ParagraphStyle('ReportH3',fontName='Arial-Bold',fontSize=10,leading=14,spaceBefore=10,spaceAfter=6,keepWithNext=True))
styles.add(ParagraphStyle('ReportSmall',fontName='Arial',fontSize=7,leading=10,spaceAfter=6,textColor=colors.HexColor('#53657a')))
styles.add(ParagraphStyle('ReportCode',fontName='Consolas',fontSize=5.8,leading=7.5,spaceAfter=0))
styles.add(ParagraphStyle('ReportCell',fontName='Arial',fontSize=6.4,leading=9))
story=[]
W=A4[0]-84


def p(text,style='ReportBody'):
    story.append(Paragraph(html.escape(str(text)),styles[style]))


def table(rows,widths=None,small=False):
    cellstyle=styles['ReportCell' if small else 'ReportSmall']
    content=[[Paragraph(html.escape(str(v)),cellstyle) for v in row] for row in rows]
    t=Table(content,colWidths=widths,repeatRows=1,hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e5eef1')),
        ('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,0),.6,colors.HexColor('#8aabb6')),
        ('LINEBELOW',(0,1),(-1,-1),.25,colors.HexColor('#d9e1e7')),
        ('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),
        ('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
    story.append(t)
    story.append(Spacer(1,9))


def markdown(path):
    lines=path.read_text(encoding='utf-8').splitlines()
    paragraph=[]
    rows=[]
    def flush():
        if paragraph:
            p(' '.join(paragraph).replace('**','').replace('`',''))
            paragraph.clear()
    def flush_table():
        if rows:
            count=len(rows[0]); table(rows,[W/count]*count,True);rows.clear()
    for line in lines+['']:
        if line.startswith('|'):
            flush()
            if not set(line.replace('|','').replace('-','').replace(':','').replace(' ','')):
                continue
            rows.append([cell.strip().replace('`','').replace('**','') for cell in line.strip('|').split('|')])
            continue
        flush_table()
        if line.startswith('#'):
            flush();level=len(line)-len(line.lstrip('#'));p(line.lstrip('# '),'ReportH1' if level==1 else 'ReportH2')
        elif not line.strip():flush()
        elif re.match(r'^\d+\.\s',line):flush();paragraph.append(line)
        elif line.startswith('- '):flush();p('• '+line[2:].replace('`',''))
        else:paragraph.append(line)


def chart(summary,metric,title,scale=1):
    d=Drawing(W,150)
    d.add(String(0,132,title,fontName='Arial-Bold',fontSize=10,fillColor=colors.HexColor('#133443')))
    maximum=max(r[metric] for r in summary.values())
    for i,(method,r) in enumerate(summary.items()):
        y=102-i*27
        label={'fifo':'FIFO','single':'Single utility','pair_fixed':'Pair + fixed','puzzlelink':'PuzzleLink-R'}[method]
        d.add(String(0,y,label,fontName='Arial',fontSize=8))
        d.add(Rect(104,y-3,315*r[metric]/maximum,13,fillColor=colors.HexColor('#217e89' if method=='puzzlelink' else '#9cb2c3'),strokeColor=None))
        d.add(String(430,y,f'{r[metric]/scale:.2f}',fontName='Arial',fontSize=8))
    story.append(d)


def footer(canvas,doc):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor('#d2dfe5'))
    canvas.line(42,35,A4[0]-42,35)
    canvas.setFont('Arial',7)
    canvas.setFillColor(colors.HexColor('#526678'))
    canvas.drawString(42,24,'PuzzleLink-R  /  CSE 476/575  /  Local prototype and reproducible experiments')
    canvas.drawRightString(A4[0]-42,24,str(doc.page))
    canvas.restoreState()


def build():
    result=json.loads((ROOT/'results/experiments.json').read_text(encoding='utf-8'))
    meta=json.loads((ROOT/'models/metadata.json').read_text(encoding='utf-8'))
    summary=result['summary'];base=summary['fifo'];full=summary['puzzlelink']
    improvement=(base['penalized_completion_time']-full['penalized_completion_time'])/base['penalized_completion_time']*100
    reduction=(base['retransmissions']-full['retransmissions'])/base['retransmissions']*100
    evidence=json.loads((ROOT/'results/test_verification.json').read_text(encoding='utf-8'))
    python_tests=int(re.search(r'Ran (\d+) tests',evidence['suites'][0]['output']).group(1))
    js_tests=int(re.search(r'tests (\d+)',evidence['suites'][1]['output']).group(1))
    byte_delta=(full['bytes_total']/base['bytes_total']-1)*100
    p('PUZZLELINK-R','ReportH1')
    p('Task-Aware Scheduling and Retransmission for Wireless Robot Agents','ReportH2')
    p('CSE 476/575 Wireless Communications - Fall 2026')
    p('Software, experiments and two-computer setup | 30 November 2026')
    for member in ('Mesut Hakan Taskiner - 254201001059','Sertug Kumru - 254201001048','Seda Nur Kilic - 254201001066'):p(member)
    story.append(Spacer(1,12))
    p('Scope','ReportH2')
    p('This guide covers local simulation and a separate UDP scheduling process. The two-process test used loopback UDP on one computer. Physical measurements on two laptops with a phone hotspot remain open. The gateway can disable simulated loss and delay. The operating guide provides commands and measurement definitions for field tests.')
    p('Summary','ReportH2')
    p(f'We compared four schedulers over {result["metadata"]["n_runs"]} runs with three A* robots under matched map, network and task conditions. Relative to FIFO, PuzzleLink-R reduced mean task time by {improvement:.2f}% and repeated observations by {reduction:.2f}%. Total traffic changed by {byte_delta:+.2f}%. A negative value indicates a reduction. A further 180 runs compared learned, heuristic and zero utility scores under the same pair selection and adaptive retry rules.')
    p(f'On the final test maps, the model had a mean absolute error of {meta["validation_mae_steps"]:.4f} steps, compared with {meta["zero_predictor_mae"]:.4f} for the zero predictor. Their root mean squared errors were {meta["validation_rmse_steps"]:.4f} and {meta["zero_predictor_rmse"]:.4f} steps, respectively. The model had an R² of {meta["validation_r2"]:.4f}. The zero predictor had lower absolute error. Separate network experiments tested how these scores affected task outcomes across {result["metadata"]["independent_map_seeds"]} independent map seeds.')
    p('Guide to the report','ReportH2')
    p('The report presents the architecture, experimental findings, methods and requirements. Appendix A lists all runs. Appendix B contains the source code. The PDF includes the CSV, JSON results, model and datasets as attachments. Individual contributions and instructor approval remain unverified.')
    story.append(PageBreak())
    p('System architecture and local deployment','ReportH1')
    img=ROOT/'PuzzleLink-R-Original-Figure.png'
    if img.exists():
        image=Image(str(img));image.drawWidth=W;image.drawHeight=W*image.imageHeight/image.imageWidth;story.append(image)
    p('The proposal uses two laptops. Local mode uses two sockets in one process. Remote mode runs a separate scheduler that receives robot reports and has no access to the hidden map. The operating guide describes how to conduct a physical Wi-Fi test.','ReportSmall')
    p('Local setup','ReportH2')
    for command in ['python -m pip install -r requirements.txt','python run.py','python scripts/run_tests.py','python -m puzzlelink.train','python -m puzzlelink.experiments --repeats 10','python scripts/run_ablation.py','python scripts/smoke_http.py --remote','python scripts/build_report.py']:
        p(command,'ReportSmall')
    p('Open http://127.0.0.1:8765 or launch Start.cmd. The dashboard shows robot positions, routes, goals, individual maps, link loss, queued messages, acknowledgements, budget and method comparisons. If the port is occupied, run python -m puzzlelink.server --port 8766 --open.')
    p('Verification','ReportH2')
    p(f'The test run included {python_tests} Python and {js_tests} JavaScript tests. Python tests compare A* against an independent breadth-first search and check sensing, task generation, byte budgets, acknowledgement timeouts, retry limits, dataset splits and model metrics. Remote tests cover authentication, fragment handling, message limits, repeated requests, DATA and ACK exchange, recovery and session cleanup. Frontend tests check robot drawing, controls and remote status.')
    p('HTTP tests exercise local and remote workflows. The two-process test covers eight runs on one computer. DOM and canvas tests verify drawing calls and interactions. Visual layout requires a separate check.')
    story.append(PageBreak())
    p('Experimental results','ReportH1')
    table([['Method','Success','Time (ticks)','Total KiB','DATA+ACK KiB','Retries','Decision ms']]+[
        [r['label'],f'{r["completion_rate"]*100:.1f}%',f'{r["penalized_completion_time"]:.2f}',f'{r["bytes_total"]/1024:.2f}',f'{(r["data_bytes"]+r["ack_bytes"])/1024:.2f}',f'{r["retransmissions"]:.2f}',f'{r["decision_ms_mean"]:.2f}'] for r in summary.values()],
        [120,44,58,67,81,54,47],True)
    p(f'Each method ran under {full["n"]} conditions. Unfinished tasks count as 150 ticks. Traffic includes state reports, JSON payloads and IPv4/UDP headers. One KiB equals 1,024 bytes. Decision latency measures elapsed computation time.','ReportSmall')
    chart(summary,'penalized_completion_time','Mean task time (ticks, lower is better)')
    chart(summary,'bytes_total','Total traffic (KiB, lower is better)',1024)
    table([['Method','Time vs FIFO','95% seed bootstrap','Faster / slower / tied']]+[
        [r['label'],f'{r["penalized_completion_time_delta_fifo"]:.3f}',
         f'[{r["penalized_completion_time_delta_ci95"][0]:.3f}, {r["penalized_completion_time_delta_ci95"][1]:.3f}]',
         f'{r["faster_than_fifo_cases"]} / {r["slower_than_fifo_cases"]} / {r["n"]-r["faster_than_fifo_cases"]-r["slower_than_fifo_cases"]}'] for r in summary.values()],
         [155,75,130,111],True)
    p(f'The bootstrap resamples {result["metadata"]["independent_map_seeds"]} independent map seeds. Layout, task, channel and budget conditions for each seed stay together. The intervals describe the simulated map distribution.')
    table([['Method','Timely delivery %','Useful timely updates','Useful packets','Pair decisions']]+[
        [r['label'],f'{r["timely_delivery_rate"]*100:.2f}',f'{r.get("useful_timely_updates",0):.2f}',f'{r.get("useful_deliveries",0):.2f}',f'{r["pair_actions"]:.2f}'] for r in summary.values()],
        [130,80,110,75,76],True)
    p('Communication costs and slower runs','ReportH2')
    p(f'Across {full["n"]} conditions, PuzzleLink-R was faster than FIFO in {full["faster_than_fifo_cases"]} cases and slower in {full["slower_than_fifo_cases"]}. The remaining cases were ties. FIFO and PuzzleLink-R averaged {base["penalized_completion_time"]:.3f} and {full["penalized_completion_time"]:.3f} ticks, respectively. Total traffic averaged {base["bytes_total"]/1024:.2f} and {full["bytes_total"]/1024:.2f} KiB including state reports.')
    p(f'Pair selection with fixed retries averaged {summary["pair_fixed"]["penalized_completion_time"]:.3f} ticks and {summary["pair_fixed"]["bytes_total"]/1024:.2f} KiB. Single updates with adaptive retries averaged {summary["single"]["penalized_completion_time"]:.3f} ticks and {summary["single"]["bytes_total"]/1024:.2f} KiB. Policy choice depends on task time, traffic and decision latency.')
    key=lambda r:tuple(r[k] for k in ('seed','layout','loss','delay','budget','tasks'))
    fifo={key(r):r for r in result['runs'] if r['method']=='fifo'}
    slow=[r for r in result['runs'] if r['method']=='puzzlelink' and fifo[key(r)]['penalized_completion_time']<r['penalized_completion_time']]
    if slow:
        table([['Cases where FIFO was faster','Loss','Delay','Budget','PuzzleLink ticks']]+[[f'{r["seed"]} / {r["layout"]} / {r["tasks"]}',r['loss'],r['delay'],r['budget'],f'{r["penalized_completion_time"]:.3f}'] for r in slow],[190,55,60,60,106],True)
    p('Model evaluation','ReportH2')
    table([['Metric','Value'],['Training samples',meta['train_samples']],['Test samples',meta['validation_samples']],['Positive / negative training labels',f'{meta["positive_labels"]} / {meta["negative_labels"]}'],['Test MAE',f'{meta["validation_mae_steps"]:.6f} steps'],['Zero predictor MAE',f'{meta["zero_predictor_mae"]:.6f} steps'],['Test R²',f'{meta["validation_r2"]:.6f}']],[260,211])
    p(f'Final test RMSE was {meta["validation_rmse_steps"]:.6f} for the learned model and {meta["zero_predictor_rmse"]:.6f} for the zero predictor. Model selection used the calibration set. Most labels were zero, and the zero predictor achieved lower test MAE. The navigation trials assess task performance separately.')
    ablation=json.loads((ROOT/'results/ablation.json').read_text(encoding='utf-8'))
    p('Utility score ablation','ReportH2')
    table([['Utility policy','Time (ticks)','Total KiB','Retries','Useful updates']]+[
        [name,f'{r["penalized_completion_time"]:.3f}',f'{r["bytes_total"]/1024:.2f}',f'{r["retransmissions"]:.2f}',f'{r["useful_timely_updates"]:.2f}'] for name,r in ablation['summary'].items()],[130,85,90,70,96],True)
    p('These 180 runs vary only the utility score while keeping pair selection and adaptive retries fixed. The zero-score policy sends no DATA, so the robots rely on local sensing. The heuristic provides a baseline for estimating the contribution of learning.')
    auditfile=ROOT/'results/pair_audit.json'
    if auditfile.exists():
        audit=json.loads(auditfile.read_text(encoding='utf-8'))
        p('Counterfactual test of paired updates','ReportH2')
        if audit['found']:
            p(f'At seed {audit["seed"]} and tick {audit["tick"]}, the robot at {audit["pos"]} had goal {audit["goal"]}. The updates for {audit["cells"]} saved {audit["single_utilities"]} steps separately and {audit["pair_utility"]} together. The joint gain exceeded the sum by {audit["synergy"]} steps. This example demonstrates non-additive utility. Detecting such pairs remains a separate prediction task.')
        else:p(audit['interpretation'])
    story.append(PageBreak())
    markdown(ROOT/'docs/OPERATIONS.md')
    story.append(PageBreak())
    markdown(ROOT/'docs/METHODOLOGY.md')
    story.append(PageBreak())
    markdown(ROOT/'docs/REQUIREMENTS.md')
    story.append(PageBreak())
    markdown(ROOT/'docs/DEMO.md')
    story.append(PageBreak())
    p('Appendix A - All experimental runs','ReportH1')
    p('The attached experiments.json and runs.csv contain all fields. Map codes are W (warehouse), M (maze) and S (scattered). Policy codes are F (FIFO), S (single), P (pair with fixed retries) and R (PuzzleLink-R). Task codes are C (corners) and R (random). The attached results.zip includes control and remote experiment records.','ReportSmall')
    rows=[['#','Policy','Seed/map','Task','p','D','B','Success','Ticks','Bytes','Retry','ms']]
    for i,r in enumerate(result['runs'],1):
        rows.append([i,{'fifo':'F','single':'S','pair_fixed':'P','puzzlelink':'R'}[r['method']],f'{r["seed"]}/{r["layout"][0].upper()}',r['tasks'][0].upper(),r['loss'],r['delay'],r['budget'],f'{r["completion_rate"]:.2f}',f'{r["penalized_completion_time"]:.2f}',r['bytes_total'],r['retransmissions'],f'{r["decision_ms_mean"]:.2f}'])
    table(rows,[24,24,56,35,26,20,32,40,42,58,36,38],True)
    story.append(PageBreak())
    p('Appendix B - Application source code','ReportH1')
    p('This appendix lists the Python, HTML, CSS, JavaScript, launcher and dependency files at build time. Long lines wrap for display. Use the project files to reproduce the experiments. Model and data artifacts are attached to the PDF.','ReportSmall')
    sources=sorted([*ROOT.glob('puzzlelink/*.py'),*ROOT.glob('tests/*.py'),*ROOT.glob('tests/*.cjs'),*ROOT.glob('scripts/*.py'),*ROOT.glob('web/*'),ROOT/'run.py',ROOT/'Start.cmd',ROOT/'requirements.txt',ROOT/'requirements-lock.txt'])
    manifest={str(path.relative_to(ROOT)).replace('\\','/'):hashlib.sha256(path.read_bytes()).hexdigest() for path in sources}
    manifest_path=ROOT/'results/source_manifest.json'
    manifest_path.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    source_zip=ROOT/'output/PuzzleLink-R-source.zip'
    with zipfile.ZipFile(source_zip,'w',zipfile.ZIP_DEFLATED) as archive:
        package=sources+list(ROOT.glob('docs/*.md'))+list(ROOT.glob('tests/fixtures/*.json'))+[ROOT/'README.md',ROOT/'.gitignore']
        package+=list(ROOT.glob('models/*'))+list(ROOT.glob('*.pdf'))+list(ROOT.glob('*.docx'))+[ROOT/'PuzzleLink-R-Original-Figure.png']
        package+=[file for file in ROOT.glob('results/**/*') if file.is_file() and file.suffix in ('.json','.csv') and 'archive-v1' not in file.parts]
        for file in package:
            if file.is_file():archive.write(file,str(file.relative_to(ROOT)))
    result_zip=ROOT/'output/results.zip'
    with zipfile.ZipFile(result_zip,'w',zipfile.ZIP_DEFLATED) as archive:
        for file in ROOT.glob('results/**/*.json'):
            if 'archive-v1' not in file.parts:archive.write(file,str(file.relative_to(ROOT)))
    for path in sources:
        p(str(path.relative_to(ROOT)).replace('\\','/'),'ReportH2')
        lines=[]
        for line in path.read_text(encoding='utf-8').splitlines():
            lines.extend(textwrap.wrap(line,width=112,expand_tabs=True,replace_whitespace=False,drop_whitespace=False) or [''])
        # Small chunks allow natural pagination while retaining source text.
        for offset in range(0,len(lines),55):
            story.append(Preformatted('\n'.join(lines[offset:offset+55]),styles['ReportCode']))
    target=OUT/'PuzzleLink-R-Final-Report.pdf'
    draft=OUT/'report-unattached.pdf'
    doc=SimpleDocTemplate(str(draft),pagesize=A4,rightMargin=42,leftMargin=42,topMargin=42,bottomMargin=48,
        title='PuzzleLink-R - Local Prototype and Experimental Results',author='PuzzleLink-R Team')
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    pdf=pymupdf.open(draft)
    page_texts=[' '.join(page.get_text().split()) for page in pdf]
    outline=[(1,'Summary','PUZZLELINK-R'),
        (1,'System architecture','System architecture and local deployment'),
        (1,'Main results','Experimental results'),
        (1,'Model and utility ablation','Utility score ablation'),
        (1,'Operating and two-computer guide','PuzzleLink-R: detailed operating and experiment guide'),
        (2,'Two-computer startup commands','11. Starting two computers: complete commands'),
        (2,'Measured two-computer experiments','13. Measured two-computer experiments'),
        (1,'Methodology and measurement contract','Methodology and measurement contract'),
        (1,'Course and proposal requirements','Requirements and implementation status'),
        (1,'Demonstration and presentation','Live demonstration and presentation preparation'),
        (1,'Appendix A: All runs','Appendix A - All experimental runs'),
        (1,'Appendix B: Source code','Appendix B - Application source code')]
    toc=[]
    for level,label,needle in outline:
        page=next((i+1 for i,text in enumerate(page_texts) if needle in text),None)
        if page:toc.append([level,label,page])
    pdf.set_toc(toc)
    attachments=[ROOT/'results/runs.csv',ROOT/'results/experiments.json',ROOT/'models/metadata.json',ROOT/'models/utility.pkl',ROOT/'models/training_data.npz',ROOT/'models/training_v2.npz',ROOT/'models/holdout_v2.npz',manifest_path,ROOT/'results/test_verification.json',source_zip,result_zip]
    if auditfile.exists():attachments.append(auditfile)
    for file in attachments:
        pdf.embfile_add(file.name,file.read_bytes(),filename=file.name,desc=str(file.relative_to(ROOT)))
    pdf.save(target,garbage=4,deflate=True)
    count=len(pdf);pdf.close();draft.unlink()
    complete=ROOT/'output/PuzzleLink-R-complete.zip'
    with zipfile.ZipFile(source_zip) as source,zipfile.ZipFile(complete,'w',zipfile.ZIP_DEFLATED) as archive:
        for member in source.infolist():archive.writestr(member.filename,source.read(member.filename))
        archive.write(target,'output/pdf/PuzzleLink-R-Final-Report.pdf')
    print(json.dumps({'path':str(target),'pages':count,'bytes':target.stat().st_size,'embedded_files':len(attachments)}))


if __name__=='__main__':build()
