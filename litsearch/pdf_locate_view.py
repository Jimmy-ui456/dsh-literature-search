"""Separate, optional PDF text navigation in a local table review."""
from __future__ import annotations

import math

from .pdf_locate import location_summary


def previews(report):
    """Use the same image renderer and budget. One crop per matching page, never per hit."""
    area = report.get("selection", {}).get("bbox", [0, 0, 100, 100])
    for page in report["pages"]:
        hits = page["text_locations"]["hits"]
        if hits:
            units = page["size_pdf_points"]
            region = [percent / 100 * size for percent, size in zip(area, units * 2, strict=True)]
            yield {"page": page["page"], "native": True, "units": units, "region": True, "area": region,
                   "text_only": True,
                   "cells": [{"source_box": h["bbox"], "text": h["text"], "fragment": h["fragment"],
                              "before": ("…" if h["before_clipped"] else "") + h["before"],
                              "after": h["after"] + ("…" if h["after_clipped"] else "")} for h in hits]}


def check_background(image, positions):
    """Flag uniform patches, never claim the visible ink matches the text layer."""
    remaining = image.width * image.height
    for hit in positions:
        x, y, right, bottom = hit["box"]
        box = (max(0, math.floor(x)), max(0, math.floor(y)),
               min(image.width, math.ceil(right)), min(image.height, math.ceil(bottom)))
        pixels = (box[2] - box[0]) * (box[3] - box[1])
        if not 0 < pixels <= remaining:
            continue
        remaining -= pixels
        with image.crop(box) as crop:
            if all(lo == hi for lo, hi in crop.getextrema()):
                hit["flat_preview"] = True


def payload(report, rendered):
    # The renderer uses a common projection format. Do not add positions to the grid queues.
    pages = [{"page": p["page"], "hits": p["cells"],
              **{k: p[k] for k in ("png", "size", "warning") if k in p}} for p in rendered]
    return {**location_summary(report), "pages": pages}


CSS = """
#locatePanel{border-top:4px solid #166356;margin:0 0 22px;overflow-wrap:anywhere}
#locatePanel select{min-width:0;max-width:100%;font-variant-numeric:tabular-nums}
#locatePanel .buttons{gap:6px}
#locatePanel a{color:#005f57;text-underline-offset:.22em}
#locatePanel a:focus-visible,#locFrame:focus-visible{outline:3px solid #b35410;outline-offset:3px}
#locatePanel p{margin:6px 0}
#locControls{display:grid;grid-template-columns:minmax(140px,2fr) minmax(160px,3fr) auto;gap:10px;
 align-items:end;background:#f0f5f4;border-radius:10px;padding:12px;margin:12px 0}
#locControls select{display:block;width:100%;margin-top:4px}
#locPassage{font-size:18px;line-height:1.65}
#locGrid{font-size:15px;color:#3b5053}
#locToCell{background:#115f55;color:#fff}
#locBack{font-size:14px}
#locScope{padding:10px 12px;border-radius:6px}
#locFrame{overflow:auto;max-height:48vh;border:1px solid #c9dad6;border-radius:8px;background:#edf2f1;margin-top:10px}
#locSurface{position:relative;min-width:520px;width:100%;margin:auto}
#locImage{display:block;width:100%;height:auto;cursor:auto}
#locRect{position:absolute;background:#e38c251c;pointer-events:none}
#locRect::before,#locRect::after{content:"";position:absolute;left:0;right:0;height:3px;
 border-radius:2px;background:#ba5006}
#locRect::before{bottom:calc(100% + 1px)}#locRect::after{top:calc(100% + 1px)}
@media(max-width:760px){
 #locatePanel{padding:13px}#locControls{grid-template-columns:minmax(0,1fr) auto;gap:6px;padding:6px;margin:8px 0}
 #locControls label:first-child{grid-column:1/-1}
 #locControls label span{display:none}
 #locControls select,#locControls button{font-size:14px;min-height:38px;padding:5px 6px;margin-top:0}
 #locControls .buttons{justify-content:space-between;gap:4px}#locPassage{font-size:16px}
 #locBox{font-size:13px}
}
""".encode()


PANEL = """<section class="panel" id="locatePanel" aria-labelledby="locTitle">
<div class="bar"><h2 id="locTitle">回查 PDF 文字</h2><small id="locTotal"></small></div>
<p class="note">仅查所选范围的原生文字。片段可能在更长的数字、正文或脚注中。请对照原页核对正负号、单位和行列。</p>
<p class="warn" id="locScope" hidden></p>
<div id="locControls"><label><span>查找内容</span><select id="locTerm" aria-label="查找内容"></select></label>
<label><span>原文位置</span><select id="locPick" aria-label="原文位置"></select></label>
<div class="buttons"><button id="locPrev">上一处</button><button id="locNext">下一处</button></div></div>
<div aria-live="polite"><p id="locPassage" class="raw"><bdi id="locBefore"></bdi><mark id="locText"></mark><bdi id="locAfter"></bdi></p>
<p id="locStatus"></p><p id="locGrid" hidden></p></div>
<div class="bar" id="locBar"><a id="locLink">本处链接</a><button id="locZoom" aria-pressed="false">查看原尺寸</button>
<button type="button" id="locInk">隐藏标线</button>
<button type="button" id="locToCell" hidden></button></div>
<p class="warn" id="locWarning" hidden></p>
<div id="locFrame" tabindex="0" role="region" aria-label="原页图像，可滚动核对上下文" hidden>
<div id="locSurface"><img id="locImage" alt="所查页面或选区，可用橙色标线查看文字位置"><i id="locRect" aria-hidden="true"></i></div></div>
<small id="locBox"></small>
<p class="note">文字层可能被遮挡或不可见。标线只提示位置，未判定表格归属。数量与表格复核分开计算。链接仅用于本份报告。</p>
</section>
""".encode()


# Compare only the selected hit, against original point coordinates, never rounded image pixels.
GRID_CHECK = r"""
  function tablePosition(groups,page,hit){
    const skip=reason=>({reason});
    if(!page.png || !hit.box || hit.flat_preview)return skip('unavailable');
    const [left,top,right,bottom]=hit.source_box;
    let any=false, match, inside=false;
    for(const group of groups){
      if(!group.native || group.secondary || group.region || group.page!==page.page)continue;
      if(!group.png || group.warning)return skip('unavailable');
      for(const cell of group.cells){
        // Missing or unprojected grid positions make a unique match uncertain.
        if(!cell.source_box || !cell.box)return skip('unavailable');
        any=true;
        const [x,y,r,b]=cell.source_box;
        if(x>=right || r<=left || y>=bottom || b<=top)continue;
        if(match)return skip('overlap');
        match=cell;
        inside=x<=left && y<=top && right<=r && bottom<=b;
      }
    }
    if(!match)return skip(any?'outside':'none');
    if(!inside)return skip('boundary');
    const v=match.value;
    return {cell:match,reason:v===hit.text?'exact':v?.includes(hit.text)?'part':'different'};
  }
"""


SCRIPT = r"""
{
""" + GRID_CHECK + r"""
  const {pages,queries,unsearched}=doc.locations;
  const term=el('locTerm'), pick=el('locPick'), frame=el('locFrame'), image=el('locImage');
  const surface=el('locSurface'), rect=el('locRect'), zoom=el('locZoom'), panel=el('locatePanel');
  const grid=el('locGrid'), toCell=el('locToCell'), toHit=document.createElement('button');
  toHit.type='button';toHit.id='locBack';toHit.textContent='返回文字位置';toHit.hidden=true;
  el('address').after(toHit);
  toHit.onclick=()=>{
    panel.scrollIntoView({block:'start'});
    toCell.focus({preventScroll:true});
  };
  const messages={
    unavailable:'部分位置或原图无法核对，请查看原件。',
    none:'本页没有可对照的文字层单元格，请直接核对原图。',
    outside:'文字在已识别的格框外。请核对表格是否漏行，或该处是否出自正文、脚注。',
    boundary:'文字超出一个格框的边界，请核对原图。',
    overlap:'文字与多个格框重叠，请核对原图中的行列。',
    exact:'格内文字与查找内容相同。仍要核对表头、行名和单位。',
    part:'格内还有其他字符。请核对符号、小数位和注记。',
    different:'该格读数没有相同字面，请对照原图复查。'
  };
  function resetGrid(){
    grid.hidden=toCell.hidden=toHit.hidden=true;
    toCell.onclick=null;
  }
  function compareGrid(){
    if(!box || frame.hidden || !image.complete || !image.naturalWidth)return;
    const {p,h}=items[pick.selectedIndex];
    const {reason,cell}=tablePosition(doc.groups,p,h);
    grid.hidden=false;
    txt('locGrid',messages[reason]+(cell && (cell.rows>1 || cell.cols>1)?'这是合并格，行列号取左上角。':''));
    if(!cell)return;
    txt('locToCell','对照第 '+cell.r+' 行第 '+cell.c+' 列');
    toCell.hidden=false;
    toCell.onclick=()=>{
      filter('all',cell);
      toHit.hidden=false;
      el('groups').parentElement.scrollIntoView({block:'start'});
      toHit.focus({preventScroll:true});
    };
  }
  const reason={no_native_text:'无原生文字',unsupported_geometry:'旋转或裁切页',
                unavailable:'文字不可用',unmapped_text:'版面无法对应'};
  const warnings=unsearched.map(p=>'第 '+p.page+' 页 · '+reason[p.reason]);
  const entries=new Map();
  for(const q of queries){
    entries.set(q.text,[]);
    term.add(new Option(q.text+'　·　'+q.matches+' 处',String(term.length)));
    if(q.unplaced)warnings.push('“'+q.text+'” 另有 '+q.unplaced+' 处无法可靠标出，请对照原页');
  }
  for(const p of pages)for(const h of p.hits)entries.get(h.text).push({p,h});
  txt('locTotal',queries.length+' 项查找　·　'+pages.length+' 页有定位');
  txt('locScope',warnings.join('。'));
  el('locScope').hidden=!warnings.length;
  let items=[], currentPage, box, full=false;
  function center(){
    if(!box || frame.hidden)return;
    const [x,y,r,b]=box, [w,h]=currentPage.size;
    frame.scrollLeft=(x+r)/2/w*surface.clientWidth-frame.clientWidth/2;
    frame.scrollTop=(y+b)/2/h*surface.clientHeight-frame.clientHeight/2;
  }
  function scale(){
    if(!box)return;
    surface.style.minWidth=full?'0':'min(600px, '+currentPage.size[0]+'px)';
    surface.style.width=full?currentPage.size[0]+'px':'100%';
    zoom.setAttribute('aria-pressed',String(full));
    zoom.textContent=full?'适应宽度':'查看原尺寸';
    center();
  }
  function show(i){
    resetGrid();
    const has=items.length>0;
    el('locPrev').disabled=el('locNext').disabled=items.length<2;
    el('locPassage').hidden=el('locBar').hidden=el('locBox').hidden=!has;
    el('locWarning').hidden=true;
    frame.hidden=true;
    box=null;
    if(!has){
      const q=queries[term.selectedIndex];
      txt('locStatus','“'+q.text+'”　'+(q.unplaced?'有匹配，但无法可靠标出位置。':
          (unsearched.length===doc.page_count?'所选页面均无法查找原生文字。':'可查范围内未找到相同字面。请检查原页和符号。')));
      return;
    }
    i=(i+items.length)%items.length;
    pick.selectedIndex=i;
    const {p,h}=items[i];
    txt('locBefore',h.before);txt('locText',h.text);txt('locAfter',h.after);
    txt('locStatus',h.fragment?'前后有相连字符，请核对完整读数。':'');
    txt('locBox','原页坐标（左、上、右、下，点）　'+h.source_box.map(v=>v.toFixed(2)).join('，'));
    el('locLink').href='#pdf-text-'+(term.selectedIndex+1)+'-'+(i+1);
    el('locInk').hidden=zoom.hidden=!p.png||!h.box;
    if(zoom.hidden){
      txt('locWarning',p.warning||'图像无法对应，请回原页核对。');
      el('locWarning').hidden=false;
      return;
    }
    if(h.flat_preview){
      txt('locWarning','文字层有记录，但框内图像为单一颜色。请核对原件中该内容是否可见。');
      el('locWarning').hidden=false;
    }
    if(currentPage!==p){
      currentPage=p;
      image.width=p.size[0];image.height=p.size[1];
      image.src='data:image/png;base64,'+p.png;
    }
    box=h.box;
    const [x,y,r,b]=box,[w,v]=p.size;
    Object.assign(rect.style,{left:x/w*100+'%',top:y/v*100+'%',width:(r-x)/w*100+'%',height:(b-y)/v*100+'%'});
    frame.hidden=false;
    scale();
    compareGrid();
  }
  function select(q,i){
    term.selectedIndex=q;
    items=entries.get(queries[q].text);
    const choices=items.map(({p},index)=>new Option((index+1)+' / '+items.length+' · 第 '+p.page+' 页',String(index)));
    pick.disabled=!items.length;
    pick.replaceChildren(...(items.length?choices:[new Option('无可显示位置')]));
    show(i);
  }
  function fromLink(){
    const m=/^#pdf-text-([1-9][0-9]{0,2})-([1-9][0-9]{0,4})$/.exec(location.hash);
    if(!m||!queries[m[1]-1]||Number(m[2])>queries[m[1]-1].matches)return false;
    select(m[1]-1,m[2]-1);
    panel.scrollIntoView({block:'start'});
    return true;
  }
  term.onchange=()=>select(term.selectedIndex,0);
  pick.onchange=()=>show(pick.selectedIndex);
  el('locPrev').onclick=()=>show(pick.selectedIndex-1);
  el('locNext').onclick=()=>show(pick.selectedIndex+1);
  zoom.onclick=()=>{full=!full;scale();};
  el('locInk').onclick=()=>{
    rect.hidden=!rect.hidden;
    txt('locInk',rect.hidden?'显示标线':'隐藏标线');
  };
  image.onload=()=>{center();compareGrid();};
  image.onerror=()=>{
    resetGrid();
    currentPage=box=null;
    frame.hidden=zoom.hidden=el('locInk').hidden=true;
    txt('locWarning','图像无法显示，请回原页核对。');
    el('locWarning').hidden=false;
  };
  panel.addEventListener('keydown',e=>{
    if(e.key==='ArrowRight'||e.key==='ArrowLeft')e.stopPropagation();
  });
  window.addEventListener('resize',center);
  window.addEventListener('hashchange',fromLink);
  if(!fromLink())select(0,0);
}
"""
