from pathlib import Path
import tempfile
import unittest
import zipfile

import nbformat
import numpy as np
import pandas as pd

from fashion.data import FILES, extract
from fashion.features import Catalog, make_snapshot, targets
from fashion.knowledge import memberships, ontology, score


class PipelineTests(unittest.TestCase):
    def test_zip_prefix_and_identifier_integrity(self):
        with tempfile.TemporaryDirectory() as root:
            archive = Path(root) / "input.zip"
            with zipfile.ZipFile(archive, "w") as zipped:
                for name in FILES:
                    zipped.writestr(f"Nested/data/{name}", "article_id\n0123\n")
            output = extract(archive, Path(root) / "extracted")
            self.assertEqual(tuple(output), FILES)
            self.assertEqual(output["articles.csv"].read_text(), "article_id\n0123\n")

    def test_snapshot_never_reads_future(self):
        data = pd.DataFrame({"customer_id": ["profile"]*3, "article_id": ["001", "002", "003"],
                             "quantity": [1, 2, 3], "day": [11, 12, 13]})
        history, stats = make_snapshot(data, 12)
        self.assertEqual(history.counts["profile"], 3)
        self.assertNotIn("003", stats["pop_order"])
        self.assertEqual(targets(data, 13, 13)["profile"], {"003"})

    def test_fuzzy_explanation_has_the_same_attributes_as_article(self):
        part = memberships(.75)
        self.assertAlmostEqual(sum(part.values()), 1.0)
        self.assertGreater(part["moyen"], 0)
        self.assertGreater(part["élevé"], 0)
        article = {"article_id": "001", "name": "Top", "type": "Top", "group": "Garment",
                   "pattern": "Solid", "department": "Essentials", "colour": "Black"}
        value, reasons = score(article, {}, {"colour": ["Black"]})
        self.assertGreater(value, 0)
        self.assertEqual(reasons[0]["attribute"], "colour")
        self.assertEqual(reasons[0]["value"], "Black")
        self.assertTrue(ontology().query("SELECT ?s WHERE {?s a <http://www.w3.org/2002/07/owl#Ontology>}"))

    def test_unknown_article_keeps_catalog_attributes(self):
        item = {"article_id": "001", "name": "Top", "type": "Top", "group": "Garment",
                "pattern": "Solid", "department": "Essentials", "colour": "Black"}
        catalog = Catalog([item], {"pop3": {}, "pop7": {}, "pop_order": [], "peers": {}})
        arrays = catalog.arrays(["001"], {"history": [], "seen": [], "count": 0,
                                       "affinities": {}, "days_since": 30}, 0)
        self.assertEqual(arrays["iid"][0], 0)
        self.assertTrue(np.all(arrays["cat"][0] > 0))

    def test_notebooks_are_valid_and_explain_each_stage(self):
        paths = sorted(Path("notebooks").glob("*.ipynb"))
        self.assertGreaterEqual(len(paths), 6)
        for path in paths:
            book = nbformat.read(path, as_version=4)
            nbformat.validate(book)
            self.assertGreaterEqual(sum(cell.cell_type == "markdown" for cell in book.cells), 3)
            self.assertGreaterEqual(sum(cell.cell_type == "code" for cell in book.cells), 3)


if __name__ == "__main__":
    unittest.main()
