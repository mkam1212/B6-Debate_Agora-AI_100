// Presentation only: show at most three participants, without changing agent order.
export function participantStack(members, agents) {
  const people=(members||[]).filter(person=>person.role==='owner'||person.role==='member');
  const ordered=people.length>1?people.map((person,index)=>{
    const parsed=typeof person.joinedAt==='number'?person.joinedAt:Date.parse(person.joinedAt);
    return {person,index,joinedAt:Number.isFinite(parsed)?parsed:index};
  }).sort((a,b)=>a.joinedAt-b.joinedAt||a.index-b.index).map(({person})=>({...person,kind:'person'})):[];
  return [...ordered,...(agents||[]).map(agent=>({...agent,kind:'agent'}))].slice(0,3);
}
