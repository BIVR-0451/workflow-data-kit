"""Independent book catalogue fixtures. No live files or external services."""
from unittest import TestCase,skipUnless
import importlib.util
import io
import zipfile
import tabular

XLSX=importlib.util.find_spec("openpyxl") and importlib.util.find_spec("defusedxml")


class Table(TestCase):
    def setUp(self):
        self.rows=[{"ref":"001","title":"Rain, 海","hidden":"internal"},{"ref":"002","title":'Say "hi"',"hidden":"x"}]
        self.fields=["ref","title"]

    def roundtrip(self,fmt):
        raw=tabular.dump(self.rows,self.fields,fmt)
        head,rows=tabular.load(raw,fmt)
        self.assertEqual(head,self.fields)
        self.assertEqual(rows,[{"ref":"001","title":"Rain, 海"},{"ref":"002","title":'Say "hi"'}])

    def test_csv(self):
        self.roundtrip("csv")

    def test_json(self):
        self.roundtrip("json")

    @skipUnless(XLSX,"optional spreadsheet dependencies")
    def test_xlsx(self):
        self.roundtrip("xlsx")

    def test_reorder(self):
        self.assertEqual(tabular.project(self.rows,["label","key"],dict(key="ref",label="title"))[0],
                         {"key":"001","label":"Rain, 海"})

    def test_wrong_mapping(self):
        for mapping in ({"ref":"title","title":"title"},{"ref":"ref"},{"title":"title","ref":"missing"}):
            with self.assertRaises(tabular.InvalidTable):
                tabular.project(self.rows,self.fields,mapping)

    def test_duplicate_header(self):
        with self.assertRaises(tabular.InvalidTable):
            tabular.load(b"a,a\n1,2","csv")

    def test_invalid_width(self):
        for raw in [b"a,b\n1",b"a,b\n1,2,3",b"a\n",b""]:
            with self.assertRaises(tabular.InvalidTable):
                tabular.load(raw,"csv")

    def test_corrupt_text(self):
        for raw in [b'\xff',b'a\n"oops',b'a\n\x00']:
            with self.assertRaises(tabular.InvalidTable):
                tabular.load(raw,"csv")

    def test_unknown_type(self):
        with self.assertRaises(tabular.InvalidTable):
            tabular.load(b"abc","pdf")

    def test_input_limits(self):
        for option in [dict(limit=1),dict(max_bytes=3)]:
            with self.assertRaises(tabular.InvalidTable):
                tabular.load(b"a\n1\n2","csv",**option)

    def test_output_limits(self):
        with self.assertRaises(tabular.InvalidTable):
            tabular.dump(self.rows,self.fields,"csv",limit=1)

    def test_strict_json(self):
        for raw in [b'[]',b'{"x":"1"}',b'[{"x":"1","x":"2"}]',b'[{"x":3}]',b'[{"x":"1"},{"y":"2"}]']:
            with self.assertRaises(tabular.InvalidTable):
                tabular.load(raw,"json")

    def test_literal_only(self):
        for value in ["=1","   +1","@sum","－2","\t2","\ufeffa","＝2"]:
            with self.assertRaises(tabular.InvalidTable):
                tabular.dump([{"id":value}],["id"],"csv")

    def test_damaged_workbook(self):
        with self.assertRaises(tabular.InvalidTable):
            tabular.load(b"not a workbook","xlsx")

    @skipUnless(XLSX,"optional spreadsheet dependencies")
    def test_xlsx_rules(self):
        import openpyxl
        for key in ["formula","multiple","hidden","link"]:
            book=openpyxl.Workbook()
            sheet=book.active
            sheet.append(["ref"])
            sheet.append(["note"])
            if key=="formula":
                sheet["A2"]="=1+1"
            if key=="multiple":
                book.create_sheet()
            if key=="hidden":
                sheet.row_dimensions[2].hidden=True
            if key=="link":
                sheet["A2"].hyperlink="https://example.invalid"
            out=io.BytesIO()
            book.save(out)
            with self.assertRaises(tabular.InvalidTable):
                tabular.load(out.getvalue(),"xlsx")

    def test_unexpected_archive(self):
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,"w") as archive:
            archive.writestr("payload.bin",b"")
        with self.assertRaises(tabular.InvalidTable):
            tabular.load(stream.getvalue(),"xlsx")
