"""Create a source-only Colab upload bundle; excludes credentials and user data."""
import zipfile
from pathlib import Path


def main():
    backend = Path(__file__).resolve().parents[1]
    output = backend / "artifacts" / "moodmentor-colab-source.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        sources = list((backend / "app").rglob("*.py")) + list((backend / "ml").rglob("*.py"))
        sources += list(backend.glob("requirements*.txt"))
        for path in sorted(sources):
            archive.write(path, "backend/" + path.relative_to(backend).as_posix())
    print(output)


if __name__ == "__main__":
    main()
