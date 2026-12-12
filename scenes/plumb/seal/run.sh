set -eu
if test "${1:-}" = --help; then
    cat <<'HELP'
Run the optional plumb-seal scene on Linux with Docker, git, Python 3.12+
and a clean Git specimen declaring one dependency-free Lemma with a stable
coordinate, such as Keel or Enigma. Its version may be unpublished.
No checkout of a tested tool is required. Use a trusted archive of the Wharf workflow CLI that
supports scripts.selfcheck simplex-parcel at the exact revision under test.

From the Seatrial root, set WHARF_ROOT to the location of Wharf's release
materials, WHARF_REV to the exact Wharf commit under test, and
SEAL_SOURCE to the absolute path of the specimen. For example, run

    export SEAL_SOURCE
    out=$(mktemp -d)
    export SEAL_WHARF="$out/wharf.tar"
    git -C "$WHARF_ROOT" archive "$WHARF_REV" scripts lib resources >"$SEAL_WHARF"
    sed '/^\[plumb\]/,/^$/s/channel = "rc"/channel = "stable"/' seatrial.toml >"$out/pins.toml"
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
evidence. The example selects stable Plumb and Simplex. For another Plumb
channel change only its entry in the temporary pins file.

The produce stage runs Simplex seal. Stamp performs a dry-run in a private
Git fixture. Package runs Simplex publish with a fresh local --home on a copy
of the Lemma. Wharf reads the resulting source.tar and seal.toml through
simplex-parcel. Compare the three generated seal digests with Wharf's seal
digest and check the archive digest against the local package. A mismatched
digest, missing file or unsupported Wharf command fails the run. No registry
reference is used. The runner may download tools before the comparison.
No public write or release qualification is involved.
HELP
    exit 0
fi
exec python3 -B main.py "$SEATRIAL_WORK" "$SEATRIAL_LANE" \
    "$SEATRIAL_BINARY_SIMPLEX" "$SEATRIAL_BINARY_PLUMB" \
    "${SEAL_SOURCE:-}" "${SEAL_WHARF:-}"
