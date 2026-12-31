import csv
import sqlite3
import unicodedata
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

REQUIRED_COLUMNS = {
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
}


def normalize(value):
    if value is None:
        return ""
    decomposed = unicodedata.normalize("NFKD", str(value))
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    alphanumeric = "".join(char if char.isalnum() else " " for char in without_accents)
    return " ".join(alphanumeric.upper().split())


def conclusion_for(sector_label):
    label = (sector_label or "").strip().lower()
    if "secteur 1" in label:
        return "Conventionné — secteur 1"
    if "secteur 2" in label:
        return "Conventionné — secteur 2"
    if "non convention" in label:
        return "Non conventionné"
    return "Non déterminé"


def connect(db_path):
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


def init_db(db_path):
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(db_path)) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS professionals (
                id INTEGER PRIMARY KEY,
                nom TEXT NOT NULL,
                prenom TEXT NOT NULL,
                ville TEXT NOT NULL,
                code_postal TEXT NOT NULL DEFAULT '',
                specialite TEXT NOT NULL DEFAULT '',
                secteur_code TEXT NOT NULL DEFAULT '',
                secteur_libelle TEXT NOT NULL DEFAULT '',
                nature_exercice TEXT NOT NULL DEFAULT '',
                nom_norm TEXT NOT NULL,
                prenom_norm TEXT NOT NULL,
                ville_norm TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_professionals_search
                ON professionals(nom_norm, prenom_norm, ville_norm);
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        connection.commit()


def is_doctor(row):
    type_code = (row.get("type_ps_code") or "").strip()
    type_label = (row.get("type_ps_libelle") or "").lower()
    return type_code in {"1", "01"} or "médecin" in type_label


def import_csv(db_path, csv_path, source_url="", source_updated_at=""):
    init_db(db_path)
    with open(csv_path, encoding="utf-8-sig", newline="") as source:
        sample = source.read(4096)
        source.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=";,")
            reader = csv.DictReader(source, dialect=dialect)
        except csv.Error:
            reader = csv.DictReader(source, delimiter=";")
        missing = REQUIRED_COLUMNS.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Colonnes manquantes : {', '.join(sorted(missing))}")
        with closing(connect(db_path)) as connection:
            with connection:
                connection.execute("DELETE FROM professionals")
                count = 0
                for row in reader:
                    if not is_doctor(row):
                        continue
                    nom = (row.get("ps_activite_nom") or "").strip()
                    prenom = (row.get("ps_activite_prenom") or "").strip()
                    ville = (row.get("coordonnees_ville") or "").strip()
                    if not nom or not prenom or not ville:
                        continue
                    connection.execute(
                        """
                        INSERT INTO professionals (
                            nom, prenom, ville, code_postal, specialite,
                            secteur_code, secteur_libelle, nature_exercice,
                            nom_norm, prenom_norm, ville_norm
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            nom,
                            prenom,
                            ville,
                            (row.get("coordonnees_code_postal") or "").strip(),
                            (row.get("specialite_libelle") or "").strip(),
                            (row.get("secteur_conventionnel_code") or "").strip(),
                            (row.get("secteur_conventionnel_libelle") or "").strip(),
                            (row.get("nature_exercice_libelle") or "").strip(),
                            normalize(nom),
                            normalize(prenom),
                            normalize(ville),
                        ),
                    )
                    count += 1
                metadata = {
                    "source_url": source_url or "",
                    "source_updated_at": source_updated_at or "",
                    "imported_at": datetime.now(timezone.utc).isoformat(),
                    "row_count": str(count),
                }
                connection.executemany(
                    "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
                    list(metadata.items()),
                )
    return count


def row_to_result(row):
    sector_label = row["secteur_libelle"]
    return {
        "nom": row["nom"],
        "prenom": row["prenom"],
        "ville": row["ville"],
        "code_postal": row["code_postal"],
        "specialite": row["specialite"],
        "secteur_code": row["secteur_code"],
        "secteur_libelle": sector_label,
        "conclusion": conclusion_for(sector_label),
        "nature_exercice": row["nature_exercice"],
    }


def search(db_path, nom, prenom, ville):
    nom_norm = normalize(nom)
    prenom_norm = normalize(prenom)
    ville_norm = normalize(ville)
    if not nom_norm or not prenom_norm or not ville_norm:
        raise ValueError("Le nom, le prénom et la ville sont obligatoires.")
    init_db(db_path)
    with closing(connect(db_path)) as connection:
        rows = connection.execute(
            """
            SELECT * FROM professionals
            WHERE nom_norm = ? AND prenom_norm = ? AND ville_norm = ?
            ORDER BY nom, prenom, code_postal, id
            """,
            (nom_norm, prenom_norm, ville_norm),
        ).fetchall()
        metadata = {
            row["key"]: row["value"]
            for row in connection.execute("SELECT key, value FROM metadata")
        }
    results = [row_to_result(row) for row in rows]
    if not results:
        status = "not_found"
    elif len(results) == 1:
        status = "found"
    else:
        status = "ambiguous"
    return {
        "status": status,
        "query": {"nom": nom, "prenom": prenom, "ville": ville},
        "count": len(results),
        "results": results,
        "source": {
            "url": metadata.get("source_url", ""),
            "updated_at": metadata.get("source_updated_at", ""),
            "imported_at": metadata.get("imported_at", ""),
        },
    }
