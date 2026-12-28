// Task 22.2 / 22.3 (owner, 2026-12-16): the fit warning panel shown in JobDetail before Generate / Short reply.
// The panel never blocks: the owner clicks "Write anyway" and that is recorded as fit_override on the generation.
//
// The audit behind it (Oct-Dec 2026, 219 proposals): Connects go to jobs that cannot be won. Three warnings:
//   crowded           the applicants count Falcon Scout READ (the enrich, as bid_signals.snapshot_values uses it) is 50+.
//                     A fresh job, no count, or a low count never warns.
//   must_have         the posting REQUIRES something Artem does not offer (the phrase table below; the analyser's
//                     "MUST-HAVE MISSING" line comes from the same table, see analyseJob.js)
//   exec_below_floor  pure task execution AND a posted hourly maximum under the lane floor ($30 Ads / $35 SEO /
//                     $40 web). A low budget alone is NOT a warning.
// and 22.3's connects_over: this job's Connects would take today's total past 200 (the warning only, no block).
import { rateFloorFor, coreLaneNotOffered } from './lettersV2.js'
import { geoVerdict } from './geoEvidence.js'

export const CROWDED_BAND = '50+'
export const CONNECTS_DAILY_LIMIT = 200
export const CONNECTS_AMBER_AT = 150
// Artem's ledger has no managed-spend figure; a stated minimum at or above this is "above the ledger" (owner to confirm)
export const MANAGED_SPEND_WARN_AT = 100000
export const LARGE_SITE_PAGES = 100000

/** The canonical applicants band of Upwork's text ("Less than 5", "20 to 50", "50+", a bare number); = bid_signals.applicants_band. */
export function applicantsBand(raw) {
  const s = String(raw ?? '').trim().toLowerCase().replace(/–/g, '-')
  if (!s) return null
  if (s.startsWith('less than') || s.startsWith('<')) return '<5'
  if (s.includes('+')) {
    const m = s.match(/^(\d+)/)
    return m && Number(m[1]) >= 50 ? '50+' : null
  }
  let m = s.match(/^(\d+)\s*(?:to|-)\s*(\d+)/)
  if (m) return { 5: '5-10', 10: '10-15', 15: '15-20', 20: '20-50', 50: '50+' }[Number(m[1])] ?? null
  m = s.match(/^(\d+)$/)
  if (m) {
    const n = Number(m[1])
    return n < 5 ? '<5' : n < 10 ? '5-10' : n < 15 ? '10-15' : n < 20 ? '15-20' : n < 50 ? '20-50' : '50+'
  }
  return null
}

function _hoursText(ms) {
  if (!Number.isFinite(ms) || ms < 0) return null
  const h = ms / 3600000
  if (h < 1) return `${Math.max(1, Math.round(h * 60))} min`
  if (h < 48) return `${Math.round(h)} h`
  return `${Math.round(h / 24)} days`
}

function _ts(v) {
  if (!v) return NaN
  let s = String(v).trim().replace(/([+-]\d{2})(\d{2})$/, '$1:$2')
  if (!/[zZ]|[+-]\d{2}:\d{2}$/.test(s)) s += 'Z'           // naive timestamps are UTC (the TZ check, Task 22.6)
  return Date.parse(s)
}

/** crowded: the read applicants count is 50+. stats = GET /fit/stats .crowded (live), else the text omits the figure. */
export function crowdedWarning(job, stats = null) {
  if (!job || !job.enriched_at) return null                   // only a count Falcon Scout actually read
  if (applicantsBand(job.proposals) !== CROWDED_BAND) return null
  const after = _hoursText(_ts(job.enriched_at) - _ts(job.posted_date))
  const read = `${CROWDED_BAND} applicants${after ? `, read ${after} after posting` : ''}`
  const since = stats && Number.isFinite(stats.proposals)
    ? ` 50+ applicants: since October, ${stats.proposals} such proposal${stats.proposals === 1 ? '' : 's'} got ${stats.replies} repl${stats.replies === 1 ? 'y' : 'ies'}.`
    : ''
  return { code: 'crowded', title: 'Crowded', text: `${read}.${since}`.trim() }
}

// ── must-have you don't offer ────────────────────────────────────────────────
const _REQ_RE = /\b(?:required|requirements?|requires?|must|mandatory|only|essential|non[-\s]?negotiable|need(?:s|ed)?\s+to\s+have|have\s+to\s+have|at\s+least|minimum|you(?:['’]ll|\s+will)\s+need|we\s+need\s+someone\s+(?:who|with))\b/i
const _SOFT_RE = /\b(?:prefer(?:red|ably|ence)?|nice[-\s]to[-\s]have|bonus|(?:is\s+)?a\s+plus|plus\s+if|ideally|optional|not\s+required|not\s+a\s+must|would\s+be\s+(?:great|nice|helpful))\b/i
const _REQ_HEADER_RE = /^\s*(?:[#*]+\s*)?(?:requirements?|required(?:\s+skills|\s+experience)?|must[-\s]haves?|mandatory|qualifications?|who\s+we(?:['’]re|\s+are)\s+looking\s+for)\b[^:\n]{0,30}:?\s*$/i
const _SOFT_HEADER_RE = /^\s*(?:[#*]+\s*)?(?:nice[-\s]to[-\s]haves?|bonus(?:\s+points)?|preferred|pluses|good\s+to\s+have)\b[^:\n]{0,30}:?\s*$/i

const _LANG = 'german|french|spanish|italian|dutch|portuguese|polish|japanese|korean|chinese|mandarin|cantonese|arabic|hebrew|swedish|norwegian|danish|finnish|czech|slovak|turkish|greek|hungarian|romanian|bulgarian|croatian|serbian|russian|hindi|urdu|vietnamese|thai|indonesian|malay|tagalog|filipino|persian|farsi|estonian|latvian|lithuanian|slovenian|flemish|catalan|swiss\\s+german|brazilian\\s+portuguese'

function _num(s, unit) {
  const n = Number(String(s).replace(/,/g, ''))
  if (!Number.isFinite(n)) return null
  const u = String(unit || '').toLowerCase()
  return n * (u === 'k' ? 1e3 : u === 'm' || u === 'mm' ? 1e6 : u === 'b' ? 1e9 : 1)
}

// Each pattern: code, the item shown, test(sentence) -> matched text or null. The requirement context (_REQ_RE, or a
// "Requirements:" header) and the absence of soft words (_SOFT_RE) are checked around it.
export const MUST_HAVE_PATTERNS = [
  {
    code: 'paid_social', item: 'Meta / Facebook / Instagram / TikTok ads',
    // a channel the work needs: "Meta ads", "Facebook advertising", "TikTok campaigns", "paid social". Account access
    // ("partner access through Meta Business Manager") is not a skill; "Google or Meta" offers a choice, not a must
    test: (s) => {
      const m = s.match(/\b(?:meta|facebook|fb|instagram|ig|tiktok)(?:\s*\([^)]{0,20}\))?\s+(?:ads?|advertising|campaigns?|ads\s+manager|media\s+buy\w*)\b|\bpaid\s+social\b/i)
      if (!m) return null
      if (/\bgoogle\b[^.,;]{0,25}\b(?:or|and\/or)\s*$/i.test(s.slice(0, m.index)) || /^[^.;]{0,30}\b(?:or|and\/or)\s+google\b/i.test(s.slice(m.index + m[0].length))) return null
      return m[0]
    },
  },
  {
    code: 'youtube_scaling', item: 'proof of scaling YouTube ads',
    // YouTube ADS with a proof ask; organic channel growth is a different job and does not warn
    test: (s) => {
      const m = s.match(/\byou\s?tube\s+(?:ads?|campaigns?|advertising|video\s+ads|media\s+buy\w*)\b|\b(?:ads?|campaigns?)\s+(?:on|for|in)\s+you\s?tube\b/i)
      if (!m) return null
      return /\b(?:scal\w*|proof|proven|case\s+stud\w*|track\s+record|results?|portfolio)\b/i.test(s) ? m[0] : null
    },
  },
  {
    code: 'managed_spend', item: 'a stated minimum of managed ad spend above the ledger',
    test: (s) => {
      if (/\bnot\s+(?:the\s+)?(?:right\s+)?fit\b|\bwe(?:['’]re|\s+are)\s+not\b/i.test(s)) return null
      const re = /(?:\$|usd\s?|€|£)\s?(\d[\d,]*(?:\.\d+)?)\s*(k|m|mm|b)?\+?(?:\s*(?:\/|per|a)\s*(?:mo(?:nth)?|month|year|yr))?[^.\n]{0,40}?\b(?:managed|in\s+(?:ad\s+)?spend|ad\s+spend|spend|budgets?)\b|\bmanag\w*\s+(?:at\s+least|over|more\s+than|minimum(?:\s+of)?|\d+\+?\s*(?:\w+\s+){0,3}(?:of|with))?\s*(?:\$|usd\s?|€|£)\s?(\d[\d,]*(?:\.\d+)?)\s*(k|m|mm|b)?/gi
      let m
      while ((m = re.exec(s))) {
        const v = m[1] != null ? _num(m[1], m[2]) : _num(m[3], m[4])
        if (v != null && v >= MANAGED_SPEND_WARN_AT) return m[0].trim()
      }
      return null
    },
  },
  {
    code: 'builder_seo', item: 'SEO on a site builder (Squarespace / Wix / Webflow / GoDaddy)',
    // the SEO is ON the builder: "Wix SEO", "SEO for our Squarespace site", "SEO ... on Webflow"
    test: (s) => (s.match(/\b(?:squarespace|wix|webflow|godaddy)(?:\s+(?:site|website|store))?\s+seo\b|\bseo\b[^.]{0,30}\b(?:on|for|in|with)\s+(?:a\s+|an\s+|our\s+|my\s+|the\s+)?(?:squarespace|wix|webflow|godaddy)\b/i) || [])[0] || null,
  },
  {
    code: 'geo_proof', item: 'proven GEO / AI-citation results',
    // RESULTS or proof in AI search: "proven GEO results", "show proof you ranked sites in ChatGPT", "case studies".
    // "Proven experience in GEO" alone asks for experience, which Artem has: no warning
    test: (s) => {
      const topic = /\b(?:geo|aeo|generative\s+engine\s+optimi[sz]ation|answer\s+engine\s+optimi[sz]ation|ai\s+(?:search|citations?|overviews?|visibility|mentions|engines?)|llm\s+(?:visibility|citations?|mentions)|(?:chatgpt|perplexity|gemini)\s+(?:citations?|visibility|mentions|results?))\b/i.test(s)
        || (/\b(?:chatgpt|perplexity|gemini|ai\s+overviews?)\b/i.test(s) && /\b(?:rank\w*|cited|citations?|mentioned|visib\w*|appear\w*)\b/i.test(s))
      if (!topic) return null
      const p = s.match(/\bproven\s+(?:\w+[\s/&,]+){0,3}?results?\b|\bresults?\s+(?:required|in\s+ai)\b|\b(?:show|share)\s+(?:us\s+)?(?:proof|examples|results)\b|\bproof\s+(?:required|of)\b|\bable\s+to\s+show\s+proof\b|\bcase\s+stud\w*|\bwith\s+examples\b|\breal\s+(?:geo|aeo|ai)\s+\w+/i)
      return p ? p[0] : null
    },
  },
  {
    code: 'large_site_recovery', item: 'recovery experience on a 100K+ page site',
    test: (s) => {
      if (!/\b(?:recover\w*|penalt\w*|traffic\s+(?:drop|loss|decline)|core\s+update|algorithm\s+update|de-?index\w*)\b/i.test(s)) return null
      const re = /\b(\d[\d,]*(?:\.\d+)?)\s*(k|m)?\+?\s*(?:\w+\s+)?(?:pages|urls|products|skus)\b/gi
      let m
      while ((m = re.exec(s))) { const v = _num(m[1], m[2]); if (v != null && v >= LARGE_SITE_PAGES) return m[0] }
      return null
    },
  },
  {
    code: 'native_language', item: 'a native language other than English / Ukrainian',
    test: (s) => {
      const m = s.match(new RegExp(`\\bnative(?:[-\\s]level)?\\s+(?:${_LANG})(?:\\s+speakers?)?\\b|\\b(?:${_LANG})\\s+native(?:\\s+speakers?)?\\b|\\b(?:${_LANG})[-\\s](?:speaking|speakers?)\\b|\\bfluen(?:t|cy)\\s+(?:in\\s+)?(?:${_LANG})\\b`, 'i'))
      return m ? m[0] : null
    },
  },
  {
    code: 'us_only', item: 'a US-only location requirement (the profile is in Ukraine)',
    // "US" is matched in capitals only ("deal with us only" is not the country)
    test: (s) => (s.match(/\b(?:US|U\.S\.|USA|[Uu]nited\s+[Ss]tates|American)\b(?:[-\s](?:based|located|residents?|citizens?)\b)?(?:\s+freelancers?)?\s*\)?\s*(?:only|ONLY|Only)\b|\b(?:US|U\.S\.|USA)[-\s](?:based|located|residents?|citizens?)\b|\b[Oo]nly\s+(?:US|U\.S\.|USA|[Uu]nited\s+[Ss]tates|American)\b|\b(?:located|based|living|reside|residing)\s+in\s+the\s+(?:US|U\.S\.|USA|[Uu]nited\s+[Ss]tates)\b|\bmust\s+be\s+(?:in|from)\s+the\s+(?:US|U\.S\.|USA|[Uu]nited\s+[Ss]tates)\b/) || [])[0] || null,
    // the sentence must be about the FREELANCER ("US-based Stripe account", "campaign structure (US only)" target
    // the market); a list that also names Europe / worldwide lets Artem in
    needsContext: (s, hit) => {
      const after = s.slice(s.indexOf(hit) + hit.length)
      if (/(?:based|located)$/i.test(hit) && !/^\s*(?:only|freelancers?|applicants?|candidates?|talent|contractors?|specialists?|professionals?|individuals?|experts?|marketers?|media\s+buyers?|[,.;:)\-–—]|$)/i.test(after)) return true
      if (/\b(?:europe|european|eu|worldwide|anywhere|ukraine|global(?:ly)?)\b/i.test(s)) return true
      if (!/\b(?:freelancers?|applicants?|candidates?|talent|contractors?|you|your|based|located|reside|residing|residents?|citizens?|location|apply|hire|hiring|team\s+members?)\b/i.test(s)) return true
      return !/\bonly\b|\bmust\b|\brequired\b|\bresidents?\b|\bcitizens?\b/i.test(s) && !/only/i.test(hit)
    },
  },
]

// "not Meta ads", "no TikTok", "except Facebook", "we already run Meta ads in-house": the item is ruled out, not required
function _negated(sentence, hit) {
  const i = sentence.toLowerCase().indexOf(String(hit).toLowerCase())
  if (i < 0) return false
  const before = sentence.slice(Math.max(0, i - 30), i)
  return /\b(?:not|no|non|don['’]t|doesn['’]t|without|except|excluding|besides|other\s+than|rather\s+than|instead\s+of|nor)\b[^.]*$/i.test(before)
    || /\b(?:in[-\s]house|already\s+(?:have|run|handled|covered))\b/i.test(sentence.slice(i, i + String(hit).length + 40))
}

// Task 24.2: words that make something MANDATORY (a plain "Requirements:" header or "required" alone is not enough
// for an experience miss).
const _STRONG_RE = /\bnon[-\s]?negotiables?\b|\bmust[-\s]haves?\b|\b(?:is|are)\s+(?:a\s+)?must\b|\b(?:experience|background|track\s+record)\b[^.!?]{0,80}\b(?:is\s+|are\s+)?(?:required|mandatory|essential|a\s+requirement|a\s+must)\b|\b(?:required|mandatory|essential)\s*(?:experience|background)?\s*:|\b(?:required|mandatory|essential)\s+(?:(?:proven|prior|previous|direct|demonstrable)\s+)?(?:experience|background)\b|\byou\s+(?:must|need\s+to)\s+(?:already\s+)?(?:have|be\s+experienced|know)\b|\b(?:applicants?|candidates?|freelancers?|you)\s+must\s+(?:\w+\s+){0,2}(?:have|had|managed|worked|run|scaled|built|ranked|shown?)\b|\bmust\s+(?:already\s+)?have\s+(?:\w+[\s-]+){0,4}(?:experience|managed|worked|run|scaled|built|ranked)|\b(?:only\s+apply|apply\s+only|please\s+only\s+apply)\s+if\b|\b(?:do\s+not|don['’]t)\s+(?:bother\s+)?apply(?:ing)?\s+(?:unless|if\s+you\s+(?:have\s+not|haven['’]?t|don['’]?t|do\s+not|lack|have\s+never|are\s+not))\b|\bwe\s+require\b[^.!?]{0,60}\b(?:experience|background|track\s+record)\b|\b(?:major|key|hard|strict|core)\s+requirement\b|\bonly\s+experienced\b/i
// inside a 'Requirements:' list, an item that opens with proof of past work is a demand too (24.2)
const _PROVEN_RE = /\b(?:proven|demonstrated|demonstrable|verifiable|minimum|at\s+least|hands[-\s]on|direct|\d+\+?\s*(?:(?:-|–|to)\s*\d+\+?\s*)?years?)\b/i
const _STRONG_HEADER_RE = /^\s*(?:non[-\s]?negotiables?(?:\s+requirements?)?|must[-\s]haves?(?:\s+requirements?)?|you\s+must(?:\s+have)?|mandatory(?:\s+requirements?|\s+experience)?|strict\s+requirements?|required\s+experience)\b[^:.\n]{0,30}:?\s*$/i
// a wish, not a demand (24.2), on top of the older soft words
const _SOFT_EXTRA_RE = /\b(?:advantag\w*|desirabl\w*|highly\s+valued|not\s+(?:essential|mandatory|necessary|needed)|particularly\s+valuable|is\s?n['’]?t\s+(?:required|essential|a\s+must)|welcome[d]?|helpful|great\s+if|beneficial|extra\s+points|preferred|preference|(?:big|strong|huge|definite|real|major|added)\s+plus|or\s+(?:be\s+)?(?:very\s+)?(?:quick|willing|able|eager)\s+to\s+learn)\b/i

/** The sentences of a posting, each with its context: required (a requirement word or a "Requirements:" header),
 *  strong (24.2: the posting makes it mandatory), soft. */
export function postingSentences(text) {
  const out = []
  let section = null                                              // 'req' | 'strong' | 'soft' | null
  let sectionUsed = false
  for (const rawLine of String(text || '').split(/\n/)) {
    const line = rawLine.trim()
    if (!line) { if (sectionUsed) section = null; continue }      // a blank line right after a header keeps it open
    const bare = line.replace(/[*#_`]+/g, '').trim()
    if (_STRONG_HEADER_RE.test(bare)) { section = 'strong'; sectionUsed = false; continue }
    if (_REQ_HEADER_RE.test(bare)) { section = 'req'; sectionUsed = false; continue }
    if (_SOFT_HEADER_RE.test(bare)) { section = 'soft'; sectionUsed = false; continue }
    sectionUsed = true
    for (const s of line.split(/(?<=[.!?;])\s+/)) {
      if (!s.trim()) continue
      out.push({ text: s, required: section === 'req' || section === 'strong' || _REQ_RE.test(s),
        strong: section === 'strong' || _STRONG_RE.test(s.replace(/[*_`]+/g, '')) || (section === 'req' && _PROVEN_RE.test(s)),
        soft: section === 'soft' || _SOFT_RE.test(s) || _SOFT_EXTRA_RE.test(s) })
    }
  }
  return out
}

// ── 24.2: mandatory experience with a client type, niche or platform that no case on record covers ────────────
// The case ledger covers ecommerce (health / beauty, florist, luxury, fashion, PC hardware, vape), medical-aesthetic
// SEO, local services, construction, B2B manufacturing and equipment, real estate. These are the niches it does not.
export const UNCOVERED_NICHES = [
  ['therapy', /\b(?:therapists?|therapy\s+(?:practices?|clinics?|cent(?:er|re)s?)|psychotherap\w+|psychologists?|psychiatr\w+|mental[-\s]health|behaviou?ral[-\s]health|counsel(?:l?ors?|l?ing))\b/i],
  ['addiction treatment', /\b(?:addiction|rehab(?:ilitation)?\s+(?:cent(?:er|re)s?|facilit\w+|clinics?)|treatment\s+cent(?:er|re)s?)\b/i],
  ['dental', /\b(?:dental|dentists?|dentistry|orthodont\w+)\b/i],
  ['medical practices', /\b(?:chiropract\w+|physiotherap\w+|plastic\s+surg\w+|fertility|ivf|veterinar\w+|optometr\w+|(?:medical|healthcare)\s+practices?)\b/i],
  ['home / senior care', /\b(?:home[-\s]care|senior\s+(?:care|living)|assisted\s+living|hospice)\b/i],
  ['legal', /\b(?:law\s*firms?|legal\s+(?:industry|niche|services?|sector|marketing|leads?|clients?)|attorneys?|lawyers?|personal\s+injury|immigration)\b/i],
  ['SaaS / software', /\b(?:saas(?!\s+mode)|software\s+(?:compan\w+|products?|platforms?))\b/i],
  ['finance', /\b(?:fintech|financial\s+(?:services|industry|sector|brands?)|finance\s+(?:industry|sector|niche|brands?)|crypto\w*|forex|trading\s+(?:platforms?|apps?)|lending|mortgages?|wealth\s+management|insurance)\b/i],
  ['education', /\b(?:edtech|higher\s+ed(?:ucation)?|universit\w+|education\s+(?:sector|industry|niche|brands?)|student\s+(?:recruitment|enrol\w+))\b/i],
  ['nonprofit', /\b(?:non[-\s]?profits?|charit(?:y|ies|able)|ngos?|ad\s+grants?)\b/i],
  ['hospitality / travel', /\b(?:hospitality|hotels?|resorts?|travel\s+(?:industry|agenc\w+|brands?)|tourism|restaurants?|retreats?)\b/i],
  ['fitness', /\b(?:gyms?|fitness\s+(?:studios?|industry|brands?|businesses?))\b/i],
  ['supplements / peptides / CBD', /\b(?:supplements?|nutraceutical\w*|peptides?|cbd|cannabis)\b/i],
  ['gambling', /\b(?:casinos?|igaming|i-gaming|gambling|sportsbooks?|betting)\b/i],
  ['dating', /\bdating\s+(?:apps?|sites?|industry|niche)\b/i],
  ['cybersecurity / IT services', /\b(?:cyber\s?security|managed\s+(?:it|service)\s+providers?|msps?)\b/i],
  ['staffing / recruiting', /\b(?:staffing|recruit(?:ment|ing)\s+(?:industry|agenc\w+|firms?))\b/i],
  ['solar', /\bsolar\s+(?:industry|installers?|compan\w+|leads?)\b/i],
  ['car dealerships', /\b(?:car|auto(?:motive)?)\s+dealer\w*\b|\bautomotive\b/i],
  ['pharma', /\bpharma(?:ceutical)?s?\b/i],
  ['logistics', /\b(?:logistics|trucking|freight)\b/i],
  ['mobile apps', /\b(?:mobile\s+apps?|app\s+(?:install|marketing)\s+campaigns?|app\s+installs|admob)\b/i],
  ['Amazon / marketplaces', /\b(?:amazon\s+(?:ads?|ppc|fba|sellers?|stores?|marketing|brands?)|walmart|ebay|etsy|tiktok\s+shop|coupang)\b/i],
  ['dropshipping', /\bdrop[-\s]?shipping\b/i],
  ['CRM / marketing platforms', /\b(?:go[-\s]?high[-\s]?level|highlevel|ghl|hubspot|salesforce|marketo|pardot|klaviyo)\b/i],
  ['site platforms', /\b(?:squarespace|wix|webflow|showit|ghost\s+cms|adobe\s+experience\s+manager|aem|magento|adobe\s+commerce|bigcommerce|framer)\b/i],
]
const _COVERED_RE = /\b(?:e-?commerce|dtc|d2c|shopify|woocommerce|opencart|wordpress|local\s+(?:services?|business\w*)|home\s+services?|appliance|paint(?:ing|ers?)|construction|manufactur\w+|industrial|b2b(?!\s+(?:saas|software))|real[-\s]estate|property|propert(?:y|ies)|florists?|flowers?|luxury|fashion|apparel|clothing|footwear|beauty|skin[-\s]?care|cosmetic\w*|aesthetic\w*|med[-\s]?spas?|hardware|electronics|computers?|vap(?:e|ing)|lead[-\s]gen\w*|restricted|health\s?care|medical|ymyl|similar\s+(?:industr\w+|niche|field|business\w*)|related\s+(?:industr\w+|niche|field))\b/i
const _EXPERIENCE_RE = /\b(?:experienced?|worked\s+(?:with|in|on|for)|work(?:ing)?\s+with|managed|managing|running|run|ran|track\s+record|results?|previous(?:ly)?|prior|proven|background|familiar\w*|knowledge\s+of|expertise|expert|case\s+stud\w*|guided|scaled|clients?\s+in|portfolio|examples?|specialis\w+|specializ\w+)\b/i
const _GENERAL_WORDS = new Set(('a an and or the of in on for with to at is are be have has had must should you your we our need required requirement mandatory essential non negotiable only apply if unless do not experience experienced years year least minimum proven strong prior previous direct demonstrable hands expert expertise knowledge working work worked managing managed manage running run campaign campaigns account accounts google ads adwords ppc paid search media advertising marketing digital seo sem ga4 gtm analytics tracking conversion conversions tag manager shopify wordpress woocommerce opencart merchant center performance max pmax shopping youtube display remarketing retargeting budget budgets results data strategy strategies optimization optimisation optimize lead leads generation gen business businesses client clients company companies brand brands industry industries niche niches multiple several similar related have') .split(' '))

/** The client's own words as a short item: "managed Google Ads for multiple therapists ... within the last two years". */
export function mustHaveItem(sentence) {
  let t = String(sentence || '').replace(/[*_`#]+/g, '').replace(/\s+/g, ' ').trim()
  t = t.replace(/^[-–—•·>\d.)\s]+/, '')
  t = t.replace(/^(?:non[-\s]?negotiables?|must[-\s]haves?|mandatory|required(?:\s+experience)?|requirements?|important|note)\s*[:\-–—]\s*/i, '')
  t = t.replace(/^(?:please\s+)?(?:only\s+apply|apply\s+only|do\s+not\s+apply|don['’]t\s+apply)\s+(?:if|unless)\s+you\s+(?:have\s+)?/i, '')
  t = t.replace(/^(?:you|applicants?|candidates?|freelancers?)\s+(?:must|need\s+to|should)\s+(?:already\s+)?(?:have\s+)?(?:had\s+)?(?:successfully\s+)?/i, '')
  t = t.replace(/^(?:must\s+(?:already\s+)?(?:have\s+)?|we\s+require\s+)(?:successfully\s+)?/i, '')
  t = t.replace(/[.;:!]+$/, '')
  if (t.length > 120) t = t.slice(0, 120).replace(/\s+\S*$/, '') + '…'
  return t
}

function _nicheHit(sentence) {
  for (const [niche, re] of UNCOVERED_NICHES) {
    const m = sentence.match(re)
    if (!m) continue
    const before = sentence.slice(Math.max(0, m.index - 40), m.index)
    if (/\b(?:our|my|we\s+are|we['’]re)\s+(?:[\w&-]+\s+){0,3}$/i.test(before)) continue   // their own business, not a demand
    if (/\b(?:not|no|non|without|except|excluding)\b[^.;]{0,30}$/i.test(before)) continue
    return { niche, hit: m[0] }
  }
  return null
}

// "(Jobber, HubSpot, GoHighLevel or similar)": any comparable tool will do, unless the named one was marked essential
function _orSimilar(sentence, hit) {
  const rest = sentence.slice(sentence.indexOf(hit))
  const i = rest.search(/\bor\s+similar\b/i)
  return i >= 0 && !/\b(?:essential|required|mandatory|must)\b/i.test(rest.slice(0, i))
}

// "ecommerce or SaaS", "service businesses such as dental": a niche the cases cover is one of the allowed choices
function _coveredAlternative(sentence) {
  return /\b(?:or|and\/or|e\.g\.?|such\s+as|including|like)\b/i.test(sentence) && _COVERED_RE.test(sentence)
}

/** 24.2: the niche experience the posting makes mandatory and no case covers: [{ code, niche, item, evidence, experience }]. */
export function experienceMisses(postingText) {
  const out = []
  const seen = new Set()
  for (const sen of postingSentences(postingText)) {
    if (!sen.strong || sen.soft) continue
    const s = sen.text.replace(/[*_`]+/g, '')
    if (!_EXPERIENCE_RE.test(s)) continue
    const n = _nicheHit(s)
    if (!n || seen.has(n.niche) || _coveredAlternative(s) || _orSimilar(s, n.hit)) continue
    seen.add(n.niche)
    out.push({ code: 'client_niche', niche: n.niche, item: mustHaveItem(s), evidence: sen.text.trim().slice(0, 240), experience: true })
  }
  // one sentence often names the niche twice ("therapists or private therapy practices"): one line per sentence
  return out.filter((m, i) => out.findIndex((x) => x.evidence === m.evidence) === i)
}

const _norm = (t) => String(t || '').toLowerCase().replace(/[*_`#"“”]+/g, '').replace(/[’‘]/g, "'").replace(/\s+/g, ' ').trim()

/** 24.2: the analyser's own {quote, why} items, kept only when the quoted words are really in the posting, the sentence
 *  makes them mandatory (not a wish), and something beyond general skills and covered niches is asked for. */
export function verifiedMustHaveUnmet(items, postingText) {
  if (!Array.isArray(items)) return []
  const sentences = postingSentences(postingText)
  const whole = _norm(postingText)
  const out = []
  for (const it of items) {
    const quote = _norm(it && it.quote).replace(/^[.\s…]+|[.\s…]+$/g, '')
    if (quote.length < 8 || !whole.includes(quote)) continue
    const sen = sentences.find((x) => { const n = _norm(x.text); return n.includes(quote) || (quote.includes(n.replace(/[.\s]+$/, '')) && n.length > 20) })
    if (!sen || !sen.strong || sen.soft) continue
    const rest = quote.replace(new RegExp(_COVERED_RE.source, 'gi'), ' ').split(/[^a-z0-9]+/).filter((w) => w.length > 2 && !/^\d+$/.test(w) && !_GENERAL_WORDS.has(w))
    if (!rest.length) continue
    out.push({ code: 'client_niche', niche: String((it && it.why) || '').slice(0, 80), item: mustHaveItem(it.quote), evidence: sen.text.trim().slice(0, 240), experience: true })
  }
  return out
}

/** Deterministic misses first; an analyser item is added only for a sentence they do not already cover. */
export function mergeMustHaveMisses(a, b) {
  const out = [...(a || [])]
  for (const m of b || []) {
    if (!m || !m.item) continue
    const ev = _norm(m.evidence)
    if (out.some((x) => _norm(x.evidence) === ev || _norm(x.evidence).includes(ev) || ev.includes(_norm(x.evidence)))) continue
    out.push(m)
  }
  return out
}

/** The must-haves the posting requires that Artem does not offer: [{ code, item, evidence }]. job: geo_restriction etc. */
export function mustHaveMisses(postingText, job = null) {
  const hits = []
  const seen = new Set()
  for (const sen of postingSentences(postingText)) {
    if (sen.soft) continue
    for (const p of MUST_HAVE_PATTERNS) {
      if (seen.has(p.code)) continue
      const hit = p.test(sen.text)
      if (!hit) continue
      if (!sen.required) continue
      if (p.needsContext && p.needsContext(sen.text, hit)) continue
      if (_negated(sen.text, hit)) continue
      seen.add(p.code)
      hits.push({ code: p.code, item: p.item, evidence: sen.text.trim().slice(0, 200) })
    }
  }
  if (!seen.has('us_only') && job && job.geo_restriction) {
    const v = geoVerdict(job)
    if (v.usOnly) hits.push({ code: 'us_only', item: 'a US-only location requirement (the profile is in Ukraine)',
      evidence: `Freelancer location: ${job.geo_restriction}${v.unverified ? ' (reading unverified: check the job page)' : ''}` })
  }
  for (const m of experienceMisses(postingText)) hits.push(m)   // 24.2
  return hits
}

export function mustHaveWarning(postingText, job = null, analysis = null) {
  // 24.2: the analyser's verified items (stored on the analysis) join the deterministic ones in the panel
  const misses = mergeMustHaveMisses(mustHaveMisses(postingText, job), analysis && analysis.must_have_misses)
  if (!misses.length) return null
  return { code: 'must_have', title: "Must-have you don't offer", items: misses,
    text: misses.map((m) => `${m.item}: "${m.evidence}"`).join(' · ') }
}

// ── execution-only below the floor ───────────────────────────────────────────
const _EXECUTION_RE = /\b(?:just\s+need\s+(?:someone|a\s+person|help)\s+to|only\s+need\s+(?:someone|help)\s+to|simple\s+tasks?|small\s+tasks?|(?:follow|execute)\s+(?:my|our|the|a)\s+(?:instructions|guidelines|sop|checklist|plan|strategy|brief)|no\s+strategy\s+(?:is\s+)?(?:needed|required)|(?:the\s+)?strategy\s+is\s+(?:already\s+)?(?:done|set|defined|handled|in\s+place)|we\s+(?:will|['’]ll)\s+provide\s+(?:the\s+)?(?:keywords|instructions|strategy|plan|list|copy)|implementation\s+only|execution\s+only|pure(?:ly)?\s+(?:execution|implementation)|data\s+entry|copy[-\s]?paste|virtual\s+assistant|tasks?\s+(?:as|when)\s+(?:needed|assigned|required)|task[-\s]based|(?:upload|add|enter)\s+(?:the\s+)?(?:keywords|ads|products|listings|negatives?)\s+(?:we|i)\s+(?:provide|give|send))\b/i

export function isExecutionOnly(postingText) {
  const m = String(postingText || '').match(_EXECUTION_RE)
  return m ? m[0] : null
}

/** exec_below_floor: pure task execution AND a posted hourly maximum under the lane floor. A low budget alone never warns. */
export function execBelowFloorWarning(postingText, hourlyMax) {
  const h = Number(hourlyMax)
  if (!(h > 0)) return null
  const floor = rateFloorFor(postingText)
  if (h >= floor) return null
  const exec = isExecutionOnly(postingText)
  if (!exec) return null
  return { code: 'exec_below_floor', title: 'Execution-only below your floor',
    text: `Task execution ("${exec}") at up to $${h}/hr, under your $${floor}/hr floor for this lane.` }
}

// ── 22.3 Connects ────────────────────────────────────────────────────────────
export function connectsLevel(spent) {
  const n = Number(spent) || 0
  return n >= CONNECTS_DAILY_LIMIT ? 'red' : n >= CONNECTS_AMBER_AT ? 'amber' : 'ok'
}

/** connects_over: sending this job (its planned bid, else its base Connects) would take today past 200. No block. */
export function connectsOverWarning(todaySpent, jobConnects) {
  const t = Number(todaySpent), j = Number(jobConnects)
  if (!Number.isFinite(t) || !(j > 0)) return null
  if (t + j <= CONNECTS_DAILY_LIMIT) return null
  return { code: 'connects_over', title: 'Over 200 Connects today',
    text: `Today: ${t} Connects. This send (${j}) would make ${t + j}, past your ${CONNECTS_DAILY_LIMIT} a day.` }
}

/** 24.7: a main part of the job is a lane with no case (softer than a must-have: no score cap, nothing is blocked). */
export function coreLaneWarning(postingText) {
  const lane = coreLaneNotOffered(postingText)
  return lane ? { code: 'core_lane', soft: true, title: `Half of this job is ${lane.label}: no case on record`, text: 'The letter says one true thing about their problem there and claims no result.' } : null
}

/** All the warnings for a job. opts: { stats: /fit/stats.crowded, todaySpent, plannedBid, analysis } */
export function fitWarnings(job, opts = {}) {
  if (!job) return []
  const text = [job.title, job.description_full || job.description_snippet || job.description].filter(Boolean).join('\n')
  const out = []
  const c = crowdedWarning(job, opts.stats)
  if (c) out.push(c)
  const m = mustHaveWarning(text, job, opts.analysis || job.last_analysis)
  if (m) out.push(m)
  if (!(m && m.items.some((x) => x.code === 'paid_social'))) {   // the must-have line already says it, louder
    const lane = coreLaneWarning(text)
    if (lane) out.push(lane)
  }
  const e = execBelowFloorWarning(text, job.hourly_rate_max)
  if (e) out.push(e)
  const cost = opts.plannedBid ?? job.connects_required
  const o = connectsOverWarning(opts.todaySpent, cost)
  if (o) out.push(o)
  return out
}

/** The codes recorded on the generation (fit_warnings). */
export function fitWarningCodes(warnings) {
  return (warnings || []).map((w) => w.code).filter(Boolean)
}

/** The analyser's line (22.2): "MUST-HAVE MISSING: <item>", and the score cap. */
export const MUST_HAVE_SCORE_CAP = 4
export function mustHaveMissingLine(postingText, job = null) {
  const misses = mustHaveMisses(postingText, job)
  return misses.length ? `MUST-HAVE MISSING: ${misses.map((m) => m.item).join('; ')}` : ''
}
