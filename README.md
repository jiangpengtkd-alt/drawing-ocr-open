# ViewAro Drawing Inspector Open

A standalone Python workbench for extracting candidate inspection dimensions from PDF and image drawings. Upload a drawing, review the OCR items and crops, correct and confirm a result, then export an Excel inspection sheet.

## Run locally

Use Python 3.11. In a fresh virtual environment run:

```sh
python -m pip install -r requirements-ocr.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Open http://127.0.0.1:8010. Upload `examples/DEMO001.png` (a synthetic drawing), click an inspection item, review its crop and limits, save corrections, then export Excel. Only use the workbench on a trusted machine; this demo is not configured for public hosting. Data and corrections are stored in the local `storage/` directory, which must not be committed.

OCR produces candidates, not verified measurements. Check the original drawing and tolerances manually; recognition varies with layout and image quality. No customer drawings, labels, correction datasets or runtime data are distributed.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest
```

## Changelog

- 2026-12-14: First public release. Run the local OCR workbench with a synthetic drawing, review the detected dimensions, and export an inspection sheet.

## License

The original code, tests and documentation in this repository are under the [MIT License](LICENSE). The synthetic drawing in `examples/DEMO001.png` is available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); attribute it to ViewAro Drawing Inspector Open and indicate changes. Third-party packages and any model files they provide are not bundled here and keep their own licenses. No trademark rights are granted.
