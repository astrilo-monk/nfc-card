import csv
import io

CSV = """Review ID,Stars,Comment,Reviewer,Date,Owner Reply
g1,5,Great service and friendly staff,Asha,2025-03-01,Thank you!
g2,FOUR,Good but a little expensive,Ravi,15/03/2025,
g3,1,=HYPERLINK("http://evil"),Mallory,2025-03-20T10:00:00Z,
g4,9,bad rating,X,2025-03-02,
g5,3,bad date,Y,not-a-date,
"""


def _import(c, biz, data: str):
    return c.post(f"/api/v1/businesses/{biz['id']}/reviews/import", files={"file": ("reviews.csv", data.encode(), "text/csv")})


def test_csv_import_parses_aliases_dates_and_reports_errors(owner):
    c, biz, _ = owner
    r = _import(c, biz, CSV)
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["created"], body["error_count"]) == (3, 2)
    assert "Row 5" in body["errors"][0] and "Row 6" in body["errors"][1]

    reviews = c.get(f"/api/v1/businesses/{biz['id']}/reviews?sort=oldest").json()["items"]
    assert [x["rating"] for x in reviews] == [5, 4, 1]
    assert reviews[1]["review_created_at"].startswith("2025-03-15")  # dd/mm/yyyy (Indian format)
    assert reviews[0]["owner_reply_text"] == "Thank you!"
    assert all(x["source"] == "csv" for x in reviews)


def test_reimport_does_not_duplicate(owner):
    c, biz, _ = owner
    _import(c, biz, CSV)
    second = _import(c, biz, CSV).json()
    assert (second["created"], second["unchanged"]) == (0, 3)
    # Rows without an id are de-duplicated by content hash.
    no_ids = "rating,text,date\n5,nice,2025-01-01\n"
    assert _import(c, biz, no_ids).json()["created"] == 1
    assert _import(c, biz, no_ids).json()["created"] == 0
    assert c.get(f"/api/v1/businesses/{biz['id']}/reviews").json()["total"] == 4


def test_import_rejects_bad_files(owner):
    c, biz, _ = owner
    assert _import(c, biz, "foo,bar\n1,2\n").status_code == 400
    r = c.post(f"/api/v1/businesses/{biz['id']}/reviews/import", files={"file": ("x.csv", b"\xff\xfe\x00bad", "text/csv")})
    assert r.status_code == 400


def test_filters_search_and_pagination(owner):
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}/reviews"
    c.post(f"/api/v1/businesses/{biz['id']}/reviews/sample")
    total = c.get(B).json()["total"]
    page2 = c.get(f"{B}?page=2&page_size=10").json()
    assert page2["total"] == total and len(page2["items"]) == 10
    assert all(x["rating"] in (1, 2) for x in c.get(f"{B}?rating=1&rating=2").json()["items"])
    assert all(x["sentiment"] == "negative" for x in c.get(f"{B}?sentiment=negative").json()["items"])
    hits = c.get(f"{B}?q=paneer").json()["items"]
    assert hits and all("paneer" in x["text"].lower() for x in hits)
    assert c.get(f"{B}?q=100%25").json()["total"] == 0  # LIKE wildcards are literal
    staff = c.get(f"{B}?theme=staff").json()["items"]
    assert staff and all(any(t["theme"] == "staff" for t in x["themes"]) for x in staff)
    unanswered = c.get(f"{B}?responded=false").json()["items"]
    assert all(x["owner_reply_text"] is None for x in unanswered)
    assert c.get(f"{B}?page_size=500").status_code == 422


def test_csv_export_escapes_formulas_and_supports_unicode(owner):
    c, biz, _ = owner
    _import(c, biz, CSV + "g6,4,दुकान अच्छी है,Neha,2025-03-05,\n")
    r = c.get(f"/api/v1/businesses/{biz['id']}/reviews/export.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert len(rows) == 4
    texts = {row["text"] for row in rows}
    assert "'=HYPERLINK(\"http://evil\")" in texts
    assert "दुकान अच्छी है" in texts


def test_sample_data_is_labelled_and_removable(owner):
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    c.post(f"{B}/reviews/sample")
    ov = c.get(f"{B}/analytics/overview").json()
    assert ov["has_sample_data"] and set(ov["sources"]) == {"sample"}
    assert c.delete(f"{B}/reviews/sample").status_code == 204
    assert c.get(f"{B}/reviews").json()["total"] == 0
