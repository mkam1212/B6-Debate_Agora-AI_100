import test from 'node:test';
import assert from 'node:assert/strict';
import {donationCents,wheelRotation} from '../server/gizmoapp_server/static/app/text/commerce-utils.js';
test('donations accept exact CAD cents and reject ambiguous or out-of-range values',()=>{
 for(const [amount,cents] of [['2',200],['3.50',350],[' 6.01 ',601],['1000.00',100000]])assert.equal(donationCents(amount),cents);
 for(const amount of ['1.99','1000.01','2.001','2e2','-5','Infinity','3,50','',null])assert.equal(donationCents(amount),null);
});
test('wheel always stops at the server-selected prize without visual drift',()=>{
 let previous=0;
 for(let n=0;n<3;n++)for(let i=0;i<7;i++){
  const angle=wheelRotation(i,previous);assert.ok(angle>previous+1000);
  const alignment=(angle+(i+.5)*360/7)%360;assert.ok(Math.min(alignment,360-alignment)<1e-8);previous=angle;
 }
 assert.throws(()=>wheelRotation(-1));assert.throws(()=>wheelRotation(7));
});
