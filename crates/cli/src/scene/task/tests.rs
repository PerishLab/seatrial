use super::*;
use crate::record::{Case, Group, Record};
use std::path::Path;

const FIXTURE: &str = r#"
import hashlib, os, runpy, subprocess, sys, tarfile
from pathlib import Path
root = Path.cwd()
stage, script = sys.argv[1:]
fields = 'scope="perish"\nname="wenzi"\nversion="1.2.3"\nchannel="stable"\n'
Path("simplex.toml").write_text("[lemma]\n" + fields)
with tarfile.open("source.tar", "w") as archive:
    archive.add("simplex.toml")
def digest(file):
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()
source = digest("source.tar")
Path("seal.toml").write_text(fields + f'schema="simplex.seal/v1"\nsource="{source}"\napi=""\nabi=""\n')
seal = digest("seal.toml")
Path("parcels.toml").write_text(f'[wenzi]\nversion="1.2.3"\nsource="{source}"\nseal="{seal}"')
Path("files.sx").touch()
Path("wenzi").mkdir()
Path("wenzi/trial.py").write_text("def run(*args):\n    " + ("raise ValueError('private-payload')" if stage == "run" else "return {'raw':'private-payload'}"))
def invoke(args, **options):
    if args[0] == "curl":
        target = args[-1]
        target.write_bytes((root / target.name).read_bytes())
        if stage == "fetch" and target.name == "source.tar":
            target.write_bytes(b"corrupt")
    elif stage == "build":
        raise subprocess.CalledProcessError(17, args)
    else:
        (options["cwd"] / "probe").write_bytes(b"probe")
subprocess.run = invoke
subprocess.check_output = lambda *args, **kwargs: "private-version"
sys.path.insert(0, str(root))
sys.argv = [script, str(root), "lane", str(root), sys.executable, "", "simplex-wenzi", os.environ["SEATRIAL_EVIDENCE"]]
runpy.run_path(script, run_name="__main__")
"#;

fn spec(root: &Path, stage: &str) -> Spec {
    let script = Path::new("../../scenes/simplex/run.py")
        .canonicalize()
        .unwrap();
    Spec {
        command: vec![
            "python3".into(),
            "-B".into(),
            "-c".into(),
            FIXTURE.into(),
            stage.into(),
            script.display().to_string(),
        ],
        directory: root.to_owned(),
        env: vec![("PRIVATE".into(), "private-secret".into())],
        timeout: std::time::Duration::from_secs(15),
        group: true,
    }
}

async fn report(stage: &str, cleanup: bool) -> serde_json::Value {
    let root = tempfile::tempdir().unwrap();
    let path = root.path().join("report");
    let mut record = Record::open(Some(&path)).unwrap();
    let (_, stop) = tokio::sync::watch::channel(false);
    let mut observation = Observation::default();
    let result = observe(spec(root.path(), stage), stop, &mut observation).await;
    let passed = result.is_ok();
    let name = "simplex-wenzi".to_string();
    record.selected.push(name.clone());
    record.groups.push(Group {
        digest: "a".repeat(64),
        cases: record.selected.clone(),
    });
    record.cases.push(Case {
        name,
        passed,
        seconds: 0.1,
        error: result.err(),
        observation,
    });
    record.cleanup = Some(cleanup);
    record.settle(
        &if cleanup {
            Ok(passed)
        } else {
            Err("private-cleanup".into())
        },
        false,
    );
    record.write().unwrap();
    let text = std::fs::read_to_string(path).unwrap();
    assert!(!text.contains("private-"));
    assert!(!text.contains(root.path().to_str().unwrap()));
    serde_json::from_str(&text).unwrap()
}

#[tokio::test]
async fn stages() {
    for stage in ["fetch", "build", "run", "complete"] {
        let value = report(stage, true).await;
        let case = &value["cases"][0];
        let evidence = &case["evidence"];
        assert_eq!(value["ok"], stage == "complete");
        assert_eq!(value["cleanup"], true);
        assert_eq!(case["exit"], i32::from(stage != "complete"));
        assert_eq!(evidence["stage"], stage);
        assert_eq!(evidence["tool_sha256"].as_str().unwrap().len(), 64);
        assert_eq!(
            evidence["probe_sha256"].is_string(),
            matches!(stage, "run" | "complete")
        );
        if stage == "fetch" {
            assert_eq!(evidence["inputs"], serde_json::json!([]));
        } else {
            assert_eq!(
                evidence["inputs"][0]["coordinate"],
                "perish/wenzi/1.2.3/stable"
            );
        }
        if stage == "build" {
            assert_eq!(evidence["child_exit"], 17);
        }
    }
}

#[tokio::test]
async fn cleanup() {
    let value = report("complete", false).await;
    assert_eq!(value["ok"], false);
    assert_eq!(value["cleanup"], false);
    assert_eq!(value["cases"][0]["evidence"]["stage"], "complete");
}

#[tokio::test]
async fn partial() {
    let root = tempfile::tempdir().unwrap();
    let (_, stop) = tokio::sync::watch::channel(false);
    let mut spec = spec(root.path(), "");
    spec.command[3] = r#"import os; open(os.environ["SEATRIAL_EVIDENCE"],"a").write('{"stage":"fetch","inputs":[]}')"#.into();
    let mut observed = Observation::default();
    assert!(observe(spec, stop, &mut observed).await.is_err());
    assert_eq!(observed.exit, Some(0));
}
