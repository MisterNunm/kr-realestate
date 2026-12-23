// Writes which area of site/js/groups.js every located 단지 belongs to. First step of pipeline/areas/build.py.
// node pipeline/areas/assign.mjs site/data out.json
import { readFileSync, writeFileSync } from 'node:fs';
import { groupOf } from '../../site/js/groups.js';

const [data, out] = process.argv.slice(2);
const read = (path) => JSON.parse(readFileSync(`${data}/${path}`));
const covered = Object.keys(read('meta.json').coverage.apt);
writeFileSync(out, JSON.stringify(read('regions.json').regions.filter((r) => covered.includes(r.code)).map((r) => ({
  code: r.code, sido: r.sido,
  // Where a 행정동 without any 단지 goes.
  rest: groupOf(r, { dong: '', name: '' }),
  homes: read(`complexes/${r.code}.json`).complexes.filter((c) => c.lat).map((c) => [c.lng, c.lat, groupOf(r, c)]),
}))));
