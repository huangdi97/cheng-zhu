"""Product runtime provenance must bind pilot evidence to the shipped runtime."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from services import build_provenance
from services.product import conversations


ROOT = Path(__file__).resolve().parents[2]


def _load_runtime_fingerprint():
    path = ROOT / "scripts" / "runtime_fingerprint.py"
    spec = importlib.util.spec_from_file_location("runtime_fingerprint_test", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fixture_repo(tmp_path: Path) -> Path:
    files = {
        "backend/main.py": "print('runtime')\n",
        "backend/sidecar.py": 'APP_VERSION = "2.0.0-beta.10"\nprint("sidecar")\n',
        "backend/requirements.txt": "fastapi==1.0\n",
        "backend/services/x.py": "VALUE = 1\n",
        "backend/tests/ignored.py": "SHOULD_NOT_COUNT = 1\n",
        "frontend/src/main.ts": "export const value = 1\n",
        "frontend/src/main.test.ts": "test-only frontend source\n",
        "frontend/index.html": "<div id='root'></div>\n",
        "frontend/vite.config.ts": "export default { base: './' }\n",
        "frontend/tsconfig.json": json.dumps({"compilerOptions": {"target": "ES2022"}}),
        "frontend/tailwind.config.js": "export default {}\n",
        "frontend/postcss.config.js": "export default {}\n",
        "frontend/package.json": json.dumps({"name": "x", "version": "2.0.0-beta.10", "dependencies": {"a": "1.0.0"}}),
        "frontend/package-lock.json": json.dumps({
            "name": "x",
            "version": "2.0.0-beta.10",
            "lockfileVersion": 3,
            "packages": {"": {"name": "x", "version": "2.0.0-beta.10", "dependencies": {"a": "1.0.0"}}},
        }),
        "desktop/main.js": "console.log('desktop')\n",
        "desktop/main.test.js": "test-only desktop source\n",
        "desktop/window.html": "<html></html>\n",
        "desktop/package.json": json.dumps({"name": "desktop", "version": "2.0.0-beta.10", "dependencies": {"e": "2"}}),
        "desktop/package-lock.json": json.dumps({
            "name": "desktop",
            "version": "2.0.0-beta.10",
            "lockfileVersion": 3,
            "packages": {"": {"name": "desktop", "version": "2.0.0-beta.10"}},
        }),
        "packaging/chengzhu-backend.spec": "SPEC = 1\n",
        "scripts/build_sidecar.py": "print('build')\n",
        "scripts/runtime_fingerprint.py": "# algorithm v1\n",
        "docs/ignored.md": "docs do not affect product runtime\n",
    }
    for relative, value in files.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")
    return tmp_path


def _artifact_provenance(distributions: list[str]) -> dict:
    import re

    artifacts = []
    for raw in distributions:
        name, version = raw.split("==", 1)
        normalized = re.sub(r"[-_.]+", "-", name).lower()
        artifacts.append({
            "name": normalized,
            "version": version,
            "filename": f"{normalized}-{version}-py3-none-any.whl",
            "sha256": hashlib.sha256(f"{normalized}-{version}-wheel".encode("utf-8")).hexdigest(),
        })
    artifacts.sort(key=lambda row: row["name"])
    material = {"artifacts": artifacts}
    return {
        "contract_version": "v2.0-R1-python-artifact-provenance-1",
        "artifacts": artifacts,
        "artifacts_count": len(artifacts),
        "sha256": hashlib.sha256(
            json.dumps(material, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest(),
        "install_mode": "WHEEL_SHA256_PINNED",
    }


def _python_env(*, version: str = "3.11.14", distributions: list[str] | None = None) -> dict:
    values = list(distributions or ["fastapi==0.999.0", "pydantic==2.12.5", "pyinstaller==6.16.0"])
    material = {
        "python_version": version,
        "implementation": "CPython",
        "architecture": "AMD64",
        "distributions": values,
    }
    raw = json.dumps(material, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "contract_version": "v2.0-R1-python-build-environment-1",
        **material,
        "distributions_count": len(values),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "artifact_provenance": _artifact_provenance(values),
    }


def _node_env(
    *,
    node_version: str = "22.20.0",
    npm_version: str = "10.9.3",
    platform: str = "win32",
    architecture: str = "x64",
) -> dict:
    material = {
        "node_version": node_version,
        "npm_version": npm_version,
        "platform": platform,
        "architecture": architecture,
    }
    raw = json.dumps(material, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "contract_version": "v2.0-R1-node-build-environment-1",
        **material,
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _packaged(
    version: str = "2.0.0-beta.10",
    *,
    runtime_sha: str = "b" * 64,
    python_env: dict | None = None,
    node_env: dict | None = None,
) -> dict:
    return {
        "contract_version": "v2.0-R1-build-provenance-1",
        "app_version": version,
        "source_sha": "a" * 40,
        "release_channel": "PRERELEASE" if "-" in version else "STABLE",
        "runtime_fingerprint": {
            "contract_version": "v2.0-R1-runtime-fingerprint-1",
            "sha256": runtime_sha,
            "files": 42,
        },
        "python_environment": python_env or _python_env(),
        "node_environment": node_env or _node_env(),
        "runtime_origin": "PACKAGED_EMBEDDED",
        "claim_boundary": "SOURCE_BUILD_PROVENANCE_NOT_REAL_USER_OR_BEHAVIORAL_EQUIVALENCE_PROOF",
    }


def test_runtime_fingerprint_ignores_only_release_version_and_non_runtime_files(tmp_path):
    mod = _load_runtime_fingerprint()
    repo = _fixture_repo(tmp_path)
    first = mod.fingerprint(repo)

    for relative in ("frontend/package.json", "desktop/package.json"):
        path = repo / relative
        value = json.loads(path.read_text(encoding="utf-8"))
        value["version"] = "2.0.0"
        path.write_text(json.dumps(value), encoding="utf-8")
    for relative in ("frontend/package-lock.json", "desktop/package-lock.json"):
        path = repo / relative
        value = json.loads(path.read_text(encoding="utf-8"))
        value["version"] = "2.0.0"
        value["packages"][""]["version"] = "2.0.0"
        path.write_text(json.dumps(value), encoding="utf-8")
    (repo / "backend/sidecar.py").write_text(
        'APP_VERSION = "2.0.0"\nprint("sidecar")\n',
        encoding="utf-8",
    )
    (repo / "docs/ignored.md").write_text("completely different release docs\n", encoding="utf-8")
    (repo / "backend/tests/ignored.py").write_text("SHOULD_NOT_COUNT = 999\n", encoding="utf-8")
    (repo / "frontend/src/main.test.ts").write_text("test-only frontend source changed\n", encoding="utf-8")
    (repo / "desktop/main.test.js").write_text("test-only desktop source changed\n", encoding="utf-8")

    second = mod.fingerprint(repo)
    assert second["sha256"] == first["sha256"]
    assert second["files"] == first["files"]

    (repo / "frontend/src/main.ts").write_text("export const value = 2\n", encoding="utf-8")
    changed = mod.fingerprint(repo)
    assert changed["sha256"] != first["sha256"]

    repo = _fixture_repo(tmp_path / "build-config")
    baseline = mod.fingerprint(repo)
    (repo / "frontend/vite.config.ts").write_text("export default { base: '/changed/' }\n", encoding="utf-8")
    assert mod.fingerprint(repo)["sha256"] != baseline["sha256"]


def test_runtime_fingerprint_changes_when_algorithm_or_dependency_changes(tmp_path):
    mod = _load_runtime_fingerprint()
    repo = _fixture_repo(tmp_path)
    first = mod.fingerprint(repo)

    (repo / "scripts/runtime_fingerprint.py").write_text("# algorithm v2\n", encoding="utf-8")
    assert mod.fingerprint(repo)["sha256"] != first["sha256"]

    repo = _fixture_repo(tmp_path / "dependency")
    baseline = mod.fingerprint(repo)
    (repo / "backend/requirements.txt").write_text("fastapi==2.0\n", encoding="utf-8")
    assert mod.fingerprint(repo)["sha256"] != baseline["sha256"]


def test_python_artifact_provenance_reads_pip_reports_and_requires_complete_freeze_coverage(tmp_path):
    mod = _load_runtime_fingerprint()
    pip_report = tmp_path / "pip-report.json"
    runtime_report = tmp_path / "runtime-report.json"
    pip_report.write_text(json.dumps({
        "version": "1",
        "install": [{
            "download_info": {
                "url": "https://files.pythonhosted.org/pip-25.2-py3-none-any.whl",
                "archive_info": {"hashes": {"sha256": "a" * 64}},
            },
            "is_direct": False,
            "is_yanked": False,
            "metadata": {"name": "pip", "version": "25.2"},
        }],
    }), encoding="utf-8")
    runtime_report.write_text(json.dumps({
        "version": "1",
        "install": [{
            "download_info": {
                "url": "https://files.pythonhosted.org/FastAPI-0.999.0-py3-none-any.whl",
                "archive_info": {"hashes": {"sha256": "b" * 64}},
            },
            "is_direct": False,
            "is_yanked": False,
            "metadata": {"name": "FastAPI", "version": "0.999.0"},
        }],
    }), encoding="utf-8")

    result = mod.python_artifact_provenance(
        [pip_report, runtime_report],
        distributions=["fastapi==0.999.0", "pip==25.2"],
    )
    assert result["contract_version"] == "v2.0-R1-python-artifact-provenance-1"
    assert result["install_mode"] == "WHEEL_SHA256_PINNED"
    assert [row["name"] for row in result["artifacts"]] == ["fastapi", "pip"]
    assert result["artifacts"][0]["sha256"] == "b" * 64
    assert result["artifacts"][1]["sha256"] == "a" * 64

    with pytest.raises(ValueError, match="does not cover final environment"):
        mod.python_artifact_provenance(
            [pip_report],
            distributions=["fastapi==0.999.0", "pip==25.2"],
        )


def test_packaged_build_provenance_reader_is_fail_closed(tmp_path, monkeypatch):
    path = tmp_path / "build-provenance.json"
    value = _packaged()
    path.write_text(json.dumps({
        key: val for key, val in value.items() if key not in {"runtime_origin"}
    }), encoding="utf-8")
    monkeypatch.setenv("CHENGZHU_BUILD_PROVENANCE_FILE", str(path))
    build_provenance.current_build_provenance.cache_clear()

    loaded = build_provenance.current_build_provenance()
    assert loaded["runtime_origin"] == "PACKAGED_EMBEDDED"
    assert loaded["source_sha"] == "a" * 40
    assert loaded["runtime_fingerprint"]["sha256"] == "b" * 64
    assert loaded["python_environment"]["sha256"] == _python_env()["sha256"]
    assert loaded["python_environment"]["artifact_provenance"]["sha256"] == _python_env()["artifact_provenance"]["sha256"]
    assert build_provenance.packaged_build_provenance() == loaded

    broken = json.loads(path.read_text(encoding="utf-8"))
    broken["runtime_fingerprint"]["sha256"] = "not-a-sha"
    path.write_text(json.dumps(broken), encoding="utf-8")
    build_provenance.current_build_provenance.cache_clear()
    with pytest.raises(ValueError, match="fingerprint sha256"):
        build_provenance.current_build_provenance()
    build_provenance.current_build_provenance.cache_clear()

    value = _packaged()
    value.pop("runtime_origin", None)
    value["python_environment"]["distributions"].append("unexpected==9")
    path.write_text(json.dumps(value), encoding="utf-8")
    build_provenance.current_build_provenance.cache_clear()
    with pytest.raises(ValueError, match="distribution count mismatch"):
        build_provenance.current_build_provenance()

    # Make the structural count self-consistent while deliberately leaving the
    # environment digest stale. This proves the deeper SHA gate independently
    # instead of expecting validation to skip the earlier shape invariant.
    value["python_environment"]["distributions_count"] = len(
        value["python_environment"]["distributions"]
    )
    path.write_text(json.dumps(value), encoding="utf-8")
    build_provenance.current_build_provenance.cache_clear()
    with pytest.raises(ValueError, match="environment SHA256"):
        build_provenance.current_build_provenance()
    build_provenance.current_build_provenance.cache_clear()

    value = _packaged()
    value.pop("runtime_origin", None)
    value.pop("node_environment", None)
    path.write_text(json.dumps(value), encoding="utf-8")
    build_provenance.current_build_provenance.cache_clear()
    with pytest.raises(ValueError, match="node_environment missing"):
        build_provenance.current_build_provenance()

    value = _packaged()
    value.pop("runtime_origin", None)
    value["node_environment"]["npm_version"] = "99.0.0"
    path.write_text(json.dumps(value), encoding="utf-8")
    build_provenance.current_build_provenance.cache_clear()
    with pytest.raises(ValueError, match="Node build environment SHA256"):
        build_provenance.current_build_provenance()
    build_provenance.current_build_provenance.cache_clear()


def test_packaged_build_provenance_rejects_artifact_set_drift(tmp_path, monkeypatch):
    path = tmp_path / "build-provenance.json"
    value = _packaged()
    value.pop("runtime_origin", None)
    artifact = value["python_environment"]["artifact_provenance"]
    artifact["artifacts"] = artifact["artifacts"][:-1]
    artifact["artifacts_count"] = len(artifact["artifacts"])
    artifact["sha256"] = hashlib.sha256(
        json.dumps(
            {"artifacts": artifact["artifacts"]},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    path.write_text(json.dumps(value), encoding="utf-8")
    monkeypatch.setenv("CHENGZHU_BUILD_PROVENANCE_FILE", str(path))
    build_provenance.current_build_provenance.cache_clear()
    with pytest.raises(ValueError, match="set/version does not match"):
        build_provenance.current_build_provenance()
    build_provenance.current_build_provenance.cache_clear()


def test_session_start_freezes_runtime_provenance_in_row_and_pack(product_env, monkeypatch):
    frozen = _packaged()
    monkeypatch.setattr(
        build_provenance,
        "current_build_provenance",
        lambda: json.loads(json.dumps(frozen)),
    )

    space = conversations.create_space("Runtime Baseline", "PROJECT_SYNC")
    session = conversations.create_session(space["id"], consent_ack=True)
    started = conversations.start_session(session["id"])
    row = conversations.require_session(session["id"])

    assert row["runtime_provenance"] == frozen
    assert started["pack"]["payload"]["runtime_provenance"] == frozen
    assert conversations.session_context(session["id"])["runtime_provenance"] == frozen

    different = _packaged(runtime_sha="c" * 64)
    monkeypatch.setattr(
        build_provenance,
        "current_build_provenance",
        lambda: json.loads(json.dumps(different)),
    )
    restarted = conversations.start_session(session["id"])
    assert restarted["session"]["runtime_provenance"] == frozen
    assert restarted["pack"]["payload"]["runtime_provenance"] == frozen


def test_source_checkout_provenance_is_not_packaged_pilot_proof(monkeypatch):
    source_value = _packaged()
    source_value["runtime_origin"] = "SOURCE_CHECKOUT"
    monkeypatch.setattr(build_provenance, "current_build_provenance", lambda: source_value)
    with pytest.raises(ValueError, match="packaged embedded build"):
        build_provenance.packaged_build_provenance()
