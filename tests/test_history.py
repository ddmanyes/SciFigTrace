"""Offline tests. All metadata and PDFs here are fictional fixtures."""

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from fixtures import fixture

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[1]
        / "plugins/figure-audit/skills/screen-figures/scripts"
    ),
)
import discover
import history
import public_records as pub

KEY = "0000-0000-0000-0001"


def paper(idx=1, date="2019-06-30", unit="Unit A", orcid=KEY):
    return {
        "doi": f"10.9999/test{idx}",
        "pmcid": f"PMC{idx}",
        "pmid": str(idx),
        "firstPublicationDate": date,
        "isOpenAccess": "Y",
        "hasPDF": "Y",
        "title": "Title " + str(idx),
        "authorList": {
            "author": [
                {
                    "fullName": "Tester AB",
                    "authorId": {"type": "ORCID", "value": orcid},
                    "authorAffiliationDetailsList": {
                        "authorAffiliation": [{"affiliation": unit + ", City"}]
                    },
                }
            ]
        },
    }


def query():
    return pub.scope(None, ["Unit A"], KEY, None, "2020-01-01", "2019-01-01")


class HistoryTests(unittest.TestCase):
    def test_link_same_person(self):
        p = paper(unit="Unit B")
        p["authorList"]["author"] += paper(orcid="other")["authorList"]["author"]
        self.assertEqual(pub.decide([p], query())[0]["state"], "no_linked_affiliation")

    def test_discrete_and_duplicate(self):
        q = query()
        rows = [
            paper(),
            paper(),
            paper(2, "2020-01-01"),
            paper(3, "2018-12-31"),
            paper(4),
        ]
        rows[-1]["isOpenAccess"] = "N"
        self.assertCountEqual(
            [x["state"] for x in pub.decide(rows, q)],
            [
                "eligible",
                "duplicate",
                "date_excluded",
                "date_excluded",
                "no_open_pmc_pdf",
            ],
        )
        self.assertEqual(pub.decide([paper()], q, paper())[0]["state"], "self")

    def test_inferred_and_cutoff(self):
        sc = pub.scope(
            paper(unit="Center of Testing"), [], None, None, "2021-12-31", None
        )
        self.assertEqual(sc["before"], "2019-06-30")
        self.assertEqual(sc["orcid"], KEY)
        self.assertEqual(sc["units"], ["Center of Testing"])
        self.assertIn("TO 2019-06-29", sc["query"])
        with self.assertRaises(ValueError):
            pub.scope(paper(orcid=""), [], None, None, None, None)

    def test_explicit_alias(self):
        sc = pub.scope(None, ["Unit A", "Center X"], KEY, None, "2023-02-01", None)
        self.assertIn(" OR ", sc["query"])
        self.assertEqual(
            pub.decide([paper(unit="Center X")], sc)[0]["state"], "eligible"
        )
        self.assertEqual(
            pub.decide([paper(unit="Unit ABC")], sc)[0]["state"],
            "no_linked_affiliation",
        )

    def test_integrity(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "papers"
            path.mkdir()
            (path / "PMC1.1.pdf").write_bytes(b"changed")
            for key in ["PMC1.1", "../../other"]:
                with self.assertRaises(ValueError):
                    history.checked_path(
                        Path(folder), {"version_key": key, "sha256": "invalid"}
                    )

    def test_wrong_doi_and_retraction(self):
        xml = b"<ListBucketResult><IsTruncated>false</IsTruncated><CommonPrefixes><Prefix>PMC1.1/</Prefix></CommonPrefixes></ListBucketResult>"
        obj = {
            "pmcid": "PMC1",
            "version": 1,
            "pmid": 1,
            "doi": "10.9999/test1",
            "is_manuscript": False,
            "is_pmc_openaccess": True,
            "is_retracted": False,
            "license_code": "CC BY",
            "pdf_url": "s3://pmc-oa-opendata/PMC1.1/PMC1.1.pdf?md5=bad",
        }
        for change in [
            {"doi": "wrong"},
            {"is_retracted": True},
            {"is_manuscript": True},
            {"license_code": "TDM"},
        ]:
            with patch.object(
                pub, "get", side_effect=[xml, json.dumps(obj | change).encode()]
            ) as fetch:
                with self.assertRaises(pub.LookupFailure):
                    pub.published_pdf(pub.metadata(paper()), "unused")
                self.assertEqual(fetch.call_count, 2)

    def test_pagination(self):
        pages = [
            {
                "hitCount": 2,
                "resultList": {"result": [paper(1)]},
                "nextCursorMark": "next+",
            },
            {"hitCount": 2, "resultList": {"result": [paper(2)]}},
        ]
        with patch.object(
            pub, "get", side_effect=[json.dumps(x) for x in pages]
        ) as fetch:
            total, rows = pub.epmc("AFF:test")
            self.assertEqual((total, len(rows)), (2, 2))
            self.assertIn("next%2B", fetch.call_args.args[0])

    def test_no_private_query(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            f = root / "private-manuscript.pdf"
            d = pymupdf.open()
            d.new_page().insert_text((20, 50), "Private content 10.9999/test1")
            d.save(f)
            d.close()
            args = discover.arguments().parse_args(
                [
                    "--target",
                    str(f),
                    "--institution",
                    "Unit A",
                    "--before",
                    "2020-01-01",
                    "--search-only",
                    "--out",
                    str(root / "job"),
                ]
            )
            with patch.object(discover, "epmc", return_value=(1, [paper()])) as req:
                data = discover.collect(args)
            self.assertEqual(data["records"][0]["state"], "possible_self")
            self.assertNotIn("private", repr(req.call_args).lower())
            self.assertNotIn("10.9999", repr(req.call_args))
            self.assertNotIn("private-manuscript", json.dumps(data))

    def test_end_to_end_target_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root / "data")
            target = root / "data" / "fixture.pdf"
            photos = root / "papers"
            photos.mkdir()
            records = []
            for n in [1, 2]:
                path = photos / f"PMC{n}.1.pdf"
                doc = pymupdf.open()
                # Both articles contain the same field. Comparing references
                # against one another would add an unintended third match.
                doc.new_page().insert_image(
                    pymupdf.Rect(30, 45, 460, 395),
                    filename=str(root / "data" / "field.png"),
                )
                doc.save(path)
                doc.close()
                records.append(
                    dict(
                        pub.metadata(paper(n)),
                        state="downloaded",
                        version_key=path.stem,
                        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    )
                )
            d = {
                "schema": "figure-audit-search/1",
                "state": "complete",
                "target": discover.local_record(target, None),
                "scope": query(),
                "total_hits": 2,
                "truncated": False,
                "records": records,
            }
            out = root / "report"
            out.mkdir()
            with (
                patch(
                    "socket.socket.connect",
                    side_effect=AssertionError("unexpected network"),
                ),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                old = root / "texture"
                old.mkdir()
                history.review(d, root, old, target, cross_detail=True)
                history.review(d, root, out, target, cross_geometry="guarded")
                extra = root / "flow-review"
                extra.mkdir()
                history.review(d, root, extra, target, cross_review="facs")
                blot = root / "western-review"
                blot.mkdir()
                history.review(d, root, blot, target, cross_review="western")
                western_doc = json.loads((blot / "history.json").read_bytes())
                self.assertEqual(western_doc["summary"]["review_type"], "western")
                self.assertIn("review_western_hits", western_doc["summary"])
                self.assertIn(
                    "Western blot", (blot / "index.html").read_text(encoding="utf-8")
                )
                for mode in (
                    "general-deep",
                    "western-deep",
                    "general-multiscale",
                    "western-texture",
                    "facs-multiscale",
                ):
                    deep = root / mode
                    deep.mkdir()
                    history.review(d, root, deep, target, cross_review=mode)
                    counters = json.loads((deep / "history.json").read_bytes())[
                        "summary"
                    ]
                    self.assertEqual(counters["review_type"], mode)
                    if not mode.startswith("facs"):
                        self.assertIn("review_reverse_pairs", counters)
                    if mode in (
                        "general-multiscale",
                        "western-texture",
                        "facs-multiscale",
                    ):
                        self.assertEqual(counters["review_extra_limit"], 16)
                        self.assertEqual(counters["review_extra_failed"], 0)
                        self.assertIn("review_extra_candidates", counters)
                    if mode in ("western-deep", "western-texture"):
                        self.assertIn("review_lane_hits", counters)
                result = json.loads((extra / "history.json").read_bytes())
                self.assertEqual(result["summary"]["review_type"], "facs")
                self.assertIn(
                    "既有警示補定位", (extra / "index.html").read_text(encoding="utf-8")
                )
                self.assertEqual(result["summary"]["geometry_mode"], "guarded")
                previous = json.loads((old / "review/report.json").read_bytes())
                self.assertTrue(previous["settings"]["cross_detail"])
                self.assertNotIn("geometry_pairs", previous["coverage"])
            h = json.loads((out / "history.json").read_text())
            detail = json.loads((out / "review/report.json").read_bytes())
            self.assertTrue(detail["settings"]["cross_detail"])
            self.assertEqual(h["summary"]["geometry_mode"], "guarded")
            self.assertEqual(
                h["summary"]["geometry_pairs"], detail["coverage"]["geometry_pairs"]
            )
            self.assertEqual(
                h["summary"]["texture_pairs"], detail["coverage"]["texture_pairs"]
            )
            self.assertEqual(h["summary"]["compared"], 2)
            self.assertEqual(h["summary"]["candidates"], 2)
            self.assertTrue(all(r["findings"] == 1 for r in h["records"]))
            self.assertTrue((out / "review" / "index.html").is_file())


if __name__ == "__main__":
    unittest.main()
