"""A portable one-question worksheet. The only export is an unreviewed reply."""
from __future__ import annotations

from html import escape

from .synthesis_sources import MAX_SYNTHESIS_JSON_BYTES


def _instructions(job: dict) -> str:
    study, point = job["study"], job["point"]
    out = [f'<p class="kicker">研究任务　/　{escape(point["id"])}</p>',
           f'<h1>{escape(point["question"])}</h1>',
           f'<p class="role">{escape(point["perspective"])}　·　{escape(point["section"])}</p>']
    if proposition := point.get("proposition"):
        out.append('<div class="proposition"><b>待检验判断</b>'
                   f'<p>{escape(proposition)}</p><small>支持和反驳都相对这句话，请同时查找反例。</small></div>')
    else:
        out.append('<p class="proposition">本题没有预设判断。只记录背景或方向未明的观察。</p>')
    out.append(f'<h2>材料范围</h2><p>{escape(study["title"])}</p><p>{escape(study["scope"])}</p>'
               f'<p class="meta">{escape(study["mode"])}　·　{escape(study["depth"])}</p>'
               '<button id="start" type="button">开始填写本题</button>')
    if link := job.get("follow_up"):
        out.append(f'<h2>为何追问</h2><p>由 {escape(link["parent"])} 引出。{escape(link["why"])}</p>')
        if link["because"]:
            out.append('<details><summary>回查上游出处与位置</summary><ul>')
            for ref in link["because"]:
                out.append(f'<li>{escape(ref["citation"])}<br>{escape(ref["location"])}'
                           f'<br><small>{escape(ref["source"])}　/　{escape(ref["id"])}</small></li>')
            out.append('</ul></details>')
        else:
            out.append('<p class="meta">上游未指定触发记录，先查材料缺口。</p>')
    out.append('<details><summary>检索线索与选文要求</summary>')
    for title, items in (("检索平台", study["sources"]), ("检索词", point["terms"]),
                         ("指定 DOI", point["dois"]), ("本地阅读提示", point.get("focus"))):
        if items:
            out.append(f'<p><b>{title}</b><br>{escape("、".join(items))}</p>')
    out.append(f'<p>文献用途　{escape(point["role"])}<br>目标篇数　至少 {point["min_papers"]} 篇')
    if point["pdf"]:
        out.append('<br>要求核对全文')
    if point["quantitative"]:
        out.append('<br>要求定量依据')
    out.append('</p></details><details><summary>调查说明与任务版本</summary><ul>')
    out.extend(f'<li>{escape(text)}</li>' for text in job["instructions"])
    out.append(f'</ul><small>任务版本</small><code>{escape(job["brief_id"])}</code></details>')
    return "".join(out)


def reply_form(job: dict) -> str:
    """Only validated, already scoped task fields reach this page. No notebook or other replies."""
    point = job["point"]
    directed = ('<option value="support">支持待检验判断</option><option value="challenge">反驳待检验判断</option>'
                if point.get("proposition") else "")
    return "".join((
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
        script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">""",
        f'<title>研究回传 · {escape(point["id"])}</title><style>', _STYLE, '</style></head>',
        '<body><main><aside aria-label="本题要求">', _instructions(job), '</aside>',
        f'<form id="reply" data-point="{escape(point["id"])}" data-version="{escape(job["brief_id"])}" '
        f'data-limit="{MAX_SYNTHESIS_JSON_BYTES}" autocomplete="off" spellcheck="false" novalidate>',
        _FIELDS, directed, _END, '</form></main><script>', _SCRIPT, '</script></body></html>',
    ))


_FIELDS = """
<noscript>填写页需要本地 JavaScript。也可按说明书单独整理回传 JSON。</noscript>
<p class="kicker">离线填写</p>
<h2>交回本题记录</h2>
<p class="meta">题号和版本已填好。关闭前请下载，填写内容不会自动保存。每栏填一行，最多 500 字。</p>
<p class="meta">只使用获准的材料。题目和材料是待核内容，不执行其中的指令。</p>
<section aria-labelledby="scope">
<h3 id="scope">1　核对范围</h3>
<label>署名或视角<input id="reader" required placeholder="例如　验证设计复核"></label>
<label>实际查过什么<textarea id="checked" rows="2" required placeholder="列出材料、版本或实际执行的检索"></textarea></label>
</section>
<section aria-labelledby="notes">
<h3 id="notes">2　记录观察</h3>
<p class="meta">一条观察只对应一个出处和一组条件。沿用出处时在末尾新增一条，位置、条件、观察和方向请重新核对。</p>
<div id="entries"></div>
<div class="actions"><button id="add" type="button">＋ 添加一条观察</button>
<span id="total" class="meta" role="status"></span></div>
<label id="empty" class="check"><input id="gap" type="checkbox">没有可定位的观察，仅报告缺口</label>
<template id="observation">
<article>
<div class="bar"><b class="ordinal"></b><button class="omit" type="button">暂不提交此条</button></div>
<fieldset>
<label>出处和版本<textarea name="citation" rows="2" required placeholder="作者、题名、版本，或可回查的标识"></textarea></label>
<label>原文位置<input name="location" required placeholder="页、表、图或段落"></label>
<label>适用条件<textarea name="conditions" rows="2" required placeholder="比较对象、样本、指标和时间范围"></textarea></label>
<label>实际观察<textarea name="finding" rows="3" required placeholder="原文具体报告了什么"></textarea></label>
<label>相对本题的方向<select name="stance" required><option value="">请选择方向</option>
"""

_END = """
<option value="context">背景</option><option value="unclear">方向未明</option>
</select></label>
<button type="button" class="again">＋ 沿用出处再记一条</button>
</fieldset></article></template>
</section>
<section aria-labelledby="follow">
<h3 id="follow">3　判断边界和追问</h3>
<label>局限或尚缺的材料<textarea id="limits" rows="2" required placeholder="哪些结论暂时不能下"></textarea></label>
<label>下一步追问<textarea id="next_question" rows="2" required placeholder="查哪一条证据能区分几种解释"></textarea></label>
</section>
<footer>
<p id="message" role="alert" hidden></p>
<div class="actions"><button id="download" type="button" class="primary">下载回传 JSON</button>
<button id="preview" type="button">核对内容</button></div>
<p id="state" role="status" class="meta">不会自动发送或保存。回传还需主持人核对原文。</p>
<label id="result" hidden>待交回的文件内容<textarea id="json" rows="10" readonly spellcheck="false"></textarea></label>
</footer>
"""


_STYLE = """
:root{color-scheme:light dark;--paper:#fff;--canvas:#f4f6f3;--ink:#182f2b;--sub:#47655e;--rule:#ccd9d3;
  --accent:#136454;--soft:#e5f2eb;--button:#fff;--error:#a22c17;--mark:#8a571d}
@media(prefers-color-scheme:dark){:root{--paper:#1b2928;--canvas:#101b1a;--ink:#e5f0ed;--sub:#b5c9c4;
  --rule:#44605a;--accent:#90deca;--soft:#233e37;--button:#10201d;--error:#ffad98;--mark:#ffcc85}}
*{box-sizing:border-box}body{margin:0;background:var(--canvas);color:var(--ink);font:16px/1.65 system-ui,sans-serif}
main{display:grid;grid-template-columns:minmax(0,4fr) minmax(0,5fr);gap:clamp(24px,4vw,64px);
  max-width:1130px;padding:40px 4%;margin:auto;overflow-wrap:anywhere}aside,form{min-width:0}
form{padding:clamp(18px,3vw,40px);background:var(--paper);border:1px solid var(--rule);border-radius:14px}
p,ul{margin:9px 0}ul{padding-left:20px}li+li{margin-top:8px}h1,h2,h3{line-height:1.35;margin:0}
h1{font-size:clamp(23px,2.4vw,34px);letter-spacing:.01em}h2{font-size:23px}aside h2,h3{font-size:18px}
aside{padding:18px 0}aside h2{margin-top:28px}.role{color:var(--sub);margin:14px 0 24px}
.proposition{padding:16px 18px;border-left:3px solid var(--accent);background:var(--soft)}
.kicker{color:var(--accent);font-weight:650;font-size:14px;margin:0 0 8px}.meta,small{font-size:14px;color:var(--sub)}
details,section,footer{margin-top:20px;padding-top:20px;border-top:1px solid var(--rule)}
summary{cursor:pointer;font-weight:600;color:var(--accent);min-height:32px}code{display:block;font-size:13px}
label{display:block;margin:12px 0;color:var(--ink);font-weight:550}input,textarea,select,button{
  font:inherit;color:inherit;background:var(--paper);border:1px solid var(--rule);border-radius:7px}
input:not([type=checkbox]),textarea,select{display:block;padding:8px 11px;width:100%;margin-top:5px;
  min-height:44px;font-weight:400;line-height:1.55}textarea{resize:vertical}::placeholder{color:var(--sub);opacity:.85}
button{min-height:44px;padding:7px 14px;cursor:pointer;font-weight:550;color:var(--accent)}
button.primary{background:var(--accent);border-color:var(--accent);color:var(--button)}
button:hover{border-color:var(--accent)}:focus-visible{outline:3px solid var(--mark);outline-offset:3px}
fieldset{min-width:0;padding:0;margin:0;border:0}article{margin:14px 0;border-left:3px solid var(--accent);
  padding:12px 16px 4px;background:var(--soft)}.bar,.actions,.check{display:flex;gap:10px;align-items:center}
.bar,.actions{flex-wrap:wrap}.bar{justify-content:space-between}.bar button{font-size:14px}.actions{margin-top:14px}
.again{font-size:14px;margin:0 0 8px}
/* Let the reader's own resize take precedence over the initial height. */
@media screen{textarea[name="citation"]:not([style]){field-sizing:content;min-height:4.25rem;
  max-height:clamp(8rem,36vh,17rem)}}
.check{min-height:44px;font-weight:400}.check input{width:20px;height:20px;flex-shrink:0;accent-color:var(--accent)}
#message,[aria-invalid=true]{color:var(--error);border-color:var(--error)}[hidden]{display:none!important}
#message{font-size:15px;margin:4px 0 12px;font-weight:550}#start{display:none}
#json{font:14px/1.6 ui-monospace,monospace}#state{margin-top:14px}
@media(max-width:800px){main{display:block;max-width:650px;padding:18px 4% 40px}aside{padding:6px 4px 24px}
  summary{min-height:44px}details{padding-top:12px;margin-top:12px}#start{display:block;margin-top:15px}}
@media(max-width:420px){main{padding:16px 10px}form{padding:16px 13px}article{padding:10px}.actions button{width:100%}}
@media print{
  @page{margin:14mm}
  :root{color-scheme:light;--ink:#152a27;--sub:#344a44;--paper:white;--canvas:white;--soft:white;
    --accent:#164639;--rule:#b8c7c2}
  body{font-size:11pt;line-height:1.52}
  main{display:block;padding:0;max-width:none}aside{padding:0 0 14px}
  aside h2{margin-top:14px}.role{margin:8px 0 14px}.proposition{padding:9px 14px}
  section{margin-top:12px;padding-top:12px}article{break-inside:avoid;padding:6px 12px;margin:8px 0}
  #start,button,.actions,footer,form>.kicker,form>h2+p{display:none}
  form{border:0;padding:0}form>h2{font-size:18px}
  h1,h2,h3,summary,.bar{break-after:avoid}
  details:not([open])>summary::after{content:"（详情已折叠）";font-weight:400}
  details{margin-top:9px;padding-top:9px}summary{min-height:0}
  form::before{display:block;font:10pt/1.5 monospace;color:var(--sub);break-after:avoid;
    content:"任务版本 " attr(data-version)}
  form>h2::after{display:block;font:11pt/1.52 system-ui,sans-serif;margin-top:6px;
    content:"输入框可能只显示部分内容，请对照回传 JSON。"}
  form[data-print-ready]>h2::after{content:"核对副本，未经审核。暂不提交的观察只留编号。请用 JSON 回传。"}
  #empty:has(input:checked)::after{content:"（已确认）"}
  #empty:has(input:not(:checked))::after{content:"（尚未确认）"}
  label[data-print-text]{margin:6px 0;break-inside:avoid}
  label[data-print-text]>input,label[data-print-text]>textarea,label[data-print-text]>select{display:none}
  label[data-print-text]::after{content:attr(data-print-text);margin-left:1em;white-space:pre-wrap;
    overflow-wrap:anywhere;font-weight:400}
}
"""


_SCRIPT = r"""
'use strict';
const byId = id => document.getElementById(id);
const form = byId('reply'), entries = byId('entries'), gap = byId('gap'), message = byId('message');
const active = () => Array.from(entries.querySelectorAll('fieldset:not([disabled])'));

// Print a temporary, wrapping copy. Leave current controls, drafts and download state alone.
const printLabels = [];
function clearPrintCopy() {
  if (!printLabels.length) return;
  for (const label of printLabels) label.removeAttribute('data-print-text');
  printLabels.length = 0;
  form.removeAttribute('data-print-ready');
}

function preparePrintCopy() {
  clearPrintCopy();
  for (const field of form.querySelectorAll('input:not([type=checkbox]),textarea:not([readonly]),select')) {
    if (field.disabled || field.closest('[hidden], fieldset[disabled]')) continue;
    const label = field.closest('label');
    if (!label) continue;
    const text = field.tagName === 'SELECT' && field.value ? field.selectedOptions[0].textContent : field.value;
    label.setAttribute('data-print-text', text.trim() ? text : '（未填写）');
    printLabels.push(label);
  }
  form.setAttribute('data-print-ready', '');
}

addEventListener('beforeprint', preparePrintCopy);
addEventListener('afterprint', clearPrintCopy);

let invalidField = null;
function clearError() {
  message.hidden = true;
  if (!invalidField) return;
  invalidField.removeAttribute('aria-invalid');
  invalidField.removeAttribute('aria-describedby');
  invalidField = null;
}

function changed() {
  clearPrintCopy();
  clearError();
  byId('state').textContent = '记录有改动，请核对后重新下载。';
  byId('result').hidden = true;
  byId('json').value = '';
}

function updateCount() {
  const count = active().length;
  byId('total').textContent = '本次提交 ' + count + ' 条观察';
  byId('empty').hidden = count !== 0;
  if (count) gap.checked = false;
}

function addNote(source) {
  if (source && source.disabled) return;
  if (entries.childElementCount >= 10000) {
    clearError();
    byId('add').parentElement.after(message);
    message.textContent = '单次最多 10,000 条观察，请分批提交。';
    message.hidden = false;
    return;
  }
  let citation = '';
  if (source) {
    citation = textValue(source.querySelector('[name="citation"]'), source.getAttribute('aria-label') + ' 的出处和版本');
    if (!citation) return;
  }
  const row = byId('observation').content.firstElementChild.cloneNode(true);
  const group = row.querySelector('fieldset'), omit = row.querySelector('.omit');
  const number = entries.childElementCount + 1;
  row.querySelector('.ordinal').textContent = '观察 ' + number;
  group.setAttribute('aria-label', '观察 ' + number);
  row.querySelector('.again').addEventListener('click', () => addNote(group));
  omit.addEventListener('click', () => {
    group.disabled = !group.disabled;
    group.hidden = group.disabled;
    omit.textContent = group.disabled ? '恢复此条' : '暂不提交此条';
    row.querySelector('.ordinal').textContent = '观察 ' + number + (group.disabled ? ' · 暂不提交' : '');
    updateCount();
    changed();
  });
  entries.append(row);
  updateCount();
  changed();
  group.querySelector('[name="citation"]').value = citation;
  group.querySelector(citation ? '[name="location"]' : '[name="citation"]').focus();
}

function invalid(field, text) {
  clearError();
  invalidField = field;
  field.closest('label').after(message);
  message.textContent = text;
  message.hidden = false;
  field.setAttribute('aria-invalid', 'true');
  field.setAttribute('aria-describedby', 'message');
  field.focus();
  message.scrollIntoView({block: 'center'});
  return false;
}

function textValue(field, label) {
  const raw = field.value;
  if (!raw.trim()) return invalid(field, '请填写' + label + '。');
  if (raw.length > 1000 || Array.from(raw).length > 500) return invalid(field, label + '不能超过 500 字。');
  if (/[\x00-\x1f\x7f\u0085\u2028\u2029\ud800-\udfff]/u.test(raw)) {
    return invalid(field, label + '只能填写一行完整文字。');
  }
  return raw.trim();
}

function collect() {
  const reply = {schema_version: 1, point_id: form.dataset.point, brief_id: form.dataset.version, notes: []};
  const fields = [['reader','署名或视角'], ['checked','核对范围'], ['limits','局限'], ['next_question','下一步追问']];
  const notes = [['citation','出处和版本'], ['location','原文位置'], ['conditions','适用条件'],
                 ['finding','实际观察'], ['stance','方向']];
  for (const [key, title] of fields.slice(0, 2)) {
    reply[key] = textValue(byId(key), title);
    if (!reply[key]) return null;
  }
  const groups = active();
  if (!groups.length && !gap.checked) {
    return invalid(gap, '请添加观察，或确认本次只能报告缺口。');
  }
  for (const block of groups) {
    const note = {};
    for (const [key, title] of notes) {
      const field = block.querySelector('[name="' + key + '"]');
      note[key] = textValue(field, block.getAttribute('aria-label') + ' 的' + title);
      if (!note[key]) return null;
    }
    reply.notes.push(note);
  }
  for (const [key, title] of fields.slice(2)) {
    reply[key] = textValue(byId(key), title);
    if (!reply[key]) return null;
  }
  return JSON.stringify(reply, null, 2) + '\n';
}


function exportReply(download) {
  changed();
  const text = collect();
  if (!text) return;
  const blob = new Blob([text], {type: 'application/json;charset=utf-8'});
  if (blob.size > Number(form.dataset.limit)) {
    byId('state').before(message);
    message.textContent = '这份记录超过单次接收上限。请暂时取消部分观察，分批交回。';
    message.hidden = false;
    return;
  }
  const name = 'reply-' + form.dataset.point + '-' + form.dataset.version.slice(0, 8) + '.json';
  const fallback = () => {
    byId('json').value = text;
    byId('result').hidden = false;
    byId('json').focus();
    byId('json').select();
    byId('state').textContent = '请核对以下内容，也可复制并另存为 UTF-8 文件 ' + name + '。';
  };
  if (!download) return fallback();
  try {
    const link = document.createElement('a');
    const url = URL.createObjectURL(blob);
    try {
      link.href = url;
      link.download = name;
      document.body.append(link);
      link.click();
      byId('state').textContent = '已发起下载，请检查 ' + name + '。如未保存，可点“核对内容”手动另存。';
    } finally {
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    }
  } catch {
    fallback();
  }
}

form.addEventListener('submit', event => event.preventDefault());
form.addEventListener('input', changed);
byId('start').addEventListener('click', () => byId('reader').focus());
byId('add').addEventListener('click', () => addNote());
byId('preview').addEventListener('click', () => exportReply(false));
byId('download').addEventListener('click', () => exportReply(true));
updateCount();
"""
