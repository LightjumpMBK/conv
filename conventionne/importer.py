import json
import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen

from .core import import_csv

DATASET_URL = "https://www.data.gouv.fr/api/1/datasets/annuaire-sante-ameli/"
PS_RESOURCE_ID = "432983b9-2e6f-473a-b35a-20403c300a5f"


def select_ps_resource(dataset):
    resources = dataset.get("resources", [])
    for resource in resources:
        if resource.get("id") == PS_RESOURCE_ID:
            return resource
    for resource in resources:
        title = (resource.get("title") or "").lower()
        if resource.get("type") == "main" and "professionnels de santé" in title:
            return resource
    raise RuntimeError("Le fichier des professionnels de santé Ameli est introuvable.")


def get_latest_resource():
    with urlopen(DATASET_URL, timeout=30) as response:
        dataset = json.load(response)
    return select_ps_resource(dataset)


def import_latest(db_path):
    resource = get_latest_resource()
    with tempfile.TemporaryDirectory() as directory:
        csv_path = Path(directory) / "liste-ps.csv"
        with urlopen(resource["url"], timeout=120) as response, csv_path.open("wb") as target:
            shutil.copyfileobj(response, target)
        return import_csv(
            db_path,
            csv_path,
            source_url=resource.get("url", ""),
            source_updated_at=resource.get("last_modified") or "",
        )
