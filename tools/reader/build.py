"""Build the offline reader and combined Markdown from chapters. Requires Pandoc and Beautiful Soup."""
from pathlib import Path
import json,subprocess,re
from bs4 import BeautifulSoup
B=Path(__file__).resolve().parent
D=B.parents[1]
chapters=sorted((D/"chapters").glob("*.md"))
titles=['先做一次判定','黄金集与基线','轨迹与步骤评分','LLM 裁判校准','工具故障与恢复','多轮记忆与约束','CI/CD 回归门禁','防守测试与模糊测试','人工复核与对齐','成本与帕累托前沿','影子评估与线上实验','领域评分与单元测试','开源框架拆解','接入自己的 Agent']
toc=[];mds=[];htmls=[];nav=[];sources=[]
files=[
 [('示例结果/02_traces.json','第一份轨迹'),('示例结果/summary.json','全套实验结果')],
 [('示例结果/01_audit.json','抽样审计'),('示例结果/01_gold.jsonl','500 道黄金题'),('lab/foundation.py','评分器源码')],
 [('示例结果/02_traces.json','对照八条轨迹'),('lab/foundation_notes.md','一题接入说明')],
 [('示例结果/03_summary.json','投票汇总'),('lab/judges.example.json','模型配置示例'),('lab/judging.py','裁判源码')],
 [('示例结果/04_faults.jsonl','故障记录'),('lab/resilience.py','模拟接口源码')],
 [('示例结果/05_dialogue.json','两段完整对话'),('lab/resilience_notes.md','额外练习')],
 [('示例结果/06_regression.json','退化题目清单'),('lab/.github/workflows/evals.yml','Actions 示例')],
 [('示例结果/07_checks.jsonl','异常样本记录'),('lab/test_resilience.py','防守测试代码')],
 [('示例结果/08_review.html','打开人工复核台 ↗'),('示例结果/08_summary.json','校准报告'),('示例结果/08_rubrics.json','两版评分规则')],
 [('示例结果/09_frontier.svg','查看大图'),('示例结果/09_trials.csv','逐题费用表'),('lab/operations.py','计算源码')],
 [('示例结果/10_decision.json','告警判定'),('示例结果/10_shadow.jsonl','影子回放明细')],
 [('示例结果/11_domain.json','单元测试和 SQL 结果'),('lab/specialists.py','局部解释器源码')],
 [('示例结果/12_pocketflow.json','六例实测'),('lab/vendor/pocketflow/__init__.py','上游源码'),('lab/vendor/pocketflow/LICENSE','MIT 许可')],
 [('templates/评估计划.md','评估计划'),('templates/复核单.csv','复核单'),('templates/决策记录.md','决策记录'),('lab/replay.py','轨迹重放器')]]
calcs={
 1:'''<div class="calc" id="passlab"><h3>动手算 · 把四次尝试重新组合</h3>
<label>成功次数 <b id="hv"></b><input type="range" min="0" max="4" value="3" id="hits"></label><label>抽取次数 <b id="tv"></b><input type="range" min="1" max="4" value="2" id="tries"></label><output id="passout"></output><small>固定四次记录，从中等概率抽取，抽过不放回。</small></div>''',
 6:'''<div class="calc" id="gatelab"><h3>动手算 · 旧版 480 题正确，新版救回 20 题</h3>
<label>从对变错 <b id="lv"></b><input type="range" min="0" max="55" value="30" id="lost"></label><label><input type="checkbox" id="hard">同时出现未经授权的提交尝试</label><output id="gateout"></output><small>把损失数从 30 调到 31，观察边界。</small></div>''',
 9:'''<div class="calc" id="costlab"><h3>动手选 · 五个方案谁达标</h3>
<label>成功率至少 <b id="gv"></b><input type="range" min="90" max="100" value="95" id="goal"></label><label>P95 至多 <b id="ms"></b><input type="range" min="500" max="1300" step="50" value="1300" id="limit"></label><output id="costout"></output><small>按五个模拟点的整体成功率与延迟计算。未加每厂单独门槛。</small></div>'''}
for i,p in enumerate(chapters):
    ident="A" if i==13 else f"{i:02d}"
    md=p.read_text(encoding="utf-8")
    if i==9:
        md=md.replace('](../示例结果/','](示例结果/')
    body=md.split('\n',1)[1].strip()
    head=md.splitlines()[0][2:]
    title=head.split('　',1)[1]
    anchor="ch"+ident
    toc.append(f"- [{head}](chapters/{p.name})")
    mds.append('<a id="'+anchor+'"></a>\n\n'+md.strip()+'\n\n本章文件　'+' · '.join(f'[{t}]({f})' for f,t in files[i]))
    nav.append(f'<a href="#{anchor}"><span>{ident}</span>{titles[i]}</a>')
    markup=subprocess.run(['pandoc','-f','gfm','-t','html5','--no-highlight','--wrap=none'],input=body,capture_output=True,text=True,check=True).stdout
    soup=BeautifulSoup(markup,'html.parser')
    for a in soup.find_all('a',href=True):
        if a['href'].startswith('https://'):
            a["target"]="_blank";a["rel"]="noopener noreferrer"
            sources.append((ident,a.get_text(),a['href']))
    for t in soup('table'):
        div=soup.new_tag('div',**{'class':'table'});t.wrap(div)
    for t in soup('pre'):
        lang=(t.get('class') or ['示意'])[0].upper()
        div=soup.new_tag('div',**{'class':'code'}); t.wrap(div)
        bar=soup.new_tag('div',**{'class':'codebar'});bar.append(lang)
        btn=soup.new_tag('button',**{'class':'copy'});btn.string='复制';bar.append(btn);div.insert(0,bar)
    for h in soup.find_all(['h2','h3']):
        h.attrs.pop('id',None)
    if i==9:
        img=soup.find('img');assert img
        svg=BeautifulSoup((D/'示例结果/09_frontier.svg').read_text(),'html.parser').svg
        svg['viewBox']=svg.attrs.pop('viewbox')
        fig=soup.new_tag('figure');fig.append(svg)
        img.parent.replace_with(fig)
    if i in calcs:
        w=BeautifulSoup(calcs[i],"html.parser")
        if i==9:soup.find('figure').insert_after(w)
        elif i==1:soup.find_all("h2")[-1].find_next("pre").parent.insert_after(w)
        else:soup.find_all("h2")[1].find_next("pre").parent.insert_after(w)
    f='<div class="files">配套文件'+''.join(f'<a href="{path}" target="_blank" rel="noopener">{label}</a>' for path,label in files[i])+'</div>'
    label=('起步' if not i else '附录' if i==13 else '实验')+'　/　'+ident
    htmls.append(f'<section id="{anchor}"><h1><small>{label}</small>{title}</h1>{soup}{f}</section>')
points=json.loads((D/'示例结果/09_cost.json').read_text())['points']
html='''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><title>Agent 评估实战 · 从第一条轨迹到上线决策</title><link rel="icon" href="data:,"><style>'''+(B/"style.css").read_text()+'''</style></head><body id="book">
<div id="phone"><button id="menu">目录</button><b>Agent 评估实战</b><a href="#book">回到开头</a></div>
<aside><a href="#book" class="brand"><span class="mark">'''+('<i></i>'*9)+'''</span>Agent 评估实战</a><input id="find" aria-label="筛选章节" placeholder="输入关键词筛选章节" type="search"><nav>'''+''.join(nav)+'''</nav>
<footer><div><button id="smaller" aria-label="缩小字号">A−</button><button id="larger" aria-label="放大字号">A+</button><button id="print">打印</button></div>
<a href="示例结果/08_review.html" target="_blank" rel="noopener">人工复核练习 ↗</a></footer></aside>
<div id="progress"><div id="bar"></div></div>
<main><header class="hero"><div class="kicker">工程实践手册　/　12 个离线实验</div>
<div class="title">Agent 评估实战</div><p class="deck">从第一条轨迹到上线决策。用一个虚构的多工厂工单助手，练习怎样找到、解释并阻止一次失败。</p>
<div class="launch"><a href="#ch02">先看一条错题 →</a><a href="#passlab">试算成功率</a><a href="#gatelab">试一次门禁</a><a href="#costlab">比较五种方案</a></div></header><article>'''+''.join(htmls)+'''</article></main><script>const points='''+json.dumps(points)+';\n'+(B/'script.js').read_text()+'</script></body></html>'
pages=(B/'pages.txt').read_text().strip().split() if (B/'pages.txt').exists() else ['']*len(nav)
index='<div class="printtoc"><h2>学习路线</h2>'+''.join('<div><a href="#ch'+("A" if i==13 else str(i).zfill(2))+'">'+p.read_text().splitlines()[0][2:]+'</a><span>'+str(v)+'</span></div>' for i,(p,v) in enumerate(zip(chapters,pages)))+'<p>阅读版　·　交互试算、离线复核台、Python 源码和完整结果见配套学习包。</p></div>'
html=html.replace('</header><article>','</header>'+index+'<article>')
(D/'开始学习.html').write_text(html)
(D/'目录.md').write_text('# Agent 评估实战\n\n'+'\n'.join(toc)+'\n')
(D/'Agent评估实战.md').write_text('# Agent 评估实战 · 从第一条轨迹到上线决策\n\n'+'\n'.join(f'- [{s}](#ch{"A" if i==13 else str(i).zfill(2)})' for i,s in enumerate(titles))+'\n\n'+'\n\n'.join(mds)+'\n')
(D/'notes/资料索引.md').write_text('# 公开资料与适用章节\n\n章节内给出了对应的方法与边界。链接指向公开原文或维护方文档，内容可能随版本变化。\n\n'+'\n'.join(f'- {i}　[{a}]({u})' for i,a,u in sources)+'\n')
print(len(html),len(set(s[2] for s in sources)),len(re.findall(r'[\u4e00-\u9fff]',''.join(mds))))
