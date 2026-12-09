"""Measure Custom prediction sources and validate against the original executable."""

import argparse
import bz2
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TRACES = ("fp_1", "fp_2", "int_1", "int_2", "mm_1", "mm_2")
BASELINES = ("--gshare:13", "--tournament:9:10:10")


def build(source, output, flags=()):
    compiler = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run(
        [*compiler, "-O3", "-std=c99", "-Werror", *flags, ROOT / "src/main.c",
         ROOT / source, "-o", output],
        check=True,
    )


def trace_totals(output):
    branch_line, miss_line, _ = output.rsplit(b"\n", 4)[-4:-1]
    return int(branch_line.split()[-1]), int(miss_line.split()[-1])


def profile_pc(raw, pc, baseline_predictions, custom_predictions):
    widths = (13, 32, 64)
    masks = [(1 << width) - 1 for width in widths]
    counts = [defaultdict(lambda: [0, 0]) for _ in widths]
    history = 0
    executions = baseline_misses = custom_misses = 0
    with raw.open("rb") as trace:
        for line, baseline_guess, custom_guess in zip(
            trace, baseline_predictions, custom_predictions
        ):
            address, direction = line.split()
            taken = direction == b"1"
            if address == pc:
                executions += 1
                baseline_misses += baseline_guess != direction[0]
                custom_misses += custom_guess != direction[0]
                for groups, mask in zip(counts, masks):
                    groups[history & mask][taken] += 1
            history = ((history << 1) | taken) & masks[-1]
    profile = {
        width: dict(contexts=len(groups),
                    minority_outcomes=sum(min(directions) for directions in groups.values()))
        for width, groups in zip(widths, counts)
    }
    return dict(executions=executions, baseline_misses=baseline_misses,
                custom_misses=custom_misses, profile=profile)


def compare_baselines(raw, original, custom, events, totals):
    branches, misses = totals
    candidates = []
    for mode in BASELINES:
        output = subprocess.run([original, mode, "--verbose", raw],
                                capture_output=True, check=True).stdout
        count, errors = trace_totals(output)
        if count != branches:
            raise RuntimeError(f"{raw}: baseline branch count differs from Custom")
        candidates.append((errors, mode, output))
    baseline_misses, mode, baseline = min(candidates)
    baseline_predictions = baseline[:2 * branches:2]
    custom_predictions = custom[:2 * branches:2]
    fixed, regressed = [0] * 7, [0] * 7
    net_by_pc = Counter()
    processed = 0
    with raw.open("rb") as trace:
        predictions = zip(trace, baseline_predictions, custom_predictions, events)
        for line, baseline_guess, custom_guess, event in predictions:
            processed += 1
            pc, outcome = line.split()
            source, taken = divmod(event - ord("0"), 2)
            actual = outcome[0]
            if not 0 <= source < len(fixed) or actual != ord("0") + taken:
                raise RuntimeError(f"{raw}: event differs from the trace")
            if baseline_guess != actual and custom_guess == actual:
                fixed[source] += 1
                net_by_pc[pc] += 1
            elif baseline_guess == actual and custom_guess != actual:
                regressed[source] += 1
                net_by_pc[pc] -= 1
    if processed != branches or sum(fixed) - sum(regressed) != baseline_misses - misses:
        raise RuntimeError(f"{raw}: paired error counts disagree with scoring totals")
    pc, net_fixed = net_by_pc.most_common(1)[0]
    hotspot = profile_pc(raw, pc, baseline_predictions, custom_predictions)
    if hotspot["baseline_misses"] - hotspot["custom_misses"] != net_fixed:
        raise RuntimeError(f"{raw}: hotspot error counts disagree with paired counts")
    baseline_errors = {name: errors for errors, name, _ in candidates}
    return dict(mode=mode, misses=baseline_misses, baseline_errors=baseline_errors,
                fixed=fixed, regressed=regressed,
                top_pc=dict(address=pc.decode(), net_fixed=net_fixed, **hotspot))


def measure(trace, work, original, observer, compare):
    raw = work / "trace"
    with bz2.open(ROOT / "traces" / f"{trace}.bz2", "rb") as compressed:
        with raw.open("wb") as unpacked:
            shutil.copyfileobj(compressed, unpacked)

    args = ["--custom", "--verbose", raw]
    reference = subprocess.run([original, *args], capture_output=True, check=True)
    observed = subprocess.run([observer, *args], capture_output=True, check=True)
    if reference.stdout != observed.stdout:
        raise RuntimeError(f"{trace}: observer changed prediction output")

    branches, misses = trace_totals(reference.stdout)
    event_count = branches if compare else 0
    counts = list(map(int, observed.stderr[event_count:].split()))
    if len(counts) != 17:
        raise RuntimeError(f"{trace}: unexpected observer output")
    final, primary = counts[:14:2], counts[1:14:2]
    full_only, short_only, both_wrong = counts[14:]
    if sum(final) != branches or sum(primary) != branches or short_only + both_wrong != misses:
        raise RuntimeError(f"{trace}: observer counts disagree with original totals")

    result = dict(trace=trace, branches=branches, misses=misses, final=final,
                  primary=primary, full_only=full_only, short_only=short_only,
                  both_wrong=both_wrong, net=full_only - short_only)
    if compare:
        result["baseline_comparison"] = compare_baselines(
            raw, original, reference.stdout, observed.stderr[:event_count], (branches, misses)
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare-baselines", action="store_true",
                        help="Pair predictions with the stronger baseline per trace")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="cse240a-banks-") as directory:
        work = Path(directory)
        original, observer = work / "original", work / "observer"
        build("src/predictor.c", original)
        flags = ("-DCSE240A_RECORD_BANK_EVENTS",) if args.compare_baselines else ()
        build("tools/custom_bank_observer.c", observer, flags)
        results = [measure(trace, work, original, observer, args.compare_baselines)
                   for trace in TRACES]
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
