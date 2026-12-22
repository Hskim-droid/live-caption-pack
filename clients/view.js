'use strict';
const query=new URLSearchParams(location.search);
const id=query.get('session');
const modes={meeting:'회의',mobile:'모바일',stage:'무대'};
const mode=Object.hasOwn(modes,query.get('mode'))?query.get('mode'):'meeting';
const statusText=document.getElementById('status');
const feed=document.getElementById('feed'), empty=document.getElementById('empty');
document.documentElement.className=mode;
document.getElementById('mode').textContent=modes[mode];
const rows=new Map();
function el(tag,text,cls=''){const e=document.createElement(tag);e.textContent=text;e.className=cls;return e;}
function render(){
 const last=Array.from(rows.values()).sort((a,b)=>a.t0-b.t0||a.seg-b.seg).slice(mode==='stage'?-1:mode==='mobile'?-5:-3);
 const children=[];
 for(const item of last){
  const article=el('article','');article.dataset.seg=String(item.seg);
  const speaker=item.speaker?item.speaker+' · ':'';
  article.append(el('h2',speaker+(item.state==='partial'?'인식 중':item.state==='edited'?'원문 수정':'원문 확정')));
  const text=el('p',item.committed);text.lang=item.lang;
  if(item.tail)text.append(el('span',item.tail,'tail'));
  article.append(text);
  if(item.target){
   const note=item.checked?'검토 완료':'번역 초안';
   // Large public views must not display unreviewed translation.
   if(item.checked||mode==='meeting'){
     const tr=el('p',item.target,'translated'+(item.checked?'':' draft'));
     tr.lang=item.dst;article.append(el('h2',note),tr);
   }
  }
  children.push(article);
 }
 feed.replaceChildren(...children);empty.hidden=!!last.length;
}
if(!/^[0-9a-f]{32}$/.test(id||'')){statusText.textContent='회의 번호 확인 필요';empty.textContent='편집기에서 회의 연결을 열고 화면을 선택하세요.';}
else{
 const socket=new WebSocket('ws://'+location.host+'/sessions/'+id+'/view?mode='+mode);
 socket.onopen=()=>statusText.textContent='연결됨';
 socket.onmessage=e=>{
  const row=JSON.parse(e.data),prev=rows.get(row.seg);
  if(!prev||prev.rev<=row.rev){rows.set(row.seg,row);render();}
 };
 socket.onclose=()=>{statusText.textContent='연결 종료';rows.clear();feed.replaceChildren();empty.hidden=false;empty.textContent='회의 연결을 다시 확인하세요.';};
}
