const test = require('node:test');
const assert = require('node:assert/strict');
const {answerDemo} = require('./engine.js');
const data = {
  leads: [
    {id:101,contact_name:'Rahul Sharma',property:'Maple Court',monthly_rent:24000,status:'Active'},
    {id:105,contact_name:'Rahul Sharma',property:'River Point',monthly_rent:22000,status:'Pending'},
    {id:102,contact_name:'Priya Mehta',property:'Lake View',monthly_rent:31000,status:'Pending'}
  ],
  chunks: [
    {lead_id:102,content:'The termination notice period is 45 days.',filename:'Priya.txt',page:1,document_id:1},
    {lead_id:null,content:'General rental policy: deposits are returned within 30 days.',filename:'Policy.txt',page:1,document_id:2}
  ]
};
test('structured rent and duplicate contact clarification', () => {
  assert.equal(answerDemo(data,{question:"What is Priya Mehta's monthly rent?"}).route,'sql');
  assert.equal(answerDemo(data,{question:"What is Rahul Sharma's monthly rent?"}).route,'clarification');
});
test('retrieves scoped documents and general policies', () => {
  const result = answerDemo(data,{question:'What is the notice period?',lead_id:102});
  assert.equal(result.route,'rag');
  assert.match(result.answer,/45 days/);
  assert.equal(result.sources[0].label,'Priya.txt');
  const general = answerDemo(data,{question:'What is the general rental policy on deposits?'});
  assert.equal(general.sources[0].label,'Policy.txt');
});
test('ambiguous question asks for scope', () => {
  assert.equal(answerDemo(data,{question:'What is the notice period?'}).allow_general,true);
});
