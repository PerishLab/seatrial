set -eu
if test "${1:-}" = --help; then
    cat <<'HELP'
Run the optional plumb-seal scene on Linux with Docker, git, Python 3.12+
and a clean, single-Lemma input with a stable coordinate, such as Keel or
Enigma. The input repository is a test specimen. No checkout of a tested
tool is required. Use a trusted archive of the Wharf workflow CLI that
ships scripts.media, its lib and resources at the exact revision under test.

From the Seatrial root, set WHARF_ROOT to the location of Wharf's release
materials, WHARF_REV to the commit from the distribution plan, and
SEAL_SOURCE to the absolute path of the specimen. For example, run

    export SEAL_SOURCE
    out=$(mktemp -d)
    export SEAL_WHARF="$out/wharf.tar"
    git -C "$WHARF_ROOT" archive "$WHARF_REV" scripts lib resources >"$SEAL_WHARF"
    cp seatrial.toml "$out/pins.toml"
    cat >>"$out/pins.toml" <<'PINS'

[simplex]
channel = "stable"
authority = "https://releases.simplex.perish.uk"
PINS
    seatrial run --pins "$out/pins.toml" --scenes scenes/plumb \
      --case plumb-seal --report "$out/run.json" >"$out/case.log" 2>&1

Keep the case log alongside the new run/v1 report for the stage digests,
elapsed seconds, first failure and cleanup. Remove only this run's temporary
directory after reviewing both. The local scene override provides development
evidence. The root pins select Plumb RC. Set its channel to stable in the temporary
file to repeat against a promoted release.

The stamp uses dry-run against a private local Git fixture. Wharf simplex-plan
reads the public registry. It can check an already published reference with
the same seal bytes. A missing or different public object cannot establish
local parcel acceptance. The scene stops and reports that gap without
publishing anything. This optional comparison grants no release qualification.
HELP
    exit 0
fi
exec python3 -B main.py "$SEATRIAL_WORK" "$SEATRIAL_LANE" \
    "$SEATRIAL_BINARY_SIMPLEX" "$SEATRIAL_BINARY_PLUMB" \
    "${SEAL_SOURCE:-}" "${SEAL_WHARF:-}"
