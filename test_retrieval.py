"""Scoped retrieval over synthetic reading notes."""
from unittest import TestCase
import retrieval


class Notes(TestCase):
    def setUp(self):
        self.rows=[
            dict(id="d",author=2,title="A walk",tag="book",rank=0,secret="different"),
            dict(id="b",author=1,title="Ａ WALK",tag="book",rank=1,secret="private"),
            dict(id="a",author=1,title="A walk",tag="book",rank=1,secret="private"),
            dict(id="c",author=1,title="山路　Rain",tag="note",rank=2,secret="private")]

    def search(self,capacity=100,**kwargs):
        def safe(r):
            self.assertEqual(r["author"],1)
            return {k:r[k] for k in ("id","title","tag","rank")}
        q=dict(q="",filters={},order="priority",page=1,size=2,token="")
        q.update(kwargs)
        return retrieval.search(self.rows,q,allow=lambda r:r["author"]==1,project=safe,fields=["title","tag"],
                                facets={"tag":["book","note"]},orders={"priority":lambda r:r["rank"]},
                                limit=3,capacity=capacity)

    def test_scope_and_projection(self):
        result=self.search(size=3)
        self.assertEqual(result["total"],3)
        self.assertTrue(all(set(r)=={"title","id","rank","tag"} for r in result["items"]))

    def test_hidden_not_searchable(self):
        self.assertEqual(self.search(q="private")["total"],0)

    def test_hidden_does_not_change_token(self):
        before=self.search()
        self.rows[0]["title"]="Unseen"
        self.assertEqual(self.search(),before)
        self.rows.pop(0)
        self.assertEqual(self.search(),before)

    def test_ties(self):
        a=self.search()
        self.rows.reverse()
        self.assertEqual(self.search(),a)
        self.assertEqual([x["id"] for x in a["items"]],["a","b"])

    def test_width_case_space(self):
        self.assertEqual(self.search(q="  WＡlk  a ")["total"],2)

    def test_words_cross_fields(self):
        self.assertEqual(self.search(q="山路 note")["total"],1)

    def test_literal_not_pattern(self):
        self.assertEqual(self.search(q=".*")["total"],0)

    def test_combined(self):
        self.assertEqual(self.search(q="rain",filters=dict(tag="book"))["total"],0)

    def test_empty(self):
        self.rows=[]
        self.assertEqual([self.search()[k] for k in ("total","page","pages","items")],[0,1,0,[]])

    def test_single(self):
        self.rows=self.rows[1:2]
        self.assertEqual(self.search()["pages"],1)

    def test_partial_last_page(self):
        result=self.search(page=7)
        self.assertEqual(result["page"],2)
        self.assertEqual([r["id"] for r in result["items"]],["c"])

    def test_last_page_exact(self):
        self.assertEqual(self.search(size=3)["pages"],1)

    def test_walk_all(self):
        token=self.search(size=1)["token"]
        keys=[]
        for i in [1,2,3]:
            page=self.search(size=1,page=i,token=token)
            self.assertFalse(page["changed"])
            keys.append(page["items"][0]["id"])
        self.assertEqual(keys,["a","b","c"])

    def test_change_even_outside_page(self):
        token=self.search()["token"]
        self.rows[-1]["title"]="Later"
        result=self.search(page=2,token=token)
        self.assertTrue(result["changed"])
        self.assertEqual(result["page"],1)

    def test_insert(self):
        token=self.search()["token"]
        self.rows.append(dict(self.rows[1],id="new",rank=0))
        result=self.search(page=2,token=token)
        self.assertEqual(result["items"][0]["id"],"new")

    def test_remove(self):
        token=self.search()["token"]
        self.rows.pop()
        self.assertTrue(self.search(page=2,token=token)["changed"])

    def test_duplicate_identity(self):
        self.rows.append(self.rows[2])
        with self.assertRaises(ValueError):
            self.search()

    def test_page_size_boundaries(self):
        for size in (False,0,-1,4,0.5,"2"):
            with self.assertRaises(ValueError):
                self.search(size=size)

    def test_page_boundaries(self):
        for page in [True,0,-1,102,"1"]:
            with self.assertRaises(ValueError):
                self.search(page=page)

    def test_bad_filter(self):
        for filters in [{"tag":"other"},{"private":"x"},{"tag":[]},None]:
            with self.assertRaises(ValueError):
                self.search(filters=filters)

    def test_invalid_args(self):
        for bad in [dict(q="a"*81),dict(q=None),dict(owner="2"),dict(order="score"),dict(token="x"*65)]:
            with self.assertRaises(ValueError):
                self.search(**bad)

    def test_overflow(self):
        with self.assertRaises(OverflowError):
            self.search(capacity=3)
