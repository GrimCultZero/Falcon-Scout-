// Runs the REAL post-processing steps of JobDetail.jsx on a letter, outside React (Task 15.2, 2026-12-10).
//
// esbuild (installed with Vite) bundles JobDetail.jsx with three functions appended. Each copies its chain
// line(s) out of the source AT TEST TIME, so a test always runs today's chain, never a stale copy:
//   runGenerator(text, ctx)  every text-changing step after the model's draft in generate(), in order
//                            (the cleanup steps, the long strip chain, the lib strips, the inserts, A.3,
//                            the placeholder gate)
//   runChat(text, ctx)       the chat-edit chain (the `newProposal = proposalMatch ? …` line)
//   runShortReply(text, ctx) the Short reply steps (cleanup, stripAdmissions, A.3, the grounding gate)
// fetch is stubbed (the telemetry calls inside the strips are fire-and-forget).
const fs = require('fs')
const path = require('path')
const os = require('os')

const ROOT = path.join(__dirname, '..')
const FILE = path.join(ROOT, 'frontend', 'src', 'components', 'JobDetail.jsx')

// The generate() locals the long chain reads. A new one in the chain makes the harness fail loudly.
const CHAIN_LOCALS = ['_postingAsksRate', '_hMaxForRateCheck', '_protectedProperNouns', 'jobIsRegulatedForStrip',
  '_postingTitleDescLower', 'job', '_digitBombCase', '_postingOnlyLowerForStrips', '_requiredOpenerPhrase', '_genFloor']

function load() {
  const esbuild = require(path.join(ROOT, 'frontend', 'node_modules', 'esbuild'))
  const src = fs.readFileSync(FILE, 'utf8').replace(/\r\n/g, '\n')
  const lines = src.split('\n')
  const chain = lines.find(l => l.startsWith('      text = _fixCaseCountClaim('))
  const chat = lines.find(l => l.includes('const newProposal  = proposalMatch ? '))
  if (!chain || !chat) throw new Error('harness: the generator or chat chain line was not found in JobDetail.jsx')
  // every bare identifier argument of the chain must be a known generate() local or a module-level name
  const args = new Set((chain.match(/[(,]\s*(_?[A-Za-z][\w]*)(?=\s*[,)])/g) || []).map(a => a.replace(/^[(,]\s*/, '')))
  for (const a of args) {
    if (a === 'text' || CHAIN_LOCALS.includes(a)) continue
    if (new RegExp(`^(?:function|const|let)\\s+${a}\\b`, 'm').test(src)) continue
    throw new Error(`harness: the generator chain reads a new generate() local "${a}"; add it to CHAIN_LOCALS`)
  }
  const chatExpr = chat.slice(chat.indexOf('? ') + 2, chat.lastIndexOf(' : null')).replace('proposalMatch[1]', 'text')
  const extra = `
export function __runGenerator(text, ctx) {
  const { ${CHAIN_LOCALS.join(', ')}, _postingTitleDesc = '', _postingInstr = null, fullDescription = '' } = ctx
  text = _cleanPasteText(text)
  text = _stripLeadingSignoff(text)
  text = _stripAttachmentsSummaryLine(text)
  text = stripUnrequestedOpenerWord(text, _requiredOpenerPhrase, _strayLabelCtx(job, _postingInstr)).text
  text = _stripSeoAuditTurnaround(text)
  text = _stripBareSeoAuditTurnaround(text, false)
  text = _stripLoomReference(text)
  text = _fixUnnamedAttachment(text)
  text = _normalizeHighlightsPhrase(text)
${chain}
  for (const f of [stripAdmissions, stripNotAgencyClaims, stripOffStandardYearsClaim, stripVapeNearLocalSeo, stripUnledgeredCaseQualifiers, stripRecordLeakSentences, stripResultsComingSentences, repairDoubleParenOrphan]) text = f(text).text
  text = ensureRunningAccountAuditCta(text, { postingText: _postingTitleDesc, asksRate: _postingAsksRate }).text
  text = ensureAuditOfferLeads(text, { postingText: _postingTitleDesc }).text
  text = ensureExperienceYearsStated(text).text
  if (_postingInstr) text = applyPostingInstructions(text, _postingInstr, { postingText: fullDescription }).text
  return _blockPlaceholders(text, job)
}
export function __runChat(text, ctx) {
  const { job, _chatJobContextLower = '', _chatRequiredOpener = null } = ctx
  return ${chatExpr}
}
// Task 20.6: the proper nouns the generator protects (built from the description, as generate() does)
export function __extractProperNouns(desc) { return _extractProtectedProperNouns(desc) }
export function __runShortReply(text, ctx) {
  const { job, instr = null, postingText = '' } = ctx
  text = _stripLeadingSignoff(_cleanPasteText(text)).trim()
  text = stripAdmissions(text).text
  text = repairDoubleParenOrphan(stripNotAgencyClaims(text).text).text
  if (instr) text = applyPostingInstructions(text, instr, { postingText }).text
  return _gcShadow(text, job)
}
`
  const out = esbuild.buildSync({
    stdin: { contents: src + extra, resolveDir: path.dirname(FILE), loader: 'jsx', sourcefile: 'JobDetail.jsx' },
    bundle: true, platform: 'node', format: 'cjs', write: false, jsx: 'automatic', logLevel: 'error',
    loader: { '.js': 'jsx', '.css': 'empty' }, define: { 'import.meta.env': '{}' },
  })
  const tmp = path.join(os.tmpdir(), `falcon-jd-harness-${process.pid}-${Date.now()}.cjs`)
  fs.writeFileSync(tmp, out.outputFiles[0].text)
  if (typeof global.fetch !== 'function' || !global.fetch.__harness) {
    const stub = async () => ({ ok: false, json: async () => ({}) })
    stub.__harness = true
    global.fetch = stub
  }
  const origLog = console.log, origWarn = console.warn
  console.log = () => {}; console.warn = () => {}
  let M
  try { M = require(tmp) } finally { console.log = origLog; console.warn = origWarn; try { fs.unlinkSync(tmp) } catch (_) {} }
  const quiet = (fn) => (...a) => { const l = console.log, w = console.warn; console.log = () => {}; console.warn = () => {}; try { return fn(...a) } finally { console.log = l; console.warn = w } }
  return {
    runGenerator: quiet(M.__runGenerator),
    runChat: quiet(M.__runChat),
    runShortReply: quiet(M.__runShortReply),
    extractProperNouns: quiet(M.__extractProperNouns),
    chainLocals: CHAIN_LOCALS,
  }
}

module.exports = { load, CHAIN_LOCALS }
