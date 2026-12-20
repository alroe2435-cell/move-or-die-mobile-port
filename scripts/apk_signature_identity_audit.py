#!/usr/bin/env python3
"""Audit APK signing integrity and look for static evidence of original-app identity checks.

This is a read-only diagnostic. It does not modify, resign, or bypass the APK.
A lack of static indicators cannot rule out checks performed by remote services or at runtime.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

PATTERNS = {
    "package_signature_api": re.compile(
        rb"GET_SIGNATURES|GET_SIGNING_CERTIFICATES|SigningInfo|PackageInfo\.signatures|"
        rb"hasSigningCertificate|checkSignatures|checkSignatures"
    ),
    "certificate_or_digest": re.compile(
        rb"SHA-?256|SHA-?1|certificate|certDigest|signingCertificate|signatureHash",
        re.IGNORECASE,
    ),
    "play_integrity_or_licensing": re.compile(
        rb"PlayIntegrity|IntegrityManager|StandardIntegrity|LicensingService|"
        rb"com\.android\.vending\.CHECK_LICENSE|LVL|LicenseChecker|"
        rb"com\.google\.android\.gms\.license",
        re.IGNORECASE,
    ),
    "store_or_package_identity": re.compile(
        rb"installerPackageName|getInstallerPackageName|com\.android\.vending|"
        rb"originalPackage|expectedPackage|packageName",
        re.IGNORECASE,
    ),
}

def run(command: list[str]) -> tuple[int, str]:
    try:
        p = subprocess.run(command, text=True, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, check=False)
        return p.returncode, p.stdout
    except OSError as exc:
        return 127, str(exc)

def find_apksigner() -> str | None:
    found = shutil.which("apksigner")
    if found:
        return found
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if sdk:
        candidates = sorted((Path(sdk) / "build-tools").glob("*/apksigner"))
        if candidates:
            return str(candidates[-1])
    return None

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("apk", type=Path)
    parser.add_argument("--out", type=Path, default=Path("work/apk_signature_audit"))
    parser.add_argument("--game-root", type=Path, default=Path("work/game_root"))
    parser.add_argument("--expected-cert-sha256", default=os.environ.get("EXPECTED_CERT_SHA256"))
    args = parser.parse_args()

    if not args.apk.is_file() or args.apk.stat().st_size == 0:
        raise SystemExit(f"APK missing or empty: {args.apk}")
    args.out.mkdir(parents=True, exist_ok=True)

    apk_hash = hashlib.sha256(args.apk.read_bytes()).hexdigest()
    apksigner = find_apksigner()
    verify = {"available": bool(apksigner), "returncode": None, "output": ""}
    cert_output = ""
    if apksigner:
        verify_code, verify_text = run([apksigner, "verify", "--verbose", "--print-certs", str(args.apk)])
        verify.update(returncode=verify_code, output=verify_text)
        cert_output = verify_text
    else:
        verify["output"] = "apksigner not found in PATH or Android SDK build-tools."

    expected = (args.expected_cert_sha256 or "").replace(":", "").strip().lower()
    cert_match = None
    if expected:
        fingerprints = re.findall(r"certificate SHA-256 digest:\s*([0-9a-fA-F:]+)", cert_output)
        cert_match = any(x.replace(":", "").lower() == expected for x in fingerprints)

    hits: dict[str, list[str]] = {name: [] for name in PATTERNS}
    scanned = 0
    try:
        with zipfile.ZipFile(args.apk) as zf:
            bad = zf.testzip()
            if bad:
                raise SystemExit(f"APK ZIP integrity failure at entry: {bad}")
            for info in zf.infolist():
                if info.is_dir() or info.file_size > 64 * 1024 * 1024:
                    continue
                # Inspect code, manifest/resources and bundled game text; avoid huge media.
                if not (info.filename.endswith((".dex", ".xml", ".arsc", ".so", ".lua", ".json", ".txt"))
                        or info.filename.startswith("assets/")):
                    continue
                try:
                    data = zf.read(info)
                except Exception:
                    continue
                scanned += 1
                for label, pattern in PATTERNS.items():
                    if pattern.search(data) and len(hits[label]) < 100:
                        hits[label].append(info.filename)
    except zipfile.BadZipFile as exc:
        raise SystemExit(f"Invalid APK/ZIP: {exc}")

    source_hits: dict[str, list[str]] = {name: [] for name in PATTERNS}
    if args.game_root.is_dir():
        for path in args.game_root.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in {".lua", ".json", ".txt", ".xml", ".java", ".kt"}:
                continue
            try:
                data = path.read_bytes()
            except OSError:
                continue
            for label, pattern in PATTERNS.items():
                if pattern.search(data) and len(source_hits[label]) < 100:
                    source_hits[label].append(path.relative_to(args.game_root).as_posix())

    if verify["returncode"] is None:
        signing_status = "NOT_CHECKED_TOOL_MISSING"
    elif verify["returncode"] == 0:
        signing_status = "SIGNED_AND_VERIFIED"
    else:
        signing_status = "SIGNATURE_INVALID_OR_VERIFICATION_FAILED"

    static_evidence = {k: sorted(set(v + source_hits[k])) for k, v in hits.items()}
    any_identity_indicators = any(static_evidence.values())
    if cert_match is True:
        identity_status = "EXPECTED_CERTIFICATE_MATCH"
    elif cert_match is False:
        identity_status = "EXPECTED_CERTIFICATE_MISMATCH"
    elif any_identity_indicators:
        identity_status = "POSSIBLE_IDENTITY_OR_LICENSING_CHECK_REVIEW_REQUIRED"
    else:
        identity_status = "NO_STATIC_EVIDENCE_FOUND_NOT_PROOF_OF_ABSENCE"

    report = {
        "apk": str(args.apk),
        "apk_size_bytes": args.apk.stat().st_size,
        "apk_sha256": apk_hash,
        "zip_integrity": "PASS",
        "signing": {
            "status": signing_status,
            "apksigner": apksigner,
            "verification_output": verify["output"],
        },
        "original_identity": {
            "status": identity_status,
            "expected_certificate_sha256_configured": bool(expected),
            "expected_certificate_match": cert_match,
            "static_indicators": static_evidence,
            "limitations": [
                "The build workflow currently signs with its CI debug key; this is not the original publisher key.",
                "No static match does not exclude runtime, native-code, server-side, DRM, or store licensing checks.",
                "A certificate match can only be established when a trusted expected SHA-256 certificate fingerprint is supplied.",
                "Package name and signing-certificate identity are separate Android app identity properties.",
            ],
        },
        "scanned_apk_entries": scanned,
    }
    (args.out / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (args.out / "report.txt").write_text(
        "APK SIGNATURE & ORIGINAL IDENTITY AUDIT\n"
        f"APK SHA-256: {apk_hash}\n"
        f"ZIP integrity: PASS\n"
        f"Signing: {signing_status}\n"
        f"Original identity assessment: {identity_status}\n"
        f"APK entries scanned: {scanned}\n"
        f"apksigner: {apksigner or 'NOT FOUND'}\n\n"
        "Static indicators (review candidates, not proof by themselves):\n"
        + "\n".join(f"- {k}: {', '.join(v) if v else 'none found'}" for k, v in static_evidence.items())
        + "\n\nLimitations:\n- No static finding does not prove that runtime or server-side identity checks are absent.\n"
          "- Current CI signing uses a debug key, not the original publisher key.\n",
        encoding="utf-8",
    )
    print((args.out / "report.txt").read_text(encoding="utf-8"))

    if signing_status == "SIGNATURE_INVALID_OR_VERIFICATION_FAILED":
        return 1
    if signing_status == "NOT_CHECKED_TOOL_MISSING":
        print("WARNING: signature verification was not performed because apksigner is unavailable.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
