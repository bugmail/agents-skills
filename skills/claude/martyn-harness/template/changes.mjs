// 무엇이 바뀌었는지 본다. git·Perforce 와 상관없이 파일 크기와 수정 시각만 비교한다.
//   node harness/changes.mjs snapshot <이름>   지금 상태를 .artifacts/changes/<이름>.json 에 남긴다
//   node harness/changes.mjs diff <이름>       그 뒤로 더해진(A)·바뀐(M)·지워진(D) 파일을 출력한다. 기준선이 없으면 종료 코드 2
import { existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs'
const SKIP = new Set(['.git', '.artifacts', '.vs', 'node_modules', 'bin', 'obj', 'target', 'Binaries', 'Intermediate', 'Saved', 'DerivedDataCache'])
const [action, name] = process.argv.slice(2)
if (!['snapshot', 'diff'].includes(action) || !/^[A-Za-z0-9-]+$/.test(name || '')) { console.error('사용법: node changes.mjs snapshot|diff <이름>'); process.exit(1) }
function scan(folder = '.', found = {}) {
  for (const entry of readdirSync(folder, { withFileTypes: true })) {
    const path = folder === '.' ? entry.name : `${folder}/${entry.name}`
    if (entry.isDirectory()) { if (!SKIP.has(entry.name)) scan(path, found) }
    else if (entry.isFile()) { const { size, mtimeMs } = statSync(path); found[path] = `${size} ${mtimeMs}` }
  }
  return found
}
const file = `.artifacts/changes/${name}.json`
const now = scan()
if (action === 'snapshot') {
  mkdirSync('.artifacts/changes', { recursive: true }); writeFileSync(file, JSON.stringify(now)); console.log(`SNAPSHOT: ${name} 파일 ${Object.keys(now).length}개`)
} else {
  if (!existsSync(file)) { console.error(`기준선이 없다: ${file}`); process.exit(2) }
  const before = JSON.parse(readFileSync(file, 'utf8'))
  const lines = [...Object.keys(now).filter(path => now[path] !== before[path]).map(path => `${path in before ? 'M' : 'A'} ${path}`), ...Object.keys(before).filter(path => !(path in now)).map(path => `D ${path}`)]
  console.log(lines.sort().join('\n') || '바뀐 파일 없음')
}
