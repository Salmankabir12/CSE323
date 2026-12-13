"""Child-process entry point. Stdout is a JSON-lines progress channel."""
import json
from pathlib import Path
import sys
from PIL import Image, ImageOps

EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}


def emit(kind, **values):
    print(json.dumps({'type': kind, **values}), flush=True)


def convert(source, output):
    files = sorted(path for path in source.iterdir() if path.is_file() and path.suffix.lower() in EXTENSIONS)
    if not files:
        raise ValueError('No supported images in the source folder')
    # A new attempt owns its own directory and cannot overwrite another job.
    output.mkdir(parents=True, exist_ok=False)
    emit('progress', done=0, total=len(files))
    for index, path in enumerate(files, 1):
        destination = output / (path.name + '.png')
        temporary = destination.with_suffix('.partial')
        try:
            with Image.open(path) as original:
                image = ImageOps.exif_transpose(original)
                image.thumbnail((320, 320), Image.Resampling.LANCZOS)
                image.convert('RGB').save(temporary, format='PNG')
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
        emit('progress', done=index, total=len(files))
    emit('complete', total=len(files))


def main():
    try:
        convert(Path(sys.argv[1]), Path(sys.argv[2]))
    except Exception as error:
        emit('error', message=str(error))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
