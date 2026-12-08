#!/usr/bin/env python3
"""Refresh the 615 colleges baked into index.html from the U.S. Department of Education College Scorecard API.
Uses the DATA_GOV_KEY secret (free, https://api.data.gov/signup/) or falls back to DEMO_KEY (low rate limit).
Each college is matched by its federal ID (field "u"). Colleges that lose a core figure are dropped; nothing is estimated."""
import json, os, datetime, urllib.parse
from datautil import fetch, read, write, region, set_data_date, status, warn

KEY = os.environ.get("DATA_GOV_KEY", "").strip() or "DEMO_KEY"
API = "https://api.data.gov/ed/collegescorecard/v1/schools.json"
PROG = ["computer", "engineering", "business_marketing", "health", "education", "psychology", "biological", "social_science", "english",
        "mathematics", "physical_science", "communication", "visual_performing", "architecture", "agriculture", "history", "philosophy_religious",
        "language", "public_administration_social_service", "legal", "family_consumer_science", "parks_recreation_fitness", "security_law_enforcement",
        "theology_religious_vocation", "transportation", "construction", "mechanic_repair_technology", "personal_culinary", "ethnic_cultural_gender",
        "library", "military", "precision_production", "science_technology"]
F = {"n": "school.name", "c": "school.city", "s": "school.state", "o": "school.ownership", "url": "school.school_url", "size": "latest.student.size",
     "adm": "latest.admissions.admission_rate.overall", "sat": "latest.admissions.sat_scores.average.overall", "tin": "latest.cost.tuition.in_state",
     "tout": "latest.cost.tuition.out_of_state", "net": "latest.cost.avg_net_price.overall", "coa": "latest.cost.attendance.academic_year",
     "grad": "latest.completion.completion_rate_4yr_150nt", "earn": "latest.earnings.10_yrs_after_entry.median",
     "debt": "latest.aid.median_debt.completers.overall", "pell": "latest.aid.pell_grant_rate"}
CORE = ["tin", "net", "grad", "earn"]

def get(params):
    params = dict(params, api_key=KEY)
    return json.loads(fetch(API + "?" + urllib.parse.urlencode(params, safe=",."), timeout=90))

def main():
    if KEY == "DEMO_KEY": warn("DATA_GOV_KEY secret not set; using DEMO_KEY (rate-limited). Add a free api.data.gov key as DATA_GOV_KEY.")
    h = read(); blk = region(h, "DATA")
    data = json.loads(blk[blk.index("=") + 1:blk.index(";var META=")])
    meta = json.loads(blk[blk.index(";var META=") + 10:].rstrip().rstrip(";"))
    fields = ",".join(["id"] + list(F.values()) + ["latest.academics.program.bachelors." + p for p in PROG])
    ids = [d["u"] for d in data]; got = {}
    try:
        for i in range(0, len(ids), 100):
            chunk = ids[i:i + 100]
            j = get({"id": ",".join(map(str, chunk)), "fields": fields, "per_page": 100})
            for r in j.get("results", []): got[r["id"]] = r
        base = get({"school.degrees_awarded.predominant": 3, "latest.student.size__range": "500..", "fields": "id", "per_page": 1})["metadata"]["total"]
    except Exception as e:
        warn(f"College Scorecard unavailable, keeping current data: {e}"); status(result="skipped", reason=str(e)[:200]); return
    if len(got) < len(ids) * 0.9:
        warn(f"Scorecard returned only {len(got)}/{len(ids)} colleges; keeping current data"); status(result="skipped", reason="partial"); return
    out, dropped, changed = [], [], 0
    for d in data:
        r = got.get(d["u"])
        if not r: dropped.append(d["n"]); continue
        n = {k: r.get(v) for k, v in F.items()}
        if any(n[k] is None for k in CORE): dropped.append(d["n"]); continue
        for k in ("size", "tin", "tout", "net", "coa", "earn", "sat"):
            if isinstance(n[k], float): n[k] = int(round(n[k]))
        n["m"] = [i for i, p in enumerate(PROG) if (r.get("latest.academics.program.bachelors." + p) or 0) >= 1]
        n["u"] = d["u"]
        if any(n.get(k) != d.get(k) for k in n): changed += 1
        out.append(n)
    meta = {"pulled": datetime.datetime.now(datetime.timezone.utc).date().isoformat(), "base": base}
    write(region(h, "DATA", "var DATA=" + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";var META=" + json.dumps(meta) + ";"))
    set_data_date(meta["pulled"])
    if dropped: warn(f"{len(dropped)} colleges dropped (missing core data or no longer listed): {', '.join(dropped[:10])}")
    status(result="updated", colleges=len(out), changed=changed, dropped=len(dropped), key="secret" if KEY != "DEMO_KEY" else "DEMO_KEY")

if __name__ == "__main__":
    main()
