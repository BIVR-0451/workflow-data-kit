"""Run from a checkout. All data is synthetic, all writes are in memory."""
from contextlib import closing
import sqlite3

import bulk
import retrieval
import tabular


def run():
    source = b"key,name,owner,private\n001,Sea birds,a,red\n002,Sea maps,a,blue\n003,Sea glass,b,green\n"
    _, rows = tabular.load(source, "csv")
    user = "a"
    query = dict(q="sea", filters={}, order="title", size=10, page=1, token="")
    found = retrieval.search(
        rows, query, allow=lambda r: r["owner"] == user,
        project=lambda r: dict(id=r["key"], title=r["name"]),
        fields=["title"], facets={}, orders={"title": lambda r: r["title"]}, limit=10)
    assert found["total"] == len(found["items"]) == 2

    with closing(sqlite3.connect(":memory:")) as db:
        bulk.install(db)
        db.execute("CREATE TABLE library(id TEXT PRIMARY KEY, owner TEXT, rev INTEGER, saved INTEGER)")
        db.executemany("INSERT INTO library VALUES(?,?,1,0)", [(r["key"], r["owner"]) for r in rows])
        db.commit()

        def apply(conn, key, version):
            result = conn.execute("UPDATE library SET saved=1, rev=rev+1 WHERE id=? AND owner=? AND rev=?",
                                  (key, user, version))
            if not result.rowcount:
                raise bulk.Conflict()
            if key == "002" and fail_once:
                raise bulk.Temporary()

        with db:
            db.execute("BEGIN IMMEDIATE")
            batch = bulk.preview(db, user, "save", found["items"], "all", [], 10, 0, 900, 2,
                                 lambda row: (1, row["title"], True))

        def confirm(round_number):
            with db:
                db.execute("BEGIN IMMEDIATE")
                result = bulk.execute(db, user, "save", batch["ticket"], round_number, 10, apply)
            return result

        fail_once = True
        first = confirm(0)
        assert [i["status"] for i in first["items"]] == ["done", "retry"]
        assert confirm(0) == first
        fail_once = False
        final = confirm(1)
        assert [i["tries"] for i in final["items"]] == [1, 2]
        assert db.execute("SELECT id,rev,saved FROM library ORDER BY id").fetchall() == [
            ("001", 2, 1), ("002", 2, 1), ("003", 1, 0)]
        result = tabular.dump(found["items"], ["id", "title"], "json")
        assert tabular.load(result, "json")[1] == found["items"]
        return result.decode()


if __name__ == "__main__":
    print(run())
