# Proof-First Compliance Tools

Small, inspectable utilities for producing local evidence before publishing,
shipping, or reviewing an artifact.

These tools are intentionally generic. They do not include private automation,
credentials, provider routing, browser profiles, internal prompts, or
orchestration code.

## Included Tools

### Local Video Audit

`tools/video_audit_cv2.py` probes a local video with OpenCV, hashes the source,
extracts sample frames, records nonblank checks, and creates a montage for
visual review.

```powershell
python tools/video_audit_cv2.py .\example.mp4 --out-dir .\audit-output
```

Truth boundary: OpenCV metadata does not prove audio presence, rights
clearance, caption accuracy, or claim accuracy. Inspect the montage before
publishing.

### SHA-256 Manifest

`tools/sha256_manifest.py` creates a deterministic manifest for one file or a
directory tree.

```powershell
python tools/sha256_manifest.py . --out .\manifest.json
```

Truth boundary: a content hash proves byte identity, not safety, authorship, or
quality.

## Install

```powershell
python -m pip install -r requirements.txt
```

## Support

Project work and engineering services: https://exzilcalanza.info

Support ongoing public tooling: https://www.paypal.com/paypalme/exzilcalanza

## License

MIT. See `LICENSE`.

