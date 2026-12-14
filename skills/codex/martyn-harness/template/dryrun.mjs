// harness.workflow.js 를 에이전트 없이 돌려 본다: node dryrun.mjs (PACKAGES 를 바꾼 뒤에는 node dryrun.mjs --plan ['<실행 인자 JSON>'] 으로 실제 계획을 먼저 본다)
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import assert from 'node:assert/strict'
const source = readFileSync(fileURLToPath(new URL('./harness.workflow.js', import.meta.url)), 'utf8').replace('export const meta', 'const meta')
const AsyncFunction = (async () => {}).constructor
const block = (severity = '중요', title = '가짜 지적') => ({ severity, file: 'src/x.cs', line: 1, title, detail: '모의' })
// 시험은 아래 묶음으로 돈다. 실제 PACKAGES 와 상관없다.
const FIXTURE = [['A', []], ['B', ['A']], ['C', ['A']], ['D', ['B']], ['E', []]].map(([id, needs]) => ({ id, goal: id, tasks: ['t'], paths: [`src/${id}/`], needs, acceptance: ['조건 하나', '(선택) 브로커 시험'], lenses: ['correctness', 'concurrency'] }))

async function run({ args = {}, raw, packages = FIXTURE, reply = () => undefined, delay = () => 0 } = {}) {
  const script = packages ? source.replace(/const PACKAGES = \[[\s\S]*?\n\]/, () => `Object.assign(PROJECT, ${JSON.stringify({ repository: 'D:/r', context: '모의', protectedPaths: ['harness/'], completionCriteria: ['전체 통과'], fullReviewLenses: { design: 'a', integration: 'b', correctness: 'c', tests: 'd' } })}, { verifyCommand: pkg => 'verify ' + pkg.id, fullVerifyCommand: 'verify all' })\nconst PACKAGES = ${JSON.stringify(packages)}`) : source
  const calls = [], events = []
  const agent = async (prompt, options) => {
    if (packages) assert(!/undefined|\[object Object\]/.test(prompt), `안내문에 빈 값: ${options.label}`)
    assert(options.effort, `추론 강도 없음: ${options.label}`)
    calls.push({ ...options, prompt }); events.push(`시작 ${options.label}`)
    for (let turn = 0; turn <= delay(options.label); turn++) await new Promise(resolve => setImmediate(resolve))
    events.push(`끝 ${options.label}`)
    const given = reply(options.label, prompt)
    if (given instanceof Error) throw given
    if (given !== undefined) return given
    const kind = options.label.split(/[:#]/)[0]
    if (kind === 'implement' || kind === 'fix') return { summary: '', files: [`src/${options.label.replace(/\W/g, '_')}.cs`], unresolved: [] }
    if (kind === 'review' || kind === 'fullreview') return { findings: [], filesRead: 3, codexExitCode: 0 }
    if (kind === 'triage') return { verdicts: [] }
    return verdict(prompt)
  }
  const verdict = prompt => ({ exitCode: 0, failedChecks: [], testsRun: 5, outOfScopeFiles: [], criteria: Array.from({ length: Number((prompt.match(/완료 조건 (\d+)개를/) || [])[1]) || prompt.split('번호마다 판정한다.')[1].match(/^\d+\. /gm).length }, (_, index) => ({ number: index + 1, result: '통과', evidence: 'x' })) })
  const parallel = thunks => Promise.all(thunks.map(thunk => thunk().catch(() => null)))
  const result = await new AsyncFunction('agent', 'parallel', 'log', 'args', script)(agent, parallel, () => {}, raw === undefined ? { codexReviews: false, ...args } : raw)
  return { result, calls, events, labels: calls.map(call => call.label), count: prefix => calls.filter(call => call.label.startsWith(prefix)).length, prompt: label => calls.find(call => call.label === label).prompt }
}

if (process.argv[2] === '--plan') {
  try {
    const { labels, result } = await run({ packages: null, args: process.argv[3] ? JSON.parse(process.argv[3]) : {} })
    console.log(labels.join('\n')); console.log(`에이전트 ${labels.length}개, ${result.status}`)
    if (result.status !== '통과') { console.log(JSON.stringify(result.packages.flatMap(item => item.remaining).concat(result.failures || []), null, 1)); process.exit(1) }
    process.exit(0)
  } catch (error) { console.log(`계획 오류: ${error.message}`); process.exit(1) }
}

const verdictOf = (changes, count = 2) => ({ exitCode: 0, failedChecks: [], testsRun: 5, outOfScopeFiles: [], criteria: Array.from({ length: count }, (_, index) => ({ number: index + 1, result: '통과', evidence: 'x' })), ...changes })
const only = (label, value) => given => (given === label ? value : undefined)
const reviewA = findings => ({ findings, filesRead: 1 })
const packageOf = (item, id) => item.result.packages.find(pkg => pkg.id === id)
const tests = {
  '모두 통과하면 수정 없이 끝나고 전체 판정은 한 번이다': async () => { const r = await run(); assert.equal(r.result.status, '통과'); assert.equal(r.count('fix:'), 0); assert.equal(r.count('gate#'), 1); assert.equal(r.count('fullreview:'), 4); assert.equal(r.count('triage:'), 0) },
  '기다리는 묶음이 끝나면 다른 묶음을 기다리지 않고 시작한다': async () => { const r = await run({ delay: label => (label === 'implement:C' ? 50 : 0) }); assert(r.events.indexOf('시작 implement:D') < r.events.indexOf('끝 implement:C')); assert(r.events.indexOf('끝 verify:B#0') < r.events.indexOf('시작 implement:D')) },
  '빠르기가 달라도 이름표가 같다': async () => { const a = await run(), b = await run({ delay: label => (label.includes(':B') ? 9 : 0) }); assert.deepEqual([...a.labels].sort(), [...b.labels].sort()) },
  '차례로만 이어진 계획은 멈춘다': async () => { const chain = FIXTURE.slice(0, 2); await assert.rejects(run({ packages: chain }), /한 세션이 직접/); assert.equal((await run({ packages: chain, args: { allowSerial: true } })).result.status, '통과') },
  '동시에 도는 묶음의 폴더가 겹치면 멈춘다': async () => { await assert.rejects(run({ packages: FIXTURE.map(pkg => (pkg.id === 'C' ? { ...pkg, paths: ['src\\B\\sub'] } : pkg)) }), /같은 곳을 고친다/) },
  '순환과 없는 묶음은 멈춘다': async () => { await assert.rejects(run({ packages: FIXTURE.map(pkg => (pkg.id === 'A' ? { ...pkg, needs: ['D'] } : pkg)) }), /서로를 기다린다/); await assert.rejects(run({ args: { donePackages: ['B'] } }), /앞의 A/) },
  '막힌 지적은 고치고 확인 하나만 돈다': async () => { const r = await run({ reply: only('review:A:correctness#0', reviewA([block()])) }); assert.equal(r.result.status, '통과'); assert.deepEqual(r.labels.filter(label => /^review:A:.*#1/.test(label)), ['review:A:recheck#1']); assert(r.prompt('review:A:recheck#1').includes('가짜 지적')) },
  '파일:줄로 반박한 지적만 빠진다': async () => {
    const with_ = evidence => run({ reply: label => (label === 'review:A:correctness#0' ? reviewA([block('보통', '앞 지적'), block()]) : label === 'triage:A#0' ? { verdicts: [{ number: 1, refuted: true, severity: '중요', evidence }] } : undefined) })
    const good = await with_('src/x.cs:9 가 막는다'), bad = await with_('드물다'); assert.equal(good.count('fix:A'), 0); assert.equal(packageOf(good, 'A').triageChanges.length, 1); assert(packageOf(good, 'A').later.some(item => item.title === '앞 지적')); assert.equal(bad.count('fix:A'), 1) },
  '지적 확인이 죽으면 지적을 그대로 고친다': async () => { const r = await run({ reply: label => (label === 'review:A:correctness#0' ? reviewA([block()]) : label.startsWith('triage:') ? null : undefined) }); assert.equal(r.count('fix:A'), 1) },
  '리뷰가 빠진 관점은 다음 회차에 처음부터 보고, 계속 빠지면 실패한다': async () => { const once = await run({ reply: label => (label.startsWith('review:A:correctness#0') ? null : undefined) }); assert.equal(once.result.status, '통과'); assert.equal(once.count('fix:A'), 0); assert.equal(once.count('review:A:recheck'), 0); const always = await run({ reply: label => (label.startsWith('review:A:correctness') ? null : undefined) }); assert.equal(packageOf(always, 'A').status, '실패') },
  '판정이 거짓이면 통과하지 못한다': async () => { for (const bad of [{ exitCode: 1 }, { testsRun: 0 }, { failedChecks: ['x'] }, { outOfScopeFiles: ['harness/v.ps1'] }, { criteria: [] }, { criteria: [{ number: 1, result: '미검증', evidence: 'x' }, { number: 2, result: '통과', evidence: 'x' }] }]) { const r = await run({ reply: label => (label.startsWith('verify:A') ? verdictOf(bad) : undefined) }); assert.equal(packageOf(r, 'A').status, '실패', JSON.stringify(bad)) } },
  '선택 조건의 미검증은 막지 않고 결과에 남는다': async () => { const r = await run({ reply: label => (label.startsWith('verify:A') ? verdictOf({ criteria: [{ number: 1, result: '통과', evidence: 'x' }, { number: 2, result: '미검증', evidence: '브로커 없음' }] }) : undefined) }); assert.equal(r.result.status, '통과'); assert(packageOf(r, 'A').unverified[0].includes('브로커 없음')) },
  '실패한 묶음은 기다리던 묶음만 막고, 끝난 묶음을 알려 준다': async () => { const r = await run({ reply: label => (label === 'implement:B' ? null : undefined) }); assert.equal(r.count('implement:B'), 1); assert.equal(packageOf(r, 'C').status, '통과'); assert.equal(packageOf(r, 'D').status, '건너뜀'); assert.deepEqual(r.result.donePackages, ['A', 'C', 'E']); const next = await run({ args: { donePackages: r.result.donePackages } }); assert.equal(next.count('implement:'), 2); assert.equal(next.result.status, '통과') },
  '전체 리뷰는 고친 뒤 확인 하나만 돌고 전체 판정을 다시 돌린다': async () => { const r = await run({ reply: only('fullreview:design#0', reviewA([block()])) }); assert.equal(r.result.status, '통과'); assert.equal(r.count('fullreview:'), 5); assert.equal(r.count('gate#'), 2); assert(r.prompt('fullreview:recheck#1').includes('src/fix_final_1.cs')) },
  '전체 리뷰 전의 판정 실패는 고친 뒤 네 관점이 모두 본다': async () => { const r = await run({ reply: only('gate#0', verdictOf({ exitCode: 1 }, 1)) }); assert.equal(r.result.status, '통과'); assert.equal(r.count('fullreview:'), 4) },
  '끝내 막히면 다음 실행에 줄 값을 돌려주고, 그것으로 이어 받는다': async () => { const r = await run({ reply: label => (label === 'fullreview:design#0' || label.startsWith('fullreview:recheck') ? reviewA([block()]) : undefined) }); assert.equal(r.result.status, '통과하지 못함'); assert.equal(r.count('fix:final'), 2); assert.equal(r.result.priorFullReview.files.length, 2); const next = await run({ args: { donePackages: ['A', 'B', 'C', 'D', 'E'], priorFullReview: r.result.priorFullReview } }); assert.deepEqual(next.labels, ['gate#0', 'fullreview:recheck#0']); assert.equal(next.result.status, '통과') },
  '이어 받은 지적은 전체 판정이 실패해도 사라지지 않는다': async () => { const r = await run({ args: { donePackages: ['A', 'B', 'C', 'D', 'E'], priorFullReview: { findings: [block()], files: ['src/y.cs'] } }, reply: only('gate#0', verdictOf({ exitCode: 1 }, 1)) }); assert(r.prompt('fullreview:recheck#1').includes('가짜 지적')); assert(r.prompt('fullreview:recheck#1').includes('src/y.cs')) },
  '전체 리뷰가 빠지면 통과하지 못하고 이어 받을 값도 없다': async () => { const r = await run({ reply: label => (label.startsWith('fullreview:tests') ? null : undefined) }); assert.equal(r.result.status, '통과하지 못함'); assert.equal(r.result.priorFullReview, null) },
  '기본은 첫 리뷰의 절반과 수정 뒤 확인을 Codex 가 맡는다': async () => { const r = await run({ args: { codexReviews: undefined }, reply: only('review:A:correctness#0', reviewA([block()])) }); assert.deepEqual(r.labels.filter(label => label.startsWith('review:A:')), ['review:A:correctness#0', 'review:A:concurrency#0@codex', 'review:A:recheck#1@codex']); assert.equal(r.calls.find(call => call.label.endsWith('@codex')).effort, 'low') },
  'Codex 가 실패하거나 파일을 읽지 못하면 Claude 가 다시 본다': async () => { for (const bad of [{ codexExitCode: 124, filesRead: 3 }, { codexExitCode: 0, filesRead: 0 }]) { const r = await run({ args: { codexReviews: true }, reply: label => (label.includes('@codex') ? { findings: [], ...bad } : undefined) }); assert(r.labels.includes('review:A:concurrency#0')); assert.equal(r.count('review:A:concurrency#0@codex'), 1); assert.equal(r.result.status, '통과') } },
}
const ALL = ['A', 'B', 'C', 'D', 'E']
Object.assign(tests, {
  '이어 받은 전체 리뷰는 모든 묶음이 끝났을 때만 받는다': async () => { await assert.rejects(run({ args: { donePackages: ['A'], priorFullReview: { findings: [], files: ['x.cs'] } } }), /모든 묶음/) },
  '인자가 JSON 문자열이어도 읽고, 모르는 인자는 멈춘다': async () => { assert.equal((await run({ raw: JSON.stringify({ donePackages: ALL, codexReviews: false }) })).count('implement:'), 0); await assert.rejects(run({ args: { donePackage: ['A'] } }), /모르는 인자/); await assert.rejects(run({ args: { effortByRole: { reviewer: 'low' } } }), /모르는 역할/) },
  '실패한 판정은 조건을 덜 채웠어도 다시 돌려 덮지 않는다': async () => { const r = await run({ reply: label => (label === 'verify:A#0' ? verdictOf({ exitCode: 1, failedChecks: ['boom'], criteria: [] }) : label === 'gate#0' ? verdictOf({ exitCode: 1, failedChecks: ['bang'], criteria: [] }) : undefined) }); assert(!r.labels.some(label => label.endsWith(':retry'))); assert(r.prompt('fix:A#1').includes('boom')); assert(r.prompt('fix:final#1').includes('bang')) },
  '나중 칸에 적힌 막힘도 막는다': async () => { const r = await run({ reply: label => (label === 'review:A:correctness#0' || label === 'fullreview:design#0' ? { findings: [], laterFindings: [block('막힘')], filesRead: 1 } : undefined) }); assert.equal(r.count('fix:A'), 1); assert.equal(r.count('fix:final'), 1) },
  '파일을 하나도 읽지 않은 리뷰는 쓰지 않는다': async () => { const r = await run({ reply: label => (label.startsWith('review:A:correctness') ? { findings: [], filesRead: 0 } : undefined) }); assert.equal(packageOf(r, 'A').status, '실패'); const full = await run({ reply: label => (label.startsWith('fullreview:') ? { findings: [], filesRead: 0 } : undefined) }); assert.equal(full.result.status, '통과하지 못함') },
  '마무리 수정이 못 고쳤다고 한 것이 결과에 남는다': async () => { const r = await run({ reply: label => (label === 'fullreview:design#0' ? reviewA([block()]) : label === 'fix:final#1' ? { summary: '', files: [], unresolved: ['못 고침'] } : undefined) }); assert.deepEqual(r.result.unresolved, ['못 고침']) },
  '에이전트 호출이 예외를 던져도 그때까지의 결과를 돌려준다': async () => { const gate = await run({ reply: label => (label.startsWith('gate#') ? new Error('예산 초과') : undefined) }); assert.equal(gate.result.status, '통과하지 못함'); assert.equal(gate.result.packages.length, 5); assert.equal(gate.count('fix:'), 0); const fix = await run({ reply: label => (label === 'review:A:correctness#0' ? reviewA([block()]) : label === 'fix:A#1' ? new Error('예산 초과') : undefined) }); assert.equal(packageOf(fix, 'A').files.length, 1); assert(packageOf(fix, 'A').remaining.some(item => item.title === '가짜 지적')) },
  '범위 밖 완료 조건 번호는 무시한다': async () => { const r = await run({ reply: label => (label === 'gate#0' ? verdictOf({ criteria: [{ number: 1, result: '통과', evidence: 'x' }, { number: 2, result: '미검증', evidence: 'x' }] }) : undefined) }); assert.equal(r.result.status, '통과') },
  '빠진 리뷰는 수정 횟수를 쓰지 않고, 코드가 그대로면 판정을 다시 돌리지 않는다': async () => { const r = await run({ reply: label => (label.startsWith('review:A:correctness#0') ? null : label === 'review:A:correctness#1' ? reviewA([block()]) : undefined) }); assert.equal(packageOf(r, 'A').status, '통과'); assert.equal(r.count('fix:A'), 1); assert.equal(r.count('verify:A'), 2) },
  '수정 확인이 빠져도 원래 지적이 사라지지 않는다': async () => { const dead = label => (label === 'review:A:correctness#0' ? reviewA([block()]) : label.startsWith('review:A:recheck#1') ? null : label === 'verify:A#1' ? verdictOf({ exitCode: 1 }) : undefined); const r = await run({ args: { maxFixRounds: 2 }, reply: dead }); assert(r.prompt('fix:A#2').includes('가짜 지적')); assert(r.prompt('review:A:recheck#2').includes('가짜 지적')); const stopped = await run({ reply: dead }); assert(packageOf(stopped, 'A').remaining.some(item => /가짜 지적/.test(item.title))) },
  '수정 확인에는 고친 파일만 준다': async () => { const r = await run({ reply: only('review:A:correctness#0', reviewA([block()])) }); assert(r.prompt('review:A:recheck#1').includes('src/fix_A_1.cs')); assert(!r.prompt('review:A:recheck#1').includes('src/implement_A.cs')) },
  '저장소 기준이 아닌 경로와 빈 칸은 멈춘다': async () => { for (const path of ['.', './src', 'src/**', 'D:/r/src', '/src', 'src/../x']) await assert.rejects(run({ packages: FIXTURE.map(pkg => (pkg.id === 'E' ? { ...pkg, paths: [path] } : pkg)) }), /상대 경로/, path); for (const change of [{ tasks: [] }, { goal: '' }, { acceptance: ['…'] }, { needs: undefined }]) await assert.rejects(run({ packages: FIXTURE.map(pkg => (pkg.id === 'E' ? { ...pkg, ...change } : pkg)) }), /계획을 고쳐야 한다/) },
  '끝난 앞 묶음의 폴더를 고친 것은 검증이 빼 주지 않는다': async () => { const r = await run(); const prompt = r.prompt('verify:C#0'); assert(!prompt.includes('- A: src/A/')); assert(prompt.includes('- B: src/B/')); assert(prompt.includes('changes.mjs diff C')); assert(r.prompt('implement:C').includes('changes.mjs snapshot C')); assert(r.prompt('gate#0').includes('changes.mjs diff start')) },
  '채우지 않은 템플릿은 시작하지 않는다': async () => { if (source.includes('path/to/repository')) await assert.rejects(run({ packages: null }), /채우지 않았다/) },
})
let failures = 0
for (const [name, test] of Object.entries(tests)) {
  try { await test(); console.log(`[PASS] ${name}`) } catch (error) { failures++; console.log(`[FAIL] ${name} — ${error.message}`) }
}
console.log(failures ? `DRYRUN: FAIL (${failures})` : `DRYRUN: PASS (${Object.keys(tests).length})`)
process.exit(failures ? 1 : 0)
