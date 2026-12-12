#!/usr/bin/env python3
"""Programmatic, pre-rendered pages for College Cost Explorer (Dec 12, 2026), run by tools/sitekit.py build.
Reads the same DATA/META block index.html uses (U.S. Department of Education College Scorecard), so each scheduled data
refresh rebuilds these pages and the sitemap. Writes college/<slug>/ (one per college), colleges/ (hub), colleges/<state>/,
colleges/major/<major>/, and pre-renders the home page's dataset medians, counts and top value colleges into static HTML."""
import json, os, re, shutil, html, bisect
E = lambda s: html.escape(str(s), quote=True)
SC = "<" + "/script>"; D0 = "$"
STATES = {"AL":"Alabama","AK":"Alaska","AZ":"Arizona","AR":"Arkansas","CA":"California","CO":"Colorado","CT":"Connecticut","DE":"Delaware","DC":"District of Columbia","FL":"Florida","GA":"Georgia","HI":"Hawaii","ID":"Idaho","IL":"Illinois","IN":"Indiana","IA":"Iowa","KS":"Kansas","KY":"Kentucky","LA":"Louisiana","ME":"Maine","MD":"Maryland","MA":"Massachusetts","MI":"Michigan","MN":"Minnesota","MS":"Mississippi","MO":"Missouri","MT":"Montana","NE":"Nebraska","NV":"Nevada","NH":"New Hampshire","NJ":"New Jersey","NM":"New Mexico","NY":"New York","NC":"North Carolina","ND":"North Dakota","OH":"Ohio","OK":"Oklahoma","OR":"Oregon","PA":"Pennsylvania","RI":"Rhode Island","SC":"South Carolina","SD":"South Dakota","TN":"Tennessee","TX":"Texas","UT":"Utah","VT":"Vermont","VA":"Virginia","WA":"Washington","WV":"West Virginia","WI":"Wisconsin","WY":"Wyoming","PR":"Puerto Rico","VI":"U.S. Virgin Islands","GU":"Guam","AS":"American Samoa","MP":"Northern Mariana Islands","FM":"Micronesia","MH":"Marshall Islands","PW":"Palau"}
TYPES = {1: "Public", 2: "Private nonprofit", 3: "Private for-profit"}

def slug(s):
    s = s.lower().replace("&", " and ").replace("'", "").replace("\u2019", "")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")
def money(v): return "\u2014" if v is None else D0 + format(int(round(v)), ",")
def pct(v): return "\u2014" if v is None else "%d%%" % int(round(v * 100))

CSS = """<style>:root{--bg:#f7f6f2;--card:#fff;--ink:#1a1f2b;--mut:#5d6573;--line:#e0ddd4;--acc:#2a5db0}@media(prefers-color-scheme:dark){:root{--bg:#11151c;--card:#19202a;--ink:#e9edf3;--mut:#9ea9b8;--line:#2c3645;--acc:#8fb6ff}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}header.top,main{max-width:920px;margin:0 auto;padding:16px 18px 0}header.top a{color:var(--ink);font-weight:800;text-decoration:none;font-size:18px}
h1{font-size:clamp(26px,4.5vw,38px);line-height:1.15;margin:14px 0 8px}h2{font-size:20px;margin:26px 0 8px}a{color:var(--acc)}.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin:14px 0}
.mut{color:var(--mut)}.crumb{font-size:14px;color:var(--mut)}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);font-size:14px}.tw{overflow-x:auto}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px}.st{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 12px}.st b{display:block;font-size:22px}.links a{display:inline-block;margin:0 12px 6px 0}.btn{display:inline-block;background:var(--acc);color:#fff;text-decoration:none;font-weight:700;border-radius:10px;padding:10px 16px}@media(prefers-color-scheme:dark){.btn{color:#0b1220}}</style>"""

def page(title, body, ld):
    lds = "".join('<script type="application/ld+json">' + json.dumps(x, ensure_ascii=False).replace("</", "<\\/") + SC for x in ld)
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n<meta name="color-scheme" content="light dark">\n'
            "<title>" + E(title) + "</title>\n" + CSS + lds + '\n</head><body>\n<header class="top"><a href="/">College Cost Explorer</a></header>\n<main>\n' + body + "\n</main>\n</body></html>\n")
def crumbs(base, items):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": base + u} for i, (n, u) in enumerate(items)]}
def faqld(faq): return {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}
def faqhtml(faq): return "<h2>Questions</h2>" + "".join("<h3>" + E(q) + "</h3><p>" + E(a) + "</p>" for q, a in faq)
def table(hdr, rows): return '<div class="tw"><table><tr>' + "".join("<th>" + h + "</th>" for h in hdr) + "</tr>" + "".join("<tr>" + "".join("<td>" + c + "</td>" for c in r) + "</tr>" for r in rows) + "</table></div>"

def load(root):
    h = open(os.path.join(root, "index.html"), encoding="utf-8").read()
    a = h.index("/*DATA:DATA:START*/") + len("/*DATA:DATA:START*/"); b = h.index("/*DATA:DATA:END*/"); blk = h[a:b]
    data = json.loads(blk[blk.index("=") + 1:blk.index(";var META=")]); meta = json.loads(blk[blk.index(";var META=") + 10:].rstrip().rstrip(";"))
    majors = json.loads(re.search(r"var MAJORS=(\[.*?\]);", h, re.S).group(1))
    return data, meta, majors

def scores(data):  # mirrors index.html pctMap() + value score
    def pmap(key, invert=False):
        vals = sorted(d[key] for d in data if d.get(key) is not None)
        def f(v):
            if v is None: return 0
            lo = bisect.bisect_left(vals, v); p = lo / (len(vals) - 1) if len(vals) > 1 else 0.5
            return 1 - p if invert else p
        return f
    pe, pg, pn = pmap("earn"), pmap("grad"), pmap("net", True)
    for d in data:
        x = 100 * (0.4 * pe(d.get("earn")) + 0.3 * pg(d.get("grad")) + 0.3 * pn(d.get("net")))
        d["score"] = int(x + 0.5)  # JS Math.round
def median(data, key):
    v = sorted(d[key] for d in data if d.get(key) is not None); return v[len(v) // 2] if v else None

def generate(root, cfg):
    data, meta, majors = load(root); scores(data)
    base = cfg["site_url"].rstrip("/"); pulled = meta.get("pulled", "")
    src = "Source: U.S. Department of Education College Scorecard (data pulled %s). Net price is the average annual net price for students receiving federal aid; earnings are median earnings 10 years after entry; debt is the median debt of graduates. Value score is this site's blend of earnings (40%%), graduation rate (30%%) and net price (30%%) percentiles among the %d colleges here." % (pulled, len(data))
    for d in ("college", "colleges"):
        p = os.path.join(root, d)
        if os.path.isdir(p): shutil.rmtree(p)
    out = []
    def write(rel, content, desc):
        path = os.path.join(root, rel); os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w", encoding="utf-8").write(content); out.append((rel, desc))
    used = set()
    for d in data:
        s = slug(d["n"])
        if s in used: s = slug(d["n"] + " " + (d.get("c") or "") + " " + d["s"])
        if s in used: s = s + "-" + str(d["u"])
        used.add(s); d["slug"] = s
    ranked = sorted(data, key=lambda d: (-d["score"], -(d.get("earn") or 0)))
    nrank = {id(d): i + 1 for i, d in enumerate(ranked)}
    med = {k: median(data, k) for k in ("net", "grad", "earn", "debt", "tin")}
    sslug = lambda st: slug(STATES.get(st, st))
    link = lambda d: '<a href="/college/%s/">%s</a>' % (d["slug"], E(d["n"]))
    def cmp(v, m, fmt, lower_better=False):
        if v is None or m is None: return ""
        if v == m: return "same as the median"
        hi = v > m
        return "%s the %s median" % (("above" if hi else "below"), fmt(m))
    for d in data:
        st = d["s"]; stn = STATES.get(st, st); peers = [x for x in ranked if x["s"] == st]
        srank = peers.index(d) + 1; typ = TYPES.get(d.get("o"), "")
        title = "%s: Net Price %s, Graduation Rate %s, Earnings %s" % (d["n"], money(d.get("net")), pct(d.get("grad")), money(d.get("earn")))
        desc = "%s (%s, %s) costs an average net price of %s a year for aided students; %s graduate and median earnings 10 years after entry are %s. College Scorecard data, value score %d." % (d["n"], d.get("c") or "", st, money(d.get("net")), pct(d.get("grad")), money(d.get("earn")), d["score"])
        faq = [("What is the average net price at %s?" % d["n"], "The average annual net price for students receiving federal aid is %s; in-state tuition is %s%s and the total cost of attendance is %s (College Scorecard, pulled %s)." % (money(d.get("net")), money(d.get("tin")), (", out-of-state %s" % money(d.get("tout"))) if d.get("tout") and d.get("tout") != d.get("tin") else "", money(d.get("coa")), pulled)),
               ("What is the graduation rate at %s?" % d["n"], "%s of students graduate, compared with a %s median across the %d colleges in this explorer." % (pct(d.get("grad")), pct(med["grad"]), len(data))),
               ("How much do %s graduates earn?" % d["n"], "Median earnings 10 years after entry are %s; the median debt of graduates is %s." % (money(d.get("earn")), money(d.get("debt"))))]
        if d.get("adm") is not None:
            faq.append(("What is the acceptance rate at %s?" % d["n"], "The admission rate is %s%s." % (pct(d["adm"]), (" and the average SAT is %d" % d["sat"]) if d.get("sat") else "")))
        rows = [("Average net price / year", money(d.get("net")), cmp(d.get("net"), med["net"], money)), ("In-state tuition", money(d.get("tin")), cmp(d.get("tin"), med["tin"], money)), ("Out-of-state tuition", money(d.get("tout")), ""),
                ("Cost of attendance", money(d.get("coa")), ""), ("Graduation rate", pct(d.get("grad")), cmp(d.get("grad"), med["grad"], pct)), ("Median earnings, 10 yrs after entry", money(d.get("earn")), cmp(d.get("earn"), med["earn"], money)),
                ("Median debt of graduates", money(d.get("debt")), cmp(d.get("debt"), med["debt"], money)), ("Admission rate", pct(d.get("adm")), ""), ("Average SAT", str(d["sat"]) if d.get("sat") else "\u2014", ""),
                ("Pell Grant recipients", pct(d.get("pell")), ""), ("Undergraduates", format(d["size"], ",") if d.get("size") else "\u2014", "")]
        mj = " ".join('<a href="/colleges/major/%s/">%s</a>' % (slug(majors[i]), E(majors[i])) for i in d.get("m", []) if i < len(majors))
        sim = [x for x in peers if x is not d][:8]
        url = d.get("url"); url = (url if re.match(r"^https?://", url) else "https://" + url) if url else None
        body = ('<p class="crumb"><a href="/colleges/">Colleges</a> \u203a <a href="/colleges/%s/">%s</a> \u203a %s</p>' % (sslug(st), E(stn), E(d["n"])) +
                "<h1>%s: cost, net price and outcomes</h1>" % E(d["n"]) +
                '<p class="mut">%s, %s \u00b7 %s%s%s</p>' % (E(d.get("c") or ""), E(st), E(typ), (" \u00b7 %s undergrads" % format(d["size"], ",")) if d.get("size") else "", (' \u00b7 <a href="%s" rel="nofollow noopener">%s</a>' % (E(url), E(d["url"]))) if url else "") +
                '<div class="grid"><div class="st">Avg. net price / year<b>%s</b></div><div class="st">Graduation rate<b>%s</b></div><div class="st">Earnings 10 yrs after entry<b>%s</b></div><div class="st">Value score<b>%d</b><span class="mut">#%d of %d nationally \u00b7 #%d of %d in %s</span></div></div>' % (money(d.get("net")), pct(d.get("grad")), money(d.get("earn")), d["score"], nrank[id(d)], len(data), srank, len(peers), E(stn)) +
                "<h2>Costs and outcomes</h2>" + table(["Measure", E(d["n"]), "Compared with all %d colleges" % len(data)], [[a, b, c] for a, b, c in rows]) +
                ("<h2>Bachelor's fields offered</h2><p class=\"links\">%s</p>" % mj if mj else "") +
                ("<h2>Other colleges in %s by value</h2>" % E(stn) + table(["College", "Net price", "Grad rate", "Earnings", "Value"], [[link(x), money(x.get("net")), pct(x.get("grad")), money(x.get("earn")), str(x["score"])] for x in sim]) if sim else "") +
                '<p><a class="btn" href="/">Compare colleges in the explorer</a></p>' + faqhtml(faq) + '<p class="mut" style="font-size:13px">%s</p>' % E(src))
        ld = [{"@context": "https://schema.org", "@type": "CollegeOrUniversity", "name": d["n"], "url": url or (base + "/college/%s/" % d["slug"]), "address": {"@type": "PostalAddress", "addressLocality": d.get("c") or "", "addressRegion": st, "addressCountry": "US"}},
              faqld(faq), crumbs(base, [("Colleges", "/colleges/"), (stn, "/colleges/%s/" % sslug(st)), (d["n"], "/college/%s/" % d["slug"])])]
        write("college/%s/index.html" % d["slug"], page(title, body, ld), desc)
    # state pages
    by_state = {}
    for d in ranked: by_state.setdefault(d["s"], []).append(d)
    for st, rows in sorted(by_state.items()):
        stn = STATES.get(st, st)
        title = "Best Value Colleges in %s: Net Price, Graduation Rate & Earnings (%d colleges)" % (stn, len(rows))
        desc = "Compare %d colleges in %s by average net price, graduation rate, median earnings and debt, from College Scorecard. Top value: %s." % (len(rows), stn, rows[0]["n"])
        body = ('<p class="crumb"><a href="/colleges/">Colleges</a> \u203a %s</p><h1>Colleges in %s ranked by value</h1>' % (E(stn), E(stn)) +
                "<p>%d colleges in %s, sorted by value score (earnings, graduation rate and net price).</p>" % (len(rows), E(stn)) +
                table(["College", "City", "Net price", "Grad rate", "Earnings", "Debt", "Value"], [[link(x), E(x.get("c") or ""), money(x.get("net")), pct(x.get("grad")), money(x.get("earn")), money(x.get("debt")), str(x["score"])] for x in rows]) +
                '<h2>Other states</h2><p class="links">' + " ".join('<a href="/colleges/%s/">%s</a>' % (sslug(s), E(STATES.get(s, s))) for s in sorted(by_state) if s != st) + "</p>" + '<p class="mut" style="font-size:13px">%s</p>' % E(src))
        write("colleges/%s/index.html" % sslug(st), page(title, body, [crumbs(base, [("Colleges", "/colleges/"), (stn, "/colleges/%s/" % sslug(st))])]), desc)
    # major pages
    for i, mname in enumerate(majors):
        rows = [d for d in ranked if i in d.get("m", [])]
        if not rows: continue
        title = "Best Value Colleges for %s: Net Price & Earnings (%d colleges)" % (mname, len(rows))
        desc = "%d colleges offering bachelor's programs in %s, ranked by value score with net price, graduation rate and earnings from College Scorecard." % (len(rows), mname.lower())
        body = ('<p class="crumb"><a href="/colleges/">Colleges</a> \u203a %s</p><h1>Best value colleges for %s</h1>' % (E(mname), E(mname)) +
                "<p>%d colleges in this explorer offer bachelor's programs in %s. The top 50 by value score:</p>" % (len(rows), E(mname.lower())) +
                table(["College", "State", "Net price", "Grad rate", "Earnings", "Value"], [[link(x), E(x["s"]), money(x.get("net")), pct(x.get("grad")), money(x.get("earn")), str(x["score"])] for x in rows[:50]]) +
                '<h2>Other fields</h2><p class="links">' + " ".join('<a href="/colleges/major/%s/">%s</a>' % (slug(m), E(m)) for j, m in enumerate(majors) if j != i) + "</p>" + '<p class="mut" style="font-size:13px">%s</p>' % E(src))
        write("colleges/major/%s/index.html" % slug(mname), page(title, body, [crumbs(base, [("Colleges", "/colleges/"), (mname, "/colleges/major/%s/" % slug(mname))])]), desc)
    body = ("<h1>College costs and outcomes by state and field</h1><p>%d U.S. colleges from College Scorecard (pulled %s).</p>" % (len(data), E(pulled)) +
            "<h2>Top 25 by value score</h2>" + table(["College", "State", "Net price", "Earnings", "Value"], [[link(x), E(x["s"]), money(x.get("net")), money(x.get("earn")), str(x["score"])] for x in ranked[:25]]) +
            '<h2>By state</h2><p class="links">' + " ".join('<a href="/colleges/%s/">%s</a> (%d)' % (sslug(s), E(STATES.get(s, s)), len(by_state[s])) for s in sorted(by_state)) + "</p>" +
            '<h2>By field</h2><p class="links">' + " ".join('<a href="/colleges/major/%s/">%s</a>' % (slug(m), E(m)) for m in majors) + "</p>" + '<p class="mut" style="font-size:13px">%s</p>' % E(src))
    write("colleges/index.html", page("College Costs by State and Major: %d Colleges Compared | College Cost Explorer" % len(data), body, [crumbs(base, [("Colleges", "/colleges/")])]),
          "Browse %d U.S. colleges by state and field of study: net price, graduation rate, earnings and debt from College Scorecard." % len(data))
    prerender_home(root, data, ranked, med, by_state, majors, sslug)
    return out

def fill_id(h, id_, inner):
    pat = re.compile(r'(id="%s"[^>]*>)(?:<!--PR-->.*?<!--/PR-->)?' % id_, re.S)
    if not pat.search(h): raise SystemExit("prerender target missing: " + id_)
    return pat.sub(lambda m0: m0.group(1) + "<!--PR-->" + inner + "<!--/PR-->", h, count=1)

def prerender_home(root, data, ranked, med, by_state, majors, sslug):
    p = os.path.join(root, "index.html"); h = open(p, encoding="utf-8").read()
    h = fill_id(h, "heroCount", str(len(data)))
    h = re.sub(r'(<span class="countTxt">)(?:<!--PR-->.*?<!--/PR-->)?', lambda m0: m0.group(1) + "<!--PR-->" + str(len(data)) + "<!--/PR-->", h)
    stat = lambda b, s: '<div class="stat"><b>' + b + "</b><span>" + s + "</span></div>"
    h = fill_id(h, "stats", stat(money(med["net"]), "Median avg. net price / year") + stat(pct(med["grad"]), "Median graduation rate") + stat(money(med["earn"]), "Median earnings, 10 yrs after entry") + stat(money(med["debt"]), "Median debt of graduates"))
    cards = "".join('<article class="card"><h3><a href="/college/%s/">%s</a></h3><div class="meta">%s, %s \u00b7 value score %d</div><p>Avg. net price %s \u00b7 graduation rate %s \u00b7 earnings %s</p></article>' % (d["slug"], E(d["n"]), E(d.get("c") or ""), E(d["s"]), d["score"], money(d.get("net")), pct(d.get("grad")), money(d.get("earn"))) for d in ranked[:24])
    h = fill_id(h, "cards", cards)
    links = ('<!--ENTITY:LINKS:START--><section class="card" aria-label="College pages" style="margin-top:18px"><h2>Browse colleges by state</h2><p>' +
             " \u00b7 ".join('<a href="/colleges/%s/">%s</a>' % (sslug(s), E(STATES.get(s, s))) for s in sorted(by_state)) + "</p><h2>By field of study</h2><p>" +
             " \u00b7 ".join('<a href="/colleges/major/%s/">%s</a>' % (slug(m), E(m)) for m in majors) + '</p><p><a href="/colleges/">All college pages</a></p></section><!--ENTITY:LINKS:END-->')
    if "<!--ENTITY:LINKS:START-->" in h:
        h = re.sub(r"<!--ENTITY:LINKS:START-->.*?<!--ENTITY:LINKS:END-->", lambda _m: links, h, flags=re.S)
    else:
        i = h.index("\n  <footer>"); h = h[:i] + "\n  " + links + h[i:]
    open(p, "w", encoding="utf-8").write(h)
