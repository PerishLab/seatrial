set -eu
umask 077
if test "${1:-}" = --help; then
    cat <<'HELP'
Run the optional diagnostic simplex-compare scene on Linux with Python 3.11+
and curl. It compares a candidate Simplex compiler binary against the formal
Simplex binary resolved by Seatrial ($SEATRIAL_BINARY_SIMPLEX) across two
pinned real consumers in isolated temporary --home stores and workspaces:

  1. small lemma specimen: perish/enigma/0.2.0/stable
  2. large application specimen: perish/keel/0.34.0/stable plus pinned
     Keel baseline v0.1.0 specs evolve/codec/format.sx and gate/recover.sx

Required environment variable:
  SIMPLEX_CANDIDATE          Absolute path to the candidate simplex executable.

Optional environment variables:
  SIMPLEX_CANDIDATE_ORIGIN   Human-readable origin label for the candidate.
  SIMPLEX_CANDIDATE_TARGETS  Comma-separated target matrix (default:
                             linux-x86_64,darwin-arm64,windows-x86_64).
                             Non-host targets are recorded as status "not-run"
                             with explicit reasons.
  SIMPLEX_SEAL_EVOLUTION     Explicit declaration string when cross-version
                             compiler ABI/layout seal evolution is expected
                             (still requires identical source and api digests).

From the Seatrial root, run:

    SIMPLEX_CANDIDATE=/abs/path/to/candidate/simplex \
    SIMPLEX_CANDIDATE_ORIGIN="stable v0.7.0 archive" \
    cargo run --release -- run --scenes scenes/simplex \
      --case simplex-compare --report /tmp/seatrial-compare.json \
      >/tmp/seatrial-compare.log 2>&1

Keep the case log alongside the run/v1 report. The stdout JSON line records
compiler identities, target execution status, pinned parcel and baseline
digests, per-specimen and per-stage timings, three-stage compatibility checks
(seal_capacity, seal_read_build, runtime_behavior), differences and cleanup.

Coverage boundary:
  simplex-compare is a rapid read-only diagnostic check for early compiler
  regression screening before promotion. It checks seal generation capacity,
  large-seal reading and thin consumer compilation, and deterministic runtime
  consistency (including Keel's high-risk specs) without requiring identical
  native machine-code binary SHA-256 digests. It does not replace full Keel
  unit specs (146 specs), the four default scenes/simplex normative cases,
  cross-platform execution, or formal Depot qualification.
HELP
    exit 0
fi
exec python3 -B "$SEATRIAL_SCENE/compare/main.py" \
    --work "$SEATRIAL_WORK" \
    --lane "$SEATRIAL_LANE" \
    --scene "$SEATRIAL_SCENE" \
    --formal "$SEATRIAL_BINARY_SIMPLEX" \
    --candidate "${SIMPLEX_CANDIDATE:-}" \
    --origin "${SIMPLEX_CANDIDATE_ORIGIN:-}" \
    --targets "${SIMPLEX_CANDIDATE_TARGETS:-}" \
    --evolution "${SIMPLEX_SEAL_EVOLUTION:-}" \
    --path "${PATH:-/usr/bin:/bin}"
