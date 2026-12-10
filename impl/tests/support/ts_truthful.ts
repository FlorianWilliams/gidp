// Answers claims with the TypeScript engine's evaluator, for a Python test
// that checks both implementations against one oracle. Reads JSON cases on
// stdin: [{profile, key, value, claim}], writes the results as a JSON array.
import {readFileSync} from 'node:fs';
import {held,truthful} from '../../../impl-ts/src/evaluate.ts';
const cases=JSON.parse(readFileSync(0,'utf8'));
const out=cases.map((c:any)=>truthful(c.claim,held(c.profile,c.key,undefined,c.value??undefined),c.profile,{}));
process.stdout.write(JSON.stringify(out));
