"""Offline CLI for CMISS M-04 conservative planning and JSON plan review."""
import argparse
import json
from tools.m04_contract import build_conservative_plan, validate_plan


def main():
    p = argparse.ArgumentParser(description='Offline M-04 evidence-plan validator; NO_SIGNAL only')
    p.add_argument('--input', required=True, help='UTF-8 synthetic/evidence inventory JSON')
    p.add_argument('--plan', help='Optional candidate model JSON; omit to build safe conservative plan')
    args = p.parse_args()
    try:
        with open(args.input, encoding='utf-8-sig') as file:
            request = json.load(file)
        if args.plan:
            with open(args.plan, encoding='utf-8-sig') as file:
                plan = json.load(file)
        else:
            plan = build_conservative_plan(request)
        errors = validate_plan(request, plan)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(json.dumps({'status': 'ERROR', 'reason': str(exc)}, ensure_ascii=False))
        return 2
    result = {'status': 'PASS' if not errors else 'REJECTED',
              'violations': errors, 'plan': plan}
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == '__main__':
    raise SystemExit(main())
