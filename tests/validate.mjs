// Run the Khronos glTF-Validator on each file:  node tests/validate.mjs a.glb b.glb
// Needs:  npm i gltf-validator
import fs from 'node:fs';
import validator from 'gltf-validator';

let bad = 0;
for (const file of process.argv.slice(2)) {
  const report = await validator.validateBytes(new Uint8Array(fs.readFileSync(file)));
  const { numErrors, numWarnings } = report.issues;
  console.log(`${numErrors || numWarnings ? 'FAIL' : 'ok  '} ${file}  errors=${numErrors} warnings=${numWarnings}`);
  for (const m of report.issues.messages.filter((x) => x.severity <= 1)) console.log(`     ${m.code} ${m.pointer ?? ''} ${m.message}`);
  if (numErrors || numWarnings) bad++;
}
process.exit(bad ? 1 : 0);
