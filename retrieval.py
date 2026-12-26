"""Bounded local retrieval. Scope and projections are trusted server functions."""
import hashlib
import json
import unicodedata


def norm(s):
    return " ".join(unicodedata.normalize("NFKC",s).casefold().split())


def search(rows,request,*,allow,project,fields,facets,orders,limit,capacity=10000):
    """Call with one consistent input snapshot. Output only project(row), never the input record."""
    def check(value):
        if not value:
            raise ValueError("invalid query or retrieval contract")
    check(type(limit) is int and limit>0 and type(capacity) is int and capacity>0)
    check(callable(allow) and callable(project) and fields and orders)
    check(type(request) is dict and request.keys()=={"q","filters","order","page","size","token"})
    q,filters,order,page,size,token=(request[k] for k in ("q","filters","order","page","size","token"))
    check(type(q) is str and len(q)<=80 and not any(unicodedata.category(x)=="Cs" for x in q))
    check(type(filters) is dict and all(k in facets and type(v) is str and v in facets[k] for k,v in filters.items()))
    check(type(order) is str and order in orders and type(page) is int and 1<=page<=capacity+1)
    check(type(size) is int and 1<=size<=limit and type(token) is str and len(token)<=64)
    words=norm(q).split()
    ids=set()
    found=[]
    for i,raw in enumerate(rows):
        if i>=capacity:
            raise OverflowError("use a paged backend")
        if not allow(raw):
            continue
        row=project(raw)
        key=row["id"]
        check(type(key) is str and key and key not in ids)
        ids.add(key)
        if any(row[k]!=v for k,v in filters.items()):
            continue
        text=norm(" ".join(row[k] for k in fields))
        if all(word in text for word in words):
            found.append(row)
    found.sort(key=lambda r:(orders[order](r),r["id"]))
    # The token includes only visible matches and query semantics. It never grants access.
    data=json.dumps([words,filters,order,size,found],ensure_ascii=False,allow_nan=False,
                    sort_keys=True,separators=(",",":")).encode()
    current=hashlib.sha256(data).hexdigest()
    changed=bool(token and current!=token)
    pages=(len(found)+size-1)//size
    actual=1 if changed else min(page,max(pages,1))
    start=(actual-1)*size
    return dict(items=found[start:start+size],total=len(found),pages=pages,page=actual,
                changed=changed,token=current)
