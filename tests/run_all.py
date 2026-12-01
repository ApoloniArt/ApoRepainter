"""ApoRepainter test runner (no pytest needed). Double-click RUN_TESTS.bat, or:
    python tests/run_all.py
Writes tests/test_results.txt."""
import glob
import importlib.util
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _helpers import Skip, have_torch  # noqa: E402


def main():
    lines = []

    def out(s=""):
        print(s)
        lines.append(s)

    out("ApoRepainter tests - %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
    out("Python %s" % sys.version.split()[0])
    out("torch available: %s" % ("yes" if have_torch() else "NO (torch tests will be skipped)"))
    out("")
    n_pass = n_fail = n_skip = 0
    failed_files = set()
    for path in sorted(glob.glob(os.path.join(HERE, "test_*.py"))):
        name = os.path.basename(path)
        spec = importlib.util.spec_from_file_location("t_" + name[:-3], path)
        m = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(m)
        except Exception:
            n_fail += 1
            failed_files.add(name)
            out("FAIL  %s (could not load)" % name)
            out(traceback.format_exc())
            continue
        for fn in sorted(k for k in dir(m) if k.startswith("test_")):
            f = getattr(m, fn)
            if not callable(f):
                continue
            try:
                f()
                n_pass += 1
                out("PASS  %s::%s" % (name, fn))
            except Skip as e:
                n_skip += 1
                out("SKIP  %s::%s  (%s)" % (name, fn, e))
            except Exception:
                n_fail += 1
                failed_files.add(name)
                out("FAIL  %s::%s" % (name, fn))
                out(traceback.format_exc())
    out("")
    out("%d passed, %d failed, %d skipped" % (n_pass, n_fail, n_skip))
    if n_skip:
        out("Skipped tests did NOT run (usually the torch tests when torch is missing).")
    out("ALL TESTS PASSED" if n_fail == 0 else "SOME TESTS FAILED: " + ", ".join(sorted(failed_files)))
    try:
        with open(os.path.join(HERE, "test_results.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    except OSError:
        pass
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
