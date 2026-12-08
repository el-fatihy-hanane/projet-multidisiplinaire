"""Exécute les notebooks dans l'ordre à la racine du projet."""
import argparse
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient


def execute_in_process(book):
    """Exécuter du Python local avec IPython lorsque les sockets Jupyter sont indisponibles."""
    from IPython.core.interactiveshell import InteractiveShell
    from IPython.utils.capture import capture_output

    shell = InteractiveShell.instance()
    shell.reset(new_session=False)
    for index, cell in enumerate((cell for cell in book.cells if cell.cell_type == "code"), 1):
        with capture_output() as captured:
            result = shell.run_cell(cell.source, store_history=False)
        result.raise_error()
        cell.execution_count = index
        cell.outputs = [
            nbformat.v4.new_output("stream", name=name, text=getattr(captured, name))
            for name in ("stdout", "stderr") if getattr(captured, name)
        ]
        cell.outputs.extend(nbformat.v4.new_output("display_data", data=output.data,
                                                  metadata=output.metadata or {})
                            for output in captured.outputs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true", help="Rejouer Spark et l'entraînement.")
    parser.add_argument("--in-process", action="store_true", help="Utiliser IPython sans sockets.")
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--stop", type=int, default=6)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    os.environ["FASHION_REBUILD"] = str(int(args.rebuild))
    for path in sorted((root / "notebooks").glob("*.ipynb")):
        if not args.start <= int(path.name.split("_")[0]) <= args.stop:
            continue
        print(path.name, flush=True)
        nb = nbformat.read(path, as_version=4)
        if args.in_process:
            execute_in_process(nb)
        else:
            NotebookClient(nb, timeout=3600, kernel_name="python3",
                           resources={"metadata": {"path": str(root)}}).execute()
        nbformat.write(nb, path)


if __name__ == "__main__":
    main()
