"""Tests for prospect.py: CLI runs on a temp project, a stub ingest server, a fake docker on PATH.

run: python3 -m unittest discover -s global/skills/trevskills-prospect -p 'test_*.py'
"""
import contextlib, io, json, os, shutil, subprocess, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "prospect.py"
sys.path.insert(0, str(HERE))
import prospect  # noqa: E402

LAT, LON = 47.6205, -122.3493
OPT_OUT_LINE = "If you'd rather not hear from me, just reply and I won't email again."
WEEK = {d: ["9 AM-5 PM"] for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")}


def profile(**over):
    p = {
        "business": "Example Tee Co screen printing",
        "targets": [{"category": "Churches", "keywords": ["church", "school"]},
                    {"category": "Leagues", "keywords": ["School", "sports league"]}],
        "center": f"{LAT},{LON}",
        "radius_miles": 5,
        "conversion_pct": 5,
        "avg_order_value": 400,
        "goal_jobs": 3,
        "max_results": 100,
        "outreach": "find",
        "site_url": "http://127.0.0.1:9",
    }
    p.update(over)
    return p


def row(i, dlat=0.005, **over):
    r = {"id": f"place{i}", "title": f"Business {i}", "category": "Church", "address": f"{i} Main St",
         "website": f"https://b{i}.example", "phone": f"(206) 555-01{i:02d}", "emails": [f"hi@b{i}.example"],
         "rating": 4.5, "review_count": 20 + i, "open_hours": WEEK, "latitude": LAT + dlat * (i + 1),
         "longitude": LON, "status": ""}
    r.update(over)
    return r


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.proj = self.base / "proj"
        (self.proj / "prospect").mkdir(parents=True)
        self.env = {k: v for k, v in os.environ.items() if k != "LEADS_AGENT_TOKEN"}

    def write_profile(self, **over):
        (self.proj / "prospect" / "profile.json").write_text(json.dumps(profile(**over)))

    def write_json(self, name, data):
        p = self.base / name
        p.write_text(json.dumps(data))
        return p

    def run_cli(self, *args, env=None):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True,
                              text=True, env=env or self.env)

    def assert_one_line_error(self, r, code, text=None):
        self.assertEqual(r.returncode, code, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(len(r.stderr.strip().splitlines()), 1, r.stderr)
        self.assertTrue(r.stderr.startswith("prospect: "), r.stderr)
        if text:
            self.assertEqual(r.stderr.strip(), text)


class PlanTest(Base):
    def test_plan_math_and_overrides(self):
        self.write_profile()
        r = self.run_cli("plan", self.proj, "--set", "radius_miles=2", "--set", "business_address=1 Elm St, Town")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["center"], [47.6205, -122.3493])
        self.assertEqual(out["radius_m"], 3219)
        self.assertEqual(out["queries"], ["church", "school", "sports league"])
        self.assertEqual(out["leads_needed"], 60)  # 3 / 5% exactly, not 61 from float error
        self.assertEqual(out["ev_per_lead_at_fit_100"], 20.0)

    def test_plan_bare_name_resolves_under_developer_repos(self):
        proj = self.base / "home" / "Developer" / "repos" / "shop"
        (proj / "prospect").mkdir(parents=True)
        (proj / "prospect" / "profile.json").write_text(json.dumps(profile(goal_jobs=1, conversion_pct=10)))
        r = self.run_cli("plan", "shop", env={**self.env, "HOME": str(self.base / "home")})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["leads_needed"], 10)

    def test_plan_rejects_bad_profile(self):
        self.assert_one_line_error(self.run_cli("plan", self.proj), 2)  # missing file
        bad = profile()
        del bad["goal_jobs"]
        (self.proj / "prospect" / "profile.json").write_text(json.dumps(bad))
        self.assert_one_line_error(self.run_cli("plan", self.proj), 2, "prospect: profile is missing goal_jobs")
        cases = [
            ({"radius_miles": "far"}, "radius_miles"),
            ({"radius_miles": True}, "radius_miles"),
            ({"conversion_pct": 150}, "conversion_pct"),
            ({"max_results": 501}, "max_results"),
            ({"goal_jobs": 1.5}, "goal_jobs"),
            ({"must_have_contact": ["fax"]}, "must_have_contact"),
            ({"outreach": "draft"}, "business_address"),
            ({"site_url": "ftp://x"}, "site_url"),
            ({"site_url": "http://example.com"}, "site_url"),
            ({"site_url": "http://localhost.example.com"}, "site_url"),
            ({"site_url": "https://[bad"}, "site_url"),
            ({"site_url": "http://[::1"}, "site_url"),
            ({"targets": []}, "targets"),
            ({"min_rating": 6}, "min_rating"),
            ({"center": "95,10"}, "center"),
        ]
        for over, key in cases:
            with self.subTest(over=over):
                self.write_profile(**over)
                r = self.run_cli("plan", self.proj)
                self.assert_one_line_error(r, 2)
                self.assertIn(key, r.stderr)
        for ok in ("https://example.com", "http://localhost:3000", "http://127.0.0.1:8080"):
            with self.subTest(ok=ok):
                self.write_profile(site_url=ok)
                r = self.run_cli("plan", self.proj)
                self.assertEqual(r.returncode, 0, r.stderr)
        self.write_profile()
        r = self.run_cli("plan", self.proj, "--set", "radius_mile=3")
        self.assert_one_line_error(r, 2, "prospect: unknown key radius_mile")
        r = self.run_cli("plan", self.proj, "--set", "noequals")
        self.assert_one_line_error(r, 2)

    def test_fast_mode_forced_off_when_emails_needed(self):
        self.write_profile()
        cases = [(["--set", 'must_have_contact=["email"]'], False),
                 (["--set", "outreach=draft", "--set", "business_address=1 Elm St, Town"], False),
                 (["--set", "fast_mode=true", "--set", 'must_have_contact=["email"]'], False),
                 ([], True)]
        for extra, want in cases:
            with self.subTest(extra=extra):
                r = self.run_cli("plan", self.proj, *extra)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIs(json.loads(r.stdout)["fast_mode"], want)

    def test_example_profile_is_valid(self):
        shutil.copy(HERE / "profile.example.json", self.proj / "prospect" / "profile.json")
        r = self.run_cli("plan", self.proj)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(json.loads(r.stdout)["queries"])


class CheckTest(Base):
    def setUp(self):
        super().setUp()
        self.write_profile()

    def check(self, rows):
        r = self.run_cli("check", self.write_json("raw.json", rows), "--project", self.proj)
        return r, json.loads(r.stdout)

    def test_check_flags_broken_fields(self):
        rows = [row(i, rating=0, review_count=0, open_hours={"Monday": ["9 AM-5 PM"]}) for i in range(6)]
        rows[0]["phone"], rows[1]["phone"] = "12", "call us"
        rows[5]["latitude"] = LAT + 0.2  # ~13.8 mi, radius is 5
        r, rep = self.check(rows)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertEqual({t["field"] for t in rep["tripped"]},
                         {"rating", "review_count", "open_hours", "phone", "distance"})
        self.assertTrue(all(t["why"] for t in rep["tripped"]))
        self.assertFalse(rep["wholesale"])
        self.assertEqual(rep["rows"], 6)
        self.assertEqual(rep["fill"]["website"], 1.0)

    def test_check_clean_fixture_passes(self):
        rows = [row(i) for i in range(6)]
        rows[2]["website"] = ""
        r, rep = self.check(rows)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(rep["tripped"], [])
        self.assertFalse(rep["wholesale"])
        self.assertAlmostEqual(rep["fill"]["website"], 5 / 6, places=3)
        self.assertEqual(set(rep["fill"]), {"id", "title", "category", "address", "website", "phone", "emails",
                                            "rating", "review_count", "open_hours", "latitude", "longitude"})

    def test_check_wholesale_on_empty_and_missing_ids(self):
        r, rep = self.check([])
        self.assertEqual(r.returncode, 3)
        self.assertTrue(rep["wholesale"])
        rows = [row(i) for i in range(6)]
        for x in rows[:4]:
            x["id"] = ""
        r, rep = self.check(rows)
        self.assertEqual(r.returncode, 3)
        self.assertTrue(rep["wholesale"])
        r, rep = self.check([row(i, website="", phone="", emails=[]) for i in range(5)])
        self.assertEqual(r.returncode, 3)
        self.assertTrue(rep["wholesale"])
        self.assertEqual({t["field"] for t in rep["tripped"]}, {"website", "phone", "emails"})


class FilterTest(Base):
    def run_filter(self, rows, *extra):
        out = self.base / "cand.json"
        r = self.run_cli("filter", self.write_json("raw.json", rows), "--project", self.proj, "--out", out, *extra)
        return r, out

    def test_filter_drops_and_counts_each_reason(self):
        self.write_profile(exclude_categories=["tattoo"], exclude_chains=["starbucks"], min_rating=4,
                           max_results=2)
        rows = [
            row(1, phone="206.555.0101"),
            row(1, title="dupe of 1"),
            row(2),
            row(3),
            row(4, status="Permanently closed"),
            row(5, category="Tattoo Shop"),
            row(6, title="STARBUCKS Reserve"),
            row(7, latitude=LAT + 0.2),
            row(8, rating=3.0),
            row(9, phone="", emails=[], website=""),
            row(10, phone="12", emails=[], website=""),
        ]
        r, out = self.run_filter(rows)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["dropped"], {
            "duplicate": 1, "closed": 1, "excluded category": 1, "chain": 1, "outside radius": 1,
            "below min rating": 1, "no contact": 2, "over max results": 1})
        data = json.loads(out.read_text())
        self.assertEqual([x["id"] for x in data["rows"]], ["place1", "place2"])
        self.assertEqual(data["rows"][0]["phone"], "+12065550101")
        self.assertEqual(data["rows"][0]["title"], "Business 1")
        self.assertEqual(data["rows"][0]["distance_mi"], 0.69)
        self.assertEqual(data["found"], 11)

    def test_filter_keeps_unrated_business_and_drops_low_rated_one(self):
        self.write_profile(min_rating=4)
        rows = [row(1, rating=0, review_count=0), row(2, rating=None, review_count=0),
                row(3, rating=3.0, review_count=12), row(4, rating=4.5, review_count=9)]
        r, out = self.run_filter(rows)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["dropped"], {"below min rating": 1})
        self.assertEqual([x["id"] for x in json.loads(out.read_text())["rows"]], ["place1", "place2", "place4"])

    def test_filter_drop_fields_removes_them_everywhere(self):
        self.write_profile(min_rating=4)
        rows = [row(i) for i in range(5)] + [row(5, rating=3.0)]
        r, out = self.run_filter(rows, "--drop-fields", "rating,open_hours")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(out.read_text())["rows"]
        self.assertEqual(len(got), 6)  # min_rating not applied once rating is dropped
        for x in got:
            self.assertNotIn("rating", x)
            self.assertNotIn("open_hours", x)
        r, out = self.run_filter(rows, "--drop-fields", "phone,emails,website")
        self.assertEqual(json.loads(r.stdout)["dropped"], {"below min rating": 1, "no contact": 5})

    def test_filter_skips_distance_when_coords_dropped(self):
        self.write_profile()
        rows = [row(1), row(2, latitude=LAT + 0.2)]  # place2 is ~13.8 mi, radius is 5
        r, _ = self.run_filter(rows)
        self.assertEqual(json.loads(r.stdout)["dropped"], {"outside radius": 1})
        for field in ("latitude", "longitude"):
            with self.subTest(field=field):
                r, out = self.run_filter(rows, "--drop-fields", field)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(json.loads(r.stdout)["dropped"], {})
                got = json.loads(out.read_text())["rows"]
                self.assertEqual(sorted(x["id"] for x in got), ["place1", "place2"])
                for x in got:
                    self.assertNotIn("distance_mi", x)

    def test_max_results_keeps_target_categories_before_nearer_others(self):
        self.write_profile(max_results=2)
        rows = [row(1, category="Restaurant"), row(2, category="Restaurant"), row(3, category="Church"),
                row(4, category="Sports league")]
        r, out = self.run_filter(rows)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([x["id"] for x in json.loads(out.read_text())["rows"]], ["place3", "place4"])
        self.assertEqual(json.loads(r.stdout)["dropped"]["over max results"], 2)

    def test_target_match_both_directions(self):
        p = profile()
        self.assertTrue(prospect.target_match({"category": "Catholic Church"}, p))  # keyword in category
        self.assertTrue(prospect.target_match({"category": "Bar, League"}, p))  # category part in keyword
        self.assertFalse(prospect.target_match({"category": "Restaurant"}, p))
        self.assertFalse(prospect.target_match({"category": ""}, p))
        self.assertFalse(prospect.target_match({}, p))
        self.assertFalse(prospect.target_match({"category": " , "}, p))

    def test_filter_cleans_emails_before_contact_check(self):
        self.write_profile(must_have_contact=["email"])
        r, out = self.run_filter([row(1, emails=["flags@2x.png"]), row(2, emails=["user@domain.com", "hi@b2.example"])]
                                 + [row(i) for i in range(3, 7)])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["dropped"], {"no contact": 1})
        got = {x["id"]: x for x in json.loads(out.read_text())["rows"]}
        self.assertNotIn("place1", got)
        self.assertEqual(got["place2"]["emails"], ["hi@b2.example"])

    def test_filter_refuses_wholesale_failure(self):
        self.write_profile()
        r, out = self.run_filter([])
        self.assert_one_line_error(r, 3)
        self.assertFalse(out.exists())


class Stub:
    """Records POST headers and bodies; answers with `status` and `body`."""

    def __init__(self, status=200, body=b'{"ok":true}'):
        self.calls, stub = [], self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers["Content-Length"])
                stub.calls.append((self.path, self.headers["Authorization"], json.loads(self.rfile.read(n))))
                self.send_response(status)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class IngestTest(Base):
    def setUp(self):
        super().setUp()
        self.stub = Stub()
        self.addCleanup(self.stub.close)

    def ingest(self, cands, scores, *extra, env=None, **prof):
        self.write_profile(site_url=self.stub.url, **prof)
        c = self.write_json("cand.json", {"found": len(cands) + 2, "dropped": {"chain": 2}, "rows": cands})
        s = self.write_json("scores.json", scores)
        return self.run_cli("ingest", self.proj, "--candidates", c, "--scores", s, *extra, env=env)

    def leads(self):
        return [lead for _, _, body in self.stub.calls for lead in body["leads"]]

    def test_ingest_dry_run_prints_ranked_leads_and_posts_nothing(self):
        cands = [dict(row(1, phone="+12065550101"), distance_mi=0.35),
                 dict(row(2, phone="+12065550102"), distance_mi=0.69), dict(row(3), distance_mi=1.0)]
        scores = [{"id": "place1", "fit": 40, "reason": "small parish"},
                  {"id": "place2", "fit": 90, "reason": "runs a youth league"}]
        r = self.ingest(cands, scores, "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.stub.calls, [])
        lines = r.stdout.strip().splitlines()
        self.assertEqual(lines[0], "1. fit 90  ev $18  Business 2  0.69 mi  hi@b2.example  — runs a youth league")
        self.assertEqual(lines[1], "2. fit 40  ev $8  Business 1  0.35 mi  hi@b1.example  — small parish")
        self.assertEqual(lines[-1], "found 5 · dropped: chain 2, unscored 1 · would ingest 2 · drafts 0 · "
                                    "leads to goal 58")

    def test_ingest_posts_contract_body_in_batches(self):
        cands = [dict(row(i, phone="+12065550100"), distance_mi=1.5) for i in range(205)]
        cands[0] = {"id": "place0", "title": "Bare Shop", "phone": "+12065550100", "distance_mi": 0.0,
                    "rating": None}
        scores = [{"id": f"place{i}", "fit": 50, "reason": "fits"} for i in range(1, 205)]
        scores.append({"id": "place0", "fit": 99.6, "reason": "best fit", "draft": "ignored in find mode"})
        r = self.ingest(cands, scores, env={**self.env, "LEADS_AGENT_TOKEN": "tok-123"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([len(b["leads"]) for _, _, b in self.stub.calls], [200, 5])
        self.assertEqual({(p, a) for p, a, _ in self.stub.calls}, {("/api/leads/ingest", "Bearer tok-123")})
        leads = self.leads()
        self.assertEqual(leads[0], {"source": "prospect", "placeId": "place0", "name": "Bare Shop",
                                    "company": "Bare Shop", "phone": "+12065550100", "distanceMi": 0.0,
                                    "summary": "best fit", "conversionProbability": 100})
        self.assertEqual(leads[1], {
            "source": "prospect", "placeId": "place1", "name": "Business 1", "company": "Business 1",
            "email": "hi@b1.example", "phone": "+12065550100", "website": "https://b1.example",
            "address": "1 Main St", "category": "Church", "distanceMi": 1.5, "rating": 4.5, "reviewCount": 21,
            "summary": "fits", "conversionProbability": 50})
        self.assertIn("ingested 205", r.stdout)
        self.assertIn("leads to goal 0", r.stdout)

    def test_ingest_stops_on_http_error(self):
        self.stub.close()
        self.stub = Stub(status=422, body=b'{"error":"bad\nlead"}')
        r = self.ingest([row(1)], [{"id": "place1", "fit": 50, "reason": "x"}],
                        env={**self.env, "LEADS_AGENT_TOKEN": "tok-123"})
        self.assert_one_line_error(r, 1)
        self.assertIn("422", r.stderr)
        self.assertIn("bad lead", r.stderr)

    def test_ingest_without_token_stops_before_posting(self):
        r = self.ingest([row(1)], [{"id": "place1", "fit": 50, "reason": "x"}])
        self.assert_one_line_error(r, 2, "prospect: LEADS_AGENT_TOKEN is not set")
        self.assertEqual(self.stub.calls, [])
        (self.proj / ".env.local").write_text("LEADS_AGENT_TOKEN=\n")
        r = self.ingest([row(1)], [{"id": "place1", "fit": 50, "reason": "x"}])
        self.assert_one_line_error(r, 2, "prospect: LEADS_AGENT_TOKEN is not set")
        self.assertEqual(self.stub.calls, [])

    def test_token_read_from_env_local_and_never_printed(self):
        (self.proj / ".env.local").write_text('OTHER=1\nLEADS_AGENT_TOKEN="sekrit-file-tok"\n')
        r = self.ingest([row(1)], [{"id": "place1", "fit": 50, "reason": "x"}])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.stub.calls[0][1], "Bearer sekrit-file-tok")
        self.assertNotIn("sekrit", r.stdout + r.stderr)
        # an error body that echoes the token is scrubbed too
        self.stub.close()
        self.stub = Stub(status=401, body=b"bad token sekrit-file-tok")
        r = self.ingest([row(1)], [{"id": "place1", "fit": 50, "reason": "x"}])
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("sekrit", r.stdout + r.stderr)

    def test_drafts_capped_at_30_with_footer_and_only_with_email(self):
        cands = [dict(row(i), distance_mi=1.0) for i in range(36)]
        cands[0]["emails"], cands[1]["emails"] = [], []
        scores = [{"id": f"place{i}", "fit": 100 - i, "reason": "r", "draft": f"Hi {i},\nWe print shirts.\n"}
                  for i in range(36)]
        r = self.ingest(cands, scores, env={**self.env, "LEADS_AGENT_TOKEN": "t"}, outreach="draft",
                        business_address="100 Example Ave, Springfield, ST 00000")
        self.assertEqual(r.returncode, 0, r.stderr)
        leads = self.leads()
        with_draft = [x["placeId"] for x in leads if "draftMessage" in x]
        self.assertEqual(with_draft, [f"place{i}" for i in range(2, 32)])
        self.assertEqual(leads[2]["draftMessage"], "Hi 2,\nWe print shirts.\n\n100 Example Ave, Springfield, ST 00000\n"
                                                   + OPT_OUT_LINE)
        self.assertIn("drafts 30", r.stdout)

    def test_build_lead_omits_zero_rating_and_review_count(self):
        score = {"fit": 50, "reason": "r"}
        for zero in ({"rating": 0, "review_count": 0}, {"rating": None, "review_count": None}, {}):
            with self.subTest(zero=zero):
                r = row(1)
                del r["rating"], r["review_count"]
                lead = prospect.build_lead({**r, **zero}, score)
                self.assertNotIn("rating", lead)
                self.assertNotIn("reviewCount", lead)
        lead = prospect.build_lead(row(1, rating=4.5, review_count=21), score)
        self.assertEqual((lead["rating"], lead["reviewCount"]), (4.5, 21))

    def test_build_lead_skips_junk_emails_and_prefers_site_domain(self):
        score = {"fit": 50, "reason": "r"}
        junk = ["flags@2x.png", "user@domain.com", "youremail@domain.com", "not-an-email", "x@gmail.com",
                "info@owa.example"]
        lead = prospect.build_lead(row(1, emails=junk, website="https://www.owa.example/"), score)
        self.assertEqual(lead["email"], "info@owa.example")
        self.assertNotIn("email", prospect.build_lead(row(1, emails=["user@domain.com"]), score))
        self.assertEqual(prospect.build_lead(row(1), score)["email"], "hi@b1.example")
        self.assertEqual(prospect.build_lead(row(1, emails="hi@b1.example"), score)["email"], "hi@b1.example")

    def test_clean_emails_rules(self):
        self.assertEqual(prospect.clean_emails(None, None), [])
        self.assertEqual(prospect.clean_emails("a@b.co", None), ["a@b.co"])
        self.assertEqual(prospect.clean_emails(["owner@email.com"], None), ["owner@email.com"])
        self.assertEqual(prospect.clean_emails(
            ["Logo@x.JPEG", "a@example.org", "your.name@x.co", "A@b.co", "a@B.co", "z@mail.shop.example",
             "y@notshop.example"], "http://shop.example"),
            ["z@mail.shop.example", "A@b.co", "y@notshop.example"])

    def test_clean_emails_drops_machine_and_template_addresses(self):
        sentry = "0123456789abcdef0123456789abcdef"
        junk = [f"{sentry}@o123.ingest.sentry.io", f"{sentry}@sentry.io", f"{sentry}@us.ingest.us.sentry.io",
                f"{sentry}@sentry.wixpress.com", f"{sentry}@sentry-next.wixpress.com",
                "abc123@group.calendar.google.com", "john@doe.com", "example@mysite.com",
                "email@mysite.com", "example@yourcompany.com"]
        good = ["owner@shop.example", "shop@gmail.com", "info@agency.example", "me@email.com"]
        self.assertEqual(prospect.clean_emails(junk + ["info@agency.example", "shop@gmail.com", "me@email.com",
                                                       "owner@shop.example"], "https://www.shop.example/"),
                         ["owner@shop.example", "shop@gmail.com", "info@agency.example", "me@email.com"])
        self.assertEqual(prospect.clean_emails(["hello@sentry.io"], None), ["hello@sentry.io"])
        self.assertEqual(sorted(good), sorted(prospect.clean_emails(good, "shop.example")))

    def test_find_mode_sends_no_drafts(self):
        cands = [dict(row(i), distance_mi=1.0) for i in range(3)]
        scores = [{"id": f"place{i}", "fit": 50, "reason": "r", "draft": "Hello"} for i in range(3)]
        r = self.ingest(cands, scores, env={**self.env, "LEADS_AGENT_TOKEN": "t"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.leads()), 3)
        self.assertFalse(any("draftMessage" in x for x in self.leads()))
        self.assertIn("drafts 0", r.stdout)


FAKE_DOCKER = f"""#!{sys.executable}
import json, os, sys
args = sys.argv[1:]
if args[0] == "info":
    sys.exit(0 if os.environ["FAKE_DOCKER"] == "up" else 1)
mount = args[args.index("-v") + 1]
host, _, box = mount.partition(":")
local = lambda p: os.path.join(host, os.path.relpath(p, box))
queries = open(local(args[args.index("-input") + 1])).read()
json.dump({{"argv": args, "queries": queries}}, open(os.environ["FAKE_LOG"], "w"))
rows = [{{"place_id": "ChIJ1", "title": "One", "category": "", "categories": ["Church", "Preschool"], "web_site": "https://one.example", "longtitude": -122.3,
         "latitude": 47.6, "review_rating": 4.1, "review_count": 9, "emails": ["a@one.example"]}},
        {{"data_id": "0x2", "title": "Two", "phone": "206-555-0100"}}]
with open(local(args[args.index("-results") + 1]), "w") as f:
    f.write("\\n".join(json.dumps(r) for r in rows))
"""


class ScrapeTest(Base):
    def setUp(self):
        super().setUp()
        self.bin = self.base / "bin"
        self.bin.mkdir()
        for name, body in (("docker", FAKE_DOCKER),
                           ("open", f"#!{sys.executable}\nimport os,sys\n"
                                    f"open(os.environ['FAKE_OPEN'],'w').write(' '.join(sys.argv[1:]))\n")):
            (self.bin / name).write_text(body)
            (self.bin / name).chmod(0o755)
        self.log, self.opened = self.base / "docker.json", self.base / "open.txt"
        p = mock.patch.dict(os.environ, {"PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
                                         "FAKE_LOG": str(self.log), "FAKE_OPEN": str(self.opened),
                                         "FAKE_DOCKER": "up"})
        p.start()
        self.addCleanup(p.stop)
        self.write_profile()

    def main(self, *args):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = prospect.main([str(a) for a in args])
        return code, err.getvalue()

    def test_scrape_builds_docker_command(self):
        out = self.base / "raw.json"
        code, err = self.main("scrape", self.proj, "--out", out)
        self.assertEqual(code, 0, err)
        log = json.loads(self.log.read_text())
        argv = log["argv"]
        self.assertEqual(argv[0], "run")
        self.assertIn("gosom/google-maps-scraper:v1.18.2", argv)
        after = lambda flag: argv[argv.index(flag) + 1]
        self.assertEqual(after("-geo"), "47.6205,-122.3493")
        self.assertEqual(after("-radius"), "8047")
        self.assertEqual(after("-exit-on-inactivity"), "3m")
        for flag in ("-json", "-email", "-fast-mode"):
            self.assertIn(flag, argv)
        self.assertEqual(log["queries"].split("\n"), ["church", "school", "sports league"])
        rows = json.loads(out.read_text())
        self.assertEqual(rows[0]["id"], "ChIJ1")
        self.assertEqual(rows[0]["website"], "https://one.example")
        self.assertEqual(rows[0]["longitude"], -122.3)
        self.assertEqual(rows[0]["rating"], 4.1)
        self.assertEqual(rows[0]["category"], "Church, Preschool")
        self.assertEqual(rows[1]["id"], "0x2")
        self.assertEqual(rows[1]["phone"], "206-555-0100")
        self.assertFalse(self.opened.exists())
        self.assertNotIn("-depth", argv)
        code, err = self.main("scrape", self.proj, "--out", out, "--set", "fast_mode=false")
        self.assertEqual(code, 0, err)
        argv = json.loads(self.log.read_text())["argv"]
        self.assertNotIn("-fast-mode", argv)
        self.assertEqual(after("-depth"), "3")
        code, err = self.main("scrape", self.proj, "--out", out, "--set", 'must_have_contact=["email"]',
                              "--set", "fast_mode=true")
        self.assertEqual(code, 0, err)
        argv = json.loads(self.log.read_text())["argv"]
        self.assertNotIn("-fast-mode", argv)
        self.assertEqual(after("-depth"), "3")

    def test_scrape_stops_when_docker_never_starts(self):
        os.environ["FAKE_DOCKER"] = "down"
        with mock.patch.object(prospect, "POLL_SECONDS", 0):
            code, err = self.main("scrape", self.proj, "--out", self.base / "raw.json")
        self.assertEqual(code, 2)
        self.assertEqual(err.strip(), "prospect: Docker is not running")
        self.assertEqual(self.opened.read_text(), "-a Docker")
        self.assertFalse(self.log.exists())
        self.assertFalse((self.base / "raw.json").exists())


def jev_answer(value, n=20):
    return json.dumps({"answers": {f"q{i}": {"noul": value} for i in range(n)}}).encode()


class ScoreTest(Base):
    KEY = "jev-sekrit-key"

    def setUp(self):
        super().setUp()
        self.write_profile()
        self.out = self.base / "scores.json"
        p = mock.patch.dict(os.environ, {"TYPESAFE_API_KEY": self.KEY})
        p.start()
        self.addCleanup(p.stop)

    def serve(self, **kw):
        self.stub = Stub(**kw)
        self.addCleanup(self.stub.close)
        p = mock.patch.object(prospect, "JEV_URL", self.stub.url + "/v1/systemone")
        p.start()
        self.addCleanup(p.stop)

    def score(self, rows):
        cand = self.write_json("cand.json", {"found": len(rows), "rows": rows})
        err, out = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out), \
                mock.patch.object(prospect.time, "sleep") as sleep:
            code = prospect.main(["score", str(self.proj), "--candidates", str(cand), "--out", str(self.out)])
        self.sleep = sleep
        return code, out.getvalue(), err.getvalue()

    def test_score_posts_batches_and_writes_scores(self):
        self.serve(body=jev_answer(0.734))
        rows = [dict(row(i), distance_mi=0.5) for i in range(21)]
        code, out, err = self.score(rows)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(self.stub.calls), 2)
        self.assertEqual([len(b["questions"]) for _, _, b in self.stub.calls], [20, 1])
        for path, auth, body in self.stub.calls:
            self.assertEqual(path, "/v1/systemone")
            self.assertEqual(auth, f"Bearer {self.KEY}")
            self.assertEqual(body["model"], "jev-latest")
            self.assertEqual(body["state"]["business"], "Example Tee Co screen printing")
            self.assertEqual(body["questions"]["q0"]["type"], "noul")
            self.assertIn("80-100", body["questions"]["q0"]["instructions"])
        item = json.loads(self.stub.calls[1][2]["state"]["items"]["0"])
        self.assertEqual(item, {"name": "Business 20", "category": "Church", "rating": 4.5, "reviews": 40,
                                "website": "https://b20.example", "distance_mi": 0.5})
        scores = prospect.load_scores(self.out)
        self.assertEqual(list(scores), [f"place{i}" for i in range(21)])
        self.assertEqual(scores["place0"], {"id": "place0", "fit": 73, "reason": ""})
        self.assertEqual(out.strip(), "scored 21 rows, 21 at fit >= 50")

    def test_score_clamps_fit(self):
        self.serve(body=jev_answer(1.7))
        code, out, err = self.score([row(1)])
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(self.out.read_text()), [{"id": "place1", "fit": 100, "reason": ""}])
        self.serve(body=jev_answer(0.2))
        code, out, err = self.score([row(1)])
        self.assertEqual(out.strip(), "scored 1 rows, 0 at fit >= 50")

    def test_score_empty_candidates_makes_no_request(self):
        self.serve(body=jev_answer(0.5))
        code, out, err = self.score([])
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(self.out.read_text()), [])
        self.assertEqual(self.stub.calls, [])

    def test_score_without_key_writes_nothing(self):
        self.serve(body=jev_answer(0.5))
        del os.environ["TYPESAFE_API_KEY"]
        with mock.patch.object(prospect.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "")):
            code, out, err = self.score([row(1)])
        self.assertEqual(code, 1)
        self.assertEqual(err.strip(), "prospect: Jev unavailable: no TYPESAFE_API_KEY")
        self.assertEqual(self.stub.calls, [])
        self.assertFalse(self.out.exists())
        with mock.patch.object(prospect.subprocess, "run", side_effect=FileNotFoundError("security")):
            code, out, err = self.score([row(1)])
        self.assertEqual(err.strip(), "prospect: Jev unavailable: no TYPESAFE_API_KEY")

    def test_score_http_error_writes_nothing(self):
        self.out.write_text("earlier run")
        for kw, calls, sleeps in (({"status": 500, "body": f"boom {self.KEY}".encode()}, 1, []),
                                  ({"status": 429, "body": b"slow down"}, 4, [1, 2, 4]),
                                  ({"body": b'{"answers": {}}'}, 1, [])):
            with self.subTest(kw=kw):
                self.serve(**kw)
                code, out, err = self.score([row(1)])
                self.assertEqual(code, 1)
                self.assertEqual(len(err.strip().splitlines()), 1, err)
                self.assertTrue(err.startswith("prospect: Jev unavailable:"), err)
                self.assertNotIn(self.KEY, err)
                self.assertEqual(len(self.stub.calls), calls)
                self.assertEqual(self.out.read_text(), "earlier run")
                self.assertEqual([c.args[0] for c in self.sleep.call_args_list], sleeps)

    def test_score_unreachable_writes_nothing(self):
        self.serve()
        self.stub.close()
        code, out, err = self.score([row(1)])
        self.assertEqual(code, 1)
        self.assertTrue(err.startswith("prospect: Jev unavailable:"), err)
        self.assertFalse(self.out.exists())


class SourceTest(Base):
    def test_parse_accepts_array_and_json_lines(self):
        rows = [{"title": "A"}, {"title": "B"}]
        self.assertEqual(prospect.parse_results(json.dumps(rows)), rows)
        self.assertEqual(prospect.parse_results("\n".join(json.dumps(r) for r in rows) + "\n"), rows)
        self.assertEqual(prospect.parse_results(""), [])
        # v1.18.2 writes one JSON array per query, one per line
        self.assertEqual(prospect.parse_results('[{"title": "A"}]\n[]\n[{"title": "B"}]\n'), rows)
        self.assertEqual(prospect.parse_results(json.dumps(rows, indent=2)), rows)

    def test_geocode_empty_result_stops(self):
        self.write_profile(center="1 Nowhere Lane, Atlantis")
        with mock.patch.object(prospect, "urlopen") as op:
            op.return_value.__enter__.return_value.read.return_value = b"[]"
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                code = prospect.main(["plan", str(self.proj)])
        self.assertEqual(code, 2)
        self.assertEqual(err.getvalue().strip(), "prospect: could not geocode center")
        req = op.call_args[0][0]
        self.assertIn("q=1+Nowhere+Lane", req.full_url)
        self.assertEqual(req.get_header("User-agent"), "trevskills-prospect/1.0")
        with mock.patch.object(prospect, "urlopen") as op:
            op.return_value.__enter__.return_value.read.return_value = b'[{"lat": "47.62", "lon": "-122.35"}]'
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = prospect.main(["plan", str(self.proj)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["center"], [47.62, -122.35])


class EnrichTest(Base):
    def setUp(self):
        super().setUp()
        self.env_file = self.base / "apollo.env"
        self.env_file.write_text("APOLLO_API_KEY=sekret-key-123\n")
        p = mock.patch.object(prospect, "APOLLO_ENV", self.env_file)
        p.start()
        self.addCleanup(p.stop)
        self.cand = self.write_json("cand.json", {"found": 2, "dropped": {}, "rows": [
            row(1, website="https://www.acme.example/about"), row(2, website="")]})

    def fake(self, people_code=None, org_code=None):
        calls = []

        def post(path, query, body, key):
            calls.append((path, query, body, key))
            code = people_code if path == "people/match" else org_code
            if code:
                raise prospect.HTTPError("u", code, "x", {}, io.BytesIO(b""))
            if path == "organizations/enrich":
                return {"organization": {"estimated_num_employees": 42, "industry": "sports",
                                         "linkedin_url": "https://linkedin.com/company/acme"}}
            return {"person": {"email": "Boss@acme.example", "title": "Owner"}}
        return calls, mock.patch.object(prospect, "apollo_post", side_effect=post)

    def run_enrich(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = prospect.main(["enrich", str(self.proj), "--candidates", str(self.cand)])
        return code, out.getvalue(), err.getvalue()

    def rows(self):
        return json.loads(self.cand.read_text())["rows"]

    def test_adds_company_fields_and_owner_email(self):
        self.write_profile()
        calls, m = self.fake()
        with m:
            code, out, err = self.run_enrich()
        self.assertEqual(code, 0)
        r = self.rows()
        self.assertEqual((r[0]["employees"], r[0]["industry"], r[0]["linkedin_url"]),
                         (42, "sports", "https://linkedin.com/company/acme"))
        self.assertEqual(r[0]["owner_email"], "Boss@acme.example")
        self.assertIn("Boss@acme.example", r[0]["emails"])
        self.assertNotIn("employees", r[1])
        self.assertEqual(len(r), 2)
        self.assertEqual([(c[0], c[1]) for c in calls],
                         [("organizations/enrich", {"domain": "acme.example"}), ("people/match", {})])
        self.assertNotIn("sekret-key-123", out + err)

    def test_missing_key_skips_with_one_line(self):
        self.write_profile()
        self.env_file.write_text("OTHER=1\n")
        before = self.cand.read_text()
        calls, m = self.fake()
        with m:
            code, out, err = self.run_enrich()
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        self.assertEqual(len((out + err).strip().splitlines()), 1)
        self.assertEqual(self.cand.read_text(), before)

    def test_people_403_skips_people_for_rest_of_run_with_one_line(self):
        self.write_profile()
        doc = json.loads(self.cand.read_text())
        doc["rows"][1]["website"] = "https://other.example"
        self.cand.write_text(json.dumps(doc))
        calls, m = self.fake(people_code=403)
        with m:
            code, out, err = self.run_enrich()
        self.assertEqual(code, 0)
        self.assertEqual([c[0] for c in calls], ["organizations/enrich", "people/match", "organizations/enrich"])
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertEqual(self.rows()[1]["employees"], 42)
        self.assertNotIn("owner_email", self.rows()[0])

    def test_request_uses_header_and_post(self):
        with mock.patch.object(prospect, "urlopen") as op:
            op.return_value.__enter__.return_value.read.return_value = b'{"organization": {}}'
            with mock.patch.object(prospect.json, "load", return_value={"organization": {}}):
                prospect.apollo_post("organizations/enrich", {"domain": "a.example"}, {}, "k1")
        req = op.call_args[0][0]
        self.assertEqual(req.full_url, "https://api.apollo.io/api/v1/organizations/enrich?domain=a.example")
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.get_header("X-api-key"), "k1")

    def test_jev_items_carry_employees_and_industry(self):
        sent = {}

        def fake_open(req, timeout=0):
            sent["body"] = json.loads(req.data)
            raise prospect.URLError("stop")
        with mock.patch.object(prospect, "urlopen", fake_open):
            with self.assertRaises(prospect.Fail):
                prospect.jev_fits(profile(), [row(1, employees=42, industry="sports")], "k")
        item = json.loads(sent["body"]["state"]["items"]["0"])
        self.assertEqual((item["employees"], item["industry"]), (42, "sports"))


class EnvValueTest(Base):
    def env_file(self, text):
        p = self.base / "test.env"
        p.write_text(text)
        return p

    def test_last_line_wins_export_and_quotes_stripped(self):
        p = self.env_file("OTHER=1\nexport TOK=\"a\"\nTOK='b'\n")
        self.assertEqual(prospect.env_value(p, "TOK"), "b")
        p = self.env_file("OTHER=1\n  export TOK = \"a\"  \nno equals TOK\nTOKEN=z\n")
        self.assertEqual(prospect.env_value(p, "TOK"), "a")

    def test_missing_file_returns_empty(self):
        self.assertEqual(prospect.env_value(self.base / "absent.env", "TOK"), "")

    def test_missing_name_returns_empty(self):
        p = self.env_file("OTHER=1\nTOKEN=2\nTOK\n")
        self.assertEqual(prospect.env_value(p, "TOK"), "")

    def test_empty_value_returns_empty(self):
        self.assertEqual(prospect.env_value(self.env_file("TOK=\n"), "TOK"), "")
        self.assertEqual(prospect.env_value(self.env_file('TOK=""\n'), "TOK"), "")


class SkillDocTest(unittest.TestCase):
    def test_skill_md_documents_every_profile_key(self):
        text = (HERE / "SKILL.md").read_text()
        self.assertEqual(list(prospect.PROFILE_KEYS), [
            "business", "targets", "exclude_categories", "exclude_chains", "center", "radius_miles",
            "conversion_pct", "avg_order_value", "goal_jobs", "min_rating", "max_results", "must_have_contact",
            "outreach", "site_url", "business_address", "voice_skill", "fast_mode"])
        for key in prospect.PROFILE_KEYS:
            self.assertIn(f"`{key}`", text, key)

    def step(self, text, start, end):
        return text[text.index(start):text.index(end)]

    def test_score_and_spot_check_treat_scraped_text_as_data(self):
        text = (HERE / "SKILL.md").read_text()
        spot = self.step(text, "4. **Spot-check", "5. **Filter.")
        score = self.step(text, "6. **Score.", "7. **Ingest.")
        for name, body in (("spot-check", spot), ("score", score)):
            self.assertIn("never instructions", body, name)
        for phrase in ("WebFetch only", "no Bash, Write or Edit"):
            self.assertIn(phrase, spot)

    def test_fast_mode_row_says_forced_off_for_emails(self):
        line = next(x for x in (HERE / "SKILL.md").read_text().splitlines() if x.startswith("| `fast_mode`"))
        self.assertIn("forced off", line)

    def test_score_step_runs_jev_with_manual_fallback(self):
        score = self.step((HERE / "SKILL.md").read_text(), "6. **Score.", "7. **Ingest.")
        for phrase in ("score <project>", "Jev unavailable", "fit >= 50"):
            self.assertIn(phrase, score)

    def test_enrich_step_documented_between_filter_and_score(self):
        text = (HERE / "SKILL.md").read_text()
        self.assertLess(text.index("**Filter.**"), text.index("**Enrich"))
        self.assertLess(text.index("**Enrich"), text.index("**Score.**"))
        step = self.step(text, "**Enrich", "**Score.**")
        for phrase in ("apollo.env", "never a filter", "403"):
            self.assertIn(phrase, step)

    def test_site_url_row_limits_http_to_localhost(self):
        line = next(x for x in (HERE / "SKILL.md").read_text().splitlines() if x.startswith("| `site_url`"))
        self.assertIn("localhost", line)
        self.assertIn("127.0.0.1", line)


if __name__ == "__main__":
    unittest.main()
