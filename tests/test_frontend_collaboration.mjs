import test from 'node:test';
import assert from 'node:assert/strict';
import { canRunRound, createCollaboration } from '../server/gizmoapp_server/static/app/text/collaboration.js';
import { participantStack } from '../server/gizmoapp_server/static/app/text/participant-stack.js';
import { conversationMention } from '../server/gizmoapp_server/static/app/text/interaction-utils.js';

test('human mentions, explicit AI mentions and email addresses choose different paths', () => {
  const agents = [{id:'ai-grace',name:'Grace'},{id:'jack',name:'Jack'}];
  const people = [{id:'human-grace',name:'Grace',role:'member'},{id:'matthew',name:'Matthew Chen',role:'member'},{id:'pending',name:'Taylor',role:'invited'}];
  assert.equal(conversationMention('@Grace, thoughts?',agents,people)?.id,'human-grace');
  assert.equal(conversationMention('@Grace.ai，试试看',agents,people)?.id,'ai-grace');
  assert.equal(conversationMention('@Matthew Chen, your turn.',agents,people)?.isHuman,true);
  assert.equal(conversationMention('@Taylor hello',agents,people),null);
  assert.equal(conversationMention('Email matthew@example.com',agents,people),null);
});

test('sending to a person saves the recipient before deciding on AI without an allowance check', async () => {
  const original={window:global.window,document:global.document,fetch:global.fetch};
  const room={enabled:true,members:[{id:'member',name:'Matthew',role:'member'}],controllerId:'host',leaseUntil:9999999999,busy:false,epoch:1};
  const state={sessionId:'room',access:'owner',readOnly:false,navigationPending:false,restoreFailed:false,collaboration:room,
    authors:{},messages:[{kind:'participant',roundEnd:true}],roles:[],title:'Topic',paused:true,composeDraft:'@Matthew your thoughts?',
    draftAttachments:[],saveQueue:Promise.resolve(),sessionRevisions:new Map([['room',3]])};
  let payload;
  global.window={setInterval:()=>1,addEventListener(){},clearTimeout,setTimeout}; global.document={hidden:false};
  global.fetch=async(_url,options)=>{
    payload=JSON.parse(options.body);
    return new Response(JSON.stringify({session:{id:'room',access:'owner',revision:4,paused:true,participants:[],authors:{},
      messages:[{kind:'user',body:payload.body,recipientId:payload.recipientId}],collaboration:{...room,epoch:2}}}),{headers:{'Content-Type':'application/json'}});
  };
  const controller=createCollaboration({state,workspace:{profile:()=>({id:'host'}),uploading:()=>false,notify:assert.fail},sessionApi:p=>p,
    options:(method,data)=>({method,body:JSON.stringify(data)}),render(){},rememberDraft(){},checkpoint(){}});
  try {
    assert.equal(await controller.send(),true);
    assert.equal(payload.recipientId,'member'); assert.equal(payload.participantId,null);
    assert.equal(state.paused,true); assert.equal(state.composeDraft,'');
    assert.equal(state.messages.at(-1).recipientId,'member');
  } finally {controller.cancel(); Object.assign(global,original);}
});

test('the active browser judges a human exchange once, without blocking the saved message or starting an AI stream', async () => {
  const original={window:global.window,document:global.document,fetch:global.fetch};
  const gate={messageId:'human-1',state:'pending'};
  const room={enabled:true,controllerId:'member',leaseUntil:9999999999,busy:false,turnDecision:gate};
  const state={sessionId:'room',stage:'debate',access:'member',readOnly:false,navigationPending:false,restoreFailed:false,
    collaboration:room,authors:{},messages:[{id:'human-1',kind:'user',body:'@Host what do you think?',recipientId:'host'}],roles:[],
    paused:true,sessionRevisions:new Map([['room',4]])};
  let calls=0, resolve;
  global.window={setInterval:()=>1,addEventListener(){},clearTimeout,setTimeout};global.document={hidden:false};
  global.fetch=(_url,options)=>{
    calls++;assert.equal(_url,'/room/turn-decision');
    assert.equal(JSON.parse(options.body).messageId,'human-1');
    return new Promise(r=>{resolve=r;});
  };
  const controller=createCollaboration({state,workspace:{profile:()=>({id:'member'}),ensureReplyAvailable:assert.fail},sessionApi:p=>p,
    options:(method,data,timeoutMs)=>({method,body:JSON.stringify(data),timeoutMs}),render(){},rememberDraft(){},checkpoint(){}});
  try {
    const pending=controller.nextReply();
    await controller.nextReply();
    assert.equal(calls,1);assert.equal(state.messages.length,1);assert.equal(state.replyPending,undefined);
    resolve(new Response(JSON.stringify({session:{id:'room',access:'member',revision:5,paused:true,messages:state.messages,participants:[],
      collaboration:{...room,turnDecision:null}}}),{headers:{'Content-Type':'application/json'}}));
    await pending;await controller.nextReply();
    assert.equal(calls,1);assert.equal(state.paused,true);assert.equal(state.collaboration.turnDecision,null);
  } finally {controller.cancel();Object.assign(global,original);}
});

test('an approved exchange decision resumes AI with the chosen speaker; other members never judge it', async () => {
  const original={window:global.window,document:global.document,fetch:global.fetch};
  const room={enabled:true,controllerId:'member',leaseUntil:9999999999,busy:false,turnDecision:{messageId:'human-1',state:'pending'}};
  const state={sessionId:'room',stage:'debate',access:'member',readOnly:false,navigationPending:false,restoreFailed:false,
    collaboration:room,authors:{},messages:[{id:'human-1',kind:'user'}],roles:[{id:'a'}],paused:true,sessionRevisions:new Map([['room',4]])};
  let actor='host',calls=0;
  global.window={setInterval:()=>1,addEventListener(){},clearTimeout,setTimeout};global.document={hidden:false};
  global.fetch=async()=>{
    calls++;
    return new Response(JSON.stringify({session:{id:'room',access:'member',revision:5,paused:false,messages:state.messages,participants:state.roles,
      collaboration:{...room,turnDecision:null,requestedRole:'a'}}}),{headers:{'Content-Type':'application/json'}});
  };
  const controller=createCollaboration({state,workspace:{profile:()=>({id:actor}),ensureReplyAvailable:assert.fail},sessionApi:p=>p,
    options:(method,data,timeoutMs)=>({method,body:JSON.stringify(data),timeoutMs}),render(){},rememberDraft(){},checkpoint(){}});
  try {
    await controller.nextReply();assert.equal(calls,0);
    actor='member';await controller.nextReply();
    assert.equal(calls,1);assert.equal(state.paused,false);assert.equal(state.collaboration.requestedRole,'a');
    assert.equal(canRunRound(state.collaboration,'member'),true);
  } finally {controller.cancel();Object.assign(global,original);}
});

test('late exchange decisions cannot undo a newer pause or replace another conversation', async () => {
  const original={window:global.window,document:global.document,fetch:global.fetch};
  const room={enabled:true,controllerId:'host',leaseUntil:9999999999,busy:false,turnDecision:{messageId:'human-1',state:'pending'}};
  const state={sessionId:'room',stage:'debate',access:'owner',readOnly:false,navigationPending:false,restoreFailed:false,
    collaboration:room,authors:{},messages:[{id:'human-1',kind:'user'}],roles:[],paused:true,sessionRevisions:new Map([['room',4]])};
  let resolve;
  global.window={setInterval:()=>1,addEventListener(){},clearTimeout,setTimeout};global.document={hidden:false};
  global.fetch=()=>new Promise(r=>{resolve=r;});
  const controller=createCollaboration({state,workspace:{profile:()=>({id:'host'})},sessionApi:p=>p,
    options:(method,data,timeoutMs)=>({method,body:JSON.stringify(data),timeoutMs}),render(){},rememberDraft(){},checkpoint(){}});
  const saved={id:'room',access:'owner',revision:5,paused:false,messages:state.messages,participants:[],collaboration:{...room,turnDecision:null}};
  try {
    let pending=controller.nextReply();
    controller.apply({...saved,revision:6,paused:true});
    resolve(new Response(JSON.stringify({session:saved}),{headers:{'Content-Type':'application/json'}}));
    await pending;assert.equal(state.paused,true);assert.equal(state.sessionRevisions.get('room'),6);
    controller.apply({...saved,revision:7,paused:true,collaboration:room});
    pending=controller.nextReply();state.sessionId='other';
    resolve(new Response(JSON.stringify({session:{...saved,revision:8}}),{headers:{'Content-Type':'application/json'}}));
    await pending;assert.equal(state.sessionId,'other');assert.equal(state.sessionRevisions.get('room'),7);
  } finally {controller.cancel();Object.assign(global,original);}
});

test('only the active controller requests each reply; controller identity is separate from the host payer', () => {
  const room = { enabled:true, controllerId:'host', leaseUntil:200, busy:false };
  assert.equal(canRunRound(room,'host',199000),true);
  assert.equal(canRunRound(room,'member',199000),false);
  assert.equal(canRunRound({...room,busy:true},'host',199000),false);
  assert.equal(canRunRound(room,'host',200000),false);
  assert.equal(canRunRound(null,'host',0),false);
});

test('shared histories stay running past five replies and ignore old boundary markers', () => {
  const original={window:global.window,document:global.document};
  const room={enabled:true,payerId:'host',controllerId:'member',leaseUntil:9999999999,busy:false};
  const state={sessionId:'room',access:'member',messages:[],roles:[],authors:{},paused:false,sessionRevisions:new Map([['room',1]])};
  global.window={setInterval:()=>1,addEventListener(){}}; global.document={hidden:false};
  const controller=createCollaboration({state,workspace:{profile:()=>({id:'member'})},sessionApi:p=>p,options:()=>({}),render(){},rememberDraft(){},checkpoint(){}});
  try {
    const messages=Array.from({length:8},(_,index)=>({kind:'participant',id:'reply-'+index}));
    controller.apply({id:'room',access:'member',messages,participants:[],paused:false,revision:2,collaboration:room});
    assert.equal(state.paused,false);
    controller.apply({id:'room',access:'member',messages:[...messages,{kind:'participant',roundEnd:true}],participants:[],paused:false,revision:3,collaboration:room});
    assert.equal(state.paused,false);
    controller.apply({id:'room',access:'member',messages,participants:[],paused:true,revision:4,collaboration:room});
    assert.equal(state.paused,true);
  } finally {controller.cancel();Object.assign(global,original);}
});

test('a member resumes using the host allowance without checking their own balance', async () => {
  const original={window:global.window,document:global.document,fetch:global.fetch};
  const room={enabled:true,payerId:'host',controllerId:'host',leaseUntil:9999999999,busy:false};
  const state={sessionId:'room',access:'member',messages:[],roles:[],authors:{},paused:true,sessionRevisions:new Map([['room',1]])};
  let command;
  global.window={setInterval:()=>1,addEventListener(){},clearTimeout,setTimeout}; global.document={hidden:false};
  global.fetch=async(_url,options)=>{
    command=JSON.parse(options.body);
    return new Response(JSON.stringify({session:{id:'room',access:'member',messages:[],participants:[],paused:false,revision:2,
      collaboration:{...room,controllerId:'member'}}}),{headers:{'Content-Type':'application/json'}});
  };
  const controller=createCollaboration({state,workspace:{profile:()=>({id:'member'}),ensureReplyAvailable:assert.fail,notify:assert.fail},sessionApi:p=>p,
    options:(method,data)=>({method,body:JSON.stringify(data)}),render(){},rememberDraft(){},checkpoint(){}});
  try {
    await controller.toggle();
    assert.equal(command.paused,false);assert.equal(state.paused,false);
    assert.equal(state.collaboration.payerId,'host');assert.equal(state.collaboration.controllerId,'member');
  } finally {controller.cancel();Object.assign(global,original);}
});

test('the host allowance display refreshes when a member completes or cancels a funded reply', () => {
  const original={window:global.window,document:global.document};
  const room={enabled:true,payerId:'host',controllerId:'member',leaseUntil:9999999999,busy:true};
  const state={sessionId:'room',access:'owner',collaboration:room,messages:[],roles:[],authors:{},paused:false,savedParticipantReplyCount:0,sessionRevisions:new Map([['room',1]])};
  let refreshes=0;
  global.window={setInterval:()=>1,addEventListener(){}};global.document={hidden:false};
  const controller=createCollaboration({state,workspace:{profile:()=>({id:'host'}),refreshUsage:()=>refreshes++},sessionApi:p=>p,options:()=>({}),render(){},rememberDraft(){},checkpoint(){}});
  try {
    const saved={id:'room',access:'owner',messages:[{kind:'participant'}],participants:[],paused:false,revision:2,collaboration:{...room,busy:false}};
    controller.apply(saved);assert.equal(refreshes,1);
    controller.apply(saved);assert.equal(refreshes,1);
    controller.apply({...saved,collaboration:room});assert.equal(refreshes,1);
    controller.apply({...saved,revision:3});assert.equal(refreshes,2);
  } finally {controller.cancel();Object.assign(global,original);}
});

test('three avatar slots preserve join order, exclude pending people, and fall back to agents when solo', () => {
  const agents = [{id:'a'},{id:'b'},{id:'c'},{id:'d'}];
  const host = {id:'host',role:'owner',joinedAt:'2026-10-01T00:00:00Z'};
  const member = {id:'member',role:'member',joinedAt:'2026-10-02T00:00:00Z'};
  assert.deepEqual(participantStack([host],agents).map(p=>p.id),['a','b','c']);
  assert.deepEqual(participantStack([member,{id:'pending',role:'invited'},host],agents).map(p=>p.id),['host','member','a']);
  assert.deepEqual(agents.map(a=>a.id),['a','b','c','d']);
});

test('an older room response cannot replace the next conversation or a different account’s view', async () => {
  const original = {window:global.window,document:global.document,fetch:global.fetch};
  let resolve, actor='host';
  const state={sessionId:'old',readOnly:false,restoreFailed:false,navigationPending:false,collaboration:{enabled:true},sessionRevisions:new Map([['old',1]])};
  let renders=0;
  global.window={setInterval:()=>1,addEventListener(){},clearTimeout,setTimeout};
  global.document={hidden:false};
  global.fetch=()=>new Promise(r=>{resolve=r;});
  const controller=createCollaboration({state,workspace:{profile:()=>({id:actor}),syncHistory(){}},sessionApi:p=>p,options:()=>({}),render:()=>renders++,rememberDraft(){},checkpoint(){}});
  try {
    const pending=controller.sync();
    actor='member'; state.sessionId='new';
    resolve(new Response(JSON.stringify({session:{id:'old',collaboration:{enabled:true},messages:[{body:'Private old content'}]}}),{headers:{'Content-Type':'application/json'}}));
    await pending;
    assert.equal(state.sessionId,'new');
    assert.equal(state.messages,undefined);
    assert.equal(renders,0);
  } finally {
    controller.cancel();
    Object.assign(global,original);
  }
});

test('an unchanged live update never inserts an empty conversation into Ungrouped', async () => {
  const original={window:global.window,document:global.document,fetch:global.fetch};
  const room={enabled:true,members:[],controllerId:null,leaseUntil:0,busy:false};
  const state={sessionId:'room',access:'member',readOnly:false,navigationPending:false,restoreFailed:false,
    collaboration:room,authors:{},messages:[],roles:[],title:'A real title',paused:true,sessionRevisions:new Map([['room',4]])};
  let filed=0;
  global.window={setInterval:()=>1,addEventListener(){},clearTimeout,setTimeout};
  global.document={hidden:false};
  global.fetch=async()=>new Response(JSON.stringify({unchanged:true,revision:4,paused:true,collaboration:room,summary:null}),{headers:{'Content-Type':'application/json'}});
  const controller=createCollaboration({state,workspace:{profile:()=>({id:'member'}),recordSession:()=>filed++},sessionApi:p=>p,options:()=>({}),render(){},rememberDraft(){},checkpoint(){}});
  try { await controller.sync(); assert.equal(filed,0); assert.equal(state.title,'A real title'); }
  finally { controller.cancel(); Object.assign(global,original); }
});
