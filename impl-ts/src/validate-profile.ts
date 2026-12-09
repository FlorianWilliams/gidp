import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {validateSchema,crossValidateProfile} from './schema.ts';
const profilePath=new URL('../../profiles/co-investment-0.1.profile.json',import.meta.url);
const schemaPath=new URL('../../profiles/manifest.schema.json',import.meta.url);
const pbytes=readFileSync(profilePath),sbytes=readFileSync(schemaPath);
const profile=JSON.parse(pbytes.toString()),schema=JSON.parse(sbytes.toString());
const schemaErrors=validateSchema(profile,schema),crossErrors=crossValidateProfile(profile);
const result={time:new Date().toISOString(),validator:'src/schema.ts: offline validation of the supplied schema keywords',profile_sha256:createHash('sha256').update(pbytes).digest('hex'),schema_sha256:createHash('sha256').update(sbytes).digest('hex'),schema_valid:schemaErrors.length===0,cross_fields_valid:crossErrors.length===0,schema_errors:schemaErrors,cross_field_errors:crossErrors,
 semantic_findings:['stage appears in opportunity_meaning but not in required_dimensions','ticket_meets has prose semantics but no wire encoding; D04 supplies one','budget priors and lead upper bound are absent; D07 requires an explicit public model','a lead compatibility hypothesis does not attest that a committed institutional lead exists; D20']};
if(process.argv[2])writeFileSync(process.argv[2],JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify(result,null,2));if(schemaErrors.length||crossErrors.length)process.exitCode=1;
