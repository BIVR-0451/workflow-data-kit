"""Bounded batches in one SQLite write transaction. No external side effects."""
import json
import secrets


class Invalid(Exception):
    """Malformed or stale selection."""


class Conflict(Exception):
    """A permanent item conflict. A new review is required."""


class Temporary(Exception):
    """Known local, reversible failure."""


def need(ok):
    if not ok:
        raise Invalid()


def install(c):
    c.execute("""CREATE TABLE IF NOT EXISTS batches(
        ticket TEXT PRIMARY KEY, actor TEXT NOT NULL, operation TEXT NOT NULL,
        expires INTEGER NOT NULL, generation INTEGER NOT NULL, payload TEXT NOT NULL, completed INTEGER NOT NULL)""")


def select(rows, mode, ids, limit):
    """Rows are the complete, ordered, authorized match set, never a partial page."""
    need(mode in ("explicit","all") and type(ids) is list and type(limit) is int and limit>0)
    need(all(type(k) is str and k for k in ids))
    keys=set(ids)
    need(len(keys)==len(ids))
    available={r["id"] for r in rows}
    need(len(available)==len(rows) and keys<=available)
    chosen=[r for r in rows if (r["id"] in keys)==(mode=="explicit")]
    need(0<len(chosen)<=limit)
    return chosen


def preview(c,actor,operation,rows,mode,ids,limit,now,ttl,attempts,inspect):
    need(c.in_transaction and type(ttl) is int and ttl>0 and type(attempts) is int and attempts>0)
    items=[]
    for row in select(rows,mode,ids,limit):
        version,label,allowed=inspect(row)
        need(type(allowed) is bool and type(label) is str and version is not None)
        items.append(dict(id=row["id"],label=label,version=version,tries=0,
                          status="ready" if allowed else "blocked"))
    ticket=secrets.token_hex(16)
    payload=dict(ticket=ticket,mode=mode,items=items,generation=0,attempts=attempts)
    c.execute("DELETE FROM batches WHERE generation=0 AND expires<=?",(now,))
    c.execute("INSERT INTO batches VALUES(?,?,?,?,?,?,0)",
              (ticket,actor,operation,now+ttl,0,json.dumps(payload)))
    return payload


def read(c,actor,operation,ticket):
    if ticket is None:
        row=c.execute("""SELECT payload,expires FROM batches WHERE actor=? AND operation=?
                         AND generation>0 ORDER BY completed DESC LIMIT 1""",(actor,operation)).fetchone()
        if not row:
            return None,0
    else:
        need(type(ticket) is str and len(ticket)==32)
        row=c.execute("SELECT payload,expires FROM batches WHERE actor=? AND operation=? AND ticket=?",
                      (actor,operation,ticket)).fetchone()
        if not row:
            raise PermissionError()
    return json.loads(row[0]),row[1]


def execute(c,actor,operation,ticket,generation,now,apply):
    """Caller owns BEGIN IMMEDIATE, permission checks, outer rollback and commit.
    apply must compare the version and reauthorize before writing on this connection.
    """
    need(c.in_transaction and ticket is not None and type(generation) is int and generation>=0)
    batch,expires=read(c,actor,operation,ticket)
    if generation<batch["generation"]:
        return batch
    need(generation==batch["generation"] and now<expires)
    targets=[i for i in batch["items"] if i["status"]==("retry" if generation else "ready")]
    need(targets)
    for item in targets:
        item["tries"]+=1
        c.execute("SAVEPOINT bulk_item")
        try:
            apply(c,item["id"],item["version"])
        except (Conflict,Temporary,PermissionError) as err:
            c.execute("ROLLBACK TO bulk_item")
            if isinstance(err,Temporary):
                item["status"]="retry" if item["tries"]<batch["attempts"] else "failed"
            else:
                item["status"]="forbidden" if isinstance(err,PermissionError) else "changed"
        else:
            item["status"]="done"
        c.execute("RELEASE bulk_item")
    batch["generation"]+=1
    cur=c.execute("""UPDATE batches SET generation=?,payload=?,
                    completed=(SELECT max(completed)+1 FROM batches) WHERE ticket=? AND generation=?""",
                  (batch["generation"],json.dumps(batch),ticket,generation))
    need(cur.rowcount==1)
    return batch
