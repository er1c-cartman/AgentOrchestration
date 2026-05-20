#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"


def _load_workflow() -> dict:
    with WORKFLOW.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file)


def audit_release_workflow() -> None:
    workflow = _load_workflow()
    release_group = workflow["concurrency"]["group"]
    if (
        "github.ref_name" not in release_group
        or "inputs.tag" not in release_group
    ):
        raise AssertionError(
            "release concurrency must be scoped to the immutable tag"
        )
    if workflow["concurrency"]["cancel-in-progress"] is not False:
        raise AssertionError(
            "release workflow must not cancel in-progress tagged runs"
        )

    jobs = workflow["jobs"]
    signing = jobs["sign-artifacts"]
    signing_group = signing["concurrency"]["group"]
    if "release-signing-" not in signing_group:
        raise AssertionError(
            "signing job must use a dedicated concurrency group"
        )
    if (
        "github.ref_name" not in signing_group
        or "inputs.tag" not in signing_group
    ):
        raise AssertionError(
            "signing concurrency must be scoped to the release tag"
        )
    if signing["concurrency"]["cancel-in-progress"] is not False:
        raise AssertionError(
            "signing job must never cancel an in-progress signer"
        )
    signing_run = "\n".join(step.get("run", "") for step in signing["steps"])
    if "verify_release_signing.py" not in signing_run:
        raise AssertionError(
            "signing job must verify signed artifact completeness"
        )

    summary = jobs["release-summary"]
    needs = set(summary["needs"])
    if needs != {"build-artifacts", "sign-artifacts"}:
        raise AssertionError(
            "release summary must depend on build and signing jobs"
        )
    if summary["if"] != "${{ always() }}":
        raise AssertionError(
            "release summary must run even after partial failures"
        )
    summary_run = "\n".join(step.get("run", "") for step in summary["steps"])
    if "signing_result" not in summary_run or "exit 1" not in summary_run:
        raise AssertionError(
            "release summary must fail partial signing states"
        )


if __name__ == "__main__":
    audit_release_workflow()
    print("release_workflow_audit=passed")
