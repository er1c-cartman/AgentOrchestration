from scripts.audit_release_workflow import audit_release_workflow
from scripts.verify_release_signing import verify_release_signing


def test_release_workflow_guards_signing_concurrency():
    audit_release_workflow()


def test_release_signing_verifier_rejects_missing_signed_manifest(tmp_path):
    artifact = tmp_path / "agent-orchestrator.tar.gz"
    artifact.write_text("artifact", encoding="utf-8")
    (tmp_path / "SHA256SUMS").write_text(
        "hash  agent-orchestrator.tar.gz\n",
        encoding="utf-8",
    )

    try:
        verify_release_signing(tmp_path, "v1.2.3")
    except AssertionError as exc:
        assert "missing signed manifest" in str(exc)
    else:
        raise AssertionError("missing signed manifest should fail")


def test_release_signing_verifier_rejects_partial_checksum(tmp_path):
    artifact = tmp_path / "agent-orchestrator.tar.gz"
    artifact.write_text("artifact", encoding="utf-8")
    checksum = "hash  other-file.tar.gz\n"
    (tmp_path / "SHA256SUMS").write_text(checksum, encoding="utf-8")
    (tmp_path / "SIGNED-SHA256SUMS.txt").write_text(
        f"release_tag=v1.2.3\nsigned_at=now\n{checksum}",
        encoding="utf-8",
    )

    try:
        verify_release_signing(tmp_path, "v1.2.3")
    except AssertionError as exc:
        assert "cover exactly" in str(exc)
    else:
        raise AssertionError("partial checksum manifest should fail")


def test_release_signing_verifier_accepts_complete_state(tmp_path):
    artifact = tmp_path / "agent-orchestrator.tar.gz"
    artifact.write_text("artifact", encoding="utf-8")
    checksum = "hash  agent-orchestrator.tar.gz\n"
    (tmp_path / "SHA256SUMS").write_text(checksum, encoding="utf-8")
    (tmp_path / "SIGNED-SHA256SUMS.txt").write_text(
        f"release_tag=v1.2.3\nsigned_at=now\n{checksum}",
        encoding="utf-8",
    )

    verify_release_signing(tmp_path, "v1.2.3")
