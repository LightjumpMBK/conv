import csv
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.parse import urlencode

from conventionne.core import conclusion_for, import_csv, normalize, search
from conventionne.importer import PS_RESOURCE_ID, select_ps_resource
from conventionne.server import AppServer

FIELDNAMES = [
    "ps_activite_nom",
    "ps_activite_prenom",
    "coordonnees_ville",
    "coordonnees_code_postal",
    "specialite_libelle",
    "type_ps_code",
    "type_ps_libelle",
    "secteur_conventionnel_code",
    "secteur_conventionnel_libelle",
    "nature_exercice_libelle",
]


def make_row(**overrides):
    row = {
        "ps_activite_nom": "DUPONT",
        "ps_activite_prenom": "JEAN",
        "coordonnees_ville": "PARIS",
        "coordonnees_code_postal": "75001",
        "specialite_libelle": "Médecin généraliste",
        "type_ps_code": "1",
        "type_ps_libelle": "Médecins généralistes et spécialistes",
        "secteur_conventionnel_code": "1",
        "secteur_conventionnel_libelle": "Secteur 1 ou conventionné",
        "nature_exercice_libelle": "Libéral intégral",
    }
    row.update(overrides)
    return row


def write_csv(path, rows, fieldnames=FIELDNAMES):
    with open(path, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames, delimiter=";", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "test.db"
        self.csv_path = Path(self.tempdir.name) / "sample.csv"

    def tearDown(self):
        self.tempdir.cleanup()

    def import_rows(self, rows, **kwargs):
        write_csv(self.csv_path, rows)
        return import_csv(self.db_path, self.csv_path, **kwargs)

    def test_normalize_removes_accents_and_punctuation(self):
        cases = {
            "Émile-Dupont": "EMILE DUPONT",
            "  jean  ": "JEAN",
            "Saint-Étienne": "SAINT ETIENNE",
            "O'Neil": "O NEIL",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(normalize(value), expected)

    def test_import_filters_non_doctors(self):
        count = self.import_rows([
            make_row(),
            make_row(ps_activite_nom="MARTIN", type_ps_code="2", type_ps_libelle="Infirmiers"),
        ])
        self.assertEqual(count, 1)
        self.assertEqual(search(self.db_path, "DUPONT", "JEAN", "PARIS")["status"], "found")
        self.assertEqual(search(self.db_path, "MARTIN", "JEAN", "PARIS")["status"], "not_found")

    def test_search_is_case_and_accent_insensitive(self):
        self.import_rows([make_row(coordonnees_ville="SAINT-ÉTIENNE")])
        result = search(self.db_path, "dupont", "jean", "saint etienne")
        self.assertEqual(result["status"], "found")

    def test_search_returns_single_result(self):
        self.import_rows([make_row()])
        result = search(self.db_path, "DUPONT", "JEAN", "PARIS")
        self.assertEqual(result["status"], "found")
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["results"][0]["conclusion"], "Conventionné — secteur 1")

    def test_search_returns_ambiguous_for_homonyms(self):
        self.import_rows([
            make_row(specialite_libelle="Cardiologue"),
            make_row(specialite_libelle="Dermatologue"),
        ])
        result = search(self.db_path, "DUPONT", "JEAN", "PARIS")
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["count"], 2)

    def test_search_returns_not_found(self):
        self.import_rows([make_row()])
        result = search(self.db_path, "DURAND", "JEAN", "PARIS")
        self.assertEqual(result["status"], "not_found")
        self.assertEqual(result["results"], [])

    def test_missing_sector_is_not_determined(self):
        self.import_rows([make_row(secteur_conventionnel_code="", secteur_conventionnel_libelle="")])
        result = search(self.db_path, "DUPONT", "JEAN", "PARIS")
        self.assertEqual(result["results"][0]["conclusion"], "Non déterminé")

    def test_conclusions_follow_official_labels(self):
        cases = {
            "Secteur 1 ou conventionné": "Conventionné — secteur 1",
            "Secteur 2": "Conventionné — secteur 2",
            "Non conventionné": "Non conventionné",
            "Autre": "Non déterminé",
            "": "Non déterminé",
        }
        for label, expected in cases.items():
            with self.subTest(label=label):
                self.assertEqual(conclusion_for(label), expected)

    def test_import_replaces_previous_data(self):
        self.import_rows([make_row()])
        self.import_rows([make_row(ps_activite_nom="MARTIN")])
        self.assertEqual(search(self.db_path, "DUPONT", "JEAN", "PARIS")["status"], "not_found")
        self.assertEqual(search(self.db_path, "MARTIN", "JEAN", "PARIS")["status"], "found")

    def test_import_rejects_missing_columns(self):
        fieldnames = [name for name in FIELDNAMES if name != "secteur_conventionnel_libelle"]
        write_csv(self.csv_path, [make_row()], fieldnames=fieldnames)
        with self.assertRaises(ValueError):
            import_csv(self.db_path, self.csv_path)

    def test_search_requires_all_fields(self):
        with self.assertRaises(ValueError):
            search(self.db_path, "DUPONT", "JEAN", "")

    def test_source_metadata_is_returned(self):
        self.import_rows([make_row()], source_updated_at="2026-01-01", source_url="https://example.test/data.csv")
        result = search(self.db_path, "DUPONT", "JEAN", "PARIS")
        self.assertEqual(result["source"]["updated_at"], "2026-01-01")
        self.assertEqual(result["source"]["url"], "https://example.test/data.csv")


class ImporterTests(unittest.TestCase):
    def test_selects_resource_by_id(self):
        resource = {"id": PS_RESOURCE_ID, "title": "Professionnels", "type": "main"}
        dataset = {"resources": [{"id": "other"}, resource]}
        self.assertEqual(select_ps_resource(dataset), resource)

    def test_falls_back_to_resource_title(self):
        resource = {"id": "other", "title": "Liste des professionnels de santé (PS)", "type": "main"}
        self.assertEqual(select_ps_resource({"resources": [resource]}), resource)

    def test_raises_when_resource_is_missing(self):
        with self.assertRaises(RuntimeError):
            select_ps_resource({"resources": []})


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "server.db"
        csv_path = Path(self.tempdir.name) / "server.csv"
        write_csv(csv_path, [make_row()])
        import_csv(self.db_path, csv_path)
        self.server = AppServer(("127.0.0.1", 0), self.db_path)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.tempdir.cleanup()

    def request(self, path):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        connection.request("GET", path)
        response = connection.getresponse()
        body = response.read()
        status = response.status
        connection.close()
        return status, body

    def test_index(self):
        status, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("Conventionné ou non", body.decode("utf-8"))

    def test_search_endpoint(self):
        query = urlencode({"nom": "DUPONT", "prenom": "JEAN", "ville": "PARIS"})
        status, body = self.request(f"/api/search?{query}")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "found")

    def test_search_endpoint_validates_input(self):
        status, body = self.request("/api/search?nom=DUPONT")
        self.assertEqual(status, 400)
        self.assertIn("obligatoires", json.loads(body)["error"])

    def test_health_endpoint(self):
        status, body = self.request("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"status": "ok"})

    def test_unknown_route(self):
        status, _ = self.request("/inconnu")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
