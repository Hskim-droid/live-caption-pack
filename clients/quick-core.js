// The quick view accepts a strict subset of caption_pack.subtitles.
// Cue IDs, start and end times only come from the user-selected file.
'use strict';
(function(){
 const limit=1048576, enc=new TextEncoder();
 function requireThat(ok,why){if(!ok)throw new Error(why);}
 function plain(value,fmt){
   requireThat(typeof value==='string' && value.length<=8192 && [...value].length<=4096 &&
      value.split('\n').every(v=>v.trim()) && !/[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069\ud800-\udfff\ufeff]/u.test(value) &&
      !value.includes('-->'),'빈 줄, 시간 표시, 제어 문자 또는 지나치게 긴 줄을 확인하세요.');
   if(fmt==='srt')requireThat(!/[<>]|\{\\|&(?:[a-zA-Z]+|#\w+);/u.test(value),'기본 SRT는 서식 없는 문장만 지원합니다.');
   return value;
 }
 const clockS=/^\d\d:[0-5]\d:[0-5]\d,\d{3}$/;
 const clockV=/^(?:\d\d:)?[0-5]\d:[0-5]\d\.\d{3}$/;
 function ms(s,fmt){
   requireThat((fmt==='srt'?clockS:clockV).test(s),'시간 형식을 확인하세요.');
   const t=s.split(/[:,.]/).map(Number);
   if(t.length===3)t.unshift(0);
   return ((t[0]*60+t[1])*60+t[2])*1000+t[3];
 }
 function stripEnd(text){
   let end=text.length;
   while(end && text.charCodeAt(end-1)===10)end--;
   return text.slice(0,end);
 }
 function parse(text){
   requireThat(typeof text==='string'&&text.length<=limit&&enc.encode(text).length<=limit,'1 MiB 이하의 UTF-8 자막만 지원합니다.');
   const data=stripEnd(text.replace(/^\ufeff/,'').replaceAll('\r\n','\n'));
   requireThat(data.trim()&&!/[\r\ufeff]/u.test(data),'자막 형식과 인코딩을 확인하세요.');
   const fmt=data.startsWith('WEBVTT\n\n')?'vtt':'srt';
   const blocks=data.split(/\n{2,}/);
   if(fmt==='vtt')blocks.shift();
   requireThat(blocks.length>0&&blocks.length<=1000,'한 번에 1~1,000개 구간까지 열 수 있습니다.');
   const used=new Set();
   let last=-1;
   const cues=blocks.map((block,i)=>{
     try{
       const lines=block.split('\n');
       let label=null;
       if(!lines[0].includes('-->')){
         label=plain(lines.shift(),'vtt');
         const norm=label.normalize('NFC');
         requireThat(!used.has(norm)&&label===label.trim()&&[...label].length<=128&&
           !/^(?:NOTE(?:[ \t].*)?|REGION|STYLE|WEBVTT)$|[<>]/u.test(label),'지원하지 않거나 중복된 구간 번호입니다.');
         used.add(norm);
       }
       requireThat(fmt==='vtt'||/^[1-9]\d{0,8}$/.test(label??''),'양의 정수로 된 구간 번호가 필요합니다.');
       const line=lines.shift()??'',parts=line.split(/[ \t]+-->[ \t]+/);
       requireThat(parts.length===2,'시작과 종료 시각을 확인하세요.');
       const [start,end]=parts.map(t=>ms(t,fmt));
       requireThat(start>=last&&end>start,'시각이 뒤바뀌었거나 구간 길이가 0입니다.');
       last=start;
       let body=lines.join('\n');
       if(fmt==='vtt'){
         requireThat(!/[<>]|&(?!(?:amp|lt|gt);)(?:[a-zA-Z]+|#\w+);/u.test(body),
           '서식 없는 WebVTT 문장을 사용하세요.');
         body=body.replace(/&(amp|lt|gt);/g,(_,k)=>({amp:'&',lt:'<',gt:'>'})[k]);
       }
       return Object.freeze({label,line,start,end,source:plain(body,fmt)});
     }catch(error){throw Error(String(i+1)+'번째 구간에서 멈췄습니다. '+error.message);}
   });
   return Object.freeze({fmt,cues:Object.freeze(cues)});
 }
 const escapeVTT=s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
 function exportText(doc,edits){
   requireThat(Array.isArray(edits)&&doc.cues.length===edits.length,'구간 수가 다릅니다.');
   const blocks=doc.cues.map((c,i)=>{
     const e=edits[i];
     requireThat(e&&e.checked===true,'검토하지 않은 구간이 남았습니다.');
     const target=plain(e.target,doc.fmt);
     return (c.label===null?'':c.label+'\n')+c.line+'\n'+(doc.fmt==='vtt'?escapeVTT(target):target);
   });
   const out=(doc.fmt==='vtt'?'WEBVTT\n\n':'')+blocks.join('\n\n')+'\n\n';
   const back=parse(out);
   requireThat(back.fmt===doc.fmt&&back.cues.length===doc.cues.length&&back.cues.every((c,i)=>
     c.label===doc.cues[i].label && c.line===doc.cues[i].line && c.source===edits[i].target),'구간 번호, 시각 또는 번역문을 다시 확인하세요.');
   return out;
 }
 function answers(text,keys,fmt='srt'){
   requireThat(typeof text==='string'&&text.length<=65536&&Array.isArray(keys)&&keys.length>=1&&keys.length<=8&&
     new Set(keys).size===keys.length,'이번 요청문의 답만 붙여 넣으세요.');
   const rows=stripEnd(text.replaceAll('\r\n','\n')).split('\n');
   requireThat(rows.length===keys.length,'답변 줄 수가 맞지 않습니다. 제목이나 설명을 빼고 한 구간씩 확인하세요.');
   const out=new Map();
   for(const line of rows){
     const parts=/^([A-F0-9]{8}\.[1-9]\d{0,3}) \| (.+)$/u.exec(line);
     requireThat(parts&&keys.includes(parts[1])&&!out.has(parts[1]),'구간 번호가 다르거나 중복됐습니다. 이번 요청의 답을 확인하세요.');
     const target=parts[2].trim();
     requireThat(!/[A-F0-9]{8}\.[1-9]\d{0,3}\s*\|/u.test(target)&&target!=='?'&&target!=='직접 확인','서로 섞인 구간이나 확인할 문장을 따로 검토하세요.');
     out.set(parts[1],plain(target,fmt));
   }
   return keys.map(k=>out.get(k));
 }
 const numbers=s=>(s.normalize('NFKC').match(/[0-9]+(?:[.,:][0-9]+)*/g)||[]).join(';');
 function warn(original,target){
   if(!target.trim())return '';
   const notes=[];
   const a=original.normalize('NFKC').toLowerCase(),b=target.normalize('NFKC').toLowerCase();
   if(a.trim()===b.trim())notes.push('원문과 동일');
   if(numbers(a)!==numbers(b))notes.push('숫자·시각');
   const cues=[
    ['미만·이하',/미만|\b(?:under|less than|fewer than)\b/u,/이하|\b(?:at most|no more than|up to)\b/u],
    ['초과·이상',/초과|\b(?:over|more than|above)\b/u,/이상|\b(?:at least|or more)\b/u],
    ['승인·보류',/보류|미승인|반려|\b(?:hold|held|rejected|pending|defer)\b/u,/승인|\bapprov(?:e|ed|al)\b/u],
    ['부정 표현',/하지 *마|않|금지|불가|안 *돼|말아|\b(?:no|not|never|cannot)\b|n['’]t\b/u],
    ['쪽수·순번',/\d\s*쪽(?!째)|\d\s*pages?\b/u,/제\s*\d+\s*쪽|\bpage\s*\d/u]
   ];
   for(const [label,...pats] of cues)if(pats.some(re=>re.test(a)!==re.test(b)))notes.push(label);
   return notes.join(' · ');
 }
 // Plain-text paste only. Keep every value on one row and quote formula-like cells.
 function sheetCell(value){
   const text=String(value).replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]+/gu,' ');
   const probe=text.normalize('NFKC').replace(/^[\s\p{Cf}\p{Mn}]*/u,'');
   return /^[-=+@"'−]/u.test(probe)?"'"+text:text;
 }
 function deliver(doc,edits,to){
   const file=exportText(doc,edits);
   if(to==='video')return file;
   if(to==='document')return edits.map(e=>e.target).join('\n');
   requireThat(to==='sheets','결과를 가져갈 도구를 선택하세요.');
   const rows=doc.cues.map((cue,i)=>[cue.label??i+1,cue.start,cue.end,cue.source,edits[i].target]
     .map(sheetCell).join('\t'));
   return ['구간\t시작(ms)\t종료(ms)\t원문\t번역',...rows].join('\n');
 }
 const api=Object.freeze({parse,answers,exportText,plain,warn,limit,sheetCell,deliver});
 if(typeof module!=='undefined')module.exports=api;
 else window.QuickSubtitles=api;
})();
