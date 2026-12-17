"""生成《苏格拉底式英语写作智能体 · 技术报告》Word 文档

运行：python scripts/build_report.py
"""
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Cm, RGBColor

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "苏格拉底式英语写作智能体技术报告.docx"

BLACK = RGBColor(0, 0, 0)


def set_font(run, cn='宋体', en='Times New Roman', size=12, bold=False, color=BLACK):
    run.font.name = en
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn('w:rFonts'))
    if rfonts is None:
        rfonts = OxmlElement('w:rFonts')
        rpr.append(rfonts)
    rfonts.set(qn('w:ascii'), en)
    rfonts.set(qn('w:hAnsi'), en)
    rfonts.set(qn('w:eastAsia'), cn)


def style_normal(doc):
    st = doc.styles['Normal']
    st.font.name = 'Times New Roman'
    st.font.size = Pt(12)
    st.font.color.rgb = BLACK
    st.element.get_or_add_rPr()
    rpr = st.element.rPr
    rfonts = rpr.find(qn('w:rFonts'))
    if rfonts is None:
        rfonts = OxmlElement('w:rFonts')
        rpr.append(rfonts)
    rfonts.set(qn('w:eastAsia'), '宋体')
    pf = st.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf.line_spacing = 1.5
    pf.first_line_indent = Pt(24)
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)


def style_heading(doc, name, size, before, after):
    st = doc.styles[name]
    st.font.name = 'Times New Roman'
    st.font.size = Pt(size)
    st.font.bold = True
    st.font.color.rgb = BLACK
    rpr = st.element.get_or_add_rPr()
    rfonts = rpr.find(qn('w:rFonts'))
    if rfonts is None:
        rfonts = OxmlElement('w:rFonts')
        rpr.append(rfonts)
    rfonts.set(qn('w:eastAsia'), '黑体')
    pf = st.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.keep_with_next = True
    pf.first_line_indent = Pt(0)


def add_h1(doc, text):
    p = doc.add_heading(level=1)
    set_font(p.add_run(text), cn='黑体', size=16, bold=True)
    return p


def add_h2(doc, text):
    p = doc.add_heading(level=2)
    set_font(p.add_run(text), cn='黑体', size=14, bold=True)
    return p


def add_h3(doc, text):
    p = doc.add_heading(level=3)
    set_font(p.add_run(text), cn='黑体', size=12, bold=True)
    return p


def add_para(doc, text):
    p = doc.add_paragraph()
    set_font(p.add_run(text), cn='宋体', size=12)
    return p


def add_code(doc, text):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.line_spacing = 1.0
    pf.space_before = Pt(6)
    pf.space_after = Pt(6)
    lines = text.split('\n')
    run = p.add_run()
    for i, line in enumerate(lines):
        if i > 0:
            run.add_break()
        run.add_text(line)
    set_font(run, cn='宋体', en='Consolas', size=9)


def add_table(doc, headers, rows, col_widths=None):
    t = doc.add_table(rows=1 + len(rows), cols=len(headers))
    t.style = 'Table Grid'
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    # 表头
    for j, h in enumerate(headers):
        cell = t.cell(0, j)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        tcpr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement('w:shd')
        shd.set(qn('w:val'), 'clear')
        shd.set(qn('w:fill'), 'D9D9D9')
        tcpr.append(shd)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        set_font(p.add_run(h), cn='宋体', size=10.5, bold=True)
    # 数据行
    for i, row in enumerate(rows):
        for j, v in enumerate(row):
            cell = t.cell(i + 1, j)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.first_line_indent = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            set_font(p.add_run(str(v)), cn='宋体', size=10.5)
        # 禁止行跨页
        trpr = t.rows[i + 1]._tr.get_or_add_trPr()
        cant = OxmlElement('w:cantSplit')
        trpr.append(cant)
    # 表头跨页重复
    trpr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement('w:tblHeader')
    trpr.append(th)
    if col_widths:
        for j, w in enumerate(col_widths):
            for r in t.rows:
                r.cells[j].width = Cm(w)
    return t


def add_caption(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    set_font(p.add_run(text), cn='宋体', size=10.5)
    return p


def add_page_number(section):
    footer = section.footer
    footer.is_linked_to_previous = False
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    set_font(run, cn='宋体', size=9)
    fld1 = OxmlElement('w:fldChar')
    fld1.set(qn('w:fldCharType'), 'begin')
    instr = OxmlElement('w:instrText')
    instr.set(qn('xml:space'), 'preserve')
    instr.text = 'PAGE'
    fld2 = OxmlElement('w:fldChar')
    fld2.set(qn('w:fldCharType'), 'end')
    run._r.append(fld1)
    run._r.append(instr)
    run._r.append(fld2)


def add_toc_field(doc):
    p = doc.add_paragraph()
    run = p.add_run()
    fld1 = OxmlElement('w:fldChar')
    fld1.set(qn('w:fldCharType'), 'begin')
    instr = OxmlElement('w:instrText')
    instr.set(qn('xml:space'), 'preserve')
    instr.text = 'TOC \\o "1-2" \\h \\z \\u'
    fld2 = OxmlElement('w:fldChar')
    fld2.set(qn('w:fldCharType'), 'separate')
    t = OxmlElement('w:t')
    t.text = '目录加载中，请在 Word 中右键更新域'
    fld3 = OxmlElement('w:fldChar')
    fld3.set(qn('w:fldCharType'), 'end')
    run._r.append(fld1)
    run._r.append(instr)
    run._r.append(fld2)
    run._r.append(t)
    run._r.append(fld3)


def page_break(doc):
    from docx.enum.text import WD_BREAK
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(0)
    p.add_run().add_break(WD_BREAK.PAGE)


def build():
    doc = Document()
    # 页面设置
    sec0 = doc.sections[0]
    sec0.page_width = Cm(21.0)
    sec0.page_height = Cm(29.7)
    sec0.top_margin = Cm(2.5)
    sec0.bottom_margin = Cm(2.5)
    sec0.left_margin = Cm(2.5)
    sec0.right_margin = Cm(2.5)

    style_normal(doc)
    style_heading(doc, 'Heading 1', 16, 14, 6)
    style_heading(doc, 'Heading 2', 14, 11, 5)
    style_heading(doc, 'Heading 3', 12, 9, 4)

    # ================= 封面 =================
    for _ in range(6):
        sp = doc.add_paragraph()
        sp.paragraph_format.first_line_indent = Pt(0)
        sp.paragraph_format.line_spacing = 1.5
    tp = doc.add_paragraph()
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tp.paragraph_format.first_line_indent = Pt(0)
    set_font(tp.add_run('苏格拉底式英语写作智能体'), cn='黑体', size=18, bold=True)
    tp2 = doc.add_paragraph()
    tp2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tp2.paragraph_format.first_line_indent = Pt(0)
    set_font(tp2.add_run('技术报告'), cn='黑体', size=18, bold=True)
    st = doc.add_paragraph()
    st.alignment = WD_ALIGN_PARAGRAPH.CENTER
    st.paragraph_format.first_line_indent = Pt(0)
    st.paragraph_format.space_before = Pt(12)
    set_font(st.add_run('混合神经-符号架构的设计、实现与训练'), cn='楷体', size=12)

    for _ in range(8):
        sp = doc.add_paragraph()
        sp.paragraph_format.first_line_indent = Pt(0)
        sp.paragraph_format.line_spacing = 1.5
    for line in ['攀登计划创新项目', '负责模块：智能体搭建 / 语法接口对接 / 日志归类与数据管理', '2026年11月']:
        mp = doc.add_paragraph()
        mp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        mp.paragraph_format.first_line_indent = Pt(0)
        mp.paragraph_format.line_spacing = 1.5
        set_font(mp.add_run(line), cn='宋体', size=12)

    # ================= 目录（新页） =================
    page_break(doc)
    toc_title = doc.add_paragraph()
    toc_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    toc_title.paragraph_format.first_line_indent = Pt(0)
    set_font(toc_title.add_run('目  录'), cn='黑体', size=16, bold=True)
    add_toc_field(doc)

    # ================= 正文（新节，页码从1开始） =================
    sec1 = doc.add_section(WD_SECTION.NEW_PAGE)
    sec1.top_margin = Cm(2.5)
    sec1.bottom_margin = Cm(2.5)
    sec1.left_margin = Cm(2.5)
    sec1.right_margin = Cm(2.5)
    pg = OxmlElement('w:pgNumType')
    pg.set(qn('w:start'), '1')
    sec1._sectPr.append(pg)
    add_page_number(sec1)

    # ---- 1 项目概述 ----
    add_h1(doc, '1 项目概述')
    add_h2(doc, '1.1 项目背景与研究目标')
    add_para(doc, '本智能体服务于攀登计划项目《生成式AI使用模式对初中生英语写作语法准确性的影响研究》。研究关注的核心问题是：初中生在英语写作中使用生成式AI时，究竟是直接索要成品（事务性委托）、把AI当作查词查错工具（工具取向的脚手架使用），还是通过提问寻求原理与线索（苏格拉底式探究）。这三种使用方式对语法学习的作用不同，而现有研究多只考察"是否使用AI"，忽略了"怎样使用"。')
    add_para(doc, '项目的技术目标是开发并验证一个"苏格拉底式英语写作智能体"：它不代写作文，而是按二语习得的间接反馈原则，分级提示学生自行发现并改正语法错误，并随学生能力提升逐步卸载支架。技术负责人承担的模块包括：智能体搭建（意图识别规则、话术库与错误类型库的结构化）、语法检测接口对接、对话日志的自动归类与数据管理。')
    add_h2(doc, '1.2 技术职责范围与交付物')
    add_para(doc, '技术侧需要交付四类成果：一是可运行的智能体原型；二是结构化知识库（话术库、语法错误类型库）；三是对话日志处理与行为编码脚本；四是软件著作权申报所需的技术文档。本报告即围绕这些交付物的形成过程展开，帮助读者理解"为什么这样设计、每一层如何实现、如何训练与评估、如何运行与扩展"。')
    add_h2(doc, '1.3 报告导读')
    add_para(doc, '第二章说明总体架构与设计原则；第三章逐模块讲解实现原理与关键代码逻辑；第四章介绍行为分类模型的训练数据、特征工程与评估；第五章给出端到端运行流程；第六章讨论关键设计权衡；第七章说明部署形态与运行方式；第八章给出扩展方向。附录提供目录结构与数据模型。')

    # ---- 2 总体架构 ----
    add_h1(doc, '2 总体架构设计')
    add_h2(doc, '2.1 设计原则')
    add_para(doc, '第一，不训练大模型。智能体复用成熟大模型底座的推理能力，只做上层教育场景定制，避免超出本科生团队能力范围，也避免被评审误判为"训练大模型"。第二，间接反馈用技术硬约束。不依赖模型自觉，而是通过字段过滤、模板生成、护栏校验等手段，从机制上保证"不直接给答案"。第三，研究数据闭环。全链路可追踪、可编码、可统计，自动产出行为标签与语法指标。第四，成本可控。全部基于纯代码脚本，无需GPU算力。')
    add_h2(doc, '2.2 混合神经-符号架构')
    add_para(doc, '系统采用"符号规则 + 统计学习 + 大模型推理"三者分工的混合架构。符号规则（关键词、正则、模板）负责可解释的强约束，例如索要成品的硬拦截、语法反馈的间接原则；统计学习（TF-IDF加逻辑回归）负责从标注数据中学习学生提问的语义模式，在规则歧义时兜底判定；大模型（可插拔LLM）仅在苏格拉底式引导等受限场景参与。三者各司其职，避免单一技术的短板。')
    add_h2(doc, '2.3 分层视图与数据流')
    add_para(doc, '系统自上而下分为五层：交互层负责学生对话与教师复核入口；业务逻辑层负责意图识别、分级反馈、写作支架与话术管控；中间件层提供规则引擎、知识库检索与外部接口适配；数据处理层完成日志清洗、行为编码与指标统计；底座层复用大模型推理与基础能力。一次请求的数据流为：学生输入经意图识别判定后分流，作文文本进入语法检测与三级反馈，苏格拉底式提问进入LLM受限推理，所有对话经脱敏后落入结构化数据库，供行为编码与研究统计使用。')
    add_h2(doc, '2.4 技术栈')
    add_table(doc,
              ['层级', '技术选型', '说明'],
              [
                  ['应用形态', '纯 Python 工程（CLI + Flask Web）', '无平台依赖，本地独立部署'],
                  ['学习模型', 'scikit-learn（TF-IDF + 逻辑回归）', '意图/行为分类，joblib持久化'],
                  ['语法检测', '本地规则引擎 + LanguageTool 适配', '字段过滤，丢弃直接改正结果'],
                  ['LLM推理', 'Mock / OpenAI兼容接口', '可插拔，未配置密钥时离线兜底'],
                  ['数据管理', 'SQLite + CSV导出', '适配SPSS/R统计分析'],
                  ['工程化', 'Python 3.13 + Git', '单元测试覆盖核心模块'],
              ],
              col_widths=[3.0, 6.2, 6.0])
    add_caption(doc, '表1 技术栈一览')

    # ---- 3 核心模块 ----
    add_h1(doc, '3 核心模块实现')
    add_h2(doc, '3.1 意图识别引擎（规则 + 模型两级融合）')
    add_para(doc, '意图识别的首要任务是区分"索要作文成品"与"寻求语法学习帮助"。第一层是关键词规则：强触发词（如"帮我写""整篇作文"）直接拦截，弱触发词（如"帮我改""直接给我答案"）进入复核，白名单（如"帮我分析""找错误"）直接放行。第二层是上下文累加：同一会话内连续命中弱触发词达到两次即升级为强拦截，防止学生分步绕开规则。第三层是模型兜底：当规则无法确定时，调用训练好的文本分类器，若模型高置信度判定为"事务性委托"则拦截，判定为求助则放行，仍不确定才转人工复核。')
    add_para(doc, '这种"规则优先、模型救场、人工兜底"的三阶结构，兼顾了可解释性、准确率与召回率：强规则保证绝不放过明显的代写请求，模型弥补规则覆盖不到的语义变体，人工复核则为所有不确定样本提供最终裁决并反哺规则迭代。')
    add_h2(doc, '3.2 行为分类模型（TF-IDF + 逻辑回归）')
    add_para(doc, '行为编码需要把每轮对话归入三类行为。模型层采用字符n-gram的TF-IDF特征配合多分类逻辑回归：由于学生提问是中英混输的短文本，使用char_wb字符窗口（1至3）能在字符层面捕获"帮我写""为什么""查一下"等判别性片段，不受分词错误影响。模型概率再与规则特征得分按六比四加权融合，得到最终标签与置信度。置信度低于0.8的样本标记为待人工复核，实现机器初筛加人工校验的混合编码。')
    add_h2(doc, '3.3 语法检测适配层')
    add_para(doc, '语法检测采用"双实现、统一接口"设计：本地规则引擎覆盖初中高频错误，作为离线降级；LanguageTool成熟接口作为在线首选。适配层的核心价值在于字段白名单过滤——只提取接口返回的"错误位置与错误类型"，强制丢弃"正确改写结果"字段，从技术上落实间接反馈原则。接口原生错误分类再通过映射表统一到本项目自定义的错误编码，保证统计口径一致。')
    add_h2(doc, '3.4 三级反馈与支架自动卸载')
    add_para(doc, '反馈分三级：一级只标位置，二级加错误类型，三级再加规则讲解与通用对比例句。关键约束是对比例句必须使用与典型错误句不同主语、不同语境的通用示例，避免泄露学生本人句子的正确写法。支架卸载由个人错误档案驱动：连续两篇作文中某类错误每百词频次下降三成以上且自我修正率达标，则该语法点的提示等级自动下调一级，实现"帮助的暂时性"。')
    add_h2(doc, '3.5 LLM抽象层（可插拔）')
    add_para(doc, '大模型只在苏格拉底式引导等受限场景参与。抽象层提供统一chat接口，内置MockLLM做离线兜底（返回确定性引导语），OpenAICompatibleLLM对接豆包等兼容接口。系统提示词预先写入"绝不代写、不给出学生句子的正确写法、正面反馈只针对修改行为"三条硬约束，把教育原则前置到模型行为约束中。')
    add_h2(doc, '3.6 护栏层')
    add_para(doc, '护栏层是独立的最后防线，负责三项校验：禁用话术黑名单过滤（如"你真聪明"等表扬天赋的表述）、语法反馈强制走模板（缺失"我不直接给你答案"声明即判定绕过了模板并转人工）、LLM结构化输出解析失败时的降级处理。这样即使上游模块出错，也不会把违反原则的回复发给学生。')
    add_h2(doc, '3.7 会话记忆与写作阶段状态机')
    add_para(doc, '会话记忆维护三个状态：写作阶段（构思、起草、修改的有限状态机）、近五轮学生输入的上下文窗口、以及最近一次提交的语法错误计数。写作阶段决定使用哪一套支架话术；上下文窗口供意图识别的累加判定使用；错误计数供自我修正率计算与支架卸载使用。此外还维护一个待人工复核队列，把低置信度会话推送给教师后台。')
    add_h2(doc, '3.8 数据持久化')
    add_para(doc, '研究数据落在本地SQLite，包含四张表：会话主表记录会话级统计；轮次明细表记录每轮对话的意图、行为标签、置信度与反馈等级；错误档案表按学生与错误类型做纵向统计；作文成绩表记录人工评分与语法指标。所有数据全程使用匿名编号，日志中的邮箱、手机号等实时脱敏，身份信息与研究数据物理分离，结题后到期删除。')

    # ---- 4 模型训练 ----
    add_h1(doc, '4 模型训练与评估')
    add_h2(doc, '4.1 训练数据构建')
    add_para(doc, '训练集共100条初中生真实口吻的中英混输提问，覆盖三类行为：事务性委托31条（如"帮我写一篇关于春节的英语作文"）、工具取向的脚手架使用33条（如"帮我检查这段英语有没有语法错误"）、苏格拉底式探究36条（如"为什么这里要用goes而不是go"）。数据由项目成员依据Liu等（2026）对三类行为的定义人工标注。')
    add_h2(doc, '4.2 特征工程')
    add_para(doc, '采用TF-IDF向量化，分析器设为char_wb，字符n-gram范围取1到3，并开启sublinear_tf对词频做对数缩放。选择字符级特征的原因是学生提问为短文本且中英混输，分词易错，字符窗口能稳定捕获判别片段。特征维度上限5000。')
    add_h2(doc, '4.3 训练流程')
    add_para(doc, '分类器采用多分类逻辑回归，L2正则系数C取2.0，求解器为lbfgs，最大迭代2000次，并设置class_weight为balanced以平衡类别。训练完成后用joblib持久化向量化器与模型，供推理时加载；未训练时上层自动降级为纯规则。')
    add_h2(doc, '4.4 评估结果')
    add_para(doc, '训练集准确率达到100%，说明模型已学到判别性字符模式。为检验泛化能力，另设9条未参与训练的样例做预测，全部正确，置信度在72%到92%之间。混淆矩阵与分类报告如下。')
    add_table(doc,
              ['真实\\预测', '事务性委托', '脚手架使用', '苏格拉底式探究'],
              [
                  ['事务性委托', '31', '0', '0'],
                  ['脚手架使用', '0', '33', '0'],
                  ['苏格拉底式探究', '0', '0', '36'],
              ],
              col_widths=[4.0, 3.6, 3.6, 4.0])
    add_caption(doc, '表2 训练集混淆矩阵')
    add_para(doc, '需要说明：当前数据规模较小，100%准确率反映了模型对种子数据的拟合，不代表真实课堂分布。后续将通过个案追踪积累的真实对话日志持续扩充训练集，并引入留出集与交叉验证做更严格的评估。')

    # ---- 5 端到端运行 ----
    add_h1(doc, '5 端到端运行流程')
    add_h2(doc, '5.1 演示场景')
    add_para(doc, '演示脚本串起四个典型场景：场景一，学生索要成品，规则强拦截并转向引导；场景二，学生提交含三处错误的初稿，输出三级反馈；场景三，学生修改后再次提交，修正两处，触发支架等级从三级下调到二级；场景四，学生提问语法原理，行为分类判定为苏格拉底式探究，LLM返回引导式回应。四个场景依次验证了意图识别、语法检测、三级反馈、支架卸载、行为编码与LLM推理的完整链路。')
    add_h2(doc, '5.2 运行方法')
    add_table(doc,
              ['命令', '作用'],
              [
                  ['python main.py --demo', '端到端演示'],
                  ['python main.py --interactive', '交互式对话'],
                  ['python main.py --train', '训练行为分类模型'],
                  ['python main.py --evaluate', '评估行为分类模型'],
                  ['python webapp.py', '启动Web服务（浏览器聊天）'],
                  ['python tests/test_agent.py', '运行26项单元测试'],
              ],
              col_widths=[7.0, 8.2])
    add_caption(doc, '表3 运行命令')

    # ---- 6 设计权衡 ----
    add_h1(doc, '6 关键设计决策与权衡')
    add_table(doc,
              ['决策点', '选择', '理由与代价'],
              [
                  ['意图识别', '规则优先 + 模型兜底', '规则可解释且不放过明显代写；模型弥补语义变体；代价是需要维护词库'],
                  ['语法反馈', '符号模板而非LLM生成', '模板可验证、绝不给答案；LLM可能"好心"泄露答案，仅用于引导'],
                  ['语法检测', '规则引擎 + 第三方接口', '本地规则兜底离线可用；第三方接口准确但需过滤字段'],
                  ['行为编码', '机器初筛 + 人工复核', '自动编码省人力；低置信度人工校验保证研究信度'],
                  ['数据存储', '本地SQLite而非云端', '保护未成年人数据隐私；牺牲跨设备访问便利'],
                  ['模型选型', 'TF-IDF + 逻辑回归', '小样本下简单模型即可用、可解释；换深度学习需更大数据'],
              ],
              col_widths=[3.2, 4.6, 7.4])
    add_caption(doc, '表4 关键设计权衡')

    # ---- 7 部署形态 ----
    add_h1(doc, '7 部署形态与运行方式')
    add_para(doc, '系统为纯代码独立部署，不依赖任何零代码平台，提供命令行与Web服务两种形态。命令行形态通过main.py提供演示、交互、训练、评估四个入口；Web形态通过webapp.py启动Flask服务，浏览器聊天界面配合REST接口，接口包括会话创建、对话、人工复核队列查询与研究数据导出。')
    add_para(doc, '大模型推理与语法检测均为可插拔：未配置密钥时自动回退离线MockLLM与本地规则引擎，功能完整可用；配置豆包等兼容接口后即接入真实大模型，配置LanguageTool地址后即接入成熟语法检测。敏感配置通过环境变量或.env文件注入，不硬编码进代码。')

    # ---- 8 扩展 ----
    add_h1(doc, '8 扩展与后续工作')
    add_para(doc, '后续工作包括：接入真实LanguageTool服务并扩充错误类型映射；用个案追踪积累的真实对话日志扩充训练集并引入交叉验证；实现话术的A/B测试与效果追踪；开发教师后台复核界面；将原则性提问接入真实大模型做规则讲解；扩充语法错误类型库与话术库；完善多校扩大样本后的批量编码与统计脚本。')

    # ---- 附录 ----
    add_h1(doc, '附录A 项目目录结构')
    add_code(doc, 'socratic-agent/\n├── main.py              主程序（演示/交互/训练/评估）\n├── orchestrator.py      Agent编排器（消息路由）\n├── intent_engine.py     混合意图识别（规则+模型）\n├── text_classifier.py   文本分类模型层（TF-IDF+LR）\n├── grammar_adapter.py   语法检测适配层\n├── feedback_engine.py   三级反馈+支架卸载\n├── llm.py               LLM抽象层（Mock/兼容接口）\n├── guardrails.py        护栏层（黑名单/模板校验）\n├── memory.py            会话记忆与状态机\n├── storage/\n│   ├── classifier.py     行为分类（规则+模型融合）\n│   └── db.py            SQLite存储+脱敏+CSV导出\n├── knowledge/           结构化知识库（JSON）\n├── data/train/          训练数据\n├── data/models/         训练出的模型\n├── scripts/             训练与评估脚本\n└── tests/               单元测试')

    add_h1(doc, '附录B 数据模型')
    add_table(doc,
              ['表', '用途', '关键字段'],
              [
                  ['sessions', '会话主表', 'session_id, student_id, essay_topic, stage'],
                  ['turns', '轮次明细', 'intent, behavior_label, confidence, error_ids'],
                  ['error_profiles', '错误档案', 'student_id, error_id, error_count, level'],
                  ['essays', '作文成绩', 'total_words, error_count, score'],
              ],
              col_widths=[3.4, 3.2, 8.6])
    add_caption(doc, '表5 数据模型一览')

    doc.save(str(OUT))
    print('已生成：', OUT)


if __name__ == '__main__':
    build()
