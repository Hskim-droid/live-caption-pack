'use strict';
(()=>{
 const fields=['schema','edition','record_id','kind','elapsed_seconds','timing','timer_resumes','reviewed_segments','independently_found_omissions','independently_found_reversals_or_number_errors','edited_segments','outcome','helpfulness','assistance','work_reopened','comparison'];
 const code=/^OB2-[A-Z2-7]{10}$/,rid=/^m-[a-f0-9]{24}$/;
 const counts=['reviewed_segments','independently_found_omissions','independently_found_reversals_or_number_errors','edited_segments'];
 const fail=()=>{throw new Error('v07 지표 JSON 두 개만 비교할 수 있습니다.');};
 function valid(x){
  if(!x||typeof x!=='object'||Array.isArray(x)||Object.keys(x).length!==fields.length||!fields.every(k=>Object.hasOwn(x,k)))fail();
  if(x.schema!=='openbox2-anonymous-metrics-v3'||x.edition!=='v07'||typeof x.record_id!=='string'||!rid.test(x.record_id)||!['actual','synthetic','unknown'].includes(x.kind))fail();
  if(!['manual','timer','unreliable','unknown'].includes(x.timing)||!Number.isInteger(x.timer_resumes)||x.timer_resumes<0||x.timer_resumes>999999)fail();
  for(const k of counts)if(x[k]!==null&&(!Number.isInteger(x[k])||x[k]<0||x[k]>999999))fail();
  if(x.elapsed_seconds!==null&&(!(typeof x.elapsed_seconds==='number')||!Number.isFinite(x.elapsed_seconds)||x.elapsed_seconds<=0||x.elapsed_seconds>86400))fail();
  if((x.elapsed_seconds===null)!==['unreliable','unknown'].includes(x.timing))fail();
  if(x.reviewed_segments===null&&counts.slice(1).some(k=>x[k]!==null))fail();
  if(Number.isInteger(x.reviewed_segments)&&counts.slice(1).some(k=>x[k]!==null&&(x.reviewed_segments===0||x[k]>x.reviewed_segments)))fail();
  if(x.outcome==='completed'&&(!Number.isInteger(x.reviewed_segments)||x.reviewed_segments===0))fail();
  if(!['completed','paused','stopped'].includes(x.outcome)||!['unknown','yes','no'].includes(x.helpfulness)||!['unknown','none','person'].includes(x.assistance)||!['unknown','yes','no'].includes(x.work_reopened))fail();
  const c=x.comparison;
  if(!c||typeof c!=='object'||Array.isArray(c)||Object.keys(c).length!==2||!['first','reuse_different_input','unlinked'].includes(c.stage)||(c.stage==='unlinked')!==(c.code===null)||(c.code!==null&&(typeof c.code!=='string'||!code.test(c.code))))fail();
  return x;
 }
 // Small JSON reader: preserves number spellings for integer fields and rejects duplicate decoded keys.
 function parse(raw){
  let i=0; const integer=new Set(['timer_resumes','reviewed_segments','independently_found_omissions','independently_found_reversals_or_number_errors','edited_segments']);
  const ws=()=>{while(/[\x20\x0a\x0d\x09]/.test(raw[i]))i++;}; const fail=()=>{throw new Error('v07 지표 JSON 두 개만 비교할 수 있습니다.');};
  const str=()=>{const start=i;if(raw[i++]!=='"')fail();let esc=false;while(i<raw.length){const c=raw[i++];if(c==='"'&&!esc)break;if(c==='\\'&&!esc)esc=true;else esc=false;}if(raw[i-1]!=='"')fail();try{return JSON.parse(raw.slice(start,i))}catch{fail();}};
  const val=(key,depth)=>{ws();if(raw[i]==='{')return obj(depth+1);if(raw[i]==='[')fail();if(raw[i]==='"')return str();for(const [s,v] of [['true',true],['false',false],['null',null]])if(raw.startsWith(s,i)){i+=s.length;return v;}const m=raw.slice(i).match(/^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?/);if(!m)fail();i+=m[0].length;if(integer.has(key)&&!/^(?:-?0|[1-9][0-9]*)$/.test(m[0]))fail();const n=Number(m[0]);if(!Number.isFinite(n))fail();return n;};
  const obj=depth=>{if(depth>2||raw[i++]!=='{')fail();ws();const out=Object.create(null),seen=new Set();if(raw[i]==='}'){i++;return out;}while(true){ws();const k=str();if(seen.has(k))fail();seen.add(k);ws();if(raw[i++]!==':')fail();out[k]=val(k,depth);ws();if(raw[i]==='}'){i++;return out;}if(raw[i++]!==',')fail();}};
  ws();const out=val('',0);ws();if(i!==raw.length)fail();return out;
 }
 const api={valid,parse}; if(typeof module!=='undefined')module.exports=api; else window.BXMetricsSchema=api;
})();
