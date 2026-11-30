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
styles.add(ParagraphStyle('BodyTR',fontName='Arial',fontSize=9,leading=14,spaceAfter=7,textColor=colors.HexColor('#243447')))
styles.add(ParagraphStyle('H1TR',fontName='Arial-Bold',fontSize=20,leading=25,spaceAfter=15,keepWithNext=True,textColor=colors.HexColor('#133443')))
styles.add(ParagraphStyle('H2TR',fontName='Arial-Bold',fontSize=13,leading=18,spaceBefore=14,spaceAfter=8,keepWithNext=True,textColor=colors.HexColor('#1b6674')))
styles.add(ParagraphStyle('H3TR',fontName='Arial-Bold',fontSize=10,leading=14,spaceBefore=10,spaceAfter=6,keepWithNext=True))
styles.add(ParagraphStyle('SmallTR',fontName='Arial',fontSize=7,leading=10,spaceAfter=6,textColor=colors.HexColor('#53657a')))
styles.add(ParagraphStyle('CodeTR',fontName='Consolas',fontSize=5.8,leading=7.5,spaceAfter=0))
styles.add(ParagraphStyle('CellTR',fontName='Arial',fontSize=6.4,leading=9))
story=[]
W=A4[0]-84


def p(text,style='BodyTR'):
    story.append(Paragraph(html.escape(str(text)),styles[style]))


def table(rows,widths=None,small=False):
    cellstyle=styles['CellTR' if small else 'SmallTR']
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
            flush();level=len(line)-len(line.lstrip('#'));p(line.lstrip('# '),'H1TR' if level==1 else 'H2TR')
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
    canvas.drawString(42,24,'PuzzleLink-R  /  CSE 476/575  /  Yerel prototip ve tekrarlanabilir deney')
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
    p('PUZZLELINK-R','H1TR')
    p('Kablosuz Robot Ajanları için Görev Farkındalıklı Mesaj Planlama ve Yeniden İletim','H2TR')
    p('CSE 476/575 Wireless Communications - Güz 2026')
    p('Yazılım, deney ve iki bilgisayar çalışma kılavuzu | 30 Kasım 2026')
    for member in ('Mesut Hakan Taşkıner - 254201001059','Sertuğ Kumru - 254201001048','Seda Nur Kılıç - 254201001066'):p(member)
    story.append(Spacer(1,12))
    p('Çalışma kapsamı','H2TR')
    p('Bu rapor yerel simülasyonu ve ayrı UDP planlayıcı sürecine sahip iki bilgisayar modunu açıklar. İki süreçli çalışma gerçek UDP ile aynı makinede sınandı. İki fiziksel laptop ve telefon hotspot üzerinden ölçüm henüz yapılmadı. Robot özelindeki sanal kayıp/gecikme kapatılabilir. Kod, ölçüm tanımları ve fiziksel deney için çalıştırılabilir komutlar birlikte sunulur.')
    p('Özet','H2TR')
    p(f'Üç robotlu A* simülasyonunda dört yöntem {result["metadata"]["n_runs"]} koşulda karşılaştırıldı. Harita, ağ ve görev koşulları eşleştirildi. PuzzleLink-R için FIFO’ya göre görev süresindeki azalma %{improvement:.2f}, tekrar gözlem sayısındaki azalma %{reduction:.2f}, toplam bayt farkı %{byte_delta:+.2f} oldu. Negatif bayt farkı azalmadır. Ek 180 koşulda aynı çift/adaptif mekanizma öğrenilmiş, heuristic ve sıfır faydayla karşılaştırıldı.')
    p(f'Son test haritalarında model MAE={meta["validation_mae_steps"]:.4f}, sıfır model MAE={meta["zero_predictor_mae"]:.4f} adımdır. Model RMSE={meta["validation_rmse_steps"]:.4f}, sıfır model RMSE={meta["zero_predictor_rmse"]:.4f}, R²={meta["validation_r2"]:.4f} oldu. MAE ölçütünde sıfır model daha iyidir. Öğrenilmiş görev skorunun yararı ayrı ağ deneyleriyle değerlendirilir; tek başına bir doğruluk ölçütünden üstünlük sonucu çıkarılmaz. Ana deney {result["metadata"]["independent_map_seeds"]} bağımsız map seed içerir.')
    p('Okuma haritası','H2TR')
    p('Önce mimari ve gerçek deney sonuçları, ardından yöntem tanımları ve tüm kısıtların izlenebilirliği sunulur. Ek A bütün ham deney satırlarını, Ek B kaynak kodlarını içerir. CSV, tam JSON sonuçları, eğitilmiş model ve eğitim/validasyon verisi PDF içine ayrıca dosya olarak gömülüdür. Ekip katkı dağılımı ve öğretim üyesi onayı doğrulanmamıştır.')
    story.append(PageBreak())
    p('Sistem mimarisi ve yerel uyarlama','H1TR')
    img=ROOT/'PuzzleLink-R-Original-Figure.png'
    if img.exists():
        image=Image(str(img));image.drawWidth=W;image.drawHeight=W*image.imageHeight/image.imageWidth;story.append(image)
    p('Şekil: orijinal önerinin iki laptop hedef mimarisi. Yerel mod aynı süreçte iki soket, uzak mod ayrı planlayıcı süreci kullanır. İkinci süreç gerçek dünya haritasını görmez. Fiziksel Wi-Fi/hotspot deneyi için tam yönergeler bu rapordadır; ölçümün yapıldığı iddia edilmez.','SmallTR')
    p('Yerel çalıştırma','H2TR')
    for command in ['python -m pip install -r requirements.txt','python run.py','python scripts/run_tests.py','python -m puzzlelink.train','python -m puzzlelink.experiments --repeats 10','python scripts/run_ablation.py','python scripts/smoke_http.py --remote','python scripts/build_report.py']:
        p(command,'SmallTR')
    p('Arayüz: http://127.0.0.1:8765. Start.cmd dosyası da uygulamayı açar. Arayüzde robotların konum/rota/hedefleri, bireysel haritaları, kanal kaybı, kuyruk, ACK ve kayıp olayları, bütçe ve yöntem karşılaştırmaları gösterilir. Port doluysa --port 8766 --open ile başlatılabilir.')
    p('Doğrulama','H2TR')
    p(f'{python_tests} Python ve {js_tests} JavaScript testi geçti. A* bağımsız BFS ile karşılaştırılır; robot bilgisi, görev üretimi, bütçe, ACK/TTL/tekrar, split ve kayıtlı model metrikleri sınanır. Uzak protokol için HMAC, parçaların sırasız/duplicate gelişi, boyut/bellek limitleri, RPC tekrarında tek karar, gerçek UDP DATA/ACK, bağlantı hatasında reset ve oturum kapanışı sınanır. DOM/canvas testleri üç robotun çizimini, kontrolleri ve uzak mod etiketini denetler. Yerel ve uzak HTTP akışı ayrıca sınanmıştır. İki bağımsız süreçte sekiz tam koşulun görevleri tamamlandı.')
    p('Görsel doğrulama sınırı: native tarayıcı aracı bu Windows tarayıcısında URL denetimini desteklemediği için durdu. Canlı arayüzün piksel seviyesinde görsel olarak incelendiği iddia edilmez. JavaScript DOM/canvas ve HTTP işlev kontrolleri geçti. PDF sayfaları render edilerek ayrıca incelenir.')
    story.append(PageBreak())
    p('Gerçek deney sonuçları','H1TR')
    table([['Yöntem','Başarı','Süre (adım)','Toplam KiB','DATA+ACK KiB','Tekrar','Karar ms']]+[
        [r['label'],f'{r["completion_rate"]*100:.1f}%',f'{r["penalized_completion_time"]:.2f}',f'{r["bytes_total"]/1024:.2f}',f'{(r["data_bytes"]+r["ack_bytes"])/1024:.2f}',f'{r["retransmissions"]:.2f}',f'{r["decision_ms_mean"]:.2f}'] for r in summary.values()],
        [120,44,58,67,81,54,47],True)
    p(f'Her yöntem {full["n"]} koşulda çalıştı. Ortalama süre tamamlanmayan robotları 150 adımla cezalandırır. Toplam aktarım durum raporları dahil JSON + IPv4/UDP başlıklarıdır. 1 KiB=1024 bayt. UI kısaca KB etiketini kullanır. Karar gecikmesi ortalama duvar saatidir, simülasyon gecikmesi değildir.','SmallTR')
    chart(summary,'penalized_completion_time','Ortalama görev süresi (adım, düşük daha iyi)')
    chart(summary,'bytes_total','Toplam iletişim (KiB, düşük daha iyi)',1024)
    table([['Yöntem','FIFO süre farkı','%95 seed bootstrap','Daha hızlı / yavaş / eşit']]+[
        [r['label'],f'{r["penalized_completion_time_delta_fifo"]:.3f}',
         f'[{r["penalized_completion_time_delta_ci95"][0]:.3f}, {r["penalized_completion_time_delta_ci95"][1]:.3f}]',
         f'{r["faster_than_fifo_cases"]} / {r["slower_than_fifo_cases"]} / {r["n"]-r["faster_than_fifo_cases"]-r["slower_than_fifo_cases"]}'] for r in summary.values()],
         [155,75,130,111],True)
    p(f'Güven aralıkları {result["metadata"]["independent_map_seeds"]} bağımsız seed cluster üzerinden hesaplanır. Harita, görev ve kanal/bütçe koşulları aynı seed içinde birlikte yeniden örneklenir. Aralıklar bu harita dağılımına ilişkindir; fiziksel Wi-Fi genellemesi değildir.')
    table([['Yöntem','Zamanında teslim %','Faydalı/zamanında gözlem','Faydalı paket','Çift karar']]+[
        [r['label'],f'{r["timely_delivery_rate"]*100:.2f}',f'{r.get("useful_timely_updates",0):.2f}',f'{r.get("useful_deliveries",0):.2f}',f'{r["pair_actions"]:.2f}'] for r in summary.values()],
        [130,80,110,75,76],True)
    p('Maliyet ve olumsuz sonuçlar','H2TR')
    p(f'PuzzleLink-R, {full["n"]} koşulun {full["faster_than_fifo_cases"]} tanesinde FIFO’dan daha hızlı, {full["slower_than_fifo_cases"]} tanesinde daha yavaş, kalanında eşittir. Ortalama görev süresi FIFO={base["penalized_completion_time"]:.3f}, PuzzleLink-R={full["penalized_completion_time"]:.3f} adımdır. Toplam iletişim FIFO={base["bytes_total"]/1024:.2f}, PuzzleLink-R={full["bytes_total"]/1024:.2f} KiB olmuştur. Durum raporları bu toplama dahildir. Yalnız DATA/ACK tasarrufu tüm sistem maliyetini açıklamaz.')
    p(f'Çiftli/sabit tekrar yöntemi {summary["pair_fixed"]["penalized_completion_time"]:.3f} adım ve {summary["pair_fixed"]["bytes_total"]/1024:.2f} KiB, tekli/adaptif yöntem {summary["single"]["penalized_completion_time"]:.3f} adım ve {summary["single"]["bytes_total"]/1024:.2f} KiB ortalamalarına sahiptir. Yöntem seçimi görev zamanı, bayt ve karar gecikmesi birlikte değerlendirilerek yapılmalıdır.')
    key=lambda r:tuple(r[k] for k in ('seed','layout','loss','delay','budget','tasks'))
    fifo={key(r):r for r in result['runs'] if r['method']=='fifo'}
    slow=[r for r in result['runs'] if r['method']=='puzzlelink' and fifo[key(r)]['penalized_completion_time']<r['penalized_completion_time']]
    if slow:
        table([['FIFO’nun daha hızlı olduğu koşullar','Kayıp','Gecikme','Bütçe','PuzzleLink süre']]+[[f'{r["seed"]} / {r["layout"]} / {r["tasks"]}',r['loss'],r['delay'],r['budget'],f'{r["penalized_completion_time"]:.3f}'] for r in slow],[190,55,60,60,106],True)
    p('Model doğrulaması','H2TR')
    table([['Ölçüm','Değer'],['Eğitim örneği',meta['train_samples']],['Doğrulama örneği',meta['validation_samples']],['Pozitif / negatif eğitim etiketi',f'{meta["positive_labels"]} / {meta["negative_labels"]}'],['Doğrulama MAE',f'{meta["validation_mae_steps"]:.6f} adım'],['Sıfır kestirici MAE',f'{meta["zero_predictor_mae"]:.6f} adım'],['Doğrulama R²',f'{meta["validation_r2"]:.6f}']],[260,211])
    p(f'Son test RMSE: model {meta["validation_rmse_steps"]:.6f}, sıfır {meta["zero_predictor_rmse"]:.6f}. Model kalibrasyon kümesinde seçildi; son test ve deney seed’leri seçime girmedi. Etiketler çoğunlukla sıfırdır. MAE, RMSE ve görev performansı farklı amaçları ölçer. Son test MAE’sinde sıfır model daha iyidir; bu zayıflık giderilmiş gibi sunulmaz.')
    ablation=json.loads((ROOT/'results/ablation.json').read_text(encoding='utf-8'))
    p('Öğrenilmiş skorun kontrol deneyi','H2TR')
    table([['Fayda politikası','Süre (adım)','Toplam KiB','Tekrar','Faydalı gözlem']]+[
        [name,f'{r["penalized_completion_time"]:.3f}',f'{r["bytes_total"]/1024:.2f}',f'{r["retransmissions"]:.2f}',f'{r["useful_timely_updates"]:.2f}'] for name,r in ablation['summary'].items()],[130,85,90,70,96],True)
    p('180 koşulda aynı çift/adaptif mekanizma korunur; yalnız fayda skoru değişir. Öğrenilmiş ve heuristic skorların üstün olduğu ölçütler ayrı okunmalıdır. Bu kontrol, görev zamanı kazancının bütünüyle ML’den geldiği iddiasını sınırlar. Sıfır skor yöntemi DATA göndermeden yalnız yerel algıyla hareket eder.')
    auditfile=ROOT/'results/pair_audit.json'
    if auditfile.exists():
        audit=json.loads(auditfile.read_text(encoding='utf-8'))
        p('Çift faydası için karşıolgusal kontrol','H2TR')
        if audit['found']:
            p(f'Bağımsız denetim aramasında seed={audit["seed"]}, tick={audit["tick"]}, konum={audit["pos"]}, hedef={audit["goal"]}, hücreler={audit["cells"]} için tekli faydalar {audit["single_utilities"]}, çift faydası {audit["pair_utility"]} adım bulundu. Çift faydası ile teklerin toplamı farkı {audit["synergy"]} adımdır. Bu örnek görev faydasının toplamsal olmak zorunda olmadığını gösterir. Öğrenilmiş modelin bu örneği veya her sinerjiyi doğru seçtiğini kanıtlamaz.')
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
    p('Ek A - Bütün ham deney koşulları','H1TR')
    p('Tam alanlar PDF içindeki experiments.json ve runs.csv dosyalarında da mevcuttur. Bütün ana deney satırları aşağıdadır. W=warehouse, M=maze, S=scattered; F=fifo, S=single, P=pair_fixed, R=puzzlelink. Görev C=corners, R=random. Ek kontrol ve uzak deneylerin tüm ham JSON dosyaları da PDF içinde gömülü results.zip dosyasındadır.','SmallTR')
    rows=[['#','Yön.','Seed/map','Görev','p','D','B','Başarı','Süre','Bayt','Retry','ms']]
    for i,r in enumerate(result['runs'],1):
        rows.append([i,{'fifo':'F','single':'S','pair_fixed':'P','puzzlelink':'R'}[r['method']],f'{r["seed"]}/{r["layout"][0].upper()}',r['tasks'][0].upper(),r['loss'],r['delay'],r['budget'],f'{r["completion_rate"]:.2f}',f'{r["penalized_completion_time"]:.2f}',r['bytes_total'],r['retransmissions'],f'{r["decision_ms_mean"]:.2f}'])
    table(rows,[24,24,56,35,26,20,32,40,42,58,36,38],True)
    story.append(PageBreak())
    p('Ek B - Uygulamanın bütün kaynak kodları','H1TR')
    p('Aşağıdaki ek, bu raporun üretildiği andaki Python, HTML, CSS, JavaScript, başlatıcı ve bağımlılık dosyalarını içerir. Uzun satırlar yalnız sayfa genişliği için görsel olarak bölünür. Makine tarafından tekrar çalıştırılacak kaynaklar proje klasöründe bulunur. Model ve veri artefaktları PDF’ye gömülüdür.','SmallTR')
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
        p(str(path.relative_to(ROOT)).replace('\\','/'),'H2TR')
        lines=[]
        for line in path.read_text(encoding='utf-8').splitlines():
            lines.extend(textwrap.wrap(line,width=112,expand_tabs=True,replace_whitespace=False,drop_whitespace=False) or [''])
        # Small chunks allow natural pagination while retaining source text.
        for offset in range(0,len(lines),55):
            story.append(Preformatted('\n'.join(lines[offset:offset+55]),styles['CodeTR']))
    target=OUT/'PuzzleLink-R-Final-Report.pdf'
    draft=OUT/'report-unattached.pdf'
    doc=SimpleDocTemplate(str(draft),pagesize=A4,rightMargin=42,leftMargin=42,topMargin=42,bottomMargin=48,
        title='PuzzleLink-R - Yerel Prototip ve Deney Raporu',author='PuzzleLink-R Team')
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    pdf=pymupdf.open(draft)
    page_texts=[' '.join(page.get_text().split()) for page in pdf]
    outline=[(1,'Özet','PUZZLELINK-R'),
        (1,'Sistem mimarisi','Sistem mimarisi ve yerel uyarlama'),
        (1,'Ana deney sonuçları','Gerçek deney sonuçları'),
        (1,'Model ve ML kontrol deneyi','Öğrenilmiş skorun kontrol deneyi'),
        (1,'Operating and two-computer guide','PuzzleLink-R: detailed operating and experiment guide'),
        (2,'Two-computer startup commands','11. Starting two computers: complete commands'),
        (2,'Measured two-computer experiments','13. Measured two-computer experiments'),
        (1,'Methodology and measurement contract','Methodology and measurement contract'),
        (1,'Course and proposal requirements','Requirements and implementation status'),
        (1,'Demonstration and presentation','Live demonstration and presentation preparation'),
        (1,'Ek A: bütün ham deney koşulları','Ek A - Bütün ham deney koşulları'),
        (1,'Ek B: bütün kaynak kodları','Ek B - Uygulamanın bütün kaynak kodları')]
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
