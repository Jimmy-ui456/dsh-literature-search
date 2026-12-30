"""Write a stand-alone author form from the reader's packet, never from the full notebook."""
from __future__ import annotations

import json
from html import escape
from pathlib import Path

from .synthesis_sources import MAX_SYNTHESIS_JSON_BYTES


def write_form(path: Path, packet: dict, stances: dict) -> None:
    fields = ("id", "question", "section", "proposition", "observations")
    content = {
        "plan": {k: packet[k] for k in ("schema_version", "study", "lines")},
        "points": [{k: p[k] for k in fields if k in p} for p in packet["points"]],
        "materials": packet["materials"],
        "stances": stances,
        "limit": MAX_SYNTHESIS_JSON_BYTES,
    }
    # Keep the data block inert even for a title or observation containing a script end tag.
    data = json.dumps(content, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    with path.open("w", encoding="utf-8") as output:
        output.writelines((
            '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
            script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">""",
            '<title>填写逐句清单</title><style>', _STYLE, '</style></head><body><header>',
            '<p class="eyebrow">写前研究　/　离线工具</p><h1>填写逐句清单</h1>',
            '<p>', escape(packet["title"]), '</p><p class="meta">', escape(packet["scope"]), '</p>',
            _BODY, '<script type="application/json" id="bundle">', data, '</script>',
            '<script>', _MODEL, _APP, '</script></body></html>',
        ))


_BODY = """
<p class="hint">逐题判断可作起点。请换成实际原句，再对照实验条件和相反结果。选择记录只表示需要核对。</p>
</header>
<main spellcheck="false">
<section aria-label="原稿">
<div class="row switching">
  <strong id="which">初始清单</strong><button class="end" id="blank">另起空白清单</button>
</div>
<p id="drafts" class="meta" hidden>两份清单共用本页问题范围。切换会保留输入，下载只保存当前一份。</p>
<div class="row heading">
  <h2>原句</h2><span id="position" class="meta"></span>
  <div class="row end"><button id="prev">上一句</button><button id="next">下一句</button></div>
</div>
<select id="jump" aria-label="跳转到原句"></select>
<label for="section">所在部分</label>
<textarea id="section" rows="1" autocomplete="off"></textarea>
<div class="row"><label for="text">待核原句</label><span id="length" class="meta end"></span></div>
<textarea id="text" rows="4" autocomplete="off" aria-describedby="rules"></textarea>
<p class="meta" id="rules">每栏限一行、至多 500 字。缺原句可暂时留空。改写后请重查所选记录。</p>
<div class="row">
  <button id="go" class="soft">选依据</button>
  <button id="another">同题另写一句</button><button id="insert">插入空句</button>
</div>
<p class="meta">同题另写只沿用所在部分和题号。新句的依据需重新选取。</p>
<details>
  <summary>调整顺序或移除</summary>
  <div class="row">
    <button id="up">上移</button><button id="down">下移</button>
    <button id="remove">移除本句</button><button id="undo">恢复上次移除</button>
  </div>
</details>
<h3>本句已选</h3>
<div id="chosen"></div>
<p class="meta" id="order"></p>
<div class="rule">
  <div class="row">
    <button id="save" class="primary">下载整份清单</button><button id="show">预览清单</button>
  </div>
  <p id="status" role="status"></p>
  <div id="result" hidden>
    <label for="json">逐句清单 JSON</label>
    <textarea id="json" rows="5" aria-label="清单 JSON" readonly></textarea>
  </div>
  <p class="meta">只在本页编辑。关闭或刷新前请下载。用原研究记录和 <code>--review-lines</code> 加载下载的文件，重新检查再分享。续写时可再加 <code>--line-form</code>。</p>
  <p class="meta" id="version"></p>
</div>
</section>
<section aria-label="按题选记录">
<h2>问题和依据</h2>
<p class="meta" id="scope"></p>
<div id="evidence">
  <div class="recall">
    <div id="quote" tabindex="0" aria-label="当前原句" class="original"></div>
    <button id="back">回到原句</button>
  </div>
  <div class="row views" role="group" aria-label="依据的查看方式">
    <button id="pickView" aria-pressed="true" aria-controls="picker">按题选记录</button>
    <button id="readView" aria-pressed="false" aria-controls="compare">看本句出处</button>
  </div>
  <div id="compare" hidden>
    <p class="meta" id="countCited" role="status"></p>
    <div id="citations"></div>
    <button id="rest" hidden>显示更多引用</button>
    <div class="row" id="readNav">
      <button id="readPrev">核对上一句</button><button id="readNext">核对下一句</button>
    </div>
  </div>
  <div id="picker">
  <label for="point">查看问题</label>
  <select id="point" aria-describedby="scope"></select>
  <h3 id="question"></h3>
  <p id="proposition" class="hint"></p>
  <button id="bind" class="soft"></button>
  <p id="binding" class="meta"></p>
  <label for="find">在本题中查记录</label>
  <input type="search" id="find" autocomplete="off" placeholder="输入条件、出处、编号或原文关键词">
  <label class="filter"><input type="checkbox" id="only" autocomplete="off">只看本句在本题选用的记录，按引用顺序排列</label>
  <p id="total" class="meta" aria-live="polite"></p>
  <div id="notes"></div>
  <button id="more" hidden>显示更多记录</button>
  </div>
</div>
</section>
</main>
<noscript>离线填写需要 JavaScript。也可直接编辑同目录下的 lines.json。</noscript>
"""


_STYLE = """
:root{color-scheme:light dark;--bg:#f4f5f0;--paper:#fff;--ink:#1e3233;--dim:#526467;--line:#d6dfd9;
--green:#166357;--soft:#e8f3ec;--alert:#964112;--ring:#2769bb}
@media(prefers-color-scheme:dark){:root{--bg:#151d1e;--paper:#1e2a2b;--ink:#ebf3f1;--dim:#b7c8c6;
--line:#46595a;--green:#9ad9c4;--soft:#233d36;--alert:#ffbe92;--ring:#9ac6ff}}
*{box-sizing:border-box}
body{margin:0 auto;max-width:1220px;padding:clamp(12px,3vw,34px);background:var(--bg);color:var(--ink);
font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
main{display:grid;grid-template-columns:minmax(0,9fr) minmax(0,11fr);align-items:start;gap:18px}
section{min-width:0;padding:clamp(14px,2.2vw,26px);background:var(--paper);border:1px solid var(--line);border-radius:14px}
h1,h2,h3,p{margin:0 0 .55rem}h1{font-size:clamp(25px,3vw,35px);line-height:1.3}h2{font-size:21px}h3{font-size:17px;margin-top:1em}
.eyebrow{font-size:14px;font-weight:650;color:var(--green);letter-spacing:.08em}
.hint{margin:12px 0 18px;padding:10px 13px;border-left:3px solid var(--green);background:var(--soft)}
.meta,small,#status{display:block;color:var(--dim);font-size:14px}
label{display:block;font-weight:600;margin-top:.65rem}
textarea,input,select,button,summary{font:inherit;color:inherit}
textarea,input[type=search],select{display:block;width:100%;min-width:0;min-height:44px;padding:8px 10px;
border:1px solid var(--dim);border-radius:7px;background:var(--paper);margin:.35rem 0 .7rem}
textarea{resize:vertical}#json{font:14px/1.5 monospace}
button,summary{font-weight:550;font-size:15px;cursor:pointer}
button{padding:7px 12px;min-height:42px;background:var(--paper);border:1px solid var(--line);border-radius:8px}
button:hover:not(:disabled){border-color:var(--green)}button:disabled{cursor:default;opacity:.52}
.primary{color:var(--paper);background:var(--green);border-color:var(--green)}
.soft{color:var(--green);background:var(--soft)}
summary{color:var(--green);padding:.45em 0}
:focus-visible{outline:3px solid var(--ring);outline-offset:3px}
[aria-invalid=true]{border:2px solid var(--alert)}.warn,#status.warn{color:var(--alert)}
.row{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin:8px 0}
.row h2,.row label{margin:0}.end{margin-left:auto}.rule{border-top:1px solid var(--line);margin-top:18px;padding-top:10px}
.heading,.heading .row{margin-top:0}
.switching{margin-top:0;padding-bottom:10px;border-bottom:1px solid var(--line)}
.recall{display:none}
.note{display:flex;gap:12px;align-items:start;padding:14px;border:1px solid var(--line);border-radius:10px;
cursor:pointer;font-weight:400;margin-bottom:12px}
.note:has(:checked){border-color:var(--green);background:var(--soft)}
.filter{display:flex;gap:9px;align-items:start;font-size:15px;font-weight:500;cursor:pointer;margin-bottom:8px}
.note input,.filter input{flex:none;width:19px;height:19px;margin:4px 0 0;accent-color:var(--green)}
.card{margin-bottom:16px}.card summary{padding:.1em 0 .5em}.card .note{margin-bottom:3px}
.note strong,.note small{display:block;margin:.2rem 0}
.note strong{font-size:14px;color:var(--green)}.note[data-side=challenge] strong{color:var(--alert)}
#chosen p{margin:.3rem 0}.original{white-space:pre-wrap}#point{margin-top:5px}
.views button{flex:1}
.views button[aria-pressed=true]{background:var(--green);border-color:var(--green);color:var(--paper)}
#citations article{padding:9px 0;border-top:1px solid var(--line)}
#citations p{margin:5px 0}
#citations strong{font-size:15px;color:var(--green)}
#citations button{min-height:38px;font-weight:500;color:var(--green);text-decoration:underline;padding:2px 6px}
#citations small+small{margin-top:3px}
[hidden]{display:none!important}
@media(max-width:820px){main{grid-template-columns:minmax(0,1fr);gap:12px}.row{gap:6px}
.recall{display:flex;position:sticky;top:0;z-index:1;gap:9px;align-items:center;padding:10px;
background:var(--soft);border-bottom:1px solid var(--green)}
.recall button{flex:none;padding-inline:9px}#quote{max-height:16vh;overflow:auto;flex:1}
#evidence :is(input,select,button,summary){scroll-margin-top:calc(16vh + 34px)}}
@media(min-width:821px){#notes,#citations{max-height:68vh;overflow:auto;padding:3px 7px 5px 3px}
#readNav{display:none}}
"""


_MODEL = r"""
'use strict'
function lineBook({plan, points, limit}) {
  const items = plan.lines
  const byId = new Map(points.map(q => [q.id, q]))
  const records = new Map()
  for (const point of points) for (const note of point.observations) records.set(note.id, {point, note})
  const owner = key => records.get(key)?.point.id
  const removed = []
  function insert(index, same) {
    if (items.length >= 1000) throw Error('每份至多 1000 句。请分节整理。')
    const cur = items[index]
    const next = {section: same ? cur.section : '', text: '', points: same ? [...cur.points] : [], notes: []}
    items.splice(index + 1, 0, next)
    return index + 1
  }
  function remove(index) {
    if (items.length === 1) throw Error('至少保留一句，也可暂时留空原句。')
    removed.push({index, item: items.splice(index, 1)[0]})
    return Math.min(items.length - 1, index)
  }
  function restore() {
    if (!removed.length || items.length >= 1000) throw Error('请先为要恢复的原句留出位置。')
    const saved = removed.pop()
    const at = Math.min(items.length, saved.index)
    items.splice(at, 0, saved.item)
    return at
  }
  function toggle(ids, uid) {
    const i = ids.indexOf(uid)
    if (i < 0) ids.push(uid)
    else ids.splice(i, 1)
  }
  function bind(row, uid) {
    if (!byId.has(uid)) throw Error('请使用清单范围内的问题。')
    if (row.notes.some(key => owner(key) === uid)) throw Error('请先取消本题的记录。')
    toggle(row.points, uid)
  }
  function cite(row, key) {
    if (!row.points.includes(owner(key))) throw Error('先关联这道题，再选择记录。')
    toggle(row.notes, key)
  }
  function selectedFor(row, q) {
    return row.notes.filter(id => owner(id) === q.id).map(id => records.get(id).note)
  }
  // A sentence can interleave several questions. Never infer order from the question list.
  function citations(row, start = 0) {
    const total = row.points.reduce((n, uid) => n + byId.get(uid).observations.length, 0)
    const group = row.notes.slice(start, start + 25).map(id => records.get(id))
    const entries = group.map(({point, note}, i) => ({
      point, note, samePoint: i > 0 && group[i - 1].point === point,
      sameSource: i > 0 && group[i - 1].note.source === note.source,
    }))
    return {entries, end: start + entries.length, unselected: total - row.notes.length}
  }
  // Python keeps spaces around a sentence. Only the section label is normalized.
  const strip = s => s.replace(/^[^\S\uFEFF]+|[^\S\uFEFF]+$/gu, '')
  function valid(s) {
    return s.length <= 1000 && [...s].length <= 500 && strip(s) &&
      !/[\x00-\x1f\x7f\u0085\u2028\u2029\ud800-\udfff]/u.test(s)
  }
  function exportPlan() {
    let questionCount = 0, noteCount = 0
    const lines = items.map((row, index) => {
      for (const field of ['section', 'text']) {
        if (field === 'text' && row.text === '') continue
        if (!valid(row[field])) {
          const label = field === 'section' ? '所在部分' : '原句'
          const error = Error('第 ' + (index + 1) + ' 句的' + label + '请填写 1 至 500 字的单行文字。')
          throw Object.assign(error, {index, field})
        }
      }
      questionCount += row.points.length
      noteCount += row.notes.length
      if (questionCount > 10000 || noteCount > 10000) {
        throw Error('问题引用和观察引用各最多 10000 次。请按章节拆分。')
      }
      return {...row, section: strip(row.section)}
    })
    const result = JSON.stringify({schema_version: plan.schema_version, study: plan.study, lines}, null, 2)
    if (new TextEncoder().encode(result).length > limit) throw Error('文件超出读取上限，请按章节拆分。')
    return result
  }
  return {items, byId, owner, insert, remove, restore, canRestore: () => !!removed.length,
    bind, cite, selectedFor, citations, exportPlan}
}
function draftsFor(data) {
  const blank = {section: '', text: '', points: [], notes: []}
  const second = {...data, plan: {...data.plan, lines: [blank]}}
  return [data, second].map(input => ({book: lineBook(input), at: 0, dirty: false}))
}
"""


_APP = r"""
const $ = id => document.getElementById(id)
const data = JSON.parse($('bundle').textContent)
const drafts = draftsFor(data)
let draft = 0, book = drafts[draft].book, rows = book.items
const sources = new Map(data.materials.map(s => [s.id, s]))
let at = 0, limit = 25
const row = () => rows[at]
const current = () => book.byId.get($('point').value)
function elem(tag, value, css = '') {
  const node = document.createElement(tag)
  node.textContent = value
  node.className = css
  return node
}
function say(text = '', warning = false) {
  $('status').className = warning ? 'warn' : ''
  $('status').textContent = text
}
function clearPreview() {
  $('result').hidden = true
  $('json').value = ''
  say()
}
function changed() {
  drafts[draft].dirty = true
  clearPreview()
}
function clipped(s) { return [...s.slice(0, 82)].slice(0, 40).join('') }
function title(i) {
  const r = rows[i]
  return (i + 1) + '　' + clipped(r.section || '未填部分') + ' · ' + clipped(r.text || '待补原句')
}
function jumpList() {
  $('jump').replaceChildren(...rows.map((r, i) => new Option(title(i), String(i))))
  $('jump').selectedIndex = at
}
function showChosen() {
  const r = row(), q = current()
  $('chosen').replaceChildren()
  if (!r.points.length) $('chosen').append(elem('p', '尚未关联问题。找不到依据时可以留空。', 'meta'))
  const groups = new Map(r.points.map(id => [id, []]))
  for (const id of r.notes) groups.get(book.owner(id)).push(id)
  for (const [id, keys] of groups) {
    const button = elem('button', id)
    button.setAttribute('aria-label', '查看问题 ' + id)
    button.onclick = () => pickPoint(id)
    const part = elem('div', '', 'row')
    part.append(button, elem('span', keys.join('、') || '尚未引用记录', 'meta'))
    $('chosen').append(part)
  }
  $('another').disabled = !r.points.length || rows.length >= 1000
  $('order').textContent = groups.size > 1 && r.notes.length > 1 ? '本句记录顺序　' + r.notes.join('、') : ''
  if (!q) return
  const bound = groups.has(q.id), used = !!groups.get(q.id)?.length
  $('bind').disabled = used
  $('bind').textContent = bound ? '取消关联本题' : '将本题关联到本句'
  $('binding').textContent = !bound ? '只在查看。关联后可选取记录。' :
    used ? '本句已关联。取消关联前请先取消本题的记录。' : '本句已关联。记录方向对应本题的待检验判断。'
}
function view(reading) {
  if ($('picker').hidden === reading) return
  $('picker').hidden = reading
  $('compare').hidden = !reading
  $('pickView').setAttribute('aria-pressed', String(!reading))
  $('readView').setAttribute('aria-pressed', String(reading))
  if (reading) renderCitations()
  else {
    $('citations').replaceChildren()
    if (!$('notes').childElementCount) renderNotes()
  }
}
function pickPoint(id) {
  $('point').value = id
  openPoint()
  view(false)
  $('point').focus()
}
function renderCitations(more = false) {
  const area = $('citations')
  if (!more) {
    area.replaceChildren()
    area.scrollTop = 0
  }
  const start = area.childElementCount
  const {entries, end, unselected} = book.citations(row(), start)
  const count = row().notes.length
  const prefix = '第 ' + (at + 1) + ' 句'
  const shown = end < count ? '，已显示 ' + end + ' 条' : ''
  const other = unselected ? '关联题中另有 ' + unselected + ' 条未选。请回查反例和不同条件。' : ''
  $('countCited').textContent = prefix + (count ? '引用 ' + count + ' 条' + shown + '。' + other :
    '尚未引用记录。需要时请切回“按题选记录”。')
  for (const {point, note, samePoint, sameSource} of entries) {
    const source = sources.get(note.source)
    const card = elem('article', '')
    const jump = elem('button', '回查问题 ' + point.id)
    jump.onclick = () => pickPoint(point.id)
    card.append(elem('strong', note.id + '　'), jump, elem('p', note.finding, 'original'))
    const side = data.stances[note.stance]
    const basis = point.proposition ? '　题设' + (samePoint ? '同上' : '　' + point.proposition) : ''
    card.append(elem('small', basis ? side + basis : '原题记录　' + side),
      elem('small', '条件　' + note.conditions),
      elem('small', (sameSource ? '同一出处　' : '位置　') + note.source + '　' + note.location))
    if (!sameSource) {
      card.append(elem('small', '出处　' + source.citation))
      if (source.group) card.append(elem('small', '同源组　' + source.group))
    }
    area.append(card)
  }
  $('rest').hidden = end === count
  $('readPrev').disabled = at === 0
  $('readNext').disabled = at === rows.length - 1
  if (more && entries.length) area.children[start].querySelector('button').focus()
}
function readAt(i) {
  navigate(i)
  $('readView').focus()
  $('readView').scrollIntoView({block:'start'})
}
function renderNotes() {
  const q = current()
  if (!q) return
  const term = $('find').value.trim().toLowerCase()
  const only = $('only').checked
  const records = only ? book.selectedFor(row(), q) : q.observations
  const matches = term ? records.filter(n => {
    const src = sources.get(n.source)
    return [n.id, n.finding, n.conditions, n.location, n.source, data.stances[n.stance], src.citation, src.group]
      .some(value => value && value.toLowerCase().includes(term))
  }) : records
  const linked = row().points.includes(q.id), selected = new Set(row().notes)
  const count = term ? '，匹配 ' + matches.length + ' 条' : ''
  function updateTotal() {
    const used = row().notes.filter(id => book.owner(id) === q.id).length
    const summary = '本题共 ' + q.observations.length + ' 条，本句已选 ' + used + ' 条' + count + '。'
    $('total').textContent = q.observations.length ? summary + '显示 ' + Math.min(limit, matches.length) + ' 条。' +
      (only ? '取消筛选可核对未选记录。' : '') : '本题暂无记录。可保留题号，回到研究记录补查。'
  }
  updateTotal()
  $('notes').replaceChildren()
  for (const n of matches.slice(0, limit)) {
    const src = sources.get(n.source), label = elem('label', '', 'note')
    label.dataset.side = n.stance
    const box = document.createElement('input')
    box.type = 'checkbox'
    box.autocomplete = 'off'
    box.value = n.id
    box.checked = selected.has(n.id)
    box.disabled = !linked
    box.onchange = () => {
      book.cite(row(), n.id)
      changed()
      showChosen()
      if (only) {
        const i = matches.indexOf(n)
        renderNotes()
        const visible = $('notes').querySelectorAll('input')
        const next = visible[i] || visible[i - 1] || $('only')
        next.focus()
      } else updateTotal()
    }
    const details = elem('span', '')
    details.append(elem('strong', data.stances[n.stance] + '　' + n.id),
      elem('span', n.finding, 'original'), elem('small', '条件　' + n.conditions),
      elem('small', n.source + '　' + n.location))
    const origin = elem('details', '')
    origin.append(elem('summary', '查看出处'), elem('small', src.citation))
    if (src.group) origin.append(elem('small', '同源组　' + src.group))
    label.append(box, details)
    const card = elem('div', '', 'card')
    card.append(label, origin)
    $('notes').append(card)
  }
  $('more').hidden = matches.length <= limit
}
function openPoint() {
  const q = current()
  if (!q) return
  $('question').textContent = q.question
  $('proposition').hidden = !q.proposition
  $('proposition').textContent = q.proposition ? '待检验　' + q.proposition : ''
  $('find').value = ''
  $('only').checked = false
  limit = 25
  showChosen()
  // Switching sentences in the reader needs no hidden picker cards.
  if ($('picker').hidden) $('notes').replaceChildren()
  else renderNotes()
  $('notes').scrollTop = 0
}
function lengthHint() {
  const value = $('text').value
  $('quote').textContent = value || '第 ' + (at + 1) + ' 句待填'
  $('quote').scrollTop = 0
  $('length').textContent = (value.length > 1000 ? '超限' : [...value].length) + ' / 500'
}
function navigate(i, focus = false) {
  at = i
  $('position').textContent = (at + 1) + ' / ' + rows.length
  $('jump').selectedIndex = at
  for (const k of ['section', 'text']) {
    $(k).value = row()[k]
    $(k).removeAttribute('aria-invalid')
  }
  lengthHint()
  $('prev').disabled = $('up').disabled = !at
  $('next').disabled = $('down').disabled = at === rows.length - 1
  $('remove').disabled = rows.length === 1
  $('insert').disabled = rows.length >= 1000
  $('undo').disabled = !book.canRestore() || rows.length >= 1000
  if (data.points.length) {
    $('point').value = row().points[0] || data.points[0].id
    openPoint()
  } else showChosen()
  if (!$('compare').hidden) renderCitations()
  if (focus) $(row().section ? 'text' : 'section').focus()
}
function shift(i) {
  const item = rows.splice(at, 1)[0]
  rows.splice(i, 0, item)
  return i
}
function restructure(action) {
  const i = action()
  changed()
  jumpList()
  navigate(i, true)
}
function switchDraft() {
  drafts[draft].at = at
  draft = 1 - draft
  book = drafts[draft].book
  rows = book.items
  clearPreview()
  $('which').textContent = draft ? '新清单' : '初始清单'
  $('blank').textContent = draft ? '返回初始清单' : '继续新清单'
  $('drafts').hidden = false
  jumpList()
  navigate(drafts[draft].at, true)
}
function output(download) {
  let content
  try {
    content = book.exportPlan()
  } catch (error) {
    if (error.field) {
      navigate(error.index)
      const input = $(error.field)
      input.setAttribute('aria-invalid', 'true')
      input.focus()
    }
    say(error.message, true)
    return
  }
  $('json').value = content
  $('result').hidden = false
  if (download) {
    try {
      const url = URL.createObjectURL(new Blob([content], {type: 'application/json'}))
      const a = document.createElement('a')
      a.href = url
      a.download = 'lines-' + data.plan.study.slice(0, 12) + (draft ? '-new.json' : '.json')
      document.body.append(a)
      try { a.click() } finally {
        a.remove()
        setTimeout(() => URL.revokeObjectURL(url), 30000)
      }
      say('已请求下载 ' + rows.length + ' 句。请核对保存的文件，未下载时可复制下方清单。')
      drafts[draft].dirty = false
      return
    } catch {
      say('未能下载，请复制下方清单，另存为 UTF-8 JSON 文件。', true)
    }
  } else say('共 ' + rows.length + ' 句，' + rows.filter(r => !r.text).length + ' 句未填原句，' +
    rows.filter(r => !r.points.length).length + ' 句尚未关联问题。请核对后保存。')
  $('json').focus()
  $('json').select()
}

$('version').textContent = '研究版本　' + data.plan.study.slice(0, 12)
$('scope').textContent = data.points.length ?
  '限本页的 ' + data.points.length + ' 道题及其全部记录。切换查看不会改变本句的选择。'
  : '这份清单没有选定问题。需要补选时请从原研究记录重新生成完整模板。'
$('evidence').hidden = !data.points.length
$('go').hidden = !data.points.length
$('go').onclick = () => { view(false); $('point').focus() }
$('pickView').onclick = () => view(false)
$('readView').onclick = () => view(true)
$('rest').onclick = () => renderCitations(true)
$('readPrev').onclick = () => readAt(at - 1)
$('readNext').onclick = () => readAt(at + 1)
$('back').onclick = () => $('text').focus()
for (const q of data.points) $('point').add(new Option(q.id + '　' + q.section, q.id))
for (const field of ['section', 'text']) {
  $(field).oninput = () => {
    row()[field] = $(field).value
    $(field).removeAttribute('aria-invalid')
    changed()
    $('jump').options[at].textContent = title(at)
    lengthHint()
  }
}
$('jump').onchange = () => navigate($('jump').selectedIndex)
$('blank').onclick = switchDraft
$('prev').onclick = () => navigate(at - 1)
$('next').onclick = () => navigate(at + 1)
$('up').onclick = () => restructure(() => shift(at - 1))
$('down').onclick = () => restructure(() => shift(at + 1))
$('remove').onclick = () => restructure(() => book.remove(at))
$('undo').onclick = () => restructure(book.restore)
$('insert').onclick = () => restructure(() => book.insert(at, false))
$('another').onclick = () => restructure(() => book.insert(at, true))
$('point').onchange = openPoint
$('bind').onclick = () => {
  book.bind(row(), current().id)
  changed()
  showChosen()
  renderNotes()
}
$('only').onchange = $('find').oninput = () => { limit = 25; renderNotes(); $('notes').scrollTop = 0 }
$('more').onclick = () => { limit += 25; renderNotes() }
$('show').onclick = () => output(false)
$('save').onclick = () => output(true)
window.addEventListener('beforeunload', event => {
  if (drafts.some(d => d.dirty)) { event.preventDefault(); event.returnValue = true }
})
jumpList()
navigate(0)
"""
