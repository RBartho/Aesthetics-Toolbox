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
| Decompression bombs | Images above a pixel limit are rejected. Default: 500 million pixels; change it with the environment variable `AT_MAX_IMAGE_PIXELS` (`0` disables the limit). |
| Script injection through file names | File names are only ever shown as plain text, never inserted into HTML. |
| Vulnerable dependencies | Dependabot and a weekly `pip-audit` run (`.github/workflows/security.yml`). |

## Running the app for others

If you host the app yourself for a group, put it behind a reverse proxy with
TLS and authentication, keep Streamlit's XSRF protection and CORS settings at
their defaults, and consider `server.maxUploadSize` in `.streamlit/config.toml`
to cap upload sizes.
