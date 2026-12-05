"""Render the Chinese report from its TeX source without a local TeX distribution.

Requires reportlab and a CJK TrueType font. This renderer supports the small,
explicit TeX subset used by FINAL_PROJECT_REPORT.zh-CN.tex, not arbitrary TeX.
Alternatively compile the source with XeLaTeX and ctex.
"""
import argparse
import html
import re
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--font', default='C:/Windows/Fonts/simsun.ttc')
parser.add_argument('--output', type=Path, default=ROOT/'FINAL_PROJECT_REPORT.zh-CN.pdf')
args = parser.parse_args()
pdfmetrics.registerFont(TTFont('CJK', args.font))
pdfmetrics.registerFontFamily('CJK', normal='CJK', bold='CJK', italic='CJK', boldItalic='CJK')
ink=colors.HexColor('#153D52')
body=ParagraphStyle('body',fontName='CJK',fontSize=10.2,leading=16,spaceAfter=6,wordWrap='CJK')
heading=ParagraphStyle('heading',parent=body,fontSize=15,leading=21,spaceBefore=9,spaceAfter=8,textColor=ink,keepWithNext=True)
small=ParagraphStyle('small',parent=body,fontSize=8.2,leading=12)
title=ParagraphStyle('title',parent=heading,fontSize=28,leading=34)
story=[]
repo='https://github.com/linuslin0516/ResearchPilot'
citations={'rag':'1','dpr':'2','rrf':'3','qasper':'4','litsearch':'5','acl':'6'}

def inline(s):
    s=s.replace(r'\repo',repo).replace(r'\branch',repo+'/tree/Michael')
    s=s.replace(r'\%', '%').replace(r'\_', '_').replace(r'B\"uttcher','Büttcher')
    s=re.sub(r'\$\\rightarrow\$', '→', s)
    s=re.sub(r'\\cite\{([^}]+)\}',lambda m:'['+citations[m[1]]+']',s)
    s=s.replace(r'\ref{fig:flow}','1')
    links=[]
    def link(m):
        links.append('<link href="'+html.escape(m[1],quote=True)+'" color="#153D52">'+html.escape(m[2])+'</link>')
        return f'LINKPLACEHOLDER{len(links)-1}END'
    s=re.sub(r'\\href\{([^}]+)\}\{([^}]+)\}',link,s)
    s=re.sub(r'\\textbf\{([^}]+)\}',r'\1',s)
    s=s.replace(r'\quad',' ').replace(r'\\',' ').replace('~',' ')
    if '\\' in s:raise ValueError('Unsupported TeX: '+s)
    s=html.escape(s)
    for i,v in enumerate(links):s=s.replace(f'LINKPLACEHOLDER{i}END',v)
    return s

def para(s,style=body):return Paragraph(inline(s.strip()),style)

story += [para('ResearchPilot',title),para('面向NLP论文的有据问答',heading),
          para('Yen-Wei Lin、Chen-Yen Wu、Zhenyu Wang · 2026年12月'),
          para('美国东北大学，Khoury计算机科学学院'),
          para(r'\href{\branch}{项目仓库与提交分支} · \href{https://researchpilot-34-71-254-105.sslip.io/}{GCP演示入口}'),Spacer(1,8)]
text=(ROOT/'FINAL_PROJECT_REPORT.zh-CN.tex').read_text(encoding='utf-8')
text=text[text.index(r'\section{'):text.index(r'\end{document}')]
blocks=re.split(r'\n\s*\n',text)
section=0
for block in blocks:
    block=block.strip()
    if not block:continue
    if block.startswith(r'\newpage'):
        story.append(PageBreak());block=block[len(r'\newpage'):].strip()
        if not block:continue
    if block.startswith(r'\begin{figure}'):
        rows=re.findall(r'^\\fcolorbox\{ink\}\{white\}\{([^\n]+?)\}(?:\\\\[^\n]*)?$',block,re.M)
        assert len(rows)==4, 'The system diagram must contain all four stages'
        flow=[]
        for i,row in enumerate(rows):
            if i:flow.append([para('↓')])
            flow.append([para(row)])
        table=Table(flow,colWidths=[475]);table.setStyle(TableStyle([('BOX',(0,0),(-1,-1),.7,ink),('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#F3F7F9')),('LEFTPADDING',(0,0),(-1,-1),12),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
        story.append(table)
        story.append(para('图1：'+re.search(r'\\caption\{([^}]+)\}',block)[1],small));continue
    if block.startswith(r'\begin{center}'):
        rows=[]
        for line in block.splitlines():
            if '&' in line:rows.append([para(c,small) for c in line.rstrip('\\').split('&')])
        table=Table(rows,colWidths=[241,111,135],repeatRows=1)
        table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#E8F0F4')),('LINEBELOW',(0,0),(-1,0),.7,ink),('LINEBELOW',(0,-1),(-1,-1),.7,ink),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
        story += [table,Spacer(1,10)];continue
    if block.startswith(r'\begin{thebibliography}'):
        story.append(para('参考文献',heading))
        for key,item in re.findall(r'\\bibitem\{([^}]+)\} (.*)',block):story.append(para('['+citations[key]+'] '+item,small))
        continue
    match=re.match(r'\\section\{([^}]+)\}\s*',block)
    if match:
        section+=1;story.append(para(str(section)+'. '+match[1],heading));block=block[match.end():]
    if block:story.append(para(block))

def footer(canvas,doc):
    canvas.setFont('CJK',8);canvas.setFillColor(ink)
    canvas.drawString(60,765,'CS 6120 自然语言处理 · ResearchPilot')
    canvas.drawRightString(552,28,str(doc.page))

doc=SimpleDocTemplate(str(args.output),pagesize=letter,rightMargin=60,leftMargin=60,topMargin=52,bottomMargin=48,title='ResearchPilot：面向NLP论文的有据问答',author='Yen-Wei Lin, Chen-Yen Wu, Zhenyu Wang')
doc.build(story,onFirstPage=footer,onLaterPages=footer)
print(args.output)
