# Security

## Reporting a vulnerability

Please do not open a public issue for a security problem. Use GitHub's
[private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
on this repository, or write to aestheticstoolbox@gmail.com. Describe what you
found, how to reproduce it and which version is affected.

## What the toolbox does with your data

- **Local installation:** images are read and processed on your computer. The
  browser is only the user interface; nothing is uploaded.
- **Streamlit Community Cloud version:** images are uploaded to and processed
  on Streamlit's servers. Do not use it for images you are not allowed to
  share.
- The toolbox makes no network requests of its own and collects no telemetry.
  Streamlit's own usage statistics can be switched off with
  `browser.gatherUsageStats = false` in `.streamlit/config.toml`.

## Safeguards in the code

| Risk | Safeguard |
|---|---|
| Malicious model file | The CNN weights are a plain `.npz` archive, loaded with `allow_pickle=False` and verified against a SHA-256 digest (`AT/weights.py`). |
| Decompression bombs | Images above a pixel limit are rejected before they are decoded, in the QIP Machine, the preprocessing page and on the command line. Default: 200 million pixels; change it with the environment variable `AT_MAX_IMAGE_PIXELS` (`0` disables the limit). The limit protects against crafted files, not against running out of memory: several QIPs need a few dozen bytes per pixel. |
| Unexpected file formats | Only JPEG, PNG, TIFF, BMP and WebP are decoded, whatever a file is called. Pillow picks the decoder from the content and would otherwise also open EPS (via Ghostscript), PSD, FITS, WMF and some 35 further formats. |
| Memory exhaustion through parameters | The PHOG resize target is bounded by the pixel limit; bin and partition counts have upper bounds. |
| Unsafe names in downloads | Names of uploaded files are reduced to a plain file name before they become zip entries. |
| Script injection through file names | File names are only ever shown as plain text, never inserted into HTML. |
| Vulnerable dependencies | Dependabot and a weekly `pip-audit` run (`.github/workflows/security.yml`). |

## Memory: what a public instance has to budget

Computing all QIPs needs about **125 MB of memory per megapixel** (measured:
3 MP 0.5 GB, 12 MP 1.7 GB, 24 MP 3.2 GB). The default pixel limit of 200
million pixels guards against crafted files, not against this: an ordinary
12-megapixel photo already exceeds what a small cloud instance has. For a
hosted instance set `AT_MAX_IMAGE_PIXELS` to the memory you can spare divided
by 125 MB (for 1 GB: `8000000`), and cap `server.maxUploadSize`.

## Known issue: formulas in file names (CSV injection)

File names are written to the result file unchanged. A file called
`=HYPERLINK(...)` or `@SUM(...)` is interpreted as a formula when the CSV is
opened in Excel or LibreOffice. This matters when you process images whose
names you did not choose (downloaded datasets). The toolbox does not alter
such names, because the `img_file` column is what results are matched on;
whether to prefix them (the usual countermeasure) is a decision for the
maintainers. Until then: do not confirm any "enable content" or "update
links" prompt for a result file, or import the file as text.

## Known issue: the pinned Streamlit version holds back Pillow

`requirements.txt` pins `streamlit==1.51.0`, which requires Pillow below 13.
`pip-audit` reports 23 advisories for Pillow 12.3.0 (all fixed in 13.0.0)
and for the pyarrow version that this Streamlit release pulls in, so the
"Security" workflow currently fails. Pillow decodes every uploaded image, so
this matters most for a publicly hosted instance.

The fix is to raise the Streamlit pin: the test suite's page tests pass with
Streamlit 1.68.0 and Pillow 13.0.0. It is not done here because Pillow 13
resizes some images slightly differently, which shifts the properties that
resize with Pillow. On one of the five test images the edge-orientation
entropies change by about 1 %. That is a change of results and therefore a
decision for the maintainers (see `tests/README.md`).

## Running the app for others

If you host the app yourself for a group, put it behind a reverse proxy with
TLS and authentication, keep Streamlit's XSRF protection and CORS settings at
their defaults, set `AT_MAX_IMAGE_PIXELS` to what the machine's memory can
take (for example `50000000`), and cap upload sizes with
`server.maxUploadSize` in `.streamlit/config.toml`.
