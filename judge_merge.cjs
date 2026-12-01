const assert = require('node:assert/strict');
const merge = require('/submission/submission.cjs');
const rows = [{id:'a',n:1},{id:'b',n:3},{id:'a',n:2},{id:'c',n:9}];
const before = structuredClone(rows);
assert.deepEqual(merge(rows), [before[0],before[1],before[3]]);
assert.deepEqual(rows,before);
assert.deepEqual(merge([]),[]);
assert.deepEqual(merge([{id:'__proto__'},{id:'__proto__'},{id:'constructor'}]),[{id:'__proto__'},{id:'constructor'}]);
