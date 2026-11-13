"""
Download a starter corpus of Indian health insurance policy documents for a RAG system.

Usage:
    python download_india_health_policies.py            # saves into ./india_health_policies/
    python download_india_health_policies.py out_dir    # custom folder

Output:
    <out_dir>/<doc_id>.pdf (or .html)  - the documents
    <out_dir>/manifest.csv             - metadata per document (use it as chunk metadata)

Notes:
- Links were collected in Nov 2026. Insurers revise products and move files, so a few
  links may 404 over time; the script logs failures and keeps going.
- "source" tells you whether the copy is from the insurer itself, or from a bank /
  aggregator that distributes the product. For production, prefer insurer copies and
  check the UIN on the document against the insurer's website.
- Policy wordings are the actual contract. Prospectus / CIS (Customer Information Sheet)
  are useful extras: the CIS is a short structured summary, great for eval questions.
"""

import csv
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

DOCS = [
    # ---------- Comprehensive retail plans (most popular / most recommended) ----------
    dict(doc_id="star_fho_wording", insurer="Star Health", product="Family Health Optima",
         doc_type="policy_wording", version_note="V.26 / 2026, UIN SHAHLIP26046V092526 (same version as the CIS)",
         source="insurer CDN",
         url="https://d28c6jni2fmamz.cloudfront.net/Policy_Family_Health_Optima_Insurance_Plan_V_21_bbe089bd74.pdf"),
    dict(doc_id="star_fho_cis_2026", insurer="Star Health", product="Family Health Optima",
         doc_type="cis", version_note="CIS V.6 / 2026, UIN SHAHLIP26046V092526",
         source="insurer CDN",
         url="https://d28c6jni2fmamz.cloudfront.net/CIS_Family_Health_Optima_Insurance_Plan_V_2_b5d9cdf635.pdf"),
    dict(doc_id="star_comprehensive_wording", insurer="Star Health", product="Star Comprehensive",
         doc_type="policy_wording", version_note="V.22 / 2024, UIN SHAHLIP25037V082425",
         source="aggregator (Policybazaar)",
         url="https://healthstatic.policybazaar.com/health-insurance/Insurer_Document/Star/Policy - Star Comprehensive Insurance Policy - V.22 - Final.pdf"),
    dict(doc_id="hdfcergo_optima_secure_wording", insurer="HDFC ERGO", product="my:Optima Secure",
         doc_type="policy_wording", version_note="UIN HDFHLIP25041V062425",
         source="aggregator (Policybazaar)",
         url="https://healthstatic.policybazaar.com/health-insurance/Insurer_Document/HDFC/optima-secure-revision-pw (1).pdf"),
    dict(doc_id="nivabupa_reassure2_wording", insurer="Niva Bupa", product="ReAssure 2.0",
         doc_type="policy_wording", version_note="UIN NBHHLIP23169V012223",
         source="insurer",
         url="https://transactions.nivabupa.com/pages/doc/policy_wording/ReAssure-2.0-Policy-Wording.pdf"),
    dict(doc_id="nivabupa_reassure2_prospectus", insurer="Niva Bupa", product="ReAssure 2.0",
         doc_type="prospectus", version_note="UIN NBHHLIP23169V012223",
         source="insurer",
         url="https://transactions.nivabupa.com/pages/doc/prospectus/ReAssure-2.0-Prospectus-cum-Sales-Literature.pdf"),
    dict(doc_id="nivabupa_reassure2_cis", insurer="Niva Bupa", product="ReAssure 2.0",
         doc_type="cis", version_note="UIN NBHHLIP26042V022526 (newer revision)",
         source="insurer",
         url="https://transactions.nivabupa.com/pages/doc/Customer-Information/CIS_ReAssure-2-0.pdf"),
    dict(doc_id="nivabupa_reassure_v1_wording", insurer="Niva Bupa", product="ReAssure (original)",
         doc_type="policy_wording", version_note="UIN NBHHLIP23107V022223",
         source="insurer",
         url="https://transactions.nivabupa.com/pages/doc/policy_wording/ReAssure-Policy-Wording.pdf"),
    dict(doc_id="care_supreme_terms", insurer="Care Health", product="Care Supreme",
         doc_type="policy_wording", version_note="UIN CHIHLIP23128V012223 (older; current is CHIHLIP25047V022425 on careinsurance.com)",
         source="aggregator (Policybazaar)",
         url="https://healthstatic.policybazaar.com/health-insurance/Information/Care_Health/TandC/care-supreme---policy-terms-and-conditions.pdf"),
    dict(doc_id="icici_elevate_wording", insurer="ICICI Lombard", product="Elevate",
         doc_type="policy_wording", version_note="UIN ICIHLIP25048V042425, 45 pages",
         source="aggregator (OneAssure); icicilombard.com returns 403 to scripts",
         url="https://cdn.oasr.in/oa-site/cms-uploads/media/elevate_policy_wordings_54069231c3.pdf"),
    dict(doc_id="icici_elevate_prospectus", insurer="ICICI Lombard", product="Elevate",
         doc_type="prospectus", version_note="UIN ICIHLIP25048V042425",
         source="insurer",
         url="https://www.icicilombard.com/docs/default-source/default-document-library/elevate-prospectus8c0007ff45fd68ff8a0df0055f9cc9ab.pdf"),
    dict(doc_id="icici_elevate_cis", insurer="ICICI Lombard", product="Elevate",
         doc_type="cis", version_note="check UIN on document",
         source="insurer",
         url="https://www.icicilombard.com/docs/default-source/default-document-library/elevate-cis8c0007ff45fd68ff8a0df0055f9cca66.pdf"),
    dict(doc_id="digit_supreme_care_wording", insurer="Go Digit", product="Digit Supreme Care (group)",
         doc_type="policy_wording", version_note="UIN GODHLGP24055V012324, ~99 pages",
         source="insurer",
         url="https://www.godigit.com/content/dam/godigit/directportal/en/downloads/health/policy-wordings-digit-supreme-care-policy.pdf"),

    # ---------- Arogya Sanjeevani: IRDAI-standardised wording sold by every insurer ----------
    dict(doc_id="arogya_iffco_tokio", insurer="IFFCO-Tokio", product="Arogya Sanjeevani",
         doc_type="policy_wording", version_note="UIN IFFHLIP20161V011920",
         source="insurer",
         url="https://www.iffcotokio.co.in/content/dam/iffcotokio/iffco-pdf/policy-wordings-arogya-sanjeevani-policy.pdf"),
    dict(doc_id="arogya_icici_lombard", insurer="ICICI Lombard", product="Arogya Sanjeevani",
         doc_type="policy_wording", version_note="UIN ICIHLIP25041V022425",
         source="insurer",
         url="https://www.icicilombard.com/docs/default-source/default-document-library/arogya-sanjeevani8c0007ff45fd68ff8a0df0055fa7613a.pdf"),
    dict(doc_id="arogya_sbi_general", insurer="SBI General", product="Arogya Sanjeevani",
         doc_type="policy_wording", version_note="check UIN on document",
         source="insurer",
         url="https://content.sbigeneral.in/uploads/9acb868f467040258c5c5cef4742be2d.pdf"),
    dict(doc_id="arogya_raheja_qbe", insurer="Raheja QBE", product="Arogya Sanjeevani",
         doc_type="policy_wording", version_note="UIN RQBHLIP25037V022425",
         source="insurer",
         url="https://www.rahejaqbe.com/uploads/images/arogya-sanjeevani/pdf/download/Policy wordings Arogya sanjeevani V01.pdf"),
    dict(doc_id="arogya_new_india_prospectus", insurer="New India Assurance", product="Arogya Sanjeevani",
         doc_type="prospectus", version_note="UIN NIAHLIP25044V022425",
         source="insurer",
         url="https://www.newindia.co.in/assets/docs/know-more/health/arogya-sanjeevani/Prospectus Arogya Sanjeevani Policy.pdf"),
    dict(doc_id="arogya_go_digit_cis", insurer="Go Digit", product="Arogya Sanjeevani",
         doc_type="cis", version_note="UIN GODHLIP24179V022324",
         source="insurer",
         url="https://www.godigit.com/content/dam/godigit/directportal/en/downloads/health/cis-arogaya-sanjeevani-policy-go-digit.pdf"),
    dict(doc_id="arogya_acko_html", insurer="Acko", product="Arogya Sanjeevani",
         doc_type="policy_wording", version_note="HTML page, not PDF",
         source="insurer",
         url="https://acko.com/product/health/arogya_sanjeevani/policy_wording"),
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/pdf,text/html;q=0.9,*/*;q=0.8",
}


def safe_url(url: str) -> str:
    """Encode spaces and other unsafe characters in the path."""
    parts = urllib.parse.urlsplit(url)
    path = urllib.parse.quote(parts.path, safe="/%()-_.~")
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, parts.query, parts.fragment))


def download(doc: dict, out_dir: Path) -> dict:
    req = urllib.request.Request(safe_url(doc["url"]), headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
            ctype = resp.headers.get("Content-Type", "")
    except Exception as e:  # noqa: BLE001
        return {**doc, "file": "", "bytes": 0, "status": f"FAILED: {e}"}

    is_pdf = data[:5] == b"%PDF-"  # trust the bytes, not the Content-Type header
    ext = ".pdf" if is_pdf else ".html"
    path = out_dir / f"{doc['doc_id']}{ext}"
    path.write_bytes(data)
    status = "ok" if is_pdf or doc["doc_id"].endswith("_html") else f"ok (not a PDF: {ctype})"
    return {**doc, "file": path.name, "bytes": len(data), "status": status}


def main() -> None:
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "india_health_policies")
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for doc in DOCS:
        row = download(doc, out_dir)
        print(f"{doc['doc_id']:<34} {row['status']}")
        rows.append(row)
        time.sleep(1)  # be polite to insurer servers

    fields = ["doc_id", "insurer", "product", "doc_type", "version_note",
              "source", "url", "file", "bytes", "status"]
    with open(out_dir / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    ok = sum(r["status"].startswith("ok") for r in rows)
    print(f"\nDone: {ok}/{len(rows)} downloaded into {out_dir}/ (see manifest.csv)")


if __name__ == "__main__":
    main()
