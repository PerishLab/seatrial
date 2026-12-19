use std::path::Path;

use super::select;

#[test]
fn catalog() {
    let suites = select(Path::new("../../scenes"), &[]).unwrap();
    assert_eq!(suites.len(), 2);
    assert_eq!(suites[0].scenes.len(), 4);
    assert!(suites[0].control.is_none());
    for scene in &suites[0].scenes {
        assert!(scene.manifest.default);
        assert_eq!(scene.manifest.products, ["simplex"]);
    }
}

#[test]
fn exact() {
    let root = Path::new("../../scenes");
    let suites = select(root, &["simplex-keel".into()]).unwrap();
    assert_eq!(suites[0].scenes.len(), 1);
    assert_eq!(suites[0].scenes[0].name, "simplex-keel");
    assert!(select(root, &["simplex/keel".into()]).is_err());
    assert!(select(root, &["writer".into()]).is_err());
    let writer = select(Path::new("../../scenes/plumb"), &["writer".into()]).unwrap();
    assert_eq!(writer[0].scenes[0].name, "writer");
    assert!(writer[0].source.ends_with("plumb/writer"));
    assert!(writer[0].control.is_none());
}

#[test]
fn missing() {
    assert!(select(Path::new("../../scenes"), &["missing".into()]).is_err());
}

#[test]
fn writer() {
    let suites = select(Path::new("../../scenes/plumb"), &[]).unwrap();
    assert_eq!(suites.len(), 1);
    assert_eq!(suites[0].scenes[0].name, "writer");
    assert_eq!(suites[0].scenes[0].manifest.products, ["plumb"]);
    let optional = select(
        Path::new("../../scenes/plumb"),
        &["lock-joint".into(), "lock-required".into()],
    )
    .unwrap();
    assert_eq!(optional.len(), 1);
    assert!(optional[0].source.ends_with("lock"));
    assert_eq!(optional[0].scenes.len(), 2);
    for scene in &optional[0].scenes {
        assert!(!scene.manifest.default);
        assert_eq!(scene.manifest.products, ["plumb", "ectropy"]);
        assert_eq!(scene.manifest.image.as_deref(), Some("plumb"));
    }
}

#[test]
fn catalogues() {
    let whole = select(Path::new("../../scenes"), &[]).unwrap();
    let simplex = select(Path::new("../../scenes/simplex"), &[]).unwrap();
    assert_eq!(whole[0].source, simplex[0].source);
    assert!(whole[0].setup == simplex[0].setup);
    let names = |suite: &super::Suite| {
        suite
            .scenes
            .iter()
            .map(|scene| scene.name.clone())
            .collect::<Vec<_>>()
    };
    assert_eq!(names(&whole[0]), names(&simplex[0]));
    assert!(simplex[0].control.is_none());
    assert!(select(Path::new("../../scenes"), &["health".into()]).is_err());
    let concord = select(Path::new("../../scenes/concord"), &[]).unwrap();
    assert_eq!(names(&concord[0]), ["context", "release", "project"]);
    assert!(concord[0].control.is_none());
}

#[test]
fn optional() {
    for (root, id, old) in [
        ("../../scenes/plumb/lock", "lock-joint", "joint"),
        ("../../scenes/radicula", "radicula-redis", "redis"),
        ("../../scenes/dynet", "dynet-control", "control"),
    ] {
        let root = Path::new(root);
        assert!(select(root, &[]).is_err());
        assert!(select(root, &[old.into()]).is_err());
        let suites = select(root, &[id.into()]).unwrap();
        assert_eq!(suites.len(), 1);
        assert_eq!(suites[0].scenes.len(), 1);
        assert_eq!(suites[0].scenes[0].name, id);
        assert!(!suites[0].scenes[0].manifest.default);
        assert_eq!(
            suites[0].control.as_ref().unwrap().path,
            Path::new("suite.toml")
        );
    }
    let root = Path::new("../../scenes/hardrig");
    assert!(select(root, &[]).is_err());
    let suites = select(root, &["tencent".into()]).unwrap();
    assert!(!suites[0].scenes[0].manifest.default);
    assert_eq!(suites[0].setup.products, ["hardrig", "runseal", "plumb"]);
}

#[test]
fn bagua() {
    let root = Path::new("../../scenes");
    let expected = [
        "bagua-workspace",
        "bagua-lifecycle",
        "bagua-flow",
        "bagua-config",
        "bagua-entry",
        "bagua-history",
        "bagua-input",
        "bagua-mouse",
        "bagua-display",
        "bagua-interaction",
        "bagua-exit",
        "bagua-observation",
    ];
    let whole = select(root, &[]).unwrap();
    let portable = select(&root.join("bagua"), &[]).unwrap();
    let suite = whole
        .iter()
        .find(|suite| suite.source.ends_with("bagua"))
        .unwrap();
    assert_eq!(portable.len(), 1);
    let names = |suite: &super::Suite| {
        suite
            .scenes
            .iter()
            .map(|scene| scene.name.clone())
            .collect::<Vec<_>>()
    };
    assert_eq!(names(suite), expected);
    assert_eq!(names(&portable[0]), expected);
    assert!(suite.control.is_none());
    assert!(portable[0].control.is_none());
    for scene in &suite.scenes {
        assert!(scene.manifest.default);
        let products: &[&str] = if scene.name == "bagua-observation" {
            &["bagua", "locus"]
        } else {
            &["bagua"]
        };
        assert_eq!(scene.manifest.products, products);
        assert_eq!(scene.manifest.image.as_deref(), Some("bagua"));
    }
}

#[test]
fn subjects() {
    use plumb::semantics::subjects::{Role, Subjects};
    let root = Path::new("../../scenes/seatrial");
    let names = vec!["seatrial-placement".into(), "seatrial-service".into()];
    let suites = select(root, &names).unwrap();
    assert_eq!(suites.len(), 1);
    assert_eq!(suites[0].scenes.len(), 2);
    let subjects = Subjects::parse(&std::fs::read(root.join("subjects.json")).unwrap()).unwrap();
    let mut paths = Vec::new();
    for case in &subjects.cases {
        for path in &case.evidence {
            assert!(root.join(path).is_file(), "{path}");
            paths.push(path.clone());
        }
    }
    subjects.bind(&names, &paths).unwrap();
    let diagnostic = subjects
        .cases
        .iter()
        .find(|case| case.id == "seatrial-service")
        .unwrap();
    assert_eq!(diagnostic.role, Role::Diagnostic);
    assert_eq!(diagnostic.subjects, ["seatrial"]);
    assert_eq!(subjects.coverage("seatrial").unwrap().len(), 1);
    assert!(subjects.coverage("locus").unwrap().is_empty());
}

#[test]
fn observation() {
    use plumb::semantics::subjects::{Role, Subjects};
    let root = Path::new("../../scenes/bagua");
    let suites = select(root, &[]).unwrap();
    let suite = &suites[0];
    let names: Vec<_> = suite
        .scenes
        .iter()
        .map(|scene| scene.name.clone())
        .collect();
    assert_eq!(names.len(), 12);
    let subjects = Subjects::parse(&std::fs::read(root.join("subjects.json")).unwrap()).unwrap();
    let mut paths = std::collections::BTreeSet::new();
    for case in &subjects.cases {
        for path in &case.evidence {
            assert!(root.join(path).is_file(), "missing evidence: {path}");
            paths.insert(path.clone());
        }
    }
    let paths: Vec<_> = paths.into_iter().collect();
    subjects.bind(&names, &paths).unwrap();
    let case = subjects
        .cases
        .iter()
        .find(|case| case.id == "bagua-observation")
        .unwrap();
    assert_eq!(case.role, Role::Normative);
    assert_eq!(case.subjects, ["bagua"]);
    assert_eq!(case.fixtures, ["locus"]);
    assert_eq!(subjects.coverage("bagua").unwrap().len(), 12);
    assert!(subjects.coverage("locus").unwrap().is_empty());
}

#[test]
fn simplex() {
    use plumb::semantics::subjects::{Role, Subjects};
    let root = Path::new("../../scenes/simplex");
    let defaults = select(root, &[]).unwrap();
    let names: Vec<_> = defaults[0]
        .scenes
        .iter()
        .map(|scene| scene.name.clone())
        .collect();
    assert_eq!(names.len(), 4);
    let diagnostics: [(&str, &[&str], Option<&str>); 3] = [
        ("simplex-compare", &["enigma", "keel"], None),
        (
            "simplex-rebuild",
            &["wangluo", "wenzi"],
            Some("PerishLab/simplex#695"),
        ),
        ("simplex-pipe", &[], Some("PerishLab/simplex#701")),
    ];
    let mut all = names;
    for (id, ..) in diagnostics {
        assert!(!all.iter().any(|name| name == id));
        all.push(id.into());
    }
    let selected = select(root, &all).unwrap();
    assert_eq!(selected.len(), 1);
    assert_eq!(selected[0].scenes.len(), all.len());
    for (id, _, bug) in diagnostics {
        let scene = selected[0]
            .scenes
            .iter()
            .find(|scene| scene.name == id)
            .unwrap();
        assert!(!scene.manifest.default);
        assert_eq!(scene.manifest.products, ["simplex"]);
        assert_eq!(scene.manifest.bug.as_deref(), bug);
        let dir = id.strip_prefix("simplex-").unwrap();
        let path = format!("{dir}/run.sh");
        assert_eq!(scene.manifest.command, ["sh", "-eu", path.as_str()]);
    }
    let subjects = Subjects::parse(&std::fs::read(root.join("subjects.json")).unwrap()).unwrap();
    let mut paths = std::collections::BTreeSet::new();
    for case in &subjects.cases {
        for path in &case.evidence {
            assert!(root.join(path).is_file(), "missing evidence: {path}");
            paths.insert(path.clone());
        }
        if let Some((_, fixtures, _)) = diagnostics.iter().find(|(id, ..)| case.id == *id) {
            assert_eq!(case.role, Role::Diagnostic);
            assert_eq!(case.subjects, ["simplex"]);
            assert_eq!(case.fixtures, *fixtures);
        } else {
            let name = case.id.strip_prefix("simplex-").unwrap();
            assert_eq!(case.role, Role::Normative);
            assert_eq!(case.subjects, [name]);
            assert_eq!(subjects.coverage(name).unwrap().len(), 1);
        }
    }
    assert!(subjects.coverage("simplex").unwrap().is_empty());
    subjects
        .bind(&all, &paths.into_iter().collect::<Vec<_>>())
        .unwrap();
}

#[test]
fn release() {
    let root = Path::new("../../scenes").canonicalize().unwrap();
    let required = [
        "bagua-config",
        "bagua-display",
        "bagua-entry",
        "bagua-exit",
        "bagua-flow",
        "bagua-history",
        "bagua-input",
        "bagua-interaction",
        "bagua-lifecycle",
        "bagua-mouse",
        "bagua-observation",
        "bagua-workspace",
        "cache-lifecycle",
        "cache-run",
        "context",
        "dynet-alias",
        "dynet-udp",
        "ensign-actual",
        "ensign-claims",
        "lock-joint",
        "lock-required",
        "radicula-redis",
        "release",
        "seatrial-placement",
        "simplex-enigma",
        "simplex-keel",
        "simplex-wangluo",
        "simplex-wenzi",
        "writer",
    ]
    .map(str::to_owned);
    let release = root.join("release.toml");
    let groups = crate::scene::bundle::load(&root, &release).unwrap();
    super::mapped::select(groups, &required).unwrap();

    let error = select(&root, &required).err().unwrap();
    assert!(error.contains("unknown case cache-lifecycle"), "{error}");
}
