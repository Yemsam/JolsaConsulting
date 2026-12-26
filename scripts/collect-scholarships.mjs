/** Multi-source scholarship discovery -> official-page checks -> review-only drafts.
 * Sources are configured in automation/sources.json (RSS discovery sites plus an
 * official-provider watchlist). Targeting is Africa-wide: any African country,
 * not only Nigeria. Drafts are scored for Africa fit and carry an
 * eligible_countries comma-separated list extracted only when the text states
 * it; unknown eligibility is left null for the human reviewer, never invented.
 * Node 22+, no packages, API keys, or AI calls. Never changes the public hub.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import dns from 'node:dns/promises';
import { isIP } from 'node:net';
import { fileURLToPath } from 'node:url';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const DEFAULT_SOURCES = [
  {name:'Scholarship Region',type:'rss',feed_url:'https://www.scholarshipregion.com/feed/',allowed_hosts:['www.scholarshipregion.com','scholarshipregion.com'],enabled:true},
  {name:'Opportunities for Africans',type:'rss',feed_url:'https://www.opportunitiesforafricans.com/feed/',allowed_hosts:['www.opportunitiesforafricans.com','opportunitiesforafricans.com'],enabled:true},
  {name:'Opportunity Desk',type:'rss',feed_url:'https://opportunitydesk.org/feed/',allowed_hosts:['opportunitydesk.org','www.opportunitydesk.org'],enabled:true},
  {name:'AfterSchoolAfrica',type:'rss',feed_url:'https://www.afterschoolafrica.com/feed/',allowed_hosts:['www.afterschoolafrica.com','afterschoolafrica.com'],enabled:true},
  {name:'Scholars4Dev',type:'rss',feed_url:'https://www.scholars4dev.com/feed/',allowed_hosts:['www.scholars4dev.com','scholars4dev.com'],enabled:true,require_category:false},
];
const AGENT = 'JolsaScholarshipCollector';
const USER_AGENT = `${AGENT}/1.0 (+https://jolsaconsulting.com/contact.html)`;
const BLOCKED = /(^|\.)(scholarshipregion\.com|scholarsregion\.com|facebook\.com|instagram\.com|twitter\.com|x\.com|youtube\.com|youtu\.be|linkedin\.com|t\.me|telegram\.me|whatsapp\.com|wa\.me|google\.com|doubleclick\.net|scholarshipair\.com|opportunitiesforafricans\.com|opportunitydesk\.org|scholars4dev\.com|scholarshipscorner\.website|afterschoolafrica\.com|brightscholarship\.com|opportunitiescorners\.com|opportunitiesforyouth\.org|youthop\.com|profellow\.com)$/i;

export function decode(text) {
  return text.replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, '$1')
    .replace(/&#(x[0-9a-f]+|\d+);/gi, (_, n) => {
      const code = n[0].toLowerCase() === 'x' ? parseInt(n.slice(1), 16) : Number(n);
      return code > 0 && code <= 0x10ffff ? String.fromCodePoint(code) : '';
    }).replace(/&(amp|lt|gt|quot|apos|nbsp);/g, (_, n) => ({amp:'&',lt:'<',gt:'>',quot:'"',apos:"'",nbsp:' '})[n]);
}
export function text(html) {
  return decode(html).replace(/<(script|style|nav|footer|header)\b[^>]*>[\s\S]*?<\/\1>/gi, ' ')
    .replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim();
}
export function canonical(raw, base) {
  const u = new URL(decode(raw), base);
  if (u.protocol !== 'https:' || u.username || u.password || (u.port && u.port !== '443')) throw new Error('Only public HTTPS links are supported');
  u.hash = '';
  for (const key of [...u.searchParams.keys()]) if (/^utm_|^(fbclid|gclid)$/i.test(key)) u.searchParams.delete(key);
  return u.href;
}
export function privateAddress(ip) {
  if (isIP(ip) === 6) return !/^2[0-9a-f]{3}:/i.test(ip) && !/^3[0-9a-f]{3}:/i.test(ip);
  const [a,b] = ip.split('.').map(Number);
  return !isIP(ip) || a === 0 || a === 10 || a === 127 || a >= 224 ||
    (a === 169 && b === 254) || (a === 172 && b >= 16 && b <= 31) ||
    (a === 192 && (b === 168 || b === 0)) || (a === 100 && b >= 64 && b <= 127) ||
    (a === 198 && (b === 18 || b === 19));
}

// Apply the most specific user-agent group, then the longest matching rule.
export function robotsRules(body, agent = AGENT) {
  const groups = []; let group = null;
  for (const line of body.split(/\r?\n/)) {
    const match = line.replace(/#.*$/, '').trim().match(/^([\w-]+)\s*:\s*(.*)$/);
    if (!match) continue;
    const [, rawKey, value] = match; const key = rawKey.toLowerCase();
    if (key === 'user-agent') {
      if (!group || group.rules.length) { group = {agents: [], rules: []}; groups.push(group); }
      group.agents.push(value.toLowerCase());
    } else if (group && ['allow','disallow','crawl-delay'].includes(key)) group.rules.push({key,value});
  }
  const score = g => Math.max(-1, ...g.agents.map(a => a === '*' ? 0 : agent.toLowerCase().includes(a) ? a.length : -1));
  const best = Math.max(-1, ...groups.map(score));
  return groups.filter(g => score(g) === best && best >= 0).flatMap(g => g.rules);
}
export function robotsAllowed(rules, url) {
  const u = new URL(url); const target = u.pathname + u.search;
  const matches = rules.filter(r => r.key !== 'crawl-delay' && r.value).filter(r => {
    const pattern = r.value.split('*').map(s => s.replace(/[.+?^${}()|[\]\\]/g, '\\$&')).join('.*').replace(/\\\$$/, '$');
    return new RegExp('^' + pattern).test(target);
  }).sort((a,b) => b.value.replace(/[*$]/g,'').length - a.value.replace(/[*$]/g,'').length || (a.key === 'allow' ? -1 : 1));
  return !matches.length || matches[0].key === 'allow';
}

export class Client {
  constructor() { this.policies = new Map(); this.last = new Map(); }
  async safe(url) {
    const u = new URL(canonical(url));
    const addresses = await dns.lookup(u.hostname, {all:true});
    if (!addresses.length || addresses.some(a => privateAddress(a.address))) throw new Error('Non-public destination refused');
  }
  async request(url, delay = 2000) {
    await this.safe(url);
    const host = new URL(url).host;
    const wait = delay - (Date.now() - (this.last.get(host) || 0));
    if (wait > 0) await new Promise(resolve => setTimeout(resolve, wait));
    this.last.set(host, Date.now());
    const response = await fetch(url, {redirect:'manual', signal:AbortSignal.timeout(25000), headers:{'User-Agent':USER_AGENT, Accept:'text/html,application/rss+xml,application/xml,text/plain'}});
    return response;
  }
  async body(response) {
    let size = 0; const chunks = [];
    for await (const chunk of response.body) {
      size += chunk.length;
      if (size > 3_000_000) { await response.body.cancel().catch(() => {}); throw new Error('Page exceeds 3 MB limit'); }
      chunks.push(chunk);
    }
    return Buffer.concat(chunks).toString('utf8');
  }
  async policy(url) {
    const origin = new URL(url).origin;
    if (this.policies.has(origin)) return this.policies.get(origin);
    let robotsUrl = origin + '/robots.txt'; let response;
    for (let redirects = 0; redirects <= 5; redirects++) {
      response = await this.request(robotsUrl);
      if (![301,302,303,307,308].includes(response.status)) break;
      const next = canonical(response.headers.get('location'),robotsUrl);
      await response.body?.cancel(); robotsUrl = next;
    }
    let rules;
    if (response.status === 404 || response.status === 410) rules = [];
    else if (response.ok && !(response.headers.get('content-type') || '').includes('text/html')) rules = robotsRules(await this.body(response));
    else throw new Error(`Cannot establish robots.txt permission (HTTP ${response.status})`);
    this.policies.set(origin, rules); return rules;
  }
  async get(raw, discovery = false) {
    let url = canonical(raw);
    const allowedHosts = discovery === true ? ['www.scholarshipregion.com','scholarshipregion.com']
      : Array.isArray(discovery) ? discovery : null;
    for (let redirects = 0; redirects <= 5; redirects++) {
      if (allowedHosts && !allowedHosts.includes(new URL(url).hostname)) throw new Error('Discovery must stay on the configured source site');
      const rules = await this.policy(url);
      if (!robotsAllowed(rules, url)) throw new Error('Access disallowed by robots.txt');
      const delay = Math.max(2000, ...rules.filter(r => r.key === 'crawl-delay').map(r => Number(r.value) * 1000 || 0));
      if (delay > 30000) throw new Error('Source requests a crawl delay above this job’s limit');
      const response = await this.request(url, delay);
      if ([301,302,303,307,308].includes(response.status)) { url = canonical(response.headers.get('location'), url); await response.body?.cancel(); continue; }
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      if (!/text\/html|application\/(rss\+xml|xml)|text\/(xml|plain)/i.test(response.headers.get('content-type') || '')) throw new Error('Unsupported page type (PDFs need manual review)');
      return {url, html:await this.body(response)};
    }
    throw new Error('Too many redirects');
  }
}

export function parseFeed(xml, options = {}) {
  if (!/<rss\b/i.test(xml)) throw new Error('Source did not return an RSS feed');
  const items = [...xml.matchAll(/<item\b[^>]*>([\s\S]*?)<\/item>/gi)].map(([, item]) => {
    const tag = name => text(item.match(new RegExp(`<${name}[^>]*>([\\s\\S]*?)<\\/${name}>`, 'i'))?.[1] || '');
    return {title:tag('title'), url:tag('link'), categories:[...item.matchAll(/<category[^>]*>([\s\S]*?)<\/category>/gi)].map(m => text(m[1])), published:tag('pubDate'), description:tag('description')};
  });
  return items.filter(i => /scholarship|fellowship/i.test(i.title)
    && (options.requireCategory === false || i.categories.some(c => /scholarship|fellowship|masters|phd|undergraduate|postgraduate|funding/i.test(c)))
    && !/^(top\b|\d{1,2}\s)|universities (offering|that)|how to|success stor/i.test(i.title));
}

export const AFRICAN_COUNTRIES = ['Algeria','Angola','Benin','Botswana','Burkina Faso','Burundi','Cabo Verde','Cameroon','Central African Republic','Chad','Comoros','Congo','DR Congo','Djibouti','Egypt','Equatorial Guinea','Eritrea','Eswatini','Ethiopia','Gabon','Gambia','Ghana','Guinea','Guinea-Bissau','Ivory Coast','Kenya','Lesotho','Liberia','Libya','Madagascar','Malawi','Mali','Mauritania','Mauritius','Morocco','Mozambique','Namibia','Niger','Nigeria','Rwanda','Sao Tome and Principe','Senegal','Seychelles','Sierra Leone','Somalia','South Africa','South Sudan','Sudan','Tanzania','Togo','Tunisia','Uganda','Zambia','Zimbabwe'];
const COUNTRY_ALIASES = {'Cape Verde':'Cabo Verde','Democratic Republic of the Congo':'DR Congo','Republic of Congo':'Congo','Côte d’Ivoire':'Ivory Coast',"Cote d'Ivoire":'Ivory Coast','The Gambia':'Gambia','São Tomé and Príncipe':'Sao Tome and Principe','Swaziland':'Eswatini'};
const escapeRe = value => value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
function countriesIn(fragment) {
  const found = [];
  for (const name of [...AFRICAN_COUNTRIES, ...Object.keys(COUNTRY_ALIASES)]) {
    const match = new RegExp(`\\b${escapeRe(name)}\\b`, 'i').exec(fragment);
    if (match) found.push({name:COUNTRY_ALIASES[name] || name, index:match.index});
  }
  // "Niger" is a substring risk inside "Nigeria" only without word boundaries;
  // \b above already prevents that. Dedupe keeping first appearance order.
  const seen = new Set();
  return found.sort((a,b) => a.index - b.index).filter(f => !seen.has(f.name) && seen.add(f.name)).map(f => f.name);
}

// Extract eligible countries ONLY when the text states them. Returns a
// comma-separated string (e.g. "Nigeria, Ghana, Kenya"), a broad accurate
// label ("All African countries" / "International (including Africa)" /
// "Developing countries (including Africa)"), or null when unknown.
export function extractEligibleCountries(rawText) {
  const plain = text(String(rawText || ''));
  if (/\b(all african countries|african nationals|students from africa|for africans|african (students|applicants|graduates|youth|professionals|researchers|nationals)|pan-african|sub-saharan africa)\b/i.test(plain)) return 'All African countries';
  const listPatterns = [
    /eligible countries(?: are| include)?[:\s]+([^.;]{3,400})/gi,
    /(?:open to|citizens of|nationals of|applicants from|students from|residents of)[:\s]+([^.;]{3,300})/gi,
  ];
  for (const pattern of listPatterns) {
    for (const match of plain.matchAll(pattern)) {
      const countries = countriesIn(match[1]);
      if (countries.length >= 2) return countries.join(', ');
    }
  }
  for (const sentence of plain.split(/(?<=[.!?])\s+/)) {
    if (/eligib|open to|citizens|nationals|applicants from/i.test(sentence)) {
      const countries = countriesIn(sentence);
      if (countries.length) return countries.join(', ');
    }
  }
  if (/developing (and emerging )?countries/i.test(plain)) return 'Developing countries (including Africa)';
  if (/international students|students from all countries|any country|worldwide|outside the uk|non-uk citizens|all nationalities/i.test(plain)) return 'International (including Africa)';
  return null;
}

const MONTHS = {january:0,february:1,march:2,april:3,may:4,june:5,july:6,august:7,september:8,october:9,november:10,december:11};
// A deadline is only a candidate until a human confirms it on the official page.
export function parseDeadlineCandidate(rawText) {
  const plain = text(String(rawText || ''));
  const near = plain.match(/(?:deadline|closing date|applications close|apply by|closes on)[^.;]{0,60}/i)?.[0] || '';
  const iso = near.match(/\b(\d{4})-(\d{2})-(\d{2})\b/);
  if (iso) return `${iso[1]}-${iso[2]}-${iso[3]}`;
  const long = near.match(/\b(\d{1,2})(?:st|nd|rd|th)?\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})\b/i)
    || near.match(/\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b/i);
  if (!long) return null;
  const dayFirst = /^\d/.test(long[1]);
  const day = Number(dayFirst ? long[1] : long[2]);
  const month = MONTHS[(dayFirst ? long[2] : long[1]).toLowerCase()];
  const year = Number(long[3]);
  const date = new Date(Date.UTC(year, month, day));
  return date.getUTCDate() === day ? date.toISOString().slice(0,10) : null;
}

// Africa-fit scoring. Drafts are sorted by score so the weekly batch keeps the
// best Africa-relevant opportunities; a negative score (expired deadline,
// explicitly non-African-only eligibility, or a tiny partial award with no
// Africa signal) is dropped. Unknown eligibility scores 0 on that axis and is
// flagged for the reviewer instead of being invented or silently dropped.
export function scoreOpportunity(item, now = new Date()) {
  const plain = text([item.title, ...(item.categories || []), item.description, item.bodyText].filter(Boolean).join('. '));
  const eligible = extractEligibleCountries(plain);
  const deadline = parseDeadlineCandidate(plain);
  let score = 0; const reasons = [];
  if (eligible === 'All African countries' || (eligible && !eligible.includes('('))) { score += 40; reasons.push(`African eligibility stated: ${eligible}`); }
  else if (eligible === 'Developing countries (including Africa)') { score += 30; reasons.push('Developing-country eligibility (includes Africa)'); }
  else if (eligible === 'International (including Africa)') { score += 25; reasons.push('International eligibility including Africa'); }
  else reasons.push('Eligible countries not stated; reviewer must confirm African eligibility');
  if (/fully funded|full scholarship|full-cost/i.test(plain)) { score += 20; reasons.push('Fully funded'); }
  else if (/full tuition|tuition (waiver|free)|tuition and stipend|tuition \+ stipend/i.test(plain)) { score += 12; reasons.push('Tuition covered'); }
  else if (/partial (funding|scholarship)|tuition discount/i.test(plain)) { score -= 10; reasons.push('Partial funding only'); }
  const amount = plain.match(/[$€£]\s?([\d,]+)/);
  if (amount && Number(amount[1].replace(/,/g,'')) <= 1000 && !/fully funded/i.test(plain)) { score -= 20; reasons.push('Small award amount'); }
  if (deadline) {
    const days = Math.round((Date.parse(deadline) - Date.parse(now.toISOString().slice(0,10))) / 86400000);
    if (days < 0) { score -= 60; reasons.push(`Deadline candidate ${deadline} has passed`); }
    else if (days >= 14) { score += 15; reasons.push(`Deadline candidate ${deadline} (${days} days away)`); }
    else reasons.push(`Deadline candidate ${deadline} is less than 14 days away`);
  } else reasons.push('No deadline candidate extracted; reviewer must confirm');
  if (/undergraduate|bachelor|masters|master's|phd|doctoral|postgraduate|fellowship/i.test(plain)) { score += 5; reasons.push('Study level identified'); }
  const nonAfricanOnly = /(?:only|exclusively) for (?:citizens|residents|students) of (?:the )?(united states|usa|united kingdom|uk|canada|india|pakistan|bangladesh|indonesia|china|nepal|sri lanka|philippines|vietnam)\b/i.test(plain)
    || /for (indian|pakistani|bangladeshi|indonesian|chinese|nepali|filipino|vietnamese|american|canadian|british) (students|citizens) only/i.test(plain);
  if (nonAfricanOnly && !eligible) { score -= 60; reasons.push('Eligibility appears restricted to a non-African country'); }
  return {score, reasons, eligible_countries:eligible, deadline_candidate:deadline};
}

export async function loadSources(root = ROOT) {
  try {
    const config = JSON.parse(await fs.readFile(path.join(root,'automation','sources.json'),'utf8'));
    const rss = (config.sources || []).filter(s => s.type === 'rss' && s.enabled !== false && s.feed_url);
    if (rss.length) return rss;
  } catch { /* Missing/invalid config falls back to the built-in defaults. */ }
  return DEFAULT_SOURCES;
}

export function officialLinks(html, base, allowIntermediary = false) {
  const content = (html.match(/<article\b[^>]*>([\s\S]*?)<\/article>/i)?.[1] || html)
    .replace(/<(script|style|nav|footer|header)\b[^>]*>[\s\S]*?<\/\1>/gi, ' ');
  const links = [];
  for (const match of content.matchAll(/<a\b([^>]*)>([\s\S]*?)<\/a>/gi)) {
    const raw = match[1].match(/\bhref\s*=\s*["']([^"']+)["']/i)?.[1]; if (!raw) continue;
    try {
      const url = canonical(raw, base); const label = text(match[2]); const u = new URL(url);
      const intermediary = allowIntermediary && /^(www\.)?scholarsregion\.com$/.test(u.hostname) && u.pathname.startsWith('/scholarship/');
      if ((!intermediary && BLOCKED.test(u.hostname)) || /\.(png|jpg|jpeg|gif|webp|svg)$/i.test(u.pathname)) continue;
      const score = /apply|official|visit.*(website|page)|application.*(link|portal)|click here/i.test(label) ? 10 : /\.edu(\.|$)|\.ac\.|\.gov(\.|$)/i.test(u.hostname) ? 3 : 0;
      if (score) links.push({url, label, score});
    } catch { /* Non-HTTPS and malformed links are not sources. */ }
  }
  return [...new Map(links.sort((a,b) => b.score-a.score).map(l => [l.url,l])).values()].slice(0,3);
}

// Scholarship Region now routes many application buttons through its new
// ScholarsRegion pages. Read their server-rendered data as data, never execute JS.
export function intermediaryLinks(html, base) {
  let payload = '';
  for (const match of html.matchAll(/self\.__next_f\.push\((\[[\s\S]*?\])\)\s*;?/g)) {
    try { const value = JSON.parse(match[1]); if (value[0] === 1 && typeof value[1] === 'string') payload += value[1]; } catch { /* Unknown hydration shape: leave for manual review. */ }
  }
  const raw = payload.match(/"externalLink"\s*:\s*"([^"\s]+)"/)?.[1];
  const links = [];
  if (raw) {
    try {
      const url = canonical(raw.replace(/\\\//g,'/'),base);
      if (!BLOCKED.test(new URL(url).hostname)) links.push({url,label:'Provider application link',score:20});
    } catch { /* Invalid embedded link. */ }
  }
  // Also inspect visible links, and scholarship body links on the same provider
  // domain as the primary application link (useful when that link is a PDF).
  links.push(...officialLinks(html,base));
  if (links[0]) {
    const providerHost = new URL(links[0].url).hostname.replace(/^www\./,'');
    const decoded = payload.replace(/\\"/g,'"').replace(/\\u003c/gi,'<').replace(/\\u003e/gi,'>');
    for (const match of decoded.matchAll(/href="(https:[^"]+)"/g)) {
      try {
        const url = canonical(match[1],base); const host = new URL(url).hostname.replace(/^www\./,'');
        if (host === providerHost || host.endsWith('.'+providerHost)) links.push({url,label:'Provider information page',score:15});
      } catch { /* Malformed source link. */ }
    }
  }
  return [...new Map(links.map(l => [l.url,l])).values()].slice(0,3);
}

// Only short evidence hints: dates are candidates, never asserted as deadlines.
export function inspectOfficial(html) {
  const title = text(html.match(/<h1\b[^>]*>([\s\S]*?)<\/h1>/i)?.[1] || html.match(/<title[^>]*>([\s\S]*?)<\/title>/i)?.[1] || '');
  const plain = text(html);
  const dates = [...new Set(plain.match(/\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}\b|\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}\b/gi) || [])].slice(0,12);
  return {page_title:title.slice(0,240), date_candidates:dates, mentions_scholarship:/scholarship|fellowship|funding|financial aid/i.test(plain)};
}
export function slugify(title) { return text(title).toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,110); }
const md = value => String(value).replace(/[\r\n]/g,' ').replace(/[<>\[\]`*_]/g,'');
export function draftMarkdown(draft) {
  const fit = draft.africa_fit || {score:'?',reasons:[]};
  return `# Scholarship opportunity: ${md(draft.discovery_title)}

Status: needs human review; not published. Verification: ${md(draft.verification_status || 'unverified')} (last verified: ${draft.last_verified || 'never'}).
Discovered on ${md(draft.discovery_source || 'a discovery feed')}: ${draft.discovery_url}
Checked: ${draft.checked_at}
Africa-fit score: ${fit.score} — ${fit.reasons.map(md).join('; ') || 'not scored'}
Eligible countries (extracted, confirm on official page): ${md(draft.eligible_countries || 'not stated — reviewer must confirm which African countries are eligible')}
Deadline candidate (unconfirmed): ${draft.deadline_candidate || 'none extracted'}

## Official-source candidates

${draft.sources.map(s => `- [${md(s.page_title || s.label || 'Candidate source')}](${s.url}) — ${s.error ? md(s.error) : 'page retrieved; provider identity and application cycle need confirmation'}
  Date mentions (not confirmed deadlines): ${(s.date_candidates || []).map(md).join(', ') || 'none extracted'}`).join('\n') || '- No official-source candidate found; research manually.'}

## Required review

- Confirm that the selected source belongs to the scholarship provider.
- Confirm that applications are open or will open within 60 days, and that at least one African country is eligible. Jolsa targets Africa broadly, not only Nigeria.
- Fill in the companion JSON from official sources: title, level, country, eligible_countries (comma-separated, e.g. "Nigeria, Ghana, Kenya", or "All African countries" / "International (including Africa)"), funding_type, deadline, status, summary, meta_description, funder, official_url, body_html.
- Set verification_status to "verified" and last_verified to today's date once every field is checked against the official page.
- Write original explanatory text; do not copy the discovery article.
- Set reviewed to true only after checking every field.
- Promote with: python scripts/publish_scholarship_draft.py automation/drafts/${draft.id}.json

Extracted eligibility/deadline values are candidates from discovery text, not confirmed facts.
`;
}

export async function collect({root=ROOT, client=new Client(), now=new Date(), maxArticles=20, batchSize=5, dryRun=false, sources=null} = {}) {
  const checked = now.toISOString().slice(0,10);
  const data = JSON.parse(await fs.readFile(path.join(root,'scholarships.json'),'utf8'));
  const draftDir = path.join(root,'automation','drafts');
  const existing = new Set(data.scholarships.flatMap(s => [s.discovery_url, s.official_url, ...(s.sources_cited || [])]).filter(Boolean));
  const names = await fs.readdir(draftDir).catch(e => e.code === 'ENOENT' ? [] : Promise.reject(e));
  for (const name of names.filter(n => n.endsWith('.json'))) {
    const d = JSON.parse(await fs.readFile(path.join(draftDir,name),'utf8')); existing.add(d.discovery_url);
  }
  const feedSources = sources || await loadSources(root);
  const report = {checked_at:checked, discovery_sources:feedSources.map(s => s.name), source_results:[], scanned:0, drafts:[], skipped:[], errors:[]};
  // Read every configured RSS source; one bad source is a warning. The run
  // fails only when every source fails, so a single dead feed never blocks
  // the weekly batch and a no-new-opportunities week is a successful no-op.
  const items = []; let feedsRead = 0;
  for (const source of feedSources) {
    try {
      const feed = parseFeed((await client.get(source.feed_url, source.allowed_hosts || true)).html,
        {requireCategory: source.require_category !== false});
      feedsRead++;
      report.source_results.push({name:source.name,feed_url:source.feed_url,items:feed.length});
      if (!feed.length) report.errors.push({url:source.feed_url,reason:`${source.name}: no scholarship items found; feed layout or category names may have changed`});
      for (const item of feed) items.push({...item, source});
    } catch (e) {
      report.source_results.push({name:source.name,feed_url:source.feed_url,error:e.message});
      report.errors.push({url:source.feed_url,reason:`${source.name}: ${e.message}`});
    }
  }
  // Dedupe across sources by canonical URL and normalised title, then process
  // the best Africa-fit candidates first.
  const seenUrls = new Set(), seenTitles = new Set(), candidates = [];
  for (const item of items) {
    let url; try { url = canonical(item.url); } catch { continue; }
    const titleKey = slugify(item.title);
    if (seenUrls.has(url) || seenTitles.has(titleKey)) continue;
    seenUrls.add(url); seenTitles.add(titleKey);
    candidates.push({...item, url, fit:scoreOpportunity(item, now)});
  }
  candidates.sort((a,b) => b.fit.score - a.fit.score);
  for (const item of candidates.slice(0,maxArticles)) {
    if (report.drafts.length >= batchSize) break;
    const discoveryUrl = item.url;
    if (existing.has(discoveryUrl)) { report.skipped.push({url:discoveryUrl,reason:'Already collected'}); continue; }
    if (item.fit.score < 0) { report.skipped.push({url:discoveryUrl,reason:`Below Africa-fit threshold (score ${item.fit.score}): ${item.fit.reasons.join('; ')}`}); continue; }
    report.scanned++;
    try {
      const article = await client.get(discoveryUrl, item.source.allowed_hosts || true);
      const discovered = officialLinks(article.html,article.url,true);
      const links = [];
      for (const link of discovered) {
        if (/^(www\.)?scholarsregion\.com$/.test(new URL(link.url).hostname)) {
          try {
            const intermediate = await client.get(link.url);
            if (!/^(www\.)?scholarsregion\.com$/.test(new URL(intermediate.url).hostname)) throw new Error('Unexpected intermediary redirect');
            const onward = intermediaryLinks(intermediate.html,intermediate.url);
            if (!onward.length) report.errors.push({url:link.url,reason:'Intermediary has no provider link; research manually'});
            links.push(...onward.map(l => ({...l,via:intermediate.url})));
          } catch(e) { report.errors.push({url:link.url,reason:e.message}); }
        } else links.push(link);
      }
      const officialSources = []; let officialText = '';
      for (const candidate of links.slice(0,3)) {
        if (existing.has(candidate.url)) continue;
        try {
          const official = await client.get(candidate.url);
          if (BLOCKED.test(new URL(official.url).hostname)) throw new Error('Redirect points to a discovery or social site');
          if (existing.has(official.url)) continue;
          officialText += ' ' + text(official.html).slice(0,20000);
          officialSources.push({...candidate,url:official.url,...inspectOfficial(official.html)});
        } catch(e) { officialSources.push({...candidate,error:e.message}); }
      }
      if (!officialSources.length) { report.skipped.push({url:discoveryUrl,reason:links.length ? 'Official sources already collected' : 'No official application/source link found'}); continue; }
      if (!officialSources.some(s => !s.error && s.mentions_scholarship)) { report.errors.push({url:discoveryUrl,reason:'No readable scholarship source; requires manual research',sources:officialSources}); continue; }
      // Re-score with the discovery article + official page text before drafting.
      const fit = scoreOpportunity({...item, bodyText:text(article.html).slice(0,20000) + officialText}, now);
      if (fit.score < 0) { report.skipped.push({url:discoveryUrl,reason:`Below Africa-fit threshold after official-page check (score ${fit.score}): ${fit.reasons.join('; ')}`}); continue; }
      const id = slugify(item.title);
      if (!id || names.includes(id+'.json')) { report.skipped.push({url:discoveryUrl,reason:'Duplicate draft title'}); continue; }
      const officialUrl = officialSources.find(s => !s.error)?.url || null;
      const draft = {id,discovery_title:item.title,discovery_url:discoveryUrl,discovery_source:item.source.name,
        checked_at:checked,reviewed:false,
        eligible_countries:fit.eligible_countries,deadline_candidate:fit.deadline_candidate,
        africa_fit:{score:fit.score,reasons:fit.reasons},
        official_url:officialUrl,last_verified:null,verification_status:'unverified',
        sources:officialSources,
        listing:{title:null,level:[],country:null,eligible_countries:fit.eligible_countries,funding_type:null,deadline:null,status:null,summary:null,meta_description:null,funder:null,official_url:officialUrl,body_html:null}};
      if (!dryRun) {
        await fs.mkdir(draftDir,{recursive:true});
        await fs.writeFile(path.join(draftDir,id+'.json'),JSON.stringify(draft,null,2)+'\n');
        await fs.writeFile(path.join(draftDir,id+'.md'),draftMarkdown(draft));
      }
      names.push(id+'.json'); existing.add(discoveryUrl);
      for (const s of officialSources.filter(s => !s.error)) existing.add(s.url);
      report.drafts.push({id,title:item.title,discovery_url:discoveryUrl,discovery_source:item.source.name,africa_fit_score:fit.score,eligible_countries:fit.eligible_countries});
    } catch(e) { report.errors.push({url:discoveryUrl,reason:e.message}); }
  }
  const markdown = `# Weekly scholarship collection — ${checked}

Discovery sources: ${report.discovery_sources.join(', ')} (automation/sources.json). No paid AI service used. Targeting: Africa-wide.
Source results: ${report.source_results.map(r => `${r.name}: ${r.error ? 'FAILED (' + md(r.error) + ')' : r.items + ' items'}`).join('; ')}.

Articles checked: ${report.scanned}. New review drafts: ${report.drafts.length}. Errors/warnings: ${report.errors.length}.

## Drafts (best Africa fit first)

${report.drafts.map(d => `- [${md(d.title)}](drafts/${d.id}.md) — score ${d.africa_fit_score}, eligible: ${md(d.eligible_countries || 'not stated, confirm')}, via ${md(d.discovery_source)}`).join('\n') || 'No new drafts.'}

## Skipped

${report.skipped.map(s => `- ${s.url}: ${md(s.reason)}`).join('\n') || 'None.'}

## Source failures / warnings

${report.errors.map(s => `- ${s.url}: ${md(s.reason)}${(s.sources || []).map(p => `\n  - ${p.url}: ${md(p.error || 'No scholarship information identified')}`).join('')}`).join('\n') || 'None.'}

Drafts require review and promotion before they appear on the scholarship hub.
`;
  if (!dryRun) {
    await fs.mkdir(path.join(root,'automation'),{recursive:true});
    await fs.writeFile(path.join(root,'automation','latest-report.json'),JSON.stringify(report,null,2)+'\n');
    await fs.writeFile(path.join(root,'automation','latest-report.md'),markdown);
  }
  return {report,markdown,failed:feedsRead === 0};
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const bounded = (name,fallback,max) => { const n = Number(process.env[name] || fallback); if (!Number.isInteger(n) || n < 1 || n > max) throw new Error(`${name} must be between 1 and ${max}`); return n; };
  try {
    const result = await collect({dryRun:process.argv.includes('--dry-run'),batchSize:bounded('SCHOLARSHIP_POST_BATCH_SIZE',5,10),maxArticles:bounded('SCHOLARSHIP_MAX_ARTICLES',20,40)});
    console.log(result.markdown);
    if (process.env.GITHUB_STEP_SUMMARY) await fs.appendFile(process.env.GITHUB_STEP_SUMMARY,result.markdown);
    if (process.env.GITHUB_OUTPUT) await fs.appendFile(process.env.GITHUB_OUTPUT,`count=${result.report.drafts.length}\n`);
    if (result.failed) process.exitCode = 1;
  } catch(e) { console.error(`Collector failed: ${e.message}`); process.exitCode = 1; }
}
