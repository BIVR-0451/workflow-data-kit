"""Local bookmark operations on synthetic records."""
from unittest import TestCase
import sqlite3

import bulk


class Bookmarks(TestCase):
    def setUp(self):
        self.c=sqlite3.connect(":memory:")
        self.addCleanup(self.c.close)
        bulk.install(self.c)
        self.c.execute("CREATE TABLE moves(id PRIMARY KEY)")
        self.c.execute("BEGIN IMMEDIATE")
        self.rows=[dict(id=k,rev=1) for k in "abcd"]

    def preview(self,mode="all",exclude=()):
        return bulk.preview(self.c,"sam","archive",self.rows,mode,list(exclude),4,1,20,2,
                            lambda row:(row["rev"],row["id"],row["id"]!="d"))

    def run_batch(self,batch,apply,g=0,now=3):
        return bulk.execute(self.c,"sam","archive",batch["ticket"],g,now,apply)

    def move(self,c,k,v):
        self.assertEqual(v,1)
        c.execute("INSERT INTO moves VALUES(?)",(k,))

    def saved(self):
        return [r[0] for r in self.c.execute("SELECT id FROM moves ORDER BY id")]

    def test_explicit(self):
        self.assertEqual([r["id"] for r in self.preview("explicit","ca")["items"]],["a","c"])

    def test_all_except(self):
        self.assertEqual([r["id"] for r in self.preview("all","ab")["items"]],["c","d"])

    def test_frozen(self):
        old=self.preview()
        self.rows.append(dict(id="e",rev=1))
        self.run_batch(old,self.move)
        self.assertEqual(self.saved(),["a","b","c"])

    def test_duplicate(self):
        with self.assertRaises(bulk.Invalid):
            self.preview("explicit","aa")

    def test_bad_source(self):
        self.rows*=2
        with self.assertRaises(bulk.Invalid):
            self.preview()

    def test_unknown(self):
        with self.assertRaises(bulk.Invalid):
            self.preview("all","z")

    def test_empty(self):
        for mode,ids in [("explicit",""),("all","abcd")]:
            with self.assertRaises(bulk.Invalid):
                self.preview(mode,ids)

    def test_invalid_mode(self):
        with self.assertRaises(bulk.Invalid):
            self.preview("unlimited")

    def test_capacity(self):
        with self.assertRaises(bulk.Invalid):
            bulk.select(self.rows,"all",[],3)

    def test_preview_only(self):
        self.preview()
        self.assertEqual(self.saved(),[])
        self.assertEqual(bulk.read(self.c,"sam","archive",None),(None,0))

    def test_bound(self):
        ticket=self.preview()["ticket"]
        for actor,action in (("other","archive"),("sam","remove")):
            with self.assertRaises(PermissionError):
                bulk.read(self.c,actor,action,ticket)

    def test_expiry(self):
        with self.assertRaises(bulk.Invalid):
            self.run_batch(self.preview(),self.move,now=21)

    def test_no_allowed_items(self):
        with self.assertRaises(bulk.Invalid):
            self.run_batch(self.preview("explicit","d"),self.move)

    def test_attempt(self):
        for invalid in [True,-1,None,1,0.0]:
            with self.assertRaises(bulk.Invalid):
                self.run_batch(self.preview(),self.move,g=invalid)

    def test_replay(self):
        p=self.preview()
        first=self.run_batch(p,self.move)
        self.assertEqual(self.run_batch(p,self.move,now=999),first)

    def test_status(self):
        def apply(c,k,v):
            self.move(c,k,v)
            if k=="b":
                raise PermissionError()
            if k=="c":
                raise bulk.Conflict()
        result=self.run_batch(self.preview(),apply)
        self.assertEqual(self.saved(),["a"])
        self.assertEqual([r["status"] for r in result["items"]],["done","forbidden","changed","blocked"])
        with self.assertRaises(bulk.Invalid):
            self.run_batch(result,self.move,1)

    def test_partial(self):
        def apply(c,k,v):
            self.move(c,k,v)
            if k=="a":
                raise bulk.Temporary()
        result=self.run_batch(self.preview(),apply)
        self.assertEqual(self.saved(),["b","c"])
        final=self.run_batch(result,self.move,1)
        self.assertEqual(self.saved(),["a","b","c"])
        self.assertEqual([r["tries"] for r in final["items"]],[2,1,1,0])

    def test_recent_by_execution(self):
        older=self.preview("explicit","a")
        newer=self.preview("explicit","b")
        self.run_batch(newer,self.move)
        result=self.run_batch(older,self.move)
        self.assertEqual(bulk.read(self.c,"sam","archive",None)[0],result)

    def test_limit(self):
        def fail(*args):
            raise bulk.Temporary()
        first=self.run_batch(self.preview(),fail)
        second=self.run_batch(first,fail,1)
        self.assertEqual(second["items"][0]["status"],"failed")
        with self.assertRaises(bulk.Invalid):
            self.run_batch(second,self.move,2)

    def test_transaction(self):
        p=self.preview()
        self.c.commit()
        with self.assertRaises(bulk.Invalid):
            self.run_batch(p,self.move)

    def test_crash(self):
        def crash(c,k,v):
            self.move(c,k,v)
            if k=="b":
                raise RuntimeError()
        p=self.preview()
        self.c.commit()
        with self.assertRaises(RuntimeError),self.c:
            self.c.execute("BEGIN IMMEDIATE")
            self.run_batch(p,crash)
        self.assertEqual(self.saved(),[])
        self.assertEqual(bulk.read(self.c,"sam","archive",p["ticket"])[0],p)
