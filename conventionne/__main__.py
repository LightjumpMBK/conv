import argparse
import json

from .core import import_csv, search
from .importer import import_latest
from .server import run_server


def main():
    parser = argparse.ArgumentParser(prog="conventionne")
    subparsers = parser.add_subparsers(dest="command", required=True)

    import_parser = subparsers.add_parser("import")
    import_parser.add_argument("--db", default="conventionne.db")
    import_parser.add_argument("--csv")

    serve_parser = subparsers.add_parser("serve")
    serve_parser.add_argument("--db", default="conventionne.db")
    serve_parser.add_argument("--port", type=int, default=8000)

    search_parser = subparsers.add_parser("search")
    search_parser.add_argument("--db", default="conventionne.db")
    search_parser.add_argument("--nom", required=True)
    search_parser.add_argument("--prenom", required=True)
    search_parser.add_argument("--ville", required=True)

    args = parser.parse_args()
    if args.command == "import":
        if args.csv:
            count = import_csv(args.db, args.csv)
        else:
            count = import_latest(args.db)
        print(f"{count} médecins importés.")
    elif args.command == "serve":
        run_server(args.db, args.port)
    elif args.command == "search":
        result = search(args.db, args.nom, args.prenom, args.ville)
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
