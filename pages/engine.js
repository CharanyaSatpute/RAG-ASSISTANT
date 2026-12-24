// Browser-only demonstration using the same fictional records as the API.
function answerDemo(data, request) {
  const q = request.question.toLowerCase();
  const normalize = s => ' '+s.toLowerCase().replace(/[^a-z0-9]+/g,' ').trim()+' ';
  const contains = (text, phrase) => normalize(text).includes(normalize(phrase));
  const selected = data.leads.find(l => l.id === request.lead_id);
  let named = data.leads.filter(l => contains(q,l.contact_name));
  if (!named.length) named = data.leads.filter(l => contains(q,l.contact_name.split(' ')[0]));
  const clarify = (leads, answer) => ({
    route:'clarification', answer, sources:[],
    choices:leads.map(l => ({lead_id:l.id,label:l.contact_name+' · '+l.property})),
    allow_general:leads.length === 0, session_id:null
  });
  let target;
  if (request.scope !== 'general') {
    if (named.length) {
      const properties = named.filter(l => contains(q,l.property));
      if (properties.length) named = properties;
      else if (selected && named.some(l => l.id === selected.id)) named = [selected];
      if (named.length > 1) return clarify(named,'Which contact and property do you mean?');
      target = named[0];
    } else if (/[A-Z][a-z]+(?: [A-Z][a-z]+)?['’]s\b/.test(request.question)) {
      return {route:'not_found',answer:'No matching contact was found. Check the name or select a contact.',sources:[],choices:[]};
    } else if (!['general','standard policy','company policy','rental policy'].some(t => contains(q,t))) {
      if (selected) target = selected;
      else if (['contact','this lead','this lease','his','her','their'].some(t => contains(q,t)))
        return clarify(data.leads,'Please select the contact and property.');
      else return clarify([],'Is this about a specific contact or the general policy?');
    }
  }
  if (target && /\b(monthly rent|rent per month|rent amount|how much.*rent|what.*rent)\b/.test(q) &&
      !/\b(increase|raise|change|due|late|policy|clause)\b/.test(q)) {
    return {route:'sql',answer:target.contact_name+' · '+target.property+': monthly rent is ₹'+
      target.monthly_rent.toLocaleString('en-IN',{minimumFractionDigits:2})+'.',
      lead_id:target.id,sources:[{type:'database',label:'Lead #'+target.id}],choices:[]};
  }
  if (target && /\b(lead status|contact status|status of|what.*status)\b/.test(q)) {
    return {route:'sql',answer:target.contact_name+' · '+target.property+': lead status is '+target.status+'.',
      lead_id:target.id,sources:[{type:'database',label:'Lead #'+target.id}],choices:[]};
  }
  const stop = new Set('a an the is are was were be been of for to in on at and or my me what when how does do did this that it about from can please tell me has have with s lease document say says period policy general specific contact lead'.split(' '));
  const aliases = {rent:'rental',monthly:'month',termination:'terminate',terminating:'terminate',refund:'refundable',refunded:'refundable',deposits:'deposit'};
  const tokens = s => new Set((s.toLowerCase().match(/[a-z0-9]+/g)||[]).filter(t=>!stop.has(t)).map(t=>aliases[t]||t));
  let query = q;
  if (target) query = query.replace(target.contact_name.toLowerCase(),'').replace(target.contact_name.split(' ')[0].toLowerCase(),'').replace(target.property.toLowerCase(),'');
  const terms = tokens(query);
  const hits = data.chunks.filter(c => c.lead_id === (target ? target.id : null)).map(c => {
    const words = tokens(c.content);
    return {...c,score:[...terms].filter(t=>words.has(t)).length};
  }).filter(c=>c.score>0).sort((a,b)=>b.score-a.score).slice(0,3);
  if (!hits.length) return {route:'no_evidence',answer:'I could not find enough information in the selected documents to answer that.',sources:[],choices:[]};
  return {route:'rag',answer:hits[0].content+' [1]',lead_id:target ? target.id : null,choices:[],
    sources:hits.map(c=>({type:'document',label:c.filename,page:c.page,document_id:c.document_id,excerpt:c.content}))};
}
if (typeof module !== 'undefined') module.exports = {answerDemo};
