"""Move old backup copies and the duplicate source tree into _to_delete/.

Nothing is deleted. Run without arguments to see the list, then add --apply.
--include-unused also moves modules the application never imports.
"""
import argparse
import shutil
from pathlib import Path

BACKUPS = (
    "OncoTarget-AI1",
    "backups",
    "backend/*_backup*.py",
    "backend/*_before_*.py",
    "frote/app_backup*.py",
    "frote/app_before_*.py",
)
UNUSED = ("agent", "backend/knowledge.py", "backend/evidence_intelligence.py")


def main(argv=None) -> list:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="move the files")
    parser.add_argument("--include-unused", action="store_true")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    root = args.root.resolve()
    patterns = BACKUPS + (UNUSED if args.include_unused else ())
    found = sorted({path for pattern in patterns for path in root.glob(pattern)})
    for path in found:
        relative = path.relative_to(root)
        target = root / "_to_delete" / relative
        if not args.apply:
            print(f"would move {relative}")
        elif target.exists():
            print(f"skipped {relative}: already in _to_delete")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(target))
            print(f"moved {relative}")
    print(f"{len(found)} item(s)." + ("" if args.apply else " Add --apply to move them."))
    return [path.relative_to(root).as_posix() for path in found]


if __name__ == "__main__":
    main()
