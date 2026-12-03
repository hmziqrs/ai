#!/usr/bin/env python3
"""Require exact passing cases in an NSH JUnit XML report."""

import argparse
from collections import defaultdict
from pathlib import Path
import sys
from xml.etree import ElementTree


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("required", nargs="+", metavar="[CLASSNAME::]NAME")
    args = parser.parse_args()

    try:
        root = ElementTree.parse(args.report).getroot()
    except (ElementTree.ParseError, OSError) as error:
        print(f"{args.report}: {error}", file=sys.stderr)
        return 1

    if root.tag not in {"testsuite", "testsuites"}:
        print(f"{args.report}: expected a JUnit testsuite or testsuites", file=sys.stderr)
        return 1

    by_name = defaultdict(list)
    by_class_and_name = defaultdict(list)
    for case in root.findall(".//testcase"):
        name = case.get("name")
        if name is not None:
            by_name[name].append(case)
            by_class_and_name[(case.get("classname"), name)].append(case)

    failures = []
    for required in args.required:
        classname, separator, name = required.partition("::")
        matches = by_class_and_name[(classname, name)] if separator else by_name[required]
        if len(matches) != 1:
            failures.append(f"{required}: expected one case, found {len(matches)}")
            continue

        for status in ("skipped", "failure", "error"):
            if matches[0].find(status) is not None:
                failures.append(f"{required}: {status}")

    if failures:
        print(f"{args.report}:\n" + "\n".join(failures), file=sys.stderr)
        return 1

    print(f"{args.report}: {len(args.required)} required cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
