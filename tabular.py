"""Small, strict text tables for local data exchange. No implicit column inference."""
import csv
import datetime
import io
import json
import re
import unicodedata
import zipfile


class InvalidTable(ValueError):
    pass


def require(ok):
    if not ok:
        raise InvalidTable("invalid or oversized table")


def text(value):
    require(type(value) is str and len(value)<=512)
    require(not any(unicodedata.category(c) in ("Cc","Cs","Cf") for c in value))
    require(not unicodedata.normalize("NFKC",value).lstrip().startswith(("=","+","-","@")))
    return value


def columns(names):
    require(isinstance(names,(list,tuple)) and 0<len(names)<=24)
    require(all(text(k).strip()==k and k for k in names) and len(set(names))==len(names))
    return list(names)


def unique(pairs):
    result=dict(pairs)
    require(len(pairs)==len(result))
    return result


def workbook(raw,limit):
    # Small, single-sheet XLSX only. Reject active content before opening.
    from defusedxml.ElementTree import fromstring
    import openpyxl
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist()
        require(len(names)==len(set(names))<=80 and sum(e.file_size for e in z.infolist())<=2000000)
        for name in names:
            require(name.endswith((".xml",".rels")) and not name.startswith(("/","xl/externalLinks/")))
            root=fromstring(z.read(name),forbid_dtd=True)
            for tag in root.iter():
                kind=tag.tag.split("}")[-1]
                require(kind not in ("f","definedName","oleObject","hyperlink","mergeCell","externalReference"))
                require(tag.get("TargetMode","").lower()!="external")
                if kind=="row":
                    require(1<=int(tag.get("r","0"))<=limit+1 and tag.get("hidden","0") in ("0","false"))
                if kind=="col":
                    require(tag.get("hidden","0") in ("0","false"))
                if kind=="c":
                    require(re.fullmatch(r"[A-X][1-9][0-9]{0,5}",tag.get("r","")))
    book=openpyxl.load_workbook(io.BytesIO(raw),read_only=True,data_only=False,keep_links=False)
    try:
        require(len(book.sheetnames)==1 and book.active.sheet_state=="visible")
        ws=book.active
        ws.reset_dimensions()
        rows=[]
        for row in ws.iter_rows():
            require(0<len(row)<=24 and len(rows)<=limit)
            values=[]
            for cell in row:
                require(cell.data_type not in ("f","e"))
                v=cell.value
                if type(v) is datetime.datetime and v.time()==datetime.time():
                    v=v.date()
                if type(v) is datetime.time and not (v.second or v.microsecond):
                    v=v.strftime("%H:%M")
                values.append("" if v is None else str(v))
            rows.append(values)
        require(rows)
        for row in rows[1:]:
            row.extend([""]*(len(rows[0])-len(row)))
        return rows
    finally:
        book.close()


def load(raw,fmt,limit=500,max_bytes=262144):
    require(type(raw) is bytes and 0<len(raw)<=max_bytes and type(limit) is int and limit>0)
    try:
        if fmt=="xlsx":
            matrix=workbook(raw,limit)
        elif fmt=="csv":
            matrix=[]
            for line in csv.reader(io.StringIO(raw.decode("utf-8-sig"),newline=""),strict=True):
                require(len(matrix)<=limit and 0<len(line)<=24)
                matrix.append(line)
        elif fmt=="json":
            records=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=unique)
            require(type(records) is list and 0<len(records)<=limit and type(records[0]) is dict)
            head=columns(list(records[0]))
            require(all(type(row) is dict and row.keys()==records[0].keys() for row in records))
            matrix=[head]+[[r[k] for k in head] for r in records]
        else:
            raise InvalidTable("unknown format")
        require(2<=len(matrix)<=limit+1)
        head=columns(matrix[0])
        require(all(len(row)==len(head) for row in matrix[1:]))
        return head,[dict(zip(head,map(text,row))) for row in matrix[1:]]
    except InvalidTable:
        raise
    except ImportError as exc:
        raise InvalidTable("optional XLSX dependencies missing") from exc
    except Exception as exc:
        raise InvalidTable("cannot read table") from exc


def project(records,fields,mapping):
    fields=columns(fields)
    require(type(mapping) is dict and set(mapping)==set(fields))
    sources=columns([mapping[f] for f in fields])
    require(all(all(k in row for k in sources) for row in records))
    return [{f:text(r[mapping[f]]) for f in fields} for r in records]


def dump(records,fields,fmt,limit=500,max_bytes=262144):
    fields=columns(fields)
    require(0<len(records)<=limit)
    safe=project(records,fields,{k:k for k in fields})
    if fmt=="json":
        raw=json.dumps(safe,ensure_ascii=False,indent=2).encode()
    elif fmt=="csv":
        out=io.StringIO(newline="")
        writer=csv.DictWriter(out,fields,quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(safe)
        raw=out.getvalue().encode("utf-8-sig")
    elif fmt=="xlsx":
        import openpyxl
        book=openpyxl.Workbook()
        book.active.append(fields)
        for row in safe:
            book.active.append(list(row.values()))
        book.active.freeze_panes="A2"
        for col in book.active.columns:
            book.active.column_dimensions[col[0].column_letter].width=21
        stream=io.BytesIO()
        book.save(stream)
        raw=stream.getvalue()
    else:
        raise InvalidTable("unknown format")
    require(len(raw)<=max_bytes)
    return raw
