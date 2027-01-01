# Third-party notices

OfferLens uses the `sentence-transformers/all-MiniLM-L6-v2` model from Sentence Transformers. Its [model card at revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/blob/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/README.md) declares Apache-2.0. The unmodified ONNX graph, tokenizer and pooling configuration are provisioned from that revision with SHA-256 checks. The accompanying [Apache License 2.0](Apache-2.0.txt) is included in the repository and API image. The project-trained classifier weights are separate artifacts.

The table records licenses reported by installed direct Python packages in the release preparation environment. The dependency constraints may resolve newer versions in a future build; generate and inspect an SBOM for the actual Linux image before publication. Transitive packages and bundled native libraries, especially PDFium and Tesseract, retain their upstream notices and licenses.

| Python package | Observed version | Reported license |
| --- | --- | --- |
| FastAPI | 0.170.4 | MIT |
| Pydantic / pydantic-settings | 2.14.4 / 2.16.4 | MIT |
| pypdf | 7.4.2 | BSD-3-Clause |
| pypdfium2 | 5.16.1 | BSD-3-Clause, Apache-2.0 and dependency licenses |
| Pillow | 13.0.0 | MIT-CMU |
| pytesseract / python-multipart | 0.3.13 / 0.0.37 | Apache-2.0 |
| Starlette / Uvicorn | 1.11.2 / 0.58.0 | BSD-3-Clause |
| scikit-learn | 1.10.0 | BSD-3-Clause |
| ONNX Runtime | 1.32.0 | MIT |
| tokenizers | 0.23.3 | Apache-2.0 |
| dnspython | 2.9.2 | ISC |
| httpx / idna / tldextract | 0.29.0 / 3.22 / 5.4.0 | BSD-3-Clause |

The frontend lockfile records package versions and license identifiers for 237 packages. Its direct runtime dependencies are: Plus Jakarta Sans font (OFL-1.1), Supabase JS (MIT), Lucide React (ISC), Motion (MIT), React and React DOM (MIT), and React Router (MIT). The font's [copyright and full OFL text](../frontend/public/licenses/Plus-Jakarta-Sans-OFL.txt) are copied into the static site. Direct build dependencies use MIT except TypeScript (Apache-2.0). Review the full `frontend/package-lock.json` and installed package license files when preparing a distributable image or artifact.

The project-assembled synthetic examples contain no real personal information. Independently sourced paraphrases and example-level evaluation reports are excluded from Git pending a per-source redistribution review. The user-provided `hero-background.png` and `lens.png` assets are required by the site; ownership and permission for public redistribution must be confirmed before a public repository is created.
