"""Explicit public lookup. No file paths, manuscript content or images are sent."""

import datetime as dt
import hashlib
import json
import re
import ssl
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

EBI = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
PMC = "https://pmc-oa-opendata.s3.amazonaws.com/"
ALLOW_HOSTS = {"www.ebi.ac.uk", "pmc-oa-opendata.s3.amazonaws.com"}
CC = {"CC BY", "CC0", "CC BY-SA", "CC BY-NC", "CC BY-ND", "CC BY-NC-SA", "CC BY-NC-ND"}


class LookupFailure(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise LookupFailure("unexpected_redirect")


def get(url, limit=16 * 1024**2):
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or u.netloc not in ALLOW_HOSTS:
        raise LookupFailure("unsupported_endpoint")
    ctx = ssl.create_default_context()
    if not ctx.get_ca_certs() and Path("/etc/ssl/cert.pem").is_file():
        ctx.load_verify_locations("/etc/ssl/cert.pem")
    client = urllib.request.build_opener(
        NoRedirect(), urllib.request.HTTPSHandler(context=ctx)
    )
    req = urllib.request.Request(
        url, headers={"User-Agent": "FigureAudit/0.3 (public literature reader)"}
    )
    for attempt in range(3):
        try:
            with client.open(req, timeout=35) as resp:
                raw = resp.read(limit + 1)
            if len(raw) > limit:
                raise LookupFailure("download_too_large")
            return raw
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise LookupFailure(f"http_{exc.code}") from exc
        except OSError as exc:
            if attempt == 2:
                raise LookupFailure("network_" + str(exc)[:135]) from exc
        time.sleep(2**attempt)


def epmc(query, n=100):
    cursor = "*"
    results = []
    seen = set()
    total = None
    while cursor and cursor not in seen and len(results) < n:
        seen.add(cursor)
        params = {
            "query": query,
            "format": "json",
            "resultType": "core",
            "pageSize": min(50, n - len(results)),
            "cursorMark": cursor,
        }
        d = json.loads(get(EBI + "?" + urllib.parse.urlencode(params)))
        if "hitCount" not in d:
            raise LookupFailure("invalid_epmc_response")
        total = int(d["hitCount"])
        batch = d.get("resultList", {}).get("result", [])
        results.extend(batch)
        if len(results) >= total or not batch:
            break
        cursor = d.get("nextCursorMark")
        time.sleep(0.35)
    return total, results


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").casefold()
    return " ".join(
        re.findall(r"[^\W_]+", "".join(c for c in s if not unicodedata.combining(c)))
    )


def phrase(haystack, needle):
    return bool(norm(needle)) and (" " + norm(needle) + " ") in (
        " " + norm(haystack) + " "
    )


def clean_doi(s):
    return re.sub("^https?://(?:dx[.])?doi[.]org/", "", s.strip(), flags=re.IGNORECASE).lower()


def quote(s):
    if not s or len(s) > 220 or any(ord(c) < 32 or c in '"\\*?' for c in s):
        raise ValueError("搜尋值包含不適用的符號或過長")
    return '"' + s + '"'


def author_rows(x):
    rows = []
    for a in (x.get("authorList") or {}).get("author", []):
        aid = a.get("authorId") or {}
        key = aid.get("value", "") if aid.get("type", "").upper() == "ORCID" else ""
        affs = (a.get("authorAffiliationDetailsList") or {}).get(
            "authorAffiliation", []
        )
        rows.append(
            {
                "name": a.get("fullName", ""),
                "orcid": key,
                "units": [z["affiliation"] for z in affs if z.get("affiliation")],
            }
        )
    return rows


def metadata(x):
    return {
        "doi": clean_doi(x.get("doi") or ""),
        "title": x.get("title", ""),
        "pmcid": x.get("pmcid", ""),
        "pmid": x.get("pmid", ""),
        "date": x.get("firstPublicationDate", ""),
        "open": x.get("isOpenAccess") == "Y",
        "has_pdf": x.get("hasPDF") == "Y",
        "license": x.get("license", ""),
    }


def resolve(doi):
    doi = clean_doi(doi)
    if not re.fullmatch(r"10\.\d{4,9}/[^\s]+", doi):
        raise ValueError("請指定公開文章的完整 DOI")
    _, rows = epmc("SRC:MED AND DOI:" + quote(doi), 10)
    exact = [x for x in rows if clean_doi(x.get("doi", "")) == doi]
    if len(exact) != 1:
        raise LookupFailure("doi_not_unique_or_missing")
    return exact[0]


def scope(seed, units, orcid, author, before, start):
    cutoff = dt.date.fromisoformat(before) if before else None
    if seed:
        pub = dt.date.fromisoformat(seed.get("firstPublicationDate", ""))
        cutoff = min(pub, cutoff or pub)
    if not cutoff:
        raise ValueError("本機稿件需要 --before YYYY-MM-DD，不會上傳稿件")
    if orcid and not re.fullmatch(r"(?:\d{4}-){3}\d{3}[\dX]", orcid):
        raise ValueError("ORCID 格式不正確")
    rows = author_rows(seed) if seed else []
    mode = "specified"
    if not units:
        if not rows:
            raise ValueError("無法推定單位，請指定 --institution")
        if orcid or author:
            chosen = [
                a
                for a in rows
                if (not orcid or a["orcid"] == orcid)
                and (not author or norm(a["name"]) == norm(author))
            ]
        else:
            chosen = rows[-1:]
        if len(chosen) != 1 or not chosen[0]["units"]:
            raise ValueError("單位不明確，請指定 --institution")
        selected = chosen[0]
        orcid = orcid or selected["orcid"]
        if not orcid and not author:
            raise ValueError("末位作者缺少 ORCID，請指定單位及作者搜尋條件")
        units = [selected["units"][0].split(",")[0].strip()]
        mode = "inferred_first_affiliation"
        if len(norm(units[0])) < 6:
            raise ValueError("署名中的機構縮寫過短，請指定 --institution")
    if any(not norm(u) for u in units):
        raise ValueError("機構名稱不可空白")
    if not start:
        start = f"{cutoff.year - 5}-01-01"
    since = dt.date.fromisoformat(start)
    if since >= cutoff:
        raise ValueError("起始日須早於截止日")
    terms = ["SRC:MED"]
    if orcid:
        terms.append("AUTHORID:" + quote(orcid))
    if author:
        terms.append("AUTH:" + quote(author))
    expr = " OR ".join("AFF:" + quote(u) for u in units)
    terms.append("(" + expr + ")" if len(units) > 1 else expr)
    terms.append(f"FIRST_PDATE:[{since} TO {cutoff - dt.timedelta(days=1)}]")
    return {
        "units": units,
        "orcid": orcid,
        "author": author,
        "from": str(since),
        "before": str(cutoff),
        "selection": mode,
        "query": " AND ".join(terms),
    }


def decide(rows, sc, seed=None):
    target = metadata(seed or {})
    results = []
    seen = set()
    for x in sorted(
        rows,
        key=lambda q: (q.get("firstPublicationDate") or "", q.get("pmid", "")),
        reverse=True,
    ):
        r = metadata(x)
        results.append(r)
        ids = {(key, r[key]) for key in ("doi", "pmcid", "pmid") if r[key]}
        matches = []
        for auth in author_rows(x):
            if sc["orcid"] and auth["orcid"] != sc["orcid"]:
                continue
            if sc["author"] and norm(sc["author"]) != norm(auth["name"]):
                continue
            for aff in auth["units"]:
                if any(phrase(aff, u) for u in sc["units"]):
                    matches.append(
                        {
                            "name": auth["name"],
                            "orcid": auth["orcid"],
                            "affiliation": re.sub(r"\S+@\S+", "", aff).strip(),
                        }
                    )
        r["affiliation_evidence"] = matches
        try:
            when = dt.date.fromisoformat(r["date"])
            valid = sc["from"] <= str(when) < sc["before"]
        except (TypeError, ValueError):
            valid = False
        if any(target[k] == v for k, v in ids):
            r["state"] = "self"
        elif not valid:
            r["state"] = "date_excluded"
        elif not matches:
            r["state"] = "no_linked_affiliation"
        elif ids & seen:
            r["state"] = "duplicate"
        elif not r["pmcid"] or not r["open"] or not r["has_pdf"]:
            r["state"] = "no_open_pmc_pdf"
        else:
            r["state"] = "eligible"
            seen.update(ids)
    return results


def published_pdf(rec, folder):
    pmc = rec["pmcid"]
    if not re.fullmatch(r"PMC[0-9]+", pmc):
        raise LookupFailure("no_pmcid")
    index = get(
        PMC
        + "?"
        + urllib.parse.urlencode(
            {"list-type": 2, "delimiter": "/", "prefix": pmc + "."}
        ),
        200000,
    )
    root = ET.fromstring(index)
    if root.findtext("{*}IsTruncated") != "false":
        raise LookupFailure("incomplete_version_index")
    variants = []
    for prefix in root.findall("{*}CommonPrefixes/{*}Prefix"):
        if not re.fullmatch(pmc + r"\.\d+/", prefix.text or ""):
            continue
        key = prefix.text.rstrip("/")
        m = json.loads(get(PMC + "metadata/" + key + ".json", 2000000))
        if m.get("pmcid") != pmc or str(m.get("version")) != key.split(".")[1]:
            raise LookupFailure("version_mismatch")
        if (
            m.get("is_manuscript") is not False
            or m.get("is_pmc_openaccess") is not True
        ):
            continue
        if (
            m.get("is_retracted") is not False
            or m.get("license_code") not in CC
            or not m.get("pdf_url")
        ):
            continue
        if rec["doi"] and clean_doi(m.get("doi") or "") != rec["doi"]:
            continue
        if rec["pmid"] and str(m.get("pmid")) != str(rec["pmid"]):
            continue
        if not rec["doi"] and not rec["pmid"]:
            continue
        variants.append((key, m))
    if len(variants) != 1:
        raise LookupFailure(
            "ambiguous_versions" if variants else "no_verified_oa_version"
        )
    key, m = variants[0]
    link = urllib.parse.urlsplit(m["pdf_url"])
    exact = "/" + key + "/" + key + ".pdf"
    if (link.scheme, link.netloc, link.path) != ("s3", "pmc-oa-opendata", exact):
        raise LookupFailure("unexpected_pdf_object")
    md5 = urllib.parse.parse_qs(link.query).get("md5", [""])[0]
    url = PMC + exact.lstrip("/")
    data = get(url, 64 * 1024**2)
    if (
        not data.startswith(b"%PDF-")
        or hashlib.md5(data, usedforsecurity=False).hexdigest() != md5
    ):
        raise LookupFailure("pdf_integrity_check_failed")
    rec.update(
        url=url,
        version_key=key,
        license=m["license_code"],
        sha256=hashlib.sha256(data).hexdigest(),
    )
    path = Path(folder) / (key + ".pdf")
    with path.open("xb") as f:
        f.write(data)
    return path
